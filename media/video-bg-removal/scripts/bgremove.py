"""Удаление однотонного фона из видео -> чистый персонаж (RGBA PNG-секвенция).

Пайплайн:
  1. mp4 -> кадры RGB (ffmpeg rawvideo, без пережатия и без масштабирования)
  2. альфа: BiRefNet (ComfyUI-core, локальные веса)
  3. коррекция альфы проекцией на цветовую прямую B->F_ref (bgremove_v3.py):
     - убирает и завышение альфы (кайма), и занижение (розовые размытые края)
  4. чистка альфы: удаление мелких островков + сдвиг порога (shrink)
  5. сглаживание по времени МЕДИАНОЙ по 3 кадрам (не средним! см. references/README.md)
  6. восстановление цвета переднего плана -> RGBA PNG (non-premultiplied)

Запуск:
  python bgremove.py --src clip.mp4 --out out/clip
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import cv2  # noqa: E402


from birefnet_runner import alpha_from_frames  # noqa: E402
from bgremove_v3 import local_fg_color, project_alpha, final_color, fill_enclosed_holes  # noqa: E402

# ЕДИНЫЙ источник параметров по умолчанию. Переопределяется флагами CLI.
DEFAULTS = dict(
    shrink=0.04,             # сдвиг порога альфы (цвет НЕ трогаем)
    smooth_window=3,         # окно временного сглаживания
    smooth_mode="median",    # median | mean  (mean размазывает движущийся край)
    min_island_frac=0.0015,  # доля от главной компоненты: меньше - мусор -> 0
    bg_probe=60,             # размер углового прямоугольника для замера фона
    bg_tolerance=16.0,       # |цвет-фон| < tol -> альфа 0 (убирает щели между пальцами)
    protect_thr=0.9,         # с этой альфой модели совпадение цвета с фоном не стирает объект
    bg_mode="global",        # global | per-frame (фон перекрашивается во времени)
    device="cuda",
    size=1024,               # сторона препроцессинга для модели
)


def read_video_frames(path):
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", path],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    st = json.loads(probe.stdout)["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    num, den = st["r_frame_rate"].split("/")
    fps = float(num) / float(den)

    cmd = ["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-fps_mode", "passthrough", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (w * h * 3)
    frames = np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h, w, 3)
    return frames, fps, (w, h)


def measure_background(frames, probe=60):
    """Цвет фона = медиана углов кадра (фон однотонный и известный).

    Возвращает (B, per_frame): B - один цвет на весь ролик, per_frame - цвет
    фона в каждом кадре. Второе нужно, когда фон перекрашивается во времени.
    """
    med = []
    for f in frames:
        h, w = f.shape[:2]
        corners = np.concatenate([
            f[:probe, :probe].reshape(-1, 3), f[:probe, -probe:].reshape(-1, 3),
            f[-probe:, :probe].reshape(-1, 3), f[-probe:, -probe:].reshape(-1, 3)])
        med.append(np.median(corners, axis=0))
    med = np.array(med, np.float32)
    return np.median(med, axis=0) / 255.0, med


def bg_hex(b):
    """Цвет фона (0..1) -> '#RRGGBB'."""
    return "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in b)


def background_per_frame(bg_per_frame, mode, n):
    """Цвет фона для каждого кадра - единственное место, где решается режим.

    mode="global"    - один цвет на весь ролик (фон однотонный).
    mode="per-frame" - цвет пересчитывается в каждом кадре: фон перекрашивается
                       во времени (маджента -> зелёный -> маджента). Общий B тогда
                       верен только для части кадров, а деление (I-(1-a)B)/a
                       заносит в край примесь ЧУЖОГО фона - та самая кайма.
    """
    if mode == "global":
        g = np.median(bg_per_frame, axis=0) / 255.0
        return [g.astype(np.float32)] * n
    if mode == "per-frame":
        if n > len(bg_per_frame):
            raise ValueError(f"per-frame: фонов {len(bg_per_frame)} < кадров {n}")
        return [bg_per_frame[i].astype(np.float32) / 255.0 for i in range(n)]
    raise ValueError(f"unknown bg mode: {mode}")


def projection_key(bg_list, bg_tolerance, protect_thr):
    """Ключ кэша проекции: результат проекции зависит от фона, допуска и порога защиты."""
    arr = np.asarray(bg_list, np.float32)
    h = hashlib.sha1(arr.tobytes()).hexdigest()[:16]
    return f"{h}:{float(bg_tolerance):.4f}:{float(protect_thr):.4f}:fill1"


def clean_alpha(alpha, params):
    """Удаление мелких островков (связность) + сдвиг порога."""
    out = alpha.copy()
    for i in range(out.shape[0]):
        hard = (out[i] > 0.5).astype(np.uint8)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, connectivity=8)
        if n <= 1:
            continue
        areas = stats[1:, cv2.CC_STAT_AREA]
        min_area = max(32, int(areas.max() * params["min_island_frac"]))
        drop = np.zeros(n, bool)
        for j, a in enumerate(areas, start=1):
            if a < min_area:
                drop[j] = True
        if drop.any():
            out[i][drop[labels]] = 0.0
    if params["shrink"] > 0:
        s = params["shrink"]
        out = np.clip((out - s) / (1.0 - s), 0.0, 1.0)
    return out


def temporal_smooth(alpha, window=3, mode="median"):
    """Сглаживание альфы по времени.

    mode="median" - медиана по 3 кадрам. Сохраняет резкий край: усреднение
    (mode="mean") размазывает край движущегося объекта вдоль движения
    (ширина переходной зоны 4 -> 8.7 px на движущейся кисти) и оставляет
    "призрак" размытой руки. Медиана этого не делает и при этом лучше
    давит мерцание (p99 |a[t]-a[t-1]|: 0.0076 -> 0.0046).
    """
    if window <= 1:
        return alpha
    half = window // 2
    padded = np.pad(alpha, [(half, half)] + [(0, 0)] * (alpha.ndim - 1), mode="edge")
    stack = np.stack([padded[k:k + alpha.shape[0]] for k in range(2 * half + 1)], axis=0)
    if mode == "median":
        return np.median(stack, axis=0).astype(np.float32)
    if mode == "mean":
        w = np.array([0.25, 0.5, 0.25], np.float32) if window == 3 \
            else np.ones(window, np.float32) / window
        out = np.zeros_like(alpha)
        for k, wk in enumerate(w):
            out += wk * stack[k]
        return out
    raise ValueError(f"unknown smooth mode: {mode}")


def save_rgba(F, alpha, path):
    rgba = np.dstack([F, (alpha * 255.0).clip(0, 255).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(path)


def run(src, out, params=None, limit=0, reuse_alpha=False):
    """Полный прогон. Возвращает сводку (пути, параметры, цвет фона)."""
    params = dict(DEFAULTS, **(params or {}))
    os.makedirs(out, exist_ok=True)
    frames_dir = os.path.join(out, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    t0 = time.time()
    frames, fps, (w, h) = read_video_frames(src)
    if limit:
        frames = frames[:limit]
    print(f"[read] {len(frames)} кадров {w}x{h} @ {fps}fps за {time.time() - t0:.1f}s", flush=True)

    B, bg_per_frame = measure_background(frames, params["bg_probe"])
    print(f"[bg] цвет фона B = '{bg_hex(B)}'", flush=True)
    bg_list = background_per_frame(bg_per_frame, params["bg_mode"], len(frames))
    if params["bg_mode"] == "per-frame":
        print(f"[bg] per-frame: фон перекрашивается: кадр 1 = '{bg_hex(bg_list[0])}', "
              f"кадр {len(frames)} = '{bg_hex(bg_list[-1])}'", flush=True)

    # --- 1. альфа модели (кэш) ---
    alpha_model_path = os.path.join(out, "alpha_model.npy")
    if reuse_alpha and os.path.exists(alpha_model_path):
        alpha_model = np.load(alpha_model_path).astype(np.float32)
        print("[alpha] модель из кэша", flush=True)
    else:
        t1 = time.time()
        from birefnet_runner import backend as _backend
        if _backend() == "local":
            import torch
            tensors = [torch.from_numpy(f.astype(np.float32) / 255.0) for f in frames]
        else:
            tensors = frames
        alpha_model = alpha_from_frames(tensors, device=params["device"],
                                        size=params["size"], batch=4)
        # Квантуем в float16 ровно как в кэше: иначе свежий прогон и прогон из
        # кэша дают разный результат (0.99998 -> 254 вместо 255 во всей
        # внутренности, и на границе деление на альфу даёт разный цвет).
        alpha_model = alpha_model.astype(np.float16).astype(np.float32)
        np.save(alpha_model_path, alpha_model.astype(np.float16))
        print(f"[alpha] BiRefNet {time.time() - t1:.1f}s", flush=True)

    # --- 1b. починка маски: замкнутые дыры внутри силуэта ---
    # Модель теряет часть объекта, когда она сливается с фоном по контрасту.
    # Замкнутая дыра внутри силуэта фоном быть не может - заливаем её.
    alpha_filled = fill_enclosed_holes(alpha_model)
    n_holes = int((alpha_filled > alpha_model + 0.01).sum())
    if n_holes:
        print(f"[alpha] залито замкнутых дыр в силуэте: {n_holes} px", flush=True)

    # --- 2. коррекция альфы проекцией (кэш) ---
    # Кэш проекции валиден только для того же фона: проекция делит цвет по B,
    # поэтому сменился фон -> пересчёт (альфа модели от фона не зависит).
    alpha_proj_path = os.path.join(out, "alpha_proj.npy")
    proj_meta_path = os.path.join(out, "alpha_proj_meta.json")
    proj_key = projection_key(bg_list, params["bg_tolerance"], params["protect_thr"])
    saved_proj = {}
    if os.path.exists(proj_meta_path):
        try:
            with open(proj_meta_path, encoding="utf-8") as f:
                saved_proj = json.load(f)
        except (OSError, ValueError):
            saved_proj = {}
    reuse_proj = reuse_alpha and os.path.exists(alpha_proj_path) \
        and saved_proj.get("key") == proj_key
    if reuse_alpha and os.path.exists(alpha_proj_path) and not reuse_proj:
        print("[refine] кэш проекции не подходит (другой фон/допуск) - пересчёт", flush=True)
    if reuse_proj:
        alpha_ref = np.load(alpha_proj_path).astype(np.float32)
        print("[refine] проекция из кэша", flush=True)
    else:
        t2 = time.time()
        out_a = np.empty_like(alpha_model)
        for i in range(len(frames)):
            I = frames[i].astype(np.float32) / 255.0
            Bi = bg_list[i]
            # 1-я итерация: seed-цвета из МОДЕЛЬНОЙ альфы (самые чистые).
            # Берём ПОЧИНЕННУЮ альфу: у потерянных моделью рукав она даёт
            # правильный цвет объекта, и проекция их больше не стирает.
            # protect - СЫРАЯ альфа модели: это уверенность модели, а не починка.
            F_ref = local_fg_color(I, alpha_filled[i], Bi)
            a_p = project_alpha(I, alpha_filled[i], Bi, F_ref, params["bg_tolerance"],
                                protect=alpha_model[i], protect_thr=params["protect_thr"])
            a = np.minimum(alpha_filled[i], a_p)
            # 2-я итерация: seed-цвета уже по исправленной альфе
            F_ref = local_fg_color(I, a, Bi)
            a_p = project_alpha(I, a, Bi, F_ref, params["bg_tolerance"],
                                protect=alpha_model[i], protect_thr=params["protect_thr"])
            out_a[i] = np.minimum(a, a_p)
        alpha_ref = out_a
        # тот же float16, что и в кэше: прогон с нуля и прогон из кэша
        # должны давать побайтово одинаковый результат
        alpha_ref = alpha_ref.astype(np.float16).astype(np.float32)
        np.save(alpha_proj_path, alpha_ref.astype(np.float16))
        with open(proj_meta_path, "w", encoding="utf-8") as f:
            json.dump(dict(key=proj_key, bg_mode=params["bg_mode"],
                           bg_tolerance=params["bg_tolerance"]), f)
        print(f"[refine] проекция {time.time() - t2:.1f}s", flush=True)

    # --- 3. чистка и сглаживание ---
    alpha = clean_alpha(alpha_ref, params)
    alpha = temporal_smooth(alpha, params["smooth_window"], params["smooth_mode"])

    # --- 4. цвет и сохранение ---
    # Цвет считаем по НЕОБРАБОТАННОЙ исправленной альфе (alpha_ref): деление
    # по уменьшенной (после shrink/сглаживания) альфе усиливает примесь фона.
    t3 = time.time()
    for i in range(len(frames)):
        I = frames[i].astype(np.float32) / 255.0
        Bi = bg_list[i]
        # seed-цвета берём из ПОЧИНЕННОЙ альфы: там они самые чистые
        F_ref = local_fg_color(I, alpha_filled[i], Bi)
        F = final_color(I, alpha_ref[i], Bi, F_ref, a_out=alpha[i])
        save_rgba(F, alpha[i], os.path.join(frames_dir, f"frame_{i + 1:05d}.png"))
    print(f"[color+save] {time.time() - t3:.1f}s", flush=True)

    meta = dict(src=os.path.abspath(src), frames=len(frames), width=w, height=h, fps=fps,
                bg_rgb=[int(round(v * 255)) for v in B], bg_mode=params["bg_mode"],
                bg_per_frame=[[int(round(v * 255)) for v in b] for b in bg_list],
                params=params)
    with open(os.path.join(out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"[done] {time.time() - t0:.1f}s -> {out}", flush=True)
    return meta


def main():
    ap = argparse.ArgumentParser(description="Удаление однотонного фона из видео")
    ap.add_argument("--src", required=True, help="исходное видео")
    ap.add_argument("--out", required=True, help="папка результата (там будет frames\\)")
    ap.add_argument("--limit", type=int, default=0, help="только первые N кадров")
    ap.add_argument("--reuse-alpha", action="store_true",
                    help="взять альфу из кэшей alpha_model.npy / alpha_proj.npy")
    ap.add_argument("--device", default=DEFAULTS["device"], help="cuda | cpu")
    ap.add_argument("--size", type=int, default=DEFAULTS["size"], help="препроцессинг модели")
    ap.add_argument("--shrink", type=float, default=DEFAULTS["shrink"])
    ap.add_argument("--bg-tolerance", type=float, default=DEFAULTS["bg_tolerance"])
    ap.add_argument("--protect-thr", type=float, default=DEFAULTS["protect_thr"],
                    help="альфа модели, с которой совпадение цвета с фоном не стирает объект")
    ap.add_argument("--smooth-window", type=int, default=DEFAULTS["smooth_window"])
    ap.add_argument("--smooth-mode", choices=("median", "mean"), default=DEFAULTS["smooth_mode"])
    ap.add_argument("--min-island-frac", type=float, default=DEFAULTS["min_island_frac"])
    ap.add_argument("--bg-mode", choices=("global", "per-frame"),
                    default=DEFAULTS["bg_mode"],
                    help="global: фон однотонный; per-frame: фон меняется цветом во времени")
    args = ap.parse_args()

    params = dict(DEFAULTS, device=args.device, size=args.size, shrink=args.shrink,
                  bg_tolerance=args.bg_tolerance, protect_thr=args.protect_thr,
                  smooth_window=args.smooth_window,
                  smooth_mode=args.smooth_mode, min_island_frac=args.min_island_frac,
                  bg_mode=args.bg_mode)
    run(args.src, args.out, params=params, limit=args.limit, reuse_alpha=args.reuse_alpha)


if __name__ == "__main__":
    main()

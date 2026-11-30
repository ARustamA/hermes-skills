"""QC по всем кадрам: остатки фона/кайма, РАЗМЫТИЕ КРАЯ и стабильность альфы.

Метрики:
  кайма    - пиксели с альфа > 60 и |цвет - фон| < 20 (розовая/фиолетовая кромка)
  розовые  - непрозрачные (альфа >= 128), но |цвет - фон| < 45
  размытие - ширина полупрозрачной полосы (альфа между 0.02 и 0.98) по строкам.
             У резкого края полоса 3-4 px; размазывание по времени даёт 6-16 px.
             Без этой метрики "призрак" на движущихся частях не ловится.
  стабильность - std средней альфы по кадрам и максимальный скачок между кадрами
"""
import argparse
import json
import os

import numpy as np
from PIL import Image

B = np.array([232, 134, 245], np.float32)   # цвет фона по умолчанию (#E886F5)
BLUR_PX = 6                                # ширина полосы, выше которой считаем размытием


def frame_background(rgba, fallback):
    """Цвет фона кадра: медиана RGB по прозрачным пикселям.

    В RGBA-кадрах пиксели с альфой 0 сохраняют цвет фона (final_color пишет
    B туда, где альфа <= 0), поэтому фон восстанавливается прямо из
    результата - и когда фон перекрашивается во времени (у каждого кадра
    свой). fallback нужен, если прозрачных пикселей почти нет.
    """
    mask = rgba[..., 3] == 0
    if mask.sum() < 100:
        return fallback
    return np.median(rgba[..., :3][mask].astype(np.float32), axis=0)


def soft_runs(alpha, lo=5, hi=250):
    """Длины непрерывных полупрозрачных участков по строкам (alpha в 0..255)."""
    soft = (alpha > lo) & (alpha < hi)
    widths = []
    for y in range(soft.shape[0]):
        idx = np.nonzero(soft[y])[0]
        if len(idx) == 0:
            continue
        start = prev = idx[0]
        for x in idx[1:]:
            if x != prev + 1:
                widths.append(prev - start + 1)
                start = x
            prev = x
        widths.append(prev - start + 1)
    return np.array(widths) if widths else np.array([0])


def run(out_dir, bg=None, bg_mode="per-frame"):
    """out_dir: папка с frames/. Пишет qc.json и возвращает метрики."""
    frames = os.path.join(out_dir, "frames")
    files = sorted(f for f in os.listdir(frames) if f.endswith(".png"))
    if not files:
        raise FileNotFoundError(f"нет кадров в {frames}")
    fallback = np.asarray(bg, np.float32) if bg is not None else B

    per = []
    all_widths = []
    bg_used = []
    for i, f in enumerate(files):
        a = np.asarray(Image.open(os.path.join(frames, f)).convert("RGBA")).astype(np.float32)
        rgb, alpha = a[..., :3], a[..., 3]
        # фон кадра: свой для каждого кадра, если фон перекрашивается
        Bi = frame_background(a, fallback) if bg_mode == "per-frame" else fallback
        bg_used.append([int(round(v)) for v in Bi])
        d_bg = np.linalg.norm(rgb - Bi, axis=-1)
        # КАЙМА делится на две части, и это важно:
        #   halo_edge  - полупрозрачная полоса края (60 < alpha < 250): настоящая
        #                кромка, её видно как цветную кайму
        #   halo_solid - непрозрачные пиксели (alpha >= 250) с цветом фона: это не
        #                кайма, а совпадение цвета персонажа с фоном (например
        #                кожа на серо-бежевом фоне) - метрика на таких роликах
        #                врала, называя каймой то, что каймой не является
        halo_edge = int(((alpha > 60) & (alpha < 250) & (d_bg < 20)).sum())
        halo_solid = int(((alpha >= 250) & (d_bg < 20)).sum())
        halo = halo_edge + halo_solid
        pink_op = int(((alpha >= 128) & (d_bg < 45)).sum())
        w = soft_runs(alpha)
        all_widths.append(w)
        per.append(dict(frame=i + 1, halo=halo, halo_edge=halo_edge,
                        halo_solid=halo_solid, pink_opaque=pink_op,
                        alpha_mean=float(alpha.mean() / 255.0),
                        edge_mean=round(float(w.mean()), 2),
                        edge_max=int(w.max()),
                        blur_px=int(w[w > BLUR_PX].sum())))

    diff = np.abs(np.diff([p["alpha_mean"] for p in per]))
    W = np.concatenate(all_widths) if all_widths else np.array([0])
    qc = dict(frames=len(per),
              bg_mode=bg_mode,
              bg_first=bg_used[0] if bg_used else None,
              bg_last=bg_used[-1] if bg_used else None,
              bg_changed=bool(bg_used and bg_used[0] != bg_used[-1]),
              halo_total=sum(p["halo"] for p in per),
              halo_edge_total=sum(p["halo_edge"] for p in per),
              halo_solid_total=sum(p["halo_solid"] for p in per),
              halo_max=max(p["halo"] for p in per),
              halo_frames_over_50=sum(1 for p in per if p["halo"] > 50),
              pink_opaque_total=sum(p["pink_opaque"] for p in per),
              edge_width_mean=round(float(W.mean()), 3),
              edge_width_p90=int(np.percentile(W, 90)),
              edge_width_max=int(W.max()),
              blur_px_total=int(W[W > BLUR_PX].sum()),
              alpha_mean_std=float(np.std([p["alpha_mean"] for p in per])),
              alpha_max_jump=float(diff.max()) if len(diff) else 0.0,
              per_frame=per)

    with open(os.path.join(out_dir, "qc.json"), "w", encoding="utf-8") as f:
        json.dump(qc, f, ensure_ascii=False, indent=2)

    print(f"[qc] кадров {qc['frames']}")
    if qc["bg_changed"]:
        print(f"[qc] фон меняется: кадр 1 {qc['bg_first']} -> кадр {qc['frames']} "
              f"{qc['bg_last']} (метрика каймы считается по своему фону кадра)")
    print(f"[qc] кайма: {qc['halo_total']} (макс {qc['halo_max']} в кадре, "
          f"кадров >50 px: {qc['halo_frames_over_50']})")
    print(f"[qc]   из них в полупрозрачной полосе края (настоящая кромка): "
          f"{qc['halo_edge_total']}")
    print(f"[qc]   из них в непрозрачной внутренности (цвет персонажа совпал с фоном - "
          f"каймой не является): {qc['halo_solid_total']}")
    print(f"[qc] непрозрачных, но розоватых: {qc['pink_opaque_total']}")
    print(f"[qc] РАЗМЫТИЕ КРАЯ: ширина полосы mean {qc['edge_width_mean']} "
          f"p90 {qc['edge_width_p90']} max {qc['edge_width_max']} | "
          f"пикселей в размытой полосе: {qc['blur_px_total']}")
    print(f"[qc] стабильность: std {qc['alpha_mean_std']:.6f} | "
          f"макс. скачок {qc['alpha_max_jump']:.6f}")
    return qc


def main():
    ap = argparse.ArgumentParser(description="QC по всем кадрам")
    ap.add_argument("--out", required=True, help="папка с frames/")
    ap.add_argument("--bg-mode", choices=("per-frame", "fixed"), default="per-frame",
                    help="per-frame: фон каждого кадра берётся из его прозрачных "
                         "пикселей (нужно, если фон меняется цветом); "
                         "fixed: один заданный цвет фона на весь ролик")
    ap.add_argument("--bg", default=None,
                    help="цвет фона для --bg-mode fixed, напр. '232,134,245'")
    args = ap.parse_args()
    bg = None
    if args.bg:
        bg = [float(v) for v in args.bg.split(",")]
        if len(bg) != 3:
            raise SystemExit("--bg ожидает три компоненты: R,G,B")
    run(args.out, bg=bg, bg_mode=args.bg_mode)


if __name__ == "__main__":
    main()

"""Тест режима фона per-frame (фон меняется во времени).

Зачем: пайплайн восстанавливает цвет объекта по формуле F = (I - (1-a)B)/a,
где B - цвет фона. Если фон однотонный, B один на весь ролик. Если фон
перекрашивается (ролики 3-4.mp4, 1-4.mp4 и т.п.: маджента -> зелёный ->
маджента), общий B верен только для части кадров, а деление по неверному B
заносит в цвет края примесь чужого фона - ровно та кайма, ради устранения
которой скилл и написан.

Тест строит синтетический ролик: диск известного цвета на фоне, который
плавно меняет цвет от кадра к кадру. Идеальная альфа подаётся в обход
BiRefNet, поэтому проверяется ровно та часть пайплайна, которая ломается
при неверном B: восстановление цвета на полупрозрачном краю.

Запуск:  python test_bg_per_frame.py
"""
import os
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bgremove  # noqa: E402

W, H = 160, 200
N_FRAMES = 24
BG_A = np.array([0.94, 0.25, 0.96], np.float32)   # маджента
BG_B = np.array([0.51, 0.82, 0.35], np.float32)   # зелёный
FG = np.array([0.18, 0.55, 0.55], np.float32)     # бирюзовый объект
RADIUS = 45.0
SOFT = 6.0


def make_scene():
    """(frames uint8 (N,H,W,3), alpha_true (N,H,W), bg_per_frame (N,3))."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dist = np.sqrt((xx - W / 2) ** 2 + (yy - H / 2) ** 2)
    a_one = np.clip((RADIUS - dist) / SOFT, 0.0, 1.0)      # мягкий край
    frames, bgs = [], []
    for t in range(N_FRAMES):
        k = t / (N_FRAMES - 1)
        bg = BG_A + (BG_B - BG_A) * k
        img = a_one[..., None] * FG + (1 - a_one[..., None]) * bg
        frames.append(np.clip(img * 255, 0, 255).astype(np.uint8))
        bgs.append(bg)
    a_true = np.stack([a_one] * N_FRAMES).astype(np.float32)
    return np.array(frames), a_true, np.array(bgs, np.float32)


def run_pipeline(out_dir, bg_mode, frames, a_true):
    """Прогоняет bgremove.run на подменённых кадрах и идеальной альфе."""
    bgremove.read_video_frames = lambda src: (frames, 24.0, (W, H))
    bgremove.alpha_from_frames = lambda tensors, device="cuda", size=1024, batch=4: a_true
    bgremove.run(src="synthetic", out=out_dir,
                 params=dict(bgremove.DEFAULTS, bg_mode=bg_mode))
    fdir = os.path.join(out_dir, "frames")
    rgba = [np.asarray(Image.open(os.path.join(fdir, n)).convert("RGBA"))
            for n in sorted(os.listdir(fdir)) if n.endswith(".png")]
    return np.array(rgba)


def edge_error(rgba, a_true):
    """Средняя ошибка цвета (0..255) на пикселях с 0.15 < alpha < 0.85."""
    m = (a_true > 0.15) & (a_true < 0.85)
    if m.sum() == 0:
        return float("nan")
    err = np.abs(rgba[..., :3].astype(np.float32) - FG * 255.0)[m]
    return float(err.mean())


def corner_opaque_frac(rgba):
    """Доля непрозрачных пикселей в углу 40x40 (там должен быть чистый фон)."""
    corner = rgba[:, :40, :40, 3]
    return float((corner > 128).mean())


def main():
    frames, a_true, bgs = make_scene()
    tmp = tempfile.mkdtemp(prefix="bgt_")
    errs, opaques = {}, {}
    try:
        for mode in ("global", "per-frame"):
            out_dir = os.path.join(tmp, mode)
            rgba = run_pipeline(out_dir, mode, frames, a_true)
            errs[mode] = edge_error(rgba, a_true)
            opaques[mode] = corner_opaque_frac(rgba)
            print(f"[test] {mode:10s} ошибка цвета на краю: {errs[mode]:6.2f}/255 | "
                  f"непрозрачных в углу: {opaques[mode]:.4f}")

        pf, gl = errs["per-frame"], errs["global"]
        failures = []

        # 1. per-frame восстанавливает цвет объекта на краю
        if not pf < 8.0:
            failures.append(f"per-frame: ошибка цвета на краю {pf:.2f} >= 8")
        # 2. global на этом же ролике ошибается заметно сильнее (регресс-гард:
        #    если global стал точным, тест перестал что-то проверять)
        if not gl > max(12.0, 3 * pf):
            failures.append(f"global: ошибка {gl:.2f} не хуже per-frame {pf:.2f} "
                            f"- тест не проверяет разницу режимов")
        # 3. в per-frame фон прозрачный (в углу нет непрозрачных пикселей)
        if not opaques["per-frame"] < 1e-6:
            failures.append(f"per-frame: в углу {opaques['per-frame']:.4f} непрозрачных пикселей")
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    if failures:
        print("\n[test] FAIL")
        for f in failures:
            print("  - " + f)
        return 1
    print("\n[test] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

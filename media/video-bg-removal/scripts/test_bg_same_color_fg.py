"""Тест: объект того же цвета, что и фон, не должен стираться.

Зачем: жёсткое правило "|цвет - фон| < tol -> альфа 0" предполагает, что
пиксель, совпавший с фоном, и есть фон. Предположение верно, только если
ЦВЕТ ОБЪЕКТА отличается от фона. На клипе 5-4.mp4 зелёное платье совпадает
по цвету с зелёным фоном (фон перекрашивается маджента -> зелёный ->
маджента), и правило выбивало дырки в платье: BiRefNet давала альфу 1.000,
а проекция - 0 (1211152 пикселя за ролик).

Тест строит синтетическую сцену:
  - диск с вертикальным градиентом, который ПЕРЕСЕКАЕТ цвет фона (часть
    диска совпадает с фоном) - ровно как зелёное платье на зелёном фоне;
  - щель между "пальцами" (чистый фон внутри объекта) - её правило обязано
    убрать, иначе вернётся розовая щель;
  - остаточный полупрозрачный фон (модель даёт ~0.3, как в реальном клипе) -
    он тоже должен остаться прозрачным.

Модельная альфа подаётся в обход BiRefNet, поэтому проверяется ровно та
часть пайплайна, которая ломается: правило "|цвет-фон| < tol".

Запуск:  python test_bg_same_color_fg.py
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

W, H = 200, 200
N_FRAMES = 3
BG = np.array([0.50, 0.78, 0.46], np.float32)        # зелёный фон
FG_TOP = np.array([0.30, 0.58, 0.28], np.float32)     # тёмная часть платья
FG_BOTTOM = np.array([0.68, 0.92, 0.62], np.float32)  # светлая часть платья
RADIUS = 70.0
SOFT = 4.0
SLIT_HALF = 3.0       # половина ширины щели между "пальцами"
BG_ALPHA = 0.3        # остаточная альфа модели на фоне (как в реальном клипе)


def make_scene():
    """(frames uint8 (N,H,W,3), alpha_model (N,H,W), alpha_obj (H,W), fg (H,W,3))."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dist = np.sqrt((xx - W / 2) ** 2 + (yy - H / 2) ** 2)
    a_one = np.clip((RADIUS - dist) / SOFT, 0.0, 1.0)
    slit = np.abs(xx - W / 2) < SLIT_HALF
    a_obj = np.where(slit, 0.0, a_one)
    k = (yy / (H - 1))[..., None]
    fg = FG_TOP + (FG_BOTTOM - FG_TOP) * k
    frames, alphas = [], []
    for _ in range(N_FRAMES):
        img = a_obj[..., None] * fg + (1 - a_obj[..., None]) * BG
        frames.append(np.clip(img * 255, 0, 255).astype(np.uint8))
        # модель: уверенно объект, неуверенно фон и щель
        alphas.append(np.where(a_obj > 0.5, 1.0, BG_ALPHA).astype(np.float32))
    return np.array(frames), np.stack(alphas), a_obj, fg


def run_pipeline(out_dir, frames, a_model):
    """Прогоняет bgremove.run на подменённых кадрах и заданной альфе модели."""
    bgremove.read_video_frames = lambda src: (frames, 24.0, (W, H))
    bgremove.alpha_from_frames = lambda tensors, device="cuda", size=1024, batch=4: a_model
    bgremove.run(src="synthetic", out=out_dir, params=dict(bgremove.DEFAULTS))
    fdir = os.path.join(out_dir, "frames")
    rgba = [np.asarray(Image.open(os.path.join(fdir, n)).convert("RGBA"))
            for n in sorted(os.listdir(fdir)) if n.endswith(".png")]
    return np.array(rgba)


def main():
    frames, a_model, a_obj, fg = make_scene()
    tmp = tempfile.mkdtemp(prefix="bgsame_")
    try:
        rgba = run_pipeline(os.path.join(tmp, "out"), frames, a_model)
        alpha = rgba[..., 3].astype(np.float32) / 255.0
        rgb = rgba[..., :3].astype(np.float32)
        interior = a_obj > 0.99          # твёрдое тело объекта
        slit = a_obj < 0.01               # щель между "пальцами"
        bg = np.zeros_like(a_obj, bool)   # настоящий фон
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        bg[np.sqrt((xx - W / 2) ** 2 + (yy - H / 2) ** 2) > RADIUS + 6] = True

        holes = float((alpha[0][interior] < 0.9).mean())
        slit_opaque = float((alpha[0][slit] >= 0.05).mean())
        bg_opaque = float((alpha[0][bg] >= 0.05).mean())
        col_err = float(np.abs(rgb[0][interior] - fg[interior] * 255.0).mean())
        print(f"[test] дырок в объекте: {holes * 100:.2f}% | непрозрачных в щели: "
              f"{slit_opaque * 100:.2f}% | непрозрачных в фоне: {bg_opaque * 100:.2f}% | "
              f"ошибка цвета: {col_err:.2f}/255")

        failures = []
        # 1. объект того же цвета, что и фон, не стирается (нет дырок)
        if not holes < 0.01:
            failures.append(f"объект пробит дырками: {holes * 100:.2f}% пикселей "
                            f"внутри тела потеряли альфу")
        # 2. щель между пальцами остаётся прозрачной (правило работает)
        if not slit_opaque < 0.01:
            failures.append(f"щель между пальцами непрозрачна: {slit_opaque * 100:.2f}%")
        # 3. фон остаётся прозрачным (остаточная альфа модели снята)
        if not bg_opaque < 0.01:
            failures.append(f"фон непрозрачен: {bg_opaque * 100:.2f}%")
        # 4. цвет объекта восстановлен
        if not col_err < 8.0:
            failures.append(f"ошибка цвета объекта {col_err:.2f} >= 8")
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

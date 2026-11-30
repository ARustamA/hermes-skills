"""Тест: замкнутые дыры внутри силуэта - это объект, а не фон.

Зачем: BiRefNet теряет часть объекта, когда она сливается с фоном по
контрасту. На клипе 5-4.mp4 белые рукава в момент, когда она сводит руки за
спину, выпадают из маски модели как ДЫРЫ внутри силуэта (кадр 27: 3639 px
замкнутых дыр, из них 3318 белых - ровно рукава). Пайплайн брал min(модель,
проекция) и оставлял дыры дырами - рукава пропадали.

Замкнутая дыра внутри силуэта не может быть фоном: фон не бывает окружён
объектом. Значит, её надо починить (залить), а потом дать цвету решить, что
именно там: дыры, где действительно видно фон (щель между пальцами), снимет
цветовое правило - там пиксель совпадает с фоном.

Тест строит синтетическую сцену: прямоугольник-объект, внутри которого
  - "рукав" (белый, модель его потеряла: дыра),
  - "щель" (цвет фона, модель её тоже потеряла: дыра).

Запуск:  python test_bg_hole_fill.py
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
BG = np.array([0.94, 0.25, 0.96], np.float32)        # маджента фон
FG = np.array([0.35, 0.65, 0.35], np.float32)        # зелёный объект
WHITE = np.array([0.95, 0.95, 0.93], np.float32)     # "рукав"
BG_ALPHA = 0.3        # остаточная альфа модели на фоне

OBJ = (slice(40, 160), slice(60, 140))   # прямоугольник-объект
SLEEVE = (slice(70, 110), slice(70, 90))  # дырка с белым (потерянный рукав)
GAP = (slice(70, 110), slice(110, 130))   # дырка с цветом фона (щель)


def make_scene():
    """(frames uint8 (N,H,W,3), alpha_model (N,H,W))."""
    img = np.tile(BG, (H, W, 1)).astype(np.float32)
    img[OBJ] = FG
    img[SLEEVE] = WHITE
    img[GAP] = BG                      # щель: видно сквозь объект
    alpha = np.full((H, W), BG_ALPHA, np.float32)
    alpha[OBJ] = 1.0
    alpha[SLEEVE] = 0.0                # модель потеряла рукав
    alpha[GAP] = 0.0                   # модель потеряла и щель
    frames = np.stack([np.clip(img * 255, 0, 255).astype(np.uint8)] * N_FRAMES)
    return frames, np.stack([alpha] * N_FRAMES)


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
    frames, a_model = make_scene()
    tmp = tempfile.mkdtemp(prefix="bghole_")
    try:
        rgba = run_pipeline(os.path.join(tmp, "out"), frames, a_model)
        alpha = rgba[..., 3].astype(np.float32) / 255.0
        rgb = rgba[..., :3].astype(np.float32)
        a0 = alpha[0]
        r0 = rgb[0]
        sleeve_opaque = float((a0[SLEEVE] >= 0.9).mean())
        gap_opaque = float((a0[GAP] >= 0.05).mean())
        bg = np.ones((H, W), bool)
        bg[OBJ] = False
        bg_opaque = float((a0[bg] >= 0.05).mean())
        col_err = float(np.abs(r0[SLEEVE] - WHITE * 255.0).mean())
        print(f"[test] рукав непрозрачен: {sleeve_opaque * 100:.1f}% | "
              f"щель непрозрачна: {gap_opaque * 100:.1f}% | "
              f"фон непрозрачен: {bg_opaque * 100:.1f}% | "
              f"ошибка цвета рукава: {col_err:.2f}/255")

        failures = []
        # 1. потерянный моделью рукав восстановлен
        if not sleeve_opaque > 0.99:
            failures.append(f"рукав не восстановлен: непрозрачно {sleeve_opaque * 100:.1f}% "
                            f"(модель его потеряла)")
        # 2. щель (там виден фон) осталась прозрачной
        if not gap_opaque < 0.01:
            failures.append(f"щель непрозрачна: {gap_opaque * 100:.1f}%")
        # 3. фон прозрачен
        if not bg_opaque < 0.01:
            failures.append(f"фон непрозрачен: {bg_opaque * 100:.1f}%")
        # 4. цвет рукава восстановлен
        if not col_err < 8.0:
            failures.append(f"ошибка цвета рукава {col_err:.2f} >= 8")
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

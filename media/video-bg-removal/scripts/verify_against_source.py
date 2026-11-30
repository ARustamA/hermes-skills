"""Проверка результата по ИСХОДНИКУ: обратная сборка должна вернуть исходный кадр.

Если альфа и цвет верны, то

    F_out * a + B * (1 - a)  ==  I_src

(с точностью до намеренного сдвига порога альфы `shrink` и до размазывания
хроматики кодеком 4:2:0 на самом краю). Отсюда - честная метрика качества,
которая не зависит от того, какого цвета фон и какого цвета персонаж:

    err_edge - ошибка в полупрозрачной полосе края (0 < alpha < 255)
    err_solid - ошибка внутри непрозрачного объекта (должна быть ~0)
    err_bg    - ошибка в прозрачном фоне (должна быть ~0)

Если фон перекрашивается во времени, а в пайплайне стоит один общий цвет B,
err_edge взлетает: в край подмешивается чужой фон.

Запуск:
  python verify_against_source.py --src clip.mp4 --out out/clip
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from bgremove import measure_background, read_video_frames  # noqa: E402


def run(src, out_dir, bg_mode="per-frame", limit=0):
    frames_dir = os.path.join(out_dir, "frames")
    files = sorted(f for f in os.listdir(frames_dir) if f.endswith(".png"))
    if not files:
        raise FileNotFoundError(f"нет кадров в {frames_dir}")

    frames, fps, (w, h) = read_video_frames(src)
    if limit:
        frames = frames[:limit]
    _, bg_per_frame = measure_background(frames, 60)
    if bg_mode == "global":
        bgs = [np.median(bg_per_frame, axis=0) / 255.0] * len(frames)
    else:
        bgs = [bg_per_frame[i] / 255.0 for i in range(len(frames))]

    per = []
    for i, f in enumerate(files):
        a = np.asarray(Image.open(os.path.join(frames_dir, f)).convert("RGBA")).astype(np.float32)
        if i >= len(frames):
            break
        I = frames[i].astype(np.float32) / 255.0
        B = bgs[i]
        alpha = a[..., 3] / 255.0
        F = a[..., :3] / 255.0
        # обратная сборка: результат поверх исходного фона
        rec = F * alpha[..., None] + B * (1.0 - alpha[..., None])
        err = np.linalg.norm(rec - I, axis=-1) * 255.0

        edge = (alpha > 0.0) & (alpha < 1.0)
        solid = alpha >= 1.0
        bg = alpha <= 0.0
        # настоящая кромка: полупрозрачная полоса, цвет которой похож на фон
        d_bg = np.linalg.norm(F * 255.0 - B * 255.0, axis=-1)
        fringe = int((edge & (d_bg < 20)).sum())
        per.append(dict(frame=i + 1,
                        err_edge=round(float(err[edge].mean()), 2) if edge.any() else 0.0,
                        err_edge_p95=round(float(np.percentile(err[edge], 95)), 2) if edge.any() else 0.0,
                        err_edge_max=round(float(err[edge].max()), 2) if edge.any() else 0.0,
                        err_solid=round(float(err[solid].mean()), 2) if solid.any() else 0.0,
                        err_bg=round(float(err[bg].mean()), 2) if bg.any() else 0.0,
                        fringe_edge_px=fringe,
                        edge_px=int(edge.sum())))

    def mean(k):
        return round(float(np.mean([p[k] for p in per])), 2)

    summary = dict(src=src, out=out_dir, frames=len(per), bg_mode=bg_mode,
                   err_edge_mean=mean("err_edge"),
                   err_edge_p95=round(float(np.percentile([p["err_edge_p95"] for p in per], 95)), 2),
                   err_edge_max=max(p["err_edge_max"] for p in per),
                   err_solid_mean=mean("err_solid"),
                   err_bg_mean=mean("err_bg"),
                   fringe_edge_total=sum(p["fringe_edge_px"] for p in per),
                   fringe_edge_max=max(p["fringe_edge_px"] for p in per))
    with open(os.path.join(out_dir, "verify.json"), "w", encoding="utf-8") as f:
        json.dump(dict(summary=summary, per_frame=per), f, ensure_ascii=False, indent=1)

    print(f"[verify] кадров {summary['frames']} (фон: {bg_mode})")
    print(f"[verify] ошибка обратной сборки, полоса края: mean {summary['err_edge_mean']}/255, "
          f"p95 {summary['err_edge_p95']}, max {summary['err_edge_max']}")
    print(f"[verify] ошибка внутри объекта: {summary['err_solid_mean']}/255 | "
          f"в прозрачном фоне: {summary['err_bg_mean']}/255")
    print(f"[verify] кромка (полупрозрачная, цвет как фон): "
          f"{summary['fringe_edge_total']} px суммарно, максимум {summary['fringe_edge_max']} в кадре")
    return summary


def main():
    ap = argparse.ArgumentParser(description="Проверка результата по исходнику")
    ap.add_argument("--src", required=True, help="исходное видео")
    ap.add_argument("--out", required=True, help="папка результата с frames/")
    ap.add_argument("--bg-mode", choices=("per-frame", "global"), default="per-frame")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    run(args.src, args.out, bg_mode=args.bg_mode, limit=args.limit)


if __name__ == "__main__":
    main()

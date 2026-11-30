"""Стабилен ли фон в ролике?

Для каждого видео считает цвет фона в каждом кадре (медиана углов) и длину
разброса (L2 между минимальным и максимальным). Разброс > 25 означает, что фон
перекрашивается во времени: пайплайну нужен режим `--bg-mode per-frame`,
иначе в край подмешивается чужой фон.

Запуск:
  python bg_stability.py video/3/фон
"""
import argparse
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from bgremove import measure_background, read_video_frames  # noqa: E402

VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")
THRESHOLD = 25.0


def run(src_dir, threshold=THRESHOLD):
    files = sorted(f for f in os.listdir(src_dir) if f.lower().endswith(VIDEO_EXT))
    if not files:
        raise FileNotFoundError(f"в {src_dir} нет видео {VIDEO_EXT}")

    print(f"{'клип':<12}{'кадров':>7}{'B кадр1':>10}{'B последн':>10}{'разброс':>10}  вывод")
    unstable = []
    for f in files:
        path = os.path.join(src_dir, f)
        frames, fps, _ = read_video_frames(path)
        _, per = measure_background(frames, 60)
        rng = float(np.linalg.norm(per.max(axis=0) - per.min(axis=0)))
        h0 = "#%02X%02X%02X" % tuple(int(v) for v in per[0])
        h1 = "#%02X%02X%02X" % tuple(int(v) for v in per[-1])
        verdict = "МЕНЯЕТСЯ -> --bg-mode per-frame" if rng > threshold else "стабильный"
        if rng > threshold:
            unstable.append(f)
        print(f"{f:<12}{len(frames):>7}{h0:>10}{h1:>10}{rng:>10.1f}  {verdict}")
    return unstable


def main():
    ap = argparse.ArgumentParser(description="Проверка стабильности фона")
    ap.add_argument("src_dir", help="папка с роликами (или один файл)")
    ap.add_argument("--threshold", type=float, default=THRESHOLD)
    args = ap.parse_args()
    if os.path.isfile(args.src_dir):
        d = os.path.dirname(args.src_dir)
        unstable = run(d, args.threshold)
        return 0
    unstable = run(args.src_dir, args.threshold)
    if unstable:
        print(f"\nФон меняется в: {', '.join(unstable)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

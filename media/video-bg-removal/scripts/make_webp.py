"""Сборка анимированного WebP с альфой из RGBA PNG + проверка round-trip.

В отличие от VP9, WebP читается ffmpeg вместе с альфой, поэтому проверка
альфы здесь честная (maxdiff должен быть 0).
"""
import argparse
import os
import subprocess

import numpy as np
from PIL import Image


def run(out_dir, name=None, fps=24, lossless=True, quality=90):
    frames = os.path.join(out_dir, "frames")
    files = sorted(f for f in os.listdir(frames) if f.endswith(".png"))
    if not files:
        raise FileNotFoundError(f"нет кадров в {frames}")
    name = name or os.path.basename(os.path.normpath(out_dir))

    ref_idx = len(files) // 2
    ref = np.asarray(Image.open(os.path.join(frames, files[ref_idx])).convert("RGBA")).astype(np.int16)

    out = os.path.join(out_dir, f"{name}_alpha.webp")
    args = ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
            "-i", os.path.join(frames, "frame_%05d.png"),
            "-c:v", "libwebp_anim", "-pix_fmt", "bgra", "-loop", "0",
            "-compression_level", "6", "-preset", "picture", "-an"]
    args += ["-lossless", "1"] if lossless else ["-lossless", "0", "-quality", str(quality)]
    args += ["-f", "webp", out]
    subprocess.run(args, check=True)

    # проверка альфы: декодируем webp обратно и сравниваем с эталонным кадром
    chk = os.path.join(out_dir, "_webp_check.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out,
                    "-vf", f"select=eq(n\\,{ref_idx})", "-frames:v", "1",
                    "-pix_fmt", "rgba", chk], check=True)
    got = np.asarray(Image.open(chk).convert("RGBA")).astype(np.int16)
    d = np.abs(got[..., 3] - ref[..., 3])
    os.remove(chk)

    print(f"[webp] {os.path.basename(out)}: {os.path.getsize(out) / 1024 / 1024:.2f} МБ | "
          f"альфа maxdiff={d.max()} (должен быть 0)")
    if d.max() != 0:
        print("[webp] ВНИМАНИЕ: альфа не совпала с эталоном")
    return out


def main():
    ap = argparse.ArgumentParser(description="Анимированный WebP с альфой")
    ap.add_argument("--out", required=True, help="папка с frames/")
    ap.add_argument("--name", default=None)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--quality", type=int, default=90, help="если не lossless")
    ap.add_argument("--lossy", action="store_true", help="lossy вместо lossless")
    args = ap.parse_args()
    run(args.out, args.name, args.fps, lossless=not args.lossy, quality=args.quality)


if __name__ == "__main__":
    main()

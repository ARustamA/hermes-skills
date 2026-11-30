DEFAULT_BG = ""
"""Демо: персонаж с альфой поверх реального фона (проверка качества на практике).

Фон по умолчанию - base.webp из проекта «фоны»; путь можно задать флагом --bg.
"""
import argparse
import os
import subprocess

from PIL import Image



def run(out_dir, bg_path=None, fps=24, every=6):
    frames = os.path.join(out_dir, "frames")
    files = sorted(f for f in os.listdir(frames) if f.endswith(".png"))
    if not files:
        raise FileNotFoundError(f"нет кадров в {frames}")
    bg_path = bg_path or DEFAULT_BG
    if not os.path.exists(bg_path):
        raise FileNotFoundError(f"фон не найден: {bg_path} (задай --bg)")

    demo = os.path.join(out_dir, "demo")
    demo_frames = os.path.join(demo, "frames")
    os.makedirs(demo_frames, exist_ok=True)

    bg = Image.open(bg_path).convert("RGB")
    W, H = Image.open(os.path.join(frames, files[0])).size
    scale = max(W / bg.width, H / bg.height)
    nb = bg.resize((int(bg.width * scale + 0.5), int(bg.height * scale + 0.5)), Image.LANCZOS)
    left, top = (nb.width - W) // 2, (nb.height - H) // 2
    bg = nb.crop((left, top, left + W, top + H))

    for f in files:
        im = Image.open(os.path.join(frames, f)).convert("RGBA")
        Image.alpha_composite(bg.convert("RGBA"), im).convert("RGB").save(
            os.path.join(demo_frames, f))

    mp4 = os.path.join(demo, f"{os.path.basename(os.path.normpath(out_dir))}_on_bg.mp4")
    # цветовые метки обязательны: без них ffmpeg кодирует RGB->YUV по BT.601,
    # а плеер читает как BT.709 -> композит показывают с уехавшим цветом
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
                    "-i", os.path.join(demo_frames, "frame_%05d.png"),
                    "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                    "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                    "-color_range", "tv", "-colorspace", "bt709",
                    "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
                    mp4], check=True)
    print(f"[demo] {mp4}")
    return mp4


def main():
    ap = argparse.ArgumentParser(description="Композит персонажа на реальный фон")
    ap.add_argument("--out", required=True, help="папка с frames/")
    ap.add_argument("--bg", default=None, help="путь к фоновому изображению")
    ap.add_argument("--fps", type=int, default=24)
    args = ap.parse_args()
    run(args.out, args.bg, args.fps)


if __name__ == "__main__":
    main()

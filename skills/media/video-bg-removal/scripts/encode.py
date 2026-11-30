"""Сборка видео из RGBA PNG-секвенции.

  * <name>_alpha.webm - VP9 с альфой (основной результат)
  * <name>_green.mp4 - превью на зелёном (быстрый просмотр без альфы)

Альфа в VP9 пишется, но нативный декодер ffmpeg её НЕ читает - проверять
альфу надо в браузере (см. references/README.md).
"""
import argparse
import os
import subprocess

from PIL import Image


def run(out_dir, name=None, fps=24, make_green=True, color_matrix="bt709"):
    """out_dir: папка, содержащая frames/ с RGBA PNG. Возвращает пути."""
    frames = os.path.join(out_dir, "frames")
    files = sorted(f for f in os.listdir(frames) if f.endswith(".png"))
    if not files:
        raise FileNotFoundError(f"нет кадров в {frames}")
    name = name or os.path.basename(os.path.normpath(out_dir))
    print(f"[encode] {name}: кадров {len(files)}")

    # Матрица RGB->YUV должна совпадать с той, которую декодер применит при
    # чтении: без меток ffmpeg кодирует по BT.601, а браузер для HD читает как
    # BT.709 -> цвета уезжают (платье из синего становится серо-синим).
    # Матрица и метки ставятся явно: scale=out_color_matrix задаёт коэффициенты
    # преобразования, -colorspace/-color_primaries/-color_trc - то, что прочтёт
    # плеер.
    color_args = ["-color_range", "tv",
                  "-colorspace", color_matrix,
                  "-color_primaries", color_matrix,
                  "-color_trc", "iec61966-2-1"]

    webm = os.path.join(out_dir, f"{name}_alpha.webm")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
                    "-i", os.path.join(frames, "frame_%05d.png"),
                    "-vf", f"scale=out_color_matrix={color_matrix}:out_range=tv",
                    "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", "18", "-b:v", "0",
                    "-row-mt", "1", "-deadline", "good", "-cpu-used", "2", "-an",
                    *color_args, webm],
                   check=True)

    green_mp4 = None
    if make_green:
        green_dir = os.path.join(out_dir, "preview_green")
        os.makedirs(green_dir, exist_ok=True)
        for f in files:
            im = Image.open(os.path.join(frames, f)).convert("RGBA")
            bg = Image.new("RGBA", im.size, (0, 255, 0, 255))
            Image.alpha_composite(bg, im).convert("RGB").save(os.path.join(green_dir, f))
        green_mp4 = os.path.join(out_dir, f"{name}_green.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(fps),
                        "-i", os.path.join(green_dir, "frame_%05d.png"),
                        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                        *color_args, green_mp4],
                       check=True)

    return dict(webm=webm, green_mp4=green_mp4,
                webm_mb=round(os.path.getsize(webm) / 1024 / 1024, 2))


def main():
    ap = argparse.ArgumentParser(description="Сборка webm (с альфой) из RGBA PNG")
    ap.add_argument("--out", required=True, help="папка с frames/")
    ap.add_argument("--name", default=None, help="имя файлов (по умолчанию - имя папки)")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--no-green", action="store_true", help="не делать превью на зелёном")
    ap.add_argument("--color-matrix", default="bt709",
                    help="матрица RGB->YUV и цветовые метки: bt709 | bt601")
    args = ap.parse_args()
    r = run(args.out, args.name, args.fps, make_green=not args.no_green,
            color_matrix=args.color_matrix)
    print(f"[encode] webm: {r['webm']} ({r['webm_mb']} МБ)")
    if r["green_mp4"]:
        print(f"[encode] green: {r['green_mp4']}")


if __name__ == "__main__":
    main()

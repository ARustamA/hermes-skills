"""Проверка окружения: что нужно для работы пайплайна и чего не хватает.

Запуск: python doctor.py
Код возврата 0 - всё готово, 1 - есть проблемы (см. подсказки).
"""
import importlib
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from birefnet_runner import check_paths, comfy_root, weights_path  # noqa: E402


def main():
    ok = True

    print("== интерпретатор ==")
    print(f"python: {sys.executable}")
    print(f"version: {sys.version.split()[0]}")

    print("\n== ffmpeg ==")
    for exe in ("ffmpeg", "ffprobe"):
        p = shutil.which(exe)
        print(f"{exe}: {p or 'НЕ НАЙДЕН'}")
        if not p:
            ok = False
            print("   -> поставь ffmpeg и добавь его папку в PATH")

    print("\n== python-пакеты ==")
    for mod in ("numpy", "cv2", "PIL", "torch", "safetensors"):
        try:
            m = importlib.import_module(mod)
            print(f"{mod}: {getattr(m, '__version__', 'ok')}")
        except Exception as e:
            print(f"{mod}: ОШИБКА {e}")
            ok = False

    try:
        import torch
        if torch.cuda.is_available():
            print(f"cuda: доступна ({torch.cuda.get_device_name(0)})")
        else:
            print("cuda: НЕ доступна (работать будет, но медленно; --device cpu)")
    except Exception:
        pass

    print("\n== BiRefNet ==")
    print(f"ComfyUI root: {comfy_root()}")
    print(f"веса: {weights_path()}")
    missing = check_paths()
    if missing:
        ok = False
        for m in missing:
            print(f"ПРОБЛЕМА: {m}")
        print("   -> задай BIREFNET_COMFY_ROOT / BIREFNET_WEIGHTS (см. SKILL.md)")
    else:
        print("модель на месте")

    print("\nИТОГ:", "готово к работе" if ok else "есть проблемы (см. выше)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

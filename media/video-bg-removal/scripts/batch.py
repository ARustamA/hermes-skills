"""Пакетная обработка папки с роликами.

Для каждого видео: снять фон -> собрать webm -> посчитать QC.
В конце - сводная таблица (кайма, размытие края, стабильность).

Пример:
  python batch.py --src-dir "video/3/фон" --out-dir "video/3/out"
"""
import argparse
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bgremove  # noqa: E402
import encode  # noqa: E402
import qc_all_frames  # noqa: E402
import verify_against_source  # noqa: E402

VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")


def run(src_dir, out_dir, limit=0, reuse_alpha=False, skip_existing=False,
        fps=24, do_encode=True, do_verify=True, params=None):
    files = sorted(f for f in os.listdir(src_dir) if f.lower().endswith(VIDEO_EXT))
    if not files:
        raise FileNotFoundError(f"в {src_dir} нет видео {VIDEO_EXT}")
    os.makedirs(out_dir, exist_ok=True)
    bg_mode = (params or bgremove.DEFAULTS).get("bg_mode", "global")

    rows = []
    for i, f in enumerate(files, 1):
        name = os.path.splitext(f)[0]
        clip_out = os.path.join(out_dir, name)
        print(f"\n===== [{i}/{len(files)}] {f} =====", flush=True)
        t0 = time.time()
        try:
            if skip_existing and os.path.exists(os.path.join(clip_out, "frames")) \
                    and os.listdir(os.path.join(clip_out, "frames")):
                print("[batch] уже обработано, пропускаю", flush=True)
                qc = json.load(open(os.path.join(clip_out, "qc.json"), encoding="utf-8"))
                enc = {}
                ver = {}
            else:
                bgremove.run(os.path.join(src_dir, f), clip_out, params=params,
                             limit=limit, reuse_alpha=reuse_alpha)
                enc = encode.run(clip_out, name, fps) if do_encode else {}
                qc = qc_all_frames.run(clip_out)
                # проверка по исходнику: обратная сборка должна вернуть кадр
                ver = verify_against_source.run(os.path.join(src_dir, f), clip_out,
                                                bg_mode=bg_mode, limit=limit) \
                    if do_verify else {}
            rows.append(dict(name=name, ok=True, sec=round(time.time() - t0, 1),
                             halo=qc["halo_total"],
                             halo_edge=qc.get("halo_edge_total"),
                             edge=qc["edge_width_mean"],
                             blur=qc["blur_px_total"], jump=round(qc["alpha_max_jump"], 6),
                             err_edge=ver.get("err_edge_mean"),
                             webm_mb=enc.get("webm_mb")))
        except Exception:
            traceback.print_exc()
            rows.append(dict(name=name, ok=False, sec=round(time.time() - t0, 1),
                             halo=None, halo_edge=None, edge=None, blur=None, jump=None,
                             err_edge=None, webm_mb=None))

    print("\n===== СВОДКА =====")
    print(f"{'клип':<14}{'ок':<5}{'сек':>7}{'кайма':>9}{'край':>7}{'blur_px':>10}"
          f"{'err_edge':>10}{'скачок':>10}{'webm МБ':>9}")
    for r in rows:
        print(f"{r['name']:<14}{'да' if r['ok'] else 'НЕТ':<5}{r['sec']:>7}"
              f"{str(r['halo']):>9}{str(r['edge']):>7}{str(r['blur']):>10}"
              f"{str(r['err_edge']):>10}{str(r['jump']):>10}{str(r['webm_mb']):>9}")
    with open(os.path.join(out_dir, "batch_report.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    return rows


def main():
    ap = argparse.ArgumentParser(description="Пакетное удаление фона")
    ap.add_argument("--src-dir", required=True, help="папка с исходными роликами")
    ap.add_argument("--out-dir", required=True, help="папка результатов (по подпапке на клип)")
    ap.add_argument("--limit", type=int, default=0, help="кадров на клип (0 = все)")
    ap.add_argument("--reuse-alpha", action="store_true")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--no-encode", action="store_true", help="не собирать webm")
    ap.add_argument("--no-verify", action="store_true",
                    help="не проверять результат по исходнику")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--shrink", type=float, default=bgremove.DEFAULTS["shrink"])
    ap.add_argument("--bg-tolerance", type=float, default=bgremove.DEFAULTS["bg_tolerance"])
    ap.add_argument("--smooth-mode", choices=("median", "mean"),
                    default=bgremove.DEFAULTS["smooth_mode"])
    ap.add_argument("--bg-mode", choices=("global", "per-frame"),
                    default=bgremove.DEFAULTS["bg_mode"],
                    help="global: фон однотонный; per-frame: фон меняется цветом во времени")
    args = ap.parse_args()

    params = dict(bgremove.DEFAULTS, device=args.device, shrink=args.shrink,
                  bg_tolerance=args.bg_tolerance, smooth_mode=args.smooth_mode,
                  bg_mode=args.bg_mode)
    rows = run(args.src_dir, args.out_dir, limit=args.limit, reuse_alpha=args.reuse_alpha,
               skip_existing=args.skip_existing, fps=args.fps, do_encode=not args.no_encode,
               do_verify=not args.no_verify, params=params)
    sys.exit(0 if all(r["ok"] for r in rows) else 1)


if __name__ == "__main__":
    main()

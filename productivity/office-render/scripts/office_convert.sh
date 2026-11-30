#!/usr/bin/env bash
# office_convert.sh - LibreOffice helpers for the Hermes office skills.
#   office_convert.sh pdf    <input.office> <output.pdf>
#   office_convert.sh recalc <input.xlsx>  <output.xlsx>
#   office_convert.sh render <input.office> <output-dir> [pages] [dpi]
set -euo pipefail
SOFFICE="${SOFFICE:-soffice}"
cmd="${1:-}"; shift || true

lo_profile() { mktemp -d "${TMPDIR:-/tmp}/.lo-profile.XXXXXX"; }

case "$cmd" in
  pdf)
    in="$1"; out="$2"
    mkdir -p "$(dirname "$out")"
    prof="$(lo_profile)"
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/.lo-out.XXXXXX")"
    "$SOFFICE" -env:UserInstallation="file://$prof" --headless --norestore --nolockcheck --nodefault \
      --convert-to pdf --outdir "$tmp" "$in" >/dev/null
    mv "$tmp/$(basename "${in%.*}").pdf" "$out"
    rm -rf "$tmp" "$prof"
    head -c 5 "$out" | grep -q '%PDF-' || { echo "not a PDF: $out" >&2; exit 1; }
    echo "pdf: $out"
    ;;
  recalc)
    in="$1"; out="$2"
    mkdir -p "$(dirname "$out")"
    prof="$(lo_profile)"
    "$SOFFICE" -env:UserInstallation="file://$prof" --headless --terminate_after_init >/dev/null 2>&1 || true
    xcu="$prof/user/registrymodifications.xcu"
    if [ -f "$xcu" ]; then
      python3 - "$xcu" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
item = ('<item oor:path="/org.openoffice.Office.Calc/Formula/Load">'
        '<prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop></item>')
if "OOXMLRecalcMode" not in t:
    p.write_text(t.replace("</oor:items>", item + "</oor:items>"), encoding="utf-8")
PY
    fi
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/.lo-out.XXXXXX")"
    "$SOFFICE" -env:UserInstallation="file://$prof" --headless --norestore --nolockcheck --nodefault \
      --convert-to xlsx:"Calc MS Excel 2007 XML" --outdir "$tmp" "$in" >/dev/null
    mv "$tmp/$(basename "${in%.*}").xlsx" "$out"
    rm -rf "$tmp" "$prof"
    echo "recalc: $out"
    ;;
  render)
    in="$1"; outdir="$2"; pages="${3:-}"; dpi="${4:-110}"
    mkdir -p "$outdir"
    prof="$(lo_profile)"
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/.lo-render.XXXXXX")"
    "$SOFFICE" -env:UserInstallation="file://$prof" --headless --norestore --nolockcheck --nodefault \
      --convert-to pdf --outdir "$tmp" "$in" >/dev/null
    pdf="$tmp/$(basename "${in%.*}").pdf"
    if [ -n "$pages" ]; then
      IFS=',' read -ra pg_list <<< "$pages"
      for pg in "${pg_list[@]}"; do
        pdftoppm -png -r "$dpi" -f "$pg" -l "$pg" "$pdf" "$outdir/page"
      done
    else
      pdftoppm -png -r "$dpi" "$pdf" "$outdir/page"
    fi
    rm -rf "$tmp" "$prof"
    ls -1 "$outdir"/*.png
    ;;
  *)
    echo "usage: $0 {pdf|recalc|render} ..." >&2; exit 2 ;;
esac
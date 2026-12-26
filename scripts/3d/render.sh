#!/bin/bash
# Regenerate the populated 3D renders in docs/images/ (needs KiCad 9: kicad-cli,
# and python3). The repo board file has no 3D model references, so this builds a
# temporary copy with models injected (scripts/3d/build_board.py) and renders that.
# The design files are never modified.
#
#   docs/images/emonhp_v1_3d_top.png     top view, populated
#   docs/images/emonhp_v1_3d_bottom.png  bottom view
#   docs/images/emonhp_v1_3d_iso.png     three-quarter view
#
# usage: scripts/3d/render.sh
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
R="$(cd "$D/../.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
export KICAD9_3DMODEL_DIR="${KICAD9_3DMODEL_DIR:-/usr/share/kicad/3dmodels}"

python3 "$D/make_models.py"                 # regenerate models/*.wrl
python3 "$D/build_board.py" "$TMP/board.kicad_pcb"

kicad-cli pcb render -o "$R/docs/images/emonhp_v1_3d_top.png" --side top \
  --quality high --background opaque -w 2000 -h 2000 --zoom 0.90 --pan -0.5,0,0 \
  "$TMP/board.kicad_pcb" >/dev/null
kicad-cli pcb render -o "$R/docs/images/emonhp_v1_3d_bottom.png" --side bottom \
  --quality high --background opaque -w 2000 -h 2000 --zoom 0.90 --pan 0.5,0,0 \
  "$TMP/board.kicad_pcb" >/dev/null
kicad-cli pcb render -o "$R/docs/images/emonhp_v1_3d_iso.png" --side top \
  --quality high --background opaque -w 2000 -h 2000 --rotate 330,0,60 \
  --perspective --zoom 0.70 "$TMP/board.kicad_pcb" >/dev/null

echo "renders written to $R/docs/images/emonhp_v1_3d_*.png"

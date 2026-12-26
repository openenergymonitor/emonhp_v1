#!/bin/bash
# Regenerate the populated 3D renders in docs/images/ (needs KiCad 9: kicad-cli,
# and python3 with numpy + Pillow). The repo board file has no 3D model references,
# so this builds temporary copies with models injected (scripts/3d/build_board.py)
# and renders those. The design files are never modified.
#
# Each view is rendered twice and combined by scripts/3d/blend.py:
#   - base pass:   opaque solder mask (the board's normal colours)
#   - track pass:  translucent solder mask (EMONHP_MASK_ALPHA, default C0), which
#                  lets the copper tracks show through; blend.py transfers only
#                  the high-frequency track detail onto the base pass, so the
#                  board keeps its deep blue while the tracks show like on a
#                  real board.
#
#   docs/images/emonhp_v1_3d_top.png     top view, populated
#   docs/images/emonhp_v1_3d_bottom.png  bottom view
#   docs/images/emonhp_v1_3d_iso.png     three-quarter view
#
# env: EMONHP_MASK_ALPHA  hex alpha for the track pass (default C0; FF disables
#                     the track effect), EMONHP_TRACK_K  track strength
#                     (default 1.0), KICAD9_3DMODEL_DIR  KiCad standard models
#                     (default /usr/share/kicad/3dmodels)
#
# usage: scripts/3d/render.sh
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
R="$(cd "$D/../.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
export KICAD9_3DMODEL_DIR="${KICAD9_3DMODEL_DIR:-/usr/share/kicad/3dmodels}"
MASK_ALPHA="${EMONHP_MASK_ALPHA:-C0}"
TRACK_K="${EMONHP_TRACK_K:-1.0}"

# Some IDEs inject an incompatible libstdc++ via LD_LIBRARY_PATH, which breaks
# kicad-cli and numpy; unsetting it is a no-op on normal systems.
RUN=(env -u LD_LIBRARY_PATH)

"${RUN[@]}" python3 "$D/make_models.py"                 # regenerate models/*.wrl
"${RUN[@]}" python3 "$D/build_board.py" "$TMP/board.kicad_pcb"
EMONHP_MASK_ALPHA="$MASK_ALPHA" "${RUN[@]}" python3 "$D/build_board.py" "$TMP/board_tracks.kicad_pcb"

render_view() {
  local name="$1"; shift
  "${RUN[@]}" kicad-cli pcb render -o "$TMP/$name.base.png" --quality high \
    --background opaque -w 2000 -h 2000 "$@" "$TMP/board.kicad_pcb" >/dev/null
  "${RUN[@]}" kicad-cli pcb render -o "$TMP/$name.tracks.png" --quality high \
    --background opaque -w 2000 -h 2000 "$@" "$TMP/board_tracks.kicad_pcb" >/dev/null
  "${RUN[@]}" python3 "$D/blend.py" "$TMP/$name.base.png" "$TMP/$name.tracks.png" \
    "$R/docs/images/emonhp_v1_3d_$name.png" "$TRACK_K"
}

render_view top    --side top    --zoom 0.90 --pan -0.5,0,0
render_view bottom --side bottom --zoom 0.90 --pan 0.5,0,0
render_view iso    --side top --rotate 330,0,60 --perspective --zoom 0.70

echo "renders written to $R/docs/images/emonhp_v1_3d_*.png"

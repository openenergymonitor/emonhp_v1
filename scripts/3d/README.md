# Populated 3D renders

`render.sh` regenerates `docs/images/emonhp_v1_3d_{top,bottom,iso}.png`: renders of
the board with 3D component models placed and the copper tracks showing through
the solder mask, like on a real board. The KiCad board file in `hardware/`
deliberately carries no model references, so the script builds a **temporary
copy** with models injected and renders that — the design files are never
modified.

## How the tracks are shown

KiCad 9 stackup colours are `#RRGGBBAA`, so the solder mask has an alpha byte.
Lowering it makes the mask translucent and the tracks show through — but the
raytracer also washes out the board colour (light transmits through the mask),
and no stackup colour tweak fixes that. So each view is rendered twice:

- **base pass** — opaque mask, the board's normal colours;
- **track pass** — mask alpha `C0` (`EMONHP_MASK_ALPHA` in `build_board.py`),
  which shows the tracks but washes out the colour.

`blend.py` then transfers only the high-frequency detail (the tracks) from the
track pass onto the base pass, weighted to board-blue pixels (so the floor,
components and board edges are untouched). The board keeps its exact original
colour; only the tracks appear, as slightly darker blue lines. Track strength
is `EMONHP_TRACK_K` (default 1.0; try 1.5–2.0 for stronger tracks).

## Files

- `render.sh` — one-command regeneration (needs KiCad 9 `kicad-cli` and
  `python3` with numpy + Pillow)
- `make_models.py` — generates the custom VRML models in `models/` (geometry is
  approximated from photos of the assembled board, not manufacturer-exact)
- `models/*.wrl` — the generated models, committed for reference:
  RFM69CW module, 3.5 mm terminal block, bare Pi GPIO pins, mounting screw,
  right-angle SMA jack, tactile switch
- `build_board.py` — injects model references into a temp copy of the board;
  maps each custom footprint to a model (standard KiCad `.step` models for
  passives/SOIC/headers/USB-C, the custom `.wrl` for the rest). Also applies
  `EMONHP_MASK_ALPHA` to the mask layers for the track pass
- `blend.py` — combines the base and track passes into the final image
- `wrlgen.py` — small VRML writer (boxes, cylinders, materials)
- `sexpr.py` — minimal s-expression parser/serializer for the board file

The plug-in OLED module on J7 is not modelled (it is a separate module, like the
Raspberry Pi itself).

## Conventions discovered (worth knowing before editing)

- Footprint `(at x y θ)`: local→board is `(lx·cosθ + ly·sinθ, −lx·sinθ + ly·cosθ) + (x,y)`.
- Model node `rotate (xyz 0 0 φ)` turns the model CCW by φ in the footprint frame,
  applied first; `offset (xyz ox oy oz)` then translates by `(ox, −oy, oz)` mm
  (**Y is negated**). In KiCad 9 the translation token is `offset`, not `at`.
- Custom `.wrl` files are in inches-like units: file point `(a,b,c)` lands at
  footprint `(2.54a, −2.54b, 2.54c)`. `wrlgen.py` authors in footprint-mm and
  encodes `(X/2.54, −Y/2.54, Z/2.54)`; the Y-mirror flips triangle orientation,
  so faces are authored CW in the footprint frame (`add_mesh` reverses them).
- VRML material blocks open 3 braces (Shape/Appearance/Material) and must close
  exactly 3 — an extra `}` silently kills the whole model (no render, no error).
- `kicad-cli pcb render` frames the **board outline** only, so models overhanging
  the board edge (terminal blocks, SMA barrel) are clipped unless you zoom out and
  pan — see the `--zoom`/`--pan` values in `render.sh`. Pan is camera-space:
  positive X shifts content image-right; the bottom view mirrors X, so its pan
  sign is opposite.
- Terminal blocks are front-entry: wire chambers with clamp screws on the face
  toward the board interior, smooth top face (verified against photos).

Troubleshooting: `render.sh` already runs `kicad-cli` and `python3` with
`env -u LD_LIBRARY_PATH`, which works around tool-bundled environments (some
IDEs) that inject an incompatible libstdc++ and break both.

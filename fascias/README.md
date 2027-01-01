# emonHP enclosure fascias

Three 2 mm clear acrylic panels for the emonHP enclosure: a Raspberry Pi 4 with the
Mini Interface Board in a Lincoln Binns U-Case 1. The panels are under-surface printed
in cyan and black with a white flood.

| Connector end (Pi SD-card end) | Pi USB/Ethernet end | Top |
|---|---|---|
| ![Connector end](previews/connector_end.svg) | ![Pi ports end](previews/pi_ports_end.svg) | ![Top](previews/top.svg) |

In the previews, magenta edges are cuts and the red edge is a clear window (not cut).

| Panel | Size (mm) | Features |
|---|---|---|
| `fascia_connector_end.dxf` | 91.4 × 44.3 | 4 × Ø3.4 fixing holes, Ø7.0 antenna hole, cutouts for the temperature inputs (CN1, CN2), USB-C power and DHW input (CN3), stepped SD card slot |
| `fascia_pi_ports_end.dxf` | 91.4 × 44.3 | 4 × Ø3.4 fixing holes, 53 × 17 break-out panel held by two 1 mm tabs, over the Pi's USB and Ethernet ports |
| `fascia_top.dxf` | 74 × 85 | Ø3.6 button hole, 26.8 × 16.8 clear window over the OLED |

## Editing a panel

The DXFs and previews are made from the panel files. Don't edit them by hand.

| Panel | Panel file | Preview |
|---|---|---|
| Connector end | [connector_end.yaml](connector_end.yaml) | [previews/connector_end.svg](previews/connector_end.svg) |
| Pi USB/Ethernet end | [pi_ports_end.yaml](pi_ports_end.yaml) | [previews/pi_ports_end.svg](previews/pi_ports_end.svg) |
| Top | [top.yaml](top.yaml) | [previews/top.svg](previews/top.svg) |

Start the generator watching, then open a panel file with its preview beside it:

```
.venv/bin/python scripts/fascias/generate.py --watch
```

Each time you save, the DXFs and previews are remade and checked. A mistake in a file,
or a failed check, is reported with the item it's about, and the watcher carries on.

## Panel files

A panel file says what is cut and what is printed, using a few kinds of shape. Units
are mm, seen from outside the case, with (0, 0) at the panel's bottom-left corner.

```yaml
size: [91.4, 44.3]          # width, height
corner_radius: 3.5
background: black           # the panel's base print colour, for the preview: black or cyan

cut:                        # cut through
  - circle: {centre: [10.7, 35.7], d: 7, name: antenna}
  - rect:   {x: 19.2, y: 29.2, w: 23, h: 7.75, name: temperature}
  - path:   {points: [[29.65, 12.15], [44.9, 12.15], [44.9, 8.7], ...]}

window:                     # left clear, not printed and not cut
  - rect:   {x: 27.1, y: 39.12, w: 26.8, h: 16.8}

print:                      # printed, white unless it says colour: cyan
  - text:   {text: GND, at: [21.7, 28.6], angle: 90, align: right}
  - text:   {text: HP, at: [26.95, 4.73], style: brand, colour: cyan}
  - line:   {points: [[19.7, 21.2], [19.7, 28.2]], stroke: 0.1524}
  - circle: {centre: [40.5, 68.5], d: 6, stroke: 1.27}
  - path:   {points: [[-0.4, 44.94], [15.4, 54.42], ...]}
  - import: {file: oshw_logo.dxf, at: [78.69, 18.36], colour: cyan}
```

| Shape | Takes |
|---|---|
| `circle` | `centre: [x, y]`, `d` (diameter) |
| `rect` | `x`, `y` (bottom-left corner), `w`, `h` |
| `path` | `points`: a closed outline; the last point joins back to the first |
| `line` | `points`, `stroke`: an open line (printing only) |
| `text` | `text`, `at: [x, y]`, and optionally `style`, `angle`, `align` (printing only) |
| `import` | `file`, `at: [x, y]`: the polylines and hatches of a DXF file in `fascias/`, moved by `at` (printing only) |

Cuts and windows are circles, rects and paths. Printing can use every kind:
- **Filled or outlined:** a printed circle, rect or path is filled, unless it has a
  `stroke`, when it is drawn as an outline of that width. A circle's `d` is then
  measured to the middle of the stroke.
- **Text** is set in KiCad's stroke font.
  - `at` is its centre, or with `align: left` or `align: right`, its left or right
    end. Either way, y is the text's centre line.
  - `angle` turns it, anticlockwise in degrees: 90 reads upward.
  - `style` is a style from [text_styles.yaml](text_styles.yaml), giving the glyph
    width, height and stroke; it is `label` if not given.
  - Put text in quotes if YAML could read it as something else: `"433"`, `"ON"`,
    `"3.30"`.
- **Imported artwork:** the Open Source Hardware logo is drawn in
  [oshw_logo.dxf](oshw_logo.dxf), centred on (0, 0). Artwork drawn elsewhere can be
  placed the same way, if it is saved as polylines or hatches.

Any item can have a `name`, used in messages. Cuts that share a name are one feature:
the check for material between cuts doesn't apply between them. The break-out on the
Pi ports end is cut as two pieces named `break-out`, with 1 mm tabs between them.

## Checks

Every run checks each panel:
- **Cuts and windows:** each is at least 1.5 mm inside the panel edge. Cuts are at least
  1.5 mm apart, so there is enough acrylic between them. Down to 0.8 mm is a warning.
- **Printing:** text, lines, outlines and imported artwork stay 0.5 mm inside the panel,
  and 0.3 mm clear of cuts and windows. Filled shapes are not checked: they may bleed
  past the edge and run under a window, as the top panel's lightning band does.

The generator exits with code 1 if a check fails. `--check` checks without writing, and
also fails if a DXF or preview doesn't match its panel file. `-v` shows every
measurement.

```
python3 -m venv --system-site-packages .venv    # system site packages give KiCad's pcbnew
.venv/bin/pip install ezdxf pyyaml shapely
.venv/bin/python scripts/fascias/generate.py          # make and check
.venv/bin/python scripts/fascias/generate.py --check  # check only
```

[scripts/fascias/generate.py](../scripts/fascias/generate.py) does all of this. It needs
ezdxf, PyYAML, shapely, and KiCad's `pcbnew` Python module for the text. The DXFs are
R2000 in mm, with these layers:

| Layer | Contents |
|---|---|
| `CUT` | the outline and every cut, as closed polylines and circles |
| `WINDOW` | clear areas left unprinted |
| `ART` | white printing: filled shapes and text as hatches; lines and outlines as polylines with a width |
| `ART_CYAN` | cyan printing, the same way |

[proof/screentec_proof.pdf](proof/screentec_proof.pdf) is page 2 of the printer's approved
proof (21 January 2026), kept for reference, with the order quantities and
document metadata removed.

## How it fits together

These notes come from the fit checks that were run against the board, the case and the
proof on 2027-01-01, in commit e0c3fa0. Those checks have since been removed; they are
in the git history. Recheck these notes if a cutout moves.

- **Interface board:** it slides into the top wall slot of the case, 27.3–29.3 mm up. Its
  top surface is then 28.95–29.35 mm up the plate, and the connector cutouts start at 29.2.
  Across the plate, the SMA, USB-C and temperature cutouts are centred on their parts. The
  DHW cutout is 0.9 mm off centre from CN3, but CN3 still has 0.75 mm to spare.
- **Pi 4:** it stands on spacers on the base plate. The break-out starts 9.15 mm up, so
  the Pi's top surface must be at or below that. That means spacers of 4.95 mm or less.
- **Top panel:** it replaces the case's lid plate, in the lid slot. Its length matches the
  85 mm board.

## Check on a real assembly

The design can't settle these:

- **SMA height:** the antenna hole puts the SMA axis 6.35–6.75 mm above the interface
  board. The Ø7.0 hole leaves only 0.33 mm of clearance around a 6.35 mm thread.
- **USB-C receptacle:** if the board sits low in its 2 mm slot, the receptacle shell's
  lower edge is up to 0.25 mm below the cutout's lower edge (29.2).
- **Pi 4 ports:** the USB 3 stack clears the break-out by about 0.15 mm on one side. The
  port widths here are approximate.

## Changes from the January 2026 DXFs

The originals' names were swapped: `back.dxf` was the connector end and `frontA.dxf` the
Pi USB/Ethernet end. Before they were deleted, the generated cuts were compared with them
and differ only as listed here. The printing is now described in the panel files, and
its layout follows the proof, as described below.

- **DHW cutout:** widened from 13.25 to 13.75 mm (x 72.45–86.20), to match the proof.
- **Cut lines:** all are closed contours on layer `CUT`. In `frontA.dxf` the top-right
  corner of the outline was a wide printed stroke, not a cut line.
- **Button hole:** the top panel now has a Ø3.6 cut, as on the proof. The original had
  only a 3.26 mm circle, drawn as part of the printed rings.
- **Lightning band:** the top panel's band is now a white fill, bleeding 0.4 mm off each
  side, as on the proof. The original had only its two edge lines.
- **OLED window:** its outline is now closed. The original's left edge had a gap where the
  mountain line meets it.
- **Fixing holes:** made symmetric, at a pitch of 84.32 × 37.20. The originals were up to
  0.05 mm off.
- **Units:** the files now declare mm.
- **Text:** the text is now set in KiCad's stroke font, not Eagle's. Positions and sizes
  were fitted to the proof, which differs from the old artwork in three places, and the
  design follows the proof:
  - "DIGITAL" is white, not cyan
  - "HP" sits closer to "emon"
  - ".org" is closed up to "EnergyMonitor"
- **OSHW logo:** redrawn, in [oshw_logo.dxf](oshw_logo.dxf). It matches the old logo to
  within about 0.05 mm.

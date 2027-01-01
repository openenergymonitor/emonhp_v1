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

## The design is code

The DXFs are generated. Don't edit them by hand.

- [scripts/fascias/design.py](../scripts/fascias/design.py) defines everything on the panels:
  - **cuts:** outlines, holes, cutouts and the knockout
  - **the clear window**
  - **the printing:**
    - text (string, position, style, colour, angle, alignment)
    - separator lines and the rings round the button
    - the white lightning band
    - the Open Source Hardware logo, drawn from parameters

  It also records how the interface board, the Pi 4 and the case line up with each panel.
  The seven text styles (glyph width, height and stroke) are in `TEXT_STYLES`.
- [scripts/fascias/artwork.py](../scripts/fascias/artwork.py) renders the printing. Text is
  set in KiCad's stroke font through KiCad's `pcbnew` Python module.
- [scripts/fascias/generate.py](../scripts/fascias/generate.py) writes the three DXFs and, with
  `--svg`, the previews. The DXFs are R2000 in mm, with these layers:

  | Layer | Contents |
  |---|---|
  | `CUT` | closed cut contours |
  | `WINDOW` | clear unprinted areas |
  | `ART` | white printing: text and fills as hatches; lines, rings and logo as polylines with a width |
  | `ART_CYAN` | cyan printing, the same way |

- [scripts/fascias/validate.py](../scripts/fascias/validate.py) checks the design against its
  references (see below). It exits with code 1 if any check fails.

```
python3 -m venv --system-site-packages .venv    # system site packages give KiCad's pcbnew
.venv/bin/pip install ezdxf
.venv/bin/python scripts/fascias/generate.py --svg
.venv/bin/python scripts/fascias/validate.py          # add -v for every measurement
```

The generator needs ezdxf and KiCad's `pcbnew`. The validator needs numpy and Pillow. It
skips these checks when their inputs are missing:
- the board and text checks, without `pcbnew`
- the DXF checks, without ezdxf
- the proof checks, without `pdftoppm` (poppler-utils)

## What is checked

1. **Design:**
   - every cut lies inside its panel, with at least 1.5 mm of material to the edge and
     between cuts
   - the knockout's slot widths are checked
   - printing stays 0.5 mm inside the panel, and text and lines stay 0.3 mm clear of cuts
     and the window
2. **Proof:** the dimensions written on Screentec proof App264828 (21 January 2026, 300 of
   each panel) are recorded in `design.py` and must equal the design values. Page 2 of
   the proof, the panel artwork, is kept as [proof/screentec_proof.pdf](proof/screentec_proof.pdf):
   the printer's vector page with the order quantities and document metadata removed.
   The validator renders it and finds each panel and its magenta (cut) and red
   (window) areas. It then fits scale and offset, and checks each part of the design:
   - **Cuts and window:** position and size within 0.2 mm. A feature found in the proof
     but not in the design fails, as does the reverse.
   - **Lightning band:** sampled; it must be white inside and cyan just outside.
   - **Other printing:** each item must be found on the proof in its colour. Lines,
     rings and the logo must match within 0.2 mm. The printer set the proof's text in
     their own font, so for text the centre line and the aligned end must match within
     0.25–0.3 mm, and the length within 10%.

   On 2027-01-01 every check passed, with a fit error of about 0.03 mm.
3. **Case:** the validator checks against figures from the Lincoln Binns U-Case 1 drawing,
   recorded in `design.py` (the drawing isn't redistributable):
   - the fixing holes sit on the screw bosses, 3.5 mm in from the sides and 37.2 mm apart
     vertically
   - the plate height matches the 44.2 mm extrusion
   - the top panel fits the lid slot, which is W − 17 = 74.4 mm wide
   - every cutout is clear of the walls, base and lid
   - the 88 mm interface board fits the wall slots, which are 88.4 mm root to root
4. **Board:** the validator checks against
   [hardware/emonhp_v1.kicad_pcb](../hardware/emonhp_v1.kicad_pcb):
   - the SMA, the terminal blocks and the USB-C connector line up with their cutouts
     across the plate
   - button S1 sits under the button hole, and the OLED (placed from header J7) sits
     under the window
   - the Pi 4's USB and Ethernet ports fit within the break-out
5. **DXF:** every cut contour is closed; the cut count, outline size and printing in each
   colour match the design; and the units are mm.

## How it fits together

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
and differ only as listed here. The printing is now drawn in code and its layout follows
the proof, as described below.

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
- **OSHW logo:** drawn from parameters. It matches the old logo to within about 0.05 mm.

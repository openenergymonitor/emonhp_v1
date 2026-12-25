# emonHP Mini Interface Board – design notes

## USB-C power input

The USB-C connector (`USB0`, silk "USB PWR") feeds +5 V only to the Raspberry Pi header
(pins 2 and 4), so it powers the whole Pi stack. Its CC1/CC2 pins are not connected, so
there are no 5.1 kΩ pull-downs (Rd) to GND. The data, SBU and CC pins are all unused.

By the USB-C specification, a supply must not turn on VBUS until it sees Rd on a CC pin.
Whether a given supply works therefore depends on the supply:

- **Works:** USB-A-to-C cables (the A end always supplies 5 V), and simple fixed 5 V USB-C
  supplies that output 5 V all the time without checking CC. Many supplies do this. Boards
  in the field have been powered this way without problems.
- **May not power up:** compliant or USB-PD supplies on a C-to-C cable, such as laptop and
  phone chargers and other "smart" chargers. These leave VBUS off. Test any supply you plan
  to recommend with the board.

Possible change for a future revision: one 5.1 kΩ resistor (0603) from each CC pin to GND.
That makes the board a standard USB-C sink, and it still works with every supply that works
today.

## Conversion from Eagle to KiCad

Boards up to v1.1 (May 2025) were made from an Eagle 9.6 design. In December 2026 that design
was converted to KiCad 9. The schematic was imported with KiCad's Eagle importer. The board was
imported and then corrected so that it plots the same as Eagle's CAM job:

- Through-hole pads were enlarged to follow Eagle's restring rule (`rvPadTop = 0.4`), for
  example 1.829 mm instead of 1.676 mm on the headers.
- Eagle net-class clearances were applied: default 0.2032 mm, power and gnd 0.254 mm.
- The 0.6 mm via is left uncovered, because Eagle's via stop limit is 16 mil.
- NPTH holes got a 0.1016 mm mask expansion, and the pour minimum width was set to 0.3048 mm.
- Eagle helper layers that the CAM job did not plot (`_tsilk`, `_bsilk`) were moved to
  documentation layers.

### Check against the production Gerbers

The KiCad outputs were compared layer by layer with the Eagle CAM export of 26 May 2025.

| Output | Result |
|---|---|
| Drill (114 holes) | identical |
| Paste | identical |
| Copper pads, tracks, pour-to-track clearance | identical |
| Copper pour | KiCad also fills small GND pockets between the header rows that Eagle leaves empty (about 70 mm² per side), and thermal spokes are placed differently |
| Solder mask | within 0.7 mm² (KiCad rounds SMD mask corners by 0.1 mm) |
| Silkscreen | same items; text widths differ slightly because the two programs' vector fonts draw glyphs differently |
| Pick-and-place | same 13 parts and positions; the USB-C connector is `USB0` (it was `USB` in Eagle) |

## Known ERC/DRC items

These are inherited from the Eagle design; none comes from the conversion.

- **ERC:** 23 unused pins have no no-connect markers, and 3 power inputs have no PWR_FLAG
  symbol. These are annotation gaps; no pins are miswired. The schematic and the board match
  (0 parity errors, 0 unconnected items).
- **DRC:** every remaining error is on the USB-C footprint: 0.5 mm-pitch pads closer than the
  8–10 mil net-class clearances, shell slots drawn as milling through plated pads, solder mask
  bridges, and single-spoke thermals. A KiCad-native USB-C footprint with plated slots would
  remove these.
- The vias have a 0.076 mm (3 mil) annular ring (0.4 mm drill, 0.55 mm pad). That is within
  the project rules and was manufactured this way, but check it against your fab's minimum.

#!/bin/bash
# Regenerate the published outputs from the KiCad design (needs KiCad 9: kicad-cli).
#
#   fabrication/emonhp_v1_gerbers.zip   Gerbers (Protel extensions) + Excellon drill, for PCB fabs
#   fabrication/emonhp_v1_bom.csv       SMD assembly BOM   (JLCPCB format)
#   fabrication/emonhp_v1_cpl.csv       SMD placement list (JLCPCB format, mm, top side)
#   docs/emonhp_v1_schematic.pdf        schematic
#   docs/images/emonhp_v1_{top,bottom}.png  board renders
#
# usage: scripts/export.sh
set -euo pipefail
R="$(cd "$(dirname "$0")/.." && pwd)"
NAME=emonhp_v1
PCB="$R/hardware/$NAME.kicad_pcb"
SCH="$R/hardware/$NAME.kicad_sch"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$R/fabrication" "$R/docs/images"

# Gerbers + drill
mkdir -p "$TMP/gerbers"
kicad-cli pcb export gerbers -o "$TMP/gerbers/" --subtract-soldermask \
  -l F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,F.Paste,B.Paste,Edge.Cuts "$PCB" >/dev/null
kicad-cli pcb export drill -o "$TMP/gerbers/" --format excellon --excellon-units mm \
  --excellon-separate-th "$PCB" >/dev/null
rm -f "$R/fabrication/${NAME}_gerbers.zip"
(cd "$TMP/gerbers" && zip -q -X "$R/fabrication/${NAME}_gerbers.zip" *)

# Assembly: BOM + CPL for SMD parts (KiCad position file -> JLCPCB columns)
kicad-cli pcb export pos -o "$TMP/pos.csv" --format csv --units mm --side front --smd-only "$PCB" >/dev/null
python3 -I - "$TMP/pos.csv" "$R/fabrication/${NAME}_bom.csv" "$R/fabrication/${NAME}_cpl.csv" <<'EOF'
import csv, re, sys
pos, bom_out, cpl_out = sys.argv[1:]
rows = list(csv.DictReader(open(pos)))
natural = lambda r: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', r)]
groups = {}
for r in rows:
    groups.setdefault((r['Val'], r['Package']), []).append(r['Ref'])
with open(bom_out, 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
    for (val, pkg), refs in sorted(groups.items(), key=lambda g: natural(sorted(g[1], key=natural)[0])):
        w.writerow([val, ' '.join(sorted(refs, key=natural)), pkg, ''])
with open(cpl_out, 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for r in sorted(rows, key=lambda r: natural(r['Ref'])):
        w.writerow([r['Ref'], f"{float(r['PosX']):.2f}", f"{float(r['PosY']):.2f}",
                    r['Side'].capitalize(), f"{float(r['Rot']) % 360:.1f}"])
print(f'assembly: {len(rows)} SMD parts in {len(groups)} BOM lines')
EOF

# Schematic PDF
kicad-cli sch export pdf -o "$R/docs/${NAME}_schematic.pdf" "$SCH" >/dev/null

# Renders (colours from the board stackup, calibrated against photos for --quality basic)
for side in top bottom; do
  kicad-cli pcb render -o "$R/docs/images/${NAME}_$side.png" --side "$side" --quality basic \
    --background transparent -w 2000 -h 2000 --zoom 0.92 "$PCB" >/dev/null
done

echo "outputs written to $R/fabrication and $R/docs"

"""Inject 3D model references into a TEMPORARY copy of the board for rendering.

The repo board file intentionally carries no 3D models; this script never
modifies it. Usage:

    python3 build_board.py [output.kicad_pcb]

Output defaults to $TMPDIR/emonhp_v1_3d.kicad_pcb. Model paths written into
the copy are absolute, so re-run this after moving the repo.

Set EMONHP_MASK_ALPHA to a hex byte (e.g. C0) to also make the solder mask
translucent in the copy, so the copper tracks show through it (used for the
track-detail render pass; FF, the default, leaves the mask opaque).
"""
import os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexpr import parse, find_all, get, atom, serialize

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
REAL = os.path.join(REPO, 'hardware', 'emonhp_v1.kicad_pcb')
OUT = sys.argv[1] if len(sys.argv) > 1 else \
    os.path.join(tempfile.gettempdir(), 'emonhp_v1_3d.kicad_pcb')
M = os.environ.get('KICAD9_3DMODEL_DIR', '/usr/share/kicad/3dmodels')
MOD = os.path.join(HERE, 'models')

def model_node(path, offset=(0,0,0), rotate=(0,0,0)):
    def xyz(v): return ['xyz'] + [('ATOM', repr(float(x))) for x in v]
    return ['model', ('STR', f'"{path}"'), ['offset', xyz(offset)],
            ['scale', xyz((1,1,1))], ['rotate', xyz(rotate)]]

# footprint lib name -> (model path, offset token, rotate token).
# Offset/rotate are KiCad model-node token values: offset (ox,oy,oz) translates
# by (ox, -oy, oz) mm (Y negated) applied AFTER the rotation; rotate (0,0,phi)
# turns the model CCW by phi in the footprint frame, applied FIRST.
MAP = {
 'emonhp_v1:R0603': (f'{M}/Resistor_SMD.3dshapes/R_0603_1608Metric.step', (-0.025,0,0), (0,0,0)),
 'emonhp_v1:C0603': (f'{M}/Capacitor_SMD.3dshapes/C_0603_1608Metric.step', (-0.075,0,0), (0,0,0)),
 'emonhp_v1:SOIC127P600X155-8N': (f'{M}/Package_SO.3dshapes/SOIC-8_3.9x4.9mm_P1.27mm.step', (-0.1375,0,0), (0,0,0)),
 'emonhp_v1:1X03': (f'{M}/Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x03_P2.54mm_Vertical.step', (0,0,0), (0,0,-90)),
 'emonhp_v1:1X04': (f'{M}/Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x04_P2.54mm_Vertical.step', (0,0,0), (0,0,-90)),
 'emonhp_v1:1X13-BIG': (f'{MOD}/pins1x13.wrl', (0,0,0), (0,0,0)),
 'emonhp_v1:SCREWTERMINAL-3.5MM-3': (f'{MOD}/terminalblock.wrl', (0,0,0), (0,0,0)),
 'emonhp_v1:VALCON_CSP-USC16-TR': (f'{M}/Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step', (0,-3.69,0), (0,0,0)),
 'emonhp_v1:SMA90_DIP': (f'{MOD}/sma90.wrl', (0,0,0), (0,0,0)),
 'emonhp_v1:RFM12B_69CW': (f'{MOD}/rfm69cw.wrl', (0,0,0), (0,0,0)),
 'emonhp_v1:218259107': (f'{MOD}/switch_218259107.wrl', (0,0,0), (0,0,0)),
 'dummyfp0': (f'{MOD}/screw.wrl', (0,0,0), (0,0,0)),
 'dummyfp1': (f'{MOD}/screw.wrl', (0,0,0), (0,0,0)),
}

def head(c):
    if not isinstance(c, list) or not c: return None
    h = c[0]
    return h[1] if isinstance(h, tuple) else h

root = parse(open(REAL).read())[0]
count = 0
for fp in find_all(root, 'footprint'):
    lib = atom(fp, 1)
    if lib not in MAP: continue
    path, off, rot = MAP[lib]
    m = model_node(path, off, rot)
    for i, c in enumerate(fp):
        if head(c) == 'embedded_fonts':
            fp.insert(i, m); break
    else:
        fp.append(m)
    count += 1

MASK_ALPHA = os.environ.get('EMONHP_MASK_ALPHA', 'FF').upper()
if MASK_ALPHA != 'FF':
    if not re.fullmatch(r'[0-9A-F]{2}', MASK_ALPHA):
        sys.exit('EMONHP_MASK_ALPHA must be a hex byte, e.g. C0')
    n = 0
    for stackup in find_all(root, 'stackup'):
        for layer in stackup:
            if not isinstance(layer, list) or head(layer) != 'layer':
                continue
            if atom(layer, 1) not in ('F.Mask', 'B.Mask'):
                continue
            color = get(layer, 'color')
            tok = color[1] if color else None
            if isinstance(tok, tuple) and tok[0] == 'STR':
                inner = tok[1][1:-1]
                if re.fullmatch(r'#[0-9A-Fa-f]{8}', inner):
                    color[1] = ('STR', '"' + inner[:7] + MASK_ALPHA + '"')
                    n += 1
    print(f'mask alpha {MASK_ALPHA} applied to {n} mask layers')

open(OUT, 'w').write('\n'.join(serialize(root, 0)) + '\n')
print('injected', count, 'models ->', OUT)

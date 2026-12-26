import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wrlgen import Wrl

MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models')
os.makedirs(MODELS, exist_ok=True)

# All models authored in footprint-local mm: X/Y in board plane, Z up from board top.
# File transform handled by Wrl (file = (X/2.54, -Y/2.54, Z/2.54), winding reversed).
# Geometries are approximations matched against photos of the assembled board,
# not manufacturer-exact models. The plug-in OLED module on J7 is not modelled.

# ---------- RFM69CW module (footprint RFM12B_69CW), chip side up ----------
# Module PCB 16x16mm: local x -7.5..8.5 (pad columns), y -8..8.
# Pads: left col x=-7.5, right col x=8.5, y in {-6,-4,-2,0,2,4,6}; ANT/GND x=9.06 y=6/2.
w = Wrl()
w.material('PCB_GREEN', (0.07, 0.32, 0.14), specular=(0.05,0.05,0.05), shininess=0.2)
w.material('CHIP', (0.03, 0.03, 0.035), specular=(0.1,0.1,0.1), shininess=0.3)
w.material('SILVER', (0.62, 0.63, 0.65), specular=(0.5,0.5,0.5), shininess=0.8)
w.material('GOLD', (0.83, 0.66, 0.21), specular=(0.5,0.4,0.2), shininess=0.7)
w.material('SMD_DARK', (0.08, 0.07, 0.06), specular=(0.1,0.1,0.1), shininess=0.3)
w.material('SMD_TAN', (0.45, 0.38, 0.28), specular=(0.1,0.1,0.1), shininess=0.3)
# edge pins + solder fillets (soldered from top side)
for x in (-7.5, 8.5):
    for y in (-6, -4, -2, 0, 2, 4, 6):
        w.box('SILVER', x-0.55, x+0.55, y-0.55, y+0.55, 0.0, 1.8)
        w.box('SILVER', x-0.85, x+0.85, y-0.85, y+0.85, 0.0, 0.55)
for (x, y) in ((9.06, 6), (9.06, 2)):
    w.box('GOLD', x-0.55, x+0.55, y-0.55, y+0.55, 0.0, 1.8)
# module PCB
w.box('PCB_GREEN', -7.5, 8.5, -8.0, 8.0, 1.7, 3.3)
# RFM69 chip (QFN) slightly toward -X/-Y of centre
w.box('CHIP', -2.9, 1.6, -2.9, 1.6, 3.3, 4.2)
# 32 MHz crystal can toward +X
w.box('SILVER', 2.4, 5.9, -2.3, 0.1, 3.3, 4.0)
# small SMD components scattered per photo
for i, (cx, cy) in enumerate([(4.8,3.2),(6.2,4.5),(4.0,5.4),(2.0,6.4),(0.0,6.7),
                              (-2.0,6.5),(6.5,1.8),(3.2,-5.8),(-4.5,-4.5),(-5.8,2.5),(-3.0,5.0)]):
    mat = 'SMD_DARK' if i % 2 == 0 else 'SMD_TAN'
    w.box(mat, cx-0.8, cx+0.8, cy-0.5, cy+0.5, 3.3, 3.75)
# gold antenna feed pad at +X/+Y corner of module top
w.box('GOLD', 6.8, 8.5, 5.5, 7.5, 3.3, 3.45)
w.write(os.path.join(MODELS, 'rfm69cw.wrl'))

# ---------- 3.5mm screw terminal block (footprint SCREWTERMINAL-3.5MM-3) ----------
# Pads local (0,0),(3.5,0),(7,0). Wire-entry chambers face local -Y (inward on board,
# footprint rot 90 maps local -Y -> board -X). Housing extends outward (+Y) over board edge.
# Color sampled from photo: sRGB (78,156,133).
w = Wrl()
w.material('TEAL', (0.074, 0.34, 0.24), specular=(0.15,0.2,0.18), shininess=0.35)
w.material('DARK', (0.05, 0.08, 0.07), specular=(0.05,0.05,0.05), shininess=0.2)
w.material('SILVER', (0.62, 0.63, 0.65), specular=(0.5,0.5,0.5), shininess=0.8)
# housing: inward (chamber) face at y=-1.2, back face at y=+7.3, bottom raised 0.9mm
# Front-entry block per photos: smooth top face (no top screw holes), wire-entry
# chambers with visible clamp screws on the inward face.
w.box('TEAL', -1.75, 8.75, -1.2, 7.3, 0.9, 10.3)
for c in (0.0, 3.5, 7.0):
    # wire-entry chamber opening on inward face (proud dark box reads as opening)
    w.box('DARK', c-1.25, c+1.25, -1.32, -1.15, 1.6, 6.4)
    # clamp screw head visible inside chamber, slightly recessed vs opening
    w.box('SILVER', c-0.55, c+0.55, -1.26, -1.15, 2.6, 4.6)
    # pin through board + top-side solder fillet (visible in gap under housing)
    w.box('SILVER', c-0.4, c+0.4, -0.4, 0.4, -2.2, 1.2)
    w.cylinder('SILVER', (c, 0, 0.0), (c, 0, 0.7), 0.95, n=16)
w.write(os.path.join(MODELS, 'terminalblock.wrl'))

# ---------- bare GPIO pins protruding through board (footprint 1X13-BIG) ----------
# Pi 2x13 header pins pass through the board's holes, soldered on top. No plastic base.
# Pads local x -15.24..15.24 (2.54 pitch), y=0.
w = Wrl()
w.material('SILVER', (0.62, 0.63, 0.65), specular=(0.5,0.5,0.5), shininess=0.8)
for i in range(13):
    x = -15.24 + i * 2.54
    w.box('SILVER', x-0.35, x+0.35, -0.35, 0.35, -2.5, 6.5)
    w.cylinder('SILVER', (x, 0, 0.0), (x, 0, 0.9), 1.05, n=16)
w.write(os.path.join(MODELS, 'pins1x13.wrl'))

# ---------- mounting screw (dummyfp NPTH 2.8mm at local origin) ----------
w = Wrl()
w.material('SILVER', (0.62, 0.63, 0.65), specular=(0.5,0.5,0.5), shininess=0.8)
w.cylinder('SILVER', (0, 0, -4.0), (0, 0, 0.6), 1.3, n=20)   # shaft through board
w.cylinder('SILVER', (0, 0, 0.0), (0, 0, 2.0), 2.9, n=28)     # pan head
w.cylinder('SILVER', (0, 0, 2.0), (0, 0, 2.5), 2.2, n=24)     # head dome
w.write(os.path.join(MODELS, 'screw.wrl'))

# ---------- right-angle SMA jack (footprint SMA90_DIP) ----------
# flange sq +/-3.15 at origin; barrel along -Y y -3..-11 r~2.8; nose y~-11 r~2.3
w = Wrl()
w.material('NICKEL', (0.68, 0.69, 0.71), specular=(0.35,0.35,0.35), shininess=0.5)
w.material('GOLD', (0.83, 0.66, 0.21), specular=(0.5,0.4,0.2), shininess=0.7)
w.material('GOLD_DARK', (0.65, 0.50, 0.15), specular=(0.4,0.3,0.15), shininess=0.6)
w.material('DIELECTRIC', (0.92, 0.92, 0.90), specular=(0.1,0.1,0.1), shininess=0.3)
w.box('NICKEL', -3.15, 3.15, -3.15, 3.15, 0.0, 1.0)
w.box('NICKEL', -2.9, 2.9, -3.3, 2.4, 1.0, 4.0)
w.cylinder('GOLD', (0, -2.8, 4.3), (0, -10.9, 4.3), 2.8, n=28)
w.cylinder('GOLD_DARK', (0, -10.9, 4.3), (0, -11.15, 4.3), 2.35, n=28)
w.cylinder('DIELECTRIC', (0, -11.16, 4.3), (0, -10.2, 4.3), 1.5, n=20)
w.cylinder('GOLD', (0, -11.2, 4.3), (0, -2.8, 4.3), 0.45, n=12)
for sx in (-1, 1):
    for sy in (-1, 1):
        w.box('NICKEL', sx*2.54-0.6, sx*2.54+0.6, sy*2.54-0.6, sy*2.54+0.6, -1.8, 0.5)
w.cylinder('GOLD', (0, 0, -1.8), (0, 0, 0.5), 0.7, n=12)
w.write(os.path.join(MODELS, 'sma90.wrl'))

# ---------- tactile switch TE 2-1825910-7 (footprint 218259107) ----------
# real body = inner fab rect 6x6mm: x -3.485..2.505, y -2.995..2.995
# (outer 11x8 rect is the courtyard incl. legs); pads (2.76,+-2.25), (-3.74,+-2.25)
w = Wrl()
w.material('BLACK', (0.045, 0.045, 0.05), specular=(0.05,0.05,0.05), shininess=0.25)
w.material('BUTTON', (0.16, 0.16, 0.17), specular=(0.2,0.2,0.2), shininess=0.4)
w.material('NICKEL', (0.68, 0.69, 0.71), specular=(0.35,0.35,0.35), shininess=0.5)
w.box('BLACK', -3.485, 2.505, -2.995, 2.995, 0.0, 3.5)
w.cylinder('BUTTON', (-0.49, 0, 3.5), (-0.49, 0, 4.3), 1.7, n=24)
w.cylinder('BUTTON', (-0.49, 0, 4.3), (-0.49, 0, 4.55), 1.25, n=24)
for (px, py) in [(2.76,-2.25),(2.76,2.25),(-3.74,-2.25),(-3.74,2.25)]:
    w.box('NICKEL', px-0.5, px+0.5, py-0.5, py+0.5, -1.8, 0.4)
w.write(os.path.join(MODELS, 'switch_218259107.wrl'))
print("models written to", MODELS)

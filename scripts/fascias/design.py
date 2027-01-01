"""emonHP enclosure fascias, described in code.

Three 2 mm clear acrylic panels, under-surface printed (cyan and black with a white
flood), for a Raspberry Pi 4 with the emonHP Mini Interface Board in a Lincoln Binns
U-case:

  connector_end  end plate at the Pi's SD-card end: antenna, temperature, USB-C and
                 DHW cutouts, and the SD card slot
  pi_ports_end   end plate at the Pi's USB/Ethernet end: break-out panel over the
                 USB and Ethernet ports
  top            panel on the lid: clear window over the OLED, hole for the button

Units are mm. Each panel's origin is the bottom-left corner of its outline, as the
panel is seen from outside the case, printed side away from the viewer.

Everything is defined here: cut geometry (outline, holes, cutouts), clear windows,
and the printing (text, lines, rings, solid fills and the Open Source Hardware logo).
artwork.py renders the printing; text is set in KiCad's stroke font. Text positions
and sizes were fitted to the layout of the approved proof App264828, where the
printer set the text in their own font.
"""
from dataclasses import dataclass, field


# ---------------------------------------------------------------- feature types

@dataclass
class Circle:
    """Round hole, cut through."""
    name: str
    cx: float
    cy: float
    d: float

    def bbox(self):
        r = self.d / 2
        return (self.cx - r, self.cy - r, self.cx + r, self.cy + r)


@dataclass
class Rect:
    """Rectangular opening: cut through, or with window=True a clear unprinted area."""
    name: str
    x0: float
    y0: float
    x1: float
    y1: float
    window: bool = False

    def bbox(self):
        return (self.x0, self.y0, self.x1, self.y1)

    def points(self):
        return [(self.x0, self.y0), (self.x1, self.y0), (self.x1, self.y1), (self.x0, self.y1)]


@dataclass
class Poly:
    """Closed polygonal cutout."""
    name: str
    pts: list

    def bbox(self):
        xs = [p[0] for p in self.pts]
        ys = [p[1] for p in self.pts]
        return (min(xs), min(ys), max(xs), max(ys))

    def points(self):
        return self.pts


@dataclass
class Knockout:
    """Break-out panel: a slot cut around a rectangle, leaving tabs that hold it in.

    outer is the slot's outside edge; inner is the panel's edge (the slot's inside
    edge). Each tab is a gap in the slot, tab_w wide, centred on an x position, on
    both the top and bottom edges. The slot is cut as one closed loop per side
    piece, so with N tab positions there are N+1 loops.
    """
    name: str
    outer: tuple  # (x0, y0, x1, y1)
    inner: tuple
    tab_x: list
    tab_w: float

    def bbox(self):
        return self.outer

    def loops(self):
        ox0, oy0, ox1, oy1 = self.outer
        ix0, iy0, ix1, iy1 = self.inner
        h = self.tab_w / 2
        assert self.tab_x, 'a knockout needs at least one tab'
        cuts = [ox0] + [v for x in sorted(self.tab_x) for v in (x - h, x + h)] + [ox1]
        spans = [(cuts[i], cuts[i + 1]) for i in range(0, len(cuts), 2)]
        loops = []
        for i, (a, b) in enumerate(spans):
            if i == 0:                      # left piece: outer edge, round the end, inner edge back
                loops.append([(b, oy1), (a, oy1), (a, oy0), (b, oy0),
                              (b, iy0), (ix0, iy0), (ix0, iy1), (b, iy1)])
            elif i == len(spans) - 1:       # right piece
                loops.append([(a, oy1), (b, oy1), (b, oy0), (a, oy0),
                              (a, iy0), (ix1, iy0), (ix1, iy1), (a, iy1)])
            else:                           # between two tabs: top and bottom slots only
                loops.append([(a, oy1), (b, oy1), (b, iy1), (a, iy1)])
                loops.append([(a, iy0), (b, iy0), (b, oy0), (a, oy0)])
        return loops


@dataclass
class Fill:
    """Solid printed area (not cut): a closed polygon in a print colour. It may run
    past the panel edge, as a bleed; clear windows and cuts stay clear."""
    name: str
    pts: list
    colour: str = 'white'           # 'white' or 'cyan'

    def bbox(self):
        xs = [p[0] for p in self.pts]
        ys = [p[1] for p in self.pts]
        return (min(xs), min(ys), max(xs), max(ys))

    def points(self):
        return self.pts


@dataclass
class TextStyle:
    """KiCad stroke-font text: glyph width and height, and stroke width."""
    w: float
    h: float
    stroke: float


@dataclass
class Text:
    """Printed text. (x, y) is the anchor: the text's vertical centre, and its left
    end, centre or right end as align says, along the text's direction. angle is
    anticlockwise in degrees: 90 reads upward."""
    text: str
    x: float
    y: float
    style: str                      # key of TEXT_STYLES
    colour: str = 'white'           # 'white' or 'cyan'
    angle: float = 0
    align: str = 'center'           # 'left', 'center' or 'right'

    @property
    def name(self):
        return f'text "{self.text}"'


@dataclass
class Line:
    """Printed line, stroked."""
    name: str
    pts: list
    stroke: float
    colour: str = 'white'


@dataclass
class Ring:
    """Printed circle, stroked; d is the stroke's centre-line diameter."""
    name: str
    cx: float
    cy: float
    d: float
    stroke: float
    colour: str = 'white'


@dataclass
class OSHWLogo:
    """Open Source Hardware gear-and-keyhole logo, stroked; d is the diameter
    across the tooth tips (stroke centre line)."""
    cx: float
    cy: float
    d: float
    stroke: float
    colour: str = 'cyan'
    name: str = 'OSHW logo'


PRINT = (Fill, Text, Line, Ring, OSHWLogo)      # printed, not cut


@dataclass
class Panel:
    name: str
    title: str
    width: float
    height: float
    corner_r: float
    features: list = field(default_factory=list)
    output: str = ''            # file in fascias/


# ---------------------------------------------------------------- text styles

TEXT_STYLES = {
    'label': TextStyle(1.93, 2.02, 0.1778),       # connector labels
    'freq': TextStyle(2.21, 2.32, 0.2032),        # 433 Mhz
    'brand': TextStyle(3.82, 4.53, 0.4572),       # emon HP, end plate
    'url': TextStyle(2.46, 2.88, 0.2286),         # Open EnergyMonitor.org, end plate
    'oshw': TextStyle(1.19, 1.25, 0.1016),        # OPEN HARDWARE
    'top_brand': TextStyle(3.77, 4.32, 0.762),    # emonHP, top panel
    'top_url': TextStyle(2.38, 2.52, 0.4572),     # OpenEnergyMonitor.org, top panel
}


# ---------------------------------------------------------------- end plates

END_W, END_H = 91.40, 44.30        # proof App264828: 91.40 x 44.30 mm
END_CORNER_R = 3.5
# Case fixing holes for No. 4 self-tapping screws, symmetric about the plate.
FIX_D = 3.4
FIX_INSET_X = 3.54                 # hole pitch 84.32
FIX_INSET_Y = 3.55                 # hole pitch 37.20


def fixing_holes():
    xs = (FIX_INSET_X, END_W - FIX_INSET_X)
    ys = (FIX_INSET_Y, END_H - FIX_INSET_Y)
    return [Circle(f'fixing {i + 1}', x, y, FIX_D)
            for i, (x, y) in enumerate((x, y) for y in ys for x in xs)]


def pin_labels(x_first, pins):
    """Terminal block pin names, reading upward under a cutout, one per 3.5 mm pin,
    ending PIN_LABEL_END up."""
    return [Text(pin, x_first + 3.5 * i, PIN_LABEL_END, 'label', colour, angle=90, align='right')
            for i, (pin, colour) in enumerate(pins)]


PIN_LABEL_END = 28.60          # anchor of the pin names' upper ends (ink at 28.25)
BLOCK_PINS = [('GND', 'white'), ('DAT', 'cyan'), ('3V3', 'white')]


def separator(x, y0):
    return Line(f'separator x={x}', [(x, y0), (x, 28.20)], 0.1524)


def connector_end_printing():
    return [
        Text('433', 10.53, 29.32, 'freq'),
        Text('Mhz', 10.34, 25.86, 'freq'),
        Text('Temperature', 30.77, 38.99, 'label'),
        *pin_labels(21.70, BLOCK_PINS),          # CN2
        *pin_labels(32.70, BLOCK_PINS),          # CN1
        separator(19.70, 21.20), separator(30.70, 21.20), separator(41.70, 21.20),
        Text('USB', 50.61, 26.47, 'label'),
        Text('DHW', 79.98, 39.00, 'label'),
        *pin_labels(76.68, [('GND', 'white'), ('DIGITAL', 'white'), ('3V3', 'white')]),
        separator(73.70, 20.70), separator(85.70, 20.70),
        Text('SD CARD', 51.59, 10.72, 'label'),
        Text('Mini Interface', 69.72, 10.00, 'label', align='left'),
        Text('Board', 69.72, 6.74, 'label', align='left'),
        Text('emon', 14.90, 4.72, 'brand'),
        Text('HP', 26.95, 4.73, 'brand', 'cyan'),
    ]


# Connector cutouts start at the interface board's top surface (28.95-29.35 mm up,
# with the board in the case's top wall slot; see CASE below). The SD slot is level
# with the Pi, whose microSD socket is on its underside.
CUT_BOTTOM = 29.2

connector_end = Panel(
    name='connector_end',
    title="End plate, Pi SD-card end (interface board connectors)",
    width=END_W, height=END_H, corner_r=END_CORNER_R,
    output='fascia_connector_end.dxf',
    features=fixing_holes() + [
        Circle('antenna (SMA)', 10.70, 35.70, 7.0),
        Rect('temperature (CN2, CN1)', 19.20, CUT_BOTTOM, 42.20, CUT_BOTTOM + 7.75),
        Rect('USB-C power', 44.50, CUT_BOTTOM, 54.90, CUT_BOTTOM + 4.0),
        # 13.75 wide, placed as on proof App264828 (the January 2026 DXF had 13.25,
        # x 72.95-86.20; the printer widened it to the left)
        Rect('DHW (CN3)', 72.45, CUT_BOTTOM, 86.20, CUT_BOTTOM + 7.75),
        Poly('SD card', [(29.65, 12.15), (44.90, 12.15), (44.90, 8.70), (59.20, 8.70),
                         (59.20, 5.65), (43.90, 5.65), (43.90, 9.15), (29.65, 9.15)]),
    ] + connector_end_printing(),
)

pi_ports_end = Panel(
    name='pi_ports_end',
    title="End plate, Pi USB/Ethernet end",
    width=END_W, height=END_H, corner_r=END_CORNER_R,
    output='fascia_pi_ports_end.dxf',
    features=fixing_holes() + [
        Knockout('USB/Ethernet break-out',
                 outer=(12.70, 9.20, 65.70, 26.20),
                 inner=(13.50, 10.00, 65.00, 25.50),
                 tab_x=[48.0], tab_w=1.0),
        Text('Open', 21.59, 5.16, 'url'),
        Text('EnergyMonitor', 39.66, 5.16, 'url', 'cyan'),
        Text('.org', 56.96, 5.17, 'url'),
        OSHWLogo(78.69, 18.36, 5.73, 0.254),
        Text('OPEN', 78.88, 14.40, 'oshw'),
        Text('HARDWARE', 78.82, 12.45, 'oshw'),
    ],
)

# ---------------------------------------------------------------- top panel

top = Panel(
    name='top',
    title="Top panel (OLED window, button hole)",
    width=74.0, height=85.0, corner_r=0.0,   # proof App264828: 74 x 85 mm
    output='fascia_top.dxf',
    features=[
        Circle('button', 40.50, 68.50, 3.6),
        Rect('OLED window', 27.10, 39.12, 53.90, 55.92, window=True),  # 26.8 x 16.8
        # White lightning-bolt band across the panel, through the window. Its edges
        # are the artwork's two zigzag lines, extended 0.4 mm to bleed off each side.
        Fill('lightning band', [
            # upper edge, left to right
            (-0.4, 44.94), (15.40, 54.42), (20.90, 47.92), (26.90, 51.42),
            (35.90, 55.92), (52.40, 64.92), (61.90, 58.92), (74.4, 67.07),
            # lower edge, right to left
            (74.4, 49.92), (59.40, 42.42), (53.90, 45.42), (27.10, 42.62),
            (18.10, 39.72), (14.30, 45.02), (-0.4, 41.21),
        ]),
        Ring('button ring, inner', 40.50, 68.50, 6.0, 1.27),
        Ring('button ring, outer', 40.50, 68.50, 10.0, 1.27),
        Text('emonHP', 19.10, 15.32, 'top_brand'),
        Text('OpenEnergyMonitor.org', 28.14, 9.34, 'top_url'),
    ],
)

PANELS = [connector_end, pi_ports_end, top]


# ---------------------------------------------------------------- proof App264828

# Dimensions written on Screentec proof App264828 (21-01-26), page 2. That page is
# kept, still vector, as fascias/proof/screentec_proof.pdf, with the order
# quantity badges and the document metadata removed; validate.py renders it and
# compares.
# The design matched it on 2027-01-01 (every cut and window within 0.1 mm, the
# lightning band, and every printed item in place).
PROOF_PDF = 'proof/screentec_proof.pdf'
PROOF_CALLOUTS = {
    'connector_end': {'panel': (91.40, 44.30), 'DHW (CN3)': (13.75, 7.75)},
    'pi_ports_end': {'panel': (91.40, 44.30)},
    'top': {'panel': (74.0, 85.0), 'OLED window': (26.8, 16.8), 'button': (3.6, 3.6)},
}


# ---------------------------------------------------------------- board placement

# Where the interface board sits relative to each panel, as maps from KiCad board
# coordinates (hardware/emonhp_v1.kicad_pcb, mm, y negative upward) to panel (x, y).
# The board is centred across the case width (88 mm board, 91.4 mm plate), and its
# 85 mm length lies under the 85 mm top panel.
#   connector_end: seen from outside the SD end, the board's y runs right to left.
#   pi_ports_end:  seen from outside the USB/Ethernet end, it runs left to right.
#   top:           seen from above, panel y grows towards the connector end.
BOARD_CENTRE_Y = -42.0


def board_y_to_connector_end(y):
    """Panel x on connector_end of board coordinate y."""
    return END_W / 2 + (BOARD_CENTRE_Y - y)


def board_y_to_pi_ports_end(y):
    """Panel x on pi_ports_end of board coordinate y."""
    return END_W / 2 + (y - BOARD_CENTRE_Y)


def board_to_top(x, y):
    """Panel (x, y) on top of board coordinates (x, y)."""
    return (37.0 + (y - BOARD_CENTRE_Y), x - 5.0)


# Raspberry Pi 4 on the same coordinates: its mounting holes are the board's
# UNK_HOLE_0/1 at x = 28.5, which are Pi holes (61.5, 52.5) and (61.5, 3.5), so
#   board x = 90 - pi_x,  board y = pi_y - 76.5
def pi_to_board(px, py):
    return (90.0 - px, py - 76.5)


# Pi 4 USB and Ethernet ports at the x = 85 edge: (name, centre pi_y, width), widths
# approximate. Centres are from the Raspberry Pi 4 Model B mechanical drawing.
PI4_PORTS = [('USB 3 (pair)', 9.0, 14.7), ('USB 2 (pair)', 27.0, 14.7), ('Ethernet', 45.75, 16.0)]


# ---------------------------------------------------------------- case

# Lincoln Binns U-Case 1, from their dimensioned drawing "U-Case 1" (issue A,
# 24/07/2019; not redistributable, so not kept here). Heights are from the outside
# bottom of the case; x from its outside left. The drawing gives box width W as a
# parameter; the end plates here are W wide.
CASE = {
    'W': END_W,                     # box width = end plate width
    'H': 44.20,                     # side extrusion height
    'boss_inset_x': 3.50,           # screw boss centre from outside of side wall
    'boss_pitch_y': 37.20,          # screw bosses, centred on the height
    'screw_d': 2.84,                # No. 4 self-tapping screw, major diameter
    'wall': 3.50,                   # side wall, outside to inner face
    'slot_root': 1.50,              # PCB slots are cut into the wall to here
    'slot_h': 2.00,
    'slots': [14.9, 18.0, 21.1, 24.2, 27.3],   # PCB slot bottoms (wall comb)
    'base_inner': 2.80,             # inner face of the base plate
    'lid_inner': 41.40,             # inner face of the lid plate
    'lid_plate_w': END_W - 17.0,    # "Plate Width = W - 17": the top panel's slot
}
# The 44.3 mm plates are 0.1 mm taller than the extrusion; centred on it, a plate
# height y is case height y - PLATE_TO_CASE_Y.
PLATE_TO_CASE_Y = (END_H - CASE['H']) / 2

# Stack-up. The interface board (88 x 85 mm, 1.6 mm) slides into the top wall slot;
# the Pi stands on the base plate on spacers.
HAT_SLOT = 27.3
HAT_W = 88.0                       # across the case (board y)
HAT_T = 1.6
PI_T = 1.4

# Estimated from a photo of the 0.96 in. OLED module: centre of its active area from
# the module's header pin row, towards the board's -x.
OLED_CENTRE_FROM_HEADER = 11.0

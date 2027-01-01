"""Render the printed items of design.py into geometry, in panel coordinates (mm,
y up).

Text is set in KiCad's stroke font, through KiCad's pcbnew Python module, and comes
out as filled outlines. Rings and the Open Source Hardware logo come out as stroked
polylines: lists of (x, y, bulge) vertices, where bulge is the tangent of a quarter
of the arc's included angle, as in DXF.
"""
import math

import design

try:
    import pcbnew
except ImportError:          # text needs pcbnew; everything else works without it
    pcbnew = None

_JUSTIFY = {'left': 'GR_TEXT_H_ALIGN_LEFT', 'center': 'GR_TEXT_H_ALIGN_CENTER',
            'right': 'GR_TEXT_H_ALIGN_RIGHT'}


def text_polygons(t):
    """Outlines of a Text item: a list of closed polygons [(x, y), ...], with holes
    joined to their outlines (fractured), ready to fill."""
    if pcbnew is None:
        raise RuntimeError("text needs KiCad's pcbnew Python module")
    style = design.TEXT_STYLES[t.style]
    board = pcbnew.BOARD()
    txt = pcbnew.PCB_TEXT(board)
    txt.SetText(t.text)
    txt.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(style.w), pcbnew.FromMM(style.h)))
    txt.SetTextThickness(pcbnew.FromMM(style.stroke))
    txt.SetHorizJustify(getattr(pcbnew, _JUSTIFY[t.align]))
    txt.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    txt.SetTextAngleDegrees(t.angle)
    txt.SetPosition(pcbnew.VECTOR2I(0, 0))
    polys = pcbnew.SHAPE_POLY_SET()
    txt.TransformTextToPolySet(polys, 0, pcbnew.FromMM(0.002), pcbnew.ERROR_INSIDE)
    polys.Fracture()
    out = []
    for i in range(polys.OutlineCount()):
        o = polys.Outline(i)
        # KiCad's y grows downward
        out.append([(t.x + pcbnew.ToMM(o.CPoint(j).x), t.y - pcbnew.ToMM(o.CPoint(j).y))
                    for j in range(o.PointCount())])
    return out


def ring_polyline(r):
    """A Ring as a closed two-arc polyline."""
    rad = r.d / 2
    return [(r.cx - rad, r.cy, 1.0), (r.cx + rad, r.cy, 1.0)]


def _arc_bulge(a0, a1):
    """Bulge from angle a0 to a1 (radians; a1 < a0 runs clockwise)."""
    return math.tan((a1 - a0) / 4)


def oshw_polyline(logo):
    """Outline of the Open Source Hardware logo: a gear of 8 teeth whose bottom
    tooth is replaced by a keyhole slot into a central hole. Proportions are of
    the tip radius R."""
    R = logo.d / 2
    cx, cy = logo.cx, logo.cy
    root = 0.74 * R               # root circle
    tip_hw = 0.12 * R             # tooth half-width at the tip
    root_hw = 0.164 * R           # tooth half-width at the root
    hole = 0.325 * R              # central hole
    slot_in = 0.143 * R           # slot half-width at the hole
    slot_out = 0.314 * R          # slot half-width at the root circle

    def at(u_ang, along, across):
        ux, uy = math.cos(u_ang), math.sin(u_ang)
        return (cx + ux * along - uy * across, cy + uy * along + ux * across)

    def ang(p):
        return math.atan2(p[1] - cy, p[0] - cx)

    down = -math.pi / 2
    inner_l = at(down, math.sqrt(hole ** 2 - slot_in ** 2), -slot_in)
    inner_r = at(down, math.sqrt(hole ** 2 - slot_in ** 2), slot_in)
    outer_l = at(down, math.sqrt(root ** 2 - slot_out ** 2), -slot_out)
    outer_r = at(down, math.sqrt(root ** 2 - slot_out ** 2), slot_out)

    # Clockwise from the slot's left side round the seven teeth to its right side.
    pts = [(inner_l, 0.0)]
    prev = outer_l
    prev_ang = ang(outer_l)
    seq = []
    for k in range(7):
        phi = math.radians(-135 - 45 * k)
        r_ccw = at(phi, math.sqrt(root ** 2 - root_hw ** 2), root_hw)
        t_ccw = at(phi, math.sqrt(R ** 2 - tip_hw ** 2), tip_hw)
        t_cw = at(phi, math.sqrt(R ** 2 - tip_hw ** 2), -tip_hw)
        r_cw = at(phi, math.sqrt(root ** 2 - root_hw ** 2), -root_hw)
        seq.append((r_ccw, t_ccw, t_cw, r_cw))
    for r_ccw, t_ccw, t_cw, r_cw in seq:
        a = ang(r_ccw)
        while a > prev_ang:
            a -= 2 * math.pi
        pts.append((prev, _arc_bulge(prev_ang, a)))       # root arc, clockwise
        pts += [(r_ccw, 0.0), (t_ccw, 0.0), (t_cw, 0.0)]
        prev, prev_ang = r_cw, ang(r_cw)
        while prev_ang > a:
            prev_ang -= 2 * math.pi
    a = ang(outer_r)
    while a > prev_ang:
        a -= 2 * math.pi
    pts.append((prev, _arc_bulge(prev_ang, a)))
    pts.append((outer_r, 0.0))
    # round the hole, anticlockwise the long way over its top, back to the start
    a0 = ang(inner_r)
    a1 = ang(inner_l)
    while a1 < a0:
        a1 += 2 * math.pi
    pts.append((inner_r, _arc_bulge(a0, a1)))
    return [(p[0], p[1], b) for p, b in pts]


def flatten(pts, closed=True, step_deg=5):
    """(x, y) points along an (x, y, bulge) polyline, arcs sampled."""
    out = []
    n = len(pts)
    for i in range(n if closed else n - 1):
        x, y, b = pts[i]
        x2, y2, _ = pts[(i + 1) % n]
        out.append((x, y))
        if not b:
            continue
        theta = 4 * math.atan(b)                 # signed, positive anticlockwise
        c = math.hypot(x2 - x, y2 - y)
        if c == 0:
            continue
        nx, ny = -(y2 - y) / c, (x2 - x) / c     # left normal of the chord
        d = (c / 2) / math.tan(theta / 2)
        ccx, ccy = (x + x2) / 2 + nx * d, (y + y2) / 2 + ny * d
        r = math.hypot(x - ccx, y - ccy)
        a0 = math.atan2(y - ccy, x - ccx)
        steps = max(2, int(abs(math.degrees(theta)) / step_deg))
        out += [(ccx + r * math.cos(a0 + theta * s / steps), ccy + r * math.sin(a0 + theta * s / steps))
                for s in range(1, steps)]
    if not closed:
        out.append(pts[-1][:2])
    return out


def polyline_bbox(pts, stroke=0.0):
    """Bounding box of a closed (x, y, bulge) polyline, with its stroke."""
    f = flatten(pts)
    h = stroke / 2
    return (min(p[0] for p in f) - h, min(p[1] for p in f) - h,
            max(p[0] for p in f) + h, max(p[1] for p in f) + h)


def item_bbox(item):
    """Bounding box of any printed item, ink included."""
    if isinstance(item, design.Text):
        pts = [p for poly in text_polygons(item) for p in poly]
        return (min(p[0] for p in pts), min(p[1] for p in pts),
                max(p[0] for p in pts), max(p[1] for p in pts))
    if isinstance(item, design.Line):
        h = item.stroke / 2
        return (min(p[0] for p in item.pts) - h, min(p[1] for p in item.pts) - h,
                max(p[0] for p in item.pts) + h, max(p[1] for p in item.pts) + h)
    if isinstance(item, design.Ring):
        r = item.d / 2 + item.stroke / 2
        return (item.cx - r, item.cy - r, item.cx + r, item.cy + r)
    if isinstance(item, design.OSHWLogo):
        return polyline_bbox(oshw_polyline(item), item.stroke)
    if isinstance(item, design.Fill):
        return item.bbox()
    raise TypeError(item)

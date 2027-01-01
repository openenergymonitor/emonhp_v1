#!/usr/bin/env python3
"""Validate the fascia design (design.py) against:

  1. itself: every cut inside its panel, with enough material between cuts
  2. the Screentec proof App264828: the dimensions written on it (recorded in
     design.py) and the proof itself (fascias/proof/screentec_proof.pdf): renders
     it, finds each panel and its cut (magenta) and clear-window (red) areas, fits
     scale and offset, compares every feature's position and size, and samples
     solid fills
  3. the Lincoln Binns U-Case 1 drawing: fixing holes on the screw bosses, plate
     size, top panel in the lid slot, cutouts clear of the walls, board in the slot
  4. the board (hardware/emonhp_v1.kicad_pcb, needs KiCad's pcbnew module):
     connectors, button and OLED against the cutouts, and the Pi 4's ports
     against the break-out
  5. the generated DXFs, if ezdxf is installed: cut contours closed, features match

    python3 scripts/fascias/validate.py [--dpi 400] [--verbose]

Needs numpy and Pillow, and pdftoppm (poppler-utils) for the proof. Exits 1 if any
check fails.
"""
import argparse
import math
import os
import subprocess
import sys
import tempfile
from collections import deque

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design  # noqa: E402
from design import Circle, Rect, Knockout, Fill, Text, Line, Ring, PRINT  # noqa: E402
import artwork  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FASCIAS = os.path.join(REPO, 'fascias')
PCB = os.path.join(REPO, 'hardware', 'emonhp_v1.kicad_pcb')

RESULTS = []


def report(section, status, name, detail=''):
    RESULTS.append((section, status, name, detail))


def grade(section, name, err, tol_pass, tol_warn, detail):
    status = 'PASS' if err <= tol_pass else 'WARN' if err <= tol_warn else 'FAIL'
    report(section, status, name, detail)


def cut_shapes(panel):
    """(name, bbox, window) for each expected contour; a knockout gives one per loop."""
    out = []
    for f in panel.features:
        if isinstance(f, PRINT):
            continue
        if isinstance(f, Knockout):
            for i, loop in enumerate(f.loops()):
                xs = [p[0] for p in loop]
                ys = [p[1] for p in loop]
                out.append((f'{f.name} [{i + 1}]', (min(xs), min(ys), max(xs), max(ys)), False))
        else:
            out.append((f.name, f.bbox(), isinstance(f, Rect) and f.window))
    return out


# ---------------------------------------------------------------- 1. design

def box_gap(a, b):
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return math.hypot(dx, dy)


def _seg_dist(p, q, a, b):
    """Distance between segments pq and ab (0 if they cross)."""
    def cross(o, u, v):
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])
    d1, d2 = cross(a, b, p), cross(a, b, q)
    d3, d4 = cross(p, q, a), cross(p, q, b)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0

    def pt_seg(pt, u, v):
        ux, uy = v[0] - u[0], v[1] - u[1]
        L = ux * ux + uy * uy
        t = 0 if L == 0 else max(0, min(1, ((pt[0] - u[0]) * ux + (pt[1] - u[1]) * uy) / L))
        return math.dist(pt, (u[0] + t * ux, u[1] + t * uy))
    return min(pt_seg(p, a, b), pt_seg(q, a, b), pt_seg(a, p, q), pt_seg(b, p, q))


def box_to_feature(bb, f):
    """Distance from a box to a cut or window (0 if they overlap), by its real shape."""
    if isinstance(f, Circle):
        dx = max(bb[0] - f.cx, 0, f.cx - bb[2])
        dy = max(bb[1] - f.cy, 0, f.cy - bb[3])
        return max(0.0, math.hypot(dx, dy) - f.d / 2)
    loops = f.loops() if isinstance(f, Knockout) else [f.points()]
    box = [(bb[0], bb[1]), (bb[2], bb[1]), (bb[2], bb[3]), (bb[0], bb[3])]
    best = float('inf')
    for loop in loops:
        if any(bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3] for x, y in loop):
            return 0.0
        if any(_inside(c, loop) for c in box):
            return 0.0
        for a, b in zip(loop, loop[1:] + loop[:1]):
            for p, q in zip(box, box[1:] + box[:1]):
                best = min(best, _seg_dist(p, q, a, b))
    return best


def feature_gap(f, g):
    """Smallest material width between two features (exact for circles)."""
    if isinstance(f, Circle) and isinstance(g, Circle):
        return math.dist((f.cx, f.cy), (g.cx, g.cy)) - (f.d + g.d) / 2
    if isinstance(g, Circle):
        f, g = g, f
    if isinstance(f, Circle):
        x0, y0, x1, y1 = g.bbox()
        dx = max(x0 - f.cx, 0, f.cx - x1)
        dy = max(y0 - f.cy, 0, f.cy - y1)
        return math.hypot(dx, dy) - f.d / 2
    return box_gap(f.bbox(), g.bbox())


def check_design():
    sec = '1 design'
    MIN_WEB = 1.5       # acrylic material left between cuts, and to the edge
    for p in design.PANELS:
        feats = [f for f in p.features if not isinstance(f, PRINT)]
        cuts = [f for f in feats if not (isinstance(f, Rect) and f.window)]
        for f in feats:
            x0, y0, x1, y1 = f.bbox()
            edge = min(x0, y0, p.width - x1, p.height - y1)
            if isinstance(f, Circle) and p.corner_r:
                # to the corner arc, for holes in a corner
                for cx, cy in ((p.corner_r, p.corner_r), (p.width - p.corner_r, p.corner_r),
                               (p.corner_r, p.height - p.corner_r),
                               (p.width - p.corner_r, p.height - p.corner_r)):
                    if abs(f.cx - cx) <= p.corner_r and abs(f.cy - cy) <= p.corner_r:
                        edge = min(edge, p.corner_r - math.dist((f.cx, f.cy), (cx, cy)) - f.d / 2)
            status = 'PASS' if edge >= MIN_WEB else 'WARN' if edge > 0.8 else 'FAIL'
            report(sec, status, f'{p.name}: {f.name} to panel edge', f'{edge:.2f} mm')
        worst = None
        for i, f in enumerate(cuts):
            for g in cuts[i + 1:]:
                gap = feature_gap(f, g)
                if worst is None or gap < worst[0]:
                    worst = (gap, f.name, g.name)
        if worst:
            gap, a, b = worst
            status = 'PASS' if gap >= MIN_WEB else 'WARN' if gap > 0.8 else 'FAIL'
            report(sec, status, f'{p.name}: narrowest web between cuts', f'{gap:.2f} mm ({a} / {b})')
        for f in p.features:
            if isinstance(f, Knockout):
                ox0, oy0, ox1, oy1 = f.outer
                ix0, iy0, ix1, iy1 = f.inner
                slots = (ix0 - ox0, iy0 - oy0, ox1 - ix1, oy1 - iy1)
                ok = all(0.5 <= s <= 1.0 for s in slots)
                report(sec, 'PASS' if ok else 'WARN', f'{p.name}: {f.name} slot widths',
                       ' / '.join(f'{s:.2f}' for s in slots) + f' mm, {len(f.tab_x) * 2} tabs of {f.tab_w} mm')
        check_printing(sec, p, cuts)


def print_bbox(f):
    """Bounding box of a printed item, or None if it can't be rendered here."""
    try:
        return artwork.item_bbox(f)
    except RuntimeError:
        return None


def check_printing(sec, p, cuts):
    """Printing (fills aside) stays 0.5 mm inside the panel, text and lines stay
    0.3 mm clear of cuts and windows, and nothing uses an unknown style or colour."""
    skipped = 0
    for f in p.features:
        if not isinstance(f, PRINT) or isinstance(f, Fill):
            continue
        if f.colour not in ('white', 'cyan') or (isinstance(f, Text) and f.style not in design.TEXT_STYLES):
            report(sec, 'FAIL', f'{p.name}: {f.name}', f'unknown colour {f.colour!r} or style')
            continue
        bb = print_bbox(f)
        if bb is None:
            skipped += 1
            continue
        edge = min(bb[0], bb[1], p.width - bb[2], p.height - bb[3])
        clear = min([box_to_feature(bb, c) for c in cuts] + [99]) \
            if isinstance(f, (Text, Line)) else 99
        worst = min(edge - 0.5, clear - 0.3)
        status = 'PASS' if worst >= 0 else 'WARN' if worst >= -0.2 else 'FAIL'
        report(sec, status, f'{p.name}: {f.name} placement',
               f'{edge:.2f} mm to panel edge' + (f', {clear:.2f} mm to nearest cut' if clear < 99 else ''))
    if skipped:
        report(sec, 'INFO', f'{p.name}: {skipped} text items not checked', "no KiCad pcbnew module")


# ---------------------------------------------------------------- 2. proof

def components(mask, min_px):
    """Connected components (8-connected) of a sparse boolean mask: list of
    (x0, y0, x1, y1, count) with x1, y1 exclusive."""
    ys, xs = np.nonzero(mask)
    todo = set(zip(ys.tolist(), xs.tolist()))
    out = []
    while todo:
        start = todo.pop()
        q = deque([start])
        y0 = y1 = start[0]
        x0 = x1 = start[1]
        n = 0
        while q:
            y, x = q.popleft()
            n += 1
            y0, y1, x0, x1 = min(y0, y), max(y1, y), min(x0, x), max(x1, x)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    k = (y + dy, x + dx)
                    if k in todo:
                        todo.remove(k)
                        q.append(k)
        if n >= min_px:
            out.append((x0, y0, x1 + 1, y1 + 1, n))
    return out


def render_proof(dpi):
    pdf = os.path.join(FASCIAS, design.PROOF_PDF)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['pdftoppm', '-r', str(dpi), '-png', pdf,
                        os.path.join(tmp, 'p')], check=True)
        name = [f for f in os.listdir(tmp) if f.endswith('.png')][0]
        return np.asarray(Image.open(os.path.join(tmp, name)).convert('RGB')).astype(np.int16)


def find_panels(im, dpi):
    """Bounding boxes (px) of the end plates (black) and the top panel (cyan)."""
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    f = max(1, dpi // 50)          # find panels on a coarse grid, then refine
    black = ((r < 60) & (g < 60) & (b < 60))[::f, ::f]
    cyan = ((r < 60) & (g > 130) & (b > 190))[::f, ::f]
    big = (20 * dpi / 25.4 / f) ** 2   # at least 20 x 20 mm
    ends = sorted([c for c in components(black, big)], key=lambda c: c[1])
    tops = [c for c in components(cyan, big / 4)]
    x0 = min(c[0] for c in tops); y0 = min(c[1] for c in tops)
    x1 = max(c[2] for c in tops); y1 = max(c[3] for c in tops)
    rough = [tuple(v * f for v in c[:4]) for c in ends] + [(x0 * f, y0 * f, x1 * f, y1 * f)]
    black_full = (r < 60) & (g < 60) & (b < 60)
    cyan_full = (r < 60) & (g > 130) & (b > 190)
    ink = (r < 235) | (g < 235) | (b < 235)
    # The proof draws each panel edge with a stroke centred on it: measure the outer
    # edge of the stroke (ink) and the inner edge (fill colour) and take the middle,
    # on rows and columns that meet the panel edge in fill colour (clear of holes,
    # text and the light band).
    jobs = [(c, black_full, (0.2, 0.25, 0.3), (0.3, 0.5, 0.7)) for c in rough[:2]]
    jobs.append((rough[2], cyan_full, (0.75, 0.8, 0.85), (0.2, 0.5, 0.7)))
    refined = []
    for (x0, y0, x1, y1), fill, rows, cols in jobs:
        m = 2 * f

        def edges(line, lo, hi):
            idx = np.nonzero(line[lo:hi])[0]
            return lo + idx[0], lo + idx[-1] + 1
        xs, ys = [], []
        for mask in (fill, ink):
            xs += [edges(mask[int(y0 + t * (y1 - y0))], x0 - m, x1 + m) for t in rows]
            ys += [edges(mask[:, int(x0 + t * (x1 - x0))], y0 - m, y1 + m) for t in cols]
        refined.append((float(np.mean([a for a, _ in xs])), float(np.mean([a for a, _ in ys])),
                        float(np.mean([b for _, b in xs])), float(np.mean([b for _, b in ys]))))
    return refined[:2], refined[2]


def measure_panel(im, box, dpi):
    """Cut (magenta) and window (red) areas inside a panel box, in px."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    m = int(dpi / 25.4)
    sub = im[y0 - m:y1 + m, x0 - m:x1 + m]
    r, g, b = sub[..., 0], sub[..., 1], sub[..., 2]
    magenta = (r > 190) & (g < 80) & (b > 100)
    red = (r > 190) & (g < 80) & (b < 90)
    min_px = (0.5 * dpi / 25.4) ** 2
    found = []
    for c in components(magenta, min_px):
        found.append((c[0] + x0 - m, c[1] + y0 - m, c[2] + x0 - m, c[3] + y0 - m, False))
    for c in components(red, min_px):
        fill = c[4] / ((c[2] - c[0]) * (c[3] - c[1]))
        if fill > 0.5:     # leaders and arrows are thin
            found.append((c[0] + x0 - m, c[1] + y0 - m, c[2] + x0 - m, c[3] + y0 - m, True))
    return found


def match_panel(panel, box, found):
    """Match expected contours to found areas; fit px = s * mm + offset (y flipped).
    Returns (rms, s, pairs, unmatched_found)."""
    bx0, by0, bx1, by1 = box
    s = (bx1 - bx0) / panel.width
    tx, ty = bx0, by1

    def to_px(x, y):
        return (tx + s * x, ty - s * y)

    expected = cut_shapes(panel)
    for _ in range(3):
        pairs, used = [], set()
        for name, bb, window in expected:
            cx, cy = to_px((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
            best = None
            for i, fnd in enumerate(found):
                if fnd[4] != window or i in used:
                    continue
                d = math.dist((cx, cy), ((fnd[0] + fnd[2]) / 2, (fnd[1] + fnd[3]) / 2))
                if best is None or d < best[0]:
                    best = (d, i)
            if best and best[0] < 4 * s:
                used.add(best[1])
                pairs.append((name, bb, found[best[1]]))
        if len(pairs) < 2:
            break       # too few to fit: keep the scale from the panel outline
        # least squares for s, tx, ty over the contour centres
        A, rhs = [], []
        for _, bb, fnd in pairs:
            mx, my = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            px, py = (fnd[0] + fnd[2]) / 2, (fnd[1] + fnd[3]) / 2
            A.append([mx, 1, 0]); rhs.append(px)
            A.append([-my, 0, 1]); rhs.append(py)
        (s, tx, ty), *_ = np.linalg.lstsq(np.array(A), np.array(rhs), rcond=None)
    res = []
    for _, bb, fnd in pairs:
        mx, my = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        px, py = (fnd[0] + fnd[2]) / 2, (fnd[1] + fnd[3]) / 2
        res.append(math.dist(to_px(mx, my), (px, py)) / s)
    rms = math.sqrt(sum(r * r for r in res) / len(res)) if res else float('nan')
    unmatched = [f for i, f in enumerate(found) if i not in used]
    return rms, (s, tx, ty), pairs, unmatched


def _inside(pt, poly):
    x, y = pt
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


def _edge_dist(pt, poly):
    best = float('inf')
    for a, b in zip(poly, poly[1:] + poly[:1]):
        ax, ay = b[0] - a[0], b[1] - a[1]
        t = max(0, min(1, ((pt[0] - a[0]) * ax + (pt[1] - a[1]) * ay) / (ax * ax + ay * ay)))
        best = min(best, math.dist(pt, (a[0] + t * ax, a[1] + t * ay)))
    return best


def _flood(mask, seeds):
    """Pixels of mask connected (8-way) to any seed pixel: their bounding box
    (x0, y0, x1, y1), or None."""
    seen = set(seeds)
    q = deque(seeds)
    h, w = mask.shape
    x0 = y0 = 1 << 30
    x1 = y1 = -1
    while q:
        y, x = q.popleft()
        x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                k = (y + dy, x + dx)
                if k not in seen and 0 <= k[0] < h and 0 <= k[1] < w and mask[k]:
                    seen.add(k)
                    q.append(k)
    return None if x1 < 0 else (x0, y0, x1 + 1, y1 + 1)


def check_print_item(sec, im, panel, f, s, tx, ty, bb):
    """Find the printed item on the proof: the printing of its colour connected to
    pixels on the item itself (its box, or its circle for a ring), searching 2 mm
    around, and compare its box with the design's. Text on the proof is set in the
    printer's own font, so along the text only the aligned end is held close and
    the length may differ by up to 10 %."""
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    search = 2.0
    X0, X1 = int(tx + s * (bb[0] - search)), int(tx + s * (bb[2] + search))
    Y0, Y1 = int(ty - s * (bb[3] + search)), int(ty - s * (bb[1] - search))
    sub = (slice(Y0, Y1), slice(X0, X1))
    if f.colour == 'white':
        mask = (r[sub] > 200) & (g[sub] > 200) & (b[sub] > 200)
    else:
        mask = (r[sub] < 120) & (g[sub] > 110) & (b[sub] > 170)

    def mm(py, px):
        return ((X0 + px - tx) / s, (ty - (Y0 + py)) / s)
    seeds = []
    for py, px in zip(*np.nonzero(mask)):
        x, y = mm(py, px)
        if isinstance(f, Ring):
            on = abs(math.dist((x, y), (f.cx, f.cy)) - f.d / 2) <= f.stroke / 2 + 0.1
        else:
            on = bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]
        if on:
            seeds.append((int(py), int(px)))
    box = _flood(mask, seeds) if seeds else None
    if box is None:
        report(sec, 'FAIL', f'{panel.name}: {f.name}', f'no {f.colour} printing found there on the proof')
        return
    px0, py1 = mm(box[1], box[0])
    px1, py0 = mm(box[3], box[2])
    detail = (f'proof {px1 - px0:.2f} x {py1 - py0:.2f} at ({(px0 + px1) / 2:.2f}, {(py0 + py1) / 2:.2f}); '
              f'design {bb[2] - bb[0]:.2f} x {bb[3] - bb[1]:.2f} at ({(bb[0] + bb[2]) / 2:.2f}, {(bb[1] + bb[3]) / 2:.2f})')
    if isinstance(f, Text):
        vertical = f.angle % 180 != 0
        # (start, end) along the reading direction, and the centre across it
        d_lo, d_hi = (py0 - bb[1], py1 - bb[3]) if vertical else (px0 - bb[0], px1 - bb[2])
        if f.angle % 360 in (180, 270):
            d_lo, d_hi = d_hi, d_lo
        across = ((px0 + px1) - (bb[0] + bb[2])) / 2 if vertical else ((py0 + py1) - (bb[1] + bb[3])) / 2
        length = max(bb[3] - bb[1], py1 - py0) if vertical else max(bb[2] - bb[0], px1 - px0)
        loose = max(1.0, 0.1 * length)
        if f.align == 'left':
            err = max(abs(d_lo) / 0.3, abs(d_hi) / loose)
        elif f.align == 'right':
            err = max(abs(d_hi) / 0.3, abs(d_lo) / loose)
        else:
            err = max(abs(d_lo + d_hi) / 2 / 0.5, abs(d_lo) / loose, abs(d_hi) / loose)
        err = max(err, abs(across) / 0.25)
        detail += f'; ends {d_lo:+.2f} / {d_hi:+.2f}, across {across:+.2f} mm'
    else:
        dc = math.dist(((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), ((px0 + px1) / 2, (py0 + py1) / 2))
        err = max(dc, abs((px1 - px0) - (bb[2] - bb[0])), abs((py1 - py0) - (bb[3] - bb[1]))) / 0.2
    status = 'PASS' if err <= 1 else 'WARN' if err <= 2 else 'FAIL'
    report(sec, status, f'{panel.name}: {f.name}', detail)


def check_fill(sec, im, panel, fill, s, tx, ty):
    """Sample the proof on a 0.5 mm grid: inside the fill (clear of its edge by
    0.6 mm) it must be the fill colour; in a 0.6-3 mm margin outside it, the panel
    colour. Windows, cuts and the panel edge are skipped."""
    colours = {
        'white': lambda p: p[0] > 225 and p[1] > 225 and p[2] > 225,
        'cyan': lambda p: p[0] < 60 and p[1] > 130 and p[2] > 190,
    }
    bg = 'cyan' if panel.name == 'top' else None
    keep_out = [f.bbox() for f in panel.features if not isinstance(f, Fill)
                and not isinstance(f, PRINT)]
    poly = fill.points()
    n_in = ok_in = n_out = ok_out = 0
    for i in range(int(panel.width * 2)):
        for j in range(int(panel.height * 2)):
            x, y = i / 2, j / 2
            if min(x, y, panel.width - x, panel.height - y) < 1.0:
                continue
            if any(b[0] - 0.6 <= x <= b[2] + 0.6 and b[1] - 0.6 <= y <= b[3] + 0.6 for b in keep_out):
                continue
            d = _edge_dist((x, y), poly)
            if d < 0.6:
                continue
            px = im[int(round(ty - s * y)), int(round(tx + s * x))]
            if _inside((x, y), poly):
                n_in += 1
                ok_in += colours[fill.colour](px)
            elif d <= 3.0 and bg:
                n_out += 1
                ok_out += colours[bg](px)
    frac_in = ok_in / n_in if n_in else 0
    frac_out = ok_out / n_out if n_out else 1
    worst = min(frac_in, frac_out)
    status = 'PASS' if worst >= 0.98 else 'WARN' if worst >= 0.9 else 'FAIL'
    report(sec, status, f'{panel.name}: {fill.name} printed {fill.colour}',
           f'{frac_in:.1%} of {n_in} points inside are {fill.colour}'
           + (f', {frac_out:.1%} of {n_out} points just outside are {bg}' if bg else ''))


def check_proof(dpi):
    sec = '2 proof'
    pdf = os.path.join(FASCIAS, design.PROOF_PDF)
    if not os.path.exists(pdf):
        report(sec, 'INFO', 'proof raster checks skipped',
               f'fascias/{design.PROOF_PDF} not present')
        return
    try:
        im = render_proof(dpi)
    except (OSError, subprocess.CalledProcessError) as e:
        report(sec, 'FAIL', 'render proof PDF', str(e))
        return
    ends, top_box = find_panels(im, dpi)
    panels = {p.name: p for p in design.PANELS}
    # assign the two end plates by best fit
    a = [match_panel(panels['connector_end'], ends[0], measure_panel(im, ends[0], dpi)),
         match_panel(panels['pi_ports_end'], ends[1], measure_panel(im, ends[1], dpi))]
    b = [match_panel(panels['connector_end'], ends[1], measure_panel(im, ends[1], dpi)),
         match_panel(panels['pi_ports_end'], ends[0], measure_panel(im, ends[0], dpi))]
    score = lambda ms: sum(len(m[2]) * 100 - (m[0] if m[2] else 0) for m in ms)
    boxes = [ends[0], ends[1]] if score(a) >= score(b) else [ends[1], ends[0]]
    for panel, box in zip((panels['connector_end'], panels['pi_ports_end'], panels['top']),
                          (boxes[0], boxes[1], top_box)):
        found = measure_panel(im, box, dpi)
        m = match_panel(panel, box, found)
        rms, (s, tx, ty), pairs, unmatched = m
        w = (box[2] - box[0]) / s
        h = (box[3] - box[1]) / s
        err = max(abs(w - panel.width), abs(h - panel.height))
        grade(sec, f'{panel.name}: panel size', err, 0.3, 0.6,
              f'proof {w:.2f} x {h:.2f}, design {panel.width:.2f} x {panel.height:.2f} mm')
        matched = {n for n, _, _ in pairs}
        for name, bb, window in cut_shapes(panel):
            if name not in matched:
                report(sec, 'FAIL', f'{panel.name}: {name}', 'not found in proof')
        for name, bb, fnd in pairs:
            fx0, fx1 = (fnd[0] - tx) / s, (fnd[2] - tx) / s
            fy0, fy1 = (ty - fnd[3]) / s, (ty - fnd[1]) / s
            dc = math.dist(((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), ((fx0 + fx1) / 2, (fy0 + fy1) / 2))
            dw = (fx1 - fx0) - (bb[2] - bb[0])
            dh = (fy1 - fy0) - (bb[3] - bb[1])
            grade(sec, f'{panel.name}: {name}', max(dc, abs(dw), abs(dh)), 0.2, 0.4,
                  f'proof {fx1 - fx0:.2f} x {fy1 - fy0:.2f} at ({(fx0 + fx1) / 2:.2f}, {(fy0 + fy1) / 2:.2f}); '
                  f'design {bb[2] - bb[0]:.2f} x {bb[3] - bb[1]:.2f} at ({(bb[0] + bb[2]) / 2:.2f}, {(bb[1] + bb[3]) / 2:.2f}); '
                  f'centre off {dc:.2f}, size off {dw:+.2f} / {dh:+.2f} mm')
        for fnd in unmatched:
            fx0, fy0 = (fnd[0] - tx) / s, (ty - fnd[3]) / s
            kind = 'window' if fnd[4] else 'cut'
            report(sec, 'FAIL', f'{panel.name}: {kind} in proof not in design',
                   f'{(fnd[2] - fnd[0]) / s:.2f} x {(fnd[3] - fnd[1]) / s:.2f} at ({fx0:.2f}, {fy0:.2f})')
        report(sec, 'INFO', f'{panel.name}: fit', f'{len(pairs)} features, rms {rms:.3f} mm, '
               f'{s / dpi * 25.4 * 100:.1f}% of full size on the proof')
        for f in panel.features:
            if isinstance(f, Fill):
                check_fill(sec, im, panel, f, s, tx, ty)
            elif isinstance(f, PRINT):
                bb = print_bbox(f)
                if bb is not None:
                    check_print_item(sec, im, panel, f, s, tx, ty, bb)


def check_callouts():
    """Dimensions written on the proof, as recorded in design.PROOF_CALLOUTS."""
    sec = '2 proof'
    panels = {p.name: p for p in design.PANELS}
    for pname, items in design.PROOF_CALLOUTS.items():
        p = panels[pname]
        for key, (cw, ch) in items.items():
            if key == 'panel':
                dw, dh = p.width, p.height
            else:
                f = next((f for f in p.features if f.name == key), None)
                if f is None:
                    report(sec, 'FAIL', f'{pname}: proof callout {key}', 'no such feature in design')
                    continue
                x0, y0, x1, y1 = f.bbox()
                dw, dh = x1 - x0, y1 - y0
            err = max(abs(dw - cw), abs(dh - ch))
            grade(sec, f'{pname}: proof callout {key}', err, 0.01, 0.1,
                  f'proof says {cw} x {ch}, design {dw:.2f} x {dh:.2f} mm')


# ---------------------------------------------------------------- 3. case

def check_case():
    sec = '3 case'
    C = design.CASE
    W = C['W']
    clear = (design.FIX_D - C['screw_d']) / 2
    for p in (design.connector_end, design.pi_ports_end):
        for f in (f for f in p.features if f.name.startswith('fixing')):
            bx = C['boss_inset_x'] if f.cx < W / 2 else W - C['boss_inset_x']
            by = C['H'] / 2 + (C['boss_pitch_y'] / 2) * (1 if f.cy > design.END_H / 2 else -1)
            err = math.dist((f.cx, f.cy - design.PLATE_TO_CASE_Y), (bx, by))
            grade(sec, f'{p.name}: {f.name} on screw boss', err, clear * 0.5, clear,
                  f'off by {err:.2f} mm; hole clears the screw by {clear:.2f} mm radially')
    grade(sec, 'end plate height vs extrusion', abs(design.END_H - C['H']), 0.15, 0.3,
          f'plate {design.END_H}, extrusion {C["H"]} mm')
    gap = (C['lid_plate_w'] - design.top.width) / 2
    report(sec, 'PASS' if 0.05 <= gap <= 0.5 else 'WARN' if gap >= 0 else 'FAIL',
           'top panel width in the lid slot', f'{design.top.width} in W-17 = {C["lid_plate_w"]:.2f} mm, '
           f'{gap:.2f} mm each side')
    slot_w = W - 2 * C['slot_root']
    report(sec, 'PASS' if design.HAT_W <= slot_w - 0.1 else 'FAIL', 'interface board width in wall slots',
           f'board {design.HAT_W:.2f}, slot root to root {slot_w:.2f} mm')
    report(sec, 'PASS' if design.HAT_SLOT in C['slots'] else 'FAIL', 'interface board slot',
           f'slot {design.HAT_SLOT}-{design.HAT_SLOT + C["slot_h"]} mm up')
    # cutouts must fall inside the case opening (inside the walls, base and lid)
    for p in (design.connector_end, design.pi_ports_end):
        for f in p.features:
            if f.name.startswith('fixing') or isinstance(f, PRINT):
                continue
            x0, y0, x1, y1 = f.bbox()
            y0 -= design.PLATE_TO_CASE_Y
            y1 -= design.PLATE_TO_CASE_Y
            margin = min(x0 - C['wall'], W - C['wall'] - x1, y0 - C['base_inner'], C['lid_inner'] - y1)
            report(sec, 'PASS' if margin >= 0 else 'FAIL', f'{p.name}: {f.name} inside case opening',
                   f'{margin:.2f} mm clear of walls, base and lid')


# ---------------------------------------------------------------- 4. board

def check_board():
    sec = '4 board'
    try:
        import pcbnew
    except ImportError:
        report(sec, 'INFO', 'board checks skipped', "KiCad's pcbnew Python module not found")
        return
    b = pcbnew.LoadBoard(PCB)
    mm = pcbnew.ToMM

    def pads(ref):
        f = b.FindFootprintByReference(ref)
        return {p.GetNumber(): (mm(p.GetPosition().x), mm(p.GetPosition().y)) for p in f.Pads()}

    class Missing(Exception):
        pass

    def feat(panel, name):
        for f in panel.features:
            if f.name.startswith(name):
                return f
        raise Missing(f'{panel.name}: no feature named {name!r}')

    bb = b.GetBoardEdgesBoundingBox()
    width_y = mm(bb.GetHeight()) - 0.2     # edge cut line width
    report(sec, 'PASS' if abs(width_y - design.HAT_W) < 0.05 else 'FAIL', 'board size across case',
           f'{width_y:.2f} mm (design.HAT_W {design.HAT_W})')
    centre_y = (mm(bb.GetTop()) + mm(bb.GetBottom())) / 2
    report(sec, 'PASS' if abs(centre_y - design.BOARD_CENTRE_Y) < 0.05 else 'FAIL', 'board centre line',
           f'y = {centre_y:.2f} (design {design.BOARD_CENTRE_Y})')
    thick = mm(b.GetDesignSettings().GetBoardThickness())
    report(sec, 'PASS' if abs(thick - design.HAT_T) < 0.01 else 'FAIL', 'board thickness', f'{thick} mm')

    ce = design.connector_end
    to_ce = design.board_y_to_connector_end

    def connector_end_checks():
        # antenna: SMA centre pin
        sma = pads('SMA0')['ANTENNA']
        ant = feat(ce, 'antenna')
        err = abs(to_ce(sma[1]) - ant.cx)
        grade(sec, 'SMA centred on antenna hole (across)', err, 0.2, 0.5,
              f'SMA at x {to_ce(sma[1]):.2f}, hole at {ant.cx:.2f} mm')

        def span_in(refs, name, body=10.5):
            """Terminal blocks (3 x 3.5 mm pitch, body about 10.5 mm) inside a cutout."""
            xs = []
            for ref in refs:
                p = pads(ref)
                c = (p['1'][1] + p['3'][1]) / 2
                xs += [to_ce(c) - body / 2, to_ce(c) + body / 2]
            f = feat(ce, name)
            lo, hi = min(xs), max(xs)
            margin = min(lo - f.x0, f.x1 - hi)
            centre = abs((lo + hi) / 2 - (f.x0 + f.x1) / 2)
            status = 'PASS' if margin >= 0.1 else 'WARN' if margin >= 0 else 'FAIL'
            report(sec, status, f'{"+".join(refs)} in {name} cutout',
                   f'blocks {lo:.2f}-{hi:.2f}, cutout {f.x0:.2f}-{f.x1:.2f}, margin {margin:.2f}, '
                   f'off centre {centre:.2f} mm')

        span_in(['CN2', 'CN1'], 'temperature')
        span_in(['CN3'], 'DHW')
        usb = pads('USB0')
        shell = [v for k, v in usb.items() if k.startswith('S')]
        uy = sum(p[1] for p in shell) / len(shell)
        uf = feat(ce, 'USB-C')
        err = abs(to_ce(uy) - (uf.x0 + uf.x1) / 2)
        grade(sec, 'USB-C centred in its cutout (across)', err, 0.2, 0.5,
              f'receptacle x {to_ce(uy):.2f}, cutout centre {(uf.x0 + uf.x1) / 2:.2f} mm; '
              f'cutout {uf.x1 - uf.x0:.2f} wide for an 8.94 mm shell')

        # heights, from the case slot the board sits in
        hat_top = [design.HAT_SLOT + design.HAT_T + design.PLATE_TO_CASE_Y,
                   design.HAT_SLOT + design.CASE['slot_h'] + design.PLATE_TO_CASE_Y]
        tf = feat(ce, 'temperature')
        report(sec, 'INFO', 'board top surface on the end plate',
               f'{hat_top[0]:.2f}-{hat_top[1]:.2f} mm up (board low or high in its 2 mm slot); '
               f'connector cutouts start at {tf.y0:.2f}')
        report(sec, 'INFO', 'USB-C receptacle (3.26 mm shell on the board top) vs cutout',
               f'shell {hat_top[0]:.2f}-{hat_top[0] + 3.26:.2f} to {hat_top[1]:.2f}-{hat_top[1] + 3.26:.2f}, '
               f'cutout {uf.y0:.2f}-{uf.y1:.2f} mm')
        report(sec, 'INFO', 'SMA axis height needed for the antenna hole',
               f'{ant.cy - hat_top[1]:.2f}-{ant.cy - hat_top[0]:.2f} mm above the board; '
               f'the 7.0 hole clears a 6.35 thread by {(ant.d - 6.35) / 2:.2f} mm radially')

    def top_checks():
        # top panel: button and OLED
        s1 = pads('S1')
        ax = sum(p[0] for p in s1.values()) / 4
        ay = sum(p[1] for p in s1.values()) / 4
        hx, hy = design.board_to_top(ax, ay)
        btn = feat(design.top, 'button')
        err = math.dist((hx, hy), (btn.cx, btn.cy))
        grade(sec, 'S1 actuator under the button hole', err, 0.3, 0.6,
              f'actuator at ({hx:.2f}, {hy:.2f}), hole at ({btn.cx:.2f}, {btn.cy:.2f}), off {err:.2f} mm')
        j7 = pads('J7')
        jx = sum(p[0] for p in j7.values()) / 4
        jy = sum(p[1] for p in j7.values()) / 4
        ox, oy = design.board_to_top(jx - design.OLED_CENTRE_FROM_HEADER, jy)
        win = feat(design.top, 'OLED window')
        wx, wy = (win.x0 + win.x1) / 2, (win.y0 + win.y1) / 2
        err = math.dist((ox, oy), (wx, wy))
        grade(sec, 'OLED (J7) centred in the window', err, 0.6, 1.2,
              f'OLED about ({ox:.2f}, {oy:.2f}), window centre ({wx:.2f}, {wy:.2f}), off {err:.2f} mm '
              f'(OLED position estimated from J7)')

    def pi_checks():
        # Pi 4 ports in the break-out
        ko = feat(design.pi_ports_end, 'USB/Ethernet')
        ox0, _, ox1, _ = ko.outer
        xs = []
        for name, py, w in design.PI4_PORTS:
            _, by = design.pi_to_board(85.0, py)
            x = design.board_y_to_pi_ports_end(by)
            xs += [x - w / 2, x + w / 2]
        lo, hi = min(xs), max(xs)
        margin = min(lo - ox0, ox1 - hi)
        report(sec, 'PASS' if margin >= 0.1 else 'WARN' if margin >= 0 else 'FAIL',
               'Pi 4 USB/Ethernet ports in the break-out (across)',
               f'ports {lo:.2f}-{hi:.2f}, opening {ox0:.2f}-{ox1:.2f}, margin {margin:.2f} mm '
               f'(port widths approximate)')
        pi_top_max = ko.outer[1] - design.PLATE_TO_CASE_Y
        report(sec, 'INFO', 'Pi 4 height implied by the break-out',
               f'opening starts {pi_top_max:.2f} mm up: Pi top surface at or below that, i.e. spacers '
               f'of {pi_top_max - design.PI_T - design.CASE["base_inner"]:.2f} mm or less on the base plate; '
               f'16 mm USB stacks then reach {pi_top_max + 16:.2f} of {ko.outer[3] - design.PLATE_TO_CASE_Y:.2f}')

    for sub in (connector_end_checks, top_checks, pi_checks):
        try:
            sub()
        except Missing as e:
            report(sec, 'FAIL', 'board check', str(e))


# ---------------------------------------------------------------- 5. DXF

def check_dxf():
    sec = '5 dxf'
    try:
        import ezdxf
    except ImportError:
        report(sec, 'INFO', 'DXF checks skipped', 'ezdxf not installed')
        return
    for p in design.PANELS:
        path = os.path.join(FASCIAS, p.output)
        if not os.path.exists(path):
            report(sec, 'FAIL', f'{p.output}', 'missing: run generate.py')
            continue
        doc = ezdxf.readfile(path)
        msp = doc.modelspace()
        cut = msp.query('*[layer=="CUT"]')
        open_ = [e for e in cut if e.dxftype() == 'LWPOLYLINE' and not e.closed]
        other = [e for e in cut if e.dxftype() not in ('LWPOLYLINE', 'CIRCLE')]
        report(sec, 'PASS' if not open_ and not other else 'FAIL', f'{p.output}: cut contours closed',
               f'{len(cut)} contours, {len(open_)} open, {len(other)} other entities')
        n_expected = 1 + len([s for s in cut_shapes(p) if not s[2]])
        report(sec, 'PASS' if len(cut) == n_expected else 'FAIL', f'{p.output}: cut count matches design',
               f'{len(cut)} in DXF, {n_expected} in design (outline included)')
        from ezdxf import bbox as ebbox
        ext = ebbox.extents(cut)
        err = max(abs(ext.extmin.x), abs(ext.extmin.y), abs(ext.extmax.x - p.width), abs(ext.extmax.y - p.height))
        report(sec, 'PASS' if err < 0.01 else 'FAIL', f'{p.output}: outline {p.width} x {p.height}',
               f'extents {ext.size.x:.3f} x {ext.size.y:.3f} mm')
        for layer, colour in (('ART', 'white'), ('ART_CYAN', 'cyan')):
            mine = [f for f in p.features if isinstance(f, PRINT) and f.colour == colour]
            n_hatch = sum(isinstance(f, (Fill, Text)) for f in mine)
            n_poly = len(mine) - n_hatch
            got_hatch = len(msp.query(f'HATCH[layer=="{layer}"]'))
            got_poly = len(msp.query(f'LWPOLYLINE[layer=="{layer}"]'))
            if mine or got_hatch or got_poly:
                ok = (got_hatch, got_poly) == (n_hatch, n_poly)
                report(sec, 'PASS' if ok else 'FAIL', f'{p.output}: {colour} printing',
                       f'{got_hatch} hatches and {got_poly} polylines on {layer}; design has '
                       f'{n_hatch} fills and texts, {n_poly} lines, rings and logos')
        units = doc.header.get('$INSUNITS', 0)
        report(sec, 'PASS' if units == 4 else 'WARN', f'{p.output}: units mm', f'$INSUNITS = {units}')


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dpi', type=int, default=400, help='proof render resolution (default 400)')
    ap.add_argument('--verbose', '-v', action='store_true', help='show details for passing checks too')
    args = ap.parse_args()

    check_design()
    check_proof(args.dpi)
    check_callouts()
    check_case()
    check_board()
    check_dxf()

    section = None
    for sec, status, name, detail in RESULTS:
        if sec != section:
            section = sec
            print(f'\n== {sec}')
        show = detail if (args.verbose or status != 'PASS') else ''
        print(f'  {status:4}  {name}' + (f'\n          {show}' if show else ''))
    counts = {k: sum(1 for r in RESULTS if r[1] == k) for k in ('PASS', 'WARN', 'FAIL', 'INFO')}
    print(f'\n{counts["PASS"]} pass, {counts["WARN"]} warn, {counts["FAIL"]} fail, {counts["INFO"]} info')
    sys.exit(1 if counts['FAIL'] else 0)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Generate the emonHP fascia DXFs from design.py.

    python3 scripts/fascias/generate.py [--svg]

Writes fascias/fascia_*.dxf (DXF R2000, units mm) with these layers:

  CUT       through cuts: outline, holes, cutouts, knockout slots (closed polylines
            and circles)
  WINDOW    clear areas left unprinted (not cut)
  ART       printing in white: text and solid fills as hatches, lines, rings and
            logo as polylines with a width
  ART_CYAN  printing in cyan, the same way

With --svg it also writes a preview fascias/previews/<panel>.svg of each panel,
in the style of the printer's proof.
Needs ezdxf (pip install ezdxf), and KiCad's pcbnew Python module for the text.
"""
import argparse
import math
import os
import sys

import ezdxf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import design  # noqa: E402
import artwork  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
FASCIAS = os.path.join(REPO, 'fascias')
LAYER = {'white': 'ART', 'cyan': 'ART_CYAN'}


def outline_points(p):
    """Outline as (x, y, bulge) vertices of a closed polyline, anticlockwise."""
    w, h, r = p.width, p.height, p.corner_r
    if r <= 0:
        return [(0, 0, 0), (w, 0, 0), (w, h, 0), (0, h, 0)]
    b = math.tan(math.radians(90) / 4)      # bulge of a 90 degree arc
    return [(r, 0, 0), (w - r, 0, b), (w, r, 0), (w, h - r, b),
            (w - r, h, 0), (r, h, b), (0, h - r, 0), (0, r, b)]


def build(panel):
    doc = ezdxf.new('R2000', setup=False)
    doc.units = ezdxf.units.MM
    doc.header['$INSUNITS'] = 4
    doc.header['$MEASUREMENT'] = 1
    for name, colour in (('CUT', 1), ('WINDOW', 3), ('ART', 7), ('ART_CYAN', 4)):
        doc.layers.add(name, color=colour)
    msp = doc.modelspace()
    cut = {'layer': 'CUT'}

    msp.add_lwpolyline(outline_points(panel), format='xyb', close=True, dxfattribs=cut)
    for f in panel.features:
        if isinstance(f, design.Circle):
            msp.add_circle((f.cx, f.cy), f.d / 2, dxfattribs=cut)
        elif isinstance(f, design.Rect):
            layer = 'WINDOW' if f.window else 'CUT'
            msp.add_lwpolyline(f.points(), close=True, dxfattribs={'layer': layer})
        elif isinstance(f, design.Poly):
            msp.add_lwpolyline(f.points(), close=True, dxfattribs=cut)
        elif isinstance(f, design.Knockout):
            for loop in f.loops():
                msp.add_lwpolyline(loop, close=True, dxfattribs=cut)
        elif isinstance(f, design.Fill):
            hatch = msp.add_hatch(dxfattribs={'layer': LAYER[f.colour]})
            hatch.paths.add_polyline_path(f.points(), is_closed=True)
        elif isinstance(f, design.Text):
            hatch = msp.add_hatch(dxfattribs={'layer': LAYER[f.colour]})
            for poly in artwork.text_polygons(f):
                hatch.paths.add_polyline_path(poly, is_closed=True)
        elif isinstance(f, design.Line):
            msp.add_lwpolyline(f.pts, dxfattribs={'layer': LAYER[f.colour], 'const_width': f.stroke})
        elif isinstance(f, design.Ring):
            msp.add_lwpolyline(artwork.ring_polyline(f), format='xyb', close=True,
                               dxfattribs={'layer': LAYER[f.colour], 'const_width': f.stroke})
        elif isinstance(f, design.OSHWLogo):
            msp.add_lwpolyline(artwork.oshw_polyline(f), format='xyb', close=True,
                               dxfattribs={'layer': LAYER[f.colour], 'const_width': f.stroke})
        else:
            raise TypeError(f'unknown feature {f!r}')
    return doc


def _path(points, closed):
    """SVG path data for (x, y, bulge) vertices, in panel coordinates (y up)."""
    def arc(p, q, b):
        theta = 4 * math.atan(b)
        chord = math.dist(p[:2], q[:2])
        if chord == 0:
            return ''
        r = chord / (2 * abs(math.sin(theta / 2)))
        return f' A {r:.4f} {r:.4f} 0 {int(abs(theta) > math.pi)} {int(b > 0)} {q[0]:.4f} {q[1]:.4f}'
    d = f'M {points[0][0]:.4f} {points[0][1]:.4f}'
    segs = list(zip(points, points[1:] + (points[:1] if closed else [])))
    for p, q in segs:
        d += arc(p, q, p[2]) if p[2] else f' L {q[0]:.4f} {q[1]:.4f}'
    return d + (' Z' if closed else '')


def write_svg(panel, doc, path):
    """Preview in the style of the printer's proof: panel colour, printed artwork,
    cuts as holes edged in magenta, clear windows edged in red."""
    m = 2.0
    w, h = panel.width, panel.height
    bg = '#00aeef' if panel.name == 'top' else '#111111'
    art_colour = {'ART': '#ffffff', 'ART_CYAN': '#00aeef'}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{(w + 2 * m) * 4:.0f}" '
           f'height="{(h + 2 * m) * 4:.0f}" viewBox="0 0 {w + 2 * m} {h + 2 * m}">',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           f'<g transform="translate({m} {h + m}) scale(1 -1)">']
    msp = doc.modelspace()
    outline = next(e for e in msp.query('LWPOLYLINE[layer=="CUT"]'))
    cut_paths = []
    for e in msp.query('*[layer=="CUT"]'):
        if e is outline:
            continue
        if e.dxftype() == 'CIRCLE':
            c, r = e.dxf.center, e.dxf.radius
            cut_paths.append(f'M {c.x - r:.4f} {c.y:.4f} A {r} {r} 0 1 0 {c.x + r:.4f} {c.y:.4f} '
                             f'A {r} {r} 0 1 0 {c.x - r:.4f} {c.y:.4f} Z')
        else:
            cut_paths.append(_path([tuple(v) for v in e.get_points('xyb')], True))
    panel_d = _path([tuple(v) for v in outline.get_points('xyb')], True)
    out.append(f'<clipPath id="panel"><path d="{panel_d} {" ".join(cut_paths)}" clip-rule="evenodd"/></clipPath>')
    out.append(f'<path d="{panel_d} {" ".join(cut_paths)}" fill="{bg}" fill-rule="evenodd"/>')
    for e in msp.query('HATCH[layer=="ART" | layer=="ART_CYAN"]'):
        for bp in e.paths:
            pts = [(v[0], v[1], v[2] if len(v) > 2 else 0) for v in bp.vertices]
            out.append(f'<path d="{_path(pts, True)}" fill="{art_colour[e.dxf.layer]}" '
                       f'clip-path="url(#panel)"/>')
    for e in msp.query('LWPOLYLINE[layer=="WINDOW"]'):
        out.append(f'<path d="{_path([tuple(v) for v in e.get_points("xyb")], True)}" '
                   f'fill="#ffffff" stroke="#ed1c24" stroke-width="0.25"/>')
    for e in msp.query('LWPOLYLINE[layer=="ART" | layer=="ART_CYAN"]'):
        pts = [(p[0], p[1], p[4]) for p in e.get_points('xyseb')]
        width = max(e.dxf.const_width or e.get_points('xyseb')[0][2], 0.05)
        out.append(f'<path d="{_path(pts, e.closed)}" fill="none" stroke="{art_colour[e.dxf.layer]}" '
                   f'stroke-width="{width:.4f}" stroke-linecap="round" stroke-linejoin="round"/>')
    out.append(f'<path d="{" ".join(cut_paths)}" fill="none" stroke="#ec008c" stroke-width="0.2"/>')
    out.append(f'<path d="{panel_d}" fill="none" stroke="#2e4a8a" stroke-width="0.2"/>')
    out.append('</g></svg>')
    with open(path, 'w') as fh:
        fh.write('\n'.join(out) + '\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--svg', action='store_true', help='also write SVG previews')
    args = ap.parse_args()
    # fixed timestamps and GUIDs, so regenerating unchanged panels changes no file
    ezdxf.options.write_fixed_meta_data_for_testing = True
    for panel in design.PANELS:
        doc = build(panel)
        out = os.path.join(FASCIAS, panel.output)
        doc.saveas(out)
        print(f'wrote {os.path.relpath(out, REPO)}')
        if args.svg:
            os.makedirs(os.path.join(FASCIAS, 'previews'), exist_ok=True)
            svg_path = os.path.join(FASCIAS, 'previews', f'{panel.name}.svg')
            write_svg(panel, doc, svg_path)
            print(f'wrote {os.path.relpath(svg_path, REPO)}')


if __name__ == '__main__':
    main()

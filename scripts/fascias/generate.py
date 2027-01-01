#!/usr/bin/env python3
"""Make the emonHP fascia DXFs and previews from the panel files, and check them.

    python3 scripts/fascias/generate.py            write, then check
    python3 scripts/fascias/generate.py --watch    write and check on every save
    python3 scripts/fascias/generate.py --check    check, and that the files are up to date

Each fascias/<panel>.yaml (all but text_styles.yaml) becomes fascias/fascia_<panel>.dxf
and a preview, fascias/previews/<panel>.svg. The format is described in
fascias/README.md. The DXFs are R2000 in mm, with these layers:

  CUT       through cuts: outline, holes, cutouts
  WINDOW    clear areas left unprinted
  ART       white printing: filled shapes and text as hatches, strokes as
            polylines with a width
  ART_CYAN  cyan printing, the same way

The checks are general ones: cuts and windows 1.5 mm inside the panel and from each
other, printing 0.5 mm inside the panel (fills may bleed off it), and text and
strokes 0.3 mm clear of cuts and windows. Add -v to see every measurement.

Needs ezdxf, PyYAML and shapely (pip install ezdxf pyyaml shapely), and KiCad's
pcbnew Python module for the text.
"""
import argparse
import glob
import io
import math
import os
import subprocess
import sys
import time

import ezdxf
import yaml
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

try:
    import pcbnew
except ImportError:
    pcbnew = None

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
FASCIAS = os.path.join(REPO, 'fascias')
LAYER = {'white': 'ART', 'cyan': 'ART_CYAN'}

# What each kind of item takes. Cuts and windows are circles, rects and paths.
KEYS = {
    'circle': (['centre', 'd'], ['stroke', 'name', 'colour']),
    'rect': (['x', 'y', 'w', 'h'], ['stroke', 'name', 'colour']),
    'path': (['points'], ['stroke', 'name', 'colour']),
    'line': (['points', 'stroke'], ['name', 'colour']),
    'text': (['text', 'at'], ['style', 'angle', 'align', 'name', 'colour']),
    'import': (['file', 'at'], ['name', 'colour']),
}
OPENINGS = ('circle', 'rect', 'path')


class PanelError(ValueError):
    pass


# ---------------------------------------------------------------- reading

def read_yaml(filename):
    with open(os.path.join(FASCIAS, filename)) as fh:
        try:
            return yaml.safe_load(fh) or {}
        except yaml.YAMLError as e:
            raise PanelError(f'{filename}: {e}') from None


def panel_names():
    return sorted(os.path.splitext(os.path.basename(f))[0]
                  for f in glob.glob(os.path.join(FASCIAS, '*.yaml'))
                  if not f.endswith('text_styles.yaml'))


def load(name):
    """A panel file, as a dict with its items: (section, kind, spec, where)."""
    filename = f'{name}.yaml'
    d = read_yaml(filename)
    unknown = set(d) - {'size', 'corner_radius', 'background', 'cut', 'window', 'print'}
    if unknown or 'size' not in d:
        raise PanelError(f'{filename}: needs size:, and may have corner_radius, background, '
                         f'cut, window and print' + (f'; unknown: {", ".join(unknown)}' if unknown else ''))
    items = []
    for section in ('cut', 'window', 'print'):
        for i, item in enumerate(d.get(section) or []):
            where = f'{filename}, {section} item {i + 1}'
            if not (isinstance(item, dict) and len(item) == 1):
                raise PanelError(f'{where}: each item is one of {", ".join(KEYS)}, e.g. '
                                 f'- circle: {{centre: [10, 20], d: 3}}')
            (kind, spec), = item.items()
            allowed = OPENINGS if section != 'print' else tuple(KEYS)
            if kind not in allowed:
                raise PanelError(f'{where}: {kind!r} can\'t go under {section}:; it takes '
                                 f'{", ".join(allowed)}')
            where += f' ({kind}' + (f' {spec["name"]!r}' if isinstance(spec, dict) and 'name' in spec
                                    else f' {spec["text"]!r}' if isinstance(spec, dict) and 'text' in spec
                                    else '') + ')'
            required, optional = KEYS[kind]
            if section != 'print':
                optional = ['name']
            if not isinstance(spec, dict):
                raise PanelError(f'{where}: expected {{...}}, got {spec!r}')
            missing = [k for k in required if k not in spec]
            extra = set(spec) - set(required) - set(optional)
            if missing or extra:
                raise PanelError(f'{where}: ' + '; '.join(
                    ([f'missing {", ".join(missing)}'] if missing else []) +
                    ([f'unknown {", ".join(map(str, extra))}'] if extra else [])) +
                    f'; {kind} takes {", ".join(required + optional)}')
            if spec.get('colour', 'white') not in LAYER:
                raise PanelError(f'{where}: colour is white or cyan')
            if kind == 'text' and not isinstance(spec['text'], str):
                if isinstance(spec['text'], int) and not isinstance(spec['text'], bool):
                    spec['text'] = str(spec['text'])
                else:
                    raise PanelError(f'{where}: YAML read the text as {spec["text"]!r}: put it in quotes')
            items.append((section, kind, spec, where))
    w, h = d['size']
    return {'name': name, 'w': float(w), 'h': float(h), 'r': float(d.get('corner_radius', 0)),
            'background': d.get('background', 'black'), 'items': items}


# ---------------------------------------------------------------- drawing

# Each item is drawn as a list of marks:
#   ('circle', (cx, cy), r)              a cut or window circle
#   ('loop', [(x, y, bulge)], closed, w)  polyline; w is its stroke width, or 0
#   ('fill', [[(x, y, bulge)], ...])      filled area: a hatch of closed loops
# bulge is the tangent of a quarter of an arc's angle, as in DXF.

def rounded_rect(w, h, r):
    if r <= 0:
        return [(0, 0, 0), (w, 0, 0), (w, h, 0), (0, h, 0)]
    b = math.tan(math.radians(90) / 4)
    return [(r, 0, 0), (w - r, 0, b), (w, r, 0), (w, h - r, b),
            (w - r, h, 0), (r, h, b), (0, h - r, 0), (0, r, b)]


def xyb(points):
    return [(float(x), float(y), 0.0) for x, y in points]


def text_loops(spec, styles, where):
    """Outlines of text in KiCad's stroke font, holes joined to their outlines."""
    if pcbnew is None:
        raise PanelError("text needs KiCad's pcbnew Python module")
    style = spec.get('style', 'label')
    if style not in styles:
        raise PanelError(f'{where}: unknown style {style!r}; styles: {", ".join(styles)}')
    if not all(k in (styles[style] or {}) for k in ('width', 'height', 'stroke')):
        raise PanelError(f'text_styles.yaml: {style} needs width, height and stroke')
    sw, sh, stroke = (styles[style][k] for k in ('width', 'height', 'stroke'))
    align = spec.get('align', 'centre')
    justify = {'left': 'LEFT', 'centre': 'CENTER', 'right': 'RIGHT'}.get(align)
    if justify is None:
        raise PanelError(f'{where}: align is left, centre or right')
    txt = pcbnew.PCB_TEXT(pcbnew.BOARD())
    txt.SetText(spec['text'])
    txt.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(sw), pcbnew.FromMM(sh)))
    txt.SetTextThickness(pcbnew.FromMM(stroke))
    txt.SetHorizJustify(getattr(pcbnew, f'GR_TEXT_H_ALIGN_{justify}'))
    txt.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    txt.SetTextAngleDegrees(spec.get('angle', 0))
    polys = pcbnew.SHAPE_POLY_SET()
    txt.TransformTextToPolySet(polys, 0, pcbnew.FromMM(0.002), pcbnew.ERROR_INSIDE)
    polys.Fracture()
    x, y = spec['at']
    loops = []
    for i in range(polys.OutlineCount()):
        o = polys.Outline(i)       # KiCad's y grows downward
        loops.append([(x + pcbnew.ToMM(o.CPoint(j).x), y - pcbnew.ToMM(o.CPoint(j).y), 0.0)
                      for j in range(o.PointCount())])
    return loops


def imported(spec, where):
    """The polylines and hatches of a DXF file, moved to `at`."""
    path = os.path.join(FASCIAS, spec['file'])
    if not os.path.exists(path):
        raise PanelError(f'{where}: no file fascias/{spec["file"]}')
    dx, dy = spec['at']
    marks = []
    for e in ezdxf.readfile(path).modelspace():
        if e.dxftype() == 'LWPOLYLINE':
            pts = [(x + dx, y + dy, b) for x, y, b in e.get_points('xyb')]
            marks.append(('loop', pts, e.closed, e.dxf.const_width))
        elif e.dxftype() == 'HATCH':
            marks.append(('fill', [[(v[0] + dx, v[1] + dy, v[2] if len(v) > 2 else 0)
                                    for v in p.vertices] for p in e.paths]))
        else:
            raise PanelError(f'{where}: {spec["file"]} has a {e.dxftype()}; '
                             'only polylines and hatches can be imported')
    return marks


def marks(section, kind, spec, styles, where):
    stroke = float(spec.get('stroke', 0))
    if kind == 'text':
        return [('fill', text_loops(spec, styles, where))]
    if kind == 'import':
        return imported(spec, where)
    if kind == 'line':
        return [('loop', xyb(spec['points']), False, stroke)]
    if kind == 'circle':
        (cx, cy), r = spec['centre'], spec['d'] / 2
        if section != 'print':
            return [('circle', (cx, cy), r)]
        loop = [(cx - r, cy, 1.0), (cx + r, cy, 1.0)]
    elif kind == 'rect':
        x, y, w, h = (spec[k] for k in ('x', 'y', 'w', 'h'))
        loop = xyb([(x, y), (round(x + w, 6), y), (round(x + w, 6), round(y + h, 6)), (x, round(y + h, 6))])
    else:
        loop = xyb(spec['points'])
    if section == 'print' and not stroke:
        return [('fill', [loop])]
    return [('loop', loop, True, stroke)]


def label(kind, spec):
    """What to call an unnamed item in a message: its text, or where it is."""
    if kind == 'text':
        return repr(spec['text'])
    if kind == 'import':
        return spec['file']
    if kind == 'circle':
        x, y = spec['centre']
    elif kind == 'rect':
        x, y = spec['x'], spec['y']
    else:
        x, y = spec['points'][0]
    return f'at ({x:g}, {y:g})'


def draw(panel, styles):
    """The panel's outline, then each item, drawn: a dict of its section, colour,
    name, kind and marks, and a key: items that share a name share a key, as parts
    of one feature."""
    out = [{'section': 'outline', 'colour': None, 'name': 'outline', 'kind': 'path', 'key': 0,
            'marks': [('loop', rounded_rect(panel['w'], panel['h'], panel['r']), True, 0)]}]
    for i, (section, kind, spec, where) in enumerate(panel['items'], 1):
        name = spec.get('name') or label(kind, spec)
        out.append({'section': section, 'colour': spec.get('colour', 'white'), 'name': name,
                    'kind': kind, 'key': (section, spec['name']) if 'name' in spec else i,
                    'marks': marks(section, kind, spec, styles, where)})
    return out


def dxf(drawn):
    ezdxf.options.write_fixed_meta_data_for_testing = True   # same input, same file
    doc = ezdxf.new('R2000', setup=False)
    doc.units = ezdxf.units.MM
    doc.header['$INSUNITS'] = 4
    doc.header['$MEASUREMENT'] = 1
    for name, colour in (('CUT', 1), ('WINDOW', 3), ('ART', 7), ('ART_CYAN', 4)):
        doc.layers.add(name, color=colour)
    msp = doc.modelspace()
    for item in drawn:
        layer = {'outline': 'CUT', 'cut': 'CUT', 'window': 'WINDOW'}.get(item['section']) \
            or LAYER[item['colour']]
        for m in item['marks']:
            if m[0] == 'circle':
                msp.add_circle(m[1], m[2], dxfattribs={'layer': layer})
            elif m[0] == 'loop':
                attribs = {'layer': layer, **({'const_width': m[3]} if m[3] else {})}
                msp.add_lwpolyline(m[1], format='xyb', close=m[2], dxfattribs=attribs)
            else:
                hatch = msp.add_hatch(dxfattribs={'layer': layer})
                for loop in m[1]:
                    hatch.paths.add_polyline_path(loop, is_closed=True)
    text = io.StringIO()
    doc.write(text)
    return text.getvalue()


# ---------------------------------------------------------------- preview

def svg_path(points, closed):
    def arc(p, q, b):
        theta = 4 * math.atan(b)
        chord = math.dist(p[:2], q[:2])
        r = chord / (2 * abs(math.sin(theta / 2)))
        return f' A {r:.4f} {r:.4f} 0 {int(abs(theta) > math.pi)} {int(b > 0)} {q[0]:.4f} {q[1]:.4f}'
    d = f'M {points[0][0]:.4f} {points[0][1]:.4f}'
    for p, q in zip(points, points[1:] + (points[:1] if closed else [])):
        d += arc(p, q, p[2]) if p[2] and p[:2] != q[:2] else f' L {q[0]:.4f} {q[1]:.4f}'
    return d + (' Z' if closed else '')


def svg_circle(c, r):
    return (f'M {c[0] - r:.4f} {c[1]:.4f} A {r} {r} 0 1 0 {c[0] + r:.4f} {c[1]:.4f} '
            f'A {r} {r} 0 1 0 {c[0] - r:.4f} {c[1]:.4f} Z')


def svg(panel, drawn):
    """A preview in the style of the printer's proof: the panel in its print colour,
    cuts as holes edged in magenta, clear windows edged in red."""
    m, w, h = 2.0, panel['w'], panel['h']
    bg = {'black': '#111111', 'cyan': '#00aeef', 'white': '#ffffff'}.get(panel['background'], '#111111')
    ink = {'white': '#ffffff', 'cyan': '#00aeef'}
    d_of = {'circle': lambda mk: svg_circle(mk[1], mk[2]), 'loop': lambda mk: svg_path(mk[1], mk[2])}
    outline = svg_path(drawn[0]['marks'][0][1], True)
    of = lambda section: [(i, mk) for i in drawn if i['section'] == section for mk in i['marks']]
    cuts = ' '.join(d_of[mk[0]](mk) for _, mk in of('cut'))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{(w + 2 * m) * 4:.0f}" '
           f'height="{(h + 2 * m) * 4:.0f}" viewBox="0 0 {w + 2 * m} {h + 2 * m}">',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           f'<g transform="translate({m} {h + m}) scale(1 -1)">',
           f'<clipPath id="panel"><path d="{outline} {cuts}" clip-rule="evenodd"/></clipPath>',
           f'<path d="{outline} {cuts}" fill="{bg}" fill-rule="evenodd"/>']
    for item, mk in of('print'):
        if mk[0] == 'fill':
            for loop in mk[1]:
                out.append(f'<path d="{svg_path(loop, True)}" fill="{ink[item["colour"]]}" '
                           'clip-path="url(#panel)"/>')
    for _, mk in of('window'):
        out.append(f'<path d="{d_of[mk[0]](mk)}" fill="#ffffff" stroke="#ed1c24" stroke-width="0.25"/>')
    for item, mk in of('print'):
        if mk[0] == 'loop':
            out.append(f'<path d="{svg_path(mk[1], mk[2])}" fill="none" stroke="{ink[item["colour"]]}" '
                       f'stroke-width="{max(mk[3], 0.05):.4f}" stroke-linecap="round" '
                       f'stroke-linejoin="round" clip-path="url(#panel)"/>')
    out += [f'<path d="{cuts}" fill="none" stroke="#ec008c" stroke-width="0.2"/>',
            f'<path d="{outline}" fill="none" stroke="#2e4a8a" stroke-width="0.2"/>', '</g></svg>']
    return '\n'.join(out) + '\n'


# ---------------------------------------------------------------- checks

def sampled(points, closed):
    """(x, y, bulge) vertices as plain points, arcs split into short segments."""
    out = []
    segs = list(zip(points, points[1:] + (points[:1] if closed else [])))
    for p, q in segs:
        out.append(p[:2])
        if p[2] and p[:2] != q[:2]:
            theta = 4 * math.atan(p[2])
            chord = math.dist(p[:2], q[:2])
            r = chord / (2 * math.sin(theta / 2))
            mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            ux, uy = (q[0] - p[0]) / chord, (q[1] - p[1]) / chord
            off = r * math.cos(theta / 2)                 # chord midpoint to centre
            cx, cy = mx - uy * off, my + ux * off
            a0 = math.atan2(p[1] - cy, p[0] - cx)
            n = max(8, int(abs(theta) * 32))
            out += [(cx + abs(r) * math.cos(a0 + theta * i / n), cy + abs(r) * math.sin(a0 + theta * i / n))
                    for i in range(1, n)]
    if not closed:
        out.append(points[-1][:2])
    return out


def shape(ms):
    """An item's marks as one shapely geometry, strokes at their full width."""
    parts = []
    for mk in ms:
        if mk[0] == 'circle':
            parts.append(Polygon(sampled([(mk[1][0] - mk[2], mk[1][1], 1.0),
                                          (mk[1][0] + mk[2], mk[1][1], 1.0)], True)))
        elif mk[0] == 'loop' and mk[3]:
            parts.append(LineString(sampled(mk[1], mk[2]) + (sampled(mk[1], True)[:1] if mk[2] else []))
                         .buffer(mk[3] / 2))
        elif mk[0] == 'loop':
            parts.append(Polygon(sampled(mk[1], True)))
        else:
            parts += [Polygon(sampled(loop, True)).buffer(0) for loop in mk[1]]
    return unary_union(parts)


def check(panel, drawn):
    """General checks: [(status, what, detail)]."""
    results = []

    def grade(what, value, ok, warn, detail):
        results.append(('PASS' if value >= ok else 'WARN' if value >= warn else 'FAIL', what, detail))

    p = panel['name']
    board = shape(drawn[0]['marks'])
    edge = board.exterior

    def inside(g):
        """Distance in from the panel edge; negative if g reaches past it."""
        return edge.distance(g) if g.within(board) else -edge.distance(g)

    features = {}               # key: (first item, all its marks)
    for item in drawn[1:]:
        features.setdefault(item['key'], (item, []))[1].extend(item['marks'])
    openings = {k: (item, shape(ms)) for k, (item, ms) in features.items()
                if item['section'] in ('cut', 'window')}
    for item, g in openings.values():
        gap = inside(g)
        grade(f'{p}: {item["section"]} {item["kind"]} {item["name"]} to panel edge', gap, 1.5, 0.8,
              f'{gap:.2f} mm')
    cuts = [(item['name'], g) for item, g in openings.values() if item['section'] == 'cut']
    if len(cuts) > 1:
        gap, a, b = min((ga.distance(gb), a, b) for i, (a, ga) in enumerate(cuts) for b, gb in cuts[i + 1:])
        grade(f'{p}: narrowest web between cuts', gap, 1.5, 0.8, f'{gap:.2f} mm ({a} / {b})')
    holes = unary_union([g for _, g in openings.values()]) if openings else None
    for item, ms in features.values():
        if item['section'] != 'print':
            continue
        if item['kind'] in OPENINGS and all(mk[0] == 'fill' for mk in ms):
            continue            # fills may bleed off the edge and run under windows
        g = shape(ms)
        edge_gap = inside(g)
        clear = holes.distance(g) if holes is not None else None
        worst = min(edge_gap - 0.5, clear - 0.3 if clear is not None else 0)
        grade(f'{p}: {item["kind"]} {item["name"]}', worst, 0, -0.2, f'{edge_gap:.2f} mm to panel edge'
              + (f', {clear:.2f} mm to nearest cut or window' if clear is not None else ''))
    return results


# ---------------------------------------------------------------- running

def build(check_only=False, verbose=False):
    """Make (or, with check_only, compare) every panel's files and check them.
    Returns the number of failed checks."""
    styles = read_yaml('text_styles.yaml')
    failed = 0
    for name in panel_names():
        panel = load(name)
        drawn = draw(panel, styles)
        files = {f'fascia_{name}.dxf': dxf(drawn), f'previews/{name}.svg': svg(panel, drawn)}
        for rel, content in files.items():
            path = os.path.join(FASCIAS, rel)
            if check_only:
                same = os.path.exists(path) and open(path).read() == content
                if not same:
                    print(f'  FAIL  fascias/{rel} is out of date: run generate.py')
                    failed += 1
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w') as fh:
                    fh.write(content)
        for status, what, detail in check(panel, drawn):
            failed += status == 'FAIL'
            if verbose or status != 'PASS':
                print(f'  {status}  {what}: {detail}')
    return failed


def watch():
    """Rebuild on every save, each time in a fresh process, so an error doesn't stop
    the watching and edits to this script take effect too."""
    files = lambda: {f: os.path.getmtime(f) for f in glob.glob(os.path.join(FASCIAS, '*.yaml'))
                     + glob.glob(os.path.join(FASCIAS, '*.dxf')) + [os.path.abspath(__file__)]
                     if not os.path.basename(f).startswith('fascia_')}
    print('watching fascias/*.yaml; Ctrl-C to stop', flush=True)
    seen = None
    try:
        while True:
            now = files()
            if now != seen:
                seen = now
                r = subprocess.run([sys.executable, os.path.abspath(__file__)], capture_output=True, text=True)
                print(f'{time.strftime("%H:%M:%S")}  ' + (r.stdout + r.stderr).strip(), flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--watch', action='store_true', help='rebuild on every save')
    ap.add_argument('--check', action='store_true', help="check only: don't write, and fail if out of date")
    ap.add_argument('-v', '--verbose', action='store_true', help='show every check')
    args = ap.parse_args()
    if args.watch:
        return watch()
    try:
        failed = build(args.check, args.verbose)
    except PanelError as e:
        sys.exit(f'error in {e}')
    names = ', '.join(panel_names())
    print(f'{"checked" if args.check else "made"} {names}: ' +
          (f'{failed} check{"s" * (failed != 1)} failed' if failed else 'all checks pass'))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()

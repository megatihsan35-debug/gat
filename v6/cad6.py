"""v4 AutoCAD engine (ezdxf -> DXF R2018, opens in AutoCAD 2026; SAVEAS DWG there).
Model space is drawn at 1:1 in MILLIMETRES (plans in site coordinates x1000, so every plan overlays the others and
the site plan exactly). Paper space: one layout per sheet with the title block and a viewport at the true scale.
Everything editable: AIA layer names, blocks (doors, columns, furniture, sanitary, people, trees, cars, tags, marks,
title block) with attributes, hatches, real dimensions.  All annotation text is UPPERCASE."""
import math
import numpy as np
import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Polygon, MultiPolygon, LineString, Point
from shapely.ops import unary_union, polylabel

FONT = 'arial.ttf'
# name: (ACI colour, linetype, lineweight 1/100 mm, plot)
LAYERS = {
    'A-WALL': (7, 'Continuous', 35), 'A-WALL-PATT': (252, 'Continuous', 0), 'A-WALL-EXT': (7, 'Continuous', 50),
    'S-WALL': (7, 'Continuous', 50), 'S-WALL-PATT': (250, 'Continuous', 0),
    'A-GLAZ': (4, 'Continuous', 18), 'A-DOOR': (2, 'Continuous', 18), 'A-FLOR-STRS': (7, 'Continuous', 18),
    'A-FLOR-HRAL': (7, 'Continuous', 18), 'A-FLOR-OTLN': (7, 'Continuous', 25), 'A-FLOR-OVHD': (8, 'HIDDEN', 18),
    'A-FLOR-LEVL': (7, 'Continuous', 18), 'A-FLOR-PATT': (9, 'Continuous', 0), 'A-FLOR-VOID': (8, 'Continuous', 13),
    'A-FURN': (8, 'Continuous', 13), 'P-FIXT': (5, 'Continuous', 18), 'A-AREA-IDEN': (7, 'Continuous', 18),
    'A-ANNO-TEXT': (7, 'Continuous', 18), 'A-ANNO-DIMS': (1, 'Continuous', 13), 'A-ANNO-SYMB': (7, 'Continuous', 25),
    'A-ANNO-NOTE': (3, 'Continuous', 13), 'A-GRID': (1, 'CENTER2', 13), 'A-GRID-IDEN': (1, 'Continuous', 18),
    'S-COLS': (7, 'Continuous', 35), 'S-COLS-PATT': (250, 'Continuous', 0), 'S-BEAM': (8, 'HIDDEN', 18),
    'S-TRUS': (30, 'Continuous', 50), 'S-TRUS-OVHD': (30, 'HIDDEN', 25), 'S-FNDN': (8, 'HIDDEN', 18),
    'A-ROOF': (7, 'Continuous', 35), 'A-ROOF-OTLN': (7, 'Continuous', 25), 'A-ROOF-PATT': (9, 'Continuous', 0),
    'A-ROOF-GLAZ': (4, 'Continuous', 18),
    'C-PROP': (6, 'PHANTOM', 35), 'C-TOPO': (32, 'Continuous', 13), 'C-TOPO-MAJR': (32, 'Continuous', 25),
    'C-ROAD': (8, 'Continuous', 25), 'C-ROAD-MARK': (7, 'DASHED', 13), 'C-PRKG': (7, 'Continuous', 18),
    'L-SITE': (7, 'Continuous', 18), 'L-SITE-PATT': (9, 'Continuous', 0), 'L-PLNT': (3, 'Continuous', 13),
    'L-WATR': (5, 'Continuous', 13), 'Z-PEOP': (8, 'Continuous', 13), 'Z-VEHC': (8, 'Continuous', 13),
    'A-SECT-CUT': (7, 'Continuous', 70), 'A-SECT-PATT': (250, 'Continuous', 0), 'A-SECT-MBND': (7, 'Continuous', 25),
    'A-SECT-BYND': (8, 'Continuous', 13), 'A-SECT-GRND': (7, 'Continuous', 70), 'A-SECT-CNTX': (8, 'Continuous', 13),
    'A-ELEV-OTLN': (7, 'Continuous', 50), 'A-ELEV-FINE': (8, 'Continuous', 13), 'A-ELEV-GLAZ': (4, 'Continuous', 13),
    'A-DETL-CUT': (7, 'Continuous', 50), 'A-DETL-MED': (7, 'Continuous', 25), 'A-DETL-FINE': (8, 'Continuous', 13),
    'A-DETL-PATT': (8, 'Continuous', 0), 'A-DETL-INSU': (8, 'Continuous', 13),
    'C-BLDG': (8, 'Continuous', 18), 'S-RAFT': (8, 'Continuous', 18),
    'A-ANNO-TTLB': (7, 'Continuous', 35), 'A-ANNO-VPRT': (8, 'Continuous', 13),
}
NOPLOT = {'A-ANNO-VPRT'}
AREA_TXT = 2.0                      # paper mm
SHEETS = {'A2': (594.0, 420.0), 'A1': (841.0, 594.0)}

def new_doc():
    doc = ezdxf.new('R2018', setup=True)
    doc.units = units.MM
    doc.header['$MEASUREMENT'] = 1; doc.header['$INSUNITS'] = 4; doc.header['$LUNITS'] = 2
    doc.header['$LTSCALE'] = 1.0; doc.header['$PSLTSCALE'] = 1; doc.header['$LWDISPLAY'] = 1
    if 'HIDDEN' not in doc.linetypes:
        doc.linetypes.add('HIDDEN', pattern=[9.525, 6.35, -3.175], description='Hidden __ __ __')
    for n, (c, lt, lw) in LAYERS.items():
        ly = doc.layers.add(n, color=c, linetype=lt)
        ly.dxf.lineweight = lw if lw else 0
        if n in NOPLOT: ly.dxf.plot = 0
    st = doc.styles.add('TT', font=FONT); st.dxf.width = 0.9
    doc.styles.add('TT-BOLD', font='arialbd.ttf')
    for s in (10, 20, 25, 50, 100, 200, 500):
        ds = doc.dimstyles.new(f'TT-{s}')
        ds.dxf.dimscale = s; ds.dxf.dimtxsty = 'TT'; ds.dxf.dimtxt = 2.0; ds.dxf.dimasz = 1.5
        ds.dxf.dimtsz = 1.0; ds.dxf.dimblk = 'ARCHTICK'; ds.dxf.dimexe = 1.25; ds.dxf.dimexo = 1.0
        ds.dxf.dimgap = 0.8; ds.dxf.dimtad = 1; ds.dxf.dimdec = 0; ds.dxf.dimlunit = 2; ds.dxf.dimtih = 0; ds.dxf.dimtoh = 0
        ds.dxf.dimclrd = 1; ds.dxf.dimclre = 1; ds.dxf.dimclrt = 7; ds.dxf.dimdle = 0
    make_blocks(doc)
    return doc

# ------------------------------------------------------------------------------------------------ geometry helpers
def mm(p): return (float(p[0]) * 1000.0, float(p[1]) * 1000.0)
def ang(v): return math.degrees(math.atan2(v[1], v[0]))
def rot_for(front):
    """block rotation so that the block's local +y points along `front` (a 2D vector)"""
    return ang(front) - 90.0

def add_poly(msp, pts, layer, closed=True, **kw):
    return msp.add_lwpolyline([tuple(p) for p in pts], close=closed, dxfattribs=dict(layer=layer, **kw))

def shp_rings(g):
    if g.is_empty: return []
    gs = [g] if g.geom_type == 'Polygon' else [q for q in getattr(g, 'geoms', []) if q.geom_type == 'Polygon']
    out = []
    for q in gs:
        out.append((list(q.exterior.coords), [list(i.coords) for i in q.interiors]))
    return out

def draw_shape(msp, g, layer, scale=1000.0, hatch=None, hatch_layer=None, pattern='SOLID', pscale=1.0, pangle=0.0, color=None, outline=True):
    """shapely polygon(s) in metres -> outline polylines (+ optional hatch with islands)"""
    for ext, holes in shp_rings(g):
        E = [(x * scale, y * scale) for x, y in ext]
        if outline:
            add_poly(msp, E, layer)
            for h in holes: add_poly(msp, [(x * scale, y * scale) for x, y in h], layer)
        if hatch:
            ht = msp.add_hatch(color=color if color is not None else 256, dxfattribs=dict(layer=hatch_layer or layer))
            if pattern != 'SOLID': ht.set_pattern_fill(pattern, scale=pscale, angle=pangle)
            ht.paths.add_polyline_path(E, is_closed=True, flags=1)
            for h in holes: ht.paths.add_polyline_path([(x * scale, y * scale) for x, y in h], is_closed=True, flags=16)

def text(msp, s, p, h, layer='A-ANNO-TEXT', align='MIDDLE_CENTER', rot=0.0, style='TT', color=None):
    t = msp.add_text(str(s).upper(), height=h, rotation=rot, dxfattribs=dict(layer=layer, style=style, **({'color': color} if color else {})))
    t.set_placement(tuple(p), align=TextEntityAlignment[align])
    return t

def mtext(msp, s, p, h, width=None, layer='A-AREA-IDEN', attach=5, style='TT', rot=0.0):
    m = msp.add_mtext(str(s).upper(), dxfattribs=dict(layer=layer, style=style, char_height=h, attachment_point=attach, rotation=rot))
    m.dxf.insert = tuple(p)
    if width: m.dxf.width = width
    return m

# ------------------------------------------------------------------------------------------------ blocks
def _blk(doc, name):
    if name in doc.blocks: return None
    return doc.blocks.new(name=name)

def door_block(doc, kind, w):
    """opening centred on the origin, wall along x, the leaf swings to +y. w in metres."""
    name = f'{kind}-{int(round(w * 1000)):04d}'
    b = _blk(doc, name)
    if b is None: return name
    W = w * 1000; L = dict(layer='A-DOOR')
    if kind == 'D':
        b.add_line((-W / 2, 0), (-W / 2, W), dxfattribs=L)
        b.add_arc((-W / 2, 0), W, 0, 90, dxfattribs=L)
    elif kind == 'DD':
        h = W / 2
        b.add_line((-W / 2, 0), (-W / 2, h), dxfattribs=L); b.add_arc((-W / 2, 0), h, 0, 90, dxfattribs=L)
        b.add_line((W / 2, 0), (W / 2, h), dxfattribs=L); b.add_arc((W / 2, 0), h, 90, 180, dxfattribs=L)
    elif kind in ('SL', 'SF'):
        t = 40
        b.add_lwpolyline([(-W / 2, 25), (60, 25), (60, 25 + t), (-W / 2, 25 + t)], close=True, dxfattribs=L)
        b.add_lwpolyline([(-60, -25 - t), (W / 2, -25 - t), (W / 2, -25), (-60, -25)], close=True, dxfattribs=L)
        b.add_line((-W / 4, 120), (W / 4, 120), dxfattribs=L)
        b.add_lwpolyline([(W / 4 - 80, 160), (W / 4, 120), (W / 4 - 80, 80)], dxfattribs=L)
    elif kind == 'RS':
        b.add_line((-W / 2, 0), (W / 2, 0), dxfattribs=dict(layer='A-DOOR', linetype='DASHED'))
        b.add_lwpolyline([(-W / 2, -150), (W / 2, -150), (W / 2, -350), (-W / 2, -350)], close=True, dxfattribs=dict(layer='A-DOOR', linetype='HIDDEN'))
    return name

def make_blocks(doc):
    L = lambda l: dict(layer=l)
    # columns
    for dia in (600, 400, 350, 300):
        b = doc.blocks.new(f'COL-{dia}')
        b.add_circle((0, 0), dia / 2, dxfattribs=L('S-COLS'))
        h = b.add_hatch(color=256, dxfattribs=L('S-COLS-PATT')); h.paths.add_edge_path().add_arc((0, 0), dia / 2, 0, 360)
    # grid bubble (attribute)
    b = doc.blocks.new('GRID-BUBBLE')
    b.add_circle((0, 0), 4.0, dxfattribs=L('A-GRID-IDEN'))
    b.add_attdef('GRID', (0, 0), dxfattribs=dict(layer='A-GRID-IDEN', height=3.2, style='TT')).set_placement((0, 0), align=TextEntityAlignment.MIDDLE_CENTER)
    # level mark (plan): circle quadrant + text, unit = paper mm
    b = doc.blocks.new('LEVEL-PLAN')
    b.add_circle((0, 0), 1.6, dxfattribs=L('A-FLOR-LEVL'))
    h = b.add_hatch(color=256, dxfattribs=L('A-FLOR-LEVL'))
    e = h.paths.add_edge_path(); e.add_arc((0, 0), 1.6, 0, 90); e.add_line((0, 1.6), (0, 0)); e.add_line((0, 0), (1.6, 0))
    h2 = b.add_hatch(color=256, dxfattribs=L('A-FLOR-LEVL'))
    e = h2.paths.add_edge_path(); e.add_arc((0, 0), 1.6, 180, 270); e.add_line((0, -1.6), (0, 0)); e.add_line((0, 0), (-1.6, 0))
    b.add_attdef('LEVEL', (2.4, 0), dxfattribs=dict(layer='A-FLOR-LEVL', height=2.0, style='TT')).set_placement((2.4, 0), align=TextEntityAlignment.MIDDLE_LEFT)
    # level mark (section / elevation): triangle on a line
    b = doc.blocks.new('LEVEL-SECT')
    b.add_lwpolyline([(0, 0), (-1.6, 2.4), (1.6, 2.4)], close=True, dxfattribs=L('A-FLOR-LEVL'))
    h = b.add_hatch(color=256, dxfattribs=L('A-FLOR-LEVL')); h.paths.add_polyline_path([(0, 0), (-1.6, 2.4), (0, 2.4)], is_closed=True)
    b.add_line((-1.6, 0), (14, 0), dxfattribs=L('A-FLOR-LEVL'))
    b.add_attdef('LEVEL', (2.6, 1.0), dxfattribs=dict(layer='A-FLOR-LEVL', height=2.0, style='TT')).set_placement((2.6, 0.8), align=TextEntityAlignment.LEFT)
    b.add_attdef('NAME', (2.6, -0.9), dxfattribs=dict(layer='A-FLOR-LEVL', height=1.6, style='TT')).set_placement((2.6, -0.9), align=TextEntityAlignment.TOP_LEFT)
    # section mark: bubble with number over sheet + arrow (unit = paper mm, arrow points +y)
    b = doc.blocks.new('SECTION-MARK')
    b.add_circle((0, 0), 5.0, dxfattribs=L('A-ANNO-SYMB'))
    b.add_line((-5, 0), (5, 0), dxfattribs=L('A-ANNO-SYMB'))
    h = b.add_hatch(color=256, dxfattribs=L('A-ANNO-SYMB')); h.paths.add_polyline_path([(-5, 0), (0, 8.5), (5, 0)], is_closed=True)
    b.add_attdef('ID', (0, 2.2), dxfattribs=dict(layer='A-ANNO-SYMB', height=2.6, style='TT')).set_placement((0, 2.0), align=TextEntityAlignment.MIDDLE_CENTER)
    b.add_attdef('SHEET', (0, -2.4), dxfattribs=dict(layer='A-ANNO-SYMB', height=1.8, style='TT')).set_placement((0, -2.4), align=TextEntityAlignment.MIDDLE_CENTER)
    # detail callout bubble
    b = doc.blocks.new('DETAIL-MARK')
    b.add_circle((0, 0), 5.0, dxfattribs=L('A-ANNO-SYMB')); b.add_line((-5, 0), (5, 0), dxfattribs=L('A-ANNO-SYMB'))
    b.add_attdef('ID', (0, 2.2), dxfattribs=dict(layer='A-ANNO-SYMB', height=2.6, style='TT')).set_placement((0, 2.0), align=TextEntityAlignment.MIDDLE_CENTER)
    b.add_attdef('SHEET', (0, -2.4), dxfattribs=dict(layer='A-ANNO-SYMB', height=1.8, style='TT')).set_placement((0, -2.4), align=TextEntityAlignment.MIDDLE_CENTER)
    # drawing title (under each drawing), unit = paper mm
    b = doc.blocks.new('DWG-TITLE')
    b.add_circle((0, 0), 6.0, dxfattribs=L('A-ANNO-SYMB')); b.add_line((-6, 0), (6, 0), dxfattribs=L('A-ANNO-SYMB'))
    b.add_line((7, -0.5), (150, -0.5), dxfattribs=dict(layer='A-ANNO-SYMB', lineweight=50))
    b.add_attdef('ID', (0, 2.4), dxfattribs=dict(layer='A-ANNO-SYMB', height=3.0, style='TT')).set_placement((0, 2.6), align=TextEntityAlignment.MIDDLE_CENTER)
    b.add_attdef('SHEET', (0, -2.6), dxfattribs=dict(layer='A-ANNO-SYMB', height=2.0, style='TT')).set_placement((0, -2.6), align=TextEntityAlignment.MIDDLE_CENTER)
    b.add_attdef('TITLE', (9, 1.2), dxfattribs=dict(layer='A-ANNO-SYMB', height=4.0, style='TT-BOLD')).set_placement((9, 1.0), align=TextEntityAlignment.LEFT)
    b.add_attdef('SCALE', (9, -2.4), dxfattribs=dict(layer='A-ANNO-SYMB', height=2.4, style='TT')).set_placement((9, -2.4), align=TextEntityAlignment.TOP_LEFT)
    # north arrow + qibla (paper mm, north = +y)
    b = doc.blocks.new('NORTH')
    b.add_circle((0, 0), 9.0, dxfattribs=L('A-ANNO-SYMB'))
    b.add_lwpolyline([(0, 12), (-4.5, -6), (0, -3), (4.5, -6)], close=True, dxfattribs=L('A-ANNO-SYMB'))
    h = b.add_hatch(color=256, dxfattribs=L('A-ANNO-SYMB')); h.paths.add_polyline_path([(0, 12), (-4.5, -6), (0, -3)], is_closed=True)
    t = b.add_text('N', height=4.0, dxfattribs=dict(layer='A-ANNO-SYMB', style='TT-BOLD')); t.set_placement((0, 15.5), align=TextEntityAlignment.MIDDLE_CENTER)
    b = doc.blocks.new('QIBLA')
    b.add_line((0, 0), (0, 16), dxfattribs=L('A-ANNO-SYMB'))
    b.add_lwpolyline([(0, 16), (-1.5, 12.5), (1.5, 12.5)], close=True, dxfattribs=L('A-ANNO-SYMB'))
    t = b.add_text('KIBLAT 292.3°', height=2.0, dxfattribs=dict(layer='A-ANNO-SYMB', style='TT')); t.set_placement((0, 18.5), align=TextEntityAlignment.MIDDLE_CENTER)
    # room tag: number + area under the name (paper mm)
    b = doc.blocks.new('ROOM-TAG')
    b.add_attdef('NO', (0, 0), dxfattribs=dict(layer='A-AREA-IDEN', height=1.8, style='TT-BOLD')).set_placement((0, 0), align=TextEntityAlignment.MIDDLE_CENTER)
    b.add_attdef('AREA', (0, -2.4), dxfattribs=dict(layer='A-AREA-IDEN', height=1.6, style='TT')).set_placement((0, -2.4), align=TextEntityAlignment.MIDDLE_CENTER)
    furniture_blocks(doc)
    site_blocks(doc)

def _rect(b, x0, y0, x1, y1, layer='A-FURN'):
    b.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs=dict(layer=layer))

def _chair(b, x, y, rot):
    """chair 450x450 centred (x, y), back away from `rot` (deg): rot = direction it faces"""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    def R(u, v): return (x + u * c - v * s, y + u * s + v * c)
    b.add_lwpolyline([R(-200, -225), R(200, -225), R(200, 225), R(-200, 225)], close=True, dxfattribs=dict(layer='A-FURN'))
    b.add_line(R(-200, -225), R(-200, 225), dxfattribs=dict(layer='A-FURN'))

def furniture_blocks(doc):
    """all in mm, origin at the centre, FRONT (the side people use) = +y, back against a wall at -y"""
    B = doc.blocks.new
    b = B('F-TABLE4'); _rect(b, -400, -400, 400, 400); [_chair(b, x, y, r) for x, y, r in ((0, 650, -90), (0, -650, 90), (650, 0, 180), (-650, 0, 0))]
    b = B('F-TABLE2'); _rect(b, -350, -350, 350, 350); [_chair(b, x, y, r) for x, y, r in ((0, 600, -90), (0, -600, 90))]
    b = B('F-RTABLE8'); b.add_circle((0, 0), 750, dxfattribs=dict(layer='A-FURN'))
    for i in range(8):
        a = math.radians(45 * i); _chair(b, 1050 * math.cos(a), 1050 * math.sin(a), 45 * i + 180)
    b = B('F-DESK'); _rect(b, -700, -350, 700, 350); _chair(b, 0, 650, -90)
    b = B('F-MEET8'); _rect(b, -1200, -500, 1200, 500)
    for x in (-800, 0, 800): _chair(b, x, 750, -90); _chair(b, x, -750, 90)
    _chair(b, 1450, 0, 180); _chair(b, -1450, 0, 0)
    b = B('F-COUNTER'); _rect(b, -1000, -300, 1000, 300); b.add_line((-1000, 0), (1000, 0), dxfattribs=dict(layer='A-FURN'))
    b = B('F-SHELF'); _rect(b, -900, -225, 900, 225); b.add_line((-900, -225), (900, 225), dxfattribs=dict(layer='A-FURN'))
    b = B('F-DISPLAY'); _rect(b, -600, -400, 600, 400); _rect(b, -540, -340, 540, 340)
    b = B('F-SOFA'); _rect(b, -1000, -425, 1000, 425); _rect(b, -1000, -425, 1000, -175); _rect(b, -1000, -425, -800, 425); _rect(b, 800, -425, 1000, 425)
    b = B('F-BENCH'); _rect(b, -900, -225, 900, 225)
    b = B('F-PLINTH'); _rect(b, -500, -500, 500, 500); _rect(b, -380, -380, 380, 380)
    b = B('F-BED'); _rect(b, -400, -950, 400, 950); _rect(b, -350, 600, 350, 900)
    b = B('F-LOCKER'); _rect(b, -900, -250, 900, 250)
    for x in (-600, -300, 0, 300, 600): b.add_line((x, -250), (x, 250), dxfattribs=dict(layer='A-FURN'))
    b = B('F-PANEL'); _rect(b, -1200, -300, 1200, 300); b.add_line((-1200, -300), (1200, 300), dxfattribs=dict(layer='A-FURN')); b.add_line((-1200, 300), (1200, -300), dxfattribs=dict(layer='A-FURN'))
    b = B('F-RACK'); _rect(b, -300, -500, 300, 500); b.add_line((-300, -500), (300, 500), dxfattribs=dict(layer='A-FURN'))
    b = B('F-PALLET'); _rect(b, -600, -500, 600, 500); [b.add_line((-600, y), (600, y), dxfattribs=dict(layer='A-FURN')) for y in (-250, 0, 250)]
    b = B('F-COLDROOM'); _rect(b, -900, -700, 900, 700); _rect(b, -820, -620, 820, 620)
    b = B('F-STAGE'); _rect(b, -2000, -900, 2000, 900)
    b = B('F-ISLAND'); _rect(b, -1500, -450, 1500, 450); b.add_circle((-900, 0), 180, dxfattribs=dict(layer='A-FURN')); b.add_circle((-450, 0), 180, dxfattribs=dict(layer='A-FURN'))
    b = B('F-SHOES'); _rect(b, -900, -175, 900, 175); [b.add_line((x, -175), (x, 175), dxfattribs=dict(layer='A-FURN')) for x in (-450, 0, 450)]
    b = B('F-MAT'); _rect(b, -1000, -700, 1000, 700, layer='A-FURN')
    # sanitary (P-FIXT)
    P = 'P-FIXT'
    b = B('P-WC'); b.add_ellipse((0, 120), major_axis=(0, 260), ratio=0.69, dxfattribs=dict(layer=P)); _rect(b, -220, -260, 220, -100, P)
    b = B('P-CUBICLE')        # 900 x 1500 cubicle, door on the front (+y), pan at the back
    _rect(b, -450, -750, 450, 750, P)
    b.add_blockref('P-WC', (0, -530)); b.add_line((-400, 750), (-400, 1150), dxfattribs=dict(layer='A-DOOR')); b.add_arc((-400, 750), 400, 0, 90, dxfattribs=dict(layer='A-DOOR'))
    b = B('P-BASIN'); b.add_ellipse((0, 30), major_axis=(220, 0), ratio=0.75, dxfattribs=dict(layer=P)); _rect(b, -300, -225, 300, 225, P)
    b = B('P-URINAL'); b.add_ellipse((0, 0), major_axis=(180, 0), ratio=0.8, dxfattribs=dict(layer=P)); b.add_line((-250, -175), (250, -175), dxfattribs=dict(layer=P))
    b = B('P-SINK2'); _rect(b, -600, -300, 600, 300, P); _rect(b, -540, -240, -30, 240, P); _rect(b, 30, -240, 540, 240, P)
    b = B('P-STOVE'); _rect(b, -450, -300, 450, 300, P); [b.add_circle((x, y), 120, dxfattribs=dict(layer=P)) for x in (-200, 200) for y in (-120, 120)]
    b = B('P-FRIDGE'); _rect(b, -350, -350, 350, 350, P); b.add_line((-350, -350), (350, 350), dxfattribs=dict(layer=P))
    b = B('P-SHOWER'); _rect(b, -450, -450, 450, 450, P); b.add_line((-450, -450), (450, 450), dxfattribs=dict(layer=P)); b.add_line((-450, 450), (450, -450), dxfattribs=dict(layer=P))
    b = B('P-WUDHU'); b.add_circle((0, 150), 120, dxfattribs=dict(layer=P)); _rect(b, -200, -275, 200, -175, P)   # stool + tap
    b = B('P-MOPSINK'); _rect(b, -300, -300, 300, 300, P); _rect(b, -220, -220, 220, 220, P)
    b = B('P-OKUWC')          # 2000 x 2000 accessible WC (MS 1184), pan on the back-left, basin right, grab rails
    _rect(b, -1000, -1000, 1000, 1000, P); b.add_blockref('P-WC', (-450, -780)); b.add_blockref('P-BASIN', (600, -775))
    b.add_line((-1000, -400), (-1000 + 50, 400), dxfattribs=dict(layer=P)); b.add_circle((0, 100), 750, dxfattribs=dict(layer='A-FURN', linetype='DASHED'))
    b = B('P-DUMBWAITER'); _rect(b, -400, -400, 400, 400, P); b.add_line((-400, -400), (400, 400), dxfattribs=dict(layer=P)); b.add_line((-400, 400), (400, -400), dxfattribs=dict(layer=P))

def site_blocks(doc):
    B = doc.blocks.new
    for nm, r in (('L-TREE-L', 4500), ('L-TREE-M', 3000), ('L-TREE-S', 1800)):
        b = B(nm); n = 11
        pts = []
        for i in range(n * 2):
            a = math.pi * i / n; rr = r if i % 2 == 0 else r * 0.86
            pts.append((rr * math.cos(a), rr * math.sin(a)))
        b.add_lwpolyline(pts, close=True, dxfattribs=dict(layer='L-PLNT'))
        b.add_circle((0, 0), r * 0.08, dxfattribs=dict(layer='L-PLNT'))
        for i in range(5):
            a = 2 * math.pi * i / 5 + 0.3; b.add_line((0, 0), (r * 0.55 * math.cos(a), r * 0.55 * math.sin(a)), dxfattribs=dict(layer='L-PLNT'))
    b = B('Z-PERSON-PLAN'); b.add_ellipse((0, 0), major_axis=(260, 0), ratio=0.5, dxfattribs=dict(layer='Z-PEOP')); b.add_circle((0, 20), 110, dxfattribs=dict(layer='Z-PEOP'))
    b = B('Z-CAR-PLAN')       # 4800 x 1900, front = +y
    b.add_lwpolyline([(-950, -2400), (950, -2400), (950, 2000), (700, 2400), (-700, 2400), (-950, 2000)], close=True, dxfattribs=dict(layer='Z-VEHC'))
    _rect(b, -800, -600, 800, 900, 'Z-VEHC'); b.add_line((-800, 900), (-650, 1500), dxfattribs=dict(layer='Z-VEHC')); b.add_line((800, 900), (650, 1500), dxfattribs=dict(layer='Z-VEHC'))
    b.add_line((-650, 1500), (650, 1500), dxfattribs=dict(layer='Z-VEHC'))
    b = B('Z-LORRY-PLAN')     # 10 m rigid, 2500 wide, front = +y
    _rect(b, -1250, -5000, 1250, 2700, 'Z-VEHC'); _rect(b, -1250, 2850, 1250, 5000, 'Z-VEHC'); _rect(b, -1050, 3800, 1050, 4700, 'Z-VEHC')
    b = B('Z-MOTO-PLAN'); b.add_ellipse((0, 0), major_axis=(0, 1000), ratio=0.3, dxfattribs=dict(layer='Z-VEHC')); b.add_line((-380, 650), (380, 650), dxfattribs=dict(layer='Z-VEHC'))
    b = B('Z-BIKE-PLAN'); b.add_line((0, -850), (0, 850), dxfattribs=dict(layer='Z-VEHC')); b.add_line((-300, 500), (300, 500), dxfattribs=dict(layer='Z-VEHC'))
    b = B('C-OKU-SYMBOL'); b.add_circle((0, 0), 700, dxfattribs=dict(layer='C-PRKG'))
    b.add_circle((0, 380), 110, dxfattribs=dict(layer='C-PRKG')); b.add_lwpolyline([(0, 250), (0, -100), (300, -100), (380, -450)], dxfattribs=dict(layer='C-PRKG'))
    b.add_arc((-50, -150), 330, 120, 330, dxfattribs=dict(layer='C-PRKG'))
    # elevation / section entourage (mm, base at y=0)
    b = B('Z-PERSON-ELEV')
    b.add_circle((0, 1580), 120, dxfattribs=dict(layer='Z-PEOP'))
    b.add_lwpolyline([(-230, 1420), (230, 1420), (200, 820), (130, 820), (110, 0), (20, 0), (0, 700), (-20, 0), (-110, 0), (-130, 820), (-200, 820)], close=True, dxfattribs=dict(layer='Z-PEOP'))
    b = B('Z-PERSON-ELEV2')
    b.add_circle((0, 1500), 115, dxfattribs=dict(layer='Z-PEOP'))
    b.add_lwpolyline([(-210, 1350), (210, 1350), (330, 0), (-330, 0)], close=True, dxfattribs=dict(layer='Z-PEOP'))
    b = B('Z-PERSON-SIT'); b.add_circle((0, 1150), 115, dxfattribs=dict(layer='Z-PEOP'))
    b.add_lwpolyline([(-150, 1000), (150, 1000), (150, 450), (450, 450), (450, 0), (330, 0), (330, 330), (-150, 330)], close=True, dxfattribs=dict(layer='Z-PEOP'))
    b = B('L-TREE-ELEV')
    b.add_lwpolyline([(-150, 0), (-120, 3500), (120, 3500), (150, 0)], close=True, dxfattribs=dict(layer='L-PLNT'))
    pts = []
    for i in range(40):
        a = 2 * math.pi * i / 40; rr = 1.0 + 0.08 * math.sin(7 * a)
        pts.append((4200 * rr * math.cos(a), 6800 + 3200 * rr * math.sin(a)))
    b.add_lwpolyline(pts, close=True, dxfattribs=dict(layer='L-PLNT'))
    b = B('Z-CAR-ELEV')
    b.add_lwpolyline([(-2350, 300), (-2350, 950), (-1500, 1050), (-900, 1450), (900, 1450), (1500, 1000), (2350, 900), (2350, 300)], close=True, dxfattribs=dict(layer='Z-VEHC'))
    b.add_circle((-1500, 320), 320, dxfattribs=dict(layer='Z-VEHC')); b.add_circle((1500, 320), 320, dxfattribs=dict(layer='Z-VEHC'))

def title_block(doc):
    """A2 / A1 title block, unit = paper mm, origin at the sheet's lower-left corner"""
    for sz, (W, H) in SHEETS.items():
        name = f'TITLE-{sz}'
        if name in doc.blocks: continue
        b = doc.blocks.new(name); Lt = dict(layer='A-ANNO-TTLB')
        b.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H)], close=True, dxfattribs=dict(layer='A-ANNO-TTLB', lineweight=0))
        m = 10.0; tb = 34.0
        b.add_lwpolyline([(m + 10, m), (W - m, m), (W - m, H - m), (m + 10, H - m)], close=True, dxfattribs=dict(layer='A-ANNO-TTLB', lineweight=50))
        b.add_line((m + 10, m + tb), (W - m, m + tb), dxfattribs=dict(layer='A-ANNO-TTLB', lineweight=35))
        cols = [m + 10, m + 10 + 120, m + 10 + 230, W - m - 190, W - m - 120, W - m - 60, W - m]
        for x in cols[1:-1]: b.add_line((x, m), (x, m + tb), dxfattribs=Lt)
        fields = [('PROJECT', cols[0], 'TITIK TEMU · SIMPUL RASA SEMENANJUNG', 'ESPLANADE LOCAL COMMERCIAL HUB, SITE C, TEMERLOH'),
                  ('COURSE', cols[1], 'BAAR 3101 ARCHITECTURAL DESIGN 5', 'SECTION 8 · KAED IIUM'),
                  ('TITLE', cols[2], '', ''), ('SCALE', cols[3], '', ''), ('DATE', cols[4], '', ''), ('DWGNO', cols[5], '', '')]
        for i, (k, x, v1, v2) in enumerate(fields):
            t = b.add_text(k, height=1.8, dxfattribs=dict(layer='A-ANNO-TTLB', style='TT')); t.set_placement((x + 2.5, m + tb - 2.5), align=TextEntityAlignment.TOP_LEFT)
            if v1:
                t = b.add_text(v1, height=3.2 if k == 'PROJECT' else 2.6, dxfattribs=dict(layer='A-ANNO-TTLB', style='TT-BOLD')); t.set_placement((x + 2.5, m + 18), align=TextEntityAlignment.LEFT)
                t = b.add_text(v2, height=2.2, dxfattribs=dict(layer='A-ANNO-TTLB', style='TT')); t.set_placement((x + 2.5, m + 11), align=TextEntityAlignment.LEFT)
            else:
                h = 4.2 if k in ('TITLE', 'DWGNO') else 3.2
                a = b.add_attdef(k, (x + 2.5, m + 15), dxfattribs=dict(layer='A-ANNO-TTLB', height=h, style='TT-BOLD'))
                a.set_placement((x + 2.5, m + 15), align=TextEntityAlignment.LEFT)
        a = b.add_attdef('SUBTITLE', (cols[2] + 2.5, m + 7), dxfattribs=dict(layer='A-ANNO-TTLB', height=2.2, style='TT')); a.set_placement((cols[2] + 2.5, m + 7), align=TextEntityAlignment.LEFT)
        a = b.add_attdef('STUDENT', (cols[0] + 2.5, m + 4.5), dxfattribs=dict(layer='A-ANNO-TTLB', height=2.2, style='TT')); a.set_placement((cols[0] + 2.5, m + 4.5), align=TextEntityAlignment.LEFT)
        a = b.add_attdef('NOTE', (cols[1] + 2.5, m + 4.5), dxfattribs=dict(layer='A-ANNO-TTLB', height=1.8, style='TT')); a.set_placement((cols[1] + 2.5, m + 4.5), align=TextEntityAlignment.LEFT)

def sheet(doc, name, size, title, subtitle, scale_txt, dwgno, date='DEC 2026', note='V6 · MEDIUM SPAN · USER SITE MODEL'):
    title_block(doc)
    W, H = SHEETS[size]
    lay = doc.layouts.new(name)
    lay.page_setup(size=(W, H), margins=(0, 0, 0, 0), units='mm')
    ref = lay.add_blockref(f'TITLE-{size}', (0, 0))
    ref.add_auto_attribs(dict(TITLE=title, SUBTITLE=subtitle, SCALE=scale_txt, DATE=date, DWGNO=dwgno,
                              STUDENT='MEGAT MUHAMMAD IHSAN', NOTE=note))
    return lay

def viewport(lay, cx, cy, w, h, mcx, mcy, scale):
    """paper centre/size (mm) showing model centre (mm) at 1:scale"""
    vp = lay.add_viewport(center=(cx, cy), size=(w, h), view_center_point=(mcx, mcy), view_height=h * scale,
                          dxfattribs=dict(layer='A-ANNO-VPRT'))
    vp.dxf.status = 1
    return vp

def dwg_title(lay, p, id_, sheet_, title, scale):
    r = lay.add_blockref('DWG-TITLE', p)
    r.add_auto_attribs(dict(ID=id_, SHEET=sheet_, TITLE=title, SCALE=scale))
    return r

def render_png(path_dxf, path_png, layout=None, dpi=110):
    """quick check render of a layout (or model space) with ezdxf's matplotlib backend"""
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import RenderContext, Frontend
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from ezdxf.addons.drawing.config import Configuration, LineweightPolicy, BackgroundPolicy, ColorPolicy
    doc = ezdxf.readfile(path_dxf)
    lay = doc.layouts.get(layout) if layout else doc.modelspace()
    fig = plt.figure(); ax = fig.add_axes([0, 0, 1, 1])
    ctx = RenderContext(doc)
    cfg = Configuration(lineweight_policy=LineweightPolicy.ABSOLUTE, background_policy=BackgroundPolicy.WHITE,
                        color_policy=ColorPolicy.BLACK, lineweight_scaling=1.0)
    Frontend(ctx, MatplotlibBackend(ax), config=cfg).draw_layout(lay, finalize=True)
    if layout:
        W, H = (594, 420) if 'A2' in (lay.dxf.name or '') else (None, None)
    fig.set_size_inches(16.5, 11.7 if True else 8)
    fig.savefig(path_png, dpi=dpi, facecolor='white'); plt.close(fig)

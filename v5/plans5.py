"""v5 floor plans + roof plan -> DXF (AutoCAD), one file per floor, site coordinates (mm). Same engine as v4/plans4.py
(cad4 blocks, layers, title block) on the v5 data (plan5).  python3 v5/plans5.py [GF L1 L2 RF] -> v5/out/cad/TT5-A-10x-*.dxf"""
import os, sys, math
import numpy as np
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, box
from shapely.ops import unary_union, polylabel
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(1, os.path.join(HERE, '..', 'v4'))
import plan5 as M
import cad4 as K
from plan5 import P, d, tdir, g, DB, C, RING
from cad4 import mm, text, mtext, draw_shape, add_poly, rot_for

OUT = os.path.join(HERE, 'out', 'cad'); os.makedirs(OUT, exist_ok=True)
SCALE = 200
PRI = dict(RC=5, EXT=4, INT=3, GL=2, RAIL=1)
FLNAME = dict(GF='GROUND FLOOR PLAN', L1='FIRST FLOOR PLAN', L2='SECOND FLOOR PLAN', RF='ROOF PLAN')
FLDWG = dict(GF='A-101', L1='A-102', L2='A-103', RF='A-104')

# ================================================================================ walls from room edges
def room_edges(r):
    """[(kind, geom, type)]: ('arc', (rad, b0, b1)) / ('rad', (b, r0, r1)) / ('seg', (p0, p1))"""
    w = r['walls']
    if r['key'] == 'L12':                         # hall: inner arc, 2 radial sides (INT beside the rooms, EXT on the terrace), chord
        T = M.TRUSS['r']
        return [('arc', (M.R_IN, g(9), g(11)), w['i']),
                ('rad', (g(9), M.R_IN, M.R_L1W), w['s0']), ('rad', (g(9), M.R_L1W, T), 'EXT'),
                ('rad', (g(11), M.R_IN, M.R_L1W), w['s1']), ('rad', (g(11), M.R_L1W, T), 'EXT'),
                ('seg', (P(T, g(9)), P(T, g(11))), w['o'])]
    return [('arc', (r['r0'], r['b0'], r['b1']), w['i']), ('arc', (r['r1'], r['b0'], r['b1']), w['o']),
            ('rad', (r['b0'], r['r0'], r['r1']), w['s0']), ('rad', (r['b1'], r['r0'], r['r1']), w['s1'])]

def occupied(fl):
    gs = [r['poly'] for r in M.ROOMS if r['fl'] == fl] + [c['poly'] for c in M.CORE.values()]
    return unary_union(gs)

def merge(intervals):
    """[(a, b, type)] on one line -> non-overlapping [(a, b, type)] with the highest priority winning"""
    xs = sorted(set([a for a, b, t in intervals] + [b for a, b, t in intervals]))
    out = []
    for a, b in zip(xs[:-1], xs[1:]):
        if b - a < 1e-6: continue
        m = (a + b) / 2
        ts = [t for a0, b0, t in intervals if a0 - 1e-6 <= m <= b0 + 1e-6]
        if not ts: continue
        t = max(ts, key=lambda q: PRI[q])
        if out and out[-1][2] == t and abs(out[-1][1] - a) < 1e-6: out[-1] = (out[-1][0], b, t)
        else: out.append((a, b, t))
    return out

def floor_walls(fl):
    """-> list of (type, geom-kind, data) after merging all room edges + the core walls"""
    occ = occupied(fl).buffer(0.01)
    arcs, rads, segs = {}, {}, []
    def probe_open(kind, data, side_pts):
        return not any(occ.contains(Point(p)) for p in side_pts)
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        for kind, data, t in room_edges(r):
            if t is None: continue
            if kind == 'seg': segs.append((t, data)); continue
            if t == 'INT':        # a wall with nothing on its other side is an external wall
                if kind == 'arc':
                    rr, b0, b1 = data; bm = (b0 + b1) / 2
                    inside = r['poly'].contains(Point(P(rr + 0.3, bm)))
                    q = P(rr - 0.3, bm) if inside else P(rr + 0.3, bm)
                else:
                    b, r0, r1 = data; rm = (r0 + r1) / 2
                    inside = r['poly'].contains(Point(P(rm, b + 0.6)))
                    q = P(rm, b - 0.6) if inside else P(rm, b + 0.6)
                if not occ.contains(Point(q)): t = 'EXT'
            if kind == 'arc':
                rr, b0, b1 = data; arcs.setdefault(round(rr, 3), []).append((b0, b1, t))
            else:
                b, r0, r1 = data; rads.setdefault(round(b % 360, 4), []).append((r0, r1, t))
    # cores: RC box + separating wall between lift and stair + lift / riser divider
    for c in M.CORE.values():
        if fl == 'L2' and False: pass
        arcs.setdefault(round(M.R_GAL, 3), []).append((c['b0'], c['b1'], 'RC'))
        arcs.setdefault(round(M.R_MID, 3), []).append((c['b0'], c['b1'], 'RC'))
        rads.setdefault(round(c['b0'] % 360, 4), []).append((M.R_GAL, M.R_MID, 'RC'))
        rads.setdefault(round(c['b1'] % 360, 4), []).append((M.R_GAL, M.R_MID, 'RC'))
        rads.setdefault(round(c['b_sep'] % 360, 4), []).append((M.R_GAL, M.R_MID, 'RC'))
        lb0, lb1 = sorted([c['b_sep'], c['b0'] if c['s'] == 1 else c['b1']])
        arcs.setdefault(round(c['lift_r'][1] + 0.1, 3), []).append((lb0, lb1, 'INT'))
    out = []
    for rr, iv in arcs.items():
        for a, b, t in merge(iv): out.append((t, 'arc', (rr, a, b)))
    for b, iv in rads.items():
        for a, c_, t in merge(iv): out.append((t, 'rad', (b, a, c_)))
    for t, (p0, p1) in segs: out.append((t, 'seg', (p0, p1)))
    return out

def wall_poly(kind, data, t):
    th = M.WALL_T[t]
    if kind == 'arc':
        rr, b0, b1 = data; e = math.degrees(th / 2 / rr)
        return M.sector(b0 - e, b1 + e, rr - th / 2, rr + th / 2, 0.5)
    if kind == 'rad':
        b, r0, r1 = data
        a, n = d(b), tdir(b); p0, p1 = P(r0 - th / 2, b), P(r1 + th / 2, b)
        return Polygon([p0 + n * th / 2, p1 + n * th / 2, p1 - n * th / 2, p0 - n * th / 2])
    p0, p1 = np.asarray(data[0]), np.asarray(data[1]); a = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-a[1], a[0]])
    p0, p1 = p0 - a * th / 2, p1 + a * th / 2
    return Polygon([p0 + n * th / 2, p1 + n * th / 2, p1 - n * th / 2, p0 - n * th / 2])

# ================================================================================ doors
def door_frame(r, dr):
    """-> point, wall tangent (unit), normal pointing INTO the room, wall type"""
    w = r['walls']
    if dr.edge in ('i', 'o'):
        rr = r['r0'] if dr.edge == 'i' else r['r1']
        b = r['b0'] + dr.at * (r['b1'] - r['b0'])
        p = P(rr, b); t = tdir(b); n = d(b) * (1 if dr.edge == 'i' else -1)
    else:
        b = r['b0'] if dr.edge == 's0' else r['b1']
        rr = r['r0'] + dr.at * (r['r1'] - r['r0'])
        p = P(rr, b); t = d(b); n = tdir(b) * (1 if dr.edge == 's0' else -1)
    return p, t, n, w[dr.edge]

def opening_poly(p, t, w):
    n = np.array([-t[1], t[0]])
    return Polygon([p - t * w / 2 + n * 0.4, p + t * w / 2 + n * 0.4, p + t * w / 2 - n * 0.4, p - t * w / 2 - n * 0.4])

def place_door(msp, doc, p, t, n, w, kind, swing='in', hinge='L'):
    if kind == 'OP': return
    name = K.door_block(doc, kind, w)
    sw = n if swing == 'in' else -n
    rot = K.ang(t); left = np.array([-t[1], t[0]])
    ys = 1.0 if np.dot(left, sw) > 0 else -1.0
    xs = 1.0 if hinge == 'L' else -1.0
    msp.add_blockref(name, mm(p), dxfattribs=dict(layer='A-DOOR', rotation=rot, xscale=xs, yscale=ys))

# ================================================================================ furniture
def ins(msp, name, p, front, layer='A-FURN', sx=1.0):
    msp.add_blockref(name, mm(p), dxfattribs=dict(layer=layer, rotation=rot_for(front), xscale=sx))

def on_rad(r, side, rr, depth):
    """point + inward normal for an item of `depth` standing against radial wall `side` (0 = b0, 1 = b1) at radius rr"""
    bw = r['b0'] if side == 0 else r['b1']
    n = tdir(bw) * (1 if side == 0 else -1)
    return P(rr, bw) + n * (0.075 + depth / 2), n

def on_arc(r, which, b, depth):
    rr = r['r0'] if which == 'i' else r['r1']
    n = d(b) * (1 if which == 'i' else -1)
    return P(rr, b) + n * (0.075 + depth / 2), n

def bspan(r, frac): return r['b0'] + frac * (r['b1'] - r['b0'])
def into(r): return -d((r['b0'] + r['b1']) / 2)

def rr_(r, f): return r['r0'] + f * (r['r1'] - r['r0'])
def furnish(msp, r):
    """v5 furniture: every item placed clear of the column lines (C 12.6 / D 15.1 / E 19.8 / F 22.4 sit on the radial walls)"""
    k = r['kind']; F = 'A-FURN'; X = 'P-FIXT'
    bm = (r['b0'] + r['b1']) / 2; depth = r['r1'] - r['r0'] if r['r1'] else 0
    if k == 'shop':
        p, n = on_arc(r, 'i', bspan(r, 0.72), 0.6); ins(msp, 'F-COUNTER', p + n * 0.9, n)
        for side in (0, 1):
            for rr in (13.8, 17.3):
                p, n = on_rad(r, side, rr, 0.45); ins(msp, 'F-SHELF', p, n)
        ins(msp, 'F-DISPLAY', P(16.6, bm), d(bm))
        p, n = on_arc(r, 'o', bm, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'store':
        if r['key'] == 'L13':                                     # dry store: dumbwaiter on the GF freezer's
            p, n = on_rad(r, 1, 16.0, 0.8); ins(msp, 'P-DUMBWAITER', p, n, X)
            p, n = on_rad(r, 0, 17.4, 0.45); ins(msp, 'F-SHELF', p, n)
            p, n = on_arc(r, 'o', bspan(r, 0.5), 0.45); ins(msp, 'F-SHELF', p, n)
        elif depth < 3.0:
            for f in (0.3, 0.7):
                p, n = on_arc(r, 'o', bspan(r, f), 0.45); ins(msp, 'F-SHELF', p, n)
        else:
            cols = [rc for rc in (12.6, 15.1, 19.8, 22.4) if r['r0'] < rc < r['r1']]
            for side in (0, 1):
                for rr in np.arange(r['r0'] + 1.2, r['r1'] - 0.9, 2.0):
                    if any(abs(rr - rc) < 1.15 for rc in cols): continue
                    p, n = on_rad(r, side, rr, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'handwash':
        for side in (0, 1):
            for rr in (13.4, 14.2, 15.9):
                p, n = on_rad(r, side, rr, 0.45); ins(msp, 'P-BASIN', p, n, X)
    elif k == 'janitor':
        p, n = on_rad(r, 0, (r['r0'] + r['r1']) / 2, 0.6); ins(msp, 'P-MOPSINK', p, n, X)
        p, n = on_arc(r, 'o', bspan(r, 0.6), 0.45); ins(msp, 'F-SHELF', p, n, sx=0.6)
    elif k == 'plant':
        if depth > 3.0:
            p, n = on_arc(r, 'o', bm, 0.6); ins(msp, 'F-PANEL', p, n)
            p, n = on_rad(r, 1, r['r0'] + 1.0, 1.0); ins(msp, 'F-RACK', p, n)
        else:
            p, n = on_arc(r, 'i' if r['walls']['i'] else 'o', bm, 1.0); ins(msp, 'F-RACK', p, n)
    elif k in ('wc_m', 'wc_f', 'staff_m', 'staff_f'):
        if r['fl'] == 'GF':      # R15.2-22.5 behind the core, entry from the verandah
            p, n = on_rad(r, 0, 16.3, 2.0); ins(msp, 'P-OKUWC', p, n, X)
            for rr in (17.85, 18.75):
                p, n = on_rad(r, 0, rr, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
            if k == 'wc_f':
                for rr in (16.05, 16.95, 17.85, 18.75):
                    p, n = on_rad(r, 1, rr, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
            elif k == 'wc_m':
                for rr in (16.0, 16.7, 17.4, 18.1):
                    p, n = on_rad(r, 1, rr, 0.35); ins(msp, 'P-URINAL', p, n, X)
            else:
                p, n = on_rad(r, 1, 16.1, 0.9); ins(msp, 'P-SHOWER', p, n, X)
                p, n = on_rad(r, 1, 17.6, 0.5); ins(msp, 'F-LOCKER', p, n)
                p, n = on_rad(r, 0, 21.0, 0.45); ins(msp, 'F-BENCH', p + n * 0.6, n)
            for rr in (20.6, 21.3):
                p, n = on_rad(r, 1, rr, 0.45); ins(msp, 'P-BASIN', p, n, X)
        else:                    # L1 R15.2-19.9 behind core A, entry from the terrace walk
            p, n = on_rad(r, 0, 16.3, 2.0); ins(msp, 'P-OKUWC', p, n, X)
            for rr in (16.05, 16.95, 17.85):
                p, n = on_rad(r, 1, rr, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
            if k == 'wc_m':
                for rr in (17.9, 18.6):
                    p, n = on_rad(r, 0, rr, 0.35); ins(msp, 'P-URINAL', p, n, X)
            else:
                p, n = on_rad(r, 0, 17.9, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
            for f in (0.17, 0.83):
                p, n = on_arc(r, 'o', bspan(r, f), 0.45); ins(msp, 'P-BASIN', p, n, X)
    elif k == 'wc_oku':
        p, n = on_arc(r, 'i', bm, 2.0); ins(msp, 'P-OKUWC', p, n, X)
    elif k == 'parents':
        for rr in (16.4, 18.0):
            p, n = on_rad(r, 0, rr, 0.45); ins(msp, 'F-SOFA', p + n * 0.2, n, sx=0.5)
        p, n = on_rad(r, 1, 17.0, 0.6); ins(msp, 'F-COUNTER', p, n)
        p, n = on_rad(r, 1, 19.0, 0.45); ins(msp, 'P-BASIN', p, n, X)
        p, n = on_rad(r, 0, 21.0, 0.85); ins(msp, 'F-SOFA', p, n)
    elif k == 'servery':
        p, n = on_arc(r, 'i', bm, 0.6); ins(msp, 'F-COUNTER', p + n * 0.6, -n)
        p, n = on_arc(r, 'o', bm, 0.6); ins(msp, 'F-COUNTER', p, n)
    elif k == 'kitchen':
        p, n = on_rad(r, 0, 18.0, 0.6); ins(msp, 'P-SINK2', p, n, X)
        p, n = on_rad(r, 0, 20.9, 0.6); ins(msp, 'P-STOVE', p, n, X)
        p, n = on_rad(r, 1, 17.6, 0.7); ins(msp, 'P-FRIDGE', p, n, X)
        p, n = on_rad(r, 1, 21.0, 0.45); ins(msp, 'F-SHELF', p, n)
        p, n = on_arc(r, 'o', bspan(r, 0.3), 0.45); ins(msp, 'F-SHELF', p, n, sx=0.8)
    elif k == 'dining':
        for rr, fs in ((14.1, (0.3, 0.7)), (17.3, (0.25, 0.62)), (20.7, (0.22, 0.5, 0.78))):
            for f in fs: ins(msp, 'F-TABLE4', P(rr, bspan(r, f)), d(bm))
    elif k == 'security':
        p, n = on_rad(r, 0, 16.8, 0.7); ins(msp, 'F-DESK', p + n * 0.1, -n)
        p, n = on_rad(r, 1, 16.9, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'firstaid':
        p, n = on_rad(r, 1, 21.0, 0.8); ins(msp, 'F-BED', p, d(r['b1']))
        p, n = on_rad(r, 0, 19.2, 0.45); ins(msp, 'P-BASIN', p, n, X)
        p, n = on_rad(r, 0, 21.3, 0.7); ins(msp, 'F-DESK', p, n)
    elif k == 'freezer':
        p, n = on_rad(r, 0, 13.9, 1.4); ins(msp, 'F-COLDROOM', p, n)
        p, n = on_rad(r, 1, 16.0, 0.8); ins(msp, 'P-DUMBWAITER', p, n, X)
    elif k == 'loading':
        for f, rr in ((0.35, 18.5), (0.65, 18.5), (0.5, 21.0)): ins(msp, 'F-PALLET', P(rr, bspan(r, f)), d(bm))
    elif k == 'gallery':
        for f in (0.2, 0.5, 0.8): ins(msp, 'F-PLINTH', P(13.9, bspan(r, f)), d(bm))
        for f in (0.25, 0.75): ins(msp, 'F-PLINTH', P(17.4, bspan(r, f)), d(bm))
        for f in (0.12, 0.38, 0.62, 0.88):
            p, n = on_arc(r, 'o', bspan(r, f), 0.45); ins(msp, 'F-DISPLAY', p, n, sx=0.8)
    elif k == 'office':
        if r['b1'] - r['b0'] > 20:
            for f in (0.22, 0.5, 0.78):
                for rr in (16.6, 18.3): ins(msp, 'F-DESK', P(rr, bspan(r, f)), -d(bspan(r, f)))
        else:
            p, n = on_arc(r, 'o', bm, 0.7); ins(msp, 'F-DESK', p + n * 0.1, -n)
            p, n = on_rad(r, 1, (r['r0'] + r['r1']) / 2, 0.45); ins(msp, 'F-SHELF', p, n, sx=0.8)
    elif k == 'manager':
        ins(msp, 'F-DESK', P(17.0, bm), -d(bm)); ins(msp, 'F-TABLE2', P(18.6, bspan(r, 0.72)), d(bm))
        p, n = on_rad(r, 1, 17.0, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'meeting':
        ins(msp, 'F-MEET8', P(16.4, bm), tdir(bm))
    elif k == 'reception':
        ins(msp, 'F-COUNTER', P(17.0, bspan(r, 0.6)), d(bm))
        p, n = on_rad(r, 1, 18.5, 0.85); ins(msp, 'F-SOFA', p, n)
    elif k == 'pantry':
        p, n = on_rad(r, 0, 14.0, 0.6); ins(msp, 'P-SINK2', p, n, X)
        p, n = on_rad(r, 0, 16.0, 0.7); ins(msp, 'P-FRIDGE', p, n, X)
        p, n = on_rad(r, 1, 17.5, 0.85); ins(msp, 'F-SOFA', p, n)
        ins(msp, 'F-TABLE4', P(16.8, bspan(r, 0.42)), d(bm))
    elif k == 'rest':
        p, n = on_arc(r, 'i', bm, 0.85); ins(msp, 'F-SOFA', p, n)
        ins(msp, 'F-TABLE2', P(18.0, bm), d(bm))
    elif k == 'hall':
        ins(msp, 'F-ISLAND', P(14.6, g(10)), tdir(g(10)))                 # dapur rewang cooking island
        for b in (bc_ := (M.bc(9), M.bc(10))):
            for rr in (17.6, 20.9): ins(msp, 'F-RTABLE8', P(rr, b), d(b))
    elif k == 'terrace':
        for f in (0.25, 0.75): ins(msp, 'F-TABLE4', P(16.4, bspan(r, f)), d(bm))
        p, n = on_rad(r, 0, 17.6, 0.45); ins(msp, 'F-BENCH', p, n)
        p, n = on_rad(r, 1, 17.6, 0.45); ins(msp, 'F-BENCH', p, n)
    elif k == 'landing':
        p, n = on_rad(r, 0, 13.1, 0.45); ins(msp, 'F-BENCH', p, n)
    elif k == 'family':
        for f in (0.18, 0.82):
            p, n = on_arc(r, 'o', bspan(r, f), 0.85); ins(msp, 'F-SOFA', p, n)
        ins(msp, 'F-MAT', P(12.9, bm), d(bm))
    elif k in ('wudhu_m', 'wudhu_f'):
        for rr in (11.9, 12.6, 13.3, 14.0):
            p, n = on_rad(r, 1, rr, 0.55); ins(msp, 'P-WUDHU', p, n, X)
        p, n = on_rad(r, 0, 14.4, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
        p, n = on_arc(r, 'i', bspan(r, 0.25), 0.35); ins(msp, 'F-SHOES', p, n, sx=0.5)
    elif k == 'surau':
        q = d(M.QIBLA); pg = r['poly'].buffer(-0.3)
        far = max(pg.exterior.coords, key=lambda c: np.dot(np.array(c) - C, q))
        for i in range(8):
            o = np.array(far) - q * (0.9 + 1.2 * i); tt = np.array([q[1], -q[0]])
            ln = LineString([o - tt * 30, o + tt * 30]).intersection(pg)
            if ln.is_empty: break
            for seg in ([ln] if ln.geom_type == 'LineString' else list(ln.geoms)):
                msp.add_line(mm(seg.coords[0]), mm(seg.coords[-1]), dxfattribs=dict(layer=F, linetype='DASHED'))
        p, n = on_arc(r, 'i', bspan(r, 0.5), 0.35); ins(msp, 'F-SHOES', p, n)
        c0 = np.array(far) - q * 0.4
        msp.add_blockref('QIBLA', mm(c0 - q * 3.0), dxfattribs=dict(layer='A-ANNO-SYMB', rotation=rot_for(q), xscale=SCALE * 0.6, yscale=SCALE * 0.6))

# ================================================================================ cores
def draw_core(msp, c, fl):
    """curved dog-leg stair + lift + riser; plan cut at +1.2 m above the floor.
    flight A (inner) rises from the floor landing at the lift end to the half landing at the far end,
    flight B (outer) rises from the half landing back to the floor landing above."""
    L = 'A-FLOR-STRS'; O = 'A-FLOR-OVHD'
    s = c['s']; st0, st1 = c['stair_b']; wl = c['wA']
    def deg(x): return math.degrees(x / wl)
    def riser_bearings(run):
        b0 = st0 + s * deg(run['land']); b1 = st1 - s * deg(run['land'])
        return [b0 + (b1 - b0) * i / (run['nA'] - 1) for i in range(run['nA'])]
    def lines(rr, bs, layer, solid_to=None):
        for i, b in enumerate(bs):
            lay = layer if (solid_to is None or i <= solid_to) else O
            msp.add_line(mm(P(rr[0], b)), mm(P(rr[1], b)), dxfattribs=dict(layer=lay))
    def arrow(rw, bs, label, at_end):
        pts = [mm(P(rw, b)) for b in np.linspace(bs[0], bs[-1], 14)]
        msp.add_lwpolyline(pts, dxfattribs=dict(layer=L))
        tip = P(rw, bs[-1]); back = P(rw, bs[-1] - (bs[-1] - bs[0]) * 0.12)
        tv = (tip - back) / np.linalg.norm(tip - back); nv = np.array([-tv[1], tv[0]])
        msp.add_lwpolyline([mm(tip - tv * 0.45 + nv * 0.18), mm(tip), mm(tip - tv * 0.45 - nv * 0.18)], dxfattribs=dict(layer=L))
        text(msp, label, mm(P(rw, bs[0] - s * deg(0.45))), 0.9 * SCALE, L)
    runs = {r['f0']: r for r in c['runs']}
    up = runs.get(fl); dn = next((r for r in c['runs'] if r['f1'] == fl), None)
    cut = 6
    for rr in (c['rA'][1], c['rB'][0]):       # handrails on the well
        msp.add_lwpolyline([mm(P(rr, b)) for b in np.linspace(st0, st1, 40)], dxfattribs=dict(layer='A-FLOR-HRAL'))
    if up:
        bs = riser_bearings(up)
        lines(c['rA'], bs, L, solid_to=cut)
        if dn: lines(c['rB'], riser_bearings(dn), L)
        else: lines(c['rB'], bs, O)
        bb = (bs[cut] + bs[cut + 1]) / 2
        ri, ro = c['rA'][0] - 0.1, c['rA'][1] + 0.1; rm = (ri + ro) / 2
        zz = [P(ri, bb - s * 1.2), P(rm - 0.1, bb - s * 0.2), P(rm, bb + s * 1.0), P(rm + 0.1, bb - s * 0.4), P(ro, bb + s * 0.6)]
        msp.add_lwpolyline([mm(q) for q in zz], dxfattribs=dict(layer=L))
        arrow(c['wA'], [bs[0] - s * deg(0.3)] + bs[:cut + 1], 'UP', True)
        if dn:
            bd = riser_bearings(dn)[::-1]
            arrow(c['wB'], [bd[0] + s * deg(0.3)] + bd, 'DN', True)
        # half landing edge
    else:
        bs = riser_bearings(dn)
        lines(c['rA'], bs, L); lines(c['rB'], bs, L)
        bd = bs[::-1]
        arrow(c['wB'], [bd[0] + s * deg(0.3)] + bd, 'DN', True)
    # lift: car outline + cross
    lb0, lb1 = sorted(c['lift']); lr0, lr1 = c['lift_r']
    car = M.sector(lb0 + 0.6, lb1 - 0.6, lr0 + 0.15, lr1 - 0.2, 0.5)
    draw_shape(msp, car, L)
    cx = [P(lr0 + 0.15, lb0 + 0.6), P(lr1 - 0.2, lb1 - 0.6)]; cy = [P(lr0 + 0.15, lb1 - 0.6), P(lr1 - 0.2, lb0 + 0.6)]
    msp.add_line(mm(cx[0]), mm(cx[1]), dxfattribs=dict(layer=L)); msp.add_line(mm(cy[0]), mm(cy[1]), dxfattribs=dict(layer=L))
    text(msp, 'LIFT', mm(P((lr0 + lr1) / 2, (lb0 + lb1) / 2)), 0.8 * SCALE, 'A-AREA-IDEN')
    text(msp, 'RISER', mm(P((c['riser_r'][0] + c['riser_r'][1]) / 2, (lb0 + lb1) / 2)), 0.7 * SCALE, 'A-AREA-IDEN')
    text(msp, c['name'], mm(P(13.1, st1 - s * deg(0.95))), 1.4 * SCALE, 'A-AREA-IDEN', style='TT-BOLD', rot=0)

def core_openings(c, fl):
    """door openings in the RC walls: stair door (floor landing, to the walk / arcade), lift door, riser door"""
    s = c['s']; st0 = c['stair_b'][0]
    out = []
    land = c['runs'][0]['land']
    bd = st0 + s * math.degrees(land / 2 / M.R_GAL)
    out.append((P(M.R_GAL, bd), tdir(bd), d(bd), 1.2, 'D', 'in'))
    lb = (c['lift'][0] + c['lift'][1]) / 2
    out.append((P(M.R_GAL, lb), tdir(lb), d(lb), 1.0, 'SL', 'in'))
    rr = (c['riser_r'][0] + c['riser_r'][1]) / 2
    out.append((P(rr, c['b_sep']), d(c['b_sep']), tdir(c['b_sep']) * (-s), 0.6, 'D', 'in'))
    return out

# ================================================================================ grid, columns, marks
def draw_grid(msp, fl):
    r0, r1 = 7.0, 31.5 if fl != 'RF' else 32.5
    for i, b in enumerate(M.GRIDS):
        msp.add_line(mm(P(r0, b)), mm(P(r1, b)), dxfattribs=dict(layer='A-GRID'))
        p = P(r1 + 1.0, b)
        ref = msp.add_blockref('GRID-BUBBLE', mm(p), dxfattribs=dict(layer='A-GRID-IDEN', xscale=SCALE * 0.6, yscale=SCALE * 0.6))
        ref.add_auto_attribs(dict(GRID=str(i + 1)))
    for rk, rr in RING.items():
        if fl == 'L2' and rk not in 'ABC': continue
        msp.add_circle(mm(C), rr * 1000, dxfattribs=dict(layer='A-GRID'))
        b = 47.7 if rk in 'ACE' else 49.7
        p = P(rr, 357.0 if rk in 'ACE' else 352.5)
    # ring bubbles sit on their ring inside the Timur gate pass (always open on every floor)
    for rk, rr in RING.items():
        if fl == 'L2' and rk not in 'ABC': continue
        ref = msp.add_blockref('GRID-BUBBLE', mm(P(rr, M.bc(2) + 2.2)), dxfattribs=dict(layer='A-GRID-IDEN', xscale=SCALE * 0.45, yscale=SCALE * 0.45))
        ref.add_auto_attribs(dict(GRID=rk))

def draw_columns(msp, fl):
    for rk, b, x, y, dia in M.columns('GF' if fl == 'GF' else fl):
        msp.add_blockref(f'COL-{int(dia * 1000)}', (x * 1000, y * 1000), dxfattribs=dict(layer='S-COLS'))

def section_marks(msp, fl):
    # A-A along 152.7 / 332.7 (Laman Temu bay k10 -> k22), B-B along 62.7 / 242.7 (core A -> Tengah gate)
    for nm, b, sh in (('A', M.bc(10), 'A-201'), ('B', M.bc(4), 'A-201')):
        p0, p1 = P(42.0, b), P(42.0, b + 180)
        msp.add_line(mm(p0), mm(p1), dxfattribs=dict(layer='A-ANNO-SYMB', linetype='PHANTOM'))
        look = tdir(b) * -1          # looking towards decreasing bearing (A: towards the truss at 145.2)
        for p in (p0, p1):
            ref = msp.add_blockref('SECTION-MARK', mm(p), dxfattribs=dict(layer='A-ANNO-SYMB', rotation=rot_for(look), xscale=SCALE * 0.8, yscale=SCALE * 0.8))
            ref.add_auto_attribs(dict(ID=nm, SHEET=sh))

def level(msp, p, s, name=None):
    ref = msp.add_blockref('LEVEL-PLAN', mm(p), dxfattribs=dict(layer='A-FLOR-LEVL', xscale=SCALE * 0.8, yscale=SCALE * 0.8))
    ref.add_auto_attribs(dict(LEVEL=s))

def zfmt(z): return ('+' if z > 0 else ('±' if abs(z) < 1e-6 else '-')) + f'{abs(z):.3f}'

def room_tags(msp, fl):
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        pg = r['poly']
        lab = polylabel(pg.buffer(-0.2), 0.05)
        # wrap width from the horizontal extent through the label point
        ln = LineString([(lab.x - 40, lab.y), (lab.x + 40, lab.y)]).intersection(pg.buffer(-0.25))
        segs = [ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))
        segs = [q for q in segs if q.distance(lab) < 0.05] or segs
        wdt = max(1.5, segs[0].length if segs else 2.0)
        small = pg.area < 12
        h = (1.5 if small else 1.8) * SCALE * (0.8 if SCALE > 300 else 1.0)
        name = r['name'].replace(' · ', '\\P')
        mt = mtext(msp, name, mm((lab.x, lab.y + 0.35)), h, width=wdt * 1000, attach=8)
        area = pg.buffer(-0.075, join_style=2).area
        ref = msp.add_blockref('ROOM-TAG', mm((lab.x, lab.y - 0.15)), dxfattribs=dict(layer='A-AREA-IDEN', xscale=SCALE * 0.85, yscale=SCALE * 0.85))
        ref.add_auto_attribs(dict(NO=r['key'], AREA=f'{area:.1f} M²' if r['kind'] not in ('balcony', 'terrace', 'reading') else 'OPEN'))

# ================================================================================ per-floor content
def court(msp, fl):
    if fl == 'GF':
        msp.add_circle(mm(C), M.R_COURT * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
        msp.add_circle(mm(C), M.R_POOL * 1000, dxfattribs=dict(layer='L-WATR'))
        msp.add_circle(mm(C), (M.R_POOL - 0.25) * 1000, dxfattribs=dict(layer='L-WATR'))
        msp.add_circle(mm(C), M.R_OC * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        msp.add_circle(mm(C), 250, dxfattribs=dict(layer='S-COLS'))
        for rr, n in ((4.6, 8), (7.1, 17)):
            for i in range(n):
                b = 360 * i / n + (11.25 if n == 8 else 0)
                ins(msp, 'F-TABLE4', P(rr, b), d(b))
        mtext(msp, 'TALAM COURT\\PFFL +3.300 · 100 SEATS', mm(P(5.9, 205.0)), 1.6 * SCALE, width=6000, layer='A-AREA-IDEN')
        text(msp, 'TITIK · RAIN POOL', mm(C + np.array([0, -1.45])), 0.9 * SCALE, 'A-AREA-IDEN')
        # arcade edge + verandah (L1 over, dashed)
        msp.add_circle(mm(C), M.R_ARC0 * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        msp.add_circle(mm(C), M.R_OR1 * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        text(msp, 'ARCADE', mm(P(10.9, 312.0)), 1.4 * SCALE, 'A-AREA-IDEN', rot=0)
        text(msp, 'VERANDAH (L1 OVER)', mm(P(24.75, 268.0)), 1.3 * SCALE, 'A-AREA-IDEN', rot=90 - 268 + 180)
    else:
        # court void below + walk balustrade at R9.5
        b_lo, b_hi = (g(13), g(7) + 360) if fl == 'L2' else (0, 360)
        for rr in (M.R_ARC0, M.R_ARC0 + 0.06):
            msp.add_lwpolyline([mm(P(rr, b)) for b in np.linspace(b_lo, b_hi, 300)], dxfattribs=dict(layer='A-FLOR-HRAL'))
        msp.add_line(mm(P(9.4, 40)), mm(P(9.4, 220)), dxfattribs=dict(layer='A-FLOR-VOID'))
        msp.add_line(mm(P(9.4, 130)), mm(P(9.4, 310)), dxfattribs=dict(layer='A-FLOR-VOID'))
        text(msp, 'VOID OVER TALAM COURT', mm(C + np.array([0, 3.5])), 1.6 * SCALE, 'A-AREA-IDEN')
        msp.add_circle(mm(C), M.R_OC * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        msp.add_circle(mm(C), 250, dxfattribs=dict(layer='S-COLS'))
        text(msp, 'WALK', mm(P(10.25, 200.0 if fl == 'L1' else 300.0)), 1.2 * SCALE, 'A-AREA-IDEN')

def gaps_bridge(msp, fl):
    if fl != 'L1': return
    walks = unary_union([LineString([P(M.R_IR1 - 0.05, M.bc(k)), P(M.R_OR0 + 0.05, M.bc(k))]).buffer(M.WALK_W / 2, cap_style=2) for k in M.GATES.values()])
    openb = unary_union([M.sector(g(k), g(k) + DB, 14, 23) for k in list(M.GATES.values()) + list(M.PLAZA)])
    for r0, r1 in ((M.R_IR1, M.R_BG0), (M.R_BG1, M.R_OR0)):
        gap = M.ann(r0, r1).difference(walks)
        roofl = gap.difference(openb); void = gap.intersection(openb)
        draw_shape(msp, roofl, 'A-FLOR-OTLN', hatch=True, hatch_layer='A-FLOR-PATT', pattern='ANSI37', pscale=SCALE * 0.9, outline=False)
        for q in [void] if void.geom_type == 'Polygon' else list(getattr(void, 'geoms', [])):
            if q.area < 0.2: continue
            draw_shape(msp, q, 'A-FLOR-VOID')
            cs = list(q.exterior.coords); a, b = np.array(cs[0]), np.array(cs[len(cs) // 2])
    # bridge edges with balustrades, walkway edges
    for rr in (M.R_BG0, M.R_BG1):
        arc = M.ann(rr - 0.03, rr + 0.03).difference(walks.buffer(0.02))
        draw_shape(msp, arc, 'A-FLOR-HRAL')
    for rr in (M.R_IR1, M.R_OR0):
        msp.add_circle(mm(C), rr * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
    for k in M.GATES.values():
        b = M.bc(k); n = tdir(b)
        for sgn in (-1, 1):
            for (a0, a1) in ((M.R_IR1, M.R_BG0), (M.R_BG1, M.R_OR0)):
                msp.add_line(mm(P(a0, b) + n * sgn * M.WALK_W / 2), mm(P(a1, b) + n * sgn * M.WALK_W / 2), dxfattribs=dict(layer='A-FLOR-HRAL'))
    text(msp, 'RING BRIDGE', mm(P(18.5, 296.0)), 1.4 * SCALE, 'A-AREA-IDEN', rot=90 - 296 + 180 + 180)
    for b in (66.0, 250.0):
        text(msp, 'OPAL ROOFLIGHT OVER GF', mm(P(16.25, b)), 0.85 * SCALE, 'A-ANNO-NOTE', rot=90 - b)
    # fins on ring F (open at the gates, none on the truss facade)
    skip = [M.sector(g(k), g(k) + DB, 20, 30) for k in M.GATES.values()] + [M.sector(g(9), g(11), 20, 30)]
    e2 = M.EXT['E2']; O2, a2, n2 = M.ext_stair_frame(e2)
    skip.append(M.sector(M.brg(O2) - 0.8, M.brg(O2) + ((M.brg(O2 + a2 * 1.8) - M.brg(O2) + 180) % 360 - 180) + 0.8, 20, 30))
    skip = unary_union(skip)
    for i in range(int(360 / 1.5)):
        b = i * 1.5 + 0.75
        p = P(M.R_OR1, b)
        if skip.contains(Point(p)): continue
        fin = Polygon([P(M.R_OR1 - 0.05, b) + tdir(b) * 0.04, P(M.R_OR1 + 0.55, b) + tdir(b) * 0.04,
                       P(M.R_OR1 + 0.55, b) - tdir(b) * 0.04, P(M.R_OR1 - 0.05, b) - tdir(b) * 0.04])
        draw_shape(msp, fin, 'A-WALL-EXT')
    msp.add_circle(mm(C), M.R_OS * 1000, dxfattribs=dict(layer='A-FLOR-OTLN')) if False else None
    edge = LineString([P(M.R_OR1, b) for b in np.linspace(g(11), g(9) + 360, 400)])
    msp.add_lwpolyline([mm(q) for q in edge.coords], dxfattribs=dict(layer='A-FLOR-OTLN'))
    e2 = M.EXT['E2']; O, a, n = M.ext_stair_frame(e2)
    link = Polygon([O - n * (e2['w'] / 2) + a * 0.0, O - n * (e2['w'] / 2) + a * 1.8, P(M.R_OR1, M.brg(O + a * 1.8)), P(M.R_OR1, M.brg(O))])
    draw_shape(msp, link, 'A-FLOR-OTLN')
    text(msp, 'FIN WALK', mm(P(25.75, 210.0)), 1.1 * SCALE, 'A-AREA-IDEN', rot=90 - 210 + 180)
    # Anjung Temu deck + E1 stair
    deck = M.sector(g(9), g(11), M.R_OR1 - 1.0, M.R_DECK).difference(M.chord_cut(g(9), g(11), RING['F']))
    draw_shape(msp, deck, 'A-FLOR-OTLN', hatch=True, hatch_layer='A-FLOR-PATT', pattern='AR-RROOF', pscale=SCALE * 0.06, pangle=0)
    msp.add_lwpolyline([mm(P(M.R_DECK - 0.06, b)) for b in np.linspace(g(9), g(11), 40)], dxfattribs=dict(layer='A-FLOR-HRAL'))
    mtext(msp, 'ANJUNG TEMU · CANTILEVER DECK\\PFFL +7.800 · VIEW TO STADIUM + SUNGAI PAHANG', mm(P(30.5, 152.0)), 1.6 * SCALE, width=9000)

def ext_stair(msp, key):
    s = M.EXT[key]; O, a, n = M.ext_stair_frame(s)
    u = 0.0; L = 'A-FLOR-STRS'
    for t, k in s['seq']:
        if t == 'land':
            u += k
        else:
            for i in range(k):
                msp.add_line(mm(O + a * (u + i * s['go']) + n * s['w'] / 2), mm(O + a * (u + i * s['go']) - n * s['w'] / 2), dxfattribs=dict(layer=L))
            u += (k - 1) * s['go']
    for sg in (-1, 1):
        msp.add_line(mm(O + n * sg * s['w'] / 2), mm(O + a * s['L'] + n * sg * s['w'] / 2), dxfattribs=dict(layer=L))
        msp.add_line(mm(O + n * sg * (s['w'] / 2 + 0.06)), mm(O + a * s['L'] + n * sg * (s['w'] / 2 + 0.06)), dxfattribs=dict(layer='A-FLOR-HRAL'))
    msp.add_line(mm(O + n * s['w'] / 2), mm(O - n * s['w'] / 2), dxfattribs=dict(layer=L))
    msp.add_line(mm(O + a * s['L'] + n * s['w'] / 2), mm(O + a * s['L'] - n * s['w'] / 2), dxfattribs=dict(layer=L))
    tip = O + a * (s['L'] - 0.4); back = O + a * 1.0
    msp.add_line(mm(back), mm(tip), dxfattribs=dict(layer=L))
    msp.add_lwpolyline([mm(tip - a * 0.5 + n * 0.25), mm(tip), mm(tip - a * 0.5 - n * 0.25)], dxfattribs=dict(layer=L))
    lab = O + a * s['L'] / 2 + n * (s['w'] / 2 + 1.4)
    text(msp, s['name'] + ' DN', mm(lab), 1.3 * SCALE, 'A-AREA-IDEN', rot=K.ang(a) if abs(K.ang(a)) < 90 else K.ang(a) + 180)

def plaza(msp):
    """Laman Temu terraces (concentric risers), ramp, under-building paving"""
    b0, b1 = M.PLAZA_B
    site = M.SITE
    fan = M.sector(b0, b1, M.R_OR1, 80).intersection(site.buffer(-0.3))
    for rr, z in zip(M.TERR_R, M.TERR_Z):
        arc = LineString([P(rr, b) for b in np.linspace(b0, b1, 60)]).intersection(fan)
        for seg in ([arc] if arc.geom_type == 'LineString' else list(getattr(arc, 'geoms', []))):
            if seg.length < 0.5: continue
            msp.add_lwpolyline([mm(q) for q in seg.coords], dxfattribs=dict(layer='L-SITE'))
            msp.add_lwpolyline([mm(P(rr + 0.45, brg)) for brg in np.linspace(K.ang(np.array(seg.coords[0]) - C) * 0 + _b(seg.coords[0]), _b(seg.coords[-1]), 30)], dxfattribs=dict(layer='A-FLOR-OTLN', linetype='DASHED')) if False else None
    # levels on the terraces
    for i, (r0, r1) in enumerate(zip([M.R_OR1] + M.TERR_R[:-1], M.TERR_R)):
        z = M.TERR_Z[i]
        p = P((r0 + r1) / 2 if i else 30.0, 150.0)
        if fan.contains(Point(p)) or i == 0: level(msp, p, zfmt(z))
    zlast = P(51.0, 136.0)
    if fan.contains(Point(zlast)): level(msp, zlast, zfmt(M.TERR_Z[-1]))
    mtext(msp, 'LAMAN TEMU · STEPPED PLAZA\\P6 TERRACES x 450 SEATING STEPS · FACES THE STADIUM + RIVER', mm(P(43.5, 147.0)), 1.6 * SCALE, width=16000)
    # outline of the fan
    draw_shape(msp, fan, 'L-SITE')
    # ramp 1:15 switchback (east flank): 3 legs along bearing RAMP b, side by side
    R = M.RAMP; a = d(R['b']); n = tdir(R['b']); O = P(R['r0'], R['b'])
    legL = 2 * R['run'] + R['land']
    for i in range(R['legs']):
        o = O - n * (i * (R['w'] + 0.25))
        poly = [o + n * R['w'] / 2, o + a * legL + n * R['w'] / 2, o + a * legL - n * R['w'] / 2, o - n * R['w'] / 2]
        add_poly(msp, [mm(q) for q in poly], 'L-SITE')
        msp.add_line(mm(o + a * R['run'] + n * R['w'] / 2), mm(o + a * R['run'] - n * R['w'] / 2), dxfattribs=dict(layer='L-SITE'))
        msp.add_line(mm(o + a * (R['run'] + R['land']) + n * R['w'] / 2), mm(o + a * (R['run'] + R['land']) - n * R['w'] / 2), dxfattribs=dict(layer='L-SITE'))
        dirn = a if i % 2 == 0 else -a
        st = o + (a * 0.6 if i % 2 == 0 else a * (legL - 0.6)); en = st + dirn * (legL - 1.2)
        msp.add_line(mm(st), mm(en), dxfattribs=dict(layer='L-SITE'))
        msp.add_lwpolyline([mm(en - dirn * 0.5 + n * 0.25), mm(en), mm(en - dirn * 0.5 - n * 0.25)], dxfattribs=dict(layer='L-SITE'))
    text(msp, 'RAMP 1:15 DN (OKU)', mm(O + a * 8 + n * 1.6), 1.2 * SCALE, 'A-AREA-IDEN', rot=K.ang(a))

def _b(p): return M.brg(p)

def site_context(msp, full=False):
    """boundary, roads, drive, parking, yard (on the GF plan and the site plan)"""
    add_poly(msp, [mm(p) for p in M.SITE_PTS], 'C-PROP')
    drv = M.drive_line().buffer(M.DRIVE_W / 2, cap_style=2, join_style=1)
    draw_shape(msp, drv.union(M.YARD).union(M.LAYBY).buffer(0.01), 'C-ROAD')
    cl = M.drive_line()
    msp.add_lwpolyline([mm(q) for q in cl.coords], dxfattribs=dict(layer='C-ROAD-MARK'))
    for kind, pg in M.PARK:
        draw_shape(msp, pg, 'C-PRKG')
        c = pg.centroid
        bb = M.brg((c.x, c.y))
        if kind == 'OKU':
            msp.add_blockref('C-OKU-SYMBOL', mm((c.x, c.y)), dxfattribs=dict(layer='C-PRKG'))
        else:
            msp.add_blockref('Z-CAR-PLAN', mm((c.x, c.y)), dxfattribs=dict(layer='Z-VEHC', rotation=rot_for(-d(bb))))
    draw_shape(msp, M.MOTO, 'C-PRKG'); draw_shape(msp, M.BIKE, 'C-PRKG')
    mo = np.array(M.MOTO.exterior.coords[:4]); bi = np.array(M.BIKE.exterior.coords[:4])
    for i in range(8):
        f = (i + 0.5) / 8; p = mo[0] + (mo[1] - mo[0]) * f + (mo[3] - mo[0]) * 0.5
        msp.add_blockref('Z-MOTO-PLAN', mm(p), dxfattribs=dict(layer='Z-VEHC', rotation=K.ang(mo[3] - mo[0]) - 90))
    for i in range(10):
        f = (i + 0.5) / 10; p = bi[0] + (bi[1] - bi[0]) * f + (bi[3] - bi[0]) * 0.5
        msp.add_blockref('Z-BIKE-PLAN', mm(p), dxfattribs=dict(layer='Z-VEHC', rotation=K.ang(bi[3] - bi[0]) - 90))
    text(msp, 'MOTOR 10', mm(M.MOTO.centroid.coords[0] + np.array([0, -2.3])), 1.2 * SCALE, 'A-AREA-IDEN')
    text(msp, 'BICYCLE 10', mm(M.BIKE.centroid.coords[0] + np.array([0, -2.3])), 1.2 * SCALE, 'A-AREA-IDEN')
    yc = M.YARD.centroid
    msp.add_blockref('Z-LORRY-PLAN', mm((yc.x, yc.y)), dxfattribs=dict(layer='Z-VEHC', rotation=rot_for(d(302.7) * -1) + 0))
    mtext(msp, 'LORRY YARD\\P10 M RIGID · TURNING HEAD', mm(P(40.0, 300.0)), 1.4 * SCALE, width=7000)
    mtext(msp, 'DROP-OFF', mm(P(29.75, 243.0)), 1.2 * SCALE, width=4000)
    mtext(msp, 'STAFF 5 + OKU 1', mm(P(44.0, 252.0)), 1.3 * SCALE, width=6000)
    mtext(msp, 'ONE VEHICLE ENTRY / EXIT\\P6.0 M TWO-WAY', mm(np.array(M.ENTRY) + np.array([-1.0, -6.0])), 1.4 * SCALE, width=9000)
    mtext(msp, 'DRIVEWAY + BOMBA ACCESS 6.0 M', mm(P(37.2, 262.0)), 1.2 * SCALE, width=4500, rot=90 - 262 + 180)
    # roads outside the site (edges only)
    msp.add_line(mm((-20, 2.8 - 0.1408 * -20 * 0 - 2.8)), mm((130, -18.3)), dxfattribs=dict(layer='C-ROAD')) if False else None
    for off in (0.0, -11.0):
        p0 = np.array([-15.0, -0.1408 * -15.0]) + np.array([0.139, -0.990]) * (-off) * 0 + np.array([0.0, off])
    rd = [np.array([-15.0, 2.11]), np.array([128.0, -18.0])]
    for off in (-1.5, -12.5):
        msp.add_line(mm(rd[0] + [0, off]), mm(rd[1] + [0, off]), dxfattribs=dict(layer='C-ROAD'))
    msp.add_line(mm(rd[0] + [0, -7.0]), mm(rd[1] + [0, -7.0]), dxfattribs=dict(layer='C-ROAD-MARK'))
    text(msp, 'JALAN TOK MUDA AWANG NGAH (MAIN ROAD)', mm((40.0, -13.3)), 2.0 * SCALE, 'A-ANNO-TEXT', rot=K.ang(rd[1] - rd[0]))
    je = [np.array([115.0, -30.0]), np.array([103.5, 72.0])]
    for off in (1.8, 12.8):
        msp.add_line(mm(je[0] + [off, 0]), mm(je[1] + [off, 0]), dxfattribs=dict(layer='C-ROAD'))
    text(msp, 'JALAN IBRAHIM', mm((116.6, 30.0)), 2.0 * SCALE, 'A-ANNO-TEXT', rot=K.ang(je[1] - je[0]))
    # trees
    for p, nm in tree_spots():
        msp.add_blockref(nm, mm(p), dxfattribs=dict(layer='L-PLNT'))

def tree_spots():
    out = []
    for b in np.arange(0, 360, 20.0):
        p = P(33.5 if (b < 120 or b > 205) else 0, b)
        if b >= 120 and b <= 205: continue
        if 225 <= b <= 320: continue
        if M.SITE.buffer(-2.5).contains(Point(p)): out.append((p, 'L-TREE-M'))
    for p in ((8.0, 4.0), (6.0, 16.5), (52.0, -4.5), (60.0, -5.6), (100.0, 48.0), (106.5, 18.0), (107.0, 6.0), (36.0, 52.0)):
        if M.SITE.contains(Point(p)): out.append((np.array(p), 'L-TREE-L'))
    return out

# ================================================================================ assemble one floor
def floor_dxf(fl):
    M.build()
    doc = K.new_doc(); msp = doc.modelspace()
    if fl == 'RF': return roof_dxf(doc)
    walls = floor_walls(fl)
    # door openings
    opens, doors = [], []
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        for dr in r['doors']:
            p, t, n, wt = door_frame(r, dr)
            if wt is None: continue
            opens.append(opening_poly(p, t, dr.w)); doors.append((p, t, n, dr.w, dr.kind, dr.swing, dr.hinge))
    for c in M.CORE.values():
        if fl == 'L2' and False: continue
        for p, t, n, w, kind, swing in core_openings(c, fl):
            opens.append(opening_poly(p, t, w)); doors.append((p, t, n, w, kind, swing, 'L'))
    op = unary_union(opens) if opens else Polygon()
    groups = {}
    for t, kind, data in walls:
        groups.setdefault(t, []).append(wall_poly(kind, data, t))
    cols = unary_union([Point(x, y).buffer(dia / 2, 24) for rk, b, x, y, dia in M.columns('GF' if fl == 'GF' else fl)])
    for t, gs in groups.items():
        u = unary_union(gs).difference(op)
        if t in ('EXT', 'INT'):
            u = u.difference(cols)
            draw_shape(msp, u, 'A-WALL' if t == 'INT' else 'A-WALL-EXT', hatch=True, hatch_layer='A-WALL-PATT')
        elif t == 'RC':
            draw_shape(msp, u, 'S-WALL', hatch=True, hatch_layer='S-WALL-PATT', pattern='ANSI31', pscale=SCALE * 0.012)
        elif t == 'GL':
            u = u.difference(cols)
            draw_shape(msp, u, 'A-GLAZ')
            for kind, data in [(k_, dd) for tt, k_, dd in walls if tt == 'GL']:
                if kind == 'arc':
                    rr, b0, b1 = data
                    ln = LineString([P(rr, b) for b in np.linspace(b0, b1, max(3, int(abs(b1 - b0)) + 2))]).difference(op)
                elif kind == 'rad':
                    b, r0, r1 = data; ln = LineString([P(r0, b), P(r1, b)]).difference(op)
                else:
                    ln = LineString([data[0], data[1]]).difference(op)
                for sgm in ([ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))):
                    if sgm.length > 0.05: msp.add_lwpolyline([mm(q) for q in sgm.coords], dxfattribs=dict(layer='A-GLAZ'))
        elif t == 'RAIL':
            draw_shape(msp, u, 'A-FLOR-HRAL')
    for p, t, n, w, kind, swing, hinge in doors:
        place_door(msp, doc, p, t, n, w, kind, swing, hinge)
    draw_columns(msp, fl)
    draw_grid(msp, fl)
    for c in M.CORE.values():
        draw_core(msp, c, fl)
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        furnish(msp, r)
    room_tags(msp, fl)
    court(msp, fl)
    if fl == 'GF':
        plaza(msp); site_context(msp)
        ext_stair(msp, 'E1')
        # gate names + where people come from
        for gk, k in M.GATES.items():
            b = M.bc(k)
            mtext(msp, f'{gk} GATE', mm(P(18.0, b)), 2.0 * SCALE, width=5000, layer='A-ANNO-TEXT')
            text(msp, '▲', mm(P(30.5, b)), 1.0, 'A-ANNO-TEXT') if False else None
        mtext(msp, 'LAMAN TEMU\\POPEN UNDER L1\\P(13.7 M TRUSS OVER)', mm(P(20.0, 145.2)), 1.7 * SCALE, width=6000, layer='A-ANNO-TEXT')
        # truss + radial trusses above, dashed
        msp.add_line(mm(M.TRUSS['p0']), mm(M.TRUSS['p1']), dxfattribs=dict(layer='S-TRUS-OVHD'))
        for b in M.RADIAL_TRUSSES:
            msp.add_line(mm(P(RING['C'], b)), mm(P(M.R_DECK, b)), dxfattribs=dict(layer='S-TRUS-OVHD'))
        msp.add_lwpolyline([mm(P(M.R_DECK, b)) for b in np.linspace(g(9), g(11), 40)], dxfattribs=dict(layer='A-FLOR-OVHD'))
        level(msp, P(14.5, 182.7), zfmt(M.FFL['GF']))
        level(msp, P(30.0, 182.7), zfmt(M.PLATEAU))
    if fl == 'L1':
        gaps_bridge(msp, fl); ext_stair(msp, 'E1'); ext_stair(msp, 'E2')
        msp.add_line(mm(M.TRUSS['p0']), mm(M.TRUSS['p1']), dxfattribs=dict(layer='S-TRUS'))
        tr = Polygon([M.TRUSS['p0'] + d(g(10)) * 0.13, M.TRUSS['p1'] + d(g(10)) * 0.13, M.TRUSS['p1'] - d(g(10)) * 0.13, M.TRUSS['p0'] - d(g(10)) * 0.13])
        draw_shape(msp, tr, 'S-TRUS', hatch=True, hatch_layer='S-TRUS', color=30)
        mtext(msp, 'LAMAN TEMU TRUSS 13.7 M (STOREY-DEEP PRATT, IN THE FACADE)', mm(P(27.9, 150.0) + np.array([3.0, -1.5])), 1.3 * SCALE, width=9000, layer='A-ANNO-NOTE')
        level(msp, P(10.3, 240.0), zfmt(M.FFL['L1']))
        for k in M.GATES.values():
            text(msp, 'LOBBY', mm(P(13.25, M.bc(k))), 1.2 * SCALE, 'A-AREA-IDEN')
            text(msp, 'LANDING', mm(P(23.5, M.bc(k))), 1.2 * SCALE, 'A-AREA-IDEN')
    if fl == 'L2':
        # roof of L1 inner ring under the funnel: the gallery double height (k7-k12) is open below
        void = M.sector(g(7), g(13), M.R_GAL, M.R_IR1)
        draw_shape(msp, void, 'A-FLOR-VOID')
        cs = [P(M.R_GAL, g(7)), P(M.R_IR1, g(13))]; msp.add_line(mm(cs[0]), mm(cs[1]), dxfattribs=dict(layer='A-FLOR-VOID'))
        text(msp, 'VOID OVER GALLERY (DOUBLE HEIGHT)', mm(P(13.25, 140.0)), 1.3 * SCALE, 'A-AREA-IDEN', rot=90 - 140 + 180)
        msp.add_circle(mm(C), M.R_IR1 * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
        for rr in (M.R_BG0, M.R_BG1, M.R_OR0, M.R_OR1):
            msp.add_circle(mm(C), rr * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        mtext(msp, 'L1 ROOF BELOW (RING BRIDGE + OUTER RING)', mm(P(22.0, 205.0)), 1.3 * SCALE, width=7000)
        level(msp, P(10.3, 240.0), zfmt(M.FFL['L2']))
    section_marks(msp, fl)
    return doc, msp

# ================================================================================ roof
def roof_dxf(doc):
    msp = doc.modelspace()
    import scheme as SC
    def ring_poly(r0, r1): return M.ann(r0, r1)
    outer = M.ann(*M.T_OUT).difference(SC.RF_VOID)
    mid = M.ann(*M.T_MID).difference(SC.RF_VOID)
    fun = M.ann(M.R_OC, M.R_FUN)
    draw_shape(msp, outer, 'A-ROOF'); draw_shape(msp, mid, 'A-ROOF'); draw_shape(msp, fun, 'A-ROOF')
    for (r0, r1, step, poly) in ((M.T_OUT[0], M.T_OUT[1], 1.0, outer), (M.T_MID[0], M.T_MID[1], 1.5, mid)):
        for b in np.arange(0.5, 360, step):
            ln = LineString([P(r0 + 0.05, b), P(r1 - 0.05, b)]).intersection(poly)
            for sg in ([ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))):
                if sg.length > 0.2: msp.add_line(mm(sg.coords[0]), mm(sg.coords[-1]), dxfattribs=dict(layer='A-ROOF-PATT'))
    for b in range(0, 360, 10):
        msp.add_line(mm(P(M.R_OC + 0.2, b)), mm(P(M.R_FUN - 0.2, b)), dxfattribs=dict(layer='A-ROOF-OTLN'))
    glaz = SC.RF_VOID.intersection(unary_union([M.ann(*M.T_OUT), M.ann(*M.T_MID)]))
    draw_shape(msp, glaz, 'A-ROOF-GLAZ', hatch=True, hatch_layer='A-ROOF-GLAZ', pattern='ANSI37', pscale=60)
    for r0, r1 in ((M.T_OUT[0], M.T_MID[1]), (M.T_MID[0], M.R_FUN)):
        draw_shape(msp, M.ann(r0, r1), 'A-ROOF-GLAZ', hatch=True, hatch_layer='A-ROOF-GLAZ', pattern='ANSI31', pscale=45)
    msp.add_circle(mm(C), M.R_OC * 1000, dxfattribs=dict(layer='A-ROOF'))
    msp.add_circle(mm(C), 250, dxfattribs=dict(layer='S-COLS'))
    text(msp, 'RAIN OCULUS Ø3.0 · MAST TO +32.400', mm(C + np.array([0, -2.6])), 1.4 * SCALE, 'A-ANNO-TEXT')
    # spot levels on the three tiers at each gate (wave: high at Selatan + Utara, low at Timur + Tengah) and mid-petals
    for b in [M.bc(k) for k in M.GATES.values()] + [100.0, 215.0, 280.0, 350.0]:
        for rr, f, nm in ((27.0, M.out_top, ''), (18.6, M.mid_top, ''), (14.5, M.fun_top, '')):
            level(msp, P(rr, b + 4.0), zfmt(float(f(P(rr, b)))))
    # fall arrows: outer tier sheds outwards to the edge gutter, funnel sheds inwards to the oculus + pool
    for b in range(10, 360, 30):
        for (ra, rb) in ((22.5, 27.6), (13.5, 4.0)):
            a, c = P(ra, b), P(rb, b); v = (c - a) / np.linalg.norm(c - a); nv = np.array([-v[1], v[0]])
            msp.add_line(mm(a), mm(c), dxfattribs=dict(layer='A-ANNO-NOTE'))
            msp.add_lwpolyline([mm(c - v * 0.6 + nv * 0.25), mm(c), mm(c - v * 0.6 - nv * 0.25)], dxfattribs=dict(layer='A-ANNO-NOTE'))
    mtext(msp, 'OUTER TIER · STANDING-SEAM ALUMINIUM ON THE WAVE (W)', mm(P(30.8, 228.0)), 1.6 * SCALE, width=12000)
    mtext(msp, 'MIDDLE TIER W + 1.800', mm(P(19.5, 105.0)), 1.3 * SCALE, width=5000)
    mtext(msp, 'FUNNEL W + 3.600 → OCULUS', mm(P(8.0, 60.0)), 1.3 * SCALE, width=5000)
    mtext(msp, 'CLERESTORY BANDS (TIER OVERLAPS)', mm(P(30.6, 30.0)), 1.3 * SCALE, width=7000)
    mtext(msp, 'GLAZED GATE SLOT', mm(P(31.0, M.bc(12))), 1.3 * SCALE, width=5000)
    # L1 deck + truss below (dashed)
    deck = M.sector(g(9), g(11), M.R_OR1 - 1.0, M.R_DECK).difference(M.chord_cut(g(9), g(11), RING['F']))
    draw_shape(msp, deck.difference(M.disc(M.T_OUT[1])), 'A-FLOR-OVHD')
    msp.add_line(mm(M.TRUSS['p0']), mm(M.TRUSS['p1']), dxfattribs=dict(layer='S-TRUS-OVHD'))
    draw_grid(msp, 'RF')
    section_marks(msp, 'RF')
    add_poly(msp, [mm(p) for p in M.SITE_PTS], 'C-PROP')
    return doc, msp

# ================================================================================ sheets
NOTES = {
 'GF': ['GF FFL +3.300 = 300 ABOVE THE PLATEAU (+3.000). DATUM ±0.000 = MAIN ROAD CROWN AT THE SELATAN GATE.',
        'RADIAL MODULE: 24 BAYS x 15°, GRID 1-24; COLUMN RINGS A-F (R9.5 / 11 / 15.5 / 18.5 / 23 / 26.5 M).',
        'COLUMNS Ø400 RC ON GF. E + F COLUMNS ON GRID 11 OMITTED: L1 OVER LAMAN TEMU HANGS ON THE 13.7 M TRUSS.',
        'CORES A + B: CURVED DOG-LEG STAIR (2 x 1750, 26 R x 173 / G 275 ON THE WALKING LINE) + LIFT + RISER, RC 200.',
        'SHOPS: GLAZED FRONT ON THE ARCADE, STORE / PREP BEHIND WITH A BACK DOOR TO THE VERANDAH FOR DELIVERIES.',
        'PUBLIC TOILETS + PARENTS ROOM OPEN TO THE EAST VERANDAH, 20 M FROM LAMAN TEMU (MATCH-DAY CROWD).',
        'VISITOR SERVICES (SECURITY / FIRE CONTROL / FIRST AID) AT THE SELATAN GATE; STAFF ROOMS ON THE STAFF ENTRY SIDE.',
        'LORRY ONLY IN THE NW YARD: LOADING (ROLLER SHUTTER) + FREEZER + DUMBWAITER TO THE L1 DRY STORE.'],
 'L1': ['L1 FFL +7.800. INNER RING R9.5-15.5 | GAP | RING BRIDGE R17-20 | GAP | OUTER RING R21.5-26.5.',
        'THE BRIDGE TOUCHES THE BUILDING ONLY BY THE 4 GATE WALKWAYS (3.0 M).',
        'GAPS: OPAL WALK-ON ROOFLIGHTS OVER GF ROOMS, OPEN OVER THE GATES AND LAMAN TEMU.',
        'HALL OVER LAMAN TEMU: ITS FACADE IS THE 13.7 M STOREY-DEEP PRATT TRUSS (GRID 10-12, RING F CHORD).',
        'ANJUNG TEMU DECK CANTILEVERS 6.5 M ON 3 RADIAL TRUSSES (GRIDS 10/11/12) BACK-SPANNED 11 M TO RING C.',
        'ESCAPE: CORES A + B (VIA WALKWAYS), E1 (DECK -> PLAZA), E2 (NORTH). FIN WALK = OUTER CORRIDOR.',
        'GALLERY (GRID 10-13) IS DOUBLE HEIGHT: NO L2 ABOVE, VISIBLE FROM LAMAN TEMU THROUGH THE GAP.'],
 'L2': ['L2 FFL +12.000, INNER RING ONLY, CRESCENT FROM CORE B (WEST) ROUND THE NORTH TO CORE A (EAST).',
        'MALE PRAYER ROOM ON GRID 20-22 FACES THE KIBLAT (292.3°) SQUARE-ON; SAF LINES 1.2 M.',
        'WUDHU ROOMS BESIDE EACH PRAYER ROOM; WET ROOMS DRAIN DOWN THE GRID-LINE COLUMN CASINGS.',
        'TWO WAYS OUT FROM EVERY ROOM: CORE A AND CORE B.'],
 'RF': ['THREE TIERS STEPPING UP 1.8 M TOWARDS THE CENTRE, ALL ON THE APPROVED WAVE (HIGH AT SELATAN + UTARA).',
        'V4 ROOF = V3 ROOF + 2.400 (THE BUILDING NOW STANDS ON THE PLATEAU).',
        'OUTER TIER DRAINS OUT TO THE EDGE GUTTER + RWDP IN THE F-RING COLUMN CASINGS; FUNNEL DRAINS IN TO THE OCULUS -> RAIN POOL.',
        'CLERESTORIES WHERE THE TIERS OVERLAP: DAYLIGHT + STACK-EFFECT AIR IN, RAIN KEPT OUT BY THE OVERLAP.'],
}
LEGEND = [('A-WALL', 'WALL (DRYWALL / PRECAST PANEL)'), ('S-WALL', 'RC CORE WALL 200'), ('A-GLAZ', 'GLAZING'),
          ('S-COLS', 'COLUMN Ø400 GF / Ø350 ABOVE'), ('S-TRUS', 'STEEL TRUSS (MEDIUM SPAN)'), ('A-GRID', 'GRID')]

def make_sheet(doc, fl):
    title = FLNAME[fl]; dno = FLDWG[fl]
    lay = K.sheet(doc, dno, 'A1', title, 'V4 · ON THE PLATEAU · LAMAN TEMU', '1:200 @ A1', dno)
    # viewport: the building + plaza + drive, model centre near C
    W, H = 600.0, 496.0
    cx, cy = 20 + 10 + W / 2, 594 - 10 - 8 - H / 2
    mcx, mcy = (C[0] - 6.0) * 1000, (C[1] + 1.5) * 1000
    if fl in ('L1', 'L2', 'RF'): mcx, mcy = C[0] * 1000, (C[1] + 1.5) * 1000
    K.viewport(lay, cx, cy, W, H, mcx, mcy, SCALE)
    # north + qibla on paper
    lay.add_blockref('NORTH', (cx + W / 2 - 25, cy + H / 2 - 30), dxfattribs=dict(layer='A-ANNO-SYMB'))
    lay.add_blockref('QIBLA', (cx + W / 2 - 25, cy + H / 2 - 30), dxfattribs=dict(layer='A-ANNO-SYMB', rotation=-(M.QIBLA)))
    K.dwg_title(lay, (cx - W / 2 + 12, 59), '1', dno, title, 'SCALE 1:200')
    # right column: notes + legend
    x0 = cx + W / 2 + 12; y = 584 - 14
    text(lay, 'NOTES', (x0, y), 3.5, 'A-ANNO-TEXT', align='LEFT', style='TT-BOLD'); y -= 8
    for i, n in enumerate(NOTES[fl]):
        mtext(lay, f'{i + 1}. {n}', (x0, y), 2.2, width=178, layer='A-ANNO-TEXT', attach=7); y -= 15
    y -= 4; text(lay, 'LEGEND', (x0, y), 3.5, 'A-ANNO-TEXT', align='LEFT', style='TT-BOLD'); y -= 9
    for lyr, s in LEGEND:
        if lyr in ('S-WALL', 'A-WALL'):
            hh = lay.add_hatch(color=256, dxfattribs=dict(layer='S-WALL-PATT' if lyr == 'S-WALL' else 'A-WALL-PATT'))
            if lyr == 'S-WALL': hh.set_pattern_fill('ANSI31', scale=0.5)
            hh.paths.add_polyline_path([(x0, y - 1.5), (x0 + 10, y - 1.5), (x0 + 10, y + 1.5), (x0, y + 1.5)], is_closed=True)
            add_poly(lay, [(x0, y - 1.5), (x0 + 10, y - 1.5), (x0 + 10, y + 1.5), (x0, y + 1.5)], lyr)
        elif lyr == 'S-COLS':
            lay.add_circle((x0 + 5, y), 1.6, dxfattribs=dict(layer='S-COLS'))
        else:
            lay.add_line((x0, y), (x0 + 10, y), dxfattribs=dict(layer=lyr))
        text(lay, s, (x0 + 14, y), 2.2, 'A-ANNO-TEXT', align='MIDDLE_LEFT'); y -= 7
    # key: drawing list
    y -= 6; text(lay, 'SHEETS', (x0, y), 3.5, 'A-ANNO-TEXT', align='LEFT', style='TT-BOLD'); y -= 8
    for s in ('A-001 SITE PLAN 1:500', 'A-101 GROUND FLOOR PLAN 1:200', 'A-102 FIRST FLOOR PLAN 1:200', 'A-103 SECOND FLOOR PLAN 1:200',
              'A-104 ROOF PLAN 1:200', 'A-201 SECTIONS A-A + B-B 1:200', 'A-301 ELEVATIONS 1:200', 'A-501 FOUNDATION TO ROOF 1:20',
              'A-502 LAMAN TEMU TRUSS 1:50 / 1:20 / 1:10'):
        text(lay, s, (x0, y), 2.2, 'A-ANNO-TEXT', align='LEFT'); y -= 5.5
    return lay

def run(fls):
    for fl in fls:
        doc, msp = floor_dxf(fl)
        make_sheet(doc, fl)
        doc.set_modelspace_vport(height=90000, center=(C[0] * 1000, C[1] * 1000))
        path = os.path.join(OUT, f'TT4-{FLDWG[fl]}-{FLNAME[fl].replace(" ", "-")}.dxf')
        doc.saveas(path)
        print('wrote', path, len(msp))

if __name__ == '__main__':
    run(sys.argv[1:] or ['GF', 'L1', 'L2', 'RF'])

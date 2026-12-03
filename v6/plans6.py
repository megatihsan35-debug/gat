"""v6 floor plans + roof plan -> DXF (AutoCAD), one file per floor, site coordinates (mm, the v6 local frame).
Also the shared plan logic the 3D model uses: walls from room edges, door frames, core openings, furniture.
python3 v6/plans6.py [GF L1 RF] -> v6/out/cad/TT6-A-10x-*.dxf"""
import os, sys, math
import numpy as np
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, box
from shapely.ops import unary_union, polylabel
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import plan6 as M
import site6 as ST
import cad6 as K
from plan6 import P, d, tdir, g, DB, C, RING
from cad6 import mm, text, mtext, draw_shape, add_poly, rot_for

OUT = os.path.join(HERE, 'out', 'cad'); os.makedirs(OUT, exist_ok=True)
SCALE = 200
PRI = dict(RC=5, EXT=4, INT=3, GL=2, RAIL=1)
FLNAME = dict(GF='GROUND FLOOR PLAN', L1='FIRST FLOOR PLAN', RF='ROOF PLAN')
FLDWG = dict(GF='A-101', L1='A-102', RF='A-103')

# ================================================================================ walls from room edges
def room_edges(r):
    """[(kind, geom, type)]: ('arc', (rad, b0, b1)) / ('rad', (b, r0, r1)) / ('seg', (p0, p1))"""
    w = r['walls']
    if r['key'] == 'L12':                         # hall: inner arc, radial sides to the facade line then to the chord, glass chord
        T = M.R_HALL; tri_r = T                   # chord ends on the column inner faces of frames g9 / g11
        return [('arc', (M.R_IN, g(9), g(11)), w['i']),
                ('rad', (g(9), M.R_IN, M.R_GF), w['s0']), ('rad', (g(9), M.R_GF, tri_r), 'EXT'),
                ('rad', (g(11), M.R_IN, M.R_GF), w['s1']), ('rad', (g(11), M.R_GF, tri_r), 'EXT'),
                ('seg', (P(T, g(9)), P(T, g(11))), w['o'])]
    if r['kind'] == 'passage': return []           # passages never draw walls: their neighbours do
    return [('arc', (r['r0'], r['b0'], r['b1']), w['i']), ('arc', (r['r1'], r['b0'], r['b1']), w['o']),
            ('rad', (r['b0'], r['r0'], r['r1']), w['s0']), ('rad', (r['b1'], r['r0'], r['r1']), w['s1'])]

def occupied(fl):
    gs = [r['poly'] for r in M.ROOMS if r['fl'] == fl and r['kind'] != 'passage'] + [c['poly'] for c in M.CORE.values()]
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
    for c in M.CORE.values():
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
        n = tdir(b); p0, p1 = P(r0 - th / 2, b), P(r1 + th / 2, b)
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
    wt = w[dr.edge]
    if r['key'] == 'L12' and dr.edge in ('s0', 's1'):
        b = g(9) if dr.edge == 's0' else g(11)
        rr = M.R_IN + dr.at * (M.R_GF - M.R_IN); p = P(rr, b); t = d(b); n = tdir(b) * (1 if dr.edge == 's0' else -1)
    return p, t, n, wt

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

def core_openings(c, fl):
    """door openings in the RC walls: stair door (floor landing, onto the bridge / arcade), lift door, riser door"""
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

# ================================================================================ furniture (no columns inside any room in v6)
def ins(msp, name, p, front, layer='A-FURN', sx=1.0):
    msp.add_blockref(name, mm(p), dxfattribs=dict(layer=layer, rotation=rot_for(front), xscale=sx))
def on_rad(r, side, rr, depth):
    bw = r['b0'] if side == 0 else r['b1']
    n = tdir(bw) * (1 if side == 0 else -1)
    return P(rr, bw) + n * (0.075 + depth / 2), n
def on_arc(r, which, b, depth):
    rr = r['r0'] if which == 'i' else r['r1']
    n = d(b) * (1 if which == 'i' else -1)
    return P(rr, b) + n * (0.075 + depth / 2), n
def bspan(r, frac): return r['b0'] + frac * (r['b1'] - r['b0'])
def lerp(r, f): return r['r0'] + f * (r['r1'] - r['r0'])

def furnish(msp, r):
    k = r['kind']; F = 'A-FURN'; X = 'P-FIXT'
    bm = (r['b0'] + r['b1']) / 2; r0, r1 = r['r0'], r['r1']
    if k == 'shop':
        p, n = on_arc(r, 'i', bspan(r, 0.72), 0.6); ins(msp, 'F-COUNTER', p + n * 0.9, n)
        for side in (0, 1):
            for rr in (14.6, 17.4):
                p, n = on_rad(r, side, rr, 0.45); ins(msp, 'F-SHELF', p, n)
        ins(msp, 'F-DISPLAY', P(16.0, bm), d(bm))
        p, n = on_arc(r, 'o', bm, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'store':
        depth = r1 - r0
        if r['key'] == 'L13':
            p, n = on_rad(r, 1, 16.0, 0.8); ins(msp, 'P-DUMBWAITER', p, n, X)
            p, n = on_rad(r, 0, 15.2, 0.45); ins(msp, 'F-SHELF', p, n)
            p, n = on_arc(r, 'o', bspan(r, 0.35), 0.45); ins(msp, 'F-SHELF', p, n)
        elif depth < 3.0:
            for f in (0.3, 0.7):
                p, n = on_arc(r, 'o', bspan(r, f), 0.45); ins(msp, 'F-SHELF', p, n)
        else:
            for side in (0, 1):
                for rr in np.arange(r0 + 1.2, r1 - 0.9, 2.0):
                    p, n = on_rad(r, side, rr, 0.45); ins(msp, 'F-SHELF', p, n)
            if r['key'] in ('L10', 'L11'):
                for f in (0.35, 0.65): ins(msp, 'F-PALLET', P((r0 + r1) / 2, bspan(r, f)), d(bm))
    elif k == 'handwash':
        for side in (0, 1):
            for rr in (13.8, 14.6, 15.4, 16.2):
                p, n = on_rad(r, side, rr, 0.45); ins(msp, 'P-BASIN', p, n, X)
    elif k == 'janitor':
        p, n = on_rad(r, 0, (r0 + r1) / 2, 0.6); ins(msp, 'P-MOPSINK', p, n, X)
        p, n = on_rad(r, 1, (r0 + r1) / 2, 0.45); ins(msp, 'F-SHELF', p, n, sx=0.5)
    elif k == 'plant':
        if r1 - r0 > 3.0:
            p, n = on_arc(r, 'o', bm, 0.6); ins(msp, 'F-PANEL', p, n)
            p, n = on_rad(r, 1, r0 + 1.0, 1.0); ins(msp, 'F-RACK', p, n)
        else:
            p, n = on_rad(r, 1, (r0 + r1) / 2, 1.0); ins(msp, 'F-RACK', p, n)
    elif k in ('wc_m', 'wc_f', 'staff_m', 'staff_f'):    # R15.9-22.0 behind a core, entry from outside (verandah / fin walk)
        p, n = on_rad(r, 0, 17.0, 2.0); ins(msp, 'P-OKUWC', p, n, X)
        for rr in (18.65, 19.55):
            p, n = on_rad(r, 0, rr, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
        if k == 'wc_f':
            for rr in (16.55, 17.45, 18.35, 19.25):
                p, n = on_rad(r, 1, rr, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
        elif k == 'wc_m':
            for rr in (16.6, 17.3, 18.0, 18.7):
                p, n = on_rad(r, 1, rr, 0.35); ins(msp, 'P-URINAL', p, n, X)
        else:
            p, n = on_rad(r, 1, 16.7, 0.9); ins(msp, 'P-SHOWER', p, n, X)
            p, n = on_rad(r, 1, 18.3, 0.5); ins(msp, 'F-LOCKER', p, n)
            p, n = on_rad(r, 0, 21.1, 0.45); ins(msp, 'F-BENCH', p + n * 0.6, n)
        for rr in (20.7, 21.4):
            p, n = on_rad(r, 1, rr, 0.45); ins(msp, 'P-BASIN', p, n, X)
    elif k == 'wc_oku':
        p, n = on_arc(r, 'i', bm, 2.0); ins(msp, 'P-OKUWC', p, n, X)
    elif k == 'parents':
        p, n = on_rad(r, 0, 20.2, 0.45); ins(msp, 'F-SOFA', p + n * 0.2, n, sx=0.5)
        p, n = on_rad(r, 1, 20.0, 0.6); ins(msp, 'F-COUNTER', p, n, sx=0.6)
        p, n = on_rad(r, 1, 21.3, 0.45); ins(msp, 'P-BASIN', p, n, X)
    elif k == 'servery':
        p, n = on_arc(r, 'i', bm, 0.6); ins(msp, 'F-COUNTER', p + n * 0.6, -n)
        p, n = on_arc(r, 'o', bm, 0.6); ins(msp, 'F-COUNTER', p, n)
    elif k == 'kitchen':
        p, n = on_rad(r, 0, 18.0, 0.6); ins(msp, 'P-SINK2', p, n, X)
        p, n = on_rad(r, 0, 20.6, 0.6); ins(msp, 'P-STOVE', p, n, X)
        p, n = on_rad(r, 1, 17.8, 0.7); ins(msp, 'P-FRIDGE', p, n, X)
        p, n = on_rad(r, 1, 20.8, 0.45); ins(msp, 'F-SHELF', p, n)
        p, n = on_rad(r, 1, 16.3, 0.8); ins(msp, 'P-DUMBWAITER', p, n, X) if False else None
    elif k == 'dining':
        for rr, fs in ((14.6, (0.3, 0.7)), (17.5, (0.25, 0.62)), (20.5, (0.22, 0.5, 0.78))):
            for f in fs: ins(msp, 'F-TABLE4', P(rr, bspan(r, f)), d(bm))
    elif k == 'security':
        p, n = on_rad(r, 0, 17.3, 0.7); ins(msp, 'F-DESK', p + n * 0.1, -n)
        p, n = on_rad(r, 1, 17.4, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'firstaid':
        p, n = on_rad(r, 1, 20.3, 0.8); ins(msp, 'F-BED', p, d(r['b1']))
        p, n = on_rad(r, 0, 17.2, 0.45); ins(msp, 'P-BASIN', p, n, X)
        p, n = on_rad(r, 0, 19.0, 0.7); ins(msp, 'F-DESK', p, n)
    elif k == 'freezer':
        p, n = on_rad(r, 0, 14.4, 1.4); ins(msp, 'F-COLDROOM', p, n)
        p, n = on_rad(r, 1, 16.0, 0.8); ins(msp, 'P-DUMBWAITER', p, n, X)
    elif k == 'loading':
        for f, rr in ((0.35, 19.4), (0.65, 19.4), (0.5, 21.6)): ins(msp, 'F-PALLET', P(rr, bspan(r, f)), d(bm))
    elif k == 'gallery':
        for f in (0.2, 0.5, 0.8): ins(msp, 'F-PLINTH', P(14.6, bspan(r, f)), d(bm))
        for f in (0.3, 0.7): ins(msp, 'F-PLINTH', P(17.6, bspan(r, f)), d(bm))
        for f in (0.2, 0.5, 0.8): ins(msp, 'F-PLINTH', P(20.2, bspan(r, f)), d(bm))
        for f in (0.1, 0.3, 0.7, 0.9):
            p, n = on_arc(r, 'o', bspan(r, f), 0.45); ins(msp, 'F-DISPLAY', p, n, sx=0.8)
    elif k == 'office':
        if r1 - r0 > 6.0:
            for rr in (15.4, 17.7, 20.0):
                for f in (0.3, 0.7): ins(msp, 'F-DESK', P(rr, bspan(r, f)), -d(bspan(r, f)))
        else:
            ins(msp, 'F-DESK', P(lerp(r, 0.55), bm), -d(bm))
            p, n = on_rad(r, 1, lerp(r, 0.45), 0.45); ins(msp, 'F-SHELF', p, n, sx=0.8)
    elif k == 'workshop':
        ins(msp, 'F-ISLAND', P(19.6, bm), tdir(bm))
        for side in (0, 1):
            p, n = on_rad(r, side, 18.4, 0.45); ins(msp, 'F-SHELF', p, n)
            p, n = on_rad(r, side, 20.9, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'manager':
        ins(msp, 'F-DESK', P(15.6, bm), -d(bm)); ins(msp, 'F-TABLE2', P(14.1, bspan(r, 0.7)), d(bm))
        p, n = on_rad(r, 1, 16.4, 0.45); ins(msp, 'F-SHELF', p, n)
    elif k == 'meeting':
        ins(msp, 'F-MEET8', P(19.8, bm), tdir(bm))
    elif k == 'reception':
        ins(msp, 'F-COUNTER', P(15.9, bspan(r, 0.55)), d(bm))
        p, n = on_rad(r, 1, 14.6, 0.85); ins(msp, 'F-SOFA', p, n)
    elif k == 'pantry':
        p, n = on_rad(r, 1, 18.3, 0.6); ins(msp, 'P-SINK2', p, n, X)
        p, n = on_rad(r, 1, 19.5, 0.7); ins(msp, 'P-FRIDGE', p, n, X)
        p, n = on_arc(r, 'o', bm, 0.85); ins(msp, 'F-SOFA', p, n)
        ins(msp, 'F-TABLE4', P(19.6, bspan(r, 0.4)), d(bm))
    elif k == 'rest':
        p, n = on_arc(r, 'o', bm, 0.85); ins(msp, 'F-SOFA', p, n)
        ins(msp, 'F-TABLE2', P(19.6, bm), d(bm))
        p, n = on_rad(r, 0, 17.4, 0.5); ins(msp, 'F-LOCKER', p, n)
        p, n = on_rad(r, 1, 17.6, 0.8); ins(msp, 'F-BED', p, d(r['b1']))
    elif k == 'hall':
        ins(msp, 'F-ISLAND', P(15.0, g(10)), tdir(g(10)))                 # dapur rewang cooking island
        for b in (M.bc(9), M.bc(10)):
            for rr in (17.8, 20.8): ins(msp, 'F-RTABLE8', P(rr, b), d(b))
    elif k == 'passage':
        for side in (0, 1):
            for rr in (15.2, 19.8):
                p, n = on_rad(r, side, rr, 0.45); ins(msp, 'F-BENCH', p, n)
    elif k == 'family':
        for f in (0.2, 0.8):
            p, n = on_arc(r, 'o', bspan(r, f), 0.85); ins(msp, 'F-SOFA', p, n)
        ins(msp, 'F-MAT', P(18.2, bm), d(bm))
        p, n = on_rad(r, 0, 17.4, 0.85); ins(msp, 'F-SOFA', p, n)
    elif k in ('wudhu_m', 'wudhu_f'):
        rs = np.arange(r0 + 0.8, min(r0 + 4.0, r1 - 1.6), 0.7)
        for rr in rs:
            p, n = on_rad(r, 1, rr, 0.55); ins(msp, 'P-WUDHU', p, n, X)
        p, n = on_rad(r, 0, r1 - 1.3, 1.5); ins(msp, 'P-CUBICLE', p, n, X)
        if k == 'wudhu_f':
            p, n = on_rad(r, 0, 16.0, 0.5); ins(msp, 'F-LOCKER', p, n)
            p, n = on_arc(r, 'o', bspan(r, 0.6), 0.45); ins(msp, 'F-BENCH', p, n)
        p, n = on_rad(r, 0, r0 + 0.9, 0.35); ins(msp, 'F-SHOES', p, n, sx=0.5)
    elif k == 'surau':
        q = d(M.QIBLA); pg = r['poly'].buffer(-0.3)
        far = max(pg.exterior.coords, key=lambda c: np.dot(np.array(c) - C, q))
        for i in range(12):
            o = np.array(far) - q * (0.9 + 1.2 * i); tt = np.array([q[1], -q[0]])
            ln = LineString([o - tt * 30, o + tt * 30]).intersection(pg)
            if ln.is_empty: break
            for seg in ([ln] if ln.geom_type == 'LineString' else list(ln.geoms)):
                msp.add_line(mm(seg.coords[0]), mm(seg.coords[-1]), dxfattribs=dict(layer=F, linetype='DASHED'))
        p, n = on_arc(r, 'i', bspan(r, 0.2), 0.35); ins(msp, 'F-SHOES', p, n)
        c0 = np.array(far) - q * 0.4
        try: msp.add_blockref('QIBLA', mm(c0 - q * 3.0), dxfattribs=dict(layer='A-ANNO-SYMB', rotation=rot_for(q), xscale=SCALE * 0.6, yscale=SCALE * 0.6))
        except Exception: pass

# ================================================================================ cores (plan drawing)
def draw_core(msp, c, fl):
    L = 'A-FLOR-STRS'; O = 'A-FLOR-OVHD'
    s = c['s']; st0, st1 = c['stair_b']; wl = c['wA']
    def deg(x): return math.degrees(x / wl)
    run = c['runs'][0]
    def riser_bearings():
        b0 = st0 + s * deg(run['land']); b1 = st1 - s * deg(run['land'])
        return [b0 + (b1 - b0) * i / (run['nA'] - 1) for i in range(run['nA'])]
    def lines(rr, bs, layer, solid_to=None):
        for i, b in enumerate(bs):
            lay = layer if (solid_to is None or i <= solid_to) else O
            msp.add_line(mm(P(rr[0], b)), mm(P(rr[1], b)), dxfattribs=dict(layer=lay))
    def arrow(rw, bs, label):
        pts = [mm(P(rw, b)) for b in np.linspace(bs[0], bs[-1], 14)]
        msp.add_lwpolyline(pts, dxfattribs=dict(layer=L))
        tip = P(rw, bs[-1]); back = P(rw, bs[-1] - (bs[-1] - bs[0]) * 0.12)
        tv = (tip - back) / np.linalg.norm(tip - back); nv = np.array([-tv[1], tv[0]])
        msp.add_lwpolyline([mm(tip - tv * 0.45 + nv * 0.18), mm(tip), mm(tip - tv * 0.45 - nv * 0.18)], dxfattribs=dict(layer=L))
        text(msp, label, mm(P(rw, bs[0] - s * deg(0.45))), 0.9 * SCALE, L)
    for rr in (c['rA'][1], c['rB'][0]):
        msp.add_lwpolyline([mm(P(rr, b)) for b in np.linspace(st0, st1, 40)], dxfattribs=dict(layer='A-FLOR-HRAL'))
    bs = riser_bearings(); cut = 6
    if fl == 'GF':
        lines(c['rA'], bs, L, solid_to=cut); lines(c['rB'], bs, O)
        bb = (bs[cut] + bs[cut + 1]) / 2
        ri, ro = c['rA'][0] - 0.1, c['rA'][1] + 0.1; rm = (ri + ro) / 2
        zz = [P(ri, bb - s * 1.2), P(rm - 0.1, bb - s * 0.2), P(rm, bb + s * 1.0), P(rm + 0.1, bb - s * 0.4), P(ro, bb + s * 0.6)]
        msp.add_lwpolyline([mm(q) for q in zz], dxfattribs=dict(layer=L))
        arrow(c['wA'], [bs[0] - s * deg(0.3)] + bs[:cut + 1], 'UP')
    else:
        lines(c['rA'], bs, L); lines(c['rB'], bs, L)
        bd = bs[::-1]; arrow(c['wB'], [bd[0] + s * deg(0.3)] + bd, 'DN')
    lb0, lb1 = sorted(c['lift']); lr0, lr1 = c['lift_r']
    car = M.sector(lb0 + 0.6, lb1 - 0.6, lr0 + 0.15, lr1 - 0.2, 0.5)
    draw_shape(msp, car, L)
    cx = [P(lr0 + 0.15, lb0 + 0.6), P(lr1 - 0.2, lb1 - 0.6)]; cy = [P(lr0 + 0.15, lb1 - 0.6), P(lr1 - 0.2, lb0 + 0.6)]
    msp.add_line(mm(cx[0]), mm(cx[1]), dxfattribs=dict(layer=L)); msp.add_line(mm(cy[0]), mm(cy[1]), dxfattribs=dict(layer=L))
    text(msp, 'LIFT', mm(P((lr0 + lr1) / 2, (lb0 + lb1) / 2)), 0.8 * SCALE, 'A-AREA-IDEN')
    text(msp, 'RISER', mm(P((c['riser_r'][0] + c['riser_r'][1]) / 2, (lb0 + lb1) / 2)), 0.7 * SCALE, 'A-AREA-IDEN')
    text(msp, c['name'], mm(P(13.8, st1 - s * deg(0.95))), 1.4 * SCALE, 'A-AREA-IDEN', style='TT-BOLD', rot=0)

# ================================================================================ grid, columns, marks
def draw_grid(msp, fl):
    r0, r1 = 6.0, 31.0
    for i, b in enumerate(M.GRIDS):
        frame = any(abs(((b - f) + 180) % 360 - 180) < 1e-6 for f in M.FRAMES)
        msp.add_line(mm(P(r0, b)), mm(P(r1, b)), dxfattribs=dict(layer='A-GRID'))
        ref = msp.add_blockref('GRID-BUBBLE', mm(P(r1 + 1.0, b)), dxfattribs=dict(layer='A-GRID-IDEN', xscale=SCALE * (0.6 if frame else 0.45), yscale=SCALE * (0.6 if frame else 0.45)))
        ref.add_auto_attribs(dict(GRID=str(i + 1)))
    for rk, rr in RING.items():
        msp.add_circle(mm(C), rr * 1000, dxfattribs=dict(layer='A-GRID'))
        ref = msp.add_blockref('GRID-BUBBLE', mm(P(rr, M.bc(2) + 2.2)), dxfattribs=dict(layer='A-GRID-IDEN', xscale=SCALE * 0.5, yscale=SCALE * 0.5))
        ref.add_auto_attribs(dict(GRID=rk))
def draw_columns(msp, fl):
    for rk, b, x, y, dia in M.columns(fl):
        msp.add_blockref(f'COL-{int(round(dia * 1000))}', (x * 1000, y * 1000), dxfattribs=dict(layer='S-COLS'))
SECTIONS = {'A': (M.bc(10), 'A-201'), 'B': (M.bc(4), 'A-201')}       # A-A: Laman Temu bay k10 <-> k22, B-B: core A <-> Tengah gate
def section_marks(msp, fl):
    for nm, (b, sh) in SECTIONS.items():
        p0, p1 = P(40.0, b), P(40.0, b + 180)
        msp.add_line(mm(p0), mm(p1), dxfattribs=dict(layer='A-ANNO-SYMB', linetype='PHANTOM'))
        look = tdir(b) * -1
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
        ln = LineString([(lab.x - 40, lab.y), (lab.x + 40, lab.y)]).intersection(pg.buffer(-0.25))
        segs = [ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))
        segs = [q for q in segs if q.distance(lab) < 0.05] or segs
        wdt = max(1.5, segs[0].length if segs else 2.0)
        small = pg.area < 12
        h = (1.3 if small else 1.6) * SCALE
        name = r['name'].replace(' · ', '\\P')
        mtext(msp, name, mm((lab.x, lab.y + 0.35)), h, width=wdt * 1000, attach=8)
        area = pg.buffer(-0.075, join_style=2).area
        ref = msp.add_blockref('ROOM-TAG', mm((lab.x, lab.y - 0.15)), dxfattribs=dict(layer='A-AREA-IDEN', xscale=SCALE * 0.85, yscale=SCALE * 0.85))
        ref.add_auto_attribs(dict(NO=r['key'], AREA=f'{area:.1f} M²' if r['kind'] != 'passage' else 'OPEN'))

# ================================================================================ per-floor content
def arcl(msp, rr, b0, b1, layer, n=None, lt=None):
    n = n or max(8, int(abs(b1 - b0) / 1.0) + 2)
    at = dict(layer=layer)
    if lt: at['linetype'] = lt
    msp.add_lwpolyline([mm(P(rr, b)) for b in np.linspace(b0, b1, n)], dxfattribs=at)
def court(msp, fl):
    if fl == 'GF':
        msp.add_circle(mm(C), M.R_COURT * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
        msp.add_circle(mm(C), M.R_POOL * 1000, dxfattribs=dict(layer='L-WATR'))
        msp.add_circle(mm(C), (M.R_POOL + 0.25) * 1000, dxfattribs=dict(layer='L-WATR'))
        msp.add_circle(mm(C), M.R_OC * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        for rr, n, off in ((5.0, 10, 18.0), (7.0, 14, 0.0)):
            for i in range(n):
                b = 360 * i / n + off; ins(msp, 'F-TABLE4', P(rr, b), d(b))
        mtext(msp, 'TALAM COURT · FFL ' + zfmt(M.FFL['GF']) + '\\P(OPEN TO THE FUNNEL ROOF)', mm(C + np.array([0, -5.6])), 1.4 * SCALE, width=8000, layer='A-AREA-IDEN')
        mtext(msp, 'RAIN VORTEX POOL\\PWATER FALLS FROM THE\\POCULUS (Ø5.0) ABOVE', mm(C), 1.0 * SCALE, width=4500, layer='A-AREA-IDEN')
        for rr in (M.R_BR0, M.R_BR1, M.R_SLOT1):
            msp.add_circle(mm(C), rr * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        msp.add_circle(mm(C), M.R_EDGE * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
        text(msp, 'ARCADE (BRIDGE + SLOT OVER)', mm(P(11.0, 300.0)), 1.1 * SCALE, 'A-AREA-IDEN', rot=90 - 300 + 180)
        text(msp, 'VERANDAH (L1 + FIN RING OVER)', mm(P(23.15, 268.0)), 1.1 * SCALE, 'A-AREA-IDEN', rot=90 - 268 + 180)
    else:
        for rr in (M.R_BR0 + 0.05, M.R_BR1 - 0.05):
            msp.add_circle(mm(C), rr * 1000, dxfattribs=dict(layer='A-FLOR-HRAL'))
        msp.add_circle(mm(C), M.R_BR0 * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
        msp.add_line(mm(P(M.R_BR0 - 0.2, 45)), mm(P(M.R_BR0 - 0.2, 225)), dxfattribs=dict(layer='A-FLOR-VOID'))
        msp.add_line(mm(P(M.R_BR0 - 0.2, 135)), mm(P(M.R_BR0 - 0.2, 315)), dxfattribs=dict(layer='A-FLOR-VOID'))
        text(msp, 'VOID OVER TALAM COURT', mm(C + np.array([0, 3.5])), 1.6 * SCALE, 'A-AREA-IDEN')
        msp.add_circle(mm(C), M.R_OC * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
        text(msp, 'RAIN VORTEX (WATER CURTAIN Ø4.8)', mm(C + np.array([0, -1.0])), 1.0 * SCALE, 'A-AREA-IDEN')
        msp.add_circle(mm(C), 2.42 * 1000, dxfattribs=dict(layer='L-WATR'))
        text(msp, 'JAMBATAN RASA · BRIDGE', mm(P(10.45, 200.0)), 1.1 * SCALE, 'A-AREA-IDEN', rot=90 - 200 + 180)

def slot_links(msp):
    """L1: the slot void R11.6-13.0 over the arcade, links to the room doors, balustrades"""
    cores = unary_union([M.sector(c['b0'], c['b1'], M.R_BR1 - 0.3, M.R_SLOT1 + 0.3) for c in M.CORE.values()])
    links = unary_union([link_poly(r['link']) for r in M.ROOMS if r['fl'] == 'L1' and r['link'] is not None])
    slot = M.ann(M.R_BR1, M.R_SLOT1).difference(cores).difference(links)
    for q in (slot.geoms if hasattr(slot, 'geoms') else [slot]):
        if q.area < 0.1: continue
        draw_shape(msp, q, 'A-FLOR-VOID')
        cs = np.array(q.exterior.coords); i2 = len(cs) // 2
        msp.add_line(mm(cs[0]), mm(cs[i2]), dxfattribs=dict(layer='A-FLOR-VOID'))
        edge = LineString(list(q.exterior.coords))
        for sgm in ([edge]):
            msp.add_lwpolyline([mm(p) for p in sgm.coords], dxfattribs=dict(layer='A-FLOR-HRAL'))
    text(msp, 'SLOT VOID OVER THE ARCADE', mm(P(12.3, 280.0)), 0.8 * SCALE, 'A-AREA-IDEN', rot=90 - 280 + 180)
def link_poly(b):
    w = M.LINK_W
    return Polygon([P(M.R_BR1 - 0.05, b) + tdir(b) * w / 2, P(M.R_SLOT1 + 0.05, b) + tdir(b) * w / 2,
                    P(M.R_SLOT1 + 0.05, b) - tdir(b) * w / 2, P(M.R_BR1 - 0.05, b) - tdir(b) * w / 2])
FIN_STEP = 2.0
def fin_skip():
    sk = [M.sector(g(k) + 0.2, g(k) + DB - 0.2, 20, 30) for k in M.GATES.values()] + [M.sector(g(9) - 1.0, g(11) + 1.0, 20, 30)]
    e1 = M.EXT['E1']; sk.append(M.sector(e1['b'] - 3.5, e1['b'] + 3.5, 20, 30))
    e2 = M.EXT['E2']; O2, a2, n2 = M.ext_stair_frame(e2)
    b0 = M.brg(O2); b1 = b0 + ((M.brg(O2 + a2 * 1.8) - b0 + 180) % 360 - 180)
    sk.append(M.sector(min(b0, b1) - 2.5, max(b0, b1) + 2.5, 20, 30))
    return unary_union(sk)
def fin_bearings():
    sk = fin_skip(); out = []
    for i in range(int(360 / FIN_STEP)):
        b = i * FIN_STEP + FIN_STEP / 2
        if sk.contains(Point(P(M.RING['B'], b))): continue
        if any(abs(((b - f) + 180) % 360 - 180) < math.degrees(0.45 / M.RING['B']) for f in M.FRAMES): continue   # columns
        out.append(b)
    return out
def fin_walk(msp):
    for b in fin_bearings():
        fin = Polygon([P(M.RING['B'] - 0.3, b) + tdir(b) * 0.05, P(M.RING['B'] + 0.3, b) + tdir(b) * 0.05,
                       P(M.RING['B'] + 0.3, b) - tdir(b) * 0.05, P(M.RING['B'] - 0.3, b) - tdir(b) * 0.05])
        draw_shape(msp, fin, 'A-WALL-EXT')
    msp.add_lwpolyline([mm(P(M.R_EDGE, b)) for b in np.linspace(g(11), g(9) + 360, 400)], dxfattribs=dict(layer='A-FLOR-OTLN'))
    text(msp, 'FIN WALK (STAFF + SERVICE + ESCAPE)', mm(P(22.9, 214.0)), 0.9 * SCALE, 'A-AREA-IDEN', rot=90 - 214 + 180)
    text(msp, 'FIN WALK', mm(P(22.9, 110.0)), 0.9 * SCALE, 'A-AREA-IDEN', rot=90 - 110)
def truss_plan(msp, layer='S-TRUS'):
    p0, p1 = M.TRUSS['p0'], M.TRUSS['p1']; u = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-u[1], u[0]])
    tr = Polygon([p0 + n * 0.13 + u * 0.3, p1 + n * 0.13 - u * 0.3, p1 - n * 0.13 - u * 0.3, p0 - n * 0.13 + u * 0.3])
    if layer == 'S-TRUS': draw_shape(msp, tr, layer, hatch=True, hatch_layer='S-TRUS', color=30)
    else: msp.add_line(mm(p0), mm(p1), dxfattribs=dict(layer=layer))

def e2_span(pad=0.0):
    e2 = M.EXT['E2']; O2, a2, n2 = M.ext_stair_frame(e2)
    b0 = M.brg(O2); b1 = b0 + ((M.brg(O2 + a2 * 1.8) - b0 + 180) % 360 - 180)
    return min(b0, b1) - pad, max(b0, b1) + pad

def ext_stair(msp, key):
    s = M.EXT[key]; O, a, n = M.ext_stair_frame(s)
    u = 0.0; L = 'A-FLOR-STRS'
    for t, k in s['seq']:
        if t == 'land': u += k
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
    lab = O + a * s['L'] / 2 + n * (s['w'] / 2 + 1.3)
    nr = sum(k for t, k in s['seq'] if t == 'flight')
    text(msp, f"{s['name']} DN · {nr} R x {s['h'] * 1000:.0f}", mm(lab), 1.1 * SCALE, 'A-AREA-IDEN', rot=K.ang(a) if abs(K.ang(a)) < 90 else K.ang(a) + 180)

# ================================================================================ site (on the GF plan and the site plan)
def fan():
    return M.sector(M.PLAZA_B[0], M.PLAZA_B[1], M.R_EDGE, 60).intersection(M.SITE.buffer(-0.5))
def plaza(msp):
    b0, b1 = M.PLAZA_B; fn = fan()
    for rr in M.TERR_R[1:]:
        ln = LineString([P(rr, b) for b in np.linspace(b0, b1, 60)]).intersection(fn)
        for seg in ([ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))):
            if seg.length > 0.5: msp.add_lwpolyline([mm(q) for q in seg.coords], dxfattribs=dict(layer='L-SITE'))
    draw_shape(msp, fn, 'L-SITE')
    for i, (r0, r1) in enumerate(zip(M.TERR_R[:-1], M.TERR_R[1:])):
        p = P((r0 + r1) / 2, 150.0)
        if fn.contains(Point(p)): level(msp, p, zfmt(M.plaza_level((r0 + r1) / 2)))
    mtext(msp, 'LAMAN TEMU · STEPPED PLAZA\\PTERRACES x 450 · SEATING STEPS · DOWN TO THE MAIN ROAD', mm(P(36.0, 140.0)), 1.5 * SCALE, width=15000)
    selatan_steps(msp)
def selatan_geom():
    s = M.SELATAN_STEPS; b = s['b']; a = d(b); n = tdir(b)
    zr = ST.ground_z(*P(M.R_EDGE + 9.0, b))                        # the main road footway level below the steps
    H = s['z0'] - zr; nr = int(math.ceil(H / 0.165)); h = H / nr
    nf = nr // 2; L = (nf - 1) * 0.30 + 1.8 + (nr - nf - 1) * 0.30
    return dict(a=a, n=n, O=P(s['r0'], b), w=s['w'], nr=nr, h=h, nf=nf, L=L, z0=s['z0'], zr=zr)
def selatan_steps(msp):
    S = selatan_geom(); O, a, n = S['O'], S['a'], S['n']; u = 0.0
    for i in range(S['nr']):
        if i == S['nf']: u += 1.8 - 0.30
        msp.add_line(mm(O + a * u + n * S['w'] / 2), mm(O + a * u - n * S['w'] / 2), dxfattribs=dict(layer='L-SITE')); u += 0.30
    for sg in (-1, 1):
        msp.add_line(mm(O + n * sg * S['w'] / 2), mm(O + a * S['L'] + n * sg * S['w'] / 2), dxfattribs=dict(layer='L-SITE'))
    mtext(msp, f"TANGGA SELATAN · {S['nr']} R x {S['h'] * 1000:.0f} · DN TO THE MAIN ROAD", mm(O + a * S['L'] / 2 + n * (S['w'] / 2 + 2.6)), 1.2 * SCALE, width=7000)
def drive_poly():
    return M.drive_line().buffer(M.DRIVE_W / 2, cap_style=2, join_style=1).intersection(M.SITE.buffer(5.0))
def site_context(msp, contours=True, window=None):
    window = window or box(-40, -40, 130, 95)
    add_poly(msp, [mm(p) for p in M.SITE_PTS], 'C-PROP')
    for gm in (ST.ROADS.geoms if hasattr(ST.ROADS, 'geoms') else [ST.ROADS]):
        q = gm.intersection(window)
        if not q.is_empty: draw_shape(msp, q, 'C-ROAD')
    for b in ST.BLDGS:
        q = b['poly'].intersection(window)
        if not q.is_empty: draw_shape(msp, q, 'C-BLDG', hatch=True, hatch_layer='C-BLDG', pattern='ANSI31', pscale=SCALE * 0.6)
    if contours:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        xs, ys, Z = ST.dem()
        fig = plt.figure(); cs = plt.contour(xs, ys, Z, levels=np.arange(0.0, 14.01, 1.0)); plt.close(fig)
        keep = window.difference(M.disc(M.R_EDGE + 1.0)).difference(fan())
        for lev, segs in zip(cs.levels, cs.allsegs):
            for sg in segs:
                ln = LineString(sg).intersection(keep) if len(sg) > 1 else None
                if ln is None or ln.is_empty: continue
                for q in ([ln] if ln.geom_type == 'LineString' else [x for x in getattr(ln, 'geoms', []) if x.geom_type == 'LineString']):
                    if q.length < 1.0: continue
                    msp.add_lwpolyline([mm(p) for p in q.simplify(0.1).coords], dxfattribs=dict(layer='C-TOPO-MAJR' if abs(lev % 5) < 1e-6 else 'C-TOPO'))
                    if q.length > 25: text(msp, f'{lev:.0f}', mm(q.interpolate(0.5, normalized=True).coords[0]), 0.9 * SCALE, 'C-TOPO')
    draw_shape(msp, drive_poly().union(M.YARD).union(M.LAYBY).buffer(0.01), 'C-ROAD')
    msp.add_lwpolyline([mm(q) for q in M.drive_line().coords], dxfattribs=dict(layer='C-ROAD-MARK'))
    for kind, pg in M.PARK:
        draw_shape(msp, pg, 'C-PRKG'); c = pg.centroid; bb = M.brg((c.x, c.y))
        if kind == 'OKU': msp.add_blockref('C-OKU-SYMBOL', mm((c.x, c.y)), dxfattribs=dict(layer='C-PRKG'))
        else: msp.add_blockref('Z-CAR-PLAN', mm((c.x, c.y)), dxfattribs=dict(layer='Z-VEHC', rotation=rot_for(-d(bb))))
    draw_shape(msp, M.MOTO, 'C-PRKG'); draw_shape(msp, M.BIKE, 'C-PRKG')
    mo = np.array(M.MOTO.exterior.coords[:4]); bi = np.array(M.BIKE.exterior.coords[:4])
    for i in range(10):
        f = (i + 0.5) / 10; p = mo[0] + (mo[1] - mo[0]) * f + (mo[3] - mo[0]) * 0.5
        msp.add_blockref('Z-MOTO-PLAN', mm(p), dxfattribs=dict(layer='Z-VEHC', rotation=K.ang(mo[3] - mo[0]) - 90))
        p = bi[0] + (bi[1] - bi[0]) * f + (bi[3] - bi[0]) * 0.5
        msp.add_blockref('Z-BIKE-PLAN', mm(p), dxfattribs=dict(layer='Z-VEHC', rotation=K.ang(bi[3] - bi[0]) - 90))
    text(msp, 'MOTOR 10', mm(M.MOTO.centroid.coords[0] + np.array([0, 2.6])), 1.1 * SCALE, 'A-AREA-IDEN')
    text(msp, 'BICYCLE 10', mm(M.BIKE.centroid.coords[0] + np.array([0, 2.6])), 1.1 * SCALE, 'A-AREA-IDEN')
    yc = M.YARD.centroid
    msp.add_blockref('Z-LORRY-PLAN', mm((yc.x, yc.y)), dxfattribs=dict(layer='Z-VEHC', rotation=rot_for(-d(M.bc(20)))))
    mtext(msp, 'LORRY YARD\\P10 M RIGID', mm(P(40.5, 300.0)), 1.2 * SCALE, width=5000)
    mtext(msp, 'DROP-OFF', mm(P(29.0, 251.0)), 1.1 * SCALE, width=3500)
    mtext(msp, 'STAFF 5 + OKU 1', mm(P(44.0, 266.0)), 1.2 * SCALE, width=5000, rot=90 - 266 + 180)
    mtext(msp, 'ONE VEHICLE ENTRY / EXIT\\PFROM THE WEST LANE · 6.0 M', mm(np.array(M.ENTRY) + np.array([-9.0, -3.5])), 1.2 * SCALE, width=8000)
    text(msp, 'JALAN TOK MUDA AWANG NGAH (MAIN ROAD)', mm((40.0, -12.0)), 1.8 * SCALE, 'A-ANNO-TEXT', rot=K.ang(np.array([101.16, -12.75])))
    text(msp, 'JALAN IBRAHIM', mm((106.5, 30.0)), 1.8 * SCALE, 'A-ANNO-TEXT', rot=K.ang(np.array([-9.43, 83.72])))
    text(msp, 'WEST LANE', mm((-3.0, 40.0)), 1.4 * SCALE, 'A-ANNO-TEXT', rot=90)
    text(msp, 'NORTH LANE · ISTANA HILL PATH', mm((36.0, 59.2)), 1.4 * SCALE, 'A-ANNO-TEXT')
    for p, nm in tree_spots(window):
        msp.add_blockref(nm, mm(p), dxfattribs=dict(layer='L-PLNT', xscale=0.7, yscale=0.7))
def works():
    """everything the project builds on the ground (trees from the user's model are cleared inside it)"""
    return unary_union([M.disc(M.R_EDGE + 2.5), fan(), drive_poly(), M.YARD, M.LAYBY, M.MOTO, M.BIKE] + [p for _, p in M.PARK] +
                       [selatan_poly()]).buffer(1.0)
def selatan_poly():
    S = selatan_geom(); O, a, n = S['O'], S['a'], S['n']
    return Polygon([O + n * S['w'] / 2, O + a * S['L'] + n * S['w'] / 2, O + a * S['L'] - n * S['w'] / 2, O - n * S['w'] / 2])
def tree_spots(window=None):
    """the user's trees (outside the works) + new shade trees along the drive and the north lane"""
    window = window or box(-60, -60, 150, 120)
    wk = works(); out = []
    for t in ST.trees():
        p = Point(t['x'], t['y'])
        if not window.contains(p) or wk.contains(p): continue
        out.append((np.array([t['x'], t['y']]), 'L-TREE-M' if t['s'] < 1.15 else 'L-TREE-L'))
    for b in (232.0, 300.0, 330.0, 345.0, 15.0, 48.0, 75.0, 100.0):
        p = P(29.6, b)
        if M.SITE.buffer(-1.5).contains(Point(p)) and not drive_poly().buffer(1.5).contains(Point(p)) and not M.YARD.buffer(1.5).contains(Point(p)):
            out.append((p, 'L-TREE-M'))
    return out

# ================================================================================ assemble one floor
def floor_dxf(fl):
    M.build()
    doc = K.new_doc(); msp = doc.modelspace()
    if fl == 'RF': return roof_dxf(doc)
    walls = floor_walls(fl)
    opens, doors = [], []
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        for dr in r['doors']:
            p, t, n, wt = door_frame(r, dr)
            if wt is None: continue
            opens.append(opening_poly(p, t, dr.w)); doors.append((p, t, n, dr.w, dr.kind, dr.swing, dr.hinge))
    for c in M.CORE.values():
        for p, t, n, w, kind, swing in core_openings(c, fl):
            opens.append(opening_poly(p, t, w)); doors.append((p, t, n, w, kind, swing, 'L'))
    op = unary_union(opens) if opens else Polygon()
    groups = {}
    for t, kind, data in walls: groups.setdefault(t, []).append(wall_poly(kind, data, t))
    cols = unary_union([Point(x, y).buffer(dia / 2, 24) for rk, b, x, y, dia in M.columns(fl)])
    for t, gs in groups.items():
        u = unary_union(gs).difference(op)
        if t in ('EXT', 'INT'):
            draw_shape(msp, u.difference(cols), 'A-WALL' if t == 'INT' else 'A-WALL-EXT', hatch=True, hatch_layer='A-WALL-PATT')
        elif t == 'RC':
            draw_shape(msp, u, 'S-WALL', hatch=True, hatch_layer='S-WALL-PATT', pattern='ANSI31', pscale=SCALE * 0.012)
        elif t == 'GL':
            draw_shape(msp, u.difference(cols), 'A-GLAZ')
            for kind, data in [(k_, dd) for tt, k_, dd in walls if tt == 'GL']:
                if kind == 'arc':
                    rr, b0, b1 = data; ln = LineString([P(rr, b) for b in np.linspace(b0, b1, max(3, int(abs(b1 - b0)) + 2))]).difference(op)
                elif kind == 'rad':
                    b, r0, r1 = data; ln = LineString([P(r0, b), P(r1, b)]).difference(op)
                else:
                    ln = LineString([data[0], data[1]]).difference(op)
                for sgm in ([ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))):
                    if sgm.length > 0.05: msp.add_lwpolyline([mm(q) for q in sgm.coords], dxfattribs=dict(layer='A-GLAZ'))
    for p, t, n, w, kind, swing, hinge in doors: place_door(msp, doc, p, t, n, w, kind, swing, hinge)
    draw_columns(msp, fl); draw_grid(msp, fl)
    for c in M.CORE.values(): draw_core(msp, c, fl)
    for r in [q for q in M.ROOMS if q['fl'] == fl]: furnish(msp, r)
    room_tags(msp, fl); court(msp, fl)
    if fl == 'GF':
        plaza(msp); site_context(msp, contours=False)
        ext_stair(msp, 'E1'); ext_stair(msp, 'E2')
        for gk, k in M.GATES.items():
            mtext(msp, f'{gk} GATE', mm(P(17.5, M.bc(k))), 1.8 * SCALE, width=5000, layer='A-ANNO-TEXT')
        mtext(msp, 'LAMAN TEMU\\POPEN UNDER THE HALL\\P(12.4 M TRUSS OVER)', mm(P(18.0, 145.2)), 1.5 * SCALE, width=6000, layer='A-ANNO-TEXT')
        truss_plan(msp, 'S-TRUS-OVHD')
        level(msp, P(11.0, M.bc(12)), zfmt(M.FFL['GF'])); level(msp, P(25.4, M.bc(16)), zfmt(M.APRON_Z))
    if fl == 'L1':
        slot_links(msp); fin_walk(msp); truss_plan(msp)
        for r in [q for q in M.ROOMS if q['fl'] == 'L1' and q['link'] is not None]:
            draw_shape(msp, link_poly(r['link']), 'A-FLOR-OTLN')
        ext_stair(msp, 'E1'); ext_stair(msp, 'E2')
        mtext(msp, 'HALL FACADE = STOREY-DEEP PRATT TRUSS 12.4 M (FRAME BAY GRID 10-12)', mm(P(27.0, 145.2)), 1.2 * SCALE, width=9000, layer='A-ANNO-NOTE')
        level(msp, P(10.2, 240.0), zfmt(M.FFL['L1']))
    section_marks(msp, fl)
    return doc, msp

# ================================================================================ roof
def roof_dxf(doc):
    msp = doc.modelspace()
    outer = M.ann(*M.T_OUT); mid = M.ann(*M.T_MID); fun = M.ann(M.R_OC, M.R_FUN)
    draw_shape(msp, outer, 'A-ROOF'); draw_shape(msp, mid, 'A-ROOF'); draw_shape(msp, fun, 'A-ROOF')
    for (r0, r1, step) in ((M.T_OUT[0], M.T_OUT[1], 1.0), (M.T_MID[0], M.T_MID[1], 1.5)):
        for b in np.arange(0.5, 360, step):
            msp.add_line(mm(P(r0 + 0.05, b)), mm(P(r1 - 0.05, b)), dxfattribs=dict(layer='A-ROOF-PATT'))
    for b in range(0, 360, 10):
        msp.add_line(mm(P(M.R_GLASS, b)), mm(P(M.R_FUN - 0.2, b)), dxfattribs=dict(layer='A-ROOF-OTLN'))
    draw_shape(msp, M.ann(M.R_OC + 0.15, M.R_GLASS), 'A-ROOF-GLAZ', hatch=True, hatch_layer='A-ROOF-GLAZ', pattern='ANSI37', pscale=60)
    for r0, r1 in ((M.T_OUT[0], M.T_MID[1]), (M.T_MID[0], M.R_FUN)):
        draw_shape(msp, M.ann(r0, r1), 'A-ROOF-GLAZ', hatch=True, hatch_layer='A-ROOF-GLAZ', pattern='ANSI31', pscale=45)
    msp.add_circle(mm(C), M.R_OC * 1000, dxfattribs=dict(layer='A-ROOF'))
    text(msp, 'RAIN OCULUS Ø5.0 · OPEN', mm(C + np.array([0, -3.3])), 1.3 * SCALE, 'A-ANNO-TEXT')
    for b in [M.bc(k) for k in M.GATES.values()] + [100.0, 215.0, 280.0, 350.0]:
        for rr, z in ((24.0, M.out_top(b)), (16.8, M.mid_top(b)), (12.0, M.fun_top(12.0, b))):
            level(msp, P(rr, b + 4.0), zfmt(float(z)))
    level(msp, P(3.3, 40.0), zfmt(M.Z_OC))
    for b in range(10, 360, 30):
        for (ra, rb) in ((20.5, 25.0), (13.5, 3.5)):
            a, c = P(ra, b), P(rb, b); v = (c - a) / np.linalg.norm(c - a); nv = np.array([-v[1], v[0]])
            msp.add_line(mm(a), mm(c), dxfattribs=dict(layer='A-ANNO-NOTE'))
            msp.add_lwpolyline([mm(c - v * 0.6 + nv * 0.25), mm(c), mm(c - v * 0.6 - nv * 0.25)], dxfattribs=dict(layer='A-ANNO-NOTE'))
    mtext(msp, 'OUTER TIER · STANDING-SEAM ALUMINIUM ON THE WAVE (W)', mm(P(28.5, 228.0)), 1.5 * SCALE, width=12000)
    mtext(msp, 'MIDDLE TIER W + 1.800', mm(P(17.0, 105.0)), 1.2 * SCALE, width=5000)
    mtext(msp, 'FUNNEL W + 3.600 -> OCULUS (RAIN VORTEX)', mm(P(10.0, 60.0)), 1.2 * SCALE, width=6000)
    mtext(msp, 'CLERESTORY BANDS (TIER OVERLAPS)', mm(P(28.5, 30.0)), 1.2 * SCALE, width=7000)
    for rk, b, x, y, dia in M.columns('L1'):
        msp.add_circle(mm((x, y)), dia / 2 * 1000, dxfattribs=dict(layer='S-COLS-OVHD' if False else 'A-FLOR-OVHD'))
    truss_plan(msp, 'S-TRUS-OVHD')
    draw_grid(msp, 'RF'); section_marks(msp, 'RF')
    add_poly(msp, [mm(p) for p in M.SITE_PTS], 'C-PROP')
    return doc, msp

# ================================================================================ sheets
NOTES = {
 'GF': ['LEVELS ARE THE HEIGHTS OF THE USER SITE MODEL (SITE_C). GF FFL +7.500 SITS ON THE PLATEAU (GROUND +6.5 TO +7.1).',
        'MEDIUM-SPAN FRAME: 12 RADIAL FRAMES @ 30° (GRIDS 2, 4 ... 24), TWO COLUMN RINGS ONLY: A R9.0 AT THE COURT EDGE, B R24.0 IN THE FIN LINE.',
        'RADIAL SPAN A-B = 15.0 M; OUTER BAY 12.4 M; COLUMNS Ø600 RC, THE SAME ON GF AND L1, GF TO ROOF. NO COLUMN INSIDE ANY ROOM.',
        'ARCADE R9.0-13.0 UNDER THE L1 BRIDGE + SLOT: THE ONLY THING UNDER AN L1 VOID IS CIRCULATION.',
        'CORES A + B: CURVED DOG-LEG STAIR (2 x 1600, 26 R x 173 / G 275 ON THE WALKING LINE) + LIFT + RISER, RC 200.',
        'SHOPS: GLAZED FRONT ON THE ARCADE, STORE BEHIND WITH A BACK DOOR TO THE VERANDAH.',
        'TOILETS, FIRST AID AND STAFF ROOMS OPEN TO THE VERANDAH; SECURITY + PARENTS ROOM AT THE SELATAN (MAIN) GATE.',
        'VEHICLES ONLY ON THE WEST: ONE ENTRY FROM THE WEST LANE, DROP-OFF AT TENGAH, LORRY YARD NW AT THE LOADING BAY.'],
 'L1': ['L1 FFL +12.000. BRIDGE R8.8-11.6 ROUND THE COURT: VOID ON BOTH SIDES (COURT INSIDE, 1.4 M SLOT OVER THE ARCADE OUTSIDE).',
        'ROOMS R13.1-22.0: FRONT ROOMS OPEN ONTO LINKS FROM THE BRIDGE, BACK ROOMS ONTO THE FIN WALK (R22.1-23.7).',
        'THE FOUR BAYS OVER THE GF GATES ARE OPEN PASSAGES (SERAMBI) FROM THE BRIDGE TO THE FIN WALK.',
        'SMALL ROOMS ARE PODS (CEILING LID +15.600) UNDER THE WAVE ROOF; HALL, GALLERY, SURAU, RECEPTION ARE FULL HEIGHT.',
        'SURAU ON THE KIBLAT SIDE (292.3°): PRAYER ROOMS GRID 19-21, WUDHU BESIDE EACH, FAMILY WAITING BY THE TENGAH PASSAGE.',
        'HALL OVER LAMAN TEMU: ITS FACADE IS THE STOREY-DEEP PRATT TRUSS (12.4 M) BETWEEN THE B COLUMNS OF FRAMES 10 + 12.',
        'ESCAPE: CORES A + B, E1 (FIN WALK -> LAMAN TEMU), E2 (NORTH).'],
 'RF': ['THE V4 ROOF FORM: THREE TIERS STEPPING UP 1.8 M TOWARDS THE CENTRE ON THE WAVE (HIGH AT SELATAN + UTARA).',
        'THE FUNNEL FALLS TO THE OPEN OCULUS (Ø5.0): RAIN + RECIRCULATED WATER POUR INTO THE COURT POOL (RAIN VORTEX). NO MAST.',
        'FUNNEL GLAZED INSIDE R8.4 (THE COURT IN DAYLIGHT), SOLID OUTSIDE; OUTER TIER DRAINS TO THE EAVE GUTTER.',
        'CLERESTORIES WHERE THE TIERS OVERLAP: DAYLIGHT + STACK-EFFECT AIR IN, RAIN KEPT OUT BY THE OVERLAP.',
        'ROOF STRUCTURE: 24 STEPPED STEEL RAFTERS (12 ON THE COLUMN FRAMES) SPANNING 15.0 M FROM RING A TO RING B.'],
}
LEGEND = [('A-WALL', 'WALL (DRYWALL / PRECAST PANEL)'), ('S-WALL', 'RC CORE WALL 200'), ('A-GLAZ', 'GLAZING'),
          ('S-COLS', 'COLUMN Ø600 RC (ALL FLOORS)'), ('S-TRUS', 'STEEL TRUSS (HALL FACADE)'), ('A-GRID', 'GRID')]
def make_sheet(doc, fl):
    title = FLNAME[fl]; dno = FLDWG[fl]
    lay = K.sheet(doc, dno, 'A1', title, 'V6 · MEDIUM SPAN · TWO COLUMN RINGS', '1:200 @ A1', dno)
    W, H = 600.0, 496.0
    cx, cy = 20 + 10 + W / 2, 594 - 10 - 8 - H / 2
    mcx, mcy = (C[0] + (0.0 if fl != 'GF' else 2.0)) * 1000, (C[1] + (0.0 if fl != 'GF' else -4.0)) * 1000
    K.viewport(lay, cx, cy, W, H, mcx, mcy, SCALE)
    lay.add_blockref('NORTH', (cx + W / 2 - 25, cy + H / 2 - 30), dxfattribs=dict(layer='A-ANNO-SYMB'))
    lay.add_blockref('QIBLA', (cx + W / 2 - 25, cy + H / 2 - 30), dxfattribs=dict(layer='A-ANNO-SYMB', rotation=-(M.QIBLA)))
    K.dwg_title(lay, (cx - W / 2 + 12, 59), '1', dno, title, 'SCALE 1:200')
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
        elif lyr == 'S-COLS': lay.add_circle((x0 + 5, y), 3.0, dxfattribs=dict(layer='S-COLS'))
        else: lay.add_line((x0, y), (x0 + 10, y), dxfattribs=dict(layer=lyr))
        text(lay, s, (x0 + 14, y), 2.2, 'A-ANNO-TEXT', align='MIDDLE_LEFT'); y -= 7
    y -= 6; text(lay, 'SHEETS', (x0, y), 3.5, 'A-ANNO-TEXT', align='LEFT', style='TT-BOLD'); y -= 8
    for s in SHEET_LIST:
        text(lay, s, (x0, y), 2.2, 'A-ANNO-TEXT', align='LEFT'); y -= 5.5
    return lay
SHEET_LIST = ('A-001 SITE PLAN 1:500 (A2)', 'A-101 GROUND FLOOR PLAN 1:200', 'A-102 FIRST FLOOR PLAN 1:200', 'A-103 ROOF PLAN 1:200',
              'A-201 SECTIONS A-A + B-B 1:200', 'A-301 ELEVATIONS 1:200', 'A-401 STRUCTURE: FRAME + FLOOR FRAMING 1:200',
              'A-501 WALL SECTION GF TO ROOF 1:50')

def run(fls):
    out = []
    for fl in fls:
        doc, msp = floor_dxf(fl)
        make_sheet(doc, fl)
        doc.set_modelspace_vport(height=90000, center=(C[0] * 1000, C[1] * 1000))
        path = os.path.join(OUT, f'TT6-{FLDWG[fl]}-{FLNAME[fl].replace(" ", "-")}.dxf')
        doc.saveas(path); out.append(path)
        print('wrote', path, len(msp))
    return out

if __name__ == '__main__':
    run(sys.argv[1:] or ['GF', 'L1', 'RF'])

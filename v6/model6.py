"""v6 SketchUp model (3 Dec 2026): the v4 form (drum, hanging fin ring, 3-tier wave roof, funnel) on the user's own site,
with ONE medium-span frame (12 frames x 2 column rings 15.0 m apart, columns DIA 600 on every floor), the L1 bridge
between two voids that only look down on circulation, and the rain vortex instead of the mast.
Exploded file = translation only: every level is ONE chunk (its slab + the beams under it + everything standing on it);
L1 is lifted +10 m and the ROOF +20 m. Move them straight down by those round numbers and they meet exactly.
Coordinates: the root node carries the offset to the user's site model (site6.OX / OY), heights = their heights, so an
import into their site_c.skp lands on the right spot.
python3 v6/model6.py -> v6/out/model/titik-temu-v6.dae + titik-temu-v6-exploded.dae + TT6-tags-clean.rb (+ .glb previews)"""
import os, sys, math, json, time
import numpy as np, trimesh
import shapely
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, MultiLineString, box
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path[1:1] = [os.path.join(HERE, '..', 'v3'), os.path.join(HERE, '..', 'v2')]
import plan6 as M
import plans6 as PL
import site6 as ST
from plan6 import P, d, tdir, g, C, RING, FFL, DB
import render_model as R
OUT = os.path.join(HERE, 'out', 'model'); os.makedirs(OUT, exist_ok=True)
def _mat(name, color, alpha=1.0):
    if name not in R.MATS: R.MATS[name] = R.MATL(color, alpha=alpha)
for nm, col in (('Tile', '#DADDDC'), ('Tile-Wet', '#C9D3D6'), ('Carpet-Prayer', '#5E7F78'), ('Steel-Grey', '#8D9297'),
                ('Porcelain', '#F6F6F3'), ('Partition', '#C3CBCF'), ('OKU-Blue', '#2F6DB5'), ('Cardboard', '#B48C5C'),
                ('Mullion', '#3B3430'), ('Deck-Timber', '#8A6240'), ('Rubber-Mat', '#E0A33A'), ('Lift-Steel', '#B7BCC1'),
                ('Kerb-Grey', '#B5B1A8'), ('Earth', '#8C7A5E'), ('Planter', '#7D7466'), ('Roof-Membrane', '#B9B5AC'),
                ('Terrace-Tile', '#C8BFAE')):
    _mat(nm, col)
_mat('Water-Fall', '#7FB8D6', alpha=0.45)

GS = 0.0005
def U(gs):
    gs = [x for x in gs if x is not None and not x.is_empty]
    return shapely.union_all(gs, grid_size=GS) if gs else Polygon()
def Dif(a, b): return shapely.difference(a, b, grid_size=GS)
def Int(a, b): return shapely.intersection(a, b, grid_size=GS)
def polys(gm):
    if gm is None or gm.is_empty: return []
    if gm.geom_type == 'Polygon': return [gm]
    return [q for q in getattr(gm, 'geoms', []) if q.geom_type == 'Polygon']
def deg(x, r): return math.degrees(x / r)

STEP = 3.0                                            # 5 facets per bay: light in SketchUp, smoothed by the script
def bseq(b0, b1, step=STEP):
    lo, hi = min(b0, b1), max(b0, b1)
    k0 = math.floor((lo - g(0)) / step) + 1; k1 = math.ceil((hi - g(0)) / step) - 1
    mids = [g(0) + k * step for k in range(k0, k1 + 1) if lo + 1e-4 < g(0) + k * step < hi - 1e-4]
    out = [lo] + mids + [hi]
    return out if b0 <= b1 else out[::-1]
def arc(r, b0, b1): return [P(r, b) for b in bseq(b0, b1)]
def sec(b0, b1, r0, r1):
    bs = bseq(min(b0, b1), max(b0, b1))
    pts = [tuple(P(r1, b)) for b in bs] + ([tuple(C)] if r0 <= 1e-6 else [tuple(P(r0, b)) for b in bs[::-1]])
    return shapely.set_precision(Polygon(pts), GS)
FULL = [g(0) + k * STEP for k in range(int(round(360 / STEP)))]
def disc(r): return shapely.set_precision(Polygon([tuple(P(r, b)) for b in FULL]), GS)
def ring(r0, r1):
    if r0 <= 0: return disc(r1)
    return shapely.set_precision(Polygon([tuple(P(r1, b)) for b in FULL], [[tuple(P(r0, b)) for b in FULL[::-1]]]), GS)
def radrect(b, r0, r1, w):
    a, n = d(b), tdir(b)
    return Polygon([P(r0, b) + n * w / 2, P(r1, b) + n * w / 2, P(r1, b) - n * w / 2, P(r0, b) - n * w / 2])
def extrude(gm, z0, z1):
    out = []
    for q in polys(gm):
        if q.area < 2e-4 or z1 - z0 < 1e-4: continue
        try: m = trimesh.creation.extrude_polygon(q, z1 - z0)
        except Exception as e:
            print('  extrude failed', e); continue
        m.apply_translation((0, 0, z0)); out.append(m)
    return trimesh.util.concatenate(out) if out else None
def extrude_top(gm, z0, ftop, zflat=200.0):
    """prism with a flat bottom z0 and the top following ftop(x, y) (vertex by vertex)"""
    m = extrude(gm, z0, zflat)
    if m is None: return None
    v = m.vertices.copy(); top = v[:, 2] > zflat - 1e-6
    v[top, 2] = [ftop(x, y) for x, y in v[top, :2]]
    m.vertices = v; return m
def bx(x0, y0, z0, x1, y1, z1):
    return trimesh.creation.box(bounds=[[min(x0, x1), min(y0, y1), min(z0, z1)], [max(x0, x1), max(y0, y1), max(z0, z1)]])
def cyl(x, y, r, z0, z1, n=16):
    m = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=n); m.apply_translation((x, y, (z0 + z1) / 2)); return m
def bar(a, b, s):
    a, b = np.asarray(a, float), np.asarray(b, float); v = b - a; L = float(np.linalg.norm(v))
    if L < 1e-6: return None
    m = trimesh.creation.box((s, s, L)); z = np.array([0, 0, 1.0]); ax = np.cross(z, v / L); sa = np.linalg.norm(ax)
    R_ = np.eye(4) if sa < 1e-9 else trimesh.transformations.rotation_matrix(math.atan2(sa, np.dot(z, v / L)), ax / sa)
    R_[:3, 3] = (a + b) / 2; m.apply_transform(R_); return m
def boolean(kind, meshes):
    meshes = [m for m in meshes if m is not None and len(m.faces)]
    if not meshes: return None
    if len(meshes) == 1 and kind == 'union': return meshes[0]
    try:
        r = getattr(trimesh.boolean, kind)(meshes, engine='manifold')
        if r is not None and len(r.faces): return r
    except Exception as e:
        print('  boolean', kind, 'failed:', e)
    return meshes[0] if kind == 'difference' else trimesh.util.concatenate(meshes)

def prism_path(pts, th, zb, zt):
    """watertight band of thickness th along a 2D polyline; zb / zt = callables(x, y) or per-vertex arrays"""
    pts = np.asarray([np.asarray(p, float) for p in pts]); n = len(pts)
    keep = [0] + [i for i in range(1, n) if np.linalg.norm(pts[i] - pts[i - 1]) > 1e-4]
    pts = pts[keep]
    zb = np.asarray(zb, float)[keep] if not callable(zb) else np.array([zb(*p) for p in pts])
    zt = np.asarray(zt, float)[keep] if not callable(zt) else np.array([zt(*p) for p in pts])
    n = len(pts)
    if n < 2: return None
    seg = pts[1:] - pts[:-1]; t = seg / np.linalg.norm(seg, axis=1)[:, None]; nr = np.c_[-t[:, 1], t[:, 0]]
    vn = np.zeros((n, 2)); vn[0] = nr[0]; vn[-1] = nr[-1]
    for i in range(1, n - 1):
        m = nr[i - 1] + nr[i]; m /= np.linalg.norm(m); vn[i] = m / max(0.3, float(np.dot(m, nr[i])))
    Lp, Rp = pts + vn * th / 2, pts - vn * th / 2
    V = []
    for i in range(n):
        V += [(*Lp[i], zb[i]), (*Rp[i], zb[i]), (*Lp[i], zt[i]), (*Rp[i], zt[i])]
    F = []
    def q(a, b, c, d_): F.extend([(a, b, c), (a, c, d_)])
    for i in range(n - 1):
        a, b = 4 * i, 4 * (i + 1)
        q(a + 0, a + 1, b + 1, b + 0); q(a + 2, b + 2, b + 3, a + 3); q(a + 0, b + 0, b + 2, a + 2); q(a + 1, a + 3, b + 3, b + 1)
    q(0, 2, 3, 1); e = 4 * (n - 1); q(e + 0, e + 1, e + 3, e + 2)
    m = trimesh.Trimesh(np.array(V), np.array(F), process=True)
    trimesh.repair.fix_normals(m); return m

def heightfield(poly, ftop, fbot, maxarea=1.0, minang=25):
    """closed solid over a 2D polygon: top = ftop(x, y), bottom = fbot(x, y) (or a constant thickness below the top)"""
    import triangle as TR
    out = []
    for q in polys(poly):
        q = shapely.set_precision(q, 0.001)
        if q.is_empty or q.area < 0.01: continue
        verts, segs, holes = [], [], []
        def add_ring(cs):
            cs = list(cs)[:-1]; i0 = len(verts); verts.extend(cs)
            for i in range(len(cs)): segs.append((i0 + i, i0 + (i + 1) % len(cs)))
        add_ring(q.exterior.coords)
        for h in q.interiors:
            add_ring(h.coords); holes.append(Polygon(h).representative_point().coords[0])
        A = dict(vertices=np.array(verts), segments=np.array(segs))
        if holes: A['holes'] = np.array(holes)
        try: Tq = TR.triangulate(A, f'pq{minang}a{maxarea}')
        except Exception: Tq = TR.triangulate(A, 'p')
        V2, F2 = Tq['vertices'], Tq['triangles']
        zt = np.array([ftop(x, y) for x, y in V2])
        zb = np.array([fbot(x, y) for x, y in V2]) if callable(fbot) else zt - fbot
        nv = len(V2)
        V = np.r_[np.c_[V2, zt], np.c_[V2, zb]]
        F = [tuple(f) for f in F2] + [(f[0] + nv, f[2] + nv, f[1] + nv) for f in F2]
        cnt = {}
        for f in F2:
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                k = (min(a, b), max(a, b)); cnt[k] = cnt.get(k, 0) + 1
        for f in F2:
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                if cnt[(min(a, b), max(a, b))] == 1: F += [(a, b + nv, b), (a, a + nv, b + nv)]
        m = trimesh.Trimesh(V, np.array(F), process=True); trimesh.repair.fix_normals(m); out.append(m)
    return trimesh.util.concatenate(out) if out else None
_mat('Roof-Alu', '#C9CCCB'); _mat('Pod-Lid', '#E8E6E0'); _mat('Context-White', '#E4E2DC'); _mat('Retaining', '#B8B2A6')

# ================================================================================ model tree
LEVELS = ['SITE', 'GF', 'L1', 'ROOF']
MESH = {lv: {} for lv in LEVELS}
INST = {lv: {} for lv in LEVELS}
LIB = {}
def put(lv, layer, mat, mesh):
    if mesh is None or not len(mesh.faces): return
    MESH[lv].setdefault(layer, {}).setdefault(mat, []).append(mesh)
def place(lv, layer, comp, p, z, rot_deg=0.0, sx=1.0, sz=1.0):
    T_ = trimesh.transformations.rotation_matrix(math.radians(rot_deg), (0, 0, 1))
    S_ = np.diag([sx, 1.0, sz, 1.0]); Tm = T_ @ S_; Tm[:3, 3] = [p[0], p[1], z]
    INST[lv].setdefault(layer, []).append((comp, Tm))

GF, L1 = FFL['GF'], FFL['L1']
FIN, SLAB = M.FIN, M.SLAB
LID = L1 + M.POD_H
def soffit(fl): return M.soffit(fl)
def roof_under(x, y): return M.roof_under(x, y)
RAFTER_D = 0.45                                          # steel rafter depth under the roof tiers
def col_top_roof(x, y): return tier_top(0 if M.rad((x, y)) < 14.4 else 2)(x, y) - RAFTER_D

# ================================================================================ plan geometry (3 deg grid)
def hall_poly():
    tri = Polygon([tuple(C), tuple(P(M.R_HALL, g(9))), tuple(P(M.R_HALL, g(11)))])
    return Int(sec(g(9), g(11), M.R_IN, M.R_HALL + 0.6), tri)
def room_poly(r):
    if r['key'] == 'L12': return hall_poly()
    return sec(r['b0'], r['b1'], r['r0'], r['r1'])
def wall2d(kind, data, t):
    th = M.WALL_T[t]
    if kind == 'arc':
        rr, b0, b1 = data; e = deg(th / 2, rr)
        return sec(min(b0, b1) - e, max(b0, b1) + e, rr - th / 2, rr + th / 2)
    if kind == 'rad':
        b, r0, r1 = data; return radrect(b, r0 - th / 2, r1 + th / 2, th)
    p0, p1 = np.asarray(data[0]), np.asarray(data[1]); a = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-a[1], a[0]])
    p0, p1 = p0 - a * th / 2, p1 + a * th / 2
    return Polygon([p0 + n * th / 2, p1 + n * th / 2, p1 - n * th / 2, p0 - n * th / 2])
def wall_line(kind, data):
    if kind == 'arc': rr, b0, b1 = data; return arc(rr, min(b0, b1), max(b0, b1))
    if kind == 'rad': b, r0, r1 = data; return [P(r0, b), P(r1, b)]
    return [np.asarray(data[0]), np.asarray(data[1])]
def openings(fl):
    out = []
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        for dr in r['doors']:
            p, t, n, wt = PL.door_frame(r, dr)
            if wt is None: continue
            out.append(dict(p=np.asarray(p), t=np.asarray(t), n=np.asarray(n), w=dr.w, kind=dr.kind, wt=wt, room=r['key']))
    for c in M.CORE.values():
        for p, t, n, w, kind, swing in PL.core_openings(c, fl):
            out.append(dict(p=np.asarray(p), t=np.asarray(t), n=np.asarray(n), w=w, kind=kind, wt='RC', room='core'))
    return out
HEAD = dict(D=2.4, DD=2.4, SL=2.4, SF=2.7, OP=2.7, RS=3.6)
def door_box(o, z0, depth=0.36):
    p, t = o['p'], o['t']; n = np.array([-t[1], t[0]]); w = o['w'] / 2
    q = Polygon([p - t * w + n * depth, p + t * w + n * depth, p + t * w - n * depth, p - t * w - n * depth])
    return extrude(q, z0 - 0.2, z0 + HEAD[o['kind']])
def cols2d(fl):
    return U([Point(x, y).buffer(dia / 2, 16) for rk, b, x, y, dia in M.columns(fl)])
def core_voids():
    vs = []
    for c in M.CORE.values():
        s = c['s']; st0, st1 = c['stair_b']; run = c['runs'][0]
        bf0 = st0 + s * deg(run['land'], c['wA'])
        vs.append(sec(bf0, st1, c['ri'], c['ro']))
        bl = c['b0'] if s == 1 else c['b1']
        vs.append(sec(bl + s * deg(0.10, c['ri']), c['b_sep'] - s * deg(0.10, c['ri']), c['ri'], c['ro']))
    return U(vs)
def core_secs(r0=None, r1=None):
    return U([sec(c['b0'], c['b1'], r0 if r0 is not None else M.R_BR1 - 0.05, r1 if r1 is not None else M.R_MID + 0.1) for c in M.CORE.values()])
def link_polys():
    return U([PL.link_poly(r['link']) for r in M.ROOMS if r['fl'] == 'L1' and r['link'] is not None])
def e2_link():
    e2 = M.EXT['E2']; O, a, n = M.ext_stair_frame(e2)
    return Polygon([O - n * (e2['w'] / 2), O - n * (e2['w'] / 2) + a * 1.8, P(M.R_EDGE - 0.05, M.brg(O + a * 1.8)), P(M.R_EDGE - 0.05, M.brg(O))])
HALL_LENS = None
def slab_region(fl):
    """the slab a level STANDS on"""
    if fl == 'GF': return Dif(disc(M.R_EDGE), disc(M.R_POOL + 0.25))
    lens = Dif(sec(g(9), g(11), M.R_GF, M.R_EDGE + 0.1), hall_poly())                # no fin walk in front of the hall truss
    reg = U([ring(M.R_BR0, M.R_BR1), ring(M.R_SLOT1, M.R_EDGE), link_polys(), e2_link(), core_secs()])
    reg = Dif(reg, lens)
    reg = U([reg, hall_poly()])
    return Dif(reg, core_voids())
SLABS = {}
def slab(fl):
    if fl not in SLABS: SLABS[fl] = slab_region(fl)
    return SLABS[fl]

# ================================================================================ beams (under the L1 slab), depth from the slab top
BEAMS = {}
def chord_band(rr, b0, b1, w, inward=True):
    a_, b_ = P(rr, b0), P(rr, b1)
    u0 = (a_ - C) / np.linalg.norm(a_ - C); u1 = (b_ - C) / np.linalg.norm(b_ - C)
    return Polygon([a_, b_, b_ - u1 * w, a_ - u0 * w]) if inward else Polygon([a_ + u0 * w, b_ + u1 * w, b_, a_])
def beams(fl):
    if fl in BEAMS: return BEAMS[fl]
    reg = slab(fl).buffer(0.001); out = []
    hall_bay = sec(g(9) + 0.25, g(11) - 0.25, M.R_GF - 0.5, 30)
    out.append((Int(ring(M.RING['A'] - 0.2, M.RING['A'] + 0.2), reg), M.BEAM_RING_A))           # ring A 400 x 750
    out.append((Int(ring(M.R_BR1 - 0.30, M.R_BR1), reg), M.BEAM_SLOT))                          # bridge edge 300 x 600
    out.append((Int(ring(M.R_SLOT1, M.R_SLOT1 + 0.30), reg), M.BEAM_S))                         # slot edge 300 x 750
    out.append((Dif(Int(ring(M.R_EDGE - 0.40, M.R_EDGE), reg), hall_bay), M.BEAM_EDGE))         # ring B edge 400 x 1000
    out.append((Int(chord_band(M.RING['B'] + 0.2, g(9), g(11), 0.4), reg), M.BEAM_EDGE))       # hall floor edge on the truss
    for b in M.FRAMES:                                                                           # 12 primary radials 400 x 900
        out.append((Int(radrect(b, M.R_BR0, M.R_EDGE, 0.40), reg), M.BEAM_P))
    for b in M.GRIDS:                                                                            # 12 secondary radials 300 x 750
        if any(abs(((b - f) + 180) % 360 - 180) < 1e-6 for f in M.FRAMES): continue
        q = Int(radrect(b, M.R_SLOT1, M.R_EDGE, 0.30), reg)
        out.append((q, M.BEAM_S))
    BEAMS[fl] = [(q, dp) for q, dp in out if not q.is_empty and q.area > 1e-3]
    return BEAMS[fl]
def beam_solids(fl):
    top = soffit(fl)
    return [extrude(q, FFL[fl] - FIN - dp, top) for q, dp in beams(fl)]
def beam_depth_at(fl, x, y):
    pt = Point(x, y); dp = 0.0
    for q, dd in beams(fl):
        if q.buffer(0.02).contains(pt): dp = max(dp, dd)
    return dp

# ================================================================================ floors
FINISH = dict(shop='Terrazzo-Light', store='Concrete', handwash='Tile-Wet', janitor='Tile-Wet', plant='Concrete',
              wc_m='Tile-Wet', wc_f='Tile-Wet', staff_m='Tile-Wet', staff_f='Tile-Wet', wc_oku='Tile-Wet', parents='Tile',
              servery='Terrazzo-Light', kitchen='Tile', dining='Timber-Light', security='Tile', firstaid='Tile',
              freezer='Concrete', loading='Concrete', gallery='Timber-Light', office='Timber-Light', manager='Timber-Light',
              meeting='Timber-Light', reception='Timber-Light', pantry='Tile', rest='Timber-Light', hall='Timber',
              passage='Deck-Timber', family='Timber-Light', workshop='Timber-Light',
              wudhu_m='Tile-Wet', wudhu_f='Tile-Wet', surau='Carpet-Prayer')
POD_BASE = None
def floors(fl):
    reg = slab(fl); z = FFL[fl]
    if fl == 'GF':
        zb = min(ST.ground_z(*P(rr, b)) for rr in (M.R_EDGE,) for b in range(0, 360, 5)) - 0.6
        put('GF', 'S-SLAB', 'Concrete', extrude(reg, zb, z - FIN))                       # podium: ground slab + plinth
        put('GF', 'L-WATR', 'Terrazzo', extrude(ring(M.R_POOL, M.R_POOL + 0.25), z - 0.80, z + 0.45))
        put('GF', 'L-WATR', 'Concrete', extrude(disc(M.R_POOL), zb, z - 0.80))
        put('GF', 'L-WATR', 'Water', extrude(disc(M.R_POOL), z - 0.80, z - 0.10))
    else:
        put(fl, 'S-SLAB', 'Concrete', extrude(reg, soffit(fl), z - FIN))
        put(fl, 'S-BEAM', 'Concrete', boolean('union', [m for m in beam_solids(fl) if m is not None]))
    rooms = [r for r in M.ROOMS if r['fl'] == fl]
    used = []
    for r in rooms:
        q = Int(room_poly(r), reg); used.append(room_poly(r))
        put(fl, 'A-FLOR', FINISH.get(r['kind'], 'Terrazzo-Light'), extrude(q, z - FIN, z))
    for c in M.CORE.values():
        cp = sec(c['b0'], c['b1'], M.R_GAL, M.R_MID); used.append(cp)
        put(fl, 'A-FLOR', 'Terrazzo', extrude(Int(cp, reg), z - FIN, z))
    rest = Dif(reg, U(used))
    if fl == 'GF':
        inner = Int(rest, disc(M.R_SLOT1)); outer = Dif(rest, disc(M.R_SLOT1))
        put(fl, 'A-FLOR', 'Terrazzo', extrude(inner, z - FIN, z))
        put(fl, 'A-FLOR', 'Paving', extrude(outer, z - FIN, z))
    else:
        walk = Dif(rest, disc(M.R_GF + 0.1))
        put(fl, 'A-FLOR', 'Deck-Timber', extrude(walk, z - FIN, z))
        put(fl, 'A-FLOR', 'Terrazzo-Light', extrude(Dif(rest, walk), z - FIN, z))
        # pods: a lid over every small room (ceiling +3.600) under the big wave roof
        for r in rooms:
            if r['kind'] in M.TALL: continue
            put(fl, 'A-CLNG', 'Pod-Lid', extrude(room_poly(r).buffer(0.08, join_style=2), LID, LID + 0.12))

# ================================================================================ walls, glazing, doors
def tall_zone():
    tz = [room_poly(r).buffer(0.2, join_style=2) for r in M.ROOMS if r['fl'] == 'L1' and r['kind'] in M.TALL]
    return U(tz + [ring(M.R_GF - 0.2, 40.0), core_secs(M.R_GAL - 0.2, M.R_MID + 0.2).buffer(0.25, join_style=2)])
TZ = None
S1, S2 = M.T_MID[0], M.T_OUT[0]                     # where the roof underside steps (middle tier / outer tier begin)
def tier_top(i, gap=0.0):
    """underside of roof tier i (0 funnel, 1 middle, 2 outer) - continuous inside its band; walls + glass keep a 30 mm
    shadow gap (the roof shells are 3 deg chords of the wave: the gap keeps every wall clear of them)"""
    if i == 0: return lambda x, y: M.fun_top(M.rad((x, y)), M.brg((x, y))) - M.FUN_T - gap
    if i == 1: return lambda x, y: M.mid_top(M.brg((x, y))) - M.MID_T - gap
    return lambda x, y: M.out_top(M.brg((x, y))) - M.ROOF_T - gap
WGAP = 0.03
def tier_of(r): return 0 if r < S1 else (1 if r < S2 else 2)
TIER_RINGS = None
def tier_rings():
    global TIER_RINGS
    if TIER_RINGS is None: TIER_RINGS = [disc(S1), ring(S1, S2), ring(S2, 80.0)]
    return TIER_RINGS
def l1_top(x, y):
    return tier_top(tier_of(M.rad((x, y))), WGAP)(x, y) if TZ.contains(Point(x, y)) else LID
def wall_parts(fl, u):
    """GF: under the L1 slab. L1: tall parts split at the roof steps so every piece follows ONE tier; pods to the lid"""
    if fl == 'GF': return [(u, lambda x, y: soffit('L1'))]
    tall = Int(u, TZ)
    return [(Int(tall, rg), tier_top(i, WGAP)) for i, rg in enumerate(tier_rings())] + [(Dif(u, TZ), lambda x, y: LID)]
def top_fn(fl):
    if fl == 'GF': return lambda x, y: soffit('L1')
    return l1_top
def split_tiers(pts):
    """split a wall line at the roof steps -> [(points, tier)] (radial lines cross the steps; arcs stay in one tier)"""
    ln = LineString(pts); out = []
    for i, rg in enumerate(tier_rings()):
        q = ln.intersection(rg.buffer(-0.005))
        for sg in ([q] if q.geom_type == 'LineString' else [x for x in getattr(q, 'geoms', []) if x.geom_type == 'LineString']):
            if sg.length > 0.02: out.append(([np.array(c_) for c_ in sg.coords], i))
    return out
def above_beams(fl):
    return beam_solids('L1') if fl == 'GF' else []

def walls(fl):
    ws = PL.floor_walls(fl); ops = openings(fl); z0 = FFL[fl]; ftop = top_fn(fl)
    cols = cols2d(fl); bms = above_beams(fl)
    uni = {t: U([wall2d(k, dd, t) for tt, k, dd in ws if tt == t]) for t in ('RC', 'EXT', 'INT')}
    uni['EXT'] = Dif(Dif(uni['EXT'], uni['RC']), cols)
    uni['INT'] = Dif(Dif(uni['INT'], U([uni['RC'], uni['EXT']])), cols)
    acc = {}
    for t, layer, mat in (('EXT', 'A-WALL', 'GRC-White'), ('INT', 'A-WALL', 'Plaster-White'), ('RC', 'S-CORE', 'Concrete')):
        u = uni[t]
        if u.is_empty: continue
        for part, ft in wall_parts(fl, u):
            flat_top = (fl == 'GF') or (part is not None and Dif(part, TZ).area >= part.area - 1e-6)
            for q in polys(part):
                if q.area < 0.005: continue
                # tall walls follow the wave: a fine cap triangulation so the top never cuts across the curve
                m = extrude_top(q, z0, ft) if flat_top else heightfield(q, ft, lambda x, y, z0=z0: z0, maxarea=0.06, minang=20)
                if m is None: continue
                qb = q.buffer(0.05)
                cut = [door_box(o, z0) for o in ops if qb.contains(Point(o['p']))]
                bb = q.bounds
                cut += [b for b in bms if b is not None and b.bounds[0][0] < bb[2] + 0.2 and b.bounds[1][0] > bb[0] - 0.2
                        and b.bounds[0][1] < bb[3] + 0.2 and b.bounds[1][1] > bb[1] - 0.2]
                if fl == 'L1':
                    cut += roof_cutters()
                    cut += [rf for rf in rafters() if rf.bounds[0][0] < bb[2] + 0.2 and rf.bounds[1][0] > bb[0] - 0.2
                            and rf.bounds[0][1] < bb[3] + 0.2 and rf.bounds[1][1] > bb[1] - 0.2]
                if cut: m = boolean('difference', [m] + cut)
                acc.setdefault((layer, mat), []).append(m)
    for (layer, mat), ms in acc.items():                 # one solid per wall type: no touching pieces, no internal faces
        put(fl, layer, mat, boolean('union', ms))
    gl = [(k, dd) for tt, k, dd in ws if tt == 'GL']
    gl_lines = [LineString(wall_line(k, dd)) for k, dd in gl]
    for k, dd in gl:
        if fl == 'GF': glazing_run(fl, wall_line(k, dd), ops, z0, ftop); continue
        for pts, i in split_tiers(wall_line(k, dd)):
            mid = LineString(pts).interpolate(0.5, normalized=True)
            ft = tier_top(i, WGAP) if TZ.contains(mid) else (lambda x, y: LID)
            glazing_run(fl, pts, ops, z0, ft)
    for o in ops:
        if o['kind'] == 'OP': continue
        on_gl = any(ln.distance(Point(o['p'])) < 0.06 for ln in gl_lines)
        actual = 'GL' if on_gl else ('RC' if o['room'] == 'core' else 'SOLID')
        comp = door_component(o['kind'], o['w'], actual)
        rot = math.degrees(math.atan2(o['t'][1], o['t'][0]))
        nloc = np.array([-o['t'][1], o['t'][0]])
        if np.dot(nloc, o['n']) < 0: rot += 180
        place(fl, 'A-DOOR', comp, o['p'], z0, rot)
def trim_glazing():
    for fl, cutters in (('GF', [b for b in above_beams('GF') if b is not None]), ('L1', rafters() + roof_cutters())):
        if not cutters or 'A-GLAZ' not in MESH[fl]: continue
        cutter = boolean('union', cutters)
        for k, ms in MESH[fl]['A-GLAZ'].items():
            body = boolean('union', ms) if k == 'Mullion' else trimesh.util.concatenate(ms)
            MESH[fl]['A-GLAZ'][k] = [boolean('difference', [body, cutter])]

# ================================================================================ columns: 12 frames x 2 rings, DIA 600, every floor
def columns():
    for fl in ('GF', 'L1'):
        z0 = FFL[fl]
        for rk, b, x, y, dia in M.columns(fl):
            if fl == 'GF':
                dp = beam_depth_at('L1', x, y)
                zt = (FFL['L1'] - FIN - dp) if dp > 0 else soffit('L1')
                m = cyl(x, y, dia / 2, z0, zt)
            else:
                m = cyl(x, y, dia / 2, z0, 60.0); v = m.vertices.copy(); top = v[:, 2] > 59
                v[top, 2] = [col_top_roof(*p) for p in v[top, :2]]; m.vertices = v
            put(fl, 'S-COLS', 'Concrete', m)
DOORS = {}
def door_component(kind, w, wall):
    name = f'DOOR {kind} {int(round(w * 1000))}' + {'GL': ' GLASS', 'RC': ' LIFT' if kind == 'SL' else '', 'SOLID': ''}[wall]
    if name in DOORS: return name
    H = HEAD[kind]; parts = []; fr = 'Mullion'
    hw = w / 2
    if kind in ('D', 'DD'):
        leaf_mat = 'Glass' if wall == 'GL' else 'Timber'
        parts += [(bx(-hw, -0.06, 0, -hw + 0.05, 0.06, H), fr), (bx(hw - 0.05, -0.06, 0, hw, 0.06, H), fr), (bx(-hw, -0.06, H - 0.05, hw, 0.06, H), fr)]
        if kind == 'D':
            parts.append((bx(-hw + 0.055, -0.022, 0.01, hw - 0.055, 0.022, H - 0.055), leaf_mat))
            parts.append((bx(hw - 0.17, 0.022, 1.0, hw - 0.15, 0.06, 1.1), 'Stainless'))
        else:
            parts.append((bx(-hw + 0.055, -0.022, 0.01, -0.003, 0.022, H - 0.055), leaf_mat))
            parts.append((bx(0.003, -0.022, 0.01, hw - 0.055, 0.022, H - 0.055), leaf_mat))
            parts += [(bx(-0.12, 0.022, 0.95, -0.10, 0.06, 1.25), 'Stainless'), (bx(0.10, 0.022, 0.95, 0.12, 0.06, 1.25), 'Stainless')]
    elif kind in ('SL', 'SF'):
        # sliding glass leaf on the room side + track; SF = shopfront (1000 sliding leaf + fixed pane = the glazed wall)
        parts.append((bx(-hw, 0.03, H - 0.10, hw + (w if kind == 'SL' else 0.0) * 0.0 + 0.05, 0.11, H), fr))
        parts.append((bx(-hw + 0.02, 0.05, 0.01, hw - 0.02, 0.07, H - 0.10), 'Glass' if wall == 'GL' else 'Timber'))
        if wall != 'GL': parts.append((bx(hw - 0.16, 0.07, 0.95, hw - 0.13, 0.10, 1.25), 'Stainless'))
        for xx in (-hw + 0.02, hw - 0.06):
            parts.append((bx(xx, 0.045, 0.01, xx + 0.04, 0.075, H - 0.10), fr))
        parts.append((bx(-hw + 0.02, 0.045, 0.0, hw - 0.02, 0.075, 0.08), fr))
        if wall == 'RC':                                 # lift landing door: brushed steel twin leaves
            parts = [(bx(-hw, -0.06, 0, -hw + 0.06, 0.06, H), 'Lift-Steel'), (bx(hw - 0.06, -0.06, 0, hw, 0.06, H), 'Lift-Steel'),
                     (bx(-hw, -0.06, H - 0.08, hw, 0.06, H), 'Lift-Steel'),
                     (bx(-hw + 0.06, -0.02, 0, -0.005, 0.02, H - 0.08), 'Lift-Steel'), (bx(0.005, -0.02, 0, hw - 0.06, 0.02, H - 0.08), 'Lift-Steel')]
    elif kind == 'RS':
        parts += [(bx(-hw - 0.05, 0.10, H, hw + 0.05, 0.50, H + 0.45), 'Steel-Grey'),
                  (bx(-hw - 0.05, 0.10, 0, -hw + 0.03, 0.20, H), 'Steel-Grey'), (bx(hw - 0.03, 0.10, 0, hw + 0.05, 0.20, H), 'Steel-Grey')]
    DOORS[name] = parts; LIB[name] = parts
    return name

def glazing_run(fl, pts, ops, z0, ftop):
    """glass + mullions + rails along one glazed wall line; openings for doors and for the columns on the line"""
    pts = [np.asarray(p, float) for p in pts]
    line = LineString(pts)
    L = line.length
    cuts = []                                       # (s0, s1, kind)
    for o in ops:
        if line.distance(Point(o['p'])) < 0.06:
            s = line.project(Point(o['p'])); cuts.append((s - o['w'] / 2, s + o['w'] / 2, 'door'))
    for rk, b, x, y, dia in M.columns(fl):
        if line.distance(Point(x, y)) < dia / 2 + 0.02:
            s = line.project(Point(x, y)); cuts.append((s - dia / 2 - 0.01, s + dia / 2 + 0.01, 'col'))
    cuts.sort()
    def sub(s0, s1):
        s0, s1 = max(0.0, s0), min(L, s1)
        if s1 - s0 < 0.02: return None
        ss = [s0] + [line.project(Point(p)) for p in pts if s0 + 1e-3 < line.project(Point(p)) < s1 - 1e-3] + [s1]
        return [np.array(line.interpolate(s).coords[0]) for s in ss]
    # free intervals
    free, s = [], 0.0
    for a, b, k in cuts:
        if a > s: free.append((s, a))
        s = max(s, b)
    if s < L: free.append((s, L))
    zr = 0.06
    for a, b in free:
        p = sub(a, b)
        if p is None: continue
        put(fl, 'A-GLAZ', 'Glass', prism_path(p, 0.024, lambda x, y: z0 + zr, lambda x, y: ftop(x, y) - zr))
        put(fl, 'A-GLAZ', 'Mullion', prism_path(p, 0.12, lambda x, y: z0, lambda x, y: z0 + zr))
        put(fl, 'A-GLAZ', 'Mullion', prism_path(p, 0.12, lambda x, y: ftop(x, y) - zr, ftop))
        # mullions: at the ends and about every 1.2 m
        nmul = max(1, int(round((b - a) / 1.2)))
        for i in range(nmul + 1):
            sm = a + (b - a) * i / nmul; c = np.array(line.interpolate(min(max(sm, a + 0.03), b - 0.03)).coords[0])
            tv = np.array(line.interpolate(min(sm + 0.01, L)).coords[0]) - np.array(line.interpolate(max(sm - 0.01, 0)).coords[0])
            tv /= np.linalg.norm(tv) + 1e-12
            put(fl, 'A-GLAZ', 'Mullion', prism_path([c - tv * 0.03, c + tv * 0.03], 0.12, lambda x, y: z0, ftop))
    # transoms over the doors
    for a, b, k in cuts:
        if k != 'door': continue
        p = sub(a, b)
        if p is None: continue
        o = min(ops, key=lambda o_: Point(o_['p']).distance(line.interpolate((a + b) / 2)))
        hz = z0 + HEAD[o['kind']]
        put(fl, 'A-GLAZ', 'Mullion', prism_path(p, 0.12, lambda x, y: hz, lambda x, y: hz + zr))
        put(fl, 'A-GLAZ', 'Glass', prism_path(p, 0.024, lambda x, y: hz + zr, lambda x, y: ftop(x, y) - zr))
        put(fl, 'A-GLAZ', 'Mullion', prism_path(p, 0.12, lambda x, y: ftop(x, y) - zr, ftop))

class Rec:
    def __init__(s): s.items, s.lines = [], []
    def add_blockref(s, name, ins, dxfattribs=None):
        a = dxfattribs or {}; s.items.append((name, np.array(ins[:2], float) / 1000, a.get('rotation', 0.0), a.get('xscale', 1.0), a.get('layer', '')))
        return s
    def add_auto_attribs(s, *a, **k): return s
    def add_line(s, p0, p1, dxfattribs=None):
        s.lines.append((np.array(p0[:2], float) / 1000, np.array(p1[:2], float) / 1000, (dxfattribs or {}).get('layer', '')))

def chair(x, y, face, mat='Chair-Seat'):
    """chair centred (x, y) facing `face` degrees (0 = +x)"""
    ps = [(bx(-0.2, -0.21, 0.43, 0.2, 0.21, 0.47), mat), (bx(-0.22, -0.21, 0.47, -0.19, 0.21, 0.86), mat)]
    for lx in (-0.18, 0.17):
        for ly in (-0.18, 0.18): ps.append((bx(lx - 0.015, ly - 0.015, 0, lx + 0.015, ly + 0.015, 0.43), 'Steel-Dark'))
    Tm = trimesh.transformations.rotation_matrix(math.radians(face), (0, 0, 1)); Tm[:3, 3] = [x, y, 0]
    out = []
    for m, k in ps:
        m = m.copy(); m.apply_transform(Tm); out.append((m, k))
    return out
def ped_table(x0, y0, x1, y1, mat='Timber-Light', h=0.75, round_r=None):
    if round_r: top = cyl(0, 0, round_r, h - 0.03, h, 32)
    else: top = bx(x0, y0, h - 0.03, x1, y1, h)
    return [(top, mat), (cyl(0, 0, 0.04, 0.02, h - 0.03, 12), 'Steel-Dark'), (cyl(0, 0, 0.24, 0, 0.02, 24), 'Steel-Dark')]
def build_components():
    L = {}
    L['F-TABLE4'] = ped_table(-0.4, -0.4, 0.4, 0.4) + sum([chair(x, y, r) for x, y, r in ((0, 0.65, -90), (0, -0.65, 90), (0.65, 0, 180), (-0.65, 0, 0))], [])
    L['F-TABLE2'] = ped_table(-0.35, -0.35, 0.35, 0.35) + sum([chair(x, y, r) for x, y, r in ((0, 0.6, -90), (0, -0.6, 90))], [])
    L['F-RTABLE8'] = ped_table(0, 0, 0, 0, round_r=0.75) + sum([chair(1.1 * math.cos(a), 1.1 * math.sin(a), math.degrees(a) + 180) for a in np.linspace(0, 2 * math.pi, 9)[:-1]], [])
    L['F-DESK'] = [(bx(-0.7, -0.35, 0.72, 0.7, 0.35, 0.75), 'Timber-Light'), (bx(-0.7, -0.35, 0, -0.67, 0.35, 0.72), 'Steel-Grey'),
                   (bx(0.67, -0.35, 0, 0.7, 0.35, 0.72), 'Steel-Grey'), (bx(-0.67, -0.33, 0.3, 0.67, -0.31, 0.72), 'Steel-Grey')] + chair(0, 0.65, -90, 'Upholstery-Grey')
    L['F-MEET8'] = [(bx(-1.2, -0.5, 0.72, 1.2, 0.5, 0.75), 'Timber-Light'), (bx(-0.9, -0.06, 0, -0.8, 0.06, 0.72), 'Steel-Dark'), (bx(0.8, -0.06, 0, 0.9, 0.06, 0.72), 'Steel-Dark')] + \
                   sum([chair(x, sy * 0.8, -90 * sy, 'Upholstery-Grey') for x in (-0.75, 0, 0.75) for sy in (1, -1)], []) + chair(1.5, 0, 180, 'Upholstery-Grey') + chair(-1.5, 0, 0, 'Upholstery-Grey')
    L['F-COUNTER'] = [(bx(-1.0, -0.3, 0.08, 1.0, 0.27, 1.0), 'Solid-Surface'), (bx(-0.98, -0.28, 0, 0.98, 0.25, 0.08), 'Steel-Dark'), (bx(-1.02, -0.32, 1.0, 1.02, 0.34, 1.04), 'Timber')]
    sh = [(bx(-0.9, -0.225, 0, -0.88, 0.225, 2.0), 'Timber-Light'), (bx(0.88, -0.225, 0, 0.9, 0.225, 2.0), 'Timber-Light'), (bx(-0.88, -0.225, 0, 0.88, -0.205, 2.0), 'Steel-Grey')]
    sh += [(bx(-0.88, -0.205, z, 0.88, 0.225, z + 0.025), 'Timber-Light') for z in (0.08, 0.5, 0.9, 1.3, 1.7, 1.975)]
    L['F-SHELF'] = sh
    L['F-DISPLAY'] = [(bx(-0.6, -0.4, 0, 0.6, 0.4, 0.85), 'Timber'), (bx(-0.56, -0.36, 0.85, 0.56, 0.36, 1.2), 'Glass')]
    L['F-SOFA'] = [(bx(-1.0, -0.175, 0.1, 1.0, 0.425, 0.44), 'Upholstery-Teal'), (bx(-1.0, -0.425, 0.1, 1.0, -0.175, 0.82), 'Upholstery-Teal'),
                   (bx(-1.0, -0.425, 0.1, -0.82, 0.425, 0.62), 'Upholstery-Teal'), (bx(0.82, -0.425, 0.1, 1.0, 0.425, 0.62), 'Upholstery-Teal'),
                   (bx(-0.98, -0.4, 0, 0.98, 0.4, 0.1), 'Steel-Dark')]
    L['F-BENCH'] = [(bx(-0.9, -0.225, 0.40, 0.9, 0.225, 0.45), 'Timber'), (bx(-0.75, -0.2, 0, -0.7, 0.2, 0.40), 'Steel-Dark'), (bx(0.7, -0.2, 0, 0.75, 0.2, 0.40), 'Steel-Dark')]
    L['F-PLINTH'] = [(bx(-0.5, -0.5, 0, 0.5, 0.5, 0.9), 'Plaster-White'), (bx(-0.38, -0.38, 0.9, 0.38, 0.38, 1.5), 'Glass'), (bx(-0.15, -0.15, 0.9, 0.15, 0.15, 1.12), 'Brass')]
    L['F-BED'] = [(bx(-0.4, -0.95, 0.30, 0.4, 0.95, 0.55), 'Porcelain'), (bx(-0.4, -0.95, 0.22, 0.4, 0.95, 0.30), 'Steel-Grey'),
                  (bx(-0.35, 0.6, 0.55, 0.35, 0.9, 0.65), 'Porcelain')] + [(bx(x - 0.02, y - 0.02, 0, x + 0.02, y + 0.02, 0.22), 'Steel-Grey') for x in (-0.36, 0.36) for y in (-0.9, 0.9)]
    L['F-LOCKER'] = [(bx(-0.9, -0.25, 0.1, 0.9, 0.25, 1.9), 'Steel-Grey'), (bx(-0.88, -0.23, 0, 0.88, 0.23, 0.1), 'Steel-Dark')] + [(bx(x - 0.004, 0.25, 0.15, x + 0.004, 0.26, 1.85), 'Steel-Dark') for x in np.linspace(-0.6, 0.6, 5)]
    L['F-PANEL'] = [(bx(-1.2, -0.3, 0, 1.2, 0.3, 2.0), 'Steel-Grey')] + [(bx(x - 0.004, 0.3, 0.1, x + 0.004, 0.31, 1.9), 'Steel-Dark') for x in (-0.6, 0, 0.6)]
    L['F-RACK'] = [(bx(-0.3, -0.5, 0, 0.3, 0.5, 2.0), 'Steel-Dark')]
    L['F-PALLET'] = [(bx(-0.6, -0.5, 0, 0.6, 0.5, 0.15), 'Timber'), (bx(-0.55, -0.45, 0.15, 0.55, 0.45, 1.05), 'Cardboard')]
    L['F-COLDROOM'] = [(bx(-0.9, -0.7, 0, 0.9, 0.7, 2.4), 'Porcelain'), (bx(-0.45, 0.7, 0.05, 0.45, 0.72, 2.05), 'Steel-Grey')]
    L['F-ISLAND'] = [(bx(-1.5, -0.45, 0.1, 1.5, 0.45, 0.88), 'Stainless'), (bx(-1.52, -0.47, 0.88, 1.52, 0.47, 0.92), 'Solid-Surface'), (bx(-1.45, -0.4, 0, 1.45, 0.4, 0.1), 'Steel-Dark')] + \
                    [(cyl(x, 0, 0.18, 0.92, 0.94, 20), 'Steel-Dark') for x in (-0.9, -0.45)]
    L['F-SHOES'] = [(bx(-0.9, -0.175, 0, 0.9, 0.175, 0.03), 'Timber'), (bx(-0.9, -0.175, 0.03, -0.88, 0.175, 0.9), 'Timber'), (bx(0.88, -0.175, 0.03, 0.9, 0.175, 0.9), 'Timber')] + \
                   [(bx(-0.88, -0.175, z, 0.88, 0.175, z + 0.02), 'Timber') for z in (0.3, 0.6, 0.88)]
    L['F-MAT'] = [(bx(-1.0, -0.7, 0, 1.0, 0.7, 0.02), 'Rubber-Mat')]
    wc = [(cyl(0, 0.12, 0.19, 0.0, 0.40, 24), 'Porcelain'), (bx(-0.22, -0.26, 0.0, 0.22, -0.08, 0.42), 'Porcelain'), (bx(-0.18, 0.0, 0.40, 0.18, 0.32, 0.43), 'Porcelain')]
    L['P-WC'] = wc
    def moved(parts, dx, dy):
        out = []
        for m, k in parts:
            m = m.copy(); m.apply_translation((dx, dy, 0)); out.append((m, k))
        return out
    L['P-CUBICLE'] = [(bx(-0.45, -0.75, 0.15, -0.43, 0.75, 2.0), 'Partition'), (bx(0.43, -0.75, 0.15, 0.45, 0.75, 2.0), 'Partition'),
                      (bx(-0.43, 0.73, 0.15, 0.43, 0.75, 2.0), 'Partition'), (bx(-0.45, 0.72, 2.0, 0.45, 0.76, 2.04), 'Stainless')] + \
                     [(bx(x - 0.02, y - 0.02, 0, x + 0.02, y + 0.02, 0.15), 'Stainless') for x in (-0.44, 0.44) for y in (-0.7, 0.74)] + moved(wc, 0, -0.53)
    bas = [(bx(-0.3, -0.225, 0.80, 0.3, 0.225, 0.85), 'Solid-Surface'), (cyl(0, 0.03, 0.17, 0.72, 0.80, 24), 'Porcelain'),
           (bx(-0.02, -0.21, 0.85, 0.02, -0.12, 1.0), 'Stainless'), (bx(-0.3, -0.225, 1.15, 0.3, -0.215, 1.9), 'Stainless')]
    L['P-BASIN'] = bas
    L['P-URINAL'] = [(bx(-0.18, -0.175, 0.45, 0.18, 0.12, 1.0), 'Porcelain'), (bx(0.22, -0.175, 0.3, 0.24, 0.35, 1.6), 'Partition')]
    L['P-SINK2'] = [(bx(-0.6, -0.3, 0.1, 0.6, 0.3, 0.9), 'Stainless'), (bx(-0.58, -0.28, 0, 0.58, 0.28, 0.1), 'Steel-Dark'), (bx(-0.02, -0.28, 0.9, 0.02, -0.2, 1.15), 'Stainless')]
    L['P-STOVE'] = [(bx(-0.45, -0.3, 0, 0.45, 0.3, 0.9), 'Steel-Dark'), (bx(-0.5, -0.3, 1.8, 0.5, 0.25, 2.2), 'Stainless')] + [(cyl(x, y, 0.11, 0.9, 0.92, 16), 'Steel-Grey') for x in (-0.2, 0.2) for y in (-0.12, 0.12)]
    L['P-FRIDGE'] = [(bx(-0.35, -0.35, 0, 0.35, 0.35, 1.9), 'Stainless'), (bx(0.25, 0.35, 0.9, 0.28, 0.38, 1.5), 'Steel-Dark')]
    L['P-SHOWER'] = [(bx(-0.45, -0.45, 0, 0.45, 0.45, 0.05), 'Porcelain'), (bx(-0.45, 0.43, 0.05, 0.1, 0.45, 2.0), 'Glass'), (bx(0.43, -0.45, 0.05, 0.45, 0.45, 2.0), 'Glass'),
                     (bx(-0.05, -0.45, 1.9, 0.05, -0.3, 1.95), 'Stainless')]
    L['P-WUDHU'] = [(cyl(0, 0.15, 0.15, 0, 0.40, 20), 'Stainless'), (bx(-0.35, -0.275, 0.0, 0.35, -0.05, 0.08), 'Tile-Wet'),
                    (bx(-0.03, -0.275, 0.85, 0.03, -0.18, 0.95), 'Stainless'), (bx(-0.35, -0.275, 0.78, 0.35, -0.2, 0.82), 'Solid-Surface')]
    L['P-MOPSINK'] = [(bx(-0.3, -0.3, 0, 0.3, 0.3, 0.5), 'Porcelain')]
    L['P-OKUWC'] = moved(wc, -0.45, -0.78) + moved(bas, 0.6, -0.775) + [(bx(-0.99, -0.45, 0.72, -0.95, 0.45, 0.76), 'Stainless'),
                                                                           (bx(-0.08, -0.95, 0.72, -0.04, -0.3, 0.76), 'Stainless')]
    L['P-DUMBWAITER'] = [(bx(-0.4, -0.4, 0, 0.4, 0.4, 1.2), 'Stainless')]
    return L

# ================================================================================ stairs
def core_stairs():
    for c in M.CORE.values():
        s = c['s']; st0, st1 = c['stair_b']; wl = c['wA']
        run = c['runs'][0]; z0 = FFL['GF']; h = run['h']
        b0 = st0 + s * deg(run['land'], wl); b1 = st1 - s * deg(run['land'], wl)
        bs = [b0 + (b1 - b0) * i / (run['nA'] - 1) for i in range(run['nA'])]
        waist = 0.18; blocks = []
        for i in range(run['nA'] - 1):
            zt = z0 + (i + 1) * h
            blocks.append(extrude(sec(bs[i], bs[i + 1], c['rA'][0], c['rA'][1]), zt - h - waist, zt))
        zh = z0 + run['nA'] * h
        blocks.append(extrude(sec(b1, st1, c['rA'][0], c['rB'][1]), zh - 0.22, zh))
        put('GF', 'A-STRS', 'Terrazzo-Light', boolean('union', blocks))
        blocks = []; rb = bs[::-1]
        for i in range(run['nB'] - 1):
            zt = zh + (i + 1) * h
            blocks.append(extrude(sec(rb[i], rb[i + 1], c['rB'][0], c['rB'][1]), zt - h - waist, zt))
        put('GF', 'A-STRS', 'Terrazzo-Light', boolean('union', blocks))
        for (r_, bb, zs, ze) in ((c['rA'][1] - 0.03, (bs[0], bs[-1]), z0 + h, zh), (c['rB'][0] + 0.03, (bs[-1], bs[0]), zh + h, z0 + run['n'] * h - h)):
            seq = bseq(bb[0], bb[1], 1.5); pts = [P(r_, b) for b in seq]
            fr = [(b - bb[0]) / (bb[1] - bb[0]) for b in seq]
            zp = np.array([zs + (ze - zs) * f for f in fr])
            put('GF', 'A-HRAL', 'Steel-Dark', prism_path(pts, 0.03, zp - 0.25, zp + 0.90))
            put('GF', 'A-HRAL', 'Stainless', prism_path(pts, 0.06, zp + 0.88, zp + 0.95))
        # L1: guard across the stair well opening on the floor landing side
        pa, pb = P(c['rA'][0], bs[0]), P(c['rB'][0], bs[0])           # over flight A only (flight B arrives on the outer half)
        put('L1', 'A-HRAL', 'Steel-Dark', prism_path([pa, pb], 0.03, lambda x, y: L1, lambda x, y: L1 + 1.0))
        put('L1', 'A-HRAL', 'Stainless', prism_path([pa, pb], 0.06, lambda x, y: L1 + 0.98, lambda x, y: L1 + 1.05))
        lb0, lb1 = sorted(c['lift']); lr0, lr1 = c['lift_r']
        put('GF', 'S-CORE', 'Lift-Steel', extrude(sec(lb0 + deg(0.15, lr0), lb1 - deg(0.15, lr0), lr0 + 0.12, lr1 - 0.15), GF, GF + 2.5))

def ext_stair(key):
    s_ = M.EXT[key]; O, a, n = M.ext_stair_frame(s_); w = s_['w']
    mat = 'Terrazzo-Light' if key == 'E1' else 'Steel-Dark'
    u = 0.0; z = s_['z0']; blocks = []; prof = [(0.0, z)]; lands = []
    def rect(u0, u1, ww=w): return Polygon([O + a * u0 + n * ww / 2, O + a * u1 + n * ww / 2, O + a * u1 - n * ww / 2, O + a * u0 - n * ww / 2])
    for t_, k_ in s_['seq']:
        if t_ == 'land':
            blocks.append(extrude(rect(u, u + k_), z - 0.25, z)); lands.append((u, u + k_, z)); prof.append((u + k_, z)); u += k_
        else:
            for i in range(k_ - 1):
                z -= s_['h']
                blocks.append(extrude(rect(u, u + s_['go']), z - s_['h'] - 0.20, z)); u += s_['go']
            z -= s_['h']; prof.append((u, z + s_['h']))
    put('GF', 'A-STRS', mat, boolean('union', blocks))
    us = np.array([p[0] for p in prof]); zs = np.array([p[1] for p in prof])
    for sg in (-1, 1):
        pts = [O + a * uu + n * sg * (w / 2 + 0.03) for uu in us]
        put('GF', 'A-STRS', 'Steel-Dark', prism_path(pts, 0.03, zs - 0.40, zs + 0.05))
        put('GF', 'A-HRAL', 'Glass-Balustrade', prism_path([O + a * uu + n * sg * (w / 2 + 0.06) for uu in us], 0.02, zs + 0.05, zs + 1.05))
        put('GF', 'A-HRAL', 'Stainless', prism_path([O + a * uu + n * sg * (w / 2 + 0.06) for uu in us], 0.05, zs + 1.03, zs + 1.08))
    for u0, u1, zl in lands:
        if zl > s_['z0'] - 0.01: continue
        p = O + a * (u0 + u1) / 2; zg = site_z(*p)
        for sg in (-1, 1):
            q = p + n * sg * (w / 2 - 0.2)
            put('GF', 'S-COLS', 'Steel-Dark', cyl(q[0], q[1], 0.12, zg - 0.3, zl - 0.25, 12))

def site_steps(O, a, n, w, z0, nr, h, nf, land=1.8, going=0.30, base=None, mat='Terrazzo-Light'):
    """straight external steps down from z0 (nr risers, a landing after nf), solid to the ground"""
    blocks = []; u = 0.0; z = z0; prof = [(0.0, z0)]
    def rect(u0, u1): return Polygon([O + a * u0 + n * w / 2, O + a * u1 + n * w / 2, O + a * u1 - n * w / 2, O + a * u0 - n * w / 2])
    for i in range(nr):
        if i == nf:
            blocks.append(extrude(rect(u, u + land), (base if base is not None else z - 3.0), z)); u += land; prof.append((u, z))
        z -= h
        blocks.append(extrude(rect(u, u + going), (base if base is not None else z - 3.0), z)); u += going; prof.append((u, z))
    put('SITE', 'L-SITE', mat, boolean('union', blocks))
    us = np.array([p[0] for p in prof]); zs = np.array([p[1] for p in prof])
    for sg in (-1, 1):
        pts = [O + a * uu + n * sg * (w / 2 - 0.05) for uu in us]
        put('SITE', 'A-HRAL', 'Stainless', prism_path(pts, 0.05, zs + 0.85, zs + 0.90))
        put('SITE', 'A-HRAL', 'Steel-Dark', prism_path(pts, 0.04, zs, zs + 0.86))
    return u

# ================================================================================ balustrades, fins, truss
def rail(lv, pts, zz, h=1.1):
    put(lv, 'A-HRAL', 'Glass-Balustrade', prism_path(pts, 0.02, lambda x, y: zz, lambda x, y: zz + h))
    put(lv, 'A-HRAL', 'Stainless', prism_path(pts, 0.05, lambda x, y: zz + h - 0.02, lambda x, y: zz + h + 0.03))
def arc_rail(lv, rr, b0, b1, zz, cut=None):
    ln = LineString(arc(rr, b0, b1))
    if cut is not None and not cut.is_empty: ln = ln.difference(cut)
    for sg in ([ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))):
        if sg.length > 0.15: rail(lv, [np.array(c_) for c_ in sg.coords], zz)
def edge_rails():
    lk = link_polys().buffer(0.02)
    cores = core_secs(M.R_BR1 - 0.3, M.R_MID + 0.3)
    colc = cols2d('L1').buffer(0.02)
    arc_rail('L1', M.R_BR0 + 0.06, 0, 360, L1, colc)                                   # bridge inner edge, between the columns
    arc_rail('L1', M.R_BR1 - 0.05, 0, 360, L1, U([lk, cores]))                         # bridge outer edge (not at links / cores)
    for k in M.GATES.values():                                                          # passages: slot edge open -> rail
        arc_rail('L1', M.R_SLOT1 + 0.05, g(k), g(k) + DB, L1, lk)
    for r in [q for q in M.ROOMS if q['fl'] == 'L1' and q['link'] is not None]:        # link sides
        b = r['link']; nn = tdir(b)
        for sg in (-1, 1):
            rail('L1', [P(M.R_BR1, b) + nn * sg * (M.LINK_W / 2 - 0.05), P(M.R_SLOT1, b) + nn * sg * (M.LINK_W / 2 - 0.05)], L1)
    # fin walk outer edge (open at E1 + E2, none on the hall truss facade)
    e1 = M.EXT['E1']; e2 = M.EXT['E2']; O2, a2, n2 = M.ext_stair_frame(e2)
    cut = U([sec(e1['b'] - deg(1.05, M.R_EDGE), e1['b'] + deg(1.05, M.R_EDGE), 20, 30),
             sec(*PL.e2_span(0.3), 20, 30), colc])
    arc_rail('L1', M.R_EDGE - 0.08, g(11), g(9) + 360, L1, cut)
    for b in (g(9), g(11)):                                                             # walk ends at the hall
        pass
def fins():
    """vertical bronze fins on ring B (R24.0) between the columns, L1 slab to the roof; open at the four passages,
    the hall truss, E1 and E2 - one FIN component (1 m) scaled to each height"""
    LIB['FIN'] = [(bx(-0.05, -0.30, 0.0, 0.05, 0.30, 1.0), 'Fin-Bronze')]
    for b in PL.fin_bearings():
        p = P(M.RING['B'], b); zt = tier_top(2)(*p) - RAFTER_D
        place('L1', 'A-FINS', 'FIN', p, L1, -b, sz=zt - L1)
def truss():
    p0, p1 = M.TRUSS['p0'], M.TRUSS['p1']; D_ = M.TRUSS['depth']; n = M.TRUSS['panels']
    u = (p1 - p0) / np.linalg.norm(p1 - p0); p0, p1 = p0 + u * 0.3, p1 - u * 0.3        # between the column faces
    zb, zt = L1 + 0.125, L1 + D_ - 0.125
    pts = [p0 + (p1 - p0) * i / n for i in range(n + 1)]
    tm = [bar((*p0, zb), (*p1, zb), 0.25), bar((*p0, zt), (*p1, zt), 0.25)]
    tm += [bar((*p, zb), (*p, zt), 0.15) for p in pts]
    for i in range(n):
        a_, b_ = pts[i], pts[i + 1]
        tm.append(bar((*a_, zt), (*b_, zb), 0.15) if i < n / 2 else bar((*a_, zb), (*b_, zt), 0.15))
    for m in tm: put('L1', 'S-TRUS', 'Bronze-Anodised', m)

# ================================================================================ roof: the v4 form (3 tiers on the wave + funnel)
def polar_shell(r0, r1, top, thick, nr=2, bottom=None):
    """closed shell between radii r0..r1, top surface z = top(r, b), constant thickness (or bottom(r, b)); 3 deg facets"""
    rs = list(np.linspace(r0, r1, nr + 1)); nb = len(FULL)
    V, F = [], []
    def vid(i, j, lay): return (lay * len(rs) + i) * nb + j
    for lay in (0, 1):
        for i, r in enumerate(rs):
            for j, b in enumerate(FULL):
                p = P(r, b); V.append((p[0], p[1], (bottom(r, b) if bottom else top(r, b) - thick) if lay else top(r, b)))
    def q(a, b, c, d_): F.extend([(a, b, c), (a, c, d_)])
    for i in range(len(rs) - 1):
        for j in range(nb):
            j2 = (j + 1) % nb
            q(vid(i, j, 0), vid(i, j2, 0), vid(i + 1, j2, 0), vid(i + 1, j, 0))
            q(vid(i, j, 1), vid(i + 1, j, 1), vid(i + 1, j2, 1), vid(i, j2, 1))
    for i in (0, len(rs) - 1):
        for j in range(nb):
            j2 = (j + 1) % nb
            q(vid(i, j, 0), vid(i, j, 1), vid(i, j2, 1), vid(i, j2, 0))
    m = trimesh.Trimesh(np.array(V), np.array(F), process=True); trimesh.repair.fix_normals(m); return m
def band(rr, zb, zt, th=0.024):
    """vertical ring band at radius rr from zb(b) to zt(b)"""
    pts = [P(rr, b) for b in FULL] + [P(rr, FULL[0])]
    bs = list(FULL) + [FULL[0]]
    return prism_path(pts, th, np.array([zb(b) for b in bs]), np.array([zt(b) for b in bs]))
CUTTERS = None
def roof_cutters():
    """solids from each roof tier's underside up to +60: L1 walls / glass are cut with them, so nothing can poke into the
    roof (they use the same 3 deg facets as the roof shells)"""
    global CUTTERS
    if CUTTERS is None:
        CUTTERS = [polar_shell(0.05, S1, lambda r, b: 60.0, 0, 4, bottom=lambda r, b: M.fun_top(r, b) - M.FUN_T),
                   polar_shell(S1, S2, lambda r, b: 60.0, 0, 1, bottom=lambda r, b: M.mid_top(b) - M.MID_T),
                   polar_shell(S2, 40.0, lambda r, b: 60.0, 0, 1, bottom=lambda r, b: M.out_top(b) - M.ROOF_T)]
    return CUTTERS
RAFTERS = None
def rafters():
    """24 stepped steel rafters (12 on the column frames) under the three tiers, ring A -> ring B -> eave, + the posts at the steps"""
    global RAFTERS
    if RAFTERS is not None: return RAFTERS
    out = []; rc_o = (M.T_OUT[0] + M.T_MID[1]) / 2; rc_i = (M.T_MID[0] + M.R_FUN) / 2
    for b in M.GRIDS:
        segs = [(M.RING['A'] - 0.3, S1, 0), (S1, S2, 1), (S2, M.T_OUT[1] - 0.3, 2)]
        for r0, r1, i in segs:
            rs = np.linspace(r0, r1, 6); pts = [P(r, b) for r in rs]
            zt = np.array([tier_top(i)(*P(r, b)) for r in rs])
            out.append(prism_path(pts, 0.25, zt - RAFTER_D, zt))
        for rr, i_lo, i_hi in ((S1, 1, 0), (S2, 2, 1)):
            p = P(rr, b); zl = tier_top(i_lo)(*p) - RAFTER_D; zh = tier_top(i_hi)(*P(rr - 0.01, b))
            out.append(prism_path([p - d(b) * 0.125, p + d(b) * 0.125], 0.25, lambda x, y: zl, lambda x, y: zh))
    RAFTERS = [m for m in out if m is not None]
    return RAFTERS
def roof():
    out_t = lambda r, b: M.out_top(b); mid_t = lambda r, b: M.mid_top(b); fun_t = lambda r, b: M.fun_top(r, b)
    put('ROOF', 'A-ROOF', 'Roof-Alu', polar_shell(M.T_OUT[0], M.T_OUT[1], out_t, M.ROOF_T, 3))
    put('ROOF', 'A-ROOF', 'Roof-Alu', polar_shell(M.T_MID[0], M.T_MID[1], mid_t, M.MID_T, 2))
    put('ROOF', 'A-ROOF', 'Roof-Membrane', polar_shell(M.R_GLASS, M.R_FUN, fun_t, M.FUN_T, 4))
    put('ROOF', 'A-ROOF-GLAZ', 'Glass', polar_shell(M.R_OC + 0.15, M.R_GLASS, lambda r, b: M.fun_top(r, b) - 0.10, 0.06, 3))
    # oculus compression ring + 24 ribs under the glass + ring at the glass edge
    put('ROOF', 'S-TRUS', 'Steel-Dark', polar_shell(M.R_OC, M.R_OC + 0.15, lambda r, b: M.fun_top(r, b) + 0.10, 0.70, 1))
    put('ROOF', 'S-TRUS', 'Steel-Dark', polar_shell(M.R_GLASS - 0.12, M.R_GLASS, lambda r, b: M.fun_top(r, b), M.FUN_T + 0.25, 1))
    for b in M.GRIDS:
        a_, b_ = P(M.R_OC + 0.15, b), P(M.R_GLASS - 0.12, b)
        put('ROOF', 'S-TRUS', 'Steel-Dark', bar((*a_, M.fun_top(M.R_OC + 0.15, b) - 0.30), (*b_, M.fun_top(M.R_GLASS - 0.12, b) - 0.30), 0.16))
    # clerestories where the tiers overlap (glass + mullion caps), part of the roof chunk
    rc_o = (M.T_OUT[0] + M.T_MID[1]) / 2; rc_i = (M.T_MID[0] + M.R_FUN) / 2
    put('ROOF', 'A-ROOF-GLAZ', 'Glass', band(rc_o, lambda b: M.out_top(b) + 0.02, lambda b: M.mid_top(b) - M.MID_T - 0.02))
    put('ROOF', 'A-ROOF-GLAZ', 'Glass', band(rc_i, lambda b: M.mid_top(b) + 0.02, lambda b: M.fun_top(rc_i, b) - M.FUN_T - 0.02))
    for b in FULL[::2]:
        for rr, zb, zt in ((rc_o, M.out_top(b), M.mid_top(b) - M.MID_T), (rc_i, M.mid_top(b), M.fun_top(rc_i, b) - M.FUN_T)):
            p = P(rr, b); tv = tdir(b)
            put('ROOF', 'A-ROOF-GLAZ', 'Mullion', prism_path([p - tv * 0.03, p + tv * 0.03], 0.10, lambda x, y: zb, lambda x, y: zt))
    # bronze fascia at the eave + at the funnel rim
    put('ROOF', 'A-ROOF', 'Fin-Bronze', polar_shell(M.T_OUT[1], M.T_OUT[1] + 0.08, lambda r, b: M.out_top(b) + 0.10, M.ROOF_T + 0.30, 1))
    for m in rafters(): put('ROOF', 'S-TRUS', 'Steel-Dark', m)
    # ring members on the column rings (carry the rafters between the frames)
    for rr, und in ((M.RING['A'], lambda b: M.fun_top(M.RING['A'], b) - M.FUN_T), (M.RING['B'], lambda b: M.out_top(b) - M.ROOF_T)):
        put('ROOF', 'S-TRUS', 'Steel-Dark', band(rr, lambda b, u=und: u(b) - RAFTER_D, lambda b, u=und: u(b) - 0.02, th=0.30))

def vortex():
    """the rain vortex: a water curtain R2.42 from the oculus to the pool, split at the chunk joints"""
    zt = M.Z_OC - 0.35; cuts = [GF - 0.10, soffit('L1'), zt]
    for lv, (z0, z1) in zip(('GF', 'L1'), zip(cuts[:-1], cuts[1:])):
        put(lv, 'L-WATR', 'Water-Fall', extrude(Dif(disc(2.45), disc(2.39)), z0, z1))
    put('GF', 'L-WATR', 'Water-Fall', extrude(Dif(disc(3.0), disc(1.8)), GF - 0.10, GF - 0.02))

# ================================================================================ furniture
def furniture():
    LIB.update(build_components())
    rec = Rec()
    for fl in ('GF', 'L1'):
        rec.items, rec.lines = [], []
        for r in [q for q in M.ROOMS if q['fl'] == fl]: PL.furnish(rec, r)
        for name, p, rot, sx, layer in rec.items:
            if name not in LIB: continue
            place(fl, 'P-FIXT' if name.startswith('P-') else 'A-FURN', name, p, FFL[fl], rot, sx)
        for p0, p1, layer in rec.lines:
            if layer == 'A-FURN':
                put(fl, 'A-FURN', 'Champagne', prism_path([p0, p1], 0.05, lambda x, y: FFL[fl], lambda x, y: FFL[fl] + 0.004))
    for rr, n, off in ((5.0, 10, 18.0), (7.0, 14, 0.0)):
        for i in range(n):
            b = 360 * i / n + off
            place('GF', 'A-FURN', 'F-TABLE4', P(rr, b), GF, math.degrees(math.atan2(d(b)[1], d(b)[0])) - 90)
    code = {'MELAKA': 'MLK', 'PAHANG': 'PHG', 'JOHOR': 'JHR', 'N. SEMBILAN': 'NSN', 'SELANGOR + KL': 'SGR', 'PERAK': 'PRK', 'KEDAH': 'KDH', 'PULAU PINANG': 'PNG'}
    for k, (c_, state, typ) in M.SHOPS.items():
        mat = f'Backwall-{code[state]}'
        if mat not in R.MATS: continue
        b0, b1 = g(k) + deg(0.30, M.R_SHOPSTORE), g(k) + DB - deg(0.30, M.R_SHOPSTORE)
        put('GF', 'A-FURN', mat, prism_path(arc(M.R_SHOPSTORE - 0.09, b0, b1), 0.02, lambda x, y: GF + 0.1, lambda x, y: GF + 3.0))

# ================================================================================ site: the user's site model (contours, lanes, roads)
DOM = box(-60.0, -60.0, 150.0, 120.0)
APRON_POLY = None; HARD = None; PATHS = None; TIMUR = None
def timur_geom():
    """Tangga Timur: straight steps from the apron at the Timur gate down the NE slope to Taman Timur"""
    b = M.bc(2); a = d(b); n = tdir(b); O = P(M.APRON, b); z0 = M.APRON_Z
    for nr in range(4, 60):
        h = None; nf = nr // 2; L = (nr - 1) * 0.30 + 1.8 + 0.30
        zr = ST.ground_z(*(O + a * (L + 0.5)))
        h = (z0 - zr) / nr
        if h <= 0.165: break
    return dict(O=O, a=a, n=n, w=4.0, nr=nr, h=h, nf=nf, L=L, z0=z0, zr=zr)
def rect_poly(O, a, n, w, L):
    return Polygon([O + n * w / 2, O + a * L + n * w / 2, O + a * L - n * w / 2, O - n * w / 2])
def site_zones():
    global APRON_POLY, HARD, PATHS, TIMUR
    TIMUR = timur_geom()
    sel = PL.selatan_poly(); tim = rect_poly(TIMUR['O'], TIMUR['a'], TIMUR['n'], TIMUR['w'], TIMUR['L'])
    fan = PL.fan()
    APRON_POLY = Dif(Dif(Dif(ring(M.R_EDGE, M.APRON), fan), sel.buffer(0.01)), tim.buffer(0.01))
    drive = U([PL.drive_poly(), M.YARD, M.LAYBY])
    HARD = Dif(drive, disc(M.APRON))
    # paths: Utara (apron -> north lane), E2 landing pad, Timur foot (steps -> Jalan Ibrahim footway)
    bu = M.bc(21); pu = Polygon([P(M.APRON - 0.05, bu) + tdir(bu) * 1.8, P(40.0, bu) + tdir(bu) * 1.8, P(40.0, bu) - tdir(bu) * 1.8, P(M.APRON - 0.05, bu) - tdir(bu) * 1.8])
    e2 = M.EXT['E2']; O2, a2, n2 = M.ext_stair_frame(e2); end = O2 + a2 * e2['L']
    pad = Polygon([end - n2 * 1.2 - a2 * 0.2, end - n2 * 1.2 + a2 * 2.0, end + n2 * 1.2 + a2 * 2.0, end + n2 * 1.2 - a2 * 0.2])
    tend = TIMUR['O'] + TIMUR['a'] * TIMUR['L']
    tfoot = LineString([tend, tend + TIMUR['a'] * 4.0, (88.0, 50.0), (99.0, 50.5)]).buffer(1.5, cap_style=2, join_style=1)
    PATHS = Dif(U([pu, pad, tfoot]), U([disc(M.APRON), HARD]))
    return dict(sel=sel, tim=tim, fan=fan, pu=pu, pad=pad, tfoot=tfoot)
def path_z(x, y):
    p = np.array([x, y]); bu = M.bc(21)
    r = M.rad(p)
    if Point(x, y).distance(LineString([P(M.APRON, bu), P(40.0, bu)])) < 2.0:            # Utara: straight grade to the lane
        z1 = ST.ground_z(*P(40.0, bu)); t = np.clip((r - M.APRON) / (40.0 - M.APRON), 0, 1)
        return M.APRON_Z + (z1 - M.APRON_Z) * t
    if r < 32.0: return M.EXT['E2']['z_end'] if M.EXT['E2']['z_end'] else M.APRON_Z       # E2 landing pad
    tend = TIMUR['O'] + TIMUR['a'] * TIMUR['L']                                             # Timur foot path: follow the ground, gently
    return max(TIMUR['zr'] - 0.2 * Point(x, y).distance(Point(tend)) / 10.0, ST.ground_z(x, y) - 0.5) if Point(x, y).distance(Point(tend)) < 6 else ST.ground_z(x, y)
DRIVE_Z = M.APRON_Z - 0.10
def hard_z(x, y):
    if x < 1.4: return ST.ground_z(x, y)
    if x < 6.0:
        t = (x - 1.4) / 4.6; return ST.ground_z(1.4, y) * (1 - t) + DRIVE_Z * t
    return DRIVE_Z
def site_z(x, y):
    return ZFUN(x, y) if ZFUN else ST.ground_z(x, y)
ZFUN = None
USER_SITE = None        # polygon: build only the works inside it (the user's own site_c.dae supplies the rest - merge6.py)
EXTRA_SITE = []         # (layer, material, mesh) added by merge6 (cut faces against the user's terrain)
def site():
    import triangle as TR
    zs = site_zones()
    DOM = shapely.set_precision(USER_SITE, 0.01) if USER_SITE is not None else globals()['DOM']
    terr = U([zs['fan'], zs['sel'], zs['tim']])
    hole = U([disc(M.R_EDGE), terr])
    road = Dif(U(polys(Int(ST.ROADS.buffer(0), DOM))), M.SITE.buffer(-0.3))
    oku = U([pg for k, pg in M.PARK if k == 'OKU']); bays = U([pg for k, pg in M.PARK if k != 'OKU'] + [M.MOTO, M.BIKE])
    zones = []; taken = hole
    for nm, gm, mat in (('apron', APRON_POLY, 'Paving'), ('oku', oku, 'OKU-Blue'), ('bays', bays, 'Paving-Dark'), ('drive', HARD, 'Asphalt'),
                        ('paths', PATHS, 'Paving'), ('road', road, 'Asphalt'), ('grass', DOM, 'Grass')):
        z_ = Dif(U(polys(Int(gm, DOM))), taken); z_ = U(polys(z_)); taken = U([taken, z_]); zones.append((nm, z_, mat))
    zones = [(nm, shapely.set_precision(gm, 0.01), mat) for nm, gm, mat in zones]
    hole = shapely.set_precision(hole, 0.01)
    rings_ = [LineString(r_.coords) for q_ in polys(DOM) for r_ in [q_.exterior, *q_.interiors]]
    for nm, gm, mat in zones + [('hole', Int(hole, DOM), None)]:
        for q in polys(gm):
            rings_.append(LineString(q.exterior.coords)); rings_ += [LineString(h.coords) for h in q.interiors]
    noded = shapely.node(MultiLineString(rings_))
    faces = list(shapely.polygonize(list(noded.geoms)).geoms)
    from shapely import prepared
    preps = [(nm, prepared.prep(gm.buffer(0.005)), mat) for nm, gm, mat in zones]
    hole_p = prepared.prep(hole.buffer(-0.005))
    ap_p = prepared.prep(APRON_POLY.buffer(0.02)); hd_p = prepared.prep(U([HARD, oku, bays]).buffer(0.02)); pa_p = prepared.prep(PATHS.buffer(0.02))
    works = U([APRON_POLY, HARD, oku, bays, PATHS])
    site_in = prepared.prep(M.SITE.buffer(2.0))
    global ZFUN
    def zfun(x, y):
        pt = Point(x, y)
        if ap_p.contains(pt): return M.APRON_Z
        if hd_p.contains(pt): return hard_z(x, y)
        if pa_p.contains(pt): return path_z(x, y)
        zg = ST.ground_z(x, y)
        if not site_in.contains(pt): return zg
        dd = works.distance(pt)
        drop = M.APRON_Z - zg; w = max(2.0, 2.5 * abs(drop))
        if dd >= w: return zg
        t = dd / w; s = t * t * (3 - 2 * t)
        return M.APRON_Z + (zg - M.APRON_Z) * s
    ZFUN = zfun
    vid, VV, FF, ZO = {}, [], [], []
    def vi(p):
        k = (float(p[0]), float(p[1]))
        if k not in vid: vid[k] = len(VV); VV.append(k)
        return vid[k]
    nfail = 0
    near = prepared.prep(disc(70.0))
    for fc in faces:
        if fc.area < 1e-5: continue
        rp = fc.representative_point()
        if hole_p.contains(rp): continue
        mat = next((m_ for nm, pg, m_ in preps if pg.contains(rp)), 'Grass')
        verts, segs, hl = [], [], []
        def add_ring(cs):
            cs = list(cs)[:-1]; i0 = len(verts); verts.extend(cs)
            for i in range(len(cs)): segs.append((i0 + i, i0 + (i + 1) % len(cs)))
        add_ring(fc.exterior.coords)
        for h in fc.interiors:
            add_ring(h.coords); hl.append(Polygon(h).representative_point().coords[0])
        A = dict(vertices=np.array(verts), segments=np.array(segs))
        if hl: A['holes'] = np.array(hl)
        Tq = None
        amax = 5 if near.contains(rp) else 30
        for opt in (f'pq20a{amax}Y', f'pa{amax}Y', 'pY'):
            try: Tq = TR.triangulate(A, opt); break
            except Exception: continue
        if Tq is None or 'triangles' not in Tq: nfail += 1; continue
        ids = [vi(p) for p in Tq['vertices']]
        for t_ in Tq['triangles']:
            FF.append([ids[t_[0]], ids[t_[1]], ids[t_[2]]]); ZO.append(mat)
    V2 = np.array(VV); F2 = np.array(FF); zone_of = np.array(ZO)
    Z = np.array([zfun(x, y) for x, y in V2]); V3 = np.c_[V2, Z]
    lay = {'Grass': 'C-TOPO', 'Asphalt': 'C-ROAD', 'Paving': 'L-SITE', 'Paving-Dark': 'C-PRKG', 'OKU-Blue': 'C-PRKG'}
    for mat in np.unique(zone_of):
        F = F2[zone_of == mat]
        m = trimesh.Trimesh(V3, F, process=False); m.remove_unreferenced_vertices()
        fn = m.face_normals; flip = fn[:, 2] < 0
        if flip.any(): F_ = m.faces.copy(); F_[flip] = F_[flip][:, ::-1]; m = trimesh.Trimesh(m.vertices, F_, process=False)
        put('SITE', lay[mat], mat, m)
    print('  terrain faces', len(faces), 'failed', nfail, '| triangles', len(F2))
    # terraces of Laman Temu, Tangga Selatan, Tangga Timur (solids standing on the ground)
    zmin = min(Z) - 1.0
    edges = M.TERR_R + [80.0]
    for i, (r0, r1) in enumerate(zip(edges[:-1], edges[1:])):
        q = Int(zs['fan'], ring(r0, r1)); z = M.plaza_level((r0 + r1) / 2)
        put('SITE', 'L-SITE', 'Paving' if i % 2 == 0 else 'Plinth', extrude(q, zmin, z))
    S = PL.selatan_geom()
    site_steps(S['O'], S['a'], S['n'], S['w'], S['z0'], S['nr'], S['h'], S['nf'], going=0.30, base=zmin)
    Tm = TIMUR
    site_steps(Tm['O'], Tm['a'], Tm['n'], Tm['w'], Tm['z0'], Tm['nr'], Tm['h'], Tm['nf'], going=0.30, base=zmin)
    # parking lines, road marking on the drive
    for kind, pg in M.PARK:
        cs = np.array(pg.exterior.coords)
        for a_, b_ in zip(cs[:-1], cs[1:]):
            put('SITE', 'C-PRKG', 'Road-Marking', prism_path([a_, b_], 0.10, lambda x, y: zfun(x, y) - 0.02, lambda x, y: zfun(x, y) + 0.006))
    # context buildings (the user's blocks), standing on the ground
    for b in ([] if USER_SITE is not None else ST.BLDGS):
        q = Int(b['poly'], DOM)
        if q.is_empty or q.area < 2: continue
        zb = min(ST.ground_z(*c) for q_ in polys(q) for c in q_.exterior.coords) - 0.2
        put('SITE', 'C-BLDG', 'Context-White', extrude(q, zb, zb + 0.2 + b['h']))
    # trees, cars, people
    for lay_, mat_, m_ in EXTRA_SITE: put('SITE', lay_, mat_, m_)
    for p, nm in ([] if USER_SITE is not None else PL.tree_spots(DOM)):
        place('SITE', 'L-PLNT', 'tree_rain' if nm == 'L-TREE-L' else 'tree_rain2', p, zfun(*p), float(np.random.default_rng(int(abs(p[0] * 7 + p[1] * 13))).uniform(0, 360)))
    for i, (kind, pg) in enumerate(M.PARK[1:4]):
        c = pg.centroid; b = M.brg((c.x, c.y))
        place('SITE', 'Z-VEHC', ['car_white', 'car_grey', 'car_red'][i % 3], (c.x, c.y), zfun(c.x, c.y), 90 - b + 180)
    k = 0
    for r, b, lv in ((4.6, 40, 'GF'), (7.6, 140, 'GF'), (6.2, 250, 'GF'), (10.5, 100, 'GF'), (18.0, 145.2, 'GF'), (23.0, 150, 'GF'),
                     (28.5, 141, 'SITE'), (35.5, 150, 'SITE'), (38.5, 138, 'SITE'), (25.5, 182.7, 'SITE'), (27.6, 242.7, 'SITE'),
                     (10.2, 200, 'L1'), (10.4, 300, 'L1'), (22.9, 120, 'L1'), (22.9, 200, 'L1'), (16.0, 182.7, 'L1'), (10.3, 20, 'L1'), (16.5, 32.7, 'L1')):
        p = P(r, b); z = FFL[lv] if lv != 'SITE' else zfun(*p)
        if lv == 'SITE' and M.rad(p) <= M.R_EDGE: lv = 'GF'
        if PL.fan().contains(Point(p)): z = M.plaza_level(r)
        place(lv, 'Z-PEOP', f'person_{k % 10}', p, z, k * 47); k += 1

# ================================================================================ assemble + write
LAYER_ORDER = ['C-TOPO', 'C-ROAD', 'C-PRKG', 'C-BLDG', 'L-SITE', 'L-WATR', 'S-SLAB', 'S-BEAM', 'S-COLS', 'S-CORE', 'S-TRUS', 'A-FLOR',
               'A-WALL', 'A-GLAZ', 'A-DOOR', 'A-CLNG', 'A-FINS', 'A-STRS', 'A-HRAL', 'A-FURN', 'P-FIXT', 'A-ROOF', 'A-ROOF-GLAZ',
               'L-PLNT', 'Z-VEHC', 'Z-PEOP']
LAYER_NAME = {'C-TOPO': 'GROUND (USER SITE CONTOURS)', 'C-ROAD': 'ROADS + DRIVE', 'C-PRKG': 'PARKING', 'C-BLDG': 'CONTEXT BUILDINGS',
              'L-SITE': 'HARDSCAPE + TERRACES + STEPS', 'L-WATR': 'RAIN VORTEX + POOL', 'S-SLAB': 'SLAB', 'S-BEAM': 'BEAMS',
              'S-COLS': 'COLUMNS DIA 600', 'S-CORE': 'RC CORES + LIFT', 'S-TRUS': 'STEEL (TRUSS + ROOF RAFTERS)', 'A-FLOR': 'FLOOR FINISH',
              'A-WALL': 'WALLS', 'A-GLAZ': 'GLAZING', 'A-DOOR': 'DOORS', 'A-CLNG': 'POD LIDS', 'A-FINS': 'FINS', 'A-STRS': 'STAIRS',
              'A-HRAL': 'BALUSTRADES', 'A-FURN': 'FURNITURE', 'P-FIXT': 'SANITARY + KITCHEN', 'A-ROOF': 'ROOF',
              'A-ROOF-GLAZ': 'ROOF GLAZING + CLERESTORIES', 'L-PLNT': 'TREES', 'Z-VEHC': 'CARS', 'Z-PEOP': 'PEOPLE'}
LEVEL_NAME = {'SITE': 'SITE', 'GF': 'LEVEL GF', 'L1': 'LEVEL L1', 'ROOF': 'LEVEL ROOF'}
EXPLODE = {'SITE': 0.0, 'GF': 0.0, 'L1': 10.0, 'ROOF': 20.0}

def build(with_site=True):
    global TZ
    t0 = time.time()
    M.build(); TZ = tall_zone()
    print('floors'); [floors(fl) for fl in ('GF', 'L1')]
    print('walls'); [walls(fl) for fl in ('GF', 'L1')]; trim_glazing()
    print('columns + stairs'); columns(); core_stairs()
    print('rails + fins + truss + roof'); edge_rails(); fins(); truss(); roof(); vortex()
    print('furniture'); furniture()
    if with_site:
        print('site'); site()
    ext_stair('E1'); ext_stair('E2')
    LIB.update({k: v for k, v in R.library(low=True).items() if k.startswith(('tree', 'car', 'person'))})
    print('built in', round(time.time() - t0, 1), 's')

def tree(offsets=None):
    out = []
    for lv in LEVELS:
        kids = []
        for lay in LAYER_ORDER:
            mm_ = {k: trimesh.util.concatenate([x for x in v if x is not None]) for k, v in MESH[lv].get(lay, {}).items()
                   if any(x is not None for x in v)}
            it = INST[lv].get(lay, [])
            if not mm_ and not it: continue
            kids.append(dict(name=f'{lv} {lay} {LAYER_NAME[lay]}', meshes=mm_, items=it))
        if not kids: continue
        mtx = trimesh.transformations.translation_matrix((0, 0, offsets[lv])) if offsets and offsets.get(lv) else None
        out.append(dict(name=LEVEL_NAME[lv], children=kids, matrix=mtx))
    return out

def stats():
    tri = 0
    for lv in LEVELS:
        n = sum(len(m.faces) for lay in MESH[lv].values() for ms in lay.values() for m in ms if m is not None)
        print(f'  {lv:5} {n:7d} triangles, {sum(len(v) for v in INST[lv].values()):4d} component instances'); tri += n
    print('  total', tri)

ROOT = trimesh.transformations.translation_matrix((ST.OX, ST.OY, 0.0))       # local -> the user's site model coordinates
def write_all():
    import dae4
    stats()
    p = os.path.join(OUT, 'titik-temu-v6.dae')
    print(os.path.basename(p), dae4.export(tree(), LIB, p, 'Titik Temu v6 (metres, Z up, in the coordinates of site_c)', ROOT))
    p2 = os.path.join(OUT, 'titik-temu-v6-exploded.dae')
    print(os.path.basename(p2), dae4.export(tree(EXPLODE), LIB, p2,
          'Titik Temu v6 EXPLODED - move L1 down 10 m and ROOF down 20 m to put it back together', ROOT))
    open(os.path.join(OUT, 'TT6-tags-clean.rb'), 'w').write(RUBY)
    dae4.glb(tree(), LIB, os.path.join(OUT, 'titik-temu-v6.glb'))
    dae4.glb(tree(EXPLODE), LIB, os.path.join(OUT, 'titik-temu-v6-exploded.glb'))

CODES = ['A-ROOF-GLAZ', 'A-ROOF', 'A-WALL', 'A-GLAZ', 'A-DOOR', 'A-CLNG', 'A-FINS', 'A-FLOR', 'A-STRS', 'A-HRAL', 'A-FURN', 'P-FIXT',
         'S-SLAB', 'S-BEAM', 'S-COLS', 'S-CORE', 'S-TRUS', 'C-TOPO', 'C-ROAD', 'C-PRKG', 'C-BLDG', 'L-SITE', 'L-WATR', 'L-PLNT', 'Z-VEHC', 'Z-PEOP']
RUBY = r'''# Titik Temu v6 - run ONCE after File > Import of the .dae
#   Window > Ruby Console, then type:  load "C:/path/to/TT6-tags-clean.rb"   (your own path, forward slashes)
# 1. tags: SITE, LEVEL GF, LEVEL L1, LEVEL ROOF + one tag per layer inside every level (same names as AutoCAD)
# 2. clean-up: erases edges between coplanar faces of the same material, softens + smooths curved surfaces (< 20 deg)
# 3. EXPLODED file: the levels are groups; select LEVEL L1 and Move it straight down 10 m, LEVEL ROOF down 20 m:
#    they sit exactly on the level below.
model = Sketchup.active_model
model.start_operation('Titik Temu v6 tags + clean', true)
TT_CODES = %w[''' + ' '.join(CODES) + r''']
def tt_tag(model, name)
  model.layers[name] || model.layers.add(name)
end
def tt_norm(e)
  nm = e.name.to_s.empty? ? e.definition.name.to_s : e.name.to_s
  nm.sub(/#\d+\z/, '').gsub('_', ' ').sub(/\An\d+ /, '').upcase
end
def tt_walk(model, ents, depth, inlevel = false)
  ents.each do |e|
    next unless e.is_a?(Sketchup::Group) || e.is_a?(Sketchup::ComponentInstance)
    nm = tt_norm(e)
    if inlevel
      flat = nm.gsub(/[ -]/, '')
      code = TT_CODES.find { |c| flat.include?(c.delete('-')) }
      e.layer = tt_tag(model, code) if code
    elsif nm =~ /\A(SITE|LEVEL (GF|L1|ROOF))\z/
      e.layer = tt_tag(model, $1)
      tt_walk(model, e.definition.entities, depth + 1, true)
    elsif depth < 6 && !(nm =~ /\ACOMPONENT/)
      tt_walk(model, e.definition.entities, depth + 1)
    end
  end
end
tt_walk(model, model.entities, 0)
erased = 0; softened = 0
tol = 0.5.mm
model.definitions.each do |defn|
  next if defn.image?
  ents = defn.entities
  kill = []
  ents.grep(Sketchup::Edge).each do |ed|
    fs = ed.faces
    next unless fs.length == 2
    f1, f2 = fs
    next unless f1.material == f2.material
    ang = f1.normal.angle_between(f2.normal)
    if ang < 0.01.degrees && f2.vertices.all? { |v| v.position.distance_to_plane(f1.plane) < tol }
      kill << ed
    elsif ang < 20.degrees
      ed.soft = true; ed.smooth = true; softened += 1
    end
  end
  unless kill.empty?
    ents.erase_entities(kill); erased += kill.length
  end
end
model.commit_operation
puts "Titik Temu v6: tags done, #{erased} coplanar edges erased, #{softened} edges softened"
'''

if __name__ == '__main__':
    build('nosite' not in sys.argv); write_all()

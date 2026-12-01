"""v4 CLEAN SketchUp model (after the 1 Dec 2026 request: "clean the sketch according to the plan, the site ... give me
the file in exploded, explode between ground floor, first floor, second floor and roof, at the interior").

Everything is rebuilt from plan4 (the same data as the AutoCAD set TT4-A-101..104):
  * walls = 2D union of the room edges per floor (as on the plans) -> ONE solid per floor and wall type, door openings
    cut with a real boolean (manifold), tops at the slab soffit / the roof underside; columns stand alone
  * glazing = glass + mullions + head / sill rails, door leaves and transoms in the openings, cut round the columns
  * doors = SketchUp components (one per type + width, like the CAD blocks), furniture + sanitary fittings = components
    placed exactly where the plan blocks are (plans4.furnish), shop feature walls in the state colours
  * floors = 150 RC slab + 50 finish per room (tile / timber / carpet / terrazzo), stair + lift voids cut,
    beams under the slab (ring 300x750, edge 300x900, radial 300x600), columns 400 GF / 350 up
  * cores = curved dog-leg stairs as single stepped solids + half landings + balustrades, lift car
  * roof = the three tiers as continuous shells (no seams), glazed gate slots, clerestories, fins, mast
  * site = ONE constrained triangulation (grass / asphalt / paving / bays are faces of the same ground, no drapes),
    Laman Temu terraces, 1:15 ramp with landings + balustrades, E1 / E2 stairs, trees, cars, people
Coordinates: site metres, Z up, origin SW site corner (same as the DXFs / 1000).
Top groups: SITE, LEVEL GF, LEVEL L1, LEVEL L2, LEVEL ROOF; inside each, one group per layer name (A-WALL, A-GLAZ ...).
python3 v4/model4c.py  ->  v4/out/model/clean/titik-temu-v4.dae + titik-temu-v4-exploded.dae + TT-tags-clean.rb"""
import os, sys, math, json, time
import numpy as np, trimesh
import shapely
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, MultiLineString, box
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path[1:1] = [os.path.join(HERE, '..', 'v3'), os.path.join(HERE, '..', 'v2')]
import plan4 as M
import plans4 as PL
import terrain4 as T
import rings as RG
import scheme as SC
from plan4 import P, d, tdir, g, C, RING, FFL, DB
import render_model as R
OUT = os.path.join(HERE, 'out', 'model', 'clean'); os.makedirs(OUT, exist_ok=True)

# ================================================================================ materials added for the clean model
def _mat(name, color, alpha=1.0):
    if name not in R.MATS: R.MATS[name] = R.MATL(color, alpha=alpha)
for nm, col in (('Tile', '#DADDDC'), ('Tile-Wet', '#C9D3D6'), ('Carpet-Prayer', '#5E7F78'), ('Steel-Grey', '#8D9297'),
                ('Porcelain', '#F6F6F3'), ('Partition', '#C3CBCF'), ('OKU-Blue', '#2F6DB5'), ('Cardboard', '#B48C5C'),
                ('Mullion', '#3B3430'), ('Deck-Timber', '#8A6240'), ('Rubber-Mat', '#E0A33A'), ('Lift-Steel', '#B7BCC1'),
                ('Kerb-Grey', '#B5B1A8'), ('Earth', '#8C7A5E')):
    _mat(nm, col)

GS = 0.0005                                          # grid snap for all 2D booleans (0.5 mm)
def U(gs):
    gs = [x for x in gs if x is not None and not x.is_empty]
    return shapely.union_all(gs, grid_size=GS) if gs else Polygon()
def Dif(a, b): return shapely.difference(a, b, grid_size=GS)
def Int(a, b): return shapely.intersection(a, b, grid_size=GS)
def polys(gm):
    if gm is None or gm.is_empty: return []
    if gm.geom_type == 'Polygon': return [gm]
    return [q for q in getattr(gm, 'geoms', []) if q.geom_type == 'Polygon' or q.geom_type == 'MultiPolygon' and False]
def deg(x, r): return math.degrees(x / r)

# ================================================================================ polar sampling (one 1.5 deg grid for everything)
STEP = 1.5
def bseq(b0, b1, step=STEP):
    """bearings b0 -> b1 (either direction) incl. every multiple of `step` from grid line 1 in between"""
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
FULL = [g(0) + k * STEP for k in range(int(360 / STEP))]
def disc(r): return shapely.set_precision(Polygon([tuple(P(r, b)) for b in FULL]), GS)
def ring(r0, r1):
    if r0 <= 0: return disc(r1)
    return shapely.set_precision(Polygon([tuple(P(r1, b)) for b in FULL], [[tuple(P(r0, b)) for b in FULL[::-1]]]), GS)
def radrect(b, r0, r1, w):
    a, n = d(b), tdir(b)
    return Polygon([P(r0, b) + n * w / 2, P(r1, b) + n * w / 2, P(r1, b) - n * w / 2, P(r0, b) - n * w / 2])

# ================================================================================ mesh helpers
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
def cyl(x, y, r, z0, z1, n=24):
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

# ================================================================================ model tree
LEVELS = ['SITE', 'GF', 'L1', 'L2', 'ROOF']
MESH = {lv: {} for lv in LEVELS}                    # level -> layer -> material -> [meshes]
INST = {lv: {} for lv in LEVELS}                    # level -> layer -> [(component, 4x4)]
LIB = {}                                            # component name -> [(mesh, material)]
def put(lv, layer, mat, mesh):
    if mesh is None or not len(mesh.faces): return
    MESH[lv].setdefault(layer, {}).setdefault(mat, []).append(mesh)
def place(lv, layer, comp, p, z, rot_deg=0.0, sx=1.0):
    T_ = trimesh.transformations.rotation_matrix(math.radians(rot_deg), (0, 0, 1))
    S_ = np.diag([sx, 1.0, 1.0, 1.0]); Tm = T_ @ S_; Tm[:3, 3] = [p[0], p[1], z]
    INST[lv].setdefault(layer, []).append((comp, Tm))

# ================================================================================ levels + roof functions
GF, L1, L2 = FFL['GF'], FFL['L1'], FFL['L2']
FIN = 0.05                                           # floor finish (tile / terrazzo + bed) on every floor
SLAB = M.SLAB                                        # 150 RC
def soffit(fl): return FFL[fl] - FIN - SLAB          # underside of the slab of that floor
def roof_under(x, y): return float(RG.roof_under_at((x, y))) + M.DZ
L2REG = sec(g(13), g(7) + 360, M.R_ARC0, M.R_IR1)   # the L2 crescent
L2REG_B = L2REG.buffer(0.3)
L2REG_W = L2REG.buffer(0.12, join_style=2)                 # walls carried by the L2 slab edge
def under_l2(x, y): return L2REG_B.contains(Point(x, y)) and M.rad((x, y)) <= M.R_IR1 + 0.35
def wall_top(fl):
    if fl == 'GF': return lambda x, y: soffit('L1')
    if fl == 'L1': return lambda x, y: soffit('L2') if (L2REG_W.buffer(0.01).contains(Point(x, y)) and M.rad((x, y)) <= M.R_IR1 + 0.2) else roof_under(x, y)
    return roof_under

# ================================================================================ plan geometry rebuilt on the 1.5 deg grid
def room_poly(r):
    if r['key'] == 'L12':
        tri = Polygon([tuple(C), tuple(P(RING['F'] + 0.0, g(9))), tuple(P(RING['F'], g(11)))])
        return U([sec(g(8), g(9), M.R_OR0, M.R_OR1), Int(sec(g(9), g(11), M.R_OR0, M.R_OR1 + 0.6), tri)])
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
    return U([Point(x, y).buffer(dia / 2, 24) for rk, b, x, y, dia in M.columns(fl)])

def core_voids():
    """stair + lift/riser voids through the L1 and L2 slabs"""
    vs = []
    for c in M.CORE.values():
        s = c['s']; st0, st1 = c['stair_b']; run = c['runs'][0]
        bf0 = st0 + s * deg(run['land'], c['wA'])
        vs.append(sec(bf0, st1, c['ri'], c['ro']))
        bl = c['b0'] if s == 1 else c['b1']
        vs.append(sec(bl + s * deg(0.10, c['ri']), c['b_sep'] - s * deg(0.10, c['ri']), c['ri'], c['ro']))
    return U(vs)

def walkways():
    return U([radrect(M.bc(k), M.R_IR1 - 0.05, M.R_OR0 + 0.05, M.WALK_W) for k in M.GATES.values()])
def e2_link():
    e2 = M.EXT['E2']; O, a, n = M.ext_stair_frame(e2)
    return Polygon([O - n * (e2['w'] / 2), O - n * (e2['w'] / 2) + a * 1.8, P(M.R_OR1 - 0.05, M.brg(O + a * 1.8)), P(M.R_OR1 - 0.05, M.brg(O))])
def slab_region(fl):
    if fl == 'GF': return Dif(disc(M.R_OR1), disc(M.R_POOL + 0.25))
    if fl == 'L1':
        reg = U([ring(M.R_ARC0, M.R_IR1), ring(M.R_BG0, M.R_BG1), ring(M.R_OR0, M.R_OR1), sec(g(9), g(11), M.R_OR0, M.R_DECK),
                 walkways(), e2_link()])
    else:
        reg = L2REG
    return Dif(reg, core_voids())

# ================================================================================ floors: slab + finishes + beams
FINISH = dict(shop='Terrazzo-Light', store='Concrete', handwash='Tile-Wet', janitor='Tile-Wet', plant='Concrete',
              wc_m='Tile-Wet', wc_f='Tile-Wet', staff_m='Tile-Wet', staff_f='Tile-Wet', wc_oku='Tile-Wet', parents='Tile',
              servery='Terrazzo-Light', kitchen='Tile', dining='Timber-Light', security='Tile', firstaid='Tile',
              freezer='Concrete', loading='Concrete', gallery='Timber-Light', office='Timber-Light', manager='Timber-Light',
              meeting='Timber-Light', reception='Timber-Light', pantry='Tile', rest='Timber-Light', hall='Timber',
              balcony='Deck-Timber', terrace='Deck-Timber', reading='Deck-Timber', family='Timber-Light',
              wudhu_m='Tile-Wet', wudhu_f='Tile-Wet', surau='Carpet-Prayer')
def floors(fl):
    reg = slab_region(fl)
    z = FFL[fl]
    if fl == 'GF':
        put('GF', 'S-SLAB', 'Concrete', extrude(reg, 2.95, z - FIN))                    # 150 slab on hardcore down to the plateau
        # pool: basin wall + water + floor
        put('GF', 'L-WATR', 'Concrete', extrude(ring(M.R_POOL, M.R_POOL + 0.25), 2.55, z + 0.05))
        put('GF', 'L-WATR', 'Concrete', extrude(disc(M.R_POOL), 2.55, 2.70))
        put('GF', 'L-WATR', 'Water', extrude(disc(M.R_POOL), 2.70, z - 0.10))
    else:
        put(fl, 'S-SLAB', 'Concrete', extrude(reg, soffit(fl), z - FIN))
    # finishes: rooms, cores, then everything else
    rooms = [r for r in M.ROOMS if r['fl'] == fl]
    used = []
    for r in rooms:
        q = Int(room_poly(r), reg); used.append(room_poly(r))
        put(fl, 'A-FLOR', FINISH.get(r['kind'], 'Terrazzo-Light'), extrude(q, z - FIN, z))
    for c in M.CORE.values():
        q = Int(sec(c['b0'], c['b1'], M.R_GAL, M.R_IR1), reg); used.append(sec(c['b0'], c['b1'], M.R_GAL, M.R_IR1))
        put(fl, 'A-FLOR', 'Terrazzo', extrude(q, z - FIN, z))
    rest = Dif(reg, U(used))
    if fl == 'GF':
        inner = Int(rest, disc(M.R_SHOP)); outer = Dif(rest, disc(M.R_SHOP))
        put(fl, 'A-FLOR', 'Terrazzo', extrude(inner, z - FIN, z))
        put(fl, 'A-FLOR', 'Paving', extrude(outer, z - FIN, z))
    elif fl == 'L1':
        deck = Dif(sec(g(9), g(11), M.R_OR0, M.R_DECK), room_poly([r for r in rooms if r['key'] == 'L12'][0]))
        put(fl, 'A-FLOR', 'Deck-Timber', extrude(Int(rest, deck), z - FIN, z))
        put(fl, 'A-FLOR', 'Terrazzo-Light', extrude(Dif(rest, deck), z - FIN, z))
    else:
        put(fl, 'A-FLOR', 'Terrazzo-Light', extrude(rest, z - FIN, z))
    if fl == 'GF': return
    # beams under the slab: ring 300x750 (edge F 300x900), radial 300x600; none where the trusses are
    top = soffit(fl); base = z - FIN
    plaza_cut = sec(g(9) + 0.5, g(11) - 0.5, 20.0, 40.0)
    for rk, rr in RING.items():
        if fl == 'L2' and rk not in 'ABC': continue
        dep = M.BEAM_EDGE if rk == 'F' else M.BEAM_RING
        rb = ring(rr - 0.30, rr) if rk in 'CF' else (ring(rr, rr + 0.30) if rk == 'A' else ring(rr - 0.15, rr + 0.15))
        q = Int(rb, reg)
        if rk in 'EF': q = Dif(q, plaza_cut)
        put(fl, 'S-BEAM', 'Concrete', extrude(q, base - dep, top))
    for b in M.GRIDS:
        r1 = RING['C'] if (fl == 'L1' and any(abs(((b - bt) + 180) % 360 - 180) < 1e-6 for bt in M.RADIAL_TRUSSES)) else M.R_OR1
        q = Int(radrect(b, M.R_ARC0, r1, 0.30), reg)
        put(fl, 'S-BEAM', 'Concrete', extrude(q, base - M.BEAM_R, top))

# ================================================================================ walls, glazing, doors
def walls(fl):
    ws = PL.floor_walls(fl); ops = openings(fl); z0 = FFL[fl]; ftop = wall_top(fl)
    cols = cols2d(fl)
    for t, layer, mat in (('EXT', 'A-WALL', 'GRC-White'), ('INT', 'A-WALL', 'Plaster-White'), ('RC', 'S-CORE', 'Concrete')):
        u = U([wall2d(k, dd, t) for tt, k, dd in ws if tt == t])
        if u.is_empty: continue
        if t != 'RC': u = Dif(u, cols)
        parts = [(u, ftop)] if fl != 'L1' else [(Int(u, L2REG_W), lambda x, y: soffit('L2')), (Dif(u, L2REG_W), roof_under)]
        for part, ft in parts:
            for q in polys(part):
                if q.area < 0.005: continue
                m = extrude_top(q, z0, ft)
                if m is None: continue
                qb = q.buffer(0.05)
                cut = [door_box(o, z0) for o in ops if qb.contains(Point(o['p']))]
                if cut: m = boolean('difference', [m] + cut)
                put(fl, layer, mat, m)
    # glazing walls
    gl = [(k, dd) for tt, k, dd in ws if tt == 'GL']
    gl_lines = [LineString(wall_line(k, dd)) for k, dd in gl]
    for k, dd in gl: glazing_run(fl, wall_line(k, dd), ops, z0, ftop)
    # railings from the room edges (balconies, terraces, reading terraces)
    for k, dd in [(k, dd) for tt, k, dd in ws if tt == 'RAIL']:
        pts = wall_line(k, dd)
        put(fl, 'A-HRAL', 'Glass-Balustrade', prism_path(pts, 0.02, lambda x, y: z0, lambda x, y: z0 + 1.1))
        put(fl, 'A-HRAL', 'Stainless', prism_path(pts, 0.05, lambda x, y: z0 + 1.08, lambda x, y: z0 + 1.13))
    # door leaves (components)
    for o in ops:
        if o['kind'] == 'OP': continue
        on_gl = any(ln.distance(Point(o['p'])) < 0.06 for ln in gl_lines)
        actual = 'GL' if on_gl else ('RC' if o['room'] == 'core' else 'SOLID')
        comp = door_component(o['kind'], o['w'], actual)
        rot = math.degrees(math.atan2(o['t'][1], o['t'][0]))
        nloc = np.array([-o['t'][1], o['t'][0]])
        if np.dot(nloc, o['n']) < 0: rot += 180          # local +y = into the room (swing side)
        place(fl, 'A-DOOR', comp, o['p'], z0, rot)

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

# ================================================================================ columns, stairs, lift
def columns():
    for fl in ('GF', 'L1', 'L2'):
        z0 = FFL[fl]
        for rk, b, x, y, dia in M.columns(fl):
            if fl == 'GF':
                if rk == 'F' and (abs(b - g(9) % 360) < 1e-6 or abs(b - g(11) % 360) < 1e-6): zt = soffit('L1')     # carry the truss ends
                else: zt = FFL['L1'] - FIN - (M.BEAM_EDGE if rk == 'F' else M.BEAM_RING)
            elif fl == 'L1':
                zt = (FFL['L2'] - FIN - M.BEAM_RING) if (rk in 'ABC' and under_l2(x, y)) else roof_under(x, y)
            else:
                if not under_l2(x, y): continue
                zt = roof_under(x, y)
            put(fl, 'S-COLS', 'Concrete', cyl(x, y, dia / 2, z0, zt))

def core_stairs():
    """per core and run: flight A (inner band) up to the half landing at the far end, flight B (outer band) back to the floor above.
    The run GF->L1 belongs to LEVEL GF, L1->L2 to LEVEL L1 (exploded with its floor)."""
    for c in M.CORE.values():
        s = c['s']; st0, st1 = c['stair_b']; wl = c['wA']
        for run in c['runs']:
            lv = run['f0']; z0 = FFL[run['f0']]; h = run['h']
            b0 = st0 + s * deg(run['land'], wl); b1 = st1 - s * deg(run['land'], wl)
            bs = [b0 + (b1 - b0) * i / (run['nA'] - 1) for i in range(run['nA'])]
            waist = 0.18
            blocks = []
            for i in range(run['nA'] - 1):
                zt = z0 + (i + 1) * h
                blocks.append(extrude(sec(bs[i], bs[i + 1], c['rA'][0], c['rA'][1]), zt - h - waist, zt))
            zh = z0 + run['nA'] * h
            blocks.append(extrude(sec(b1, st1, c['rA'][0], c['rB'][1]), zh - 0.22, zh))               # half landing
            fa = boolean('union', blocks)
            put(lv, 'A-STRS', 'Terrazzo-Light', fa)
            blocks = []
            rb = bs[::-1]
            for i in range(run['nB'] - 1):
                zt = zh + (i + 1) * h
                blocks.append(extrude(sec(rb[i], rb[i + 1], c['rB'][0], c['rB'][1]), zt - h - waist, zt))
            put(lv, 'A-STRS', 'Terrazzo-Light', boolean('union', blocks))
            # balustrades on the well (steel panel + handrail), following the pitch line
            for (r_, bb, zs, ze) in ((c['rA'][1] - 0.03, (bs[0], bs[-1]), z0 + h, zh), (c['rB'][0] + 0.03, (bs[-1], bs[0]), zh + h, z0 + run['n'] * h - h)):
                seq = bseq(bb[0], bb[1]); pts = [P(r_, b) for b in seq]
                fr = [(b - bb[0]) / (bb[1] - bb[0]) for b in seq]
                zp = np.array([zs + (ze - zs) * f for f in fr])
                put(lv, 'A-HRAL', 'Steel-Dark', prism_path(pts, 0.03, zp - 0.25, zp + 0.90))
                put(lv, 'A-HRAL', 'Stainless', prism_path(pts, 0.06, zp + 0.88, zp + 0.95))
            # top floor: guard across the inner band where flight A of the last run sits below the floor landing
            if run['f1'] == 'L2':
                pa, pb = P(c['rA'][0], bs[0]), P(c['rB'][0], bs[0])
                put('L2', 'A-HRAL', 'Steel-Dark', prism_path([pa, pb], 0.03, lambda x, y: L2, lambda x, y: L2 + 1.0))
                put('L2', 'A-HRAL', 'Stainless', prism_path([pa, pb], 0.06, lambda x, y: L2 + 0.98, lambda x, y: L2 + 1.05))
        # lift car at GF (doors open on the walk at every floor)
        lb0, lb1 = sorted(c['lift']); lr0, lr1 = c['lift_r']
        put('GF', 'S-CORE', 'Lift-Steel', extrude(sec(lb0 + deg(0.15, lr0), lb1 - deg(0.15, lr0), lr0 + 0.12, lr1 - 0.15), GF, GF + 2.5))

def ext_stair(key):
    """E1 (deck -> Laman Temu T3) and E2 (fin walk -> plateau): stepped solids, landings, steel stringers, glass balustrades,
    a steel column under each mid landing. Both stand on the ground -> LEVEL GF."""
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
    zend = z
    # pitch line for stringers + balustrades
    us = np.array([p[0] for p in prof]); zs = np.array([p[1] for p in prof])
    for sg in (-1, 1):
        pts = [O + a * uu + n * sg * (w / 2 + 0.03) for uu in us]
        put('GF', 'A-STRS', 'Steel-Dark', prism_path(pts, 0.03, zs - 0.40, zs + 0.05))
        put('GF', 'A-HRAL', 'Glass-Balustrade', prism_path([O + a * uu + n * sg * (w / 2 + 0.06) for uu in us], 0.02, zs + 0.05, zs + 1.05))
        put('GF', 'A-HRAL', 'Stainless', prism_path([O + a * uu + n * sg * (w / 2 + 0.06) for uu in us], 0.05, zs + 1.03, zs + 1.08))
    for u0, u1, zl in lands:
        if zl > s_['z0'] - 0.01: continue
        p = O + a * (u0 + u1) / 2; zg = ground_z(*p)
        put('GF', 'S-COLS', 'Steel-Dark', cyl(p[0], p[1], 0.15, zg - 0.3, zl - 0.25, 16))
    return zend

# ================================================================================ L1 extras: bridge rails, fins, truss, deck, gaps
def l1_extras():
    walk = walkways()
    z = L1
    def rail(pts, lv='L1', zz=None):
        zz = z if zz is None else zz
        put(lv, 'A-HRAL', 'Glass-Balustrade', prism_path(pts, 0.02, lambda x, y: zz, lambda x, y: zz + 1.1))
        put(lv, 'A-HRAL', 'Stainless', prism_path(pts, 0.05, lambda x, y: zz + 1.08, lambda x, y: zz + 1.13))
    def arc_rail(rr, b0, b1, cut=None, lv='L1', zz=None):
        ln = LineString(arc(rr, b0, b1))
        if cut is not None: ln = ln.difference(cut)
        for sg in ([ln] if ln.geom_type == 'LineString' else list(getattr(ln, 'geoms', []))):
            if sg.length > 0.1: rail([np.array(c_) for c_ in sg.coords], lv, zz)
    # court edge (walk) L1 full ring; L2 on the crescent
    arc_rail(M.R_ARC0 + 0.05, 0, 360)
    arc_rail(M.R_ARC0 + 0.05, g(13), g(7) + 360, lv='L2', zz=L2)
    # bridge edges, inner ring edge + outer ring edge at the gate landings (outside the walkways)
    arc_rail(M.R_BG0 + 0.05, 0, 360, walk.buffer(0.02)); arc_rail(M.R_BG1 - 0.05, 0, 360, walk.buffer(0.02))
    for k in M.GATES.values():
        arc_rail(M.R_IR1 - 0.05, g(k), g(k) + DB, walk.buffer(0.02))
        arc_rail(M.R_OR0 + 0.05, g(k), g(k) + DB, walk.buffer(0.02))
        b = M.bc(k); nn = tdir(b)
        for sg in (-1, 1):
            for (a0, a1) in ((M.R_IR1, M.R_BG0), (M.R_BG1, M.R_OR0)):
                rail([P(a0, b) + nn * sg * (M.WALK_W / 2 - 0.05), P(a1, b) + nn * sg * (M.WALK_W / 2 - 0.05)])
    # fin-walk balustrade behind the fins (all round except the hall facade and the E2 link)
    e2 = M.EXT['E2']; O2, a2, n2 = M.ext_stair_frame(e2)
    e2cut = Polygon([P(M.R_OR1 - 0.6, M.brg(O2) - 0.3), P(M.R_OR1 + 0.6, M.brg(O2) - 0.3), P(M.R_OR1 + 0.6, M.brg(O2 + a2 * 1.8) + 0.3), P(M.R_OR1 - 0.6, M.brg(O2 + a2 * 1.8) + 0.3)])
    arc_rail(M.R_OR1 - 0.15, g(11), g(9) + 360, e2cut)
    # Anjung Temu deck edge (gap for E1) + its two sides
    gap = deg(M.EXT['E1']['w'] / 2 + 0.05, M.R_DECK)
    arc_rail(M.R_DECK - 0.05, g(9), g(10) - gap); arc_rail(M.R_DECK - 0.05, g(10) + gap, g(11))
    for b, sg in ((g(9), 1), (g(11), -1)):
        rail([P(M.R_OR1, b) + tdir(b) * sg * 0.05, P(M.R_DECK - 0.05, b) + tdir(b) * sg * 0.05])
    # fins on ring F (bronze), open at the gates, the hall facade and E2
    skip = U([sec(g(k), g(k) + DB, 20, 30) for k in M.GATES.values()] + [sec(g(9), g(11), 20, 30), e2cut.buffer(0.3)])
    for i in range(240):
        b = i * 1.5 + 0.75
        if skip.contains(Point(P(M.R_OR1, b))): continue
        fin = Polygon([P(M.R_OR1 - 0.05, b) + tdir(b) * 0.04, P(M.R_OR1 + 0.55, b) + tdir(b) * 0.04, P(M.R_OR1 + 0.55, b) - tdir(b) * 0.04, P(M.R_OR1 - 0.05, b) - tdir(b) * 0.04])
        put('L1', 'A-FINS', 'Fin-Bronze', extrude_top(fin, FFL['L1'] - FIN - M.BEAM_EDGE, lambda x, y: float(RG.out_under((x, y))) + M.DZ))
    # the medium span: facade Pratt truss 13.7 m (glass inside it) + 3 radial cantilever trusses (bronze)
    p0, p1 = M.TRUSS['p0'], M.TRUSS['p1']; D_ = M.TRUSS['depth']; n = M.TRUSS['panels']
    zb, zt = L1 + 0.125, L1 + D_ - 0.125
    pts = [p0 + (p1 - p0) * i / n for i in range(n + 1)]
    tm = [bar((*p0, zb), (*p1, zb), 0.25), bar((*p0, zt), (*p1, zt), 0.25)]
    tm += [bar((*p, zb), (*p, zt), 0.15) for p in pts]
    for i in range(n):
        a_, b_ = pts[i], pts[i + 1]
        tm.append(bar((*a_, zt), (*b_, zb), 0.15) if i < n / 2 else bar((*a_, zb), (*b_, zt), 0.15))
    for m in tm: put('L1', 'S-TRUS', 'Bronze-Anodised', m)
    for b in M.RADIAL_TRUSSES:
        r0, r1 = M.RT['r0'], M.RT['r1']; ztp = soffit('L1')
        def zbot(r): return ztp - (M.RT['d_root'] + (M.RT['d_tip'] - M.RT['d_root']) * (r - r0) / (r1 - r0))
        put('L1', 'S-TRUS', 'Bronze-Anodised', bar((*P(r0, b), ztp - 0.1), (*P(r1, b), ztp - 0.1), 0.2))
        put('L1', 'S-TRUS', 'Bronze-Anodised', bar((*P(r0, b), zbot(r0) + 0.1), (*P(r1, b), zbot(r1) + 0.1), 0.2))
        for i in range(13):
            r = r0 + (r1 - r0) * i / 12
            put('L1', 'S-TRUS', 'Bronze-Anodised', bar((*P(r, b), ztp - 0.1), (*P(r, b), zbot(r) + 0.1), 0.12))
            if i < 12:
                ra = r0 + (r1 - r0) * (i + 1) / 12
                put('L1', 'S-TRUS', 'Bronze-Anodised', bar((*P(r, b), zbot(r) + 0.1), (*P(ra, b), ztp - 0.1), 0.12))

def gf_rooflights():
    """opal rooflights over the GF rooms in the two gaps (carried by the GF), open over the gates + Laman Temu"""
    openb = U([sec(g(k), g(k) + DB, 14, 23) for k in list(M.GATES.values()) + list(M.PLAZA)])
    z = soffit('L1') + 0.02
    for r0, r1 in ((M.R_IR1, M.R_BG0), (M.R_BG1, M.R_OR0)):
        gap = Dif(Dif(ring(r0 + 0.02, r1 - 0.02), walkways().buffer(0.03)), openb)
        put('GF', 'A-RFLT', 'Glass-Opal', extrude(gap, z, z + 0.03))
        for b in [g(0) + k * 5.0 for k in range(72)]:
            q = Int(radrect(b, r0, r1, 0.06), gap)
            put('GF', 'A-RFLT', 'Mullion', extrude(q, z - 0.08, z + 0.05))
        for rr in (r0 + 0.04, r1 - 0.04):
            put('GF', 'A-RFLT', 'Mullion', extrude(Int(ring(rr - 0.04, rr + 0.04), gap.buffer(0.05)), z - 0.08, z + 0.05))

# ================================================================================ roof
def roof():
    DZ = M.DZ
    def f(fn): return lambda x, y: float(fn((x, y))) + DZ
    put('ROOF', 'A-ROOF', 'Roof-Panel', heightfield(RG.OUT_FP, f(RG.out_top), RG.ROOF_T, maxarea=1.5))
    put('ROOF', 'A-ROOF', 'Roof-Panel', heightfield(RG.MID_FP, f(RG.mid_top), RG.MID_T, maxarea=1.5))
    put('ROOF', 'A-ROOF', 'Roof-Panel', heightfield(RG.FUN_FP, f(RG.fun_top), RG.FUN_T, maxarea=0.8))
    # glazed gate slots (the roof void strips over the gates)
    for fp, fn in ((Int(ring(*M.T_OUT), SC.RF_VOID), RG.out_top), (Int(ring(*M.T_MID), SC.RF_VOID), RG.mid_top)):
        q = fp.buffer(-0.01)
        put('ROOF', 'A-ROOF-GLAZ', 'Glass-Opal', heightfield(q, lambda x, y, fn=fn: float(fn((x, y))) + DZ - 0.10, 0.04, maxarea=1.0))
    # clerestories where the tiers overlap: outer top -> middle underside (R20.9), middle top -> funnel underside (R16.25)
    for rr, lo, hi in ((20.9, RG.out_top, RG.mid_under), (16.25, RG.mid_top, RG.fun_under)):
        ln = LineString(arc(rr, 0, 360))
        for sg in [ln]:
            pts = [np.array(c_) for c_ in sg.coords]
            zb = np.array([float(lo(p)) + DZ for p in pts]); zt = np.array([float(hi(p)) + DZ for p in pts])
            zt = np.maximum(zt, zb + 0.05)
            put('ROOF', 'A-ROOF-GLAZ', 'Glass', prism_path(pts, 0.03, zb, zt))
            for i in range(0, len(pts), 4):
                put('ROOF', 'A-ROOF-GLAZ', 'Mullion', prism_path([pts[i] - tdir(M.brg(pts[i])) * 0.03, pts[i] + tdir(M.brg(pts[i])) * 0.03], 0.10, zb[[i, i]], zt[[i, i]]))

# ================================================================================ furniture (from the plan blocks) + components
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

def furniture():
    LIB.update(build_components())
    rec = Rec()
    for fl in ('GF', 'L1', 'L2'):
        rec.items, rec.lines = [], []
        for r in [q for q in M.ROOMS if q['fl'] == fl]: PL.furnish(rec, r)
        for name, p, rot, sx, layer in rec.items:
            if name not in LIB: continue
            lay = 'P-FIXT' if name.startswith('P-') else 'A-FURN'
            place(fl, lay, name, p, FFL[fl], rot, sx)
        for p0, p1, layer in rec.lines:                                   # prayer rows (saf) on the carpet
            if layer == 'A-FURN':
                put(fl, 'A-FURN', 'Champagne', prism_path([p0, p1], 0.05, lambda x, y: FFL[fl], lambda x, y: FFL[fl] + 0.004))
    # Talam court tables
    for rr, n in ((4.6, 8), (7.1, 17)):
        for i in range(n):
            b = 360 * i / n + (11.25 if n == 8 else 0)
            place('GF', 'A-FURN', 'F-TABLE4', P(rr, b), GF, math.degrees(math.atan2(d(b)[1], d(b)[0])) - 90)
    # shop feature back walls in the state colours (interior study: one kit + one unique layer per shop)
    code = {'MELAKA': 'MLK', 'PAHANG': 'PHG', 'JOHOR': 'JHR', 'N. SEMBILAN': 'NSN', 'SELANGOR + KL': 'SGR', 'PERAK': 'PRK', 'KEDAH': 'KDH', 'PULAU PINANG': 'PNG'}
    for k, (c_, state, typ) in M.SHOPS.items():
        mat = f'Backwall-{code[state]}'
        if mat not in R.MATS: continue
        b0, b1 = g(k) + deg(0.30, M.R_SHOPSTORE), g(k) + DB - deg(0.30, M.R_SHOPSTORE)
        put('GF', 'A-FURN', mat, prism_path(arc(M.R_SHOPSTORE - 0.09, b0, b1), 0.02, lambda x, y: GF + 0.1, lambda x, y: GF + 3.0))
    # mast (from the rain pool up through the oculus)
    put('GF', 'A-MAST', 'Mast', cyl(*C, 0.15, 2.7, M.MAST_TOP, 16))

# ================================================================================ site
def ground_z(x, y):
    xs, ys, Z = T.dem()
    fx = (x - T.X0) / T.D; fy = (y - T.Y0) / T.D
    i0 = int(np.clip(math.floor(fy), 0, len(ys) - 2)); j0 = int(np.clip(math.floor(fx), 0, len(xs) - 2))
    ty, tx = np.clip(fy - i0, 0, 1), np.clip(fx - j0, 0, 1)
    z = (Z[i0, j0] * (1 - tx) * (1 - ty) + Z[i0, j0 + 1] * tx * (1 - ty) + Z[i0 + 1, j0] * (1 - tx) * ty + Z[i0 + 1, j0 + 1] * tx * ty)
    return float(z)

def ramp_parts():
    R_ = M.RAMP; a = d(R_['b']); n = tdir(R_['b']); O = P(R_['r0'], R_['b'])
    run, land, w, sl = R_['run'], R_['land'], R_['w'], R_['slope']; legL = 2 * run + land; gap = 0.25
    drop = 2 * run * sl
    def zleg(i, t):                       # t along +a from the inner end
        zt = 3.30 - i * drop
        u = t if i % 2 == 0 else legL - t   # distance walked along this leg
        dz = min(u, run) * sl + max(0.0, u - run - land) * sl
        return zt - dz
    def quad(i, t0, t1, wext=0.0):
        o = O - n * (i * (w + gap))
        return Polygon([o + a * t0 + n * (w / 2 + wext), o + a * t1 + n * (w / 2 + wext), o + a * t1 - n * (w / 2 + wext), o + a * t0 - n * (w / 2 + wext)])
    return dict(a=a, n=n, O=O, legL=legL, w=w, gap=gap, zleg=zleg, quad=quad, legs=R_['legs'], drop=drop)
RP = ramp_parts()
def ramp_footprint():
    a, n, O, legL, w, gap = RP['a'], RP['n'], RP['O'], RP['legL'], RP['w'], RP['gap']
    W_ = RP['legs'] * w + (RP['legs'] - 1) * gap
    c0 = O + n * (w / 2); c1 = c0 - n * W_
    return Polygon([c0 - a * 1.6, c0 + a * (legL + 1.6), c1 + a * (legL + 1.6), c1 - a * 1.6]).buffer(0.25, join_style=2)

def ramp():
    a, n, O, legL, w, gap, zleg, quad = (RP[k] for k in ('a', 'n', 'O', 'legL', 'w', 'gap', 'zleg', 'quad'))
    run, land = M.RAMP['run'], M.RAMP['land']
    base = -1.5
    for i in range(RP['legs']):
        for t0, t1 in ((0, run), (run, run + land), (run + land, legL)):
            q = quad(i, t0, t1)
            m = extrude(q, base, 10.0); v = m.vertices.copy(); top = v[:, 2] > 9.0
            tt = np.dot(v[top, :2] - O, a); v[top, 2] = [zleg(i, t) for t in tt]; m.vertices = v
            put('SITE', 'L-SITE', 'Paving', m)
        # balustrades both sides of the leg
        for sg in (-1, 1):
            o = O - n * (i * (w + gap)) + n * sg * (w / 2 - 0.03)
            ts = [0, run, run + land, legL]
            pts = [o + a * t for t in ts]; zz = np.array([zleg(i, t) for t in ts])
            put('SITE', 'A-HRAL', 'Glass-Balustrade', prism_path(pts, 0.02, zz, zz + 1.0))
            put('SITE', 'A-HRAL', 'Stainless', prism_path(pts, 0.05, zz + 0.98, zz + 1.03))
        if i < RP['legs'] - 1:                                       # divider kerb wall between legs
            o = O - n * (i * (w + gap) + w / 2 + gap / 2)
            ts = np.linspace(0, legL, 12)
            pts = [o + a * t for t in ts]
            zz = np.array([max(zleg(i, t), zleg(i + 1, t)) for t in ts])
            put('SITE', 'L-SITE', 'Concrete', prism_path(pts, gap, np.full(len(ts), base), zz))
    # turning landings: outer end legs 0+1, inner end legs 1+2
    for i, t0, t1 in ((0, legL, legL + 1.6), (1, -1.6, 0.0)):
        z = zleg(i, legL if t0 >= legL else 0.0)
        q = U([quad(i, t0, t1), quad(i + 1, t0, t1)]).convex_hull
        put('SITE', 'L-SITE', 'Paving', extrude(q, base, z))
    # bottom end (leg 2 outer end) + top start (leg 0 inner end) landings
    z_end = zleg(2, legL); put('SITE', 'L-SITE', 'Paving', extrude(quad(2, legL, legL + 1.6), base, z_end))
    put('SITE', 'L-SITE', 'Paving', extrude(quad(0, -1.6, 0.0), base, 3.30))

def ramp_z(x, y):
    """level of the ramp surface next to (x, y) (for grading the ground beside it)"""
    a, n, O, w, gap = RP['a'], RP['n'], RP['O'], RP['w'], RP['gap']
    v = np.array([x, y]) - O; t = float(np.clip(np.dot(v, a), -1.6, RP['legL'] + 1.6)); s = -float(np.dot(v, n)) + w / 2
    i = int(np.clip(s // (w + gap), 0, RP['legs'] - 1))
    return RP['zleg'](i, float(np.clip(t, 0, RP['legL'])))

FAN = Int(sec(M.PLAZA_B[0], M.PLAZA_B[1], M.R_OR1, 80.0), M.SITE.buffer(-0.3))
def terraces():
    edges = [M.R_OR1] + M.TERR_R[1:] + [80.0]
    for i, (r0, r1) in enumerate(zip(edges[:-1], edges[1:])):
        z = M.plaza_level((r0 + r1) / 2)
        q = Int(FAN, ring(r0, r1))
        put('SITE', 'L-SITE', 'Paving' if i % 2 == 0 else 'Plinth', extrude(q, -1.5, z))

def site():
    import triangle as TR
    dom = box(-15.0, -35.0, 125.0, 85.0)
    hole = U([disc(M.R_OR1), FAN, ramp_footprint()])
    rd = Polygon([(-15.0, 0.61), (128.0, -19.5), (128.0, -30.5), (-15.0, -10.39)])
    je = Polygon([(116.8, -30.0), (105.3, 72.0), (116.3, 72.0), (127.8, -30.0)])
    road = Int(Dif(U([rd, je]), M.SITE), dom)
    ln = M.drive_line(); c0 = np.array(ln.coords[0]); c1 = np.array(ln.coords[1]); u = (c1 - c0) / np.linalg.norm(c1 - c0)
    ln = LineString([tuple(c0 - u * 3.0)] + list(ln.coords))
    drive = Int(U([ln.buffer(M.DRIVE_W / 2, cap_style=2, join_style=1), M.YARD, M.LAYBY]), dom)
    oku = U([pg for k, pg in M.PARK if k == 'OKU']); bays = U([pg for k, pg in M.PARK if k != 'OKU'] + [M.MOTO, M.BIKE])
    apron = ring(M.R_OR1, M.R_OR1 + 2.0)
    zones = []
    taken = hole
    for nm, gm, mat in (('oku', oku, 'OKU-Blue'), ('bays', bays, 'Paving-Dark'), ('drive', drive, 'Asphalt'), ('road', road, 'Asphalt'),
                        ('apron', apron, 'Paving'), ('grass', dom, 'Grass')):
        z_ = Dif(Int(gm, dom), taken); taken = U([taken, z_]); zones.append((nm, z_, mat))
    # partition: node all zone boundaries, polygonize -> faces with identical shared vertices; triangulate each face
    # with 'Y' (no new points on the boundary) so neighbouring faces meet exactly (no cracks, no overlaps)
    zones = [(nm, shapely.set_precision(gm, 0.01), mat) for nm, gm, mat in zones]
    hole = shapely.set_precision(hole, 0.01)
    rings_ = [LineString(dom.exterior.coords)]
    for nm, gm, mat in zones + [('hole', Int(hole, dom), None)]:
        for q in polys(gm):
            rings_.append(LineString(q.exterior.coords)); rings_ += [LineString(h.coords) for h in q.interiors]
    noded = shapely.node(MultiLineString(rings_))
    faces = list(shapely.polygonize(list(noded.geoms)).geoms)
    from shapely import prepared
    preps = [(nm, prepared.prep(gm.buffer(0.005)), mat) for nm, gm, mat in zones]
    hole_p = prepared.prep(hole.buffer(-0.005))
    fp = ramp_footprint()
    def zfun(x, y):
        r = M.rad((x, y))
        if r <= M.R_OR1 + 2.05: return M.PLATEAU
        z = ground_z(x, y)
        dd = fp.distance(Point(x, y))
        if dd < 5.0:
            zr = ramp_z(x, y); f = (dd / 5.0) ** 1.5
            z = min(z, zr + (z - zr) * f) if z > zr else z
        return z
    vid, VV, FF, ZO = {}, [], [], []
    def vi(p):
        k = (float(p[0]), float(p[1]))
        if k not in vid: vid[k] = len(VV); VV.append(k)
        return vid[k]
    nfail = 0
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
        for opt in ('pq20a3Y', 'pa3Y', 'pY'):
            try: Tq = TR.triangulate(A, opt); break
            except Exception: continue
        if Tq is None or 'triangles' not in Tq: nfail += 1; continue
        ids = [vi(p) for p in Tq['vertices']]
        for t_ in Tq['triangles']:
            FF.append([ids[t_[0]], ids[t_[1]], ids[t_[2]]]); ZO.append(mat)
    V2 = np.array(VV); F2 = np.array(FF); zone_of = np.array(ZO)
    Z = np.array([zfun(x, y) for x, y in V2])
    V3 = np.c_[V2, Z]
    lay = {'Grass': 'C-TOPO', 'Asphalt': 'C-ROAD', 'Paving': 'L-SITE', 'Paving-Dark': 'C-PRKG', 'OKU-Blue': 'C-PRKG'}
    for mat in np.unique(zone_of):
        F = F2[zone_of == mat]
        m = trimesh.Trimesh(V3, F, process=False); m.remove_unreferenced_vertices()
        fn = m.face_normals; flip = fn[:, 2] < 0
        if flip.any(): F_ = m.faces.copy(); F_[flip] = F_[flip][:, ::-1]; m = trimesh.Trimesh(m.vertices, F_, process=False)
        put('SITE', lay[mat], mat, m)
    print('  terrain faces', len(faces), 'failed', nfail)
    print('  terrain triangles', len(F2))
    # parking bay lines + OKU bay, road centre line (5 mm proud of the ground)
    for kind, pg in M.PARK:
        cs = np.array(pg.exterior.coords)
        for a_, b_ in zip(cs[:-1], cs[1:]):
            put('SITE', 'C-PRKG', 'Road-Marking', prism_path([a_, b_], 0.10, lambda x, y: ground_z(x, y) * 0 + zfun(x, y) - 0.02, lambda x, y: zfun(x, y) + 0.006))
    p0, p1 = np.array([-15.0, -4.89]), np.array([128.0, -25.0]); L_ = np.linalg.norm(p1 - p0); uu = (p1 - p0) / L_
    for s in np.arange(0, L_ - 3, 6.0):
        a_, b_ = p0 + uu * s, p0 + uu * (s + 3.0)
        if not dom.contains(Point(a_)) or not dom.contains(Point(b_)): continue
        put('SITE', 'C-ROAD', 'Road-Marking', prism_path([a_, b_], 0.12, lambda x, y: zfun(x, y) - 0.02, lambda x, y: zfun(x, y) + 0.006))
    terraces(); ramp()
    # trees, cars, people
    for p, nm in PL.tree_spots():
        place('SITE', 'L-PLNT', 'tree_rain' if nm == 'L-TREE-L' else 'tree_rain2', p, zfun(*p), 0)
    for i, (kind, pg) in enumerate(M.PARK[1:4]):
        c = pg.centroid; b = M.brg((c.x, c.y))
        place('SITE', 'Z-VEHC', ['car_white', 'car_grey', 'car_red'][i % 3], (c.x, c.y), zfun(c.x, c.y), 90 - b + 180)
    k = 0
    for r, b, z in ((5.5, 30, GF), (6.8, 140, GF), (4.2, 250, GF), (11.0, 100, GF), (20.0, 143, GF), (24.0, 150, GF), (30.0, 141, 3.3),
                    (37.5, 150, 2.85), (40.0, 138, 2.4), (45.0, 146, 1.5), (29.5, 182.7, 3.0), (31.0, 242.7, 3.0), (10.2, 200, L1),
                    (18.5, 300, L1), (24.0, 140, L1), (30.0, 150, L1), (12.5, 330, L2), (25.7, 60, L1), (10.4, 20, L2), (13.0, 150, L1)):
        lv = 'L2' if abs(z - L2) < 0.01 else 'L1' if abs(z - L1) < 0.01 else ('GF' if M.rad(P(r, b)) <= M.R_OR1 else 'SITE')
        place(lv, 'Z-PEOP', f'person_{k % 10}', P(r, b), z, k * 47); k += 1

# ================================================================================ assemble + write
LAYER_ORDER = ['C-TOPO', 'C-ROAD', 'C-PRKG', 'L-SITE', 'L-WATR', 'S-SLAB', 'S-BEAM', 'S-COLS', 'S-CORE', 'S-TRUS', 'A-FLOR', 'A-WALL',
               'A-GLAZ', 'A-DOOR', 'A-STRS', 'A-HRAL', 'A-RFLT', 'A-FINS', 'A-FURN', 'P-FIXT', 'A-ROOF', 'A-ROOF-GLAZ', 'A-MAST',
               'L-PLNT', 'Z-VEHC', 'Z-PEOP']
LAYER_NAME = {'C-TOPO': 'GROUND', 'C-ROAD': 'ROADS + DRIVE', 'C-PRKG': 'PARKING', 'L-SITE': 'HARDSCAPE + TERRACES + RAMP', 'L-WATR': 'RAIN POOL',
              'S-SLAB': 'SLAB 150', 'S-BEAM': 'BEAMS', 'S-COLS': 'COLUMNS', 'S-CORE': 'RC CORES + LIFT', 'S-TRUS': 'TRUSSES', 'A-FLOR': 'FLOOR FINISH',
              'A-WALL': 'WALLS', 'A-GLAZ': 'GLAZING', 'A-DOOR': 'DOORS', 'A-STRS': 'STAIRS', 'A-HRAL': 'BALUSTRADES', 'A-RFLT': 'ROOFLIGHTS',
              'A-FINS': 'FINS', 'A-FURN': 'FURNITURE', 'P-FIXT': 'SANITARY + KITCHEN', 'A-ROOF': 'ROOF', 'A-ROOF-GLAZ': 'ROOF GLAZING',
              'A-MAST': 'MAST', 'L-PLNT': 'TREES', 'Z-VEHC': 'CARS', 'Z-PEOP': 'PEOPLE'}
LEVEL_NAME = {'SITE': 'SITE', 'GF': 'LEVEL GF', 'L1': 'LEVEL L1', 'L2': 'LEVEL L2', 'ROOF': 'LEVEL ROOF'}

def build():
    t0 = time.time()
    M.build()
    print('floors'); [floors(fl) for fl in ('GF', 'L1', 'L2')]
    print('walls'); [walls(fl) for fl in ('GF', 'L1', 'L2')]
    print('columns + stairs'); columns(); core_stairs(); ext_stair('E1'); ext_stair('E2')
    print('L1 extras'); l1_extras(); gf_rooflights()
    print('roof'); roof()
    print('furniture'); furniture()
    print('site'); site()
    LIB.update({k: v for k, v in R.library(low=True).items() if k.startswith(('tree', 'car', 'person'))})
    print('built in', round(time.time() - t0, 1), 's')

CUT = 3.0                                             # exploded: walls / glazing / columns cut 3.0 m above each floor (plan convention)
CUT_LAYERS = ('A-WALL', 'S-CORE', 'A-GLAZ', 'S-COLS')
def cut_mesh(m, zc):
    if m is None or m.bounds[1][2] <= zc + 1e-6: return m
    lo, hi = m.bounds
    cutter = bx(lo[0] - 1, lo[1] - 1, lo[2] - 1, hi[0] + 1, hi[1] + 1, zc)
    parts = m.split(only_watertight=False)
    ok = [p for p in parts if p.is_watertight]; bad = [p for p in parts if not p.is_watertight]
    out = []
    if ok:
        r = boolean('intersection', [trimesh.util.concatenate(ok), cutter])
        if r is not None: out.append(r)
    for p in bad:
        out.append(p.slice_plane((0, 0, zc), (0, 0, -1), cap=False))
    if bad: print('  cut: open bodies', len(bad))
    return trimesh.util.concatenate([o for o in out if o is not None and len(o.faces)])
def exploded_meshes():
    """copy of MESH for the exploded file: vertical elements cut at FFL + CUT; fins move to the roof (the crown lifts off with
    its skirt); the mast starts at the funnel oculus and goes with the roof"""
    EM = {lv: {lay: dict(v) for lay, v in MESH[lv].items()} for lv in LEVELS}
    for lv in ('GF', 'L1', 'L2'):
        for lay in CUT_LAYERS:
            for k, ms in list(EM[lv].get(lay, {}).items()):
                if lv == 'GF' and lay == 'S-COLS' and k == 'Steel-Dark': continue        # E-stair posts stay
                EM[lv][lay][k] = [cut_mesh(trimesh.util.concatenate(ms), FFL[lv] + CUT)]
    EM['ROOF']['A-FINS'] = EM['L1'].pop('A-FINS', {})
    EM['L1']['A-RFLT'] = EM['GF'].pop('A-RFLT', {})                                 # the gap rooflights sit in the L1 plate
    EM['GF'].pop('A-MAST', None)
    zo = float(RG.fun_top(P(M.R_OC + 0.05, 0.0))) + M.DZ - 1.0
    EM['ROOF']['A-MAST'] = {'Mast': [cyl(*C, 0.15, zo, M.MAST_TOP, 16)]}
    return EM

def tree(offsets=None, meshes=None):
    meshes = MESH if meshes is None else meshes
    out = []
    for lv in LEVELS:
        kids = []
        for lay in LAYER_ORDER:
            mm_ = {k: trimesh.util.concatenate([x for x in v if x is not None]) for k, v in meshes[lv].get(lay, {}).items() if any(x is not None for x in v)}
            it = INST[lv].get(lay, [])
            if not mm_ and not it: continue
            kids.append(dict(name=f'{lv} {lay} {LAYER_NAME[lay]}', meshes=mm_, items=it))
        if not kids: continue
        mtx = None
        if offsets and offsets.get(lv): mtx = trimesh.transformations.translation_matrix((0, 0, offsets[lv]))
        out.append(dict(name=LEVEL_NAME[lv], children=kids, matrix=mtx))
    return out

def write_all():
    import dae4
    t1 = tree()
    p = os.path.join(OUT, 'titik-temu-v4.dae'); s = dae4.export(t1, LIB, p, 'Titik Temu v4 (units m, origin SW site corner, Z up)')
    print(os.path.basename(p), s, round(os.path.getsize(p) / 1e6, 1), 'MB')
    EXPL = {'SITE': 0.0, 'GF': 0.0, 'L1': 8.0, 'L2': 16.0, 'ROOF': 26.0}
    t2 = tree(EXPL, exploded_meshes())
    p2 = os.path.join(OUT, 'titik-temu-v4-exploded.dae')
    s2 = dae4.export(t2, LIB, p2, 'Titik Temu v4 EXPLODED (L1 +8 m, L2 +16 m, ROOF +26 m; walls cut 3.0 m above each floor)')
    print(os.path.basename(p2), s2, round(os.path.getsize(p2) / 1e6, 1), 'MB')
    open(os.path.join(OUT, 'TT-tags-clean.rb'), 'w').write(RUBY)
    # GLB previews (Y up) with one PBR material per SketchUp material
    for tr, nm in ((t1, 'titik-temu-v4.glb'), (t2, 'titik-temu-v4-exploded.glb')):
        dae4.glb(tr, LIB, os.path.join(OUT, nm))
    return p, p2

RUBY = r'''# Titik Temu v4 - run ONCE after File > Import of the .dae
#   Window > Ruby Console, then type:  load "C:/path/to/TT-tags-clean.rb"   (use your own path, forward slashes)
# 1. tags: one per level (SITE, LEVEL GF, LEVEL L1, LEVEL L2, LEVEL ROOF) and one per layer inside each level
#    (A-WALL, A-GLAZ, A-DOOR, A-FURN, P-FIXT, S-COLS ... the same names as the AutoCAD layers), so you can switch off
#    e.g. A-FURN on every floor at once, or LEVEL ROOF to look inside
# 2. clean-up: erases the edges between coplanar faces of the same material and softens + smooths curved surfaces (< 20 deg)
model = Sketchup.active_model
model.start_operation('Titik Temu v4 tags + clean', true)
TT_CODES = %w[A-ROOF-GLAZ A-ROOF A-WALL A-GLAZ A-DOOR A-FLOR A-STRS A-HRAL A-RFLT A-FINS A-FURN A-MAST P-FIXT S-SLAB S-BEAM S-COLS S-CORE S-TRUS C-TOPO C-ROAD C-PRKG L-SITE L-WATR L-PLNT Z-VEHC Z-PEOP]
def tt_tag(model, name)
  model.layers[name] || model.layers.add(name)
end
def tt_norm(e)
  nm = e.name.to_s.empty? ? e.definition.name.to_s : e.name.to_s
  nm.sub(/#\d+\z/, '').gsub('_', ' ').sub(/\An\d+ /, '').upcase
end
def tt_walk(model, ents, depth)
  ents.each do |e|
    next unless e.is_a?(Sketchup::Group) || e.is_a?(Sketchup::ComponentInstance)
    nm = tt_norm(e)
    if depth <= 1 && nm =~ /\A(SITE|LEVEL (GF|L1|L2|ROOF))\z/
      e.layer = tt_tag(model, $1)
      tt_walk(model, e.definition.entities, 2)
    elsif depth == 2
      flat = nm.gsub(/[ -]/, '')
      code = TT_CODES.find { |c| flat.include?(c.delete('-')) }
      e.layer = tt_tag(model, code) if code
    elsif depth == 0
      tt_walk(model, e.definition.entities, 1)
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
puts "Titik Temu v4: tags done, #{erased} coplanar edges erased, #{softened} edges softened"
'''

if __name__ == '__main__':
    build(); write_all()

"""v4 3D model -> SketchUp DAE (dae_su format: opens in SketchUp) + GLB, from the same plan4 data as the AutoCAD set.
Site metres, Z up, origin = SW site corner (same coordinates as the DXFs / 1000). One top-level group per TAG name;
v4/out/model/make_tags.rb turns each group into a SketchUp tag.
python3 v4/model4.py -> v4/out/model/titik-temu-v4.dae (+ .glb, make_tags.rb)"""
import os, sys, math, json
import numpy as np, trimesh
from shapely.geometry import Polygon, Point, LineString, box, MultiPolygon
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'v3'))
import plan4 as M
import plans4 as PL
import terrain4 as T
import rings as RG
import scheme as SC
from plan4 import P, d, tdir, g, C, RING, FFL
OUT = os.path.join(HERE, 'out', 'model'); os.makedirs(OUT, exist_ok=True)

BANDS = {}                         # tag -> {material: [meshes]}
ITEMS = []                         # (tag, component, 4x4)
def put(tag, mat, mesh):
    if mesh is None or not len(mesh.faces): return
    BANDS.setdefault(tag, {}).setdefault(mat, []).append(mesh)

# ------------------------------------------------------------------------------------------------ mesh helpers
def polys(gm):
    if gm.is_empty: return []
    return [gm] if gm.geom_type == 'Polygon' else [q for q in getattr(gm, 'geoms', []) if q.geom_type == 'Polygon']
def extrude(gm, z0, z1):
    out = []
    for q in polys(gm):
        if q.area < 1e-4 or z1 - z0 < 1e-4: continue
        q = q.simplify(0.005)
        try:
            m = trimesh.creation.extrude_polygon(q, z1 - z0)
        except Exception:
            continue
        m.apply_translation((0, 0, z0)); out.append(m)
    return trimesh.util.concatenate(out) if out else None
def boxm(p0, p1, w, h, z0):
    """a straight member of width w (horizontal) and height h from z0, from p0 to p1 in plan"""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    v = p1 - p0; L = np.linalg.norm(v)
    m = trimesh.creation.box((L, w, h))
    a = math.atan2(v[1], v[0])
    T_ = trimesh.transformations.rotation_matrix(a, (0, 0, 1)); T_[:3, 3] = [(p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, z0 + h / 2]
    m.apply_transform(T_); return m
def bar(a, b, s):
    """square member of side s between two 3D points"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    v = b - a; L = float(np.linalg.norm(v))
    if L < 1e-6: return None
    m = trimesh.creation.box((s, s, L))
    z = np.array([0, 0, 1.0]); ax = np.cross(z, v / L); sa = np.linalg.norm(ax)
    R_ = np.eye(4) if sa < 1e-9 else trimesh.transformations.rotation_matrix(math.atan2(sa, np.dot(z, v / L)), ax / sa)
    R_[:3, 3] = (a + b) / 2; m.apply_transform(R_); return m
def cyl(p, r, z0, z1, sec=16):
    m = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=sec); m.apply_translation((p[0], p[1], (z0 + z1) / 2)); return m
def surface(r0, r1, b0, b1, ftop, thick, nb=None, nr=4, skip=None):
    """a roof tier as a closed shell between top(r, b) and top - thick, polar grid"""
    nb = nb or max(2, int(abs(b1 - b0) / 2.0) + 1)
    bs = np.linspace(b0, b1, nb); rs = np.linspace(r0, r1, nr)
    V, F = [], []
    def idx(i, j, top): return (i * nr + j) * 2 + (0 if top else 1)
    for b in bs:
        for r in rs:
            z = float(ftop(P(r, b))) + M.DZ
            V.append((*P(r, b), z)); V.append((*P(r, b), z - thick))
    for i in range(nb - 1):
        for j in range(nr - 1):
            a, b_, c, dd = idx(i, j, 1), idx(i + 1, j, 1), idx(i + 1, j + 1, 1), idx(i, j + 1, 1)
            F += [(a, c, b_), (a, dd, c)]
            a, b_, c, dd = idx(i, j, 0), idx(i + 1, j, 0), idx(i + 1, j + 1, 0), idx(i, j + 1, 0)
            F += [(a, b_, c), (a, c, dd)]
    for i in range(nb - 1):                       # inner + outer edges
        for j in (0, nr - 1):
            a, b_ = idx(i, j, 1), idx(i + 1, j, 1); c, dd = idx(i + 1, j, 0), idx(i, j, 0)
            F += [(a, b_, c), (a, c, dd)]
    for i in (0, nb - 1):                         # end caps
        for j in range(nr - 1):
            a, b_ = idx(i, j, 1), idx(i, j + 1, 1); c, dd = idx(i, j + 1, 0), idx(i, j, 0)
            F += [(a, b_, c), (a, c, dd)]
    V = np.array(V); F = np.array(F)
    # consistent outward winding: decide each face's intended direction from where it sits in the shell
    Tr = V[F]; n = np.cross(Tr[:, 1] - Tr[:, 0], Tr[:, 2] - Tr[:, 0]); cen = Tr.mean(1)
    want = np.zeros_like(n)
    nz = np.abs(n[:, 2]) / (np.linalg.norm(n, axis=1) + 1e-12)
    zmid = np.array([float(ftop(P(M.rad(c[:2]), M.brg(c[:2])))) + M.DZ - thick / 2 for c in cen])
    horiz = nz > 0.5
    want[horiz, 2] = np.where(cen[horiz, 2] > zmid[horiz], 1.0, -1.0)
    for k in np.where(~horiz)[0]:
        c = cen[k]; rr = M.rad(c[:2]); bb = M.brg(c[:2])
        if abs(rr - r0) < 1e-3: want[k, :2] = -d(bb)
        elif abs(rr - r1) < 1e-3: want[k, :2] = d(bb)
        else:
            mid = (b0 + b1) / 2
            want[k, :2] = tdir(bb) * (1.0 if ((bb - mid + 180) % 360 - 180) > 0 else -1.0)
    flip = (n * want).sum(1) < 0
    F[flip] = F[flip][:, ::-1]
    return trimesh.Trimesh(V, F, process=False)

def draped(gm, dz=0.03, cell=1.0, zfun=None):
    """polygon draped on the DEM (cell by cell), as a thin surface"""
    out = []
    zf = zfun or (lambda x, y: float(T.rl(x, y)))
    for q in polys(gm):
        x0, y0, x1, y1 = q.bounds
        for x in np.arange(math.floor(x0 / cell) * cell, x1, cell):
            for y in np.arange(math.floor(y0 / cell) * cell, y1, cell):
                c = q.intersection(box(x, y, x + cell, y + cell))
                for cc in polys(c):
                    if cc.area < 1e-4: continue
                    tri = trimesh.creation.triangulate_polygon(cc.simplify(0.002))
                    v2, f2 = tri
                    v3 = np.c_[v2, [zf(a, b) + dz for a, b in v2]]
                    out.append(trimesh.Trimesh(v3, f2, process=False))
    return trimesh.util.concatenate(out) if out else None

# ------------------------------------------------------------------------------------------------ site
def site():
    xs, ys, Z = T.dem()
    step = 4                                         # 2 m grid
    sub_x, sub_y = xs[::step], ys[::step]; ZZ = Z[::step, ::step].copy()
    hole = M.disc(M.R_OR1 + 0.3).union(M.sector(M.PLAZA_B[0], M.PLAZA_B[1], M.R_OR1, 80).intersection(M.SITE.buffer(-0.3)))
    V = []; F = []
    nx, ny = len(sub_x), len(sub_y)
    for j in range(ny):
        for i in range(nx):
            z = ZZ[j, i]
            if M.disc(M.R_OR1 + 6).contains(Point(sub_x[i], sub_y[j])): z = max(z, 3.0) if z > 2.4 else z
            V.append((sub_x[i], sub_y[j], z))
    for j in range(ny - 1):
        for i in range(nx - 1):
            a, b, c, dd = j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i
            cx, cy = (sub_x[i] + sub_x[i + 1]) / 2, (sub_y[j] + sub_y[j + 1]) / 2
            if hole.contains(Point(cx, cy)): continue
            F += [(a, b, c), (a, c, dd)]
    put('SITE-TERRAIN', 'Grass', trimesh.Trimesh(np.array(V), np.array(F), process=False))
    # plaza terraces (solids), ramp legs, E1 stair
    fan = M.sector(M.PLAZA_B[0], M.PLAZA_B[1], M.R_OR1 + 0.3, 80).intersection(M.SITE.buffer(-0.3))
    edges = [M.R_OR1 + 0.3] + M.TERR_R[1:] + [80.0]
    for i, (r0, r1) in enumerate(zip(edges[:-1], edges[1:])):
        z = 3.3 if i == 0 else M.TERR_Z[i]
        put('SITE-HARDSCAPE', 'Paving' if i % 2 == 0 else 'Terrazzo-Light', extrude(fan.intersection(M.ann(r0, r1)), -1.0, z))
    R_ = M.RAMP; a = d(R_['b']); n = tdir(R_['b']); O = P(R_['r0'], R_['b']); legL = 2 * R_['run'] + R_['land']
    for i in range(R_['legs']):
        o = O - n * (i * (R_['w'] + 0.25))
        z_hi = 3.3 - i * legL * R_['slope'] * 0.98; z_lo = z_hi - legL * R_['slope'] * 0.98
        if i % 2: z_hi, z_lo = z_lo, z_hi
        q = Polygon([o + n * R_['w'] / 2, o + a * legL + n * R_['w'] / 2, o + a * legL - n * R_['w'] / 2, o - n * R_['w'] / 2])
        m = extrude(q, -1.0, 0.0)
        v = m.vertices; t = np.dot(v[:, :2] - o, a) / legL
        top = v[:, 2] > -0.5; v[top, 2] = z_hi + (z_lo - z_hi) * np.clip(t[top], 0, 1); m.vertices = v
        put('SITE-HARDSCAPE', 'Paving-Dark', m)
    # drive + yard + layby (asphalt draped), parking bays, kerbs
    drv = M.drive_line().buffer(M.DRIVE_W / 2, cap_style=2, join_style=1).union(M.YARD).union(M.LAYBY).intersection(M.SITE.buffer(2.0))
    put('SITE-HARDSCAPE', 'Asphalt', draped(drv, 0.05, zfun=lambda x, y: max(float(T.rl(x, y)), 2.2 if M.rad((x, y)) > 30 else 3.0)))
    for kind, pg in M.PARK:
        put('SITE-HARDSCAPE', 'Paving-Dark', draped(pg, 0.06, zfun=lambda x, y: max(float(T.rl(x, y)), 3.0)))
    # paths: verandah apron ring + Selatan steps landing + north path
    apron = M.ann(M.R_OR1, M.R_OR1 + 2.0).difference(M.sector(M.PLAZA_B[0], M.PLAZA_B[1], 20, 40))
    put('SITE-HARDSCAPE', 'Paving', extrude(apron, 2.4, 3.02))
    # roads (outside the site)
    rd = Polygon([(-15.0, 0.61), (128.0, -19.5), (128.0, -30.5), (-15.0, -10.39)])
    put('SITE-ROADS', 'Asphalt', draped(rd.difference(M.SITE), 0.04, cell=4.0, zfun=lambda x, y: min(float(T.rl(x, y)), 1.2)))
    je = Polygon([(116.8, -30.0), (105.3, 72.0), (116.3, 72.0), (127.8, -30.0)])
    put('SITE-ROADS', 'Asphalt', draped(je, 0.04, cell=4.0, zfun=lambda x, y: min(float(T.rl(x, y)), -0.3)))
    # trees, cars, people
    for p, nm in PL.tree_spots():
        ITEMS.append(('SITE-TREES', 'tree_rain' if nm == 'L-TREE-L' else 'tree_rain2', mat4(p, float(T.rl(*p)), 0)))
    for i, (kind, pg) in enumerate(M.PARK[1:4]):
        c = pg.centroid; b = M.brg((c.x, c.y))
        ITEMS.append(('SITE-CARS', ['car_white', 'car_grey', 'car_red'][i % 3], mat4((c.x, c.y), 3.05, math.radians(90 - b + 180))))
    k = 0
    for r, b, z in ((5.5, 30, 3.3), (6.8, 140, 3.3), (4.2, 250, 3.3), (11.0, 100, 3.3), (20.0, 143, 3.3), (24.0, 150, 3.3), (30.0, 141, 3.3),
                    (37.5, 150, 2.85), (40.0, 138, 2.4), (45.0, 146, 1.5), (29.5, 182.7, 3.0), (31.0, 242.7, 3.0), (10.2, 200, 7.8),
                    (18.5, 300, 7.8), (24.0, 140, 7.8), (30.0, 150, 7.8), (12.5, 330, 12.0), (25.7, 60, 7.8)):
        ITEMS.append(('SITE-PEOPLE', f'person_{k % 10}', mat4(P(r, b), z, math.radians(k * 47)))); k += 1

def mat4(p, z, rot):
    T_ = trimesh.transformations.rotation_matrix(rot, (0, 0, 1)); T_[:3, 3] = [p[0], p[1], z]; return T_

# ------------------------------------------------------------------------------------------------ building
def walls(fl, z0, ztop_fun):
    ws = PL.floor_walls(fl)
    opens = []
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        for dr in r['doors']:
            p, t, n, wt = PL.door_frame(r, dr)
            if wt is None: continue
            opens.append((PL.opening_poly(p, t, dr.w), dr.kind))
    for c in M.CORE.values():
        for p, t, n, w, kind, swing in PL.core_openings(c, fl): opens.append((PL.opening_poly(p, t, w), kind))
    op = unary_union([o for o, _ in opens]) if opens else Polygon()
    cols = unary_union([Point(x, y).buffer(dia / 2, 16) for rk, b, x, y, dia in M.columns(fl)])
    for t, kind, data in ws:
        gm = PL.wall_poly(kind, data, t)
        tag = f'{fl}-WALLS' if t in ('EXT', 'INT') else ('STRUCTURE-CORES' if t == 'RC' else f'{fl}-GLAZING')
        gm2 = gm.difference(cols) if t != 'RC' else gm
        for q in polys(gm2):
            c = q.centroid; zt = ztop_fun((c.x, c.y), t)
            if t == 'RAIL':
                put('BALUSTRADES', 'Glass-Balustrade', extrude(q, z0, z0 + 1.1)); continue
            solid = q.difference(op)
            mat = {'EXT': 'GRC-White', 'INT': 'Plaster-White', 'RC': 'Concrete', 'GL': 'Glass'}[t]
            put(tag, mat, extrude(solid, z0, zt))
            # door heads (wall over the openings) for solid walls
            if t in ('EXT', 'INT', 'RC'):
                put(tag, mat, extrude(q.intersection(op), z0 + 2.4, zt))
            elif t == 'GL':
                put(tag, mat, extrude(q.intersection(op), z0 + 2.7, zt))

def roof_under(p): return float(RG.roof_under_at(p)) + M.DZ

def building():
    GF, L1, L2 = FFL['GF'], FFL['L1'], FFL['L2']
    # GF slab + pool + court
    put('GF-FLOOR', 'Terrazzo', extrude(M.disc(M.R_OR1).difference(M.disc(M.R_POOL)), GF - 0.3, GF))
    put('GF-FLOOR', 'Concrete', extrude(M.disc(M.R_POOL + 0.2).difference(M.disc(M.R_POOL)), GF - 0.6, GF + 0.0))
    put('GF-FLOOR', 'Water', extrude(M.disc(M.R_POOL), GF - 0.6, GF - 0.25))
    # walls per floor
    walls('GF', GF, lambda p, t: L1 - M.SLAB - (0.0 if t == 'GL' else 0.0))
    def l1top(p, t):
        r = M.rad(p); b = M.brg(p)
        if r <= M.R_IR1 + 0.2 and PL_in_l2(b): return L2 - M.SLAB
        return roof_under(p)
    walls('L1', L1, l1top)
    walls('L2', L2, lambda p, t: roof_under(p))
    # slabs (150) + ring beams + radial beams
    plaza = M.sector(g(9), g(11), 10, 40)
    gates = [M.sector(g(k), g(k) + M.DB, 10, 30) for k in M.GATES.values()]
    walk = unary_union([LineString([P(M.R_IR1 - 0.05, M.bc(k)), P(M.R_OR0 + 0.05, M.bc(k))]).buffer(M.WALK_W / 2, cap_style=2) for k in M.GATES.values()])
    outer = M.ann(M.R_OR0, M.R_OR1).difference(plaza).union(M.sector(g(9), g(11), M.R_OR0, M.R_DECK).difference(
        M.chord_cut(g(9), g(11), RING['F']).difference(M.disc(M.R_OR0 + 0.01))).union(M.sector(g(9), g(11), M.R_OR0, 26.0).intersection(M.chord_cut(g(9), g(11), RING['F']))))
    l1 = unary_union([M.ann(M.R_ARC0, M.R_IR1), M.ann(M.R_BG0, M.R_BG1), outer, walk])
    put('L1-FLOOR', 'Terrazzo', extrude(l1, L1 - M.SLAB, L1))
    l2 = unary_union([M.sector(g(k), g(k) + M.DB, M.R_ARC0, M.R_IR1) for k in M.L2_BAYS])
    put('L2-FLOOR', 'Terrazzo', extrude(l2, L2 - M.SLAB, L2))
    for z, region in ((L1, l1), (L2, l2)):
        for rk, rr in RING.items():
            dep = M.BEAM_EDGE if rk == 'F' else M.BEAM_RING
            if z == L2 and rk not in 'ABC': continue
            ring = M.ann(rr - 0.15, rr + 0.15).intersection(region.buffer(0.2))
            if rk in 'EF': ring = ring.difference(M.sector(g(9) + 0.5, g(11) - 0.5, 20, 30))
            put('STRUCTURE-BEAMS', 'Concrete', extrude(ring, z - M.SLAB - dep + M.SLAB, z - M.SLAB))
        for b in M.GRIDS:
            ln = LineString([P(M.R_ARC0, b), P(M.R_OR1, b)]).buffer(0.15, cap_style=2).intersection(region)
            put('STRUCTURE-BEAMS', 'Concrete', extrude(ln, z - M.BEAM_R, z - M.SLAB))
    # columns
    for fl, z0, z1f in (('GF', GF, lambda p: L1 - M.BEAM_RING), ('L1', L1, lambda p: (L2 - M.BEAM_RING) if (M.rad(p) <= M.R_IR1 + 0.1 and PL_in_l2(M.brg(p))) else roof_under(p)),
                        ('L2', L2, lambda p: roof_under(p))):
        for rk, b, x, y, dia in M.columns(fl):
            if fl == 'L2' and not PL_in_l2(b + 0.1) and not PL_in_l2(b - 0.1): continue
            if fl == 'L1' and rk in 'ABC' and PL_in_l2(b + 0.1) and PL_in_l2(b - 0.1): pass
            put('STRUCTURE-COLUMNS', 'Concrete', cyl((x, y), dia / 2, z0, z1f((x, y))))
    # L1 inner-ring columns through the double-height gallery up to the funnel
    # cores: lift shaft walls already in walls(); stairs as stepped treads
    for c in M.CORE.values():
        stairs(c)
    # facade fins on ring F (open at gates + truss facade)
    skip = unary_union([M.sector(g(k), g(k) + M.DB, 20, 30) for k in M.GATES.values()] + [M.sector(g(9), g(11), 20, 30)])
    e2 = M.EXT['E2']; O2, a2, n2 = M.ext_stair_frame(e2)
    skip = skip.union(M.sector(M.brg(O2) - 0.8, M.brg(O2) + ((M.brg(O2 + a2 * 1.8) - M.brg(O2) + 180) % 360 - 180) + 0.8, 20, 30))
    for i in range(240):
        b = i * 1.5 + 0.75
        if skip.contains(Point(P(M.R_OR1, b))): continue
        fin = Polygon([P(M.R_OR1 - 0.05, b) + tdir(b) * 0.05, P(M.R_OR1 + 0.55, b) + tdir(b) * 0.05, P(M.R_OR1 + 0.55, b) - tdir(b) * 0.05, P(M.R_OR1 - 0.05, b) - tdir(b) * 0.05])
        put('FACADE-FINS', 'Fin-Bronze', extrude(fin, L1 - M.BEAM_EDGE, float(RG.out_under(P(M.R_OR1, b))) + M.DZ))
    # balustrades: fin walk glass, court edge L1/L2, bridge edges, deck
    for z, rg in ((L1, M.ann(M.R_ARC0, M.R_ARC0 + 0.03)), (L2, M.ann(M.R_ARC0, M.R_ARC0 + 0.03).intersection(l2.buffer(0.1)))):
        put('BALUSTRADES', 'Glass-Balustrade', extrude(rg, z, z + 1.1))
    for rr in (M.R_BG0, M.R_BG1, M.R_OR1 - 0.15):
        rg = M.ann(rr - 0.015, rr + 0.015).difference(walk.buffer(0.05))
        if rr > 26: rg = rg.difference(skip).difference(plaza)
        put('BALUSTRADES', 'Glass-Balustrade', extrude(rg, L1, L1 + 1.1))
    put('BALUSTRADES', 'Glass-Balustrade', extrude(M.sector(g(9), g(11), M.R_DECK - 0.04, M.R_DECK - 0.01, 0.5), L1, L1 + 1.1))
    # roof tiers (gate slots glazed), clerestory glass, mast
    for k in range(M.NB):
        b0, b1 = g(k), g(k) + M.DB
        for (r0, r1, f, th, tag) in ((M.T_OUT[0], M.T_OUT[1], RG.out_top, RG.ROOF_T, 'ROOF-OUTER'), (M.T_MID[0], M.T_MID[1], RG.mid_top, RG.MID_T, 'ROOF-MIDDLE')):
            if k in M.GATES.values():
                put('ROOF-GLAZING', 'Glass-Opal', surface(r0, r1, b0, b1, f, 0.05))
            else:
                put(tag, 'Roof-Panel', surface(r0, r1, b0, b1, f, th))
        put('ROOF-FUNNEL', 'Roof-Panel', surface(M.R_OC, M.R_FUN, b0, b1, RG.fun_top, RG.FUN_T, nr=8))
        for rr, lo, hi in ((20.9, RG.out_top, RG.mid_under), (16.25, RG.mid_top, RG.fun_under)):
            bs = np.linspace(b0, b1, 8); V = []; F = []
            for i, b in enumerate(bs):
                p = P(rr, b); V += [(*p, float(lo(p)) + M.DZ), (*p, float(hi(p)) + M.DZ)]
            for i in range(len(bs) - 1): F += [(2 * i, 2 * i + 2, 2 * i + 3), (2 * i, 2 * i + 3, 2 * i + 1)]
            m = trimesh.Trimesh(np.array(V), np.array(F), process=False)
            put('ROOF-GLAZING', 'Glass', m)
    put('MAST', 'Mast', cyl(C, 0.15, GF, M.MAST_TOP, 12))
    # the medium span: facade truss (Pratt) + 3 radial cantilever trusses, bronze
    p0, p1 = M.TRUSS['p0'], M.TRUSS['p1']; D_ = M.TRUSS['depth']; n = M.TRUSS['panels']
    zb, zt = L1 + 0.125, L1 + D_ - 0.125
    pts = [p0 + (p1 - p0) * i / n for i in range(n + 1)]
    for z in (zb, zt): put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*p0, z), (*p1, z), 0.25))
    for i, p in enumerate(pts): put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*p, zb), (*p, zt), 0.15))
    for i in range(n):
        a, b_ = pts[i], pts[i + 1]
        if i < n / 2: put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*a, zt), (*b_, zb), 0.15))
        else: put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*a, zb), (*b_, zt), 0.15))
    glass = Polygon([p0 - d(g(10)) * 0.16, p1 - d(g(10)) * 0.16, p1 - d(g(10)) * 0.14, p0 - d(g(10)) * 0.14])
    put('L1-GLAZING', 'Glass', extrude(glass, L1, float(RG.out_under(P(RING['F'], g(10)))) + M.DZ))
    for b in M.RADIAL_TRUSSES:
        r0, r1 = M.RT['r0'], M.RT['r1']; ztp = L1 - M.SLAB
        def zbot(r): return ztp - (M.RT['d_root'] + (M.RT['d_tip'] - M.RT['d_root']) * (r - r0) / (r1 - r0))
        put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*P(r0, b), ztp - 0.1), (*P(r1, b), ztp - 0.1), 0.2))
        put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*P(r0, b), zbot(r0) + 0.1), (*P(r1, b), zbot(r1) + 0.1), 0.2))
        for i in range(13):
            r = r0 + (r1 - r0) * i / 12
            put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*P(r, b), ztp - 0.1), (*P(r, b), zbot(r) + 0.1), 0.12))
            if i < 12:
                ra = r0 + (r1 - r0) * (i + 1) / 12
                put('STRUCTURE-TRUSS', 'Bronze-Anodised', bar((*P(r, b), zbot(r) + 0.1), (*P(ra, b), ztp - 0.1), 0.12))
    # the two columns that carry the truss (grid 10 + 12, ring F) run up to the roof
    for b in (g(9), g(11)):
        put('STRUCTURE-COLUMNS', 'Concrete', cyl(P(RING['F'], b), 0.2, GF, L1 - M.BEAM_EDGE))
    # external stairs
    for key in ('E1', 'E2'): ext_stair(key)

def PL_in_l2(b):
    k = int(((b - g(0)) % 360) // M.DB); return k in M.L2_BAYS

def stairs(c):
    s = c['s']; st0, st1 = c['stair_b']; wl = c['wA']
    for run in c['runs']:
        z0 = FFL[run['f0']]; h = run['h']
        land = math.degrees(run['land'] / wl)
        b0 = st0 + s * land; b1 = st1 - s * land
        bs = [b0 + (b1 - b0) * i / (run['nA'] - 1) for i in range(run['nA'])]
        # flight A up from the floor landing (inner), half landing, flight B back (outer)
        for i in range(run['nA'] - 1):
            ba, bb = sorted((bs[i], bs[i + 1]))
            put('STAIRS', 'Terrazzo', extrude(M.sector(ba, bb, c['rA'][0], c['rA'][1], 0.5), z0 + (i + 1) * h - 0.2, z0 + (i + 1) * h))
        zh = z0 + run['nA'] * h
        la, lb = sorted((b1, st1))
        put('STAIRS', 'Terrazzo', extrude(M.sector(la, lb, c['rA'][0], c['rB'][1], 0.5), zh - 0.2, zh))
        for i in range(run['nB'] - 1):
            ba, bb = sorted((bs[::-1][i], bs[::-1][i + 1]))
            put('STAIRS', 'Terrazzo', extrude(M.sector(ba, bb, c['rB'][0], c['rB'][1], 0.5), zh + (i + 1) * h - 0.2, zh + (i + 1) * h))
        fa, fb = sorted((st0, b0))
        if run['f0'] == 'GF':
            put('STAIRS', 'Terrazzo', extrude(M.sector(fa, fb, c['rA'][0], c['rB'][1], 0.5), FFL['L1'] - M.SLAB, FFL['L1']))
        else:
            put('STAIRS', 'Terrazzo', extrude(M.sector(fa, fb, c['rA'][0], c['rB'][1], 0.5), FFL['L2'] - M.SLAB, FFL['L2']))

def ext_stair(key):
    s_ = M.EXT[key]; O, a, n = M.ext_stair_frame(s_)
    u = 0.0; z = s_['z0']
    for t_, k_ in s_['seq']:
        if t_ == 'land':
            q = Polygon([O + a * u + n * s_['w'] / 2, O + a * (u + k_) + n * s_['w'] / 2, O + a * (u + k_) - n * s_['w'] / 2, O + a * u - n * s_['w'] / 2])
            put('STAIRS', 'Steel-Dark', extrude(q, z - 0.2, z)); u += k_
        else:
            for i in range(k_ - 1):
                z -= s_['h']
                q = Polygon([O + a * u + n * s_['w'] / 2, O + a * (u + s_['go']) + n * s_['w'] / 2, O + a * (u + s_['go']) - n * s_['w'] / 2, O + a * u - n * s_['w'] / 2])
                put('STAIRS', 'Steel-Dark', extrude(q, z - 0.05, z)); u += s_['go']
            z -= s_['h']
    for sg in (-1, 1):
        q = Polygon([O + n * sg * (s_['w'] / 2), O + a * s_['L'] + n * sg * (s_['w'] / 2), O + a * s_['L'] + n * sg * (s_['w'] / 2 + 0.03), O + n * sg * (s_['w'] / 2 + 0.03)])
        m = extrude(q, -1.0, 0.0); v = m.vertices; t = np.dot(v[:, :2] - O, a) / s_['L']; top = v[:, 2] > -0.5
        v[top, 2] = s_['z0'] + 1.0 - (s_['z0'] - z) * np.clip(t[top], 0, 1); v[~top, 2] = v[top].mean() * 0 + s_['z0'] - 0.3 - (s_['z0'] - z) * np.clip(t[~top], 0, 1)
        m.vertices = v; put('STAIRS', 'Glass-Balustrade', m)

def run():
    M.build()
    import render_model as R, dae_su
    site(); building()
    order = ['SITE-TERRAIN', 'SITE-HARDSCAPE', 'SITE-ROADS', 'GF-FLOOR', 'GF-WALLS', 'GF-GLAZING', 'L1-FLOOR', 'L1-WALLS', 'L1-GLAZING',
             'L2-FLOOR', 'L2-WALLS', 'L2-GLAZING', 'STRUCTURE-COLUMNS', 'STRUCTURE-BEAMS', 'STRUCTURE-CORES', 'STRUCTURE-TRUSS', 'STAIRS',
             'FACADE-FINS', 'BALUSTRADES', 'ROOF-OUTER', 'ROOF-MIDDLE', 'ROOF-FUNNEL', 'ROOF-GLAZING', 'MAST', 'SITE-TREES', 'SITE-CARS', 'SITE-PEOPLE']
    lib = R.library(low=True)
    tree = []
    stats = {}
    for tg in order:
        dd = {k: trimesh.util.concatenate(v) for k, v in BANDS.get(tg, {}).items()}
        items = [(c, Tm) for t_, c, Tm in ITEMS if t_ == tg]
        if not dd and not items: continue
        tree.append((tg, dd, items)); stats[tg] = sum(len(m.faces) for m in dd.values())
    p = os.path.join(OUT, 'titik-temu-v4.dae')
    ng, nt, texs = dae_su.export(None, lib, None, p, False, bands=tree)
    print('dae geometries', ng, 'triangles', nt, 'MB', round(os.path.getsize(p) / 1e6, 1))
    print(json.dumps(stats))
    # GLB (for renders): one node per tag+material
    sc = trimesh.Scene()
    for tg, dd, items in tree:
        for k, m in dd.items():
            md = R.MATS[k]; h = md['color'].lstrip('#') if md.get('color') else 'cccccc'
            col = [int(h[j:j + 2], 16) for j in (0, 2, 4)] + [int(255 * md['alpha'])]
            mm_ = m.copy(); mm_.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, (1, 0, 0))); mm_.visual = trimesh.visual.ColorVisuals(mm_, face_colors=np.tile(col, (len(mm_.faces), 1)))
            sc.add_geometry(mm_, node_name=f'{tg}|{k}', geom_name=f'{tg}|{k}')
    sc.export(os.path.join(OUT, 'titik-temu-v4.glb'))
    rb = ['# Titik Temu v4: make one SketchUp tag per top-level group (run once in Window > Ruby Console after File > Import)',
          'model = Sketchup.active_model', "model.start_operation('Titik Temu tags', true)",
          'root = model.entities.grep(Sketchup::Group).find { |g| g.name =~ /Titik Temu/ } || model.entities.grep(Sketchup::ComponentInstance).find { |g| g.name =~ /Titik Temu/ }',
          'ents = root ? (root.respond_to?(:definition) ? root.definition.entities : root.entities) : model.entities',
          'ents.each do |e|', '  next unless e.is_a?(Sketchup::Group) || e.is_a?(Sketchup::ComponentInstance)',
          '  nm = e.name.to_s.empty? ? e.definition.name : e.name', '  next if nm.empty?',
          '  tag = model.layers[nm] || model.layers.add(nm)', '  e.layer = tag', 'end',
          "['ROOF-OUTER','ROOF-MIDDLE','ROOF-FUNNEL','ROOF-GLAZING'].each { |n| (model.layers[n] || model.layers.add(n)).folder = nil rescue nil }",
          'model.commit_operation', "puts 'Titik Temu v4: tags created for ' + ents.count.to_s + ' groups'"]
    open(os.path.join(OUT, 'make_tags.rb'), 'w').write('\n'.join(rb) + '\n')
    return p


def render_glb():
    """textured GLB with components for Cycles renders (v3 render_model materials)"""
    import render_model as R
    if not BANDS:
        M.build(); site(); building()
    groups = {}
    for tg, d_ in BANDS.items():
        for k, ms in d_.items(): groups.setdefault(k, []).extend(ms)
    groups = {k: trimesh.util.concatenate(v) for k, v in groups.items()}
    inst = [(c, Tm) for t_, c, Tm in ITEMS]
    p = os.path.join(OUT, 'titik-temu-v4-render.glb')
    R.export_glb(groups, R.library(), inst, p)
    print('render glb', round(os.path.getsize(p) / 1e6, 1), 'MB')
    return p

if __name__ == '__main__':
    if 'render' in sys.argv: render_glb()
    else: run()

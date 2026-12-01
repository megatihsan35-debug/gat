"""v4 structural exploded axonometric: foundations + GF slab | GF columns + cores | L1 floor (slab 150, beams, THE TRUSS in
bronze) | L2 | roof. python3 v4/explode4.py -> out/model/titik-temu-v4-structure.glb (+ labels json for the board)"""
import os, sys, math, json
import numpy as np, trimesh
from shapely.geometry import Point, LineString
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'v3'))
import plan4 as M, plans4 as PL, model4 as MD, rings as RG
from plan4 import P, d, g, C, RING, FFL
OFF = dict(BASE=0.0, GF=9.0, L1=9.0, L2=19.0, ROOF=30.0)
B = {}
def put(band, mat, m):
    if m is None or not len(m.faces): return
    m = m.copy(); m.apply_translation((0, 0, OFF[band])); B.setdefault(mat, []).append(m)

def run():
    M.build()
    GF, L1, L2 = FFL['GF'], FFL['L1'], FFL['L2']
    put('BASE', 'Concrete', MD.extrude(M.disc(M.R_OR1), GF - 0.15, GF))
    for rr in RING.values():
        put('BASE', 'Concrete', MD.extrude(M.ann(rr - 0.15, rr + 0.15), GF - 0.75, GF - 0.15))
    for rk, b, x, y, dia in M.columns('GF'):
        put('BASE', 'Concrete', MD.extrude(Point(x, y).buffer(0.6, cap_style=3), GF - 1.5, GF - 0.75))
        for dx in (-0.35, 0.35):
            q = np.array([x, y]) + d(b) * dx
            put('BASE', 'Concrete', MD.cyl(q, 0.15, GF - 6.0, GF - 1.5, 8))
    # each floor plate is shown with the columns + core walls that hold it up (hanging under it)
    for fl, band, z0, ztop in (('GF', 'L1', GF, lambda p: L1 - M.SLAB), ('L1', 'L2', L1, None), ('L2', 'ROOF', L2, None)):
        for rk, b, x, y, dia in M.columns(fl):
            if fl == 'L1' and not (rk in 'ABC' and MD.PL_in_l2(b + 0.1) and MD.PL_in_l2(b - 0.1)): band_c = 'ROOF'
            else: band_c = band
            if fl == 'L2' and not (MD.PL_in_l2(b + 0.1) or MD.PL_in_l2(b - 0.1)): continue
            if fl == 'GF': top = L1 - M.BEAM_RING
            elif fl == 'L1': top = (L2 - M.BEAM_RING) if (rk in 'ABC' and MD.PL_in_l2(b + 0.1) and MD.PL_in_l2(b - 0.1)) else min(MD.roof_under((x, y)), L1 + 6.0)
            else: top = min(MD.roof_under((x, y)), L2 + 4.0)
            put(band_c, 'Concrete', MD.cyl((x, y), dia / 2, z0, top, 12))
        for t, kind, data in PL.floor_walls(fl):
            if t != 'RC': continue
            gm = PL.wall_poly(kind, data, t)
            top = (L1 - M.SLAB) if fl == 'GF' else ((L2 - M.SLAB) if fl == 'L1' else L2 + 3.6)
            put(band, 'Concrete', MD.extrude(gm, z0, top))
    # floors + beams
    plaza = M.sector(g(9), g(11), 10, 40)
    walk = unary_union([LineString([P(M.R_IR1 - 0.05, M.bc(k)), P(M.R_OR0 + 0.05, M.bc(k))]).buffer(M.WALK_W / 2, cap_style=2) for k in M.GATES.values()])
    outer = M.ann(M.R_OR0, M.R_OR1).difference(plaza).union(M.sector(g(9), g(11), M.R_OR0, M.R_DECK).difference(M.chord_cut(g(9), g(11), RING['F']).difference(M.disc(M.R_OR0 + 0.01)))).union(M.sector(g(9), g(11), M.R_OR0, 26.0).intersection(M.chord_cut(g(9), g(11), RING['F'])))
    l1 = unary_union([M.ann(M.R_ARC0, M.R_IR1), M.ann(M.R_BG0, M.R_BG1), outer, walk])
    l2 = unary_union([M.sector(g(k), g(k) + M.DB, M.R_ARC0, M.R_IR1) for k in M.L2_BAYS])
    for band, z, region in (('L1', L1, l1), ('L2', L2, l2)):
        put(band, 'Concrete', MD.extrude(region, z - M.SLAB, z))
        for rk, rr in RING.items():
            if band == 'L2' and rk not in 'ABC': continue
            dep = M.BEAM_EDGE if rk == 'F' else M.BEAM_RING
            ring = M.ann(rr - 0.15, rr + 0.15).intersection(region.buffer(0.2))
            if rk in 'EF': ring = ring.difference(M.sector(g(9) + 0.5, g(11) - 0.5, 20, 30))
            put(band, 'Concrete', MD.extrude(ring, z - dep, z - M.SLAB))
        for b in M.GRIDS:
            ln = LineString([P(M.R_ARC0, b), P(M.R_OR1, b)]).buffer(0.15, cap_style=2).intersection(region)
            put(band, 'Concrete', MD.extrude(ln, z - M.BEAM_R, z - M.SLAB))
    # the medium span (bronze)
    p0, p1 = M.TRUSS['p0'], M.TRUSS['p1']; D_ = M.TRUSS['depth']; n = M.TRUSS['panels']
    zb, zt = L1 + 0.125, L1 + D_ - 0.125
    pts = [p0 + (p1 - p0) * i / n for i in range(n + 1)]
    for z in (zb, zt): put('L1', 'Bronze-Anodised', MD.bar((*p0, z), (*p1, z), 0.25))
    for p in pts: put('L1', 'Bronze-Anodised', MD.bar((*p, zb), (*p, zt), 0.15))
    for i in range(n):
        a, b_ = pts[i], pts[i + 1]
        put('L1', 'Bronze-Anodised', MD.bar((*a, zt), (*b_, zb), 0.15) if i < n / 2 else MD.bar((*a, zb), (*b_, zt), 0.15))
    for b in M.RADIAL_TRUSSES:
        r0, r1 = M.RT['r0'], M.RT['r1']; ztp = L1 - M.SLAB
        zbot = lambda r: ztp - (M.RT['d_root'] + (M.RT['d_tip'] - M.RT['d_root']) * (r - r0) / (r1 - r0))
        put('L1', 'Bronze-Anodised', MD.bar((*P(r0, b), ztp - 0.1), (*P(r1, b), ztp - 0.1), 0.2))
        put('L1', 'Bronze-Anodised', MD.bar((*P(r0, b), zbot(r0) + 0.1), (*P(r1, b), zbot(r1) + 0.1), 0.2))
        for i in range(13):
            r = r0 + (r1 - r0) * i / 12
            put('L1', 'Bronze-Anodised', MD.bar((*P(r, b), ztp - 0.1), (*P(r, b), zbot(r) + 0.1), 0.12))
            if i < 12:
                ra = r0 + (r1 - r0) * (i + 1) / 12
                put('L1', 'Bronze-Anodised', MD.bar((*P(r, b), zbot(r) + 0.1), (*P(ra, b), ztp - 0.1), 0.12))
    for b in (g(9), g(11)):
        put('L1', 'Bronze-Anodised', MD.cyl(P(RING['F'], b), 0.24, GF, L1 - M.BEAM_EDGE, 16))
    # roof: three tiers as light surfaces + radial rafters
    for k in range(M.NB):
        b0, b1 = g(k), g(k) + M.DB
        if k not in M.GATES.values():
            put('ROOF', 'Glass-Opal', MD.surface(M.T_OUT[0], M.T_OUT[1], b0, b1, RG.out_top, 0.08))
            put('ROOF', 'Glass-Opal', MD.surface(M.T_MID[0], M.T_MID[1], b0, b1, RG.mid_top, 0.08))
        put('ROOF', 'Glass-Opal', MD.surface(M.R_OC, M.R_FUN, b0, b1, RG.fun_top, 0.08, nr=8))
    for b in M.GRIDS:
        for (r0, r1, f) in ((M.T_OUT[0], M.T_OUT[1], RG.out_top), (M.T_MID[0], M.T_MID[1], RG.mid_top), (M.R_OC + 0.3, M.R_FUN, RG.fun_top)):
            a = (*P(r0, b), float(f(P(r0, b))) + M.DZ - 0.4); c = (*P(r1, b), float(f(P(r1, b))) + M.DZ - 0.4)
            put('ROOF', 'Steel-Dark', MD.bar(a, c, 0.3))
    put('ROOF', 'Steel-Dark', MD.cyl(C, 0.15, GF, M.MAST_TOP, 10))
    import render_model as R
    groups = {k: trimesh.util.concatenate(v) for k, v in B.items()}
    p = os.path.join(MD.OUT, 'titik-temu-v4-structure.glb'); R.export_glb(groups, {}, [], p)
    # anchor points for board labels (3D, after the offsets)
    lab = dict(BASE=(P(28, 210), GF - 1.0 + OFF['BASE']), GF=(P(26.5, 225), GF + 2.0 + OFF['L1']), L1=(P(30, 210), L1 + OFF['L1']),
               L2=(P(18, 250), L2 + OFF['L2']), ROOF=(P(29, 210), 16.0 + OFF['ROOF']), TRUSS=((M.TRUSS['p0'] + M.TRUSS['p1']) / 2, L1 + 1.9 + OFF['L1']))
    json.dump({k: [float(v[0][0]), float(v[0][1]), float(v[1])] for k, v in lab.items()}, open(os.path.join(MD.OUT, 'structure_labels.json'), 'w'))
    print('wrote', p, round(os.path.getsize(p) / 1e6, 1), 'MB')

if __name__ == '__main__':
    run()

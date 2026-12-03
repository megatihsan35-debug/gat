"""v6 model checks (run after every change):
  doors open + have a leaf, every plan wall is there, every column top touches a beam / rafter / ring member,
  the level chunks stack exactly (nothing of a level pokes into the next level's slab or into the roof chunk),
  nothing of L1 goes through the roof, the fins and columns stop under the roof steel."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model6 as X, plan6 as M, plans6 as PL, trimesh, numpy as np
from shapely.geometry import LineString, Point
X.build(with_site=False)
bad = 0
def cat(lv, lays, skip=()):
    ms = [m for lay in lays for k, v in X.MESH[lv].get(lay, {}).items() if k not in skip for m in v if m is not None]
    return trimesh.util.concatenate(ms) if ms else None
for fl in ('GF', 'L1'):
    z0 = M.FFL[fl]
    solids = [trimesh.util.concatenate(ms) for lay in ('A-WALL', 'S-CORE') for k, ms in X.MESH[fl].get(lay, {}).items() if k != 'Lift-Steel']
    glass = cat(fl, ['A-GLAZ'], skip=('Mullion',)); mull = trimesh.util.concatenate(X.MESH[fl]['A-GLAZ']['Mullion']) if 'A-GLAZ' in X.MESH[fl] else None
    ops = X.openings(fl); doors = X.INST[fl].get('A-DOOR', [])
    blocked, noleaf = [], []
    for o in ops:
        p = np.array([[*o['p'], z0 + 1.2]])
        if any(m.contains(p)[0] for m in solids): blocked.append(o['room'] + ' ' + o['kind'])
        if glass is not None and glass.nearest.on_surface(p)[1][0] < 0.03: blocked.append(o['room'] + ' ' + o['kind'] + ' GLASS')
        if o['kind'] != 'OP' and not any(np.linalg.norm(Tm[:2, 3] - o['p']) < 0.02 for c, Tm in doors): noleaf.append(o['room'])
    cols = [(np.array([x, y]), dia / 2) for rk, b, x, y, dia in M.columns(fl)]
    miss = []
    for t, k, dd in PL.floor_walls(fl):
        if t == 'RAIL': continue
        ln = LineString(X.wall_line(k, dd))
        for f in np.linspace(0.05, 0.95, 10):
            c = np.array(ln.interpolate(f, normalized=True).coords[0])
            if any(np.linalg.norm(c - o['p']) < o['w'] / 2 + 0.06 for o in ops): continue
            if any(np.linalg.norm(c - cp) < r + 0.06 for cp, r in cols): continue
            q = np.array([[*c, z0 + 1.0]])
            if t == 'GL': ok = (glass is not None and glass.nearest.on_surface(q)[1][0] < 0.05) or (mull is not None and mull.nearest.on_surface(q)[1][0] < 0.08)
            else: ok = any(m.contains(q)[0] for m in solids)
            if not ok: miss.append((t, k, round(M.brg(c), 1), round(M.rad(c), 2)))
    # column tops: GF under the L1 beams, L1 under the roof steel (probe 3 cm above the top)
    above = []
    lvls = ['L1'] if fl == 'GF' else ['ROOF']
    for lv in lvls:
        for lay in ('S-SLAB', 'S-BEAM', 'S-TRUS', 'A-ROOF'):
            for k, ms in X.MESH[lv].get(lay, {}).items(): above += [m for m in ms if m is not None]
    abv = trimesh.util.concatenate(above)
    colm = trimesh.util.concatenate(X.MESH[fl]['S-COLS']['Concrete'])
    floating = []
    for rk, b, x, y, dia in M.columns(fl):
        v = colm.vertices; sel = np.hypot(v[:, 0] - x, v[:, 1] - y) < dia / 2 + 0.01
        top = v[sel][v[sel, 2] > v[sel, 2].max() - 0.6]; zt = float(top[:, 2].mean())     # centre of a (sloped) top
        gap = abv.nearest.on_surface([[x, y, zt + 0.001]])[1][0]
        if gap > 0.03: floating.append((rk, round(b, 1), round(zt, 3), round(gap, 3)))
    bad += len(blocked) + len(noleaf) + len(miss) + len(floating)
    print(fl, 'doors', len(ops), 'blocked', blocked, 'no leaf', noleaf, '| wall gaps', len(miss), miss[:12], '| columns not meeting', len(floating), floating[:12])
# GF chunk below the L1 slab soffit where L1 has a slab
top_slab = X.soffit('L1'); reg = X.slab('L1').buffer(-0.01); clash = []
for lay in ('A-WALL', 'S-CORE', 'A-FURN', 'A-FLOR', 'A-GLAZ', 'S-COLS'):
    for k, ms in X.MESH['GF'].get(lay, {}).items():
        for m in ms:
            if m is None: continue
            v = m.vertices[m.vertices[:, 2] > top_slab + 0.002]
            n = sum(1 for p in v[:: max(1, len(v) // 400)] if reg.contains(Point(p[0], p[1])))
            if n: clash.append((lay, k, n))
bad += len(clash); print('GF -> L1: elements poking into the L1 slab:', clash)
# L1 chunk must stay under the roof chunk: every L1 vertex below the roof underside as MODELLED (3 deg chords) + 2 mm
def chord_under(x, y):
    r = M.rad((x, y)); b = M.brg((x, y)); g0 = M.g(0); k = np.floor((b - g0) / X.STEP); b0 = g0 + k * X.STEP; b1 = b0 + X.STEP
    t = (b - b0) / X.STEP; zs = []
    for rr in (r - 0.02, r, r + 0.02):
        zs.append(X.roof_under(*M.P(rr, b0)) * (1 - t) + X.roof_under(*M.P(rr, b1)) * t)
    return max(zs)
clash = []
for lay, mats in X.MESH['L1'].items():
    if lay in ('S-SLAB', 'S-BEAM', 'L-WATR'): continue
    for k, ms in mats.items():
        for m in ms:
            if m is None: continue
            V = m.vertices[:: max(1, len(m.vertices) // 1500)]
            n = sum(1 for x, y, z in V if z > chord_under(x, y) + 0.002)
            if n: clash.append((lay, k, n))
for lay, its in X.INST['L1'].items():
    if lay != 'A-FINS': continue
    for comp, Tm in its:
        x, y, z = Tm[:3, 3]; zt = z + Tm[2, 2]
        if zt > X.roof_under(x, y) - X.RAFTER_D + 0.002: clash.append(('A-FINS', round(M.brg((x, y)), 1), round(zt, 2)))
bad += len(clash); print('L1 -> ROOF: elements through the roof:', clash[:10])
# the voids: nothing under the slot / the court except circulation (GF rooms) - plan check already covers rooms; here: no slab
slot = X.Dif(X.ring(M.R_BR1 + 0.05, M.R_SLOT1 - 0.05), X.U([X.link_polys().buffer(0.05), X.core_secs(M.R_BR1 - 0.3, M.R_MID + 0.3)]))
ov = X.slab('L1').intersection(slot).area
print('slab inside the slot void (m2):', round(ov, 3)); bad += ov > 0.01
print('TOTAL PROBLEMS', bad)

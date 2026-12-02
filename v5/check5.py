"""v5 model checks: doors open + leaf, every plan wall present, columns meet beams / slabs, level chunks stack exactly."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model5 as X, plan5 as M, plans5 as PL, trimesh, numpy as np
from shapely.geometry import LineString, Point
X.build()
bad = 0
for fl in ('GF', 'L1', 'L2'):
    z0 = M.FFL[fl]
    solids = [trimesh.util.concatenate(ms) for lay in ('A-WALL', 'S-CORE') for k, ms in X.MESH[fl].get(lay, {}).items() if k != 'Lift-Steel']
    glass = trimesh.util.concatenate(X.MESH[fl]['A-GLAZ']['Glass']) if 'A-GLAZ' in X.MESH[fl] else None
    mull = trimesh.util.concatenate(X.MESH[fl]['A-GLAZ']['Mullion']) if 'A-GLAZ' in X.MESH[fl] else None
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
    # columns: top must touch a beam / slab / the roof (probe 3 cm above the top centre)
    nxt = {'GF': 'L1', 'L1': 'L2'}.get(fl)
    above = []
    for lv in ([nxt] if nxt else []) + ['ROOF']:
        for lay in ('S-SLAB', 'S-BEAM', 'A-ROOF', 'A-ROOF-GLAZ'):
            for k, ms in X.MESH[lv].get(lay, {}).items(): above += [m for m in ms if m is not None]
    abv = trimesh.util.concatenate(above)
    colm = trimesh.util.concatenate(X.MESH[fl]['S-COLS']['Concrete'])
    floating = []
    for rk, b, x, y, dia in M.columns(fl):
        # top of this column = highest vertex near its centre line
        v = colm.vertices; sel = np.hypot(v[:, 0] - x, v[:, 1] - y) < dia / 2 + 0.01
        zt = v[sel, 2].max()
        gap = abv.nearest.on_surface([[x, y, zt + 0.001]])[1][0]
        if gap > 0.03: floating.append((rk, round(b, 1), round(zt, 3), round(gap, 3)))
    bad += len(blocked) + len(noleaf) + len(miss) + len(floating)
    print(fl, 'doors', len(ops), 'blocked', blocked, 'no leaf', noleaf, '| wall gaps', len(miss), miss[:12], '| columns not meeting', len(floating), floating[:12])
# chunk stacking: everything of a level (except stairs / columns / double-height walls that rise into the void) below the next slab
for lo, hi in (('GF', 'L1'), ('L1', 'L2')):
    top_slab = X.soffit(hi)
    clash = []
    for lay in ('A-WALL', 'S-CORE', 'A-FURN', 'A-FLOR'):
        for k, ms in X.MESH[lo].get(lay, {}).items():
            for m in ms:
                if m is None: continue
                # any vertex above the next slab soffit that lies INSIDE the next slab footprint = overlap
                v = m.vertices[m.vertices[:, 2] > top_slab + 0.002]
                if len(v) == 0: continue
                reg = X.slab(hi)
                n = sum(1 for p in v[:: max(1, len(v) // 400)] if reg.buffer(-0.01).contains(Point(p[0], p[1])))
                if n: clash.append((lay, k, n))
    bad += len(clash)
    print(lo, '->', hi, 'elements poking into the', hi, 'slab:', clash)
print('TOTAL PROBLEMS', bad)

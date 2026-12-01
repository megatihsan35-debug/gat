"""v4 elevations (S, E, N, W) 1:200 -> DXF, A1 sheet 2 x 2.
Orthographic projection of the radial model: GF columns on ring F, the GF wall behind the verandah, the L1 edge beam,
the fin facade (open at the gates), the Laman Temu truss facade, the three roof tiers on the wave, clerestories, mast.
python3 v4/elev4.py -> v4/out/cad/TT4-A-301-ELEVATIONS.dxf"""
import os, sys, math
import numpy as np
from shapely.geometry import Point, Polygon, LineString
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import plan4 as M
import cad4 as K
import terrain4 as T
import rings as RG
from plan4 import P, d, tdir, g, C, RING, FFL
from sections4 import Sec, zf
OUT = os.path.join(HERE, 'out', 'cad')
S = 200
VIEWS = [('SOUTH', np.array([0.0, 1.0]), 'FROM THE MAIN ROAD + STADIUM'), ('EAST', np.array([-1.0, 0.0]), 'FROM JALAN IBRAHIM + THE RIVER'),
         ('NORTH', np.array([0.0, -1.0]), 'FROM THE ISTANA HILL PATH'), ('WEST', np.array([1.0, 0.0]), 'FROM THE DRIVE + PARKING')]

def elevation(msp, name, v, x0, y0):
    right = np.array([v[1], -v[0]])
    sec = Sec(msp, 0.0, y0, name)
    def xp(p): return float(np.dot(np.asarray(p) - C, right)) + x0
    def front(b): return float(np.dot(d(b), -v)) > 0.02
    toward = -v
    # ---- ground along a line 30 m in front of C (DEM), with the plaza and drive levels
    pts = []
    for u in np.arange(-62, 62.1, 0.5):
        q = C + right * u + toward * 24.0
        r = M.rad(q); b = M.brg(q)
        z = float(T.rl(*q))
        if r < M.R_OR1 + 1.0: z = 3.0
        if M.PLAZA_B[0] <= b <= M.PLAZA_B[1] and 26.5 <= r <= M.boundary_r(b): z = M.plaza_level(r) if r >= 34 else 3.3
        pts.append((u + x0, z))
    sec.poly(pts, 'A-SECT-GRND', closed=False)
    sec.poly(pts + [(pts[-1][0], -3.0), (pts[0][0], -3.0)], 'A-SECT-GRND', fill=True, pattern='EARTH', pscale=70)
    bs = [b for b in np.arange(0.25, 360, 0.5) if front(b)]
    gate_bays = set(M.GATES.values())
    def kind(b):
        k = int(((b - g(0)) % 360) // M.DB)
        return 'gate' if k in gate_bays else ('plaza' if k in M.PLAZA else 'wall')
    # ---- GF wall at R23 behind the verandah (soffit at the L1 edge-beam underside), gates as openings
    zt = FFL['L1'] - M.BEAM_EDGE
    for k in range(M.NB):
        b0, b1 = g(k), g(k) + M.DB
        if not (front(b0) or front(b1)): continue
        kk = kind(M.bc(k))
        xa, xb = xp(P(M.R_GF, b0)), xp(P(M.R_GF, b1))
        if kk == 'wall':
            sec.poly([(xa, FFL['GF']), (xb, FFL['GF']), (xb, zt), (xa, zt)], 'A-ELEV-FINE')
            # door / window rhythm on the GF wall: a head line + a window band
            sec.line(xa, FFL['GF'] + 2.4, xb, FFL['GF'] + 2.4, 'A-ELEV-FINE')
        else:
            sec.poly([(xa, FFL['GF']), (xb, FFL['GF']), (xb, zt), (xa, zt)], 'A-ELEV-OTLN', fill=True, pattern='ANSI31', pscale=50)
    # ---- GF columns on ring F (in front), L1 edge beam band, verandah slab edge
    for b in M.GRIDS:
        if not front(b) or ('F', b % 360) in {(a, bb % 360) for a, bb in M.OMIT_COLS}: continue
        x = xp(P(RING['F'], b))
        w = 0.2 * abs(float(np.dot(tdir(b), right))) + 0.2 * abs(float(np.dot(d(b), right)))
        sec.poly([(x - 0.2, FFL['GF']), (x + 0.2, FFL['GF']), (x + 0.2, zt), (x - 0.2, zt)], 'A-ELEV-OTLN')
    edge = [(xp(P(RING['F'], b)), 0) for b in bs]
    xs = [xp(P(RING['F'], b)) for b in bs]
    if xs:
        sec.poly([(min(xs), zt), (max(xs), zt), (max(xs), FFL['L1']), (min(xs), FFL['L1'])], 'A-ELEV-OTLN')
        sec.poly([(min(xs) - 0.3, FFL['GF']), (max(xs) + 0.3, FFL['GF']), (max(xs) + 0.3, FFL['GF'] - 0.3), (min(xs) - 0.3, FFL['GF'] - 0.3)], 'A-ELEV-OTLN')
    # ---- fins (front half), open at gates and on the truss facade
    for b in np.arange(0.75, 360, 1.5):
        if not front(b) or kind(b) != 'wall': continue
        x = xp(P(RING['F'] + 0.25, b))
        top = float(RG.out_under(P(RING['F'], b))) + M.DZ
        sec.line(x, FFL['L1'], x, top, 'A-ELEV-FINE')
    # gates at L1: the walkway landing seen through the open fins
    for gk, k in M.GATES.items():
        b0, b1 = g(k), g(k) + M.DB
        if not (front(M.bc(k))): continue
        xa, xb = xp(P(RING['F'], b0)), xp(P(RING['F'], b1))
        top = float(RG.out_under(P(RING['F'], M.bc(k)))) + M.DZ
        sec.line(xa, FFL['L1'] + 1.1, xb, FFL['L1'] + 1.1, 'A-ELEV-FINE')
        sec.text(f'{gk} GATE', (xa + xb) / 2, FFL['GF'] + 1.6, 1.8)
    # ---- Laman Temu facade truss + glass above
    p0, p1 = M.TRUSS['p0'], M.TRUSS['p1']
    if front(g(10)):
        D = M.TRUSS['depth']; n = M.TRUSS['panels']
        xa, xb = xp(p0), xp(p1)
        zb, ztp = FFL['L1'], FFL['L1'] + D
        sec.poly([(xa, zb), (xb, zb), (xb, zb + 0.25), (xa, zb + 0.25)], 'S-TRUS', fill=True)
        sec.poly([(xa, ztp - 0.25), (xb, ztp - 0.25), (xb, ztp), (xa, ztp)], 'S-TRUS', fill=True)
        for i in range(n + 1):
            x = xa + (xb - xa) * i / n
            sec.poly([(x - 0.075, zb), (x + 0.075, zb), (x + 0.075, ztp), (x - 0.075, ztp)], 'S-TRUS')
        for i in range(n):
            xl, xr = xa + (xb - xa) * i / n, xa + (xb - xa) * (i + 1) / n
            if i < n / 2: sec.line(xl, ztp, xr, zb, 'S-TRUS')
            else: sec.line(xl, zb, xr, ztp, 'S-TRUS')
        top = float(RG.out_under(P(RING['F'], g(10)))) + M.DZ
        for i in range(9):
            x = xa + (xb - xa) * i / 8; sec.line(x, ztp, x, top, 'A-ELEV-GLAZ')
        # deck + radial trusses
        dk = [xp(P(M.R_DECK, b)) for b in np.linspace(g(9), g(11), 30)]
        sec.poly([(min(dk), FFL['L1'] - 0.15), (max(dk), FFL['L1'] - 0.15), (max(dk), FFL['L1']), (min(dk), FFL['L1'])], 'A-ELEV-OTLN')
        sec.line(min(dk), FFL['L1'] + 1.1, max(dk), FFL['L1'] + 1.1, 'A-ELEV-FINE')
        for b in M.RADIAL_TRUSSES:
            xa2, xb2 = xp(P(RING['F'], b)), xp(P(M.R_DECK, b))
            sec.poly([(xa2, FFL['L1'] - 0.15), (xb2, FFL['L1'] - 0.15), (xb2, FFL['L1'] - 0.55), (xa2, FFL['L1'] - 1.05)], 'S-TRUS')
        sec.mtext('LAMAN TEMU TRUSS 13.7 M', (xa + xb) / 2, FFL['L1'] + D + 0.9, 1.8, 12.0, layer='A-ANNO-NOTE')
    # ---- roof tiers: fascia bands of the three tiers on the front half + clerestory glass
    def rim(rr, ftop, thick):
        pts = [(xp(P(rr, b)), float(ftop(P(rr, b))) + M.DZ) for b in bs]
        if not pts: return
        pts.sort()
        sec.poly(pts + [(x, z - thick) for x, z in pts[::-1]], 'A-ELEV-OTLN', fill=True)
    rim(M.T_OUT[1], RG.out_top, 0.45)
    pts = [(xp(P(21.2, b)), float(RG.mid_top(P(21.2, b))) + M.DZ) for b in bs]; pts.sort()
    sec.poly(pts + [(x, z - RG.MID_T) for x, z in pts[::-1]], 'A-ELEV-OTLN', fill=True)
    for b in bs[::4]:
        x = xp(P(21.0, b)); zo = float(RG.out_top(P(21.0, b))) + M.DZ; zm = float(RG.mid_under(P(21.0, b))) + M.DZ
        if zm > zo: sec.line(x, zo, x, zm, 'A-ELEV-GLAZ')
    pts = [(xp(P(M.R_FUN, b)), float(RG.fun_rim(b)) + M.DZ) for b in bs]; pts.sort()
    sec.poly(pts + [(x, z - RG.FUN_T) for x, z in pts[::-1]], 'A-ELEV-OTLN', fill=True)
    sec.poly([(x0 - 0.15, 20.0), (x0 + 0.15, 20.0), (x0 + 0.15, M.MAST_TOP), (x0 - 0.15, M.MAST_TOP)], 'A-ELEV-OTLN', fill=True)
    # ---- external stairs
    for key in ('E1', 'E2'):
        s_ = M.EXT[key]; O, a, n = M.ext_stair_frame(s_)
        if float(np.dot(a, right)) == 0 and False: continue
        u = 0.0; z = s_['z0']; pts = [(xp(O), z)]
        for t_, k_ in s_['seq']:
            if t_ == 'land': u += k_; pts.append((xp(O + a * u), z))
            else:
                for i in range(k_):
                    z -= s_['h']; pts.append((xp(O + a * u), z)); u += s_['go'] if i < k_ - 1 else 0; pts.append((xp(O + a * u), z))
        q = O + a * s_['L'] / 2
        if float(np.dot(q - C, -v)) > 5: sec.poly(pts, 'A-ELEV-FINE', closed=False)
    # ---- entourage + levels
    for u in (-30, -18, 9, 21, 33):
        sec.ins('Z-PERSON-ELEV' if u % 2 else 'Z-PERSON-ELEV2', x0 + u, 3.0 if abs(u) > 27 else FFL['GF'])
    for u in (-44, 42):
        q = C + right * u + toward * 24.0
        sec.ins('L-TREE-ELEV', x0 + u, float(T.rl(*q)), layer='L-PLNT')
    for z, nm in ((FFL['GF'], 'GF'), (FFL['L1'], 'L1'), (FFL['L2'], 'L2'), (M.MAST_TOP, 'MAST'), (0.0, 'ROAD DATUM')):
        sec.level(x0 - 58.0, z, zf(z), nm)
    for b in (M.bc(12), M.bc(21), M.bc(16), M.bc(2)):
        if front(b):
            z = float(RG.out_top(P(28.3, b))) + M.DZ
            sec.level(xp(P(28.3, b)) - 1.0, z + 0.6, zf(z), 'ROOF')
    return sec

def run():
    M.build()
    doc = K.new_doc(); msp = doc.modelspace()
    pos = [(0.0, 0.0), (140.0, 0.0), (0.0, -55.0), (140.0, -55.0)]
    for (nm, v, sub), (x0, y0) in zip(VIEWS, pos):
        elevation(msp, nm, v, x0, y0)
    lay = K.sheet(doc, 'A-301', 'A1', 'ELEVATIONS', 'SOUTH · EAST · NORTH · WEST', '1:200 @ A1', 'A-301')
    w, h = 400.0, 250.0
    cells = [(20 + 6 + w / 2, 594 - 12 - h / 2), (20 + 6 + w + 6 + w / 2 - 4, 594 - 12 - h / 2), (20 + 6 + w / 2, 594 - 12 - h - 4 - h / 2 + 12), (20 + 6 + w + 6 + w / 2 - 4, 594 - 12 - h - 4 - h / 2 + 12)]
    for i, ((nm, v, sub), (x0, y0), (cx, cy)) in enumerate(zip(VIEWS, pos, cells)):
        hh = h if i < 2 else h - 24
        K.viewport(lay, cx, cy, w - 4, hh, (x0 - 10.0) * 1000, (y0 + 14.0) * 1000, S)
        K.dwg_title(lay, (cx - w / 2 + 10, cy - hh / 2 + 12), str(i + 1), 'A-301', f'{nm} ELEVATION', f'1:200 · {sub}')
    doc.set_modelspace_vport(height=140000, center=(70000, -20000))
    p = os.path.join(OUT, 'TT4-A-301-ELEVATIONS.dxf'); doc.saveas(p); print('wrote', p)

if __name__ == '__main__':
    run()

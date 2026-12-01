"""v4 sections A-A (Laman Temu axis 152.7 / 332.7) and B-B (core A 62.7 / Tengah gate 242.7) -> DXF, 1:200.
Model space: X = distance along the section from C (mm, + towards the first bearing), Y = RL (mm). A at Y 0, B at Y -60 m.
Cut elements solid (A-SECT-CUT + A-SECT-PATT), ground with earth hatch, elements beyond in light line (A-SECT-BYND),
the inside of the court seen beyond, people, trees, stadium / river context.
python3 v4/sections4.py -> v4/out/cad/TT4-A-201-SECTIONS.dxf"""
import os, sys, math
import numpy as np
from shapely.geometry import Polygon, LineString, Point, box
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import plan4 as M
import cad4 as K
import terrain4 as T
from plan4 import P, d, tdir, g, C, RING, FFL
from cad4 import text, mtext
import rings as RG
OUT = os.path.join(HERE, 'out', 'cad')
S = 200
SL = M.SLAB
L1S, L2S = FFL['L1'] - SL, FFL['L2'] - SL           # slab soffits

class Sec:
    def __init__(self, msp, b, y0, name):
        self.msp, self.b, self.y0, self.name = msp, b, y0, name
    def X(self, x, z): return (x * 1000.0, (z + self.y0) * 1000.0)
    def cut(self, x0, x1, z0, z1, layer='A-SECT-CUT', fill=True, pattern='SOLID', pscale=1.0):
        a, b_ = min(x0, x1), max(x0, x1)
        pts = [self.X(a, z0), self.X(b_, z0), self.X(b_, z1), self.X(a, z1)]
        self.msp.add_lwpolyline(pts, close=True, dxfattribs=dict(layer=layer))
        if fill:
            h = self.msp.add_hatch(color=256, dxfattribs=dict(layer='A-SECT-PATT'))
            if pattern != 'SOLID': h.set_pattern_fill(pattern, scale=pscale)
            h.paths.add_polyline_path(pts, is_closed=True)
    def poly(self, pts, layer='A-SECT-CUT', fill=False, closed=True, pattern='SOLID', pscale=1.0, hl='A-SECT-PATT'):
        q = [self.X(x, z) for x, z in pts]
        self.msp.add_lwpolyline(q, close=closed, dxfattribs=dict(layer=layer))
        if fill:
            h = self.msp.add_hatch(color=256, dxfattribs=dict(layer=hl))
            if pattern != 'SOLID': h.set_pattern_fill(pattern, scale=pscale)
            h.paths.add_polyline_path(q, is_closed=True)
    def line(self, x0, z0, x1, z1, layer='A-SECT-BYND', **kw):
        self.msp.add_line(self.X(x0, z0), self.X(x1, z1), dxfattribs=dict(layer=layer, **kw))
    def text(self, s, x, z, h=2.0, layer='A-ANNO-TEXT', align='MIDDLE_CENTER', rot=0.0, style='TT'):
        text(self.msp, s, self.X(x, z), h * S, layer, align=align, rot=rot, style=style)
    def mtext(self, s, x, z, h=2.0, w=8.0, attach=5, layer='A-ANNO-TEXT'):
        mtext(self.msp, s, self.X(x, z), h * S, width=w * 1000, attach=attach, layer=layer)
    def ins(self, name, x, z, sx=1.0, layer='Z-PEOP'):
        self.msp.add_blockref(name, self.X(x, z), dxfattribs=dict(layer=layer, xscale=sx))
    def level(self, x, z, label, name=''):
        r = self.msp.add_blockref('LEVEL-SECT', self.X(x, z), dxfattribs=dict(layer='A-FLOR-LEVL', xscale=S, yscale=S))
        r.add_auto_attribs(dict(LEVEL=label, NAME=name))

def zf(z): return ('+' if z > 1e-6 else ('±' if abs(z) < 1e-6 else '-')) + f'{abs(z):.3f}'

def rooms_at(fl, beta):
    out = []
    for r in M.ROOMS:
        if r['fl'] != fl: continue
        b0, b1 = r['b0'], r['b1']
        bb = beta
        while bb < b0: bb += 360
        while bb > b0 + 360: bb -= 360
        if b0 <= bb <= b1: out.append(r)
    return out

def core_at(beta):
    for c in M.CORE.values():
        bb = beta
        while bb < c['b0']: bb += 360
        while bb > c['b0'] + 360: bb -= 360
        if c['b0'] <= bb <= c['b1']: return c, bb
    return None, None

def in_bays(beta, ks):
    k = int(((beta - g(0)) % 360) // M.DB)
    return k in ks

def bay_of(beta): return int(((beta - g(0)) % 360) // M.DB)

def ground(sec, sgn, beta, rmax):
    """ground profile along one half: returns [(r, z)] from R26.5 to rmax"""
    pts = []
    for r in np.arange(M.R_OR1, rmax + 0.01, 0.5):
        z = float(T.rl(*P(r, beta)))
        if M.PLAZA_B[0] <= beta <= M.PLAZA_B[1] and r <= M.boundary_r(beta) - 0.3:
            z = M.plaza_level(r) if r >= 34.0 else 3.3
        elif r <= 30.0: z = max(z, 3.0) if z > 2.6 else z
        dr = M.drive_line().distance(Point(P(r, beta)))
        if dr <= M.DRIVE_W / 2 + 0.01 or any(p.contains(Point(P(r, beta))) for _, p in M.PARK) or M.YARD.contains(Point(P(r, beta))):
            z = 3.0
        pts.append((r, z))
    return pts

def draw_half(sec, sgn, beta):
    """everything cut on the half-line at bearing beta (x = sgn * r)"""
    X = lambda r: sgn * r
    look = beta - 7.5 * sgn                      # grid line beyond
    k = bay_of(beta)
    gate = k in M.GATES.values(); plaza = k in M.PLAZA
    # --- GF slab, court, pool, verandah
    sec.cut(X(M.R_POOL), X(M.R_OR1), FFL['GF'] - 0.15, FFL['GF'])
    sec.cut(X(0.15), X(M.R_POOL), 2.7, 2.85)                                    # pool floor
    sec.cut(X(M.R_POOL), X(M.R_POOL + 0.2), 2.7, FFL['GF'])                      # pool kerb wall
    sec.line(X(0.15), 3.1, X(M.R_POOL), 3.1, 'L-WATR')
    # ground beams on the rings (cut), pile caps + piles beyond (dashed)
    for rk, rr in RING.items():
        sec.cut(X(rr - 0.15), X(rr + 0.15), FFL['GF'] - 0.75, FFL['GF'] - 0.15)
        if (rk, look % 360) in M.OMIT_COLS or (rk, round(look % 360, 1)) in {(a, round(b % 360, 1)) for a, b in M.OMIT_COLS}: continue
        xr = X(rr * math.cos(math.radians(7.5)))
        sec.poly([(xr - 0.6, FFL['GF'] - 0.75), (xr + 0.6, FFL['GF'] - 0.75), (xr + 0.6, FFL['GF'] - 1.65), (xr - 0.6, FFL['GF'] - 1.65)], 'S-FNDN')
        for dx in (-0.35, 0.35):
            sec.line(xr + dx - 0.15, FFL['GF'] - 1.65, xr + dx - 0.15, FFL['GF'] - 5.5, 'S-FNDN'); sec.line(xr + dx + 0.15, FFL['GF'] - 1.65, xr + dx + 0.15, FFL['GF'] - 5.5, 'S-FNDN')
    # --- GF walls (cut) up to the L1 slab soffit
    for r in rooms_at('GF', beta):
        for rr, t in ((r['r0'], r['walls']['i']), (r['r1'], r['walls']['o'])):
            if t is None: continue
            th = M.WALL_T[t]; top = L1S
            if t == 'GL':
                sec.cut(X(rr - 0.05), X(rr + 0.05), FFL['GF'], top - 0.05, fill=False)
                sec.line(X(rr), FFL['GF'], X(rr), top, 'A-SECT-CUT')
                sec.cut(X(rr - 0.08), X(rr + 0.08), FFL['GF'] + 2.7, FFL['GF'] + 2.85)
            else:
                sec.cut(X(rr - th / 2), X(rr + th / 2), FFL['GF'], top)
    c, bb = core_at(beta)
    if c: draw_core_cut(sec, sgn, c, bb)
    # --- L1 slabs (+ ring beams)
    F = RING['F']
    spans = [(M.R_ARC0, M.R_IR1), (M.R_BG0, M.R_BG1)]
    if plaza:
        chord_r = M.TRUSS['mid_r'] / math.cos(math.radians(beta - g(10)))
        spans.append((M.R_OR0, M.R_DECK))
    else:
        spans.append((M.R_OR0, M.R_OR1))
    if gate: spans.append((M.R_IR1, M.R_BG0)); spans.append((M.R_BG1, M.R_OR0))
    for a, b_ in spans: sec.cut(X(a), X(b_), L1S, FFL['L1'])
    for rk, rr in RING.items():
        dep = M.BEAM_EDGE if rk == 'F' else M.BEAM_RING
        if plaza and rk in 'EF': continue
        sec.cut(X(rr - 0.15), X(rr + 0.15), FFL['L1'] - dep, L1S)
    sec.cut(X(M.R_ARC0 - 0.0), X(M.R_ARC0 + 0.3), FFL['L1'] - M.BEAM_EDGE, L1S)
    # balustrades: court edge, bridge edges (not on walkways), deck edge
    for rr, side in ((M.R_ARC0, 1),) + (() if gate else ((M.R_IR1, -1), (M.R_BG0, 1), (M.R_BG1, -1))):
        sec.line(X(rr + 0.05 * side), FFL['L1'], X(rr + 0.05 * side), FFL['L1'] + 1.1, 'A-SECT-MBND')
        sec.line(X(rr), FFL['L1'] + 1.1, X(rr + 0.1 * side), FFL['L1'] + 1.1, 'A-SECT-MBND')
    if gate:
        for rr in (M.R_IR1, M.R_BG0, M.R_BG1, M.R_OR0): pass
    # --- L1 walls (cut)
    for r in rooms_at('L1', beta):
        edges = [(r['r0'], r['walls']['i']), (r['r1'], r['walls']['o'])]
        if r['key'] == 'L12': edges = [(M.R_OR0, 'GL'), (chord_r, 'TRUSS')]
        for rr, t in edges:
            if t is None: continue
            l2 = in_bays(beta, M.L2_BAYS) and rr <= M.R_IR1 + 0.01
            top = L2S if l2 else float(RG.roof_under_at(P(rr - 0.1 * (1 if rr > 15 else -1), beta)) + M.DZ)
            if t == 'TRUSS':
                # facade truss cut at mid panel: top + bottom chords SHS 250, vertical post
                for zc in (FFL['L1'] + 0.125, FFL['L1'] + M.TRUSS['depth'] - 0.125):
                    sec.cut(X(rr - 0.125), X(rr + 0.125), zc - 0.125, zc + 0.125, 'S-TRUS')
                sec.line(X(rr), FFL['L1'] + 0.25, X(rr), FFL['L1'] + M.TRUSS['depth'] - 0.25, 'S-TRUS')
                sec.cut(X(rr - 0.04), X(rr + 0.04), FFL['L1'] + M.TRUSS['depth'], top, fill=False)
                sec.line(X(rr), FFL['L1'], X(rr), top, 'A-ELEV-GLAZ')
                continue
            th = M.WALL_T.get(t, 0.1)
            if t in ('GL', 'RAIL'):
                if t == 'RAIL':
                    sec.line(X(rr), FFL['L1'], X(rr), FFL['L1'] + 1.1, 'A-SECT-MBND'); continue
                sec.cut(X(rr - 0.05), X(rr + 0.05), FFL['L1'], top, fill=False)
                sec.line(X(rr), FFL['L1'], X(rr), top, 'A-SECT-CUT')
            else:
                sec.cut(X(rr - th / 2), X(rr + th / 2), FFL['L1'], top)
    if not plaza and not gate:
        # fins on ring F (cut): 100 x 600, from L1 to the outer roof
        top = float(RG.out_under(P(F, beta)) + M.DZ)
        sec.cut(X(F - 0.05), X(F + 0.55), FFL['L1'] - M.BEAM_EDGE, top, fill=False)
        sec.line(X(F + 0.25), FFL['L1'] - M.BEAM_EDGE, X(F + 0.25), top, 'A-SECT-BYND')
    # --- L2
    if in_bays(beta, M.L2_BAYS):
        sec.cut(X(M.R_ARC0), X(M.R_IR1), L2S, FFL['L2'])
        for rk in 'ABC':
            sec.cut(X(RING[rk] - 0.15), X(RING[rk] + 0.15), FFL['L2'] - M.BEAM_RING, L2S)
        sec.line(X(M.R_ARC0 + 0.05), FFL['L2'], X(M.R_ARC0 + 0.05), FFL['L2'] + 1.1, 'A-SECT-MBND')
        for r in rooms_at('L2', beta):
            for rr, t in ((r['r0'], r['walls']['i']), (r['r1'], r['walls']['o'])):
                if t is None: continue
                top = float(RG.roof_under_at(P(rr - 0.1, beta)) + M.DZ)
                if t == 'RAIL': sec.line(X(rr), FFL['L2'], X(rr), FFL['L2'] + 1.1, 'A-SECT-MBND'); continue
                if t == 'GL':
                    sec.cut(X(rr - 0.05), X(rr + 0.05), FFL['L2'], top, fill=False); sec.line(X(rr), FFL['L2'], X(rr), top, 'A-SECT-CUT')
                else:
                    sec.cut(X(rr - M.WALL_T[t] / 2), X(rr + M.WALL_T[t] / 2), FFL['L2'], top)
    # --- roof tiers (cut along the half-line)
    def tier(r0, r1, ftop, thick, n=30):
        top = [(X(r), float(ftop(P(r, beta))) + M.DZ) for r in np.linspace(r0, r1, n)]
        bot = [(x, z - thick) for x, z in top[::-1]]
        sec.poly(top + bot, 'A-SECT-CUT', fill=True)
    gslot = gate
    if not gslot:
        tier(M.T_OUT[0], M.T_OUT[1], RG.out_top, RG.ROOF_T)
        tier(M.T_MID[0], M.T_MID[1], RG.mid_top, RG.MID_T)
    else:
        for (r0, r1, f) in ((M.T_OUT[0], M.T_OUT[1], RG.out_top), (M.T_MID[0], M.T_MID[1], RG.mid_top)):
            z = float(f(P(r0, beta))) + M.DZ
            sec.line(X(r0), z, X(r1), z, 'A-ELEV-GLAZ'); sec.line(X(r0), z - 0.08, X(r1), z - 0.08, 'A-ELEV-GLAZ')
    tier(M.R_OC, M.R_FUN, RG.fun_top, RG.FUN_T)
    # clerestory glass between tiers
    for rr, (lo, hi) in ((16.25, (RG.mid_top, RG.fun_under)), (20.9, (RG.out_top, RG.mid_under))):
        z0 = float(lo(P(rr, beta))) + M.DZ; z1 = float(hi(P(rr, beta))) + M.DZ
        if z1 > z0: sec.line(X(rr), z0, X(rr), z1, 'A-ELEV-GLAZ'); sec.line(X(rr + 0.06), z0, X(rr + 0.06), z1, 'A-ELEV-GLAZ')
    # --- columns + radial walls BEYOND on the next grid line
    cosb = math.cos(math.radians(7.5))
    for rk, rr in RING.items():
        key = (rk, round(look % 360, 1))
        if key in {(a, round(b_ % 360, 1)) for a, b_ in M.OMIT_COLS}: continue
        xr = X(rr * cosb); w = 0.2
        sec.poly([(xr - w, FFL['GF']), (xr + w, FFL['GF']), (xr + w, L1S - (M.BEAM_RING if rk != 'F' else M.BEAM_EDGE)), (xr - w, L1S - (M.BEAM_RING if rk != 'F' else M.BEAM_EDGE))], 'A-SECT-BYND')
        if rk in 'ABC' or rk in 'DEF':
            top = L2S if (rk in 'ABC' and in_bays(look + 1 * sgn, M.L2_BAYS)) else float(RG.roof_under_at(P(rr, look)) + M.DZ)
            sec.poly([(xr - 0.175, FFL['L1']), (xr + 0.175, FFL['L1']), (xr + 0.175, top), (xr - 0.175, top)], 'A-SECT-BYND')
    return chord_r if plaza else None

def draw_core_cut(sec, sgn, c, bb):
    """core cut across the ring: RC walls on rings B + C full height; stair landings / flights / lift at this bearing"""
    X = lambda r: sgn * r
    top = float(RG.roof_under_at(P(M.R_IR1 - 0.2, bb)) + M.DZ) + 0.6
    for rr in (M.R_GAL, M.R_IR1):
        sec.cut(X(rr - 0.1), X(rr + 0.1), FFL['GF'], top)
    st0, st1 = c['stair_b']; s = c['s']
    lo, hi = sorted((st0, st1))
    if lo <= bb <= hi:
        for run in c['runs']:
            z0 = FFL[run['f0']]; h = run['h']; zh = z0 + run['nA'] * h
            land_deg = math.degrees(run['land'] / c['wA'])
            far = st1; near = st0
            if abs(bb - far) <= land_deg:            # half landing
                sec.cut(X(c['rA'][0]), X(c['rB'][1]), zh - 0.2, zh)
            elif abs(bb - near) <= land_deg:         # floor landing at the upper floor
                sec.cut(X(c['rA'][0]), X(c['rB'][1]), FFL[run['f1']] - 0.2, FFL[run['f1']])
            else:
                f = abs(bb - (near + s * land_deg)) / abs((far - s * land_deg) - (near + s * land_deg))
                za = z0 + f * (run['nA'] - 1) * h + h                     # flight A rising from the floor landing
                zb = zh + (1 - f) * (run['nB'] - 1) * h + h               # flight B rising back
                sec.cut(X(c['rA'][0]), X(c['rA'][1]), za - 0.35, za)
                sec.cut(X(c['rB'][0]), X(c['rB'][1]), min(zb, FFL[run['f1']]) - 0.35, min(zb, FFL[run['f1']]))
        # treads of the flights beyond, seen end-on: short horizontal lines at each riser
        for run in c['runs']:
            z0 = FFL[run['f0']]; h = run['h']
            for i in range(run['n']):
                z = z0 + (i + 1) * h
                rr = c['rA'] if i < run['nA'] else c['rB']
                sec.line(X(rr[0]), z, X(rr[1]), z, 'A-SECT-BYND')
        sec.text('CORE A · CURVED STAIR (HALF LANDINGS CUT)' if c['name'] == 'CORE A' else c['name'], X(13.25), FFL['GF'] + 1.5, 1.6)
    else:
        sec.text('LIFT', X(13.25), FFL['GF'] + 1.5, 1.6)
    # floor slabs through the core
    for fl in ('L1', 'L2'):
        pass

def court_beyond(sec, b_look):
    """inner face of the drum on the looking side, seen across the court"""
    cosd = lambda bb: math.cos(math.radians(bb - sec.b))
    # bearings on the looking half: sec.b - 180 .. sec.b, through sec.b - 90
    for gb in M.GRIDS:
        dd = ((gb - (sec.b - 90)) + 180) % 360 - 180
        if abs(dd) >= 89.5: continue
        for rr, z0, z1, w in ((M.R_ARC0, FFL['GF'], L1S - 0.75, 0.2), (M.R_GAL, FFL['GF'], L1S - 0.75, 0.2)):
            x = rr * cosd(gb)
            if abs(x) < M.R_COURT + 1.5 or True:
                sec.poly([(x - w * abs(math.sin(math.radians(gb - sec.b))), z0), (x + w * abs(math.sin(math.radians(gb - sec.b))), z0),
                          (x + w * abs(math.sin(math.radians(gb - sec.b))), z1), (x - w * abs(math.sin(math.radians(gb - sec.b))), z1)], 'A-SECT-BYND')
    # shopfront / gate heads at R12.5 + L1 slab edge band + balustrade + L2 edge
    xs = M.R_SHOP
    sec.line(-M.R_ARC0, L1S - 0.75, M.R_ARC0, L1S - 0.75, 'A-SECT-BYND')
    sec.line(-M.R_ARC0, FFL['L1'] + 1.1, M.R_ARC0, FFL['L1'] + 1.1, 'A-SECT-BYND')
    for i in range(1, 12):
        x = -M.R_ARC0 + i * 2 * M.R_ARC0 / 12; sec.line(x, FFL['L1'], x, FFL['L1'] + 1.1, 'A-SECT-BYND')
    # L2 edge where L2 exists on the looking half
    pts = []
    for bb in np.linspace(sec.b - 180, sec.b, 181):
        dd = ((bb - (sec.b - 90)) + 180) % 360 - 180
        if in_bays(bb, M.L2_BAYS): pts.append(M.R_ARC0 * math.cos(math.radians(bb - sec.b)))
    if pts:
        a, b_ = min(pts), max(pts)
        sec.line(a, L2S - 0.75, b_, L2S - 0.75, 'A-SECT-BYND'); sec.line(a, FFL['L2'], b_, FFL['L2'], 'A-SECT-BYND')
        sec.line(a, FFL['L2'] + 1.1, b_, FFL['L2'] + 1.1, 'A-SECT-BYND')
    # shop glazing beyond: a transom at +6.000 and the GF head at the L1 beam
    sec.line(-xs, FFL['GF'] + 2.85, xs, FFL['GF'] + 2.85, 'A-ELEV-GLAZ')
    # funnel underside beyond: the rim
    zr = [float(RG.fun_under(P(M.R_FUN, bb))) + M.DZ for bb in np.linspace(sec.b - 180, sec.b, 61)]
    xr = [M.R_FUN * math.cos(math.radians(bb - sec.b)) for bb in np.linspace(sec.b - 180, sec.b, 61)]
    sec.poly(list(zip(xr, zr)), 'A-SECT-BYND', closed=False)

def roof_beyond(sec):
    """the wave eave of the outer tier seen beyond (looking half), and the fins below it"""
    bs = np.linspace(sec.b - 180, sec.b, 181)
    pts = [(M.T_OUT[1] * math.cos(math.radians(bb - sec.b)), float(RG.out_top(P(M.T_OUT[1], bb))) + M.DZ - 0.12) for bb in bs]
    sec.poly(pts, 'A-SECT-BYND', closed=False)
    pts = [(M.T_MID[1] * math.cos(math.radians(bb - sec.b)), float(RG.mid_top(P(M.T_MID[1], bb))) + M.DZ) for bb in bs]
    sec.poly(pts, 'A-SECT-BYND', closed=False)
    pts = [(M.R_FUN * math.cos(math.radians(bb - sec.b)), float(RG.fun_rim(bb)) + M.DZ) for bb in bs]
    sec.poly(pts, 'A-SECT-BYND', closed=False)
    # mast
    sec.cut(-0.15, 0.15, FFL['GF'], M.MAST_TOP, layer='A-SECT-CUT')
    for z in np.arange(16.0, M.MAST_TOP, 3.2):
        sec.line(-0.6, z, 0.6, z + 0.4, 'A-SECT-BYND')

def ground_draw(sec, sgn, pts, xstart, ctx_far=None):
    X = lambda r: sgn * r
    prof = [(X(M.R_OR1), FFL['GF'] - 0.15 - 0.0)] + [(X(r), z) for r, z in pts]
    sec.poly(prof, 'A-SECT-GRND', closed=False)
    poche = prof + [(prof[-1][0], -3.0), (prof[0][0], -3.0)]
    sec.poly(poche, 'A-SECT-GRND', fill=True, pattern='EARTH', pscale=70, hl='A-SECT-PATT')
    # under the building
    sec.poly([(X(0), FFL['GF'] - 0.15), (X(M.R_OR1), FFL['GF'] - 0.15), (X(M.R_OR1), -3.0), (X(0), -3.0)], 'A-SECT-GRND', fill=True, pattern='EARTH', pscale=70)

def section_A(msp, y0):
    sec = Sec(msp, M.bc(10), y0, 'A')
    chord = draw_half(sec, 1, sec.b)
    draw_half(sec, -1, sec.b + 180)
    court_beyond(sec, sec.b - 90); roof_beyond(sec)
    # ground: SE = plaza terraces down to the road; NW = plateau then the north path
    pr = ground(sec, 1, sec.b, 58.0); ground_draw(sec, 1, pr, 26.5)
    pl = ground(sec, -1, sec.b + 180, 40.0); ground_draw(sec, -1, pl, 26.5)
    # radial truss beyond (grid 11) under the deck: bronze
    b = g(10); cb = math.cos(math.radians(sec.b - b))
    r0, r1 = M.RT['r0'], M.RT['r1']; zt = L1S
    def zb(r): return zt - (M.RT['d_root'] + (M.RT['d_tip'] - M.RT['d_root']) * (r - r0) / (r1 - r0))
    sec.poly([(r0 * cb, zt), (r1 * cb, zt), (r1 * cb, zb(r1)), (r0 * cb, zb(r0))], 'S-TRUS')
    n = 12
    for i in range(n + 1):
        r = r0 + (r1 - r0) * i / n
        sec.line(r * cb, zt, r * cb, zb(r), 'S-TRUS')
        if i < n:
            ra = r0 + (r1 - r0) * (i + 1) / n
            sec.line(r * cb, zb(r), ra * cb, zt, 'S-TRUS') if r * cb < M.R_OR1 else sec.line(r * cb, zt, ra * cb, zb(ra), 'S-TRUS')
    # facade truss seen beyond (130.2 -> mid), foreshortened
    p0, p1 = M.TRUSS['p0'], M.TRUSS['p1']; D = M.TRUSS['depth']
    ax = d(sec.b)
    def xp(p): return float(np.dot(np.asarray(p) - C, ax))
    pm = (p0 + p1) / 2
    for i in range(3):
        pa = p0 + (pm - p0) * i / 2; pb = p0 + (pm - p0) * (i + 1) / 2
        sec.line(xp(pa), FFL['L1'], xp(pa), FFL['L1'] + D, 'S-TRUS')
        sec.line(xp(pa), FFL['L1'] + D, xp(pb), FFL['L1'], 'S-TRUS')
    sec.line(xp(p0), FFL['L1'], xp(pm), FFL['L1'], 'S-TRUS'); sec.line(xp(p0), FFL['L1'] + D, xp(pm), FFL['L1'] + D, 'S-TRUS')
    # deck balustrade + E1 stair profile going down to terrace T3
    sec.line(M.R_DECK - 0.05, FFL['L1'], M.R_DECK - 0.05, FFL['L1'] + 1.1, 'A-SECT-MBND')
    e1 = M.EXT['E1']; z = FFL['L1']; u = M.R_DECK; pts = [(u, z)]
    for t_, n_ in e1['seq']:
        if t_ == 'land': u += n_; pts.append((u, z))
        else:
            for i in range(n_):
                z -= e1['h']; pts.append((u, z)); u += e1['go'] if i < n_ - 1 else 0; pts.append((u, z))
    cb2 = 1.0  # E1 runs on grid 11 (145.2), seen almost square-on
    sec.poly([(x * math.cos(math.radians(7.5)), zz) for x, zz in pts], 'A-SECT-BYND', closed=False)
    # people + labels
    for x, z, nm in ((4.5, FFL['GF'], 'Z-PERSON-SIT'), (-5.5, FFL['GF'], 'Z-PERSON-ELEV'), (10.5, FFL['GF'], 'Z-PERSON-ELEV2'),
                     (18.0, FFL['GF'], 'Z-PERSON-ELEV'), (21.0, FFL['GF'], 'Z-PERSON-ELEV2'), (30.0, 3.3, 'Z-PERSON-ELEV'),
                     (36.0, 2.85, 'Z-PERSON-SIT'), (41.0, 1.95, 'Z-PERSON-SIT'), (45.3, 1.5, 'Z-PERSON-ELEV'), (23.5, FFL['L1'], 'Z-PERSON-ELEV'),
                     (29.0, FFL['L1'], 'Z-PERSON-ELEV2'), (31.5, FFL['L1'], 'Z-PERSON-ELEV'), (13.0, FFL['L1'], 'Z-PERSON-ELEV'),
                     (-13.0, FFL['L1'], 'Z-PERSON-SIT'), (-12.5, FFL['L2'], 'Z-PERSON-ELEV2'), (-16.0, FFL['GF'], 'Z-PERSON-ELEV'),
                     (-24.8, FFL['L1'], 'Z-PERSON-ELEV'), (-29.0, 3.0, 'Z-PERSON-ELEV2')):
        sec.ins(nm, x, z, sx=-1 if x < 0 else 1)
    for x, z in ((-36.0, 3.0), (52.0, 0.5)):
        sec.ins('L-TREE-ELEV', x, z, layer='L-PLNT')
    labels = [(0.0, FFL['GF'] + 2.2, 'TALAM COURT'), (16.0, FFL['GF'] + 2.0, 'LAMAN TEMU (OPEN)'), (38.0, 3.9, 'TERRACES'),
              (13.25, FFL['L1'] + 2.6, 'GALLERY\\P(DOUBLE HEIGHT)'), (18.5, FFL['L1'] + 1.6, 'BRIDGE'), (23.6, FFL['L1'] + 2.4, 'HALL'),
              (29.8, FFL['L1'] + 2.0, 'ANJUNG TEMU'), (-16.5, FFL['GF'] + 2.4, 'SHOP A1-3'), (-21.7, FFL['GF'] + 2.0, 'STORE'),
              (-13.25, FFL['L1'] + 1.8, 'DINING\\PBALCONY'), (-18.5, FFL['L1'] + 1.6, 'BRIDGE'), (-23.2, FFL['L1'] + 1.8, 'HOUSE-\\PKEEPING'),
              (-13.25, FFL['L2'] + 1.6, 'FAMILY\\PWAITING'), (-24.75, FFL['GF'] + 1.2, 'VERANDAH')]
    for x, z, s in labels: sec.mtext(s, x, z, 1.8, 6.0)
    # context: main road + Temerloh stadium (beyond, schematic)
    rb = M.boundary_r(sec.b)
    sec.mtext('JALAN TOK MUDA\\PAWANG NGAH', rb + 6.0, -1.2, 1.8, 10.0)
    st0 = rb + 18.0
    rows = [(st0 + 1.2 * i, 0.5 + 0.45 * i) for i in range(16)]
    pts = [(st0 - 1.0, 0.0)] + [(x, z) for x, z in rows for _ in (0,)] + [(rows[-1][0] + 1.0, rows[-1][1]), (rows[-1][0] + 1.0, 0.0)]
    stp = [(st0 - 1.0, 0.0)]
    for x, z in rows: stp += [(x, stp[-1][1]), (x, z)]
    stp += [(rows[-1][0] + 1.2, rows[-1][1]), (rows[-1][0] + 1.2, 0.0)]
    sec.poly(stp, 'A-SECT-CNTX', closed=True)
    sec.poly([(st0 + 4.0, rows[-1][1] + 5.0), (rows[-1][0] + 3.0, rows[-1][1] + 7.0)], 'A-SECT-CNTX', closed=False)
    sec.line(rows[-1][0] + 1.0, rows[-1][1], rows[-1][0] + 1.0, rows[-1][1] + 7.0, 'A-SECT-CNTX')
    sec.mtext('TEMERLOH STADIUM STAND\\P(BEYOND, SCHEMATIC)', st0 + 10.0, 12.5, 1.8, 14.0)
    # sight line from the terraces to the stadium
    sec.line(36.0, 2.85 + 1.2, st0 + 6.0, 4.0, 'A-ANNO-NOTE', linetype='DASHED')
    sec.mtext('VIEW: TERRACES ↔ STADIUM', 52.0, 6.4, 1.6, 12.0, layer='A-ANNO-NOTE')
    sec.mtext('ISTANA HILL PATH →', -38.0, 5.0, 1.6, 9.0)
    return sec, rb + 40.0

def section_B(msp, y0):
    sec = Sec(msp, M.bc(4), y0, 'B')
    draw_half(sec, 1, sec.b); draw_half(sec, -1, sec.b + 180)
    court_beyond(sec, sec.b - 90); roof_beyond(sec)
    pr = ground(sec, 1, sec.b, 52.0); ground_draw(sec, 1, pr, 26.5)
    pl = ground(sec, -1, sec.b + 180, 62.0); ground_draw(sec, -1, pl, 26.5)
    # walkway at Tengah (cut along its length) is drawn by the gate spans; label it
    for x, z, nm in ((3.0, FFL['GF'], 'Z-PERSON-ELEV'), (-6.0, FFL['GF'], 'Z-PERSON-SIT'), (-18.0, FFL['GF'], 'Z-PERSON-ELEV2'),
                     (-28.0, 3.0, 'Z-PERSON-ELEV'), (-17.5, FFL['L1'], 'Z-PERSON-ELEV'), (21.0, FFL['GF'], 'Z-PERSON-ELEV'),
                     (24.0, FFL['L1'], 'Z-PERSON-ELEV2'), (-12.0, FFL['L2'], 'Z-PERSON-ELEV'), (30.0, 3.0, 'Z-PERSON-ELEV2')):
        sec.ins(nm, x, z, sx=-1 if x < 0 else 1)
    sec.ins('Z-CAR-ELEV', -34.0, 3.0, layer='Z-VEHC'); sec.ins('Z-CAR-ELEV', -39.5, 3.0, layer='Z-VEHC')
    for x, z in ((40.0, 2.5), (-50.0, 3.5)):
        sec.ins('L-TREE-ELEV', x, z, layer='L-PLNT')
    labels = [(0.0, FFL['GF'] + 2.2, 'TALAM COURT'), (19.25, FFL['GF'] + 2.0, 'MALE TOILET'), (13.25, FFL['L1'] + 2.8, 'CORE A'),
              (23.2, FFL['L1'] + 1.8, 'MALE\\PTOILET'), (-17.75, FFL['GF'] + 2.2, 'TENGAH GATE'), (-18.5, FFL['L1'] + 1.8, 'WALKWAY'),
              (-13.25, FFL['L2'] + 1.6, 'FEMALE\\PWUDHU'), (-30.0, 4.6, 'DROP-OFF'), (-34.0, 5.6, 'DRIVE'), (-39.5, 5.0, 'STAFF + OKU'),
              (-24.75, FFL['L1'] + 1.6, 'LANDING')]
    for x, z, s in labels: sec.mtext(s, x, z, 1.8, 6.0)
    rb = M.boundary_r(sec.b)
    sec.mtext('JALAN IBRAHIM', rb + 4.0, -2.4, 1.8, 10.0)
    # river beyond (schematic, distance not to scale): break line + water
    xr = rb + 16.0
    sec.poly([(xr, -0.6), (xr + 10.0, -4.5), (xr + 30.0, -4.5)], 'A-SECT-CNTX', closed=False)
    sec.line(xr + 7.5, -3.5, xr + 30.0, -3.5, 'L-WATR')
    sec.mtext('SUNGAI PAHANG\\P(BEYOND, DISTANCE NOT TO SCALE)', xr + 19.0, -1.6, 1.8, 16.0)
    sec.mtext('WEST RIDGE →', -60.0, 8.5, 1.6, 9.0)
    return sec, rb + 48.0

def frame(sec, xl, xr, title):
    for z, nm in ((FFL['GF'], 'GF'), (FFL['L1'], 'L1'), (FFL['L2'], 'L2'), (0.0, 'ROAD DATUM'), (M.MAST_TOP, 'MAST')):
        sec.level(xl, z, zf(z), nm)
    # outer roof heights at the two ends of this section
    for sgn, bb in ((1, sec.b), (-1, sec.b + 180)):
        z = float(RG.out_top(P(27.0, bb))) + M.DZ
        sec.level(sgn * 31.5 if sgn > 0 else -40.0, z, zf(z), 'ROOF')
    # vertical dimension chain on the left
    zs = [0.0, M.PLATEAU, FFL['GF'], FFL['L1'], FFL['L2']]
    for a, b_ in zip(zs[:-1], zs[1:]):
        dim = sec.msp.add_linear_dim(base=sec.X(xl + 6.5, 0), p1=sec.X(xl + 7.5, a), p2=sec.X(xl + 7.5, b_), angle=90,
                                     dimstyle='TT-200', dxfattribs=dict(layer='A-ANNO-DIMS'))
        dim.render()

def run():
    M.build()
    doc = K.new_doc(); msp = doc.modelspace()
    sa, xa = section_A(msp, 0.0)
    sb, xb = section_B(msp, -60.0)
    frame(sa, -48.0, xa, 'A'); frame(sb, -68.0, xb, 'B')
    # sheet A1: A on top, B below, both 1:200
    lay = K.sheet(doc, 'A-201', 'A1', 'SECTIONS A-A + B-B', 'THROUGH THE SLOPE · LAMAN TEMU + CORE A / TENGAH', '1:200 @ A1', 'A-201')
    vw = 805.0
    K.viewport(lay, 20 + 6 + vw / 2, 594 - 12 - 115, vw, 228, 30.0 * 1000, 12.0 * 1000, S)
    K.viewport(lay, 20 + 6 + vw / 2, 594 - 12 - 230 - 6 - 112, vw, 222, 10.0 * 1000, (-60.0 + 11.0) * 1000, S)
    K.dwg_title(lay, (34, 594 - 12 - 228 + 6), 'A', 'A-201', 'SECTION A-A · LAMAN TEMU AXIS (GRID 11-12 → 23)', 'SCALE 1:200 · LOOKING NORTH-EAST')
    K.dwg_title(lay, (34, 62), 'B', 'A-201', 'SECTION B-B · CORE A → TENGAH GATE', 'SCALE 1:200 · LOOKING NORTH-WEST')
    doc.set_modelspace_vport(height=120000, center=(10000, -20000))
    p = os.path.join(OUT, 'TT4-A-201-SECTIONS.dxf'); doc.saveas(p); print('wrote', p)

if __name__ == '__main__':
    run()

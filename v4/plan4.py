"""Titik Temu v4 (after the Crit 2 consultation, 1 Dec 2026): the building rebuilt on the plateau, room by room.
Site metres, x east, y north, bearings clockwise from N, ONE centre C. Everything in v4 (AutoCAD, SketchUp, boards) is
drawn from this file.  Run: python3 v4/plan4.py  -> area check against the brief + geometry checks.

What changed from v3.1 (study "Titik Temu - Crit 2 Response Study", approved "approve all"):
  * datum: +-0.000 = main road crown at the Selatan gate. The plateau is +3.000, GF +3.300, L1 +7.800, L2 +12.000.
  * radial module 24 bays x 15 deg, bay centre b_k = 2.7 + 15k. Selatan 182.7, Tengah 242.7 and Utara 317.7 sit on bay
    centres exactly; Timur moves 4.8 deg to 32.7 so it does too. Every room is whole bays (or half bays >= 2.4 m wide)
    between two ring walls. (The study said 10 deg; 15 deg is the only module that puts all four gates on bay centres.)
  * cores follow the ring: curved dog-leg stair + lift + riser in 3 bays of the inner band R11-15.5 (core A k4-k6 east,
    core B k13-k15 south-west), stacked GF / L1 / L2.
  * Laman Temu: GF bays k9-k10 (130.2-160.2) open into a stepped plaza; the L1 hall flies over it on ONE 13.7 m
    storey-deep Pratt truss in the facade (ring F chord); the Anjung Temu deck cantilevers to R33 on 3 radial trusses.
  * slab 150 RC, radial beams 300x600, secondary 300x500, ring beams 300x750, edge beam 300x900, columns 400 GF / 350 up.
  * one vehicle entry (SW), drop-off at Tengah, staff + OKU parking, lorry yard NW; gates ranked by where people come from.
"""
import math, os, sys
import numpy as np
from shapely.geometry import Polygon, Point, LineString, MultiPolygon
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'v2'), os.path.join(HERE, '..', 'v3')]
import scheme as SC

# ------------------------------------------------------------------------------------------------ frame
C = np.array([70.3, 27.0])
QIBLA = 292.3
def d(b): r = math.radians(b); return np.array([math.sin(r), math.cos(r)])
def tdir(b): r = math.radians(b); return np.array([math.cos(r), -math.sin(r)])     # direction of increasing bearing
def P(r, b): return C + d(b) * r
def brg(p): v = np.asarray(p) - C; return math.degrees(math.atan2(v[0], v[1])) % 360
def rad(p): return float(np.hypot(*(np.asarray(p) - C)))

NB, DB, B0 = 24, 15.0, 2.7
def bc(k): return B0 + DB * k                     # bay centre (unwrapped, k0 = 2.7)
def g(k): return B0 - DB / 2 + DB * k             # grid line at the low edge of bay k; g(0) = -4.8 (= 355.2)
GRIDS = [g(k) for k in range(NB)]                 # 24 radial grid lines, numbered 1..24 (line n = g(n-1))
def grid_no(b): return int(round((b - g(0)) / DB)) % NB + 1

RING = dict(A=9.5, B=11.0, C=15.5, D=18.5, E=23.0, F=26.5)     # column rings
R_POOL, R_OC, R_COURT = 2.5, 1.5, 9.0
R_ARC0, R_GAL, R_SHOP, R_IR1 = 9.5, 11.0, 12.5, 15.5          # arcade / walk inner edge, walk outer edge, GF shopfront, inner ring edge
R_BG0, R_BG1 = 17.0, 20.0                                     # ring bridge (L1)
R_OR0, R_OS, R_OR1 = 21.5, 25.0, 26.5                         # outer ring (L1): rooms to R25, fin walk R25-26.5
R_GF = 23.0                                                   # GF external wall
R_DECK = 33.0                                                 # Anjung Temu deck edge
WALK_W = 3.0                                                  # gate walkways across the gaps

# ------------------------------------------------------------------------------------------------ levels (m)
ROAD = 0.0; PLATEAU = 3.0
FFL = dict(GF=3.3, L1=7.8, L2=12.0)
SLAB, BEAM_R, BEAM_S, BEAM_RING, BEAM_EDGE = 0.150, 0.600, 0.500, 0.750, 0.900
COL_GF, COL_UP = 0.400, 0.350
RISE = {('GF', 'L1'): (4.5, 26), ('L1', 'L2'): (4.2, 24)}
DZ = 2.4                                                      # v4 roof = v3 roof + 2.4 (v3 GF 0.9 -> 3.3)
def W(b): return SC.roof_h(b) + DZ                            # outer roof tier top (the wave)
import rings as RG
def out_top(p): return RG.out_top(p) + DZ
def mid_top(p): return RG.mid_top(p) + DZ
def fun_top(p): return RG.fun_top(p) + DZ
def roof_under(p): return RG.roof_under_at(p) + DZ
MAST_TOP = 30.0 + DZ
T_OUT, T_MID, R_FUN = RG.T_OUT, RG.T_MID, RG.R_FUN

# ------------------------------------------------------------------------------------------------ zoning
GATES = {'TIMUR': 2, 'SELATAN': 12, 'TENGAH': 16, 'UTARA': 21}
GATE_RANK = {'SELATAN': 'MAIN ROAD FOOTPATH (STEPS)', 'TENGAH': 'DROP-OFF + PARKING',
             'UTARA': 'ISTANA HILL PATH', 'TIMUR': 'FUTSAL + RIVERSIDE NORTH'}
PLAZA = (9, 10)
CORES = {'A': dict(ks=(4, 5, 6), lift_end='hi', name='CORE A'),        # lift at the k6 end (towards the plaza)
         'B': dict(ks=(13, 14, 15), lift_end='lo', name='CORE B')}     # lift at the k13 end (towards Selatan)
L2_BAYS = [13, 14, 15] + list(range(16, 24)) + [0, 1, 2, 3] + [4, 5, 6]   # L2 = crescent core B -> west -> north -> core A

def sector(b0, b1, r0, r1, step=1.0):
    n = max(2, int(math.ceil(abs(b1 - b0) / step)) + 1)
    bs = np.linspace(b0, b1, n)
    pts = [tuple(P(r1, b)) for b in bs] + [tuple(P(r0, b)) for b in bs[::-1]]
    return Polygon(pts)
def disc(r, n=192): return Point(C).buffer(r, n)
def ann(r0, r1): return disc(r1).difference(disc(r0))
def chord_cut(b0, b1, r):
    """polygon of everything on C's side of the chord of ring r between b0 and b1 (inside the sector)"""
    return Polygon([tuple(C), tuple(P(r, b0)), tuple(P(r, b1))])

# ------------------------------------------------------------------------------------------------ the medium span
TRUSS = dict(b0=g(9), b1=g(11), r=RING['F'])                              # facade truss on the chord of ring F
TRUSS['p0'], TRUSS['p1'] = P(TRUSS['r'], TRUSS['b0']), P(TRUSS['r'], TRUSS['b1'])
TRUSS['span'] = float(np.hypot(*(TRUSS['p1'] - TRUSS['p0'])))           # 13.72 m
TRUSS['depth'] = 3.70                                                   # storey deep: L1 FFL to +11.500
TRUSS['panels'] = 4
TRUSS['chord'], TRUSS['web'] = 'SHS 250x250x12.5', 'SHS 150x150x10'
TRUSS['mid_r'] = TRUSS['r'] * math.cos(math.radians(15))               # chord mid point radius (25.60)
RADIAL_TRUSSES = [g(9), g(10), g(11)]                                   # 130.2 / 145.2 / 160.2, back-span to ring C, tip R33
RT = dict(r0=RING['C'], r1=R_DECK, d_root=0.90, d_tip=0.40)
OMIT_COLS = {('E', g(10)), ('F', g(10))}                                # the two columns the truss removes

def columns(fl):
    """[(ring, bearing, x, y, dia)] standing on/through this floor"""
    out = []
    for rk, r in RING.items():
        if fl == 'L2' and rk not in 'ABC': continue
        for b in GRIDS:
            if (rk, b) in OMIT_COLS: continue
            out.append((rk, b % 360, *P(r, b), COL_GF if fl == 'GF' else COL_UP))
    return out

# ------------------------------------------------------------------------------------------------ rooms
ROOMS = []
WALL_T = dict(RC=0.20, EXT=0.20, INT=0.15, GL=0.10, RAIL=0.06)
class Door:
    def __init__(self, edge, at, w=1.0, kind='D', swing='in', hinge='L'):
        self.edge, self.at, self.w, self.kind, self.swing, self.hinge = edge, at, w, kind, swing, hinge

def room(fl, key, name, k0, k1=None, r0=None, r1=None, kind='room', brief=None, walls=None, doors=(), half=None,
         poly=None, furn=None, note='', ac=False):
    """k0..k1 inclusive bays; half = 0 / 1 -> only the low / high half of bay k0"""
    k1 = k0 if k1 is None else k1
    b0, b1 = g(k0), g(k1) + DB
    if half is not None: b0, b1 = g(k0) + DB / 2 * half, g(k0) + DB / 2 * (half + 1)
    w = dict(i='INT', o='INT', s0='INT', s1='INT'); w.update(walls or {})
    pg = poly if poly is not None else sector(b0, b1, r0, r1)
    r = dict(fl=fl, key=key, name=name, k0=k0, k1=k1, b0=b0, b1=b1, r0=r0, r1=r1, kind=kind, brief=brief, walls=w,
             doors=list(doors), poly=pg, furn=furn or kind, note=note, ac=ac)
    ROOMS.append(r); return r

def D(edge, at=0.5, w=1.0, kind='D', swing='in', hinge='L'): return Door(edge, at, w, kind, swing, hinge)

# shop frontage: glazed front on the arcade, store behind with a back door to the verandah
SHOPS = {0: ('A2-3', 'MELAKA', 'KUIH'), 1: ('A2-1', 'PAHANG', 'KUIH'), 11: ('A2-2', 'JOHOR', 'KUIH'), 23: ('A2-4', 'N. SEMBILAN', 'KUIH'),
         17: ('A1-1', 'SELANGOR + KL', 'INGREDIENTS'), 18: ('A1-2', 'PERAK', 'INGREDIENTS'),
         19: ('A1-4', 'KEDAH', 'INGREDIENTS'), 22: ('A1-3', 'PULAU PINANG', 'INGREDIENTS')}
R_SHOPSTORE = 20.5

def build_gf():
    fl = 'GF'
    for k, (code, state, typ) in SHOPS.items():
        room(fl, code, f'SHOP {code} · {state}', k, r0=R_SHOP, r1=R_SHOPSTORE, kind='shop', brief=(code[:2], 32),
             walls=dict(i='GL'), doors=[D('i', 0.5, 1.0, 'SF')], note=typ, ac=True)
        room(fl, code + 'S', 'STORE', k, r0=R_SHOPSTORE, r1=R_GF, kind='store', walls=dict(o='EXT'),
             doors=[D('i', 0.72, 0.9), D('o', 0.5, 1.0, swing='out')], note='shop back room')
    # hand wash + janitor + MDB on k3 (between Timur and core A)
    room(fl, 'G33', 'HAND WASH', 3, r0=R_SHOP, r1=16.8, kind='handwash', brief=('B3', 15), walls=dict(i=None))
    room(fl, 'G05', 'JANITOR', 3, r0=16.8, r1=18.5, kind='janitor', brief=('D3', 4), doors=[D('i', 0.5, 0.9, swing='out')])
    room(fl, 'G08', 'MDB · LAN / TELECOM', 3, r0=18.5, r1=R_GF, kind='plant', brief=('E4', 24), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 1.5, 'DD', swing='out')], note='TNB meter + MDB + LAN rack; door to the verandah')
    # behind core A: public toilets + parents' room, doors to the east verandah
    room(fl, 'G01', 'MALE TOILET', 4, r0=R_IR1, r1=R_GF, kind='wc_m', brief=('D3', 20), walls=dict(o='EXT', i='RC'),
         doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'G02', 'FEMALE TOILET', 5, r0=R_IR1, r1=R_GF, kind='wc_f', brief=('D3', 20), walls=dict(o='EXT', i='RC'),
         doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'G03', "PARENTS' ROOM · NURSING + NAPPY", 6, r0=R_IR1, r1=R_GF, kind='parents', brief=('D3', 10),
         walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0, 'SL')], ac=True)
    # cafe (Kelantan) beside the plaza
    room(fl, 'G31', 'CAFE SERVERY', 7, r0=R_SHOP, r1=17.0, kind='servery', brief=('A3', 0), walls=dict(i='GL', s1=None),
         doors=[D('i', 0.5, 1.0, 'OP')], ac=True)
    room(fl, 'G30', 'CAFE KITCHEN + STORE', 7, r0=17.0, r1=R_GF, kind='kitchen', brief=('A3', 23.6), walls=dict(o='EXT'),
         doors=[D('i', 0.3, 0.9), D('o', 0.5, 1.0, swing='out')])
    room(fl, 'G32', 'CAFE DINING', 8, r0=R_SHOP, r1=R_GF, kind='dining', brief=('A3', 32), walls=dict(i='GL', s1='GL', o='GL', s0=None),
         doors=[D('i', 0.5, 1.8, 'SL'), D('s1', 0.55, 1.8, 'SL')], ac=True, note='opens onto Laman Temu')
    # behind core B: visitor services by the Selatan gate, staff rooms by the staff entrance (Tengah side)
    room(fl, 'G20', 'SECURITY · FIRE CONTROL + WHEELCHAIRS', 13, r0=R_IR1, r1=19.5, kind='security', brief=('D1', 14),
         walls=dict(i='RC', s0='GL'), doors=[D('s0', 0.5, 1.0)], ac=True, note='window + door onto the Selatan gate')
    room(fl, 'G21', 'FIRST AID', 13, r0=19.5, r1=R_GF, kind='firstaid', brief=('C', 15), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 1.2)], ac=True)
    room(fl, 'G06', 'STAFF RESTROOM (M) + LOCKERS', 14, r0=R_IR1, r1=R_GF, kind='staff_m', brief=('D3', 28),
         walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0)])
    room(fl, 'G07', 'STAFF RESTROOM (F) + LOCKERS', 15, r0=R_IR1, r1=R_GF, kind='staff_f', brief=('D3', 28),
         walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0)])
    # loading (NW, on the lorry yard)
    room(fl, 'G11', 'FREEZER + DUMBWAITER', 20, r0=R_SHOP, r1=16.8, kind='freezer', brief=('E1', 15),
         walls=dict(i='EXT'), doors=[D('o', 0.5, 1.0)])
    room(fl, 'G10', 'LOADING + RECEIVING', 20, r0=16.8, r1=R_GF, kind='loading', brief=('E2', 30), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 3.0, 'RS'), D('s0', 0.35, 1.0)])

def hall_poly():
    tri = chord_cut(g(9), g(11), RING['F'])
    a = sector(g(8), g(9), R_OR0, R_OR1)
    b = sector(g(9), g(11), R_OR0, R_OR1 + 0.5).intersection(tri)
    return unary_union([a, b]).buffer(0)

def build_l1():
    fl = 'L1'
    # inner ring R11-15.5 (walk R9.5-11 in front)
    room(fl, 'L30', 'GALLERY STAFF', 3, r0=R_GAL, r1=R_IR1, kind='office', brief=('B1', 10), walls=dict(i='GL'), doors=[D('i', 0.7, 0.9)], ac=True)
    room(fl, 'L31', 'GALLERY STORAGE', 7, 8, r0=R_GAL, r1=R_IR1, kind='store', brief=('B1', 20), doors=[D('i', 0.8, 1.5, 'DD')])
    room(fl, 'L32', 'LOCAL FOOD HERITAGE GALLERY (DOUBLE HEIGHT)', 9, 11, r0=R_GAL, r1=R_IR1, kind='gallery', brief=('B1', 45),
         walls=dict(i='GL', o='GL'), doors=[D('i', 0.25, 1.8, 'SL'), D('i', 0.75, 1.8, 'SL')], ac=True,
         note='seen from Laman Temu through the gap; no L2 above')
    room(fl, 'L13', 'DRY STORE + DUMBWAITER', 20, r0=R_GAL, r1=R_IR1, kind='store', brief=('E1', 15), doors=[D('i', 0.5, 1.0)])
    for k in (17, 18, 19, 22, 23, 0, 1):
        room(fl, f'L4{k:02d}', 'BALKONI SANTAP · DINING BALCONY', k, r0=R_GAL, r1=R_IR1, kind='balcony', brief=None,
             walls=dict(i=None, s0=None, s1=None, o='RAIL'), note='overflow seating for the court')
    # outer ring R21.5-25 rooms, fin walk R25-26.5
    def orm(key, name, k, kind, brief, half=None, doors=None, **kw):
        return room(fl, key, name, k, r0=R_OR0, r1=R_OS, kind=kind, brief=brief, half=half, walls=dict(i='EXT'),
                    doors=doors or [D('o', 0.5, 0.9)], **kw)
    orm('L06', 'JANITOR', 3, 'janitor', ('E7', 4), half=0)
    orm('L07', 'LAN', 3, 'plant', ('E4', 4), half=1)
    orm('L04', 'MALE TOILET', 4, 'wc_m', ('D3', 20), doors=[D('o', 0.5, 1.2, 'OP')])
    orm('L05', 'FEMALE TOILET', 5, 'wc_f', ('D3', 20), doors=[D('o', 0.5, 1.2, 'OP')])
    orm('L11', 'EQUIPMENT STORE', 7, 'store', ('B2', 12), doors=[D('s1', 0.5, 1.5, 'DD')])
    room(fl, 'L12', 'MULTIPURPOSE HALL · DAPUR REWANG', 8, 10, r0=R_OR0, r1=R_OR1, kind='hall', brief=('B2', 70), poly=hall_poly(),
         walls=dict(i='GL', o='GL', s0='INT', s1='INT'), doors=[D('s0', 0.75, 1.5, 'DD', swing='out'), D('s1', 0.75, 1.5, 'DD', swing='out')],
         ac=True, note='over Laman Temu; facade = the 13.7 m truss; opens onto Anjung Temu')
    orm('L10', 'FURNITURE STORE', 11, 'store', ('B2', 15), doors=[D('s0', 0.5, 1.5, 'DD')])
    orm('L21', 'RECEPTION + WAITING', 13, 'reception', ('C', 12), doors=[D('o', 0.35, 1.0, 'SL')], ac=True)
    room(fl, 'L24', 'MAIN OFFICE', 14, 15, r0=R_OR0, r1=R_OS, kind='office', brief=('C', 30), walls=dict(i='EXT', s0='GL'),
         doors=[D('s0', 0.5, 1.0)], ac=True)
    orm('L25', "MANAGER'S OFFICE", 17, 'manager', ('C', 15), ac=True)
    orm('L26', 'MEETING ROOM', 18, 'meeting', ('C', 20), ac=True)
    orm('L22', 'PANTRY', 19, 'pantry', ('C', 10), half=0)
    orm('L23', 'STAFF TOILET (OKU)', 19, 'wc_oku', ('C', 8), half=1, doors=[D('o', 0.5, 1.0, 'SL')])
    orm('L27', 'OFFICE STORE', 20, 'store', ('C', 8))
    orm('L01', 'HOUSEKEEPING STORE', 22, 'store', ('E7', 12))
    orm('L02', "CLEANERS' REST", 23, 'rest', ('E7', 12), ac=True)
    for k in (0, 1, 6):
        room(fl, f'L5{k:02d}', 'SERAMBI · SHADED TERRACE', k, r0=R_OR0, r1=R_OR1, kind='terrace', brief=None,
             walls=dict(i='RAIL', o=None, s0='INT' if k != 1 else 'INT', s1='INT'), note='open terrace behind the fins')

def build_l2():
    fl = 'L2'
    room(fl, 'M13', 'FEMALE WUDHU + CHANGING', 16, r0=R_GAL, r1=R_IR1, kind='wudhu_f', brief=('D2', 0), doors=[D('i', 0.5, 0.9)])
    room(fl, 'M12', 'FEMALE PRAYER ROOM', 17, 18, r0=R_GAL, r1=R_IR1, kind='surau', brief=('D2', 28), doors=[D('i', 0.2, 1.0)], ac=True)
    room(fl, 'M10', 'MALE PRAYER ROOM', 19, 20, r0=R_GAL, r1=R_IR1, kind='surau', brief=('D2', 28), doors=[D('i', 0.8, 1.0)], ac=True)
    room(fl, 'M11', 'MALE WUDHU', 21, r0=R_GAL, r1=R_IR1, kind='wudhu_m', brief=('D2', 0), doors=[D('i', 0.5, 0.9)])
    room(fl, 'M14', 'FAMILY WAITING', 22, 23, r0=R_GAL, r1=R_IR1, kind='family', brief=('D2', 30), walls=dict(i='GL'),
         doors=[D('i', 0.5, 1.8, 'SL')], ac=True)
    room(fl, 'M15', 'JANITOR', 0, r0=R_GAL, r1=R_IR1, kind='janitor', brief=('D2', 5), doors=[D('i', 0.5, 0.9)])
    room(fl, 'M16', 'LAN', 1, r0=R_GAL, r1=R_IR1, kind='plant', brief=('E4', 4), doors=[D('i', 0.5, 0.9)])
    for k in (2, 3):
        room(fl, f'M2{k:02d}', 'SERAMBI ATAS · READING TERRACE', k, r0=R_GAL, r1=R_IR1, kind='reading', brief=None,
             walls=dict(i=None, s0=None, s1=None, o='RAIL'))

# ------------------------------------------------------------------------------------------------ cores
CW, CWELL = 1.75, 0.80                     # stair flight clear width, well between flights
LIFT_W, LIFT_D = 2.0, 2.0                  # lift shaft clear
GO = 0.275                                 # going on the walking line (centre of each flight)
def core(key):
    c = dict(CORES[key]); ks = c['ks']
    c['b0'], c['b1'] = g(ks[0]), g(ks[-1]) + DB
    ri, ro = R_GAL + 0.10, R_IR1 - 0.10    # clear inside the RC walls on rings B and C
    c['ri'], c['ro'] = ri, ro
    c['rA'] = (ri, ri + CW); c['rB'] = (ro - CW, ro)
    c['wA'], c['wB'] = ri + CW / 2, ro - CW / 2          # walking lines
    s = 1 if c['lift_end'] == 'lo' else -1               # direction from the lift end into the stair
    bl = c['b0'] if s == 1 else c['b1']                  # lift end wall centreline
    phiL = math.degrees((0.10 + LIFT_W + 0.10) / ri)     # lift sector, end wall centre -> separating wall centre
    c['b_sep'] = bl + s * phiL
    c['lift'] = (bl + s * math.degrees(0.10 / ri), c['b_sep'] - s * math.degrees(0.10 / ri))   # clear lift bearings at ri
    c['lift_r'] = (ri, ri + LIFT_D); c['riser_r'] = (ri + LIFT_D + 0.20, ro)
    be = c['b1'] if s == 1 else c['b0']                  # far end wall
    c['s'], c['b_end'] = s, be
    # clear stair bearings (at the walking line of flight A the walls are 0.1 each side)
    wl = c['wA']
    st0 = c['b_sep'] + s * math.degrees(0.10 / wl); st1 = be - s * math.degrees(0.10 / wl)
    c['stair_b'] = (st0, st1)
    arc = abs(st1 - st0) * math.pi / 180 * wl
    c['runs'] = []
    for (f0, f1), (H, n) in RISE.items():
        nA = n // 2; goings = nA - 1
        land = (arc - goings * GO) / 2
        c['runs'].append(dict(f0=f0, f1=f1, n=n, nA=nA, nB=n - nA, h=H / n, land=land, goings=goings))
    c['poly'] = sector(c['b0'], c['b1'], R_GAL, R_IR1)
    return c
CORE = {k: core(k) for k in CORES}

# ------------------------------------------------------------------------------------------------ external stairs
def ext_stairs():
    out = {}
    # E1: Anjung Temu deck -> Laman Temu (radial, on the plaza axis 145.2): +7.800 -> terrace T3 +1.950
    b = g(10); H = FFL['L1'] - 1.95; n = 34; h = H / n
    out['E1'] = dict(name='TANGGA ANJUNG (E1)', b=b, w=2.0, r0=R_DECK, seq=[('flight', 17), ('land', 1.8), ('flight', 17)], h=h,
                     z0=FFL['L1'], go=0.28, kind='radial')
    # E2: north, tangential outside the fins, L1 fin walk -> plateau +3.000
    out['E2'] = dict(name='E2 ESCAPE STAIR', b=g(0) + 2.0, w=1.5, rc=28.3, seq=[('land', 1.8), ('flight', 14), ('land', 1.8), ('flight', 14)],
                     h=(FFL['L1'] - PLATEAU) / 28, z0=FFL['L1'], go=0.28, kind='tangential')
    for k, s in out.items():
        L = sum(n if t == 'land' else (n - 1) * s['go'] for t, n in s['seq']); s['L'] = L
    return out
EXT = ext_stairs()

def ext_stair_frame(s):
    """origin O, along a (descending direction), across n"""
    if s['kind'] == 'radial':
        a = d(s['b']); n = tdir(s['b']); O = P(s['r0'], s['b'])
    else:
        a = tdir(s['b']); n = d(s['b']); O = C + d(s['b']) * s['rc']
    return O, a, n

# ------------------------------------------------------------------------------------------------ site: Laman Temu + access
TERR_R = [34.0, 36.5, 39.0, 41.5, 44.0, 46.5, 49.0]          # terrace edges (risers, 450 each)
TERR_Z = [3.30, 2.85, 2.40, 1.95, 1.50, 1.05, 0.60]          # level of the terrace OUTSIDE each riser radius ... T0 inside R34 = +3.300
PLAZA_B = (128.0, 166.0)                                     # the fan of terraces
RAMP = dict(b=123.5, r0=34.0, legs=3, run=7.5, land=1.5, w=1.5, slope=1 / 15.0)   # switchback 1:15 on the east flank
def plaza_level(r):
    z = 3.30
    for rr, zz in zip(TERR_R[1:], TERR_Z[1:]):
        if r >= rr: z = zz
    return z

SITE = SC.SITE
SITE_PTS = SC.SITE_PTS
def boundary_r(b):
    hit = LineString([tuple(C), tuple(P(200, b))]).intersection(SITE.exterior)
    pts = [hit] if hit.geom_type == 'Point' else list(getattr(hit, 'geoms', []))
    return min(Point(C).distance(q) for q in pts)

# drive: one entry/exit at the SW end of the main road, concentric arc R34 past the Tengah gate, lorry yard NW
DRIVE_W = 6.0
DRIVE_ARC = dict(r=34.0, b0=228.0, b1=292.0)
ENTRY = (24.0, -3.4)                                         # on the main-road boundary
def drive_line():
    pts = [ENTRY, (30.5, 1.5), tuple(P(34.0, 224.0))]
    pts += [tuple(P(34.0, b)) for b in np.linspace(DRIVE_ARC['b0'], DRIVE_ARC['b1'], 33)]
    return LineString(pts)
YARD = Polygon([tuple(P(31.0, 292.0)), tuple(P(43.5, 290.0)), tuple(P(42.5, 312.0)), tuple(P(33.0, 318.0)), tuple(P(27.5, 312.0))])
LAYBY = sector(236.0, 250.0, 28.5, 31.0)                     # drop-off at Tengah
PARK = []                                                    # (kind, polygon)
def _parking():
    # 5 staff + 1 OKU, perpendicular to the drive on its outer side (R37-R42), OKU nearest the Tengah gate
    b = 246.0
    for i, (kind, w) in enumerate([('OKU', 3.6)] + [('STAFF', 2.5)] * 5):
        db = math.degrees(w / 39.5)
        PARK.append((kind, sector(b, b + db, 37.0, 42.0, 0.25))); b += db
    # motorcycles 10 + bicycles 10 by the entry (inside the boundary, east of the drive)
    return
_parking()
MOTO = Polygon([(33.0, -0.6), (41.0, -1.7), (41.6, 1.6), (33.6, 2.7)])       # 10 motorcycle bays 1.0 x 2.4
BIKE = Polygon([(42.5, -1.9), (48.5, -2.7), (49.0, -0.2), (43.0, 0.6)])      # 10 bicycle stands

def check(verbose=True):
    build()
    issues = []
    # areas vs brief
    rows = []
    for r in ROOMS:
        a = r['poly'].area
        net = r['poly'].buffer(-0.075, join_style=2).area
        b = r['brief']
        ok = '' if not b or not b[1] else ('OK' if net >= 0.95 * b[1] else 'SMALL')
        if ok == 'SMALL': issues.append(f"{r['key']} {r['name']} net {net:.1f} < brief {b[1]}")
        # minimum width at the narrow (inner) end
        wi = math.radians(r['b1'] - r['b0']) * r['r0'] if r['r0'] else 9
        if r['kind'] not in ('balcony', 'terrace', 'reading') and wi < 2.4 - 1e-6 and r['poly'] is not None and r['key'] != 'L12':
            issues.append(f"{r['key']} narrow end {wi:.2f} m")
        rows.append((r['fl'], r['key'], r['name'], b, round(a, 1), round(net, 1), ok))
    # overlaps on each floor (rooms and cores)
    for fl in ('GF', 'L1', 'L2'):
        rs = [r for r in ROOMS if r['fl'] == fl]
        cps = [c['poly'] for c in CORE.values()]
        for i, a in enumerate(rs):
            for c in cps:
                if a['poly'].intersection(c).area > 0.05: issues.append(f"{fl} {a['key']} overlaps a core")
            for b_ in rs[i + 1:]:
                if a['poly'].intersection(b_['poly']).area > 0.05: issues.append(f"{fl} {a['key']} overlaps {b_['key']}")
    # gates + plaza stay clear on GF
    for gk, k in GATES.items():
        gp = sector(g(k) + 0.1, g(k) + DB - 0.1, R_SHOP, R_GF)
        for r in ROOMS:
            if r['fl'] == 'GF' and r['poly'].intersection(gp).area > 0.05: issues.append(f'{gk} gate blocked by {r["key"]}')
    # cores: stair landings >= flight width, riser / going rules (UBBL: riser <= 180, going >= 255)
    for k, c in CORE.items():
        for run in c['runs']:
            if run['land'] < CW - 0.02: issues.append(f'core {k} {run["f0"]}-{run["f1"]} landing {run["land"]:.2f} < {CW}')
            if run['h'] > 0.180: issues.append(f'core {k} riser {run["h"]:.3f}')
        gi = GO * c['ri'] / c['wA']
        if gi < 0.255 - 1e-3: issues.append(f'core {k} going at the inner edge {gi:.3f}')
    # truss within the brief's medium span 10-15 m
    if not 10.0 <= TRUSS['span'] <= 15.0: issues.append(f"truss span {TRUSS['span']:.2f}")
    # site: the building, deck, drive, yard, parking inside the site
    for nm, gg in [('deck', sector(g(9), g(11), R_OR1, R_DECK)), ('yard', YARD), ('layby', LAYBY)] + [(f'park{i}', p) for i, (_, p) in enumerate(PARK)] + [('moto', MOTO), ('bike', BIKE)]:
        if not SITE.buffer(0.01).contains(gg): issues.append(f'{nm} outside the site')
    drv = drive_line().buffer(DRIVE_W / 2, cap_style=2)
    if drv.difference(SITE).difference(Point(ENTRY).buffer(6.0)).area > 0.5: issues.append(f'drive outside the site {drv.difference(SITE).area:.1f} m2')
    if drv.intersection(disc(R_OR1 + 1.0)).area > 0.01: issues.append('drive hits the building')
    for i, (_, p) in enumerate(PARK):
        if p.intersection(drv).area > 0.05: issues.append(f'park{i} on the drive')
    if verbose:
        tot = {}
        for fl, key, name, b, a, net, ok in rows:
            tot[fl] = tot.get(fl, 0) + a
            print(f'{fl:3} {key:6} {name[:44]:44} brief {str(b):14} gross {a:6.1f} net {net:6.1f} {ok}')
        print('floor totals (rooms only):', {k: round(v) for k, v in tot.items()})
        for k, c in CORE.items():
            print('core', k, 'stair bearings', [round(x, 2) for x in c['stair_b']], 'lift', [round(x, 2) for x in c['lift']],
                  [(r['f0'], r['f1'], r['n'], round(r['h'] * 1000), 'landing', round(r['land'], 2)) for r in c['runs']])
        print('truss span', round(TRUSS['span'], 2), 'm; E1', round(EXT['E1']['L'], 2), 'm long, riser', round(EXT['E1']['h'] * 1000),
              '; E2', round(EXT['E2']['L'], 2), 'm, riser', round(EXT['E2']['h'] * 1000))
        print('boundary R at 145.2 / 160.2 / 182.7:', [round(boundary_r(b), 1) for b in (145.2, 160.2, 182.7)])
        print('ISSUES:' if issues else 'no issues', *issues, sep='\n  ')
    return issues

_built = False
def build():
    global _built
    if _built: return
    build_gf(); build_l1(); build_l2(); _built = True

if __name__ == '__main__':
    check()

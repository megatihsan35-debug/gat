"""Titik Temu v5 (3 Dec 2026, after the user's review of the v4 SketchUp + AutoCAD): STEPPED DISCS.
Answers to the 4 questions: stepped discs + roof terraces (wave roof dropped), GF R24 / L1 R20 / L2 R15.3, GF walkways
under both L1 voids, site from the user's site_c model (to come as .dae).

Section (radii are wall / column CENTRE lines unless said "edge"):
  open circle (rain vortex)  R0-8.0  : pool R3.5 at GF, court R3.5-8.0, L1 + L2 slabs stop at R8.0, roof oculus R2.5
  bridge (L1) / walk (L2)    R8.0-10.9 edges  - columns ring A 8.4, ring B 10.7
  slot void (L1)             R10.9-12.4 edges - over the GF arcade (arcade R8.0-12.45 = GF walkway under BOTH voids)
  cores                      R11.0-15.2 walls (stair + lift, 3 bays, GF -> L2)
  GF shops                   R12.45 glass - 20.1 ; stores 20.1-22.5 ; external wall 22.5 ; verandah to slab edge R24.0
  L1 rooms                   R12.5-19.9 ; terrace (GF roof) R20.0-24.0 ; L1 roof eave R21.2
  L2 rooms                   R11.0-15.2 ; terrace (L1 roof) R15.3-21.2 ; roof funnel rim R16.5
  column rings A 8.4 / B 10.7 / C 12.6 / D 15.1 / E 19.8 / F 22.4 - every column Dia 400 on every floor, set so it is flush
  with (never proud of) the outside face of the slab edge or external wall.
Levels as v4: plateau +3.000, GF +3.300, L1 +7.800, L2 +12.000; roof funnel top +17.200 at the rim -> +16.000 at the oculus
(water runs to the centre and falls as the rain vortex into the pool).
python3 v5/plan5.py -> brief / overlap / stair / site checks."""
import math, os, sys
import numpy as np
from shapely.geometry import Polygon, Point, LineString, MultiPolygon
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'v2'), os.path.join(HERE, '..', 'v3')]
import scheme as SC

# ------------------------------------------------------------------------------------------------ frame (as v4)
C = np.array([70.3, 27.0])
QIBLA = 292.3
def d(b): r = math.radians(b); return np.array([math.sin(r), math.cos(r)])
def tdir(b): r = math.radians(b); return np.array([math.cos(r), -math.sin(r)])
def P(r, b): return C + d(b) * r
def brg(p): v = np.asarray(p) - C; return math.degrees(math.atan2(v[0], v[1])) % 360
def rad(p): return float(np.hypot(*(np.asarray(p) - C)))
NB, DB, B0 = 24, 15.0, 2.7
def bc(k): return B0 + DB * k
def g(k): return B0 - DB / 2 + DB * k
GRIDS = [g(k) for k in range(NB)]
def grid_no(b): return int(round((b - g(0)) / DB)) % NB + 1

# ------------------------------------------------------------------------------------------------ radii
RING = dict(A=8.4, B=10.7, C=12.6, D=15.1, E=19.8, F=22.4)
R_POOL, R_OC, R_VOID = 3.5, 2.5, 8.0          # pool, roof oculus, open circle (L1 + L2 slab inner edge)
R_BR1 = 10.9                                  # bridge / L2 walk outer edge
R_SLOT1 = 12.4                                # slot void outer edge (= L1 room inner face, GF shopfront glass face)
R_GAL = 11.0                                  # core inner wall + L2 room inner wall (centre)
R_SHOP = 12.45                                # GF shopfront glass centre (0.10)
R_IN = 12.5                                   # L1 room inner wall centre (0.20, 12.4-12.6)
R_MID = 15.2                                  # core outer wall / L2 outer wall centre (15.1-15.3)
R_L2E = 15.3                                  # L2 outer face
R_L1W, R_L1E = 19.9, 20.0                     # L1 outer wall centre / face (ring E columns flush inside)
R_SHOPSTORE = 20.1
R_GF = 22.5                                   # GF external wall centre (22.4-22.6, ring F flush inside)
R_GFE = 24.0                                  # GF slab edge = L1 terrace edge
R_L1R = 21.2                                  # L1 roof (L2 terrace) slab edge = eave over the L1 terrace walk
R_RIM = 16.5                                  # roof funnel rim
R_DH = 14.9                                   # bays 7-12: L1 roof inner edge (double-height gallery + hall inside it)
DH_BAYS = (7, 8, 9, 10, 11, 12)
WALK_W = 3.0                                  # piers across the slot (gates, gallery, hall)

# ------------------------------------------------------------------------------------------------ levels
ROAD = 0.0; PLATEAU = 3.0
FFL = dict(GF=3.3, L1=7.8, L2=12.0)
FIN, SLAB = 0.05, 0.150                       # finish + RC slab (v4 F2R build-up)
BEAM_R, BEAM_RING, BEAM_EDGE = 0.600, 0.750, 0.900
COL = 0.400
RISE = {('GF', 'L1'): (4.5, 26), ('L1', 'L2'): (4.2, 24)}
ROOF_RIM_Z, ROOF_OC_Z, ROOF_T, ROOF_GLASS_T = 17.2, 16.0, 0.35, 0.10
def roof_top(r):
    """funnel roof top level at radius r (falls to the oculus)"""
    r = min(max(r, R_OC), R_RIM)
    return ROOF_OC_Z + (ROOF_RIM_Z - ROOF_OC_Z) * (r - R_OC) / (R_RIM - R_OC)
def roof_under(r): return roof_top(r) - ROOF_T
def soffit(fl): return FFL[fl] - FIN - SLAB

# ------------------------------------------------------------------------------------------------ zoning
GATES = {'TIMUR': 2, 'SELATAN': 12, 'TENGAH': 16, 'UTARA': 21}
GATE_RANK = {'SELATAN': 'MAIN ROAD FOOTPATH (STEPS)', 'TENGAH': 'DROP-OFF + PARKING',
             'UTARA': 'ISTANA HILL PATH', 'TIMUR': 'FUTSAL + RIVERSIDE NORTH'}
PLAZA = (9, 10)
CORES = {'A': dict(ks=(4, 5, 6), lift_end='hi', name='CORE A'),
         'B': dict(ks=(13, 14, 15), lift_end='lo', name='CORE B')}
L2_BAYS = [13, 14, 15] + list(range(16, 24)) + [0, 1, 2, 3, 4, 5, 6]       # crescent core B -> west -> north -> core A
PIERS = [M_ for M_ in (bc(2), bc(12), bc(16), bc(21))] + [bc(8), bc(9), bc(10)]  # L1 walkways across the slot

def sector(b0, b1, r0, r1, step=1.0):
    n = max(2, int(math.ceil(abs(b1 - b0) / step)) + 1)
    bs = np.linspace(b0, b1, n)
    pts = [tuple(P(r1, b)) for b in bs] + ([tuple(C)] if r0 <= 1e-9 else [tuple(P(r0, b)) for b in bs[::-1]])
    return Polygon(pts)
def disc(r, n=192): return Point(C).buffer(r, n)
def ann(r0, r1): return disc(r1).difference(disc(r0))
def chord_cut(b0, b1, r): return Polygon([tuple(C), tuple(P(r, b0)), tuple(P(r, b1))])

# ------------------------------------------------------------------------------------------------ the medium span
TRUSS = dict(b0=g(9), b1=g(11), r=23.8)                       # hall facade truss on the chord, ends on 2 columns
TRUSS['p0'], TRUSS['p1'] = P(TRUSS['r'], TRUSS['b0']), P(TRUSS['r'], TRUSS['b1'])
TRUSS['span'] = float(np.hypot(*(TRUSS['p1'] - TRUSS['p0'])))   # 12.32 m
TRUSS['depth'] = 3.70
TRUSS['panels'] = 4
TRUSS['chord'], TRUSS['web'] = 'SHS 250x250x12.5', 'SHS 150x150x10'
TRUSS['mid_r'] = TRUSS['r'] * math.cos(math.radians(15))
OMIT_COLS = {('E', g(10)), ('F', g(10))}                       # Laman Temu clear under the truss
OMIT_L1 = {('C', g(10)), ('D', g(10)), ('E', g(10))}            # the hall is column free (roof beams span g9-g11)
def core_omit():
    s = set()
    for c in CORES.values():
        ks = c['ks']
        for k in list(ks) + [ks[-1] + 1]:
            s.add(('C', g(k) % 360)); s.add(('D', g(k) % 360))
    return s
CORE_OMIT = core_omit()

def columns(fl):
    """[(ring, bearing, x, y, dia)] standing ON this floor"""
    out = []
    rings = dict(GF='ABCDEF', L1='ABCDE', L2='ABD')[fl]
    for rk in rings:
        r = RING[rk]
        for b in GRIDS:
            bb = b % 360
            if (rk, bb) in CORE_OMIT or (rk, b) in CORE_OMIT: continue
            if fl == 'GF' and (rk, b) in OMIT_COLS: continue
            if fl == 'L1' and (rk, b) in OMIT_L1: continue
            out.append((rk, bb, *P(r, b), COL))
    if fl == 'GF':                                             # the two truss-end columns at the slab edge (flush)
        for b in (g(9), g(11)): out.append(('T', b % 360, *P(TRUSS['r'], b), COL))
    return out

# ------------------------------------------------------------------------------------------------ rooms
ROOMS = []
WALL_T = dict(RC=0.20, EXT=0.20, INT=0.15, GL=0.10, RAIL=0.06)
class Door:
    def __init__(self, edge, at, w=1.0, kind='D', swing='in', hinge='L'):
        self.edge, self.at, self.w, self.kind, self.swing, self.hinge = edge, at, w, kind, swing, hinge
def room(fl, key, name, k0, k1=None, r0=None, r1=None, kind='room', brief=None, walls=None, doors=(), half=None,
         poly=None, furn=None, note='', ac=False):
    k1 = k0 if k1 is None else k1
    b0, b1 = g(k0), g(k1) + DB
    if half is not None: b0, b1 = g(k0) + DB / 2 * half, g(k0) + DB / 2 * (half + 1)
    w = dict(i='INT', o='INT', s0='INT', s1='INT'); w.update(walls or {})
    pg = poly if poly is not None else sector(b0, b1, r0, r1)
    r = dict(fl=fl, key=key, name=name, k0=k0, k1=k1, b0=b0, b1=b1, r0=r0, r1=r1, kind=kind, brief=brief, walls=w,
             doors=list(doors), poly=pg, furn=furn or kind, note=note, ac=ac)
    ROOMS.append(r); return r
def D(edge, at=0.5, w=1.0, kind='D', swing='in', hinge='L'): return Door(edge, at, w, kind, swing, hinge)

SHOPS = {0: ('A2-3', 'MELAKA', 'KUIH'), 1: ('A2-1', 'PAHANG', 'KUIH'), 11: ('A2-2', 'JOHOR', 'KUIH'), 23: ('A2-4', 'N. SEMBILAN', 'KUIH'),
         17: ('A1-1', 'SELANGOR + KL', 'INGREDIENTS'), 18: ('A1-2', 'PERAK', 'INGREDIENTS'),
         19: ('A1-4', 'KEDAH', 'INGREDIENTS'), 22: ('A1-3', 'PULAU PINANG', 'INGREDIENTS')}

def build_gf():
    fl = 'GF'
    for k, (code, state, typ) in SHOPS.items():
        room(fl, code, f'SHOP {code} · {state}', k, r0=R_SHOP, r1=R_SHOPSTORE, kind='shop', brief=(code[:2], 32),
             walls=dict(i='GL'), doors=[D('i', 0.5, 1.0, 'SF')], note=typ, ac=True)
        room(fl, code + 'S', 'STORE', k, r0=R_SHOPSTORE, r1=R_GF, kind='store', walls=dict(o='EXT'),
             doors=[D('i', 0.72, 0.9), D('o', 0.5, 1.0, swing='out')], note='shop back room')
    room(fl, 'G33', 'HAND WASH', 3, r0=R_SHOP, r1=16.8, kind='handwash', brief=('B3', 15), walls=dict(i=None))
    room(fl, 'G05', 'JANITOR', 3, r0=16.8, r1=17.9, kind='janitor', brief=('D3', 4), doors=[D('i', 0.5, 0.9, swing='out')])
    room(fl, 'G08', 'MDB · LAN / TELECOM', 3, r0=17.9, r1=R_GF, kind='plant', brief=('E4', 24), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 1.5, 'DD', swing='out')], note='TNB meter + MDB + LAN rack; door to the verandah')
    room(fl, 'G01', 'MALE TOILET', 4, r0=R_MID, r1=R_GF, kind='wc_m', brief=('D3', 20), walls=dict(o='EXT', i='RC'),
         doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'G02', 'FEMALE TOILET', 5, r0=R_MID, r1=R_GF, kind='wc_f', brief=('D3', 20), walls=dict(o='EXT', i='RC'),
         doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'G03', "PARENTS' ROOM · NURSING + NAPPY", 6, r0=R_MID, r1=R_GF, kind='parents', brief=('D3', 10),
         walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0, 'SL')], ac=True)
    room(fl, 'G31', 'CAFE SERVERY', 7, r0=R_SHOP, r1=16.65, kind='servery', brief=('A3', 0), walls=dict(i='GL', s1=None),
         doors=[D('i', 0.5, 1.0, 'OP')], ac=True)
    room(fl, 'G30', 'CAFE KITCHEN + STORE', 7, r0=16.65, r1=R_GF, kind='kitchen', brief=('A3', 23.6), walls=dict(o='EXT'),
         doors=[D('i', 0.3, 0.9), D('o', 0.5, 1.0, swing='out')])
    room(fl, 'G32', 'CAFE DINING', 8, r0=R_SHOP, r1=R_GF, kind='dining', brief=('A3', 32), walls=dict(i='GL', s1='GL', o='GL', s0=None),
         doors=[D('i', 0.5, 1.8, 'SL'), D('s1', 0.55, 1.8, 'SL')], ac=True, note='opens onto Laman Temu')
    room(fl, 'G20', 'SECURITY · FIRE CONTROL + WHEELCHAIRS', 13, r0=R_MID, r1=18.5, kind='security', brief=('D1', 14),
         walls=dict(i='RC', s0='GL'), doors=[D('s0', 0.5, 1.0)], ac=True, note='window + door onto the Selatan gate')
    room(fl, 'G21', 'FIRST AID', 13, r0=18.5, r1=R_GF, kind='firstaid', brief=('C', 15), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 1.2)], ac=True)
    room(fl, 'G06', 'STAFF RESTROOM (M) + LOCKERS', 14, r0=R_MID, r1=R_GF, kind='staff_m', brief=('D3', 28),
         walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0)])
    room(fl, 'G07', 'STAFF RESTROOM (F) + LOCKERS', 15, r0=R_MID, r1=R_GF, kind='staff_f', brief=('D3', 28),
         walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0)])
    room(fl, 'G11', 'FREEZER + DUMBWAITER', 20, r0=R_SHOP, r1=16.65, kind='freezer', brief=('E1', 15),
         walls=dict(i='EXT'), doors=[D('o', 0.5, 1.0)])
    room(fl, 'G10', 'LOADING + RECEIVING', 20, r0=16.65, r1=R_GFE - 0.1, kind='loading', brief=('E2', 30), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 3.0, 'RS'), D('s0', 0.35, 1.0)])

def hall_poly():
    tri = chord_cut(g(9), g(11), TRUSS['r'])
    return sector(g(9), g(11), R_IN, TRUSS['r'] + 0.5).intersection(tri).buffer(0)

def build_l1():
    """L1 rooms R12.5-19.9, doors onto the covered terrace walk (R20-21.2 under the eave) or into the gate passages;
    gates + 2-bay serambi are the only open bays."""
    fl = 'L1'
    S = 15.4                                                   # inner / outer split in the non-core bays
    room(fl, 'L01', 'HOUSEKEEPING STORE', 0, r0=R_IN, r1=R_L1W, kind='store', brief=('E7', 12), walls=dict(o='EXT', i='EXT'),
         doors=[D('o', 0.5, 1.2, 'DD', swing='out')])
    room(fl, 'L06', 'JANITOR', 1, r0=R_IN, r1=14.0, kind='janitor', brief=('E7', 4), walls=dict(i='EXT'), doors=[D('s1', 0.5, 0.9, swing='out')])
    room(fl, 'L07', 'LAN', 1, r0=14.0, r1=S, kind='plant', brief=('E4', 4), doors=[D('s1', 0.5, 0.9, swing='out')])
    room(fl, 'L02', "CLEANERS' REST", 1, r0=S, r1=R_L1W, kind='rest', brief=('E7', 12), walls=dict(o='EXT'),
         doors=[D('s1', 0.5, 1.0)], ac=True)
    room(fl, 'L30', 'GALLERY STAFF', 3, r0=R_IN, r1=S, kind='office', brief=('B1', 10), walls=dict(i='EXT'), doors=[D('s0', 0.5, 0.9)], ac=True)
    room(fl, 'L31', 'GALLERY STORAGE', 3, r0=S, r1=R_L1W, kind='store', brief=('B1', 20), walls=dict(o='EXT'), doors=[D('s0', 0.5, 1.5, 'DD')])
    room(fl, 'L04', 'MALE TOILET', 4, r0=R_MID, r1=R_L1W, kind='wc_m', brief=('D3', 20), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'L05', 'FEMALE TOILET', 5, r0=R_MID, r1=R_L1W, kind='wc_f', brief=('D3', 20), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'L11', 'EQUIPMENT STORE', 6, r0=R_MID, r1=R_L1W, kind='store', brief=('B2', 12), walls=dict(o='EXT', i='RC'),
         doors=[D('o', 0.5, 1.5, 'DD', swing='out')])
    room(fl, 'L32', 'LOCAL FOOD HERITAGE GALLERY (DOUBLE HEIGHT)', 7, 8, r0=R_IN, r1=R_L1W, kind='gallery', brief=('B1', 45),
         walls=dict(i='GL', o='EXT'), doors=[D('i', 0.75, 1.8, 'SL'), D('o', 0.5, 1.8, 'SL')], ac=True,
         note='entered from the bridge by its pier; no L2 above - lit by the clerestory under the roof rim')
    room(fl, 'L12', 'MULTIPURPOSE HALL · DAPUR REWANG', 9, 10, r0=R_IN, r1=TRUSS['r'], kind='hall', brief=('B2', 70), poly=hall_poly(),
         walls=dict(i='GL', o='GL', s0='INT', s1='INT'), doors=[D('i', 0.25, 1.8, 'SL'), D('i', 0.75, 1.8, 'SL'),
                                                              D('s0', 0.85, 1.5, 'DD', swing='out'), D('s1', 0.85, 1.5, 'DD', swing='out')],
         ac=True, note='over Laman Temu; facade = the 12.3 m truss')
    room(fl, 'L10', 'FURNITURE STORE', 11, r0=R_IN, r1=R_L1W, kind='store', brief=('B2', 15), walls=dict(o='EXT', i='EXT'),
         doors=[D('s0', 0.35, 1.5, 'DD'), D('s1', 0.5, 1.5, 'DD')])
    room(fl, 'L21', 'RECEPTION + WAITING', 13, r0=R_MID, r1=R_L1W, kind='reception', brief=('C', 12), walls=dict(o='EXT', i='RC', s0='GL'),
         doors=[D('s0', 0.5, 1.0, 'SL')], ac=True)
    room(fl, 'L24', 'MAIN OFFICE', 14, 15, r0=R_MID, r1=R_L1W, kind='office', brief=('C', 30), walls=dict(o='EXT', i='RC'),
         doors=[D('s0', 0.5, 1.0), D('s1', 0.5, 1.0)], ac=True)
    room(fl, 'L27', 'OFFICE STORE', 17, r0=R_IN, r1=S, kind='store', brief=('C', 8), walls=dict(i='EXT'), doors=[D('s0', 0.5, 0.9)])
    room(fl, 'L25', "MANAGER'S OFFICE", 17, r0=S, r1=R_L1W, kind='manager', brief=('C', 15), walls=dict(o='EXT'), doors=[D('s0', 0.5, 0.9)], ac=True)
    room(fl, 'L26', 'MEETING ROOM', 18, r0=R_IN, r1=R_L1W, kind='meeting', brief=('C', 20), walls=dict(o='EXT', i='EXT'),
         doors=[D('o', 0.5, 1.0)], ac=True)
    room(fl, 'L22', 'PANTRY + STAFF LOUNGE', 19, r0=R_IN, r1=R_L1W, kind='pantry', brief=('C', 10), walls=dict(o='EXT', i='EXT'),
         doors=[D('o', 0.5, 1.0)], ac=True)
    room(fl, 'L23', 'STAFF TOILET (OKU)', 20, r0=R_IN, r1=S, kind='wc_oku', brief=('C', 8), walls=dict(i='EXT'), doors=[D('s1', 0.5, 1.0, 'SL')])
    room(fl, 'L13', 'DRY STORE + DUMBWAITER', 20, r0=S, r1=R_L1W, kind='store', brief=('E1', 15), walls=dict(o='EXT'), doors=[D('s1', 0.5, 1.0)])
    room(fl, 'L50', 'SERAMBI UTARA · SHADED LOUNGE', 22, 23, r0=R_IN, r1=R_L1W, kind='terrace', brief=None,
         walls=dict(i='RAIL', o=None, s0='INT', s1='INT'), note='seating facing Istana hill; open to the terrace')

def build_l2():
    fl = 'L2'
    room(fl, 'M13', 'FEMALE WUDHU + CHANGING', 16, r0=R_GAL, r1=R_MID, kind='wudhu_f', brief=('D2', 0), walls=dict(o='EXT'), doors=[D('i', 0.5, 0.9)])
    room(fl, 'M12', 'FEMALE PRAYER ROOM', 17, 18, r0=R_GAL, r1=R_MID, kind='surau', brief=('D2', 28), walls=dict(o='EXT'), doors=[D('i', 0.2, 1.0)], ac=True)
    room(fl, 'M10', 'MALE PRAYER ROOM', 19, 20, r0=R_GAL, r1=R_MID, kind='surau', brief=('D2', 28), walls=dict(o='EXT'), doors=[D('i', 0.8, 1.0)], ac=True)
    room(fl, 'M11', 'MALE WUDHU', 21, r0=R_GAL, r1=R_MID, kind='wudhu_m', brief=('D2', 0), walls=dict(o='EXT'), doors=[D('i', 0.5, 0.9)])
    room(fl, 'M14', 'FAMILY WAITING', 22, 24, r0=R_GAL, r1=R_MID, kind='family', brief=('D2', 30), walls=dict(i='GL', o='GL'),
         doors=[D('i', 0.5, 1.8, 'SL'), D('o', 0.5, 1.8, 'SL')], ac=True, note='opens onto the L2 terrace')
    room(fl, 'M15', 'JANITOR', 1, r0=R_GAL, r1=13.1, kind='janitor', brief=('D2', 5), doors=[D('i', 0.5, 0.9)])
    room(fl, 'M16', 'LAN', 1, r0=13.1, r1=R_MID, kind='plant', brief=('E4', 4), walls=dict(o='EXT'), doors=[D('s1', 0.5, 0.9)])
    room(fl, 'M20', 'TERRACE LANDING', 2, 3, r0=R_GAL, r1=R_MID, kind='landing', brief=None,
         walls=dict(i=None, o=None, s0='INT', s1='RC'), note='from the L2 walk out to the L2 terrace (L1 roof)')

# ------------------------------------------------------------------------------------------------ cores
CW, CWELL = 1.60, 0.80
LIFT_W, LIFT_D = 2.0, 2.0
GO = 0.275
def core(key):
    c = dict(CORES[key]); ks = c['ks']
    c['b0'], c['b1'] = g(ks[0]), g(ks[-1]) + DB
    ri, ro = R_GAL + 0.10, R_MID - 0.10
    c['ri'], c['ro'] = ri, ro
    c['rA'] = (ri, ri + CW); c['rB'] = (ro - CW, ro)
    c['wA'], c['wB'] = ri + CW / 2, ro - CW / 2
    s = 1 if c['lift_end'] == 'lo' else -1
    bl = c['b0'] if s == 1 else c['b1']
    phiL = math.degrees((0.10 + LIFT_W + 0.10) / ri)
    c['b_sep'] = bl + s * phiL
    c['lift'] = (bl + s * math.degrees(0.10 / ri), c['b_sep'] - s * math.degrees(0.10 / ri))
    c['lift_r'] = (ri, ri + LIFT_D); c['riser_r'] = (ri + LIFT_D + 0.20, ro)
    be = c['b1'] if s == 1 else c['b0']
    c['s'], c['b_end'] = s, be
    wl = c['wA']
    st0 = c['b_sep'] + s * math.degrees(0.10 / wl); st1 = be - s * math.degrees(0.10 / wl)
    c['stair_b'] = (st0, st1)
    arc = abs(st1 - st0) * math.pi / 180 * wl
    c['runs'] = []
    for (f0, f1), (H, n) in RISE.items():
        nA = n // 2; goings = nA - 1
        land = (arc - goings * GO) / 2
        c['runs'].append(dict(f0=f0, f1=f1, n=n, nA=nA, nB=n - nA, h=H / n, land=land, goings=goings))
    c['poly'] = sector(c['b0'], c['b1'], R_GAL, R_MID)
    return c
CORE = {k: core(k) for k in CORES}

# ------------------------------------------------------------------------------------------------ external stairs
def ext_stairs():
    out = {}
    # E1: L1 terrace (bay 11, beside the hall) -> Laman Temu top terrace +3.300, radial on 163.5
    H = FFL['L1'] - 3.30; n = 26
    out['E1'] = dict(name='TANGGA ANJUNG (E1)', b=163.5, w=2.0, r0=R_GFE, seq=[('flight', 13), ('land', 1.8), ('flight', 13)],
                     h=H / n, z0=FFL['L1'], go=0.28, kind='radial')
    # E2: north escape, tangential outside the terrace edge, L1 terrace -> plateau +3.000
    out['E2'] = dict(name='E2 ESCAPE STAIR', b=g(0) + 2.0, w=1.5, rc=R_GFE + 0.9, seq=[('land', 1.8), ('flight', 14), ('land', 1.8), ('flight', 14)],
                     h=(FFL['L1'] - PLATEAU) / 28, z0=FFL['L1'], go=0.28, kind='tangential')
    for k, s in out.items():
        s['L'] = sum(n if t == 'land' else (n - 1) * s['go'] for t, n in s['seq'])
    return out
EXT = ext_stairs()
def ext_stair_frame(s):
    if s['kind'] == 'radial':
        a = d(s['b']); n = tdir(s['b']); O = P(s['r0'], s['b'])
    else:
        a = tdir(s['b']); n = d(s['b']); O = C + d(s['b']) * s['rc']
    return O, a, n

# ------------------------------------------------------------------------------------------------ site (as v4, terraces 2.5 m closer)
TERR_R = [31.5, 34.0, 36.5, 39.0, 41.5, 44.0, 46.5]
TERR_Z = [3.30, 2.85, 2.40, 1.95, 1.50, 1.05, 0.60]
PLAZA_B = (128.0, 166.0)
RAMP = dict(b=123.5, r0=31.5, legs=3, run=7.5, land=1.5, w=1.5, slope=1 / 15.0)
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
DRIVE_W = 6.0
DRIVE_ARC = dict(r=34.0, b0=228.0, b1=292.0)
ENTRY = (24.0, -3.4)
def drive_line():
    pts = [ENTRY, (30.5, 1.5), tuple(P(34.0, 224.0))]
    pts += [tuple(P(34.0, b)) for b in np.linspace(DRIVE_ARC['b0'], DRIVE_ARC['b1'], 33)]
    return LineString(pts)
YARD = Polygon([tuple(P(31.0, 292.0)), tuple(P(43.5, 290.0)), tuple(P(42.5, 312.0)), tuple(P(33.0, 318.0)), tuple(P(27.5, 312.0))])
LAYBY = sector(236.0, 250.0, 28.5, 31.0)
PARK = []
def _parking():
    b = 246.0
    for i, (kind, w) in enumerate([('OKU', 3.6)] + [('STAFF', 2.5)] * 5):
        db = math.degrees(w / 39.5)
        PARK.append((kind, sector(b, b + db, 37.0, 42.0, 0.25))); b += db
_parking()
MOTO = Polygon([(33.0, -0.6), (41.0, -1.7), (41.6, 1.6), (33.6, 2.7)])
BIKE = Polygon([(42.5, -1.9), (48.5, -2.7), (49.0, -0.2), (43.0, 0.6)])

# ------------------------------------------------------------------------------------------------ checks
def check(verbose=True):
    build()
    issues, notes = [], []
    rows = []
    for r in ROOMS:
        a = r['poly'].area
        net = r['poly'].buffer(-0.075, join_style=2).area
        b = r['brief']
        ok = '' if not b or not b[1] else ('OK' if net >= 0.95 * b[1] else 'SMALL')
        if ok == 'SMALL': issues.append(f"{r['key']} {r['name']} net {net:.1f} < brief {b[1]}")
        wi = math.radians(r['b1'] - r['b0']) * r['r0'] if r['r0'] else 9
        if r['kind'] not in ('terrace', 'landing') and wi < 2.4 - 1e-6 and r['key'] != 'L12':
            issues.append(f"{r['key']} narrow end {wi:.2f} m")
        rows.append((r['fl'], r['key'], r['name'], b, round(a, 1), round(net, 1), ok))
    for fl in ('GF', 'L1', 'L2'):
        rs = [r for r in ROOMS if r['fl'] == fl]
        cps = [c['poly'] for c in CORE.values()]
        for i, a in enumerate(rs):
            for c in cps:
                if a['poly'].intersection(c).area > 0.05: issues.append(f"{fl} {a['key']} overlaps a core")
            for b_ in rs[i + 1:]:
                if a['poly'].intersection(b_['poly']).area > 0.05: issues.append(f"{fl} {a['key']} overlaps {b_['key']}")
        # every non-gate, non-core bay used (no leftover bays) on GF and L1; L2 only on its crescent
        used = unary_union([r['poly'] for r in rs] + cps)
        for k in range(NB):
            if fl == 'GF' and (k in GATES.values() or k in PLAZA): continue
            if fl == 'L1' and k in GATES.values(): continue
            if fl == 'L2' and k not in L2_BAYS: continue
            r0 = R_SHOP if fl == 'GF' else (R_IN if fl == 'L1' else R_GAL)
            r1 = R_GF if fl == 'GF' else (R_L1W if fl == 'L1' else R_MID)
            bay = sector(g(k) + 0.2, g(k) + DB - 0.2, r0 + 0.1, r1 - 0.1)
            left = bay.difference(used).area
            if left > 0.5: issues.append(f'{fl} bay k{k}: {left:.1f} m2 not assigned (negative space)')
    for gk, k in GATES.items():
        gp = sector(g(k) + 0.1, g(k) + DB - 0.1, R_SHOP, R_GF)
        for r in ROOMS:
            if r['fl'] == 'GF' and r['poly'].intersection(gp).area > 0.05: issues.append(f'{gk} gate blocked by {r["key"]}')
    for k, c in CORE.items():
        for run in c['runs']:
            if run['land'] < CW - 0.02: issues.append(f'core {k} {run["f0"]}-{run["f1"]} landing {run["land"]:.2f} < {CW}')
            if run['h'] > 0.180: issues.append(f'core {k} riser {run["h"]:.3f}')
        gi = GO * c['ri'] / c['wA']
        if gi < 0.255 - 1e-3: issues.append(f'core {k} going at the inner edge {gi:.3f}')
    if not 10.0 <= TRUSS['span'] <= 15.0: issues.append(f"truss span {TRUSS['span']:.2f}")
    # columns never proud of a slab edge / external face
    for fl, edge in (('GF', R_GFE), ('L1', R_L1E), ('L2', R_L2E)):
        for rk, b, x, y, dia in columns(fl):
            rr = rad((x, y))
            if rr + dia / 2 > (R_GFE if rk == 'T' else edge) + 1e-6 and not (fl == 'GF' and rk in 'EF'):
                issues.append(f'{fl} column {rk} {b:.1f} proud of the edge ({rr + dia / 2:.2f})')
            if rr - dia / 2 < R_VOID - 1e-6 and fl != 'GF': issues.append(f'{fl} column {rk} {b:.1f} inside the open circle')
    for rk, rr in RING.items():
        pass
    for nm, gg in [('yard', YARD), ('layby', LAYBY)] + [(f'park{i}', p) for i, (_, p) in enumerate(PARK)] + [('moto', MOTO), ('bike', BIKE)]:
        if not SITE.buffer(0.01).contains(gg): issues.append(f'{nm} outside the site')
    drv = drive_line().buffer(DRIVE_W / 2, cap_style=2)
    if drv.intersection(disc(R_GFE + 1.0)).area > 0.01: issues.append('drive hits the building')
    O, a, n = ext_stair_frame(EXT['E1']); e1end = O + a * EXT['E1']['L']
    if not (TERR_R[0] - 0.01 <= rad(e1end) <= TERR_R[1]): notes.append(f'E1 lands at R{rad(e1end):.2f} (T0 = R{R_GFE}-{TERR_R[1]})')
    if verbose:
        tot = {}
        for fl, key, name, b, a, net, ok in rows:
            tot[fl] = tot.get(fl, 0) + a
            print(f'{fl:3} {key:6} {name[:44]:44} brief {str(b):14} gross {a:6.1f} net {net:6.1f} {ok}')
        print('floor totals (rooms only):', {k: round(v) for k, v in tot.items()})
        print('GFA (slab outlines): GF', round(disc(R_GF + 0.1).area), 'L1', round(disc(R_L1E).difference(disc(R_VOID)).area),
              'L2', round(sector(g(13), g(7) + 360, R_VOID, R_L2E).area))
        for k, c in CORE.items():
            print('core', k, 'stair bearings', [round(x, 2) for x in c['stair_b']], 'lift', [round(x, 2) for x in c['lift']],
                  [(r['f0'], r['f1'], r['n'], round(r['h'] * 1000), 'landing', round(r['land'], 2)) for r in c['runs']])
        print('truss span', round(TRUSS['span'], 2), '; E1', round(EXT['E1']['L'], 2), 'm, lands R', round(rad(e1end), 2),
              '; E2', round(EXT['E2']['L'], 2), 'm')
        print('NOTES:', *notes, sep='\n  ') if notes else None
        print('ISSUES:' if issues else 'no issues', *issues, sep='\n  ')
    return issues

_built = False
def build():
    global _built
    if _built: return
    build_gf(); build_l1(); build_l2(); _built = True

if __name__ == '__main__':
    check()

"""Titik Temu v6 (3 Dec 2026, after the user's review of v5): the v4 form back (drum + hanging fin ring + 3-tier wave roof
+ funnel), fixed:
  * one MEDIUM-SPAN frame: 12 radial frames at 30 deg, only TWO column rings 15.0 m apart (A R9.0 at the court edge,
    B R24.0 in the fin line). Columns DIA 600, the same on every floor, GF to roof. No columns in between.
  * the L1 bridge runs round the court with a void on both sides: the court (inside) and a 1.4 m slot over the GF arcade
    (outside). Nothing but circulation is under a void - no shop or toilet can be seen from L1.
  * the four L1 bays over the GF gates are open passages (bridge -> fin walk), the old walkways on the gate axes.
  * the L2 crescent held only the surau: it moved down to L1, so L1 has no leftover bays and the roof form stays.
  * rain vortex instead of the mast: the funnel roof drains to the 2.5 m oculus and the water falls into the court pool.
  * site = the user's SketchUp site (site6.py): their boundary, lanes, roads and 2 m contours; levels = their heights.
Frame: local metres (site6.OX/OY = the user's model coordinates of the origin), x east, y north, bearings clockwise from N.
python3 v6/plan6.py -> brief / overlap / negative-space / access / stair / structure / site checks."""
import math, os, sys
import numpy as np
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, box
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import site6 as ST

# ------------------------------------------------------------------------------------------------ frame
C = np.array([44.0, 27.8])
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
FRAMES = [g(k) for k in range(1, NB, 2)]                  # the 12 column frames (odd grid lines, 30 deg apart)
def grid_no(b): return int(round((b - g(0)) / DB)) % NB + 1

# ------------------------------------------------------------------------------------------------ radii (centre lines unless said)
RING = dict(A=9.0, B=24.0)                     # the two column rings: span 15.0 m
COL = 0.600
R_POOL, R_OC = 3.0, 2.5                        # court pool, roof oculus (the water curtain falls at R2.42)
R_COURT = 8.7                                  # court edge (column faces R8.7-9.3)
R_BR0, R_BR1 = 8.8, 11.6                       # L1 bridge: over ring beam A (columns R8.7-9.3 stand in its inner edge) to the slot
R_SLOT1 = 13.0                                 # slot outer edge = L1 room inner face = GF shopfront glass face
R_SHOP = 13.05                                 # GF shopfront glass centre (0.10)
R_IN = 13.1                                    # L1 room inner wall centre (0.20, 13.0-13.2)
R_GAL = 11.7                                   # core inner wall centre (11.6-11.8): the cores stand on the bridge edge
R_MID = 15.9                                   # core outer wall centre (15.8-16.0)
R_SPLIT = 17.5                                 # L1 front / back rooms
R_SHOPSTORE = 19.5                             # GF shop sales / back store
R_GF = 22.0                                    # GF + L1 external wall centre (21.9-22.1): the two facades stack
R_WALK1 = 23.7                                 # L1 fin walk R22.1-23.7 (column inner face)
R_EDGE = 24.3                                  # GF verandah + L1 slab edge = column outer face (ring B flush)
WALL_T = dict(RC=0.20, EXT=0.20, INT=0.15, GL=0.10, RAIL=0.06)

# ------------------------------------------------------------------------------------------------ levels (RL = the user's site heights)
FFL = dict(GF=7.5, L1=12.0)
FIN, SLAB = 0.05, 0.200                        # finish + RC slab 200 (spans up to 6.3 m between radial beams)
BEAM_P, BEAM_S, BEAM_RING_A, BEAM_EDGE, BEAM_SLOT = 0.900, 0.750, 0.750, 1.000, 0.600
RISE = {('GF', 'L1'): (4.5, 26)}               # 26 risers of 173 mm
POD_H = 3.6                                    # small rooms on L1 are pods: lid at L1 + 3.6 under the big roof
def soffit(fl): return FFL[fl] - FIN - SLAB
DZ6 = FFL['GF'] - 3.3                          # v4 form lifted to the v6 ground floor
# ---- the wave roof (v4 form): outer tier W(b), middle tier W + 1.8, funnel rim W + 3.6 falling to the oculus
sys.path[:0] = [os.path.join(HERE, '..', 'v2')]
import scheme as SC
def W(b): return SC.roof_h(b) + 2.4 + DZ6          # v3 wave (GF +0.9) -> v4 (+2.4, GF +3.3) -> v6 (GF +7.5)
STEP_T = 1.8
T_OUT = (18.6, 25.8)                           # outer tier: over the L1 outer rooms + fin walk, 1.5 m eave past the fins
T_MID = (14.4, 19.2)                           # middle tier: clerestory over T_OUT where they overlap (R18.6-19.2)
R_FUN = 15.0                                   # funnel: rim R15.0 (clerestory over T_MID R14.4-15.0) to the oculus
Z_OC = FFL['GF'] + 10.5                        # oculus rim level
ROOF_T, MID_T, FUN_T = 0.50, 0.40, 0.35
R_GLASS = 8.4                                  # funnel glazed inside R8.4 (court + bridge edge in daylight), solid outside
def out_top(b): return W(b)
def mid_top(b): return W(b) + STEP_T
def fun_rim(b): return W(b) + 2 * STEP_T
def fun_top(r, b):
    r = min(max(r, R_OC), R_FUN)
    return Z_OC + (fun_rim(b) - Z_OC) * (r - R_OC) / (R_FUN - R_OC)
def roof_under(x, y):
    """underside of the lowest roof element over (x, y): what a wall, glazing or column below meets"""
    r, b = rad((x, y)), brg((x, y)); c = []
    if r <= R_FUN: c.append(fun_top(r, b) - FUN_T)
    if T_MID[0] <= r <= T_MID[1]: c.append(mid_top(b) - MID_T)
    if T_OUT[0] <= r <= T_OUT[1]: c.append(out_top(b) - ROOF_T)
    return min(c) if c else out_top(b) - ROOF_T

# ------------------------------------------------------------------------------------------------ zoning
GATES = {'TIMUR': 2, 'SELATAN': 12, 'TENGAH': 16, 'UTARA': 21}
GATE_RANK = {'SELATAN': 'MAIN ROAD (STEPS)', 'TENGAH': 'DROP-OFF + PARKING (WEST LANE)',
             'UTARA': 'NORTH LANE + ISTANA HILL PATH', 'TIMUR': 'TAMAN TIMUR + JALAN IBRAHIM'}
PLAZA = (9, 10)
CORES = {'A': dict(ks=(4, 5, 6), lift_end='hi', name='CORE A'),
         'B': dict(ks=(13, 14, 15), lift_end='lo', name='CORE B')}
LINK_W = 1.8                                   # L1 links across the slot (bridge -> room doors)

def sector(b0, b1, r0, r1, step=1.0):
    n = max(2, int(math.ceil(abs(b1 - b0) / step)) + 1)
    bs = np.linspace(b0, b1, n)
    pts = [tuple(P(r1, b)) for b in bs] + ([tuple(C)] if r0 <= 1e-9 else [tuple(P(r0, b)) for b in bs[::-1]])
    return Polygon(pts)
def disc(r, n=192): return Point(C).buffer(r, n)
def ann(r0, r1): return disc(r1).difference(disc(r0))
def chord_cut(b0, b1, r): return Polygon([tuple(C), tuple(P(r, b0)), tuple(P(r, b1))])

# ------------------------------------------------------------------------------------------------ structure
TRUSS = dict(b0=g(9), b1=g(11), r=RING['B'])                    # the hall facade: storey-deep truss on frame bay g9-g11
TRUSS['p0'], TRUSS['p1'] = P(TRUSS['r'], TRUSS['b0']), P(TRUSS['r'], TRUSS['b1'])
TRUSS['span'] = float(np.hypot(*(TRUSS['p1'] - TRUSS['p0'])))   # 12.42 m (every outer bay is the same medium span)
TRUSS['depth'] = 3.70
TRUSS['panels'] = 4
TRUSS['chord'], TRUSS['web'] = 'SHS 250x250x12.5', 'SHS 150x150x10'
SPAN_RADIAL = RING['B'] - RING['A']                             # 15.0 m
SPAN_OUTER = 2 * RING['B'] * math.sin(math.radians(15))         # 12.42 m
SPAN_INNER = 2 * RING['A'] * math.sin(math.radians(15))         # 4.66 m
def columns(fl):
    """[(ring, bearing, x, y, dia)] standing on this floor: 12 frames x 2 rings, every floor, nothing else"""
    return [(rk, b % 360, *P(r, b), COL) for rk, r in RING.items() for b in FRAMES]

# ------------------------------------------------------------------------------------------------ rooms
ROOMS = []
class Door:
    def __init__(self, edge, at, w=1.0, kind='D', swing='in', hinge='L'):
        self.edge, self.at, self.w, self.kind, self.swing, self.hinge = edge, at, w, kind, swing, hinge
def D(edge, at=0.5, w=1.0, kind='D', swing='in', hinge='L'): return Door(edge, at, w, kind, swing, hinge)
TALL = {'gallery', 'hall', 'surau', 'family', 'reception', 'dining', 'passage'}   # L1 rooms open to the roof; the rest are pods
def room(fl, key, name, k0, k1=None, r0=None, r1=None, kind='room', brief=None, walls=None, doors=(), half=None,
         poly=None, furn=None, note='', ac=False, link=None):
    k1 = k0 if k1 is None else k1
    b0, b1 = g(k0), g(k1) + DB
    if half is not None: b0, b1 = g(k0) + DB / 2 * half, g(k0) + DB / 2 * (half + 1)
    w = dict(i='INT', o='INT', s0='INT', s1='INT'); w.update(walls or {})
    pg = poly if poly is not None else sector(b0, b1, r0, r1)
    r = dict(fl=fl, key=key, name=name, k0=k0, k1=k1, b0=b0, b1=b1, r0=r0, r1=r1, kind=kind, brief=brief, walls=w,
             doors=list(doors), poly=pg, furn=furn or kind, note=note, ac=ac, link=link)
    ROOMS.append(r); return r

SHOPS = {0: ('A2-3', 'MELAKA', 'KUIH'), 1: ('A2-1', 'PAHANG', 'KUIH'), 11: ('A2-2', 'JOHOR', 'KUIH'), 23: ('A2-4', 'N. SEMBILAN', 'KUIH'),
         17: ('A1-1', 'SELANGOR + KL', 'INGREDIENTS'), 18: ('A1-2', 'PERAK', 'INGREDIENTS'),
         19: ('A1-4', 'KEDAH', 'INGREDIENTS'), 22: ('A1-3', 'PULAU PINANG', 'INGREDIENTS')}

def build_gf():
    fl = 'GF'
    for k, (code, state, typ) in SHOPS.items():
        room(fl, code, f'SHOP {code} · {state}', k, r0=R_SHOP, r1=R_SHOPSTORE, kind='shop', brief=(code[:2], 32, code + 'S'),
             walls=dict(i='GL'), doors=[D('i', 0.5, 1.0, 'SF')], note=typ, ac=True)
        room(fl, code + 'S', 'STORE', k, r0=R_SHOPSTORE, r1=R_GF, kind='store', walls=dict(o='EXT'),
             doors=[D('i', 0.72, 0.9), D('o', 0.5, 1.0, swing='out')], note='shop back room, back door to the verandah')
    room(fl, 'G33', 'HAND WASH', 3, r0=R_SHOP, r1=17.2, kind='handwash', brief=('B3', 15), walls=dict(i=None), note='open to the arcade')
    room(fl, 'G08', 'MDB · LAN / TELECOM', 3, r0=17.2, r1=R_GF, kind='plant', brief=('E4', 24), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 1.5, 'DD', swing='out')], note='TNB meter + MDB + LAN rack; door to the verandah')
    room(fl, 'G01', 'MALE TOILET', 4, r0=R_MID, r1=R_GF, kind='wc_m', brief=('D3', 20), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'G02', 'FEMALE TOILET', 5, r0=R_MID, r1=R_GF, kind='wc_f', brief=('D3', 20), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'G21', 'FIRST AID', 6, r0=R_MID, r1=R_GF, kind='firstaid', brief=('C', 15), walls=dict(o='EXT', i='RC'),
         doors=[D('o', 0.5, 1.2)], ac=True, note='beside core A + the Timur gate')
    room(fl, 'G31', 'CAFE SERVERY', 7, r0=R_SHOP, r1=17.0, kind='servery', brief=('A3', 0), walls=dict(i='GL', s1=None),
         doors=[D('i', 0.5, 1.0, 'OP')], ac=True)
    room(fl, 'G30', 'CAFE KITCHEN + STORE', 7, r0=17.0, r1=R_GF, kind='kitchen', brief=('A3', 23.6), walls=dict(o='EXT'),
         doors=[D('i', 0.3, 0.9), D('o', 0.5, 1.0, swing='out')])
    room(fl, 'G32', 'CAFE DINING', 8, r0=R_SHOP, r1=R_GF, kind='dining', brief=('A3', 32), walls=dict(i='GL', s1='GL', o='GL', s0=None),
         doors=[D('i', 0.5, 1.8, 'SL'), D('s1', 0.55, 1.8, 'SL')], ac=True, note='opens onto Laman Temu')
    room(fl, 'G20', 'SECURITY · FIRE CONTROL + WHEELCHAIRS', 13, r0=R_MID, r1=19.2, kind='security', brief=('D1', 14),
         walls=dict(i='RC', s0='GL'), doors=[D('s0', 0.5, 1.0)], ac=True, note='window + door onto the Selatan gate')
    room(fl, 'G03', "PARENTS' ROOM · NURSING + NAPPY", 13, r0=19.2, r1=R_GF, kind='parents', brief=('D3', 10), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 1.0, 'SL')], ac=True, note='by the main (Selatan) gate')
    room(fl, 'G06', 'STAFF RESTROOM (M) + LOCKERS', 14, r0=R_MID, r1=R_GF, kind='staff_m', brief=('D3', 28), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0)])
    room(fl, 'G07', 'STAFF RESTROOM (F) + LOCKERS', 15, r0=R_MID, r1=R_GF, kind='staff_f', brief=('D3', 28), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.0)])
    room(fl, 'G11', 'FREEZER + DUMBWAITER', 20, r0=R_SHOP, r1=17.0, kind='freezer', brief=('E1', 15), walls=dict(i='EXT'), doors=[D('s1', 0.5, 1.0)])
    room(fl, 'G05', 'JANITOR', 20, r0=17.0, r1=18.05, kind='janitor', brief=('D3', 4), doors=[D('s1', 0.5, 0.9, swing='out')])
    room(fl, 'G10', 'LOADING + RECEIVING', 20, r0=18.05, r1=23.6, kind='loading', brief=('E2', 30), walls=dict(o='EXT'),
         doors=[D('o', 0.5, 3.0, 'RS'), D('s1', 0.35, 1.0)])

R_HALL = RING['B'] - COL / 2                                    # hall glass on the chord through the column inner faces
def hall_poly():
    tri = chord_cut(g(9), g(11), R_HALL)
    return sector(g(9), g(11), R_IN, R_HALL + 0.5).intersection(tri).buffer(0)

def build_l1():
    """20 bays of rooms between the slot (R13.1) and the facade (R22.0); 4 open passages over the GF gates.
    front rooms (R13.1-17.5) open onto LINKS from the bridge, back rooms onto the fin walk (R22.1-23.7) or a passage."""
    fl = 'L1'; S = R_SPLIT
    # north: office suite (staff side, beside the Utara + Timur passages)
    room(fl, 'L21', 'RECEPTION + WAITING', 22, r0=R_IN, r1=S, kind='reception', brief=('C', 12), walls=dict(i='GL'),
         doors=[D('i', 0.5, 1.2, 'SL'), D('s0', 0.5, 1.0)], ac=True, link=bc(22))
    room(fl, 'L22', 'PANTRY + STAFF LOUNGE', 22, r0=S, r1=R_GF, kind='pantry', brief=('C', 10), walls=dict(o='EXT'),
         doors=[D('s0', 0.5, 1.0), D('i', 0.5, 0.9)], ac=True)
    room(fl, 'L23', 'STAFF TOILET (OKU)', 23, r0=R_IN, r1=15.4, kind='wc_oku', brief=('C', 8), doors=[D('s0', 0.5, 1.0, 'SL')])
    room(fl, 'L27', 'OFFICE STORE', 23, r0=15.4, r1=S, kind='store', brief=('C', 8), doors=[D('s0', 0.5, 0.9)])
    room(fl, 'L07', 'LAN', 23, r0=S, r1=19.4, kind='plant', brief=('E4', 4), doors=[D('s0', 0.5, 0.9, swing='out')])
    room(fl, 'L06', 'JANITOR', 23, r0=19.4, r1=R_GF, kind='janitor', brief=('E7', 4), walls=dict(o='EXT'), doors=[D('o', 0.5, 0.9, swing='out')])
    room(fl, 'L24', 'MAIN OFFICE', 0, r0=R_IN, r1=R_GF, kind='office', brief=('C', 30), walls=dict(o='EXT', i='GL'),
         doors=[D('o', 0.5, 1.0), D('s1', 0.25, 0.9)], ac=True)
    room(fl, 'L25', "MANAGER'S OFFICE", 1, r0=R_IN, r1=S, kind='manager', brief=('C', 15), walls=dict(i='GL'), doors=[D('s0', 0.5, 0.9)], ac=True)
    room(fl, 'L26', 'MEETING ROOM', 1, r0=S, r1=R_GF, kind='meeting', brief=('C', 20), walls=dict(o='EXT'),
         doors=[D('s0', 0.5, 0.9), D('o', 0.5, 1.0)], ac=True)
    # east: gallery support + public toilets behind core A
    room(fl, 'L30', 'GALLERY STAFF', 3, r0=R_IN, r1=S, kind='office', brief=('B1', 10), doors=[D('s0', 0.5, 0.9)], ac=True)
    room(fl, 'L33', 'GALLERY ARCHIVE + WORKSHOP', 3, r0=S, r1=R_GF, kind='workshop', brief=None, walls=dict(o='EXT'),
         doors=[D('s0', 0.5, 1.0), D('o', 0.5, 1.0)], ac=True, note='recipe archive, conservation table, object prep for the gallery')
    room(fl, 'L04', 'MALE TOILET', 4, r0=R_MID, r1=R_GF, kind='wc_m', brief=('D3', 20), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'L05', 'FEMALE TOILET', 5, r0=R_MID, r1=R_GF, kind='wc_f', brief=('D3', 20), walls=dict(o='EXT', i='RC'), doors=[D('o', 0.5, 1.2, 'OP')])
    room(fl, 'L31', 'GALLERY STORAGE', 6, r0=R_MID, r1=R_GF, kind='store', brief=('B1', 20), walls=dict(o='EXT', i='RC'),
         doors=[D('s1', 0.75, 1.5, 'DD')])
    room(fl, 'L32', 'LOCAL FOOD HERITAGE GALLERY', 7, 8, r0=R_IN, r1=R_GF, kind='gallery', brief=('B1', 45), walls=dict(i='GL', o='EXT'),
         doors=[D('i', 0.5, 1.8, 'SL'), D('o', 0.5, 1.2)], ac=True, link=bc(7) + 7.5,
         note='tall room under the wave roof, entered from the bridge')
    room(fl, 'L12', 'MULTIPURPOSE HALL · DAPUR REWANG', 9, 10, r0=R_IN, r1=TRUSS['r'], kind='hall', brief=('B2', 70), poly=hall_poly(),
         walls=dict(i='GL', o='GL', s0='INT', s1='INT'), doors=[D('i', 0.5, 1.8, 'SL'), D('s1', 0.25, 1.5, 'DD'), D('s1', 0.8, 1.5, 'DD')],
         ac=True, link=bc(9) + 7.5, note='over Laman Temu; facade = the 12.4 m truss in frame bay g9-g11')
    room(fl, 'L11', 'EQUIPMENT STORE', 11, r0=R_IN, r1=S, kind='store', brief=('B2', 12), doors=[D('s0', 0.5, 1.5, 'DD')])
    room(fl, 'L10', 'FURNITURE STORE', 11, r0=S, r1=R_GF, kind='store', brief=('B2', 15), walls=dict(o='EXT'), doors=[D('s0', 0.5, 1.5, 'DD')])
    # south-west: staff support behind core B
    room(fl, 'L01', 'HOUSEKEEPING STORE', 13, r0=R_MID, r1=R_GF, kind='store', brief=('E7', 12), walls=dict(o='EXT', i='RC'),
         doors=[D('s0', 0.5, 1.2, 'DD', swing='out')])
    room(fl, 'L02', "CLEANERS' REST", 14, r0=R_MID, r1=R_GF, kind='rest', brief=('E7', 12), walls=dict(o='EXT', i='RC'),
         doors=[D('o', 0.5, 1.0)], ac=True)
    room(fl, 'L40', 'FAMILY WAITING', 15, r0=R_MID, r1=R_GF, kind='family', brief=('D2', 30), walls=dict(o='EXT', i='RC', s1='GL'),
         doors=[D('s1', 0.5, 1.8, 'SL')], ac=True, note='beside the surau, opens onto the Tengah passage')
    # west: the surau (qibla 292.3 deg)
    room(fl, 'L41', 'FEMALE WUDHU + CHANGING', 17, r0=R_IN, r1=R_GF, kind='wudhu_f', brief=('D2', 0), walls=dict(o='EXT'),
         doors=[D('s0', 0.3, 1.0), D('s1', 0.75, 0.9)])
    room(fl, 'L42', 'FEMALE PRAYER ROOM', 18, r0=R_IN, r1=R_GF, kind='surau', brief=('D2', 28), walls=dict(o='EXT', i='GL'),
         doors=[D('i', 0.5, 1.0, 'SL')], ac=True, link=bc(18))
    room(fl, 'L43', 'MALE PRAYER ROOM', 19, r0=R_IN, r1=R_GF, kind='surau', brief=('D2', 28), walls=dict(o='EXT', i='GL'),
         doors=[D('i', 0.5, 1.0, 'SL'), D('s1', 0.75, 0.9)], ac=True, link=bc(19))
    room(fl, 'L13', 'DRY STORE + DUMBWAITER', 20, r0=R_IN, r1=S, kind='store', brief=('E1', 15), doors=[D('s1', 0.5, 1.0)])
    room(fl, 'L44', 'MALE WUDHU', 20, r0=S, r1=R_GF, kind='wudhu_m', brief=('D2', 0), walls=dict(o='EXT'), doors=[D('s1', 0.5, 0.9)])
    # the four passages over the gates: bridge -> fin walk, open, benches; they are what the hanging floor is made of at the gates
    for gk, k in GATES.items():
        room(fl, f'L9{k:02d}', f'SERAMBI {gk} · PASSAGE', k, r0=R_IN, r1=R_GF, kind='passage', brief=None,
             walls=dict(i=None, o=None, s0='INT', s1='INT'), link=bc(k), note='open passage over the gate, bridge to fin walk')
    # (rooms whose walls are shared with a passage keep the INT wall; a passage never draws a wall of its own)

# ------------------------------------------------------------------------------------------------ cores (curved dog-leg, 3 bays)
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

# ------------------------------------------------------------------------------------------------ site (the user's site model)
SITE = ST.SITE
SITE_PTS = ST.SITE_PTS
APRON = R_EDGE + 2.0                                            # level paved apron round the verandah (GF - 0.15)
APRON_Z = FFL['GF'] - 0.15
# Laman Temu: terraces fan out SE from the verandah down to the main road / Jalan Ibrahim corner
PLAZA_B = (126.0, 168.0)
TERR_R = [R_EDGE, 27.0, 29.5, 32.0, 34.5, 37.0, 39.5, 42.0, 44.5]   # risers at these radii (the first = the verandah edge)
TERR_DZ = 0.45
def plaza_level(r):
    z = APRON_Z
    for i, rr in enumerate(TERR_R[1:]):
        if r >= rr: z = APRON_Z - (i + 1) * TERR_DZ
    return z
# ------------------------------------------------------------------------------------------------ external stairs
def ext_stairs():
    out = {}
    # E1 Tangga Anjung: fin walk beside the hall (bay 11, b 163.5) -> Laman Temu top terrace (GF level), radial
    L1_ = 18 * 0.28 + 1.8 + 18 * 0.28; z_end = plaza_level(R_EDGE + L1_ + 0.01)
    out['E1'] = dict(name='TANGGA ANJUNG (E1)', b=165.0, w=2.0, r0=R_EDGE, seq=[('flight', 19), ('land', 1.8), ('flight', 19)],
                     h=(FFL['L1'] - z_end) / 38, z0=FFL['L1'], go=0.28, kind='radial', z_end=z_end)
    # E2 north escape: tangential outside the fin line, fin walk -> the north apron (GF level)
    out['E2'] = dict(name='E2 ESCAPE STAIR', b=g(0) + 1.0, w=1.5, rc=R_EDGE + 0.9, seq=[('land', 1.8), ('flight', 14), ('land', 1.8), ('flight', 14)],
                     h=(FFL['L1'] - APRON_Z) / 28, z0=FFL['L1'], go=0.28, kind='tangential', z_end=APRON_Z)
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

# Selatan steps: from the apron down to the main road footway (radial on 182.7)
SELATAN_STEPS = dict(b=bc(12), w=6.0, r0=APRON, z0=APRON_Z)
# vehicles: ONE entry from the west lane (plateau level), drop-off at the Tengah gate, 5 staff + 1 OKU, lorry yard NW
DRIVE_W = 6.0
ENTRY = (1.38, 14.5)
def drive_line():
    return LineString([(-3.0, 14.5), (7.0, 14.5), tuple(P(33.5, 240.0)), tuple(P(33.5, 250.0)), tuple(P(33.5, 262.0)), tuple(P(33.5, 276.0)), tuple(P(33.0, 290.0))])
LAYBY = sector(244.0, 258.0, 27.6, 30.4)                        # drop-off lay-by at Tengah
YARD = Polygon([tuple(P(29.0, 290.0)), tuple(P(39.5, 288.0)), tuple(P(40.0, 312.0)), tuple(P(31.0, 318.0)), tuple(P(26.6, 312.0))])
PARK = []
def _parking():
    b = 256.0                                                    # perpendicular bays outside the drive, OKU nearest the Tengah gate
    for kind, w in [('OKU', 3.6)] + [('STAFF', 2.5)] * 5:
        db = math.degrees(w / 39.0)
        PARK.append((kind, sector(b, b + db, 36.6, 41.6, 0.25))); b += db
_parking()
MOTO = sector(260.5, 281.0, 27.0, 29.6, 0.5)                     # 10 motorcycles between the apron and the drive
BIKE = sector(282.0, 289.0, 27.0, 29.6, 0.5)                     # 10 bicycle stands

# ------------------------------------------------------------------------------------------------ checks
def check(verbose=True):
    build()
    issues, notes, rows = [], [], []
    byk = {r['key']: r for r in ROOMS}
    for r in ROOMS:
        a = r['poly'].area; net = r['poly'].buffer(-0.075, join_style=2).area
        b = r['brief']
        if b and len(b) > 2:                                        # shop = sales + its back store
            net += byk[b[2]]['poly'].buffer(-0.075, join_style=2).area
        ok = '' if not b or not b[1] else ('OK' if net >= 0.95 * b[1] else 'SMALL')
        if ok == 'SMALL': issues.append(f"{r['key']} {r['name']} net {net:.1f} < brief {b[1]}")
        wi = math.radians(r['b1'] - r['b0']) * r['r0'] if r['r0'] else 9
        if r['kind'] not in ('passage',) and wi < 2.4 - 1e-6 and r['key'] != 'L12': issues.append(f"{r['key']} narrow end {wi:.2f} m")
        rows.append((r['fl'], r['key'], r['name'], b[:2] if b else None, round(a, 1), round(net, 1), ok))
    cps = [c['poly'] for c in CORE.values()]
    for fl in ('GF', 'L1'):
        rs = [r for r in ROOMS if r['fl'] == fl]
        for i, a in enumerate(rs):
            for c in cps:
                if a['poly'].intersection(c).area > 0.05: issues.append(f"{fl} {a['key']} overlaps a core")
            for b_ in rs[i + 1:]:
                if a['poly'].intersection(b_['poly']).area > 0.05: issues.append(f"{fl} {a['key']} overlaps {b_['key']}")
        used = unary_union([r['poly'] for r in rs] + cps)
        for k in range(NB):
            if fl == 'GF' and (k in GATES.values() or k in PLAZA): continue
            bay = sector(g(k) + 0.2, g(k) + DB - 0.2, R_IN + 0.1, R_GF - 0.1)
            left = bay.difference(used).area
            if left > 0.5: issues.append(f'{fl} bay k{k}: {left:.1f} m2 not assigned (negative space)')
    # voids: nothing but circulation under an L1 void (court + slot over the arcade; no room below)
    l1_voids = unary_union([disc(R_BR0), ann(R_BR1, R_SLOT1)]).difference(unary_union(cps))
    for r in ROOMS:
        if r['fl'] == 'GF' and r['poly'].intersection(l1_voids).area > 0.01: issues.append(f'L1 void over the room {r["key"]}')
    # every room reachable: a door onto circulation (arcade / gate / verandah / link / fin walk / passage) or into a reachable room
    reach = set()
    circ = {'GF': lambda r, e: e in ('i', 'o') or (e in ('s0', 's1') and _beside(r, e) in GATES.values()),
            'L1': lambda r, e: (e == 'o') or (e == 'i' and r['link'] is not None) or (e in ('s0', 's1') and _beside(r, e) in GATES.values())}
    for _ in range(6):
        for r in ROOMS:
            if r['kind'] == 'passage' or (r['fl'] == 'GF' and r['walls']['i'] is None and r['r0'] <= R_SHOP + 0.01): reach.add(r['key']); continue
            for dr in r['doors']:
                if dr.edge in ('i', 'o') and r['fl'] == 'L1' and dr.edge == 'i' and r['link'] is None:
                    nb = _room_at(r['fl'], P((r['r0'] - 0.3), (r['b0'] + r['b1']) / 2))
                    if nb and nb['key'] in reach: reach.add(r['key'])
                    continue
                if r['fl'] == 'GF' and dr.edge == 'i' and r['r0'] > R_SHOP + 0.5:
                    nb = _room_at('GF', P(r['r0'] - 0.3, (r['b0'] + r['b1']) / 2))
                    if nb and nb['key'] in reach: reach.add(r['key'])
                    continue
                if circ[r['fl']](r, dr.edge): reach.add(r['key']); break
                nb = _door_neighbour(r, dr)
                if nb is not None and nb['key'] in reach: reach.add(r['key']); break
    for r in ROOMS:
        if r['key'] not in reach: issues.append(f"{r['fl']} {r['key']} {r['name']} has no route to circulation")
    # gates + plaza clear on GF
    for gk, k in GATES.items():
        gp = sector(g(k) + 0.1, g(k) + DB - 0.1, R_SHOP, R_GF)
        for r in ROOMS:
            if r['fl'] == 'GF' and r['poly'].intersection(gp).area > 0.05: issues.append(f'{gk} gate blocked by {r["key"]}')
    # stairs (UBBL: riser <= 180, going >= 255 at the inner edge, landing >= flight width)
    for k, c in CORE.items():
        for run in c['runs']:
            if run['land'] < CW - 0.02: issues.append(f'core {k} landing {run["land"]:.2f} < {CW}')
            if run['h'] > 0.180: issues.append(f'core {k} riser {run["h"]:.3f}')
        gi = GO * c['ri'] / c['wA']
        if gi < 0.255 - 1e-3: issues.append(f'core {k} going at the inner edge {gi:.3f}')
    for k, s in EXT.items():
        if s['h'] > 0.180: issues.append(f'{k} riser {s["h"]:.3f}')
    # structure: two rings 15 m apart, 12 frames, columns never inside a room / passage / door path
    if abs(SPAN_RADIAL - 15.0) > 1e-6: issues.append(f'radial span {SPAN_RADIAL}')
    for fl in ('GF', 'L1'):
        for rk, b, x, y, dia in columns(fl):
            pt = Point(x, y).buffer(dia / 2)
            for r in ROOMS:
                if r['fl'] == fl and r['poly'].intersection(pt).area > 1e-3: issues.append(f'{fl} column {rk}{b:.1f} inside {r["key"]}')
            for c in cps:
                if c.intersection(pt).area > 1e-3: issues.append(f'{fl} column {rk}{b:.1f} inside a core')
    if not 10.0 <= TRUSS['span'] <= 15.0: issues.append(f"truss span {TRUSS['span']:.2f}")
    # roof heights: L1 pods + tall rooms fit under the roof everywhere
    lo = min(roof_under(*P(rr, b)) for rr in np.arange(R_IN, R_GF + 0.01, 0.5) for b in np.arange(0, 360, 2.5))
    if lo - FFL['L1'] < POD_H + 0.6: issues.append(f'roof too low over L1: {lo - FFL["L1"]:.2f} m')
    # site
    for nm, gg in [('yard', YARD), ('layby', LAYBY), ('moto', MOTO), ('bike', BIKE)] + [(f'park{i}', p) for i, (_, p) in enumerate(PARK)]:
        if not SITE.buffer(0.01).contains(gg): issues.append(f'{nm} outside the site')
    drv = drive_line().buffer(DRIVE_W / 2, cap_style=2).intersection(SITE)
    if drv.intersection(disc(R_EDGE + 1.0)).area > 0.01: issues.append('drive hits the building')
    for i, (_, p) in enumerate(PARK):
        if p.intersection(drv).area > 0.05: issues.append(f'park{i} on the drive')
    if not SITE.contains(disc(R_EDGE + 1.0)): issues.append('building + 1 m outside the site')
    margins = {nm: round(LineString([SITE_PTS[i], SITE_PTS[(i + 1) % len(SITE_PTS)]]).distance(Point(C)) - R_EDGE, 1)
               for i, nm in enumerate(ST.EDGE_NAMES)}
    if verbose:
        tot = {}
        for fl, key, name, b, a, net, ok in rows:
            tot[fl] = tot.get(fl, 0) + a
            print(f'{fl:3} {key:6} {name[:44]:44} brief {str(b):14} gross {a:6.1f} net {net:6.1f} {ok}')
        print('floor totals (rooms only):', {k: round(v) for k, v in tot.items()})
        print('GFA: GF', round(disc(R_GF + 0.1).difference(disc(R_COURT)).area), '(inside the external wall, excl. the open court)',
              '| L1', round(disc(R_GF + 0.1).difference(disc(R_BR0)).area - ann(R_BR1, R_SLOT1).area), '(walls in, excl. voids)')
        print('structure: radial span', SPAN_RADIAL, '| outer bay', round(SPAN_OUTER, 2), '| inner bay', round(SPAN_INNER, 2), '| columns per floor', len(columns('GF')))
        print('roof: W', round(min(W(b) for b in range(360)), 2), '-', round(max(W(b) for b in range(360)), 2), '| lowest roof underside over L1 +', round(lo, 2))
        for k, c in CORE.items():
            print('core', k, [(r['f0'], r['f1'], r['n'], round(r['h'] * 1000), 'landing', round(r['land'], 2)) for r in c['runs']])
        print('site margins from the verandah edge:', margins)
        print('NOTES:', *notes, sep='\n  ') if notes else None
        print('ISSUES:' if issues else 'no issues', *issues, sep='\n  ')
    return issues

def _beside(r, edge):
    """bay index on the other side of a radial edge"""
    return (r['k0'] - 1) % NB if edge == 's0' else (r['k1'] + 1) % NB
def _room_at(fl, p):
    for q in ROOMS:
        if q['fl'] == fl and q['poly'].buffer(0.01).contains(Point(p)): return q
    return None
def _door_neighbour(r, dr):
    if dr.edge in ('s0', 's1'):
        b = r['b0'] - 0.4 if dr.edge == 's0' else r['b1'] + 0.4
        rr = r['r0'] + dr.at * (r['r1'] - r['r0']) if r['r0'] is not None else R_SPLIT
        return _room_at(r['fl'], P(rr, b))
    if dr.edge == 'i': return _room_at(r['fl'], P(r['r0'] - 0.3, (r['b0'] + r['b1']) / 2))
    if dr.edge == 'o': return _room_at(r['fl'], P(r['r1'] + 0.3, (r['b0'] + r['b1']) / 2))
    return None

_built = False
def build():
    global _built
    if _built: return
    build_gf(); build_l1(); _built = True

if __name__ == '__main__':
    check()

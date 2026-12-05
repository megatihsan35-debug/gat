"""1:50 MID-SPAN STRUCTURE MODEL kit (brief task 4b): a 32 deg slice of Titik Temu cut on frame 280.2 (the open
section face) back to frame 250.2 (whole frame), ring A (court) to ring B + eave, GF slab to roof.
All parts come from the v6 model (plan6/model6) and are printed at TRUE 1:50 for chipboard (2 mm) + model board.
  python3 structmodel6.py  -> out/structmodel/TT6-structure-model-1-50-kit.pdf (A3 pages) + -section-A2.pdf"""
import os, sys, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, cairo
from shapely.geometry import Polygon, LineString, Point, box as sbox
from shapely.ops import unary_union
import plan6 as M, model6 as X

OUT = os.path.join(HERE, 'out', 'structmodel'); os.makedirs(OUT, exist_ok=True)
SC = 50.0; K = 1000.0 / SC                       # 20 mm per metre
B0, B1 = 248.0, 280.2                            # slice: B1 = cut face (through frame 280.2), B0 = 2.2 deg past frame 250.2
FR_BACK, FR_CUT, MIDG = 250.2, 280.2, 265.2
R0, R1 = 7.0, 26.3                               # court edge .. apron edge
GF, L1 = M.FFL['GF'], M.FFL['L1']
T = 2.0                                          # chipboard thickness, mm
C = np.array(M.C, float)
BLACK = (0.1, 0.1, 0.1); GREY = (0.55, 0.55, 0.55); TEAL = (0.15, 0.45, 0.47); RED = (0.8, 0.15, 0.2); LT = (0.85, 0.93, 0.93)
FONT = 'Fredoka Light'
M.build()

def P(r, b): return C + r * np.array([math.sin(math.radians(b)), math.cos(math.radians(b))])
def sector(r0, r1, b0, b1, n=None):
    n = n or max(4, int((b1 - b0) / 1.0))
    bs = np.linspace(b0, b1, n + 1)
    return Polygon([tuple(P(r1, b)) for b in bs] + [tuple(P(r0, b)) for b in bs[::-1]])
WEDGE = sector(R0, R1, B0, B1)
BM = (B0 + B1) / 2
def plan_mm(p):
    """site metres -> mm on the template, slice bisector pointing up the page, origin at C"""
    v = np.array(p) - C; r = math.hypot(*v); b = math.degrees(math.atan2(v[0], v[1]))
    a = math.radians(b - BM)
    return (r * math.sin(a) * K, -r * math.cos(a) * K)
def mz(z): return (z - GF) * K + 2 * T          # model height in mm above the base board (GF slab = 2 layers)

# ------------------------------------------------------------------------------------------------ text + drawing helpers
def font(ctx, s, bold=True):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); ctx.set_font_size(s)
def text(ctx, x, y, s, size=3.2, col=BLACK, align='l', bold=True):
    font(ctx, size, bold); w = ctx.text_extents(s).x_advance
    ctx.set_source_rgb(*col); ctx.move_to(x - {'l': 0, 'c': w / 2, 'r': w}[align], y); ctx.show_text(s); ctx.new_path()
    return w
def wrap(ctx, s, width, size):
    font(ctx, size); out = []
    for para in s.split('\n'):
        line = ''
        for w in para.split(' '):
            t = (line + ' ' + w).strip()
            if ctx.text_extents(t).x_advance <= width or not line: line = t
            else: out.append(line); line = w
        out.append(line)
    return out
def para(ctx, x, y, width, s, size=3.2, lead=None, col=BLACK):
    lead = lead or size * 1.35
    for ln in wrap(ctx, s, width, size): text(ctx, x, y, ln, size, col); y += lead
    return y
def path(ctx, pts, close=True):
    ctx.move_to(*pts[0])
    for p in pts[1:]: ctx.line_to(*p)
    if close: ctx.close_path()
def stroke(ctx, pts, col=BLACK, lw=0.3, dash=None, close=True, fill=None):
    path(ctx, pts, close)
    if fill: ctx.set_source_rgb(*fill); ctx.fill_preserve()
    ctx.set_source_rgb(*col); ctx.set_line_width(lw); ctx.set_dash(dash or []); ctx.stroke(); ctx.set_dash([])

# ------------------------------------------------------------------------------------------------ pieces
class Piece:
    def __init__(self, code, name, qty, mat, cut, lines=(), note='', marks=()):
        self.code, self.name, self.qty, self.mat, self.note = code, name, qty, mat, note
        self.cut = cut            # list of closed polylines (mm)
        self.lines = list(lines)  # (polyline, kind) kind: 'score' | 'mark' | 'glue'
        self.marks = list(marks)  # (x, y, text)
        xs = [p[0] for pl in cut for p in pl] + [p[0] for pl, k in self.lines for p in pl]
        ys = [p[1] for pl in cut for p in pl] + [p[1] for pl, k in self.lines for p in pl]
        self.bb = (min(xs), min(ys), max(xs), max(ys))
    @property
    def w(self): return self.bb[2] - self.bb[0]
    @property
    def h(self): return self.bb[3] - self.bb[1]

def geo_pl(g):
    gs = [g] if g.geom_type == 'Polygon' else [q for q in getattr(g, 'geoms', []) if q.geom_type == 'Polygon']
    out = []
    for q in gs:
        if q.area < 1e-4: continue
        out.append([plan_mm(p) for p in list(q.exterior.coords)[:-1]])
        for h in q.interiors: out.append([plan_mm(p) for p in list(h.coords)[:-1]])
    return out

def rect(w, h): return [(0, 0), (w, 0), (w, h), (0, h)]

PIECES = []
def add(*a, **k):
    pc = Piece(*a, **k)
    if pc.h > 235 and pc.w < pc.h:                 # too tall for A3: turn it 90 deg
        R = lambda p: (-p[1], p[0])
        pc = Piece(pc.code, pc.name, pc.qty, pc.mat, [[R(p) for p in pl] for pl in pc.cut],
                   [([R(p) for p in pl], k_) for pl, k_ in pc.lines], pc.note, [(*R((x, y)), t) for x, y, t in pc.marks])
    PIECES.append(pc); return pc

# ---- 1. slabs (plan pieces, cut from the model's own slab regions)
gf = X.slab('GF').intersection(sector(R0, M.R_EDGE, B0, B1))
l1 = X.slab('L1').intersection(sector(R0, M.R_EDGE, B0, B1))
cols = [(rk, b, x, y, dia) for rk, b, x, y, dia in M.columns('L1') if FR_BACK - 1 < b < FR_CUT + 1]
def col_marks(a=-1, c=999):
    out = []
    for rk, b, x, y, dia in cols:
        if not (a - 0.01 <= b <= c + 0.01): continue
        p = plan_mm((x, y)); r = dia / 2 * K
        out.append(([(p[0] + r * math.cos(t), p[1] + r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 24)], 'mark'))
    return out
def grid_lines(a=-1, c=999):
    out = []
    for b in (FR_BACK, MIDG, FR_CUT):
        if not (a + 0.01 < b < c - 0.01): continue
        out.append(([plan_mm(P(R0 + 0.2, b)), plan_mm(P(M.R_EDGE - 0.2, b))], 'mark'))
    return out
def half(g, a, b): return g.intersection(sector(0.1, 40, a, b))
for code, nm, reg, note in (('S1', 'GF SLAB (+7.500)', gf, 'GLUE 2 LAYERS = 4 MM (200 SLAB). CIRCLES = COLUMNS.'),
                            ('S2', 'L1 SLAB: BRIDGE + LINK + ROOMS (+12.000)', l1, 'THE OPEN STRIP = THE 1.4 M SLOT VOID OVER THE ARCADE.')):
    for sfx, a, b in (('A', B0, MIDG), ('B', MIDG, B1)):
        g = half(reg, a, b)
        add(code + sfx, nm + (' - BACK HALF' if sfx == 'A' else ' - CUT HALF'), '2 LAYERS', 'CHIPBOARD 2 MM', geo_pl(g),
            col_marks(a, b) + grid_lines(a, b), note + ' JOINT ON GRID 265.2 SITS ON BEAM B2.')
# base board placement plan (drawn on its own page, not packed)
BASE = sector(R0 - 0.6, R1 + 0.3, B0 - 0.3, B1)

# ---- 2. beams under L1 (strips: length x depth). widths at 1:50: 400 -> 8 mm = 4 layers etc.
def arc_len(r, b0, b1): return r * math.radians(b1 - b0)
beam_specs = [
    ('B1', 'PRIMARY BEAM ON FRAME 250.2 (400 x 900)', '4 LAYERS', (M.R_EDGE - M.R_BR0) * K, M.BEAM_P * K, 'RADIAL, R8.8 -> R24.3, CROSSES THE SLOT'),
    ('B1H', 'PRIMARY BEAM ON THE CUT, FRAME 280.2 (HALF)', '2 LAYERS', (M.R_EDGE - M.R_BR0) * K, M.BEAM_P * K, 'HALF BEAM: ITS FACE IS THE SECTION CUT, PAINT IT BLACK'),
    ('B2', 'SECONDARY BEAM ON GRID 265.2 (300 x 750)', '3 LAYERS', (M.R_EDGE - M.R_SLOT1) * K, M.BEAM_S * K, 'RADIAL, R13.0 -> R24.3'),
    ('EB', 'EDGE BEAM ON RING B (400 x 1000)', '2 LAYERS, BEND', arc_len(M.R_EDGE - 0.2, B0, B1) * K, M.BEAM_EDGE * K, 'BEND TO R24.1 (482 MM); SCORE THE BACK EVERY 5 MM'),
    ('RA', 'RING BEAM ON RING A (400 x 750)', '2 LAYERS, BEND', arc_len(M.RING['A'], B0, B1) * K, M.BEAM_RING_A * K, 'BEND TO R9.0 (180 MM), UNDER THE BRIDGE'),
    ('SE', 'SLOT EDGE BEAM (300 x 750)', '2 LAYERS, BEND', arc_len(M.R_SLOT1 + 0.15, B0, B1) * K, M.BEAM_S * K, 'R13.15, OUTER EDGE OF THE SLOT'),
    ('BE', 'BRIDGE EDGE BEAM (300 x 600)', '2 LAYERS, BEND', arc_len(M.R_BR1 - 0.15, B0, B1) * K, M.BEAM_SLOT * K, 'R11.45, INNER EDGE OF THE SLOT'),
]
for code, nm, q, L, D, note in beam_specs:
    pl = rect(L, D)
    lines = []
    if code in ('B1', 'B1H'):
        for r in (M.RING['A'], M.RING['B'], M.R_BR1, M.R_SLOT1):
            x = (r - M.R_BR0) * K; lines.append(([(x, 0), (x, D)], 'mark'))
    add(code, nm, q, 'CHIPBOARD 2 MM', [pl], lines, note)

# ---- 3. columns (heights in model mm). GF: slab top -> under the primary beam. L1: slab top -> under the ring girder
RG_D = 0.45
def gf_col_h(): return (L1 - M.FIN - M.BEAM_P - GF) * K
def l1_col_h(x, y): return (X.col_top_roof(x, y) - RG_D - L1) * K
for rk, b, x, y, dia in cols:
    half = abs(b - FR_CUT) < 0.5
    w = dia * K; tag = f"{rk}{'-CUT' if half else ''} @{b:.1f}"
    for lv, h in (('GF', gf_col_h()), ('L1', l1_col_h(x, y))):
        add(f'C-{lv}-{rk}{"H" if half else ""}', f'COLUMN {lv} RING {rk}' + (' (HALF, ON THE CUT)' if half else ''), '3 LAYERS' if half else '6 LAYERS',
            'CHIPBOARD 2 MM', [rect(h, w)], [], f'{dia * 1000:.0f} DIA = {w:.0f} MM. ' + ('3 LAYERS = HALF COLUMN, FLAT FACE ON THE CUT, PAINT BLACK' if half else 'OR A 12 MM DOWEL / ROLLED CARD TUBE CUT TO THIS LENGTH'))

# ---- 4. roof steel: rafter profiles (r, z) from the model's own tier tops, ring girders
def rafter_profile(b):
    polys = []
    segs = [(M.RING['A'] - 0.3, X.S1, 0), (X.S1, X.S2, 1), (X.S2, M.T_OUT[1] - 0.3, 2)]
    for r0, r1, i in segs:
        rs = np.linspace(r0, r1, 12); zt = np.array([X.tier_top(i)(*P(r, b)) for r in rs])
        polys.append(Polygon(list(zip(rs, zt)) + list(zip(rs[::-1], zt[::-1] - X.RAFTER_D))))
    for rr, i_lo, i_hi in ((X.S1, 1, 0), (X.S2, 2, 1)):
        zl = X.tier_top(i_lo)(*P(rr, b)) - X.RAFTER_D; zh = X.tier_top(i_hi)(*P(rr - 0.01, b))
        polys.append(sbox(rr - 0.125, zl, rr + 0.125, zh))
    return unary_union(polys).buffer(0.001).simplify(0.005)
def prof_mm(g, r_off, z_off):
    q = g if g.geom_type == 'Polygon' else max(g.geoms, key=lambda t: t.area)
    return [((r - r_off) * K, -(z - z_off) * K) for r, z in list(q.exterior.coords)[:-1]]
for b, code, q in ((FR_BACK, 'R1', '2 LAYERS'), (MIDG, 'R2', '2 LAYERS'), (FR_CUT, 'R1H', '1 LAYER')):
    g = rafter_profile(b); zt = g.bounds[3]
    pl = prof_mm(g, M.RING['A'] - 0.3, zt)
    marks = []
    for r in (M.RING['A'], M.RING['B']):
        x = (r - M.RING['A'] + 0.3) * K; marks.append(([(x, -1), (x, (zt - g.bounds[1]) * K + 1)], 'mark'))
    add(code, f'STEPPED RAFTER ON GRID {b:.1f} (UB 250 x 450)' + (' - HALF, ON THE CUT' if code == 'R1H' else ''), q, 'CHIPBOARD 2 MM', [pl], marks,
        'THE STEPS = THE 3 TIERS (+1.8 M EACH). RED TICKS = SIT ON RING GIRDER A / B.' + (' NO COLUMN UNDER R2: IT SITS ON THE RING GIRDERS.' if code == 'R2' else ''))
# ring girders: arc strips, top follows the rafter underside along the arc
for rk, r in (('A', M.RING['A']), ('B', M.RING['B'])):
    bs = np.linspace(B0, B1, 33); s = [(b - B0) / (B1 - B0) * arc_len(r, B0, B1) * K for b in bs]
    zt = [X.col_top_roof(*P(r, b)) for b in bs]; z0 = min(zt) - RG_D
    top = [(x, -(z - z0) * K) for x, z in zip(s, zt)]; bot = [(x, -(z - RG_D - z0) * K) for x, z in zip(s, zt)]
    add(f'RG{rk}', f'RING GIRDER ON RING {rk} (300 x 450)', '2 LAYERS, BEND', 'CHIPBOARD 2 MM', [top + bot[::-1]], [],
        f'BEND TO R{r:.1f}. LEFT END = BACK (248.0), RIGHT END = THE CUT. ITS TOP FOLLOWS THE WAVE.')

# ---- 5. roof plates (flat patterns; they tilt with the wave on the rafters)
def ann(r0, r1, b0, b1):
    a = math.radians(b1 - b0); n = 32
    ts = np.linspace(-a / 2, a / 2, n + 1)
    return [(r1 * K * math.sin(t), -r1 * K * math.cos(t)) for t in ts] + [(r0 * K * math.sin(t), -r0 * K * math.cos(t)) for t in ts[::-1]]
add('T1', 'OUTER TIER (500 THICK)', '1 LAYER + FASCIA', 'MODEL BOARD / CHIPBOARD', [ann(M.T_OUT[0], M.T_OUT[1], B0, B1)], [],
    'R18.6 -> R25.8. ADD THE 10 MM FASCIA STRIP F1 ALONG THE OUTER EDGE TO READ THE 500 THICKNESS.')
add('T2', 'MIDDLE TIER (400 THICK)', '1 LAYER + FASCIA', 'MODEL BOARD / CHIPBOARD', [ann(M.T_MID[0], M.T_MID[1], B0, B1)], [], 'R14.4 -> R19.2, SITS 1.8 M ABOVE T1.')
# funnel: develop the slope (average of the three grids) as a cone sector
def slant(b):
    rs = np.linspace(M.R_GLASS, M.R_FUN, 30); zs = [M.fun_top(r, b) for r in rs]
    return sum(math.hypot(rs[i + 1] - rs[i], zs[i + 1] - zs[i]) for i in range(len(rs) - 1))
L = np.mean([slant(b) for b in (FR_BACK, MIDG, FR_CUT)]); th = math.radians(B1 - B0)
s1, s0 = M.R_FUN * th, M.R_GLASS * th; rho1 = L * s1 / (s1 - s0); rho0 = rho1 - L; phi = s1 / rho1
ts = np.linspace(-phi / 2, phi / 2, 33)
fun = [(rho1 * K * math.sin(t), -rho1 * K * math.cos(t)) for t in ts] + [(rho0 * K * math.sin(t), -rho0 * K * math.cos(t)) for t in ts[::-1]]
add('T3', 'FUNNEL (SLOPES DOWN TO THE OCULUS)', '1 LAYER', 'CHIPBOARD 2 MM (OUTER) ', [fun], [],
    'DEVELOPED CONE: CURL IT GENTLY, RIM (WIDE EDGE) ON THE RAFTER STEP AT R15, LOW EDGE AT R8.4 = WHERE THE GLASS FUNNEL STARTS.')
for code, nm, r, d in (('F1', 'FASCIA OUTER TIER', M.T_OUT[1], M.ROOF_T), ('F2', 'FASCIA MIDDLE TIER', M.T_MID[1], M.MID_T)):
    add(code, nm, '1', 'CHIPBOARD 2 MM, BEND', [rect(arc_len(r, B0, B1) * K, d * K)], [], f'GLUE UNDER THE EDGE OF T{1 if code == "F1" else 2}')
# clerestories (acetate)
rc_o = (M.T_OUT[0] + M.T_MID[1]) / 2; rc_i = (M.T_MID[0] + M.R_FUN) / 2
add('G1', 'CLERESTORY OUTER (T1 -> T2)', '1', 'ACETATE / CLEAR SHEET', [rect(arc_len(rc_o, B0, B1) * K, (1.8 - M.MID_T) * K)], [], 'STANDS ON T1 AT R18.9 UNDER THE EDGE OF T2')
add('G2', 'CLERESTORY INNER (T2 -> FUNNEL RIM)', '1', 'ACETATE / CLEAR SHEET', [rect(arc_len(rc_i, B0, B1) * K, (1.8 - M.FUN_T) * K)], [], 'R14.7, UNDER THE FUNNEL RIM')

# ---- 6. fins on ring B (one strip each, height = L1 slab -> under the outer-tier rafter)
fb = [b for b in __import__('plans6').fin_bearings() if B0 + 0.4 < b < B1 - 0.4]
fins = []
for b in fb:
    p = P(M.RING['B'], b); zt = X.tier_top(2)(*p) - X.RAFTER_D
    fins.append((b, (zt - L1) * K))
x = 0; cut = []; marks = []
for i, (b, h) in enumerate(fins):
    cut.append([(x, 0), (x + 0.6 * K, 0), (x + 0.6 * K, h), (x, h)]); marks.append((x + 6, h + 4.5, f'{i + 1}'))
    x += 0.6 * K + 3
add('FN', f'BRONZE FINS 100 x 600 ON RING B ({len(fins)} NO.)', '1 EACH', 'CHIPBOARD 2 MM (PAINT BRONZE)', cut, [],
    'NUMBERED FROM THE BACK (248) TO THE CUT. 2 DEG APART = 16.8 MM ON RING B. SKIP THE COLUMN.', marks=marks)

# ---- 7. bridge balustrade glass (acetate)
add('G3', 'BRIDGE GLASS BALUSTRADE (1100)', '2', 'ACETATE', [rect(arc_len(M.R_BR0, B0, B1) * K, 1.1 * K)], [], 'ONE ON EACH EDGE OF THE BRIDGE (R8.8 + R11.6)')

# ------------------------------------------------------------------------------------------------ page engine
A3 = (420.0, 297.0); A2 = (594.0, 420.0)
def new_page(ctx, size, title, n, total, sub=''):
    W, H = size
    ctx.set_source_rgb(1, 1, 1); ctx.paint()
    stroke(ctx, [(8, 8), (W - 8, 8), (W - 8, H - 8), (8, H - 8)], BLACK, 0.5)
    stroke(ctx, [(8, H - 22), (W - 8, H - 22)], BLACK, 0.4, close=False)
    text(ctx, 14, H - 12.5, 'TITIK TEMU · MID-SPAN STRUCTURE MODEL 1:50', 4.2)
    text(ctx, 150, H - 12.5, title, 4.2, TEAL)
    text(ctx, W - 14, H - 12.5, f'SHEET {n} / {total}', 3.6, BLACK, 'r')
    # 50 mm check bar
    x0 = W - 120; y = H - 16
    for i in range(5):
        ctx.rectangle(x0 + i * 10, y - 2.5, 10, 2.5); ctx.set_source_rgb(*(BLACK if i % 2 == 0 else (1, 1, 1))); ctx.fill_preserve(); ctx.set_source_rgb(*BLACK); ctx.set_line_width(0.2); ctx.stroke()
    text(ctx, x0 + 25, y - 4, 'PRINT AT 100%: THIS BAR = 50 MM', 2.4, BLACK, 'c')
    if sub: text(ctx, 14, 16, sub, 3.0, GREY)

def draw_piece(ctx, pc, ox, oy):
    dx, dy = ox - pc.bb[0], oy - pc.bb[1]
    for pl in pc.cut: stroke(ctx, [(x + dx, y + dy) for x, y in pl], BLACK, 0.35, fill=(0.97, 0.97, 0.95))
    for pl, kind in pc.lines:
        col, dash = {'score': (GREY, [2, 1.5]), 'mark': (RED, [1, 1]), 'glue': (TEAL, [])}[kind]
        stroke(ctx, [(x + dx, y + dy) for x, y in pl], col, 0.25, dash=dash, close=kind != 'mark' or len(pl) > 2 and pl[0] == pl[-1])
    for x, y, s in pc.marks: text(ctx, x + dx - 3, y + dy, s, 2.6, BLACK)
    # label (above the piece)
    text(ctx, ox, oy - 6.0, f'{pc.code}  {pc.name}', 3.0, TEAL)
    text(ctx, ox, oy - 2.2, f'x {pc.qty} · {pc.mat}', 2.4, BLACK)
    if pc.note:
        ln = wrap(ctx, pc.note, max(60, pc.w), 2.2)
        y = oy + pc.h + 3.6
        for l_ in ln: text(ctx, ox, y, l_, 2.2, GREY, bold=False); y += 3.0

def pack(pieces, W, H, top=24, margin=14, gap=8):
    pages = []; cur = []; x = margin; y = top + 9; row_h = 0
    def foot(pc):
        n = len(wrap(CTX0, pc.note, max(60, pc.w), 2.2)) if pc.note else 0
        return pc.h + 9 + n * 3.0 + 2
    for pc in pieces:
        w = max(pc.w, 60); h = foot(pc)
        if x + w > W - margin:
            x = margin; y += row_h + gap; row_h = 0
        if y + h > H - 26 and cur:
            pages.append(cur); cur = []; x = margin; y = top + 9; row_h = 0
        cur.append((pc, x, y)); x += w + gap; row_h = max(row_h, h)
    if cur: pages.append(cur)
    return pages
_s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 10, 10); CTX0 = cairo.Context(_s)

# ------------------------------------------------------------------------------------------------ the section (cut from the 3D model)
SEC = None
def section_geom():
    """cut + beyond lines on the plane of frame 280.2, only the slice (248 -> 280.2), from model6 meshes"""
    global SEC
    if SEC is not None: return SEC
    import proj6 as PJ, trimesh, drawings6 as D
    X.build(with_site=False)
    ms = D.all_meshes(levels=('GF', 'L1', 'ROOF'), skip=D.NOT_DRAWN | {'A-DOOR'})
    n0 = np.r_[M.tdir(B0), 0.0]; n1 = np.r_[-M.tdir(B1), 0.0]; O = np.r_[C, 0.0]
    sl = []
    for m, tag in ms:
        q = PJ.slice_keep(m, O, n0)
        if q is None: continue
        q = PJ.slice_keep(q, O, n1)
        if q is None or len(q.faces) == 0: continue
        sl.append((q, tag))
    view = PJ.View(C, -M.tdir(B1), dmin=0.0, dmax=30.0)
    cuts = PJ.cut(view, [(m, t) for m, t in ms])
    box_ = (R0 - 1, R1 + 1, GF - 1.5, 25.0)
    sc = PJ.Scene(view, [(m, t, True) for m, t in sl], res=0.006, box=box_)
    L = sc.lines()
    SEC = (cuts, L)
    return SEC

STRUCT = ('S-SLAB', 'S-BEAM', 'S-COLS', 'S-CORE', 'A-ROOF', 'S-TRUS', 'A-FLOR')
def draw_section(ctx, ox, oy, k, labels=True, small=False):
    """section at k mm per metre; (ox, oy) = page point of (r=0, z=GF)"""
    cuts, L = section_geom()
    X_ = lambda u: ox + u * k; Y_ = lambda z: oy - (z - GF) * k
    clipw = sbox(R0, GF - 0.45, R1, 30)
    # ground band under the slab
    ctx.rectangle(X_(R0), Y_(GF - 0.25), (R1 - R0) * k, 0.2 * k); ctx.set_source_rgb(0.86, 0.84, 0.80); ctx.fill()
    for tag, segs in L.items():
        lv, lay, mat = tag
        col = (0.62, 0.72, 0.74) if lay in ('A-GLAZ', 'A-ROOF-GLAZ') or 'Glass' in mat else (0.55, 0.55, 0.55)
        if lay == 'A-FINS' or 'Fin' in mat: col = (0.62, 0.45, 0.3)
        ctx.set_source_rgb(*col); ctx.set_line_width(0.12 if not small else 0.08)
        for a, b in segs:
            if a[0] < R0 or b[0] < R0 or a[0] > R1 + 0.5: continue
            ctx.move_to(X_(a[0]), Y_(a[1])); ctx.line_to(X_(b[0]), Y_(b[1]))
        ctx.stroke()
    for g, tag, ln in cuts:
        if g is None: continue
        lv, lay, mat = tag
        g = g.intersection(clipw)
        for q in getattr(g, 'geoms', [g]):
            if q.geom_type != 'Polygon' or q.area < 1e-5: continue
            pts = [(X_(u), Y_(z)) for u, z in q.exterior.coords]
            if lay in STRUCT or 'Concrete' in mat or 'Steel' in mat:
                fill = (0.12, 0.12, 0.12) if lay != 'A-FLOR' else (0.5, 0.5, 0.5)
                if 'Steel' in mat or lay in ('S-TRUS',): fill = (0.20, 0.38, 0.40)
                stroke(ctx, pts, fill, 0.05, fill=fill)
            elif lay == 'A-ROOF-GLAZ':
                stroke(ctx, pts, (0.3, 0.6, 0.7), 0.15, fill=(0.8, 0.92, 0.95))
            else:
                stroke(ctx, pts, (0.6, 0.6, 0.6), 0.1, dash=[1, 0.8])      # partitions on the cut: not structure, outline only
    if not labels: return
    # grid lines + levels
    for nm, r in M.RING.items():
        stroke(ctx, [(X_(r), Y_(GF - 0.6)), (X_(r), Y_(23.9))], RED, 0.2, dash=[3, 1.5, 0.6, 1.5], close=False)
        ctx.new_path(); ctx.arc(X_(r), Y_(23.9) - 3.5, 3.5, 0, 2 * math.pi); ctx.set_source_rgb(1, 1, 1); ctx.fill_preserve(); ctx.set_source_rgb(*RED); ctx.set_line_width(0.3); ctx.stroke()
        text(ctx, X_(r), Y_(23.9) - 2.2, nm, 3.4, RED, 'c')
    y = Y_(23.9) - 12
    stroke(ctx, [(X_(M.RING['A']), y), (X_(M.RING['B']), y)], BLACK, 0.25, close=False)
    for r in (M.RING['A'], M.RING['B']): stroke(ctx, [(X_(r) - 1.2, y + 1.2), (X_(r) + 1.2, y - 1.2)], BLACK, 0.35, close=False)
    text(ctx, (X_(M.RING['A']) + X_(M.RING['B'])) / 2, y - 1.5, '15 000 CLEAR SPAN (MEDIUM SPAN)', 3.2, BLACK, 'c')
    for z, lab in ((GF, '+7.500 GF FFL'), (L1, '+12.000 L1 FFL'), (float(M.out_top(B1)), f'+{M.out_top(B1):.3f} OUTER TIER'),
                   (float(M.mid_top(B1)), f'+{M.mid_top(B1):.3f} MIDDLE TIER'), (float(M.fun_top(M.R_FUN, B1)), f'+{M.fun_top(M.R_FUN, B1):.3f} FUNNEL RIM')):
        xx = X_(R1) - 2
        stroke(ctx, [(xx, Y_(z)), (xx + 3, Y_(z) - 3), (xx - 3, Y_(z) - 3)], BLACK, 0.2, fill=BLACK)
        stroke(ctx, [(xx - 8, Y_(z)), (xx + 6, Y_(z))], BLACK, 0.15, close=False)
        text(ctx, xx + 5, Y_(z) - 0.8, lab, 2.8, BLACK)

def leader(ctx, p, q, s, size=2.7, width=70):
    stroke(ctx, [p, q], BLACK, 0.2, close=False)
    ctx.new_path(); ctx.arc(p[0], p[1], 0.8, 0, 2 * math.pi); ctx.set_source_rgb(*BLACK); ctx.fill()
    para(ctx, q[0] + 1.5, q[1] + 1, width, s, size, size * 1.3)

# ------------------------------------------------------------------------------------------------ sheets
def cover(ctx, n, total):
    W, H = A3; new_page(ctx, A3, 'OVERVIEW', n, total)
    text(ctx, 16, 24, 'MID-SPAN STRUCTURE MODEL · 1:50', 8.0, BLACK)
    text(ctx, 16, 31, 'BAAR 3101 TASK 4(B): A HALF-SLICE OF THE RING, CUT OPEN ON FRAME 280.2 TO SHOW THE 15 M FRAME', 3.4, TEAL)
    # small section at 1:100
    draw_section(ctx, 22 - R0 * 8.0, 168, 8.0, labels=False, small=True)
    text(ctx, 24, 182, 'THE MODEL SEEN FROM THE CUT FACE (SECTION 1:100, CUT FROM THE 3D MODEL)', 3.0, BLACK)
    # key plan
    kx, ky, ks = 330, 95, 1.6
    ctx.new_path(); ctx.arc(kx, ky, M.R_EDGE * ks, 0, 2 * math.pi); ctx.set_source_rgb(0.93, 0.95, 0.95); ctx.fill_preserve(); ctx.set_source_rgb(*BLACK); ctx.set_line_width(0.3); ctx.stroke()
    ctx.new_path(); ctx.arc(kx, ky, 8.8 * ks, 0, 2 * math.pi); ctx.set_source_rgb(1, 1, 1); ctx.fill_preserve(); ctx.set_source_rgb(*BLACK); ctx.stroke()
    def kp(r, b): return (kx + r * ks * math.sin(math.radians(b)), ky - r * ks * math.cos(math.radians(b)))
    for f in M.FRAMES:
        for r in (M.RING['A'], M.RING['B']):
            q = kp(r, f); ctx.new_path(); ctx.arc(q[0], q[1], 0.8, 0, 2 * math.pi); ctx.set_source_rgb(*BLACK); ctx.fill()
    pts = [kp(R1, b) for b in np.linspace(B0, B1, 20)] + [kp(R0, b) for b in np.linspace(B1, B0, 20)]
    stroke(ctx, pts, RED, 0.6, fill=(0.98, 0.8, 0.8))
    a, b_ = kp(R0 - 2, B1), kp(R1 + 8, B1); stroke(ctx, [a, b_], RED, 0.6, dash=[2, 1], close=False)
    text(ctx, b_[0] - 2, b_[1] - 2, 'CUT FACE', 3.0, RED, 'r')
    text(ctx, kx, ky + M.R_EDGE * ks + 8, 'KEY PLAN: THE SLICE (FRAMES 250.2 -> 280.2, SHOPS A1-1/A1-2 + SURAU)', 2.8, BLACK, 'c')
    stroke(ctx, [(kx, ky - 46), (kx, ky - 54)], BLACK, 0.4, close=False); text(ctx, kx, ky - 56, 'N', 3.4, BLACK, 'c')
    # facts
    x, y = 250, 150
    rows = [('SCALE', '1:50 (BRIEF TASK 4B)'), ('MODEL SIZE', f'~{(R1 - R0 * math.cos(math.radians(16))) * K:.0f} L x {2 * R1 * math.sin(math.radians((B1 - B0) / 2)) * K:.0f} W x {mz(float(M.fun_top(M.R_FUN, B1))):.0f} H MM'),
            ('BASE', 'A3 MODEL BOARD (420 x 297)'), ('SHOWS', '2 COLUMNS PER FRAME, 15 M SPAN, L1 BEAMS + SLAB, BRIDGE + SLOT VOID, STEPPED STEEL RAFTERS, RING GIRDERS, 3 ROOF TIERS, FINS'),
            ('CUT FACE', 'FRAME 280.2: HALF COLUMNS + HALF BEAM + HALF RAFTER, CUT FACES PAINTED BLACK'),
            ('MATERIAL', 'CHIPBOARD 2 MM (STRUCTURE), MODEL BOARD (BASE + ROOF TIERS), ACETATE (GLASS), BRONZE PAINT/MARKER (FINS)'),
            ('TOOLS', 'CUTTER + STEEL RULER, CUTTING MAT, PVA / UHU GLUE, SCISSORS (ACETATE ONLY), PINS, SET SQUARE')]
    for k_, v in rows:
        text(ctx, x, y, k_, 3.0, TEAL); y = para(ctx, x + 32, y, 130, v, 3.0, 3.9) + 1.5
    # steps
    x, y = 16, 195
    text(ctx, x, y, 'BUILD ORDER (SAME AS THE REAL BUILDING: BOTTOM UP)', 4.0, TEAL); y += 6
    steps = ['PRINT ALL SHEETS AT 100% (CHECK THE 50 MM BAR). SPRAY-MOUNT OR TAPE EACH TEMPLATE ON CHIPBOARD, CUT WITH A STEEL RULER.',
             'BASE: GLUE THE PLACEMENT PLAN (A2 FILE, PAGE 2) ON THE A3 MODEL BOARD. GLUE S1A + S1B (2 LAYERS EACH) ON IT.',
             'GF COLUMNS (C-GF) STANDING ON THE DOTS. CHECK VERTICAL WITH THE SET SQUARE.',
             'L1 BEAMS: B1 + B1H ON THE FRAMES, THEN EB, RA, SE, BE (BENT), THEN B2. TOPS ALL LEVEL AT THE SLAB UNDERSIDE.',
             'L1 SLAB S2A + S2B (2 LAYERS) ON THE BEAMS, JOINT ON B2. GLASS G3 ON BOTH BRIDGE EDGES.',
             'L1 COLUMNS (C-L1) ON THE SLAB ABOVE THE GF COLUMNS, THEN RING GIRDERS RGA + RGB ON TOP.',
             'RAFTERS R1, R2, R1H ON THE GIRDERS (RED TICKS), THEN T1 + F1, G1, T2 + F2, G2, FUNNEL T3.',
             'FINS FN 1-N ON RING B BETWEEN L1 SLAB AND THE OUTER RAFTER. PAINT ALL CUT FACES ON FRAME 280.2 BLACK.',
             'STAND THE A2 SECTION PRINT (SEPARATE FILE) ON A BOARD BESIDE THE CUT FACE, LINED UP AT GF +7.500.']
    for i, s in enumerate(steps):
        text(ctx, x, y, f'{i + 1}', 3.2, RED); y = para(ctx, x + 6, y, 225, s, 2.9, 3.7) + 0.8
    # parts list
    x, y = 250, 205; text(ctx, x, y, 'PARTS', 4.0, TEAL); y += 5
    col2 = 0
    for i, pc in enumerate(PIECES):
        xx = x + (i // 17) * 82; yy = y + (i % 17) * 3.05
        text(ctx, xx, yy, f'{pc.code}', 2.2, TEAL); text(ctx, xx + 12, yy, f'{pc.name[:30]} · {pc.qty}'[:44], 1.9, BLACK, bold=False)

def placement(ctx, n, total):
    W, H = A2; new_page(ctx, A2, 'BASE PLACEMENT PLAN 1:50 (GLUE ON THE A3 MODEL BOARD)', n, total, 'CUT ALONG THE OUTER LINE AND GLUE ON THE BASE. SLICE OUTLINE, COLUMNS, BEAMS AND GRIDS ARE TRUE 1:50')
    ox, oy = 50, H / 2 - 5
    def rot(q): return (ox - q[1], oy + q[0])
    T_ = lambda p: rot(plan_mm(p))
    def poly_g(g, **kw):
        for pl in geo_pl(g): stroke(ctx, [rot(q) for q in pl], **kw)
    poly_g(BASE, col=BLACK, lw=0.4)
    poly_g(gf, col=BLACK, lw=0.3, fill=(0.95, 0.95, 0.93))
    for q, dp in X.beams('L1'):
        g = q.intersection(WEDGE)
        if not g.is_empty: poly_g(g, col=GREY, lw=0.2, dash=[2, 1])
    for b in (FR_BACK, MIDG, FR_CUT):
        a, c = T_(P(R0 - 0.5, b)), T_(P(R1 + 0.2, b)); stroke(ctx, [a, c], RED, 0.25, dash=[4, 1.5, 0.6, 1.5], close=False)
        text(ctx, c[0], c[1] - 2, f'{b:.1f}' + (' CUT FACE' if b == FR_CUT else (' FRAME' if b == FR_BACK else ' GRID')), 3.0, RED, 'c')
    for nm, r in M.RING.items():
        pts = [T_(P(r, b)) for b in np.linspace(B0, B1, 30)]; stroke(ctx, pts, RED, 0.25, dash=[4, 1.5, 0.6, 1.5], close=False)
        text(ctx, pts[0][0] - 3, pts[0][1], nm, 3.2, RED, 'r')
    for rk, b, x, y, dia in cols:
        p = T_((x, y)); ctx.new_path(); ctx.arc(p[0], p[1], dia / 2 * K, 0, 2 * math.pi); ctx.set_source_rgb(*BLACK); ctx.fill()
    a = T_(P(M.R_POOL, BM)); text(ctx, a[0], a[1] + 1, '<- COURT CENTRE', 3.0, GREY, 'l')

def templates(ctx, pages, n0, total):
    for i, pg in enumerate(pages):
        new_page(ctx, A3, 'CUTTING TEMPLATES', n0 + i, total, 'BLACK = CUT · RED DASH = POSITION MARK · NUMBERS ARE TRUE 1:50 · CUT THE NUMBER OF LAYERS SHOWN')
        for pc, x, y in pg: draw_piece(ctx, pc, x, y)

def section_sheet(path):
    W, H = A2
    s = cairo.PDFSurface(path, W * 72 / 25.4, H * 72 / 25.4); ctx = cairo.Context(s); ctx.scale(72 / 25.4, 72 / 25.4)
    new_page(ctx, A2, 'SECTION ON FRAME 280.2 · 1:50 (FOR THE BOARD BESIDE THE MODEL)', 1, 2)
    ox, oy = 95 - R0 * K, 372
    draw_section(ctx, ox, oy, K)
    X_ = lambda u: ox + u * K; Y_ = lambda z: oy - (z - GF) * K
    a_t = float(M.out_top(B1)); m_t = float(M.mid_top(B1))
    notes = [((M.RING['B'], (GF + L1) / 2 - 1.2), 'COLUMN B Ø600 RC (RING B), SAME POSITION GF -> ROOF'),
             ((M.RING['A'], (GF + L1) / 2 + 0.6), 'COLUMN A Ø600 RC (RING A) AT THE COURT EDGE'),
             ((17.0, L1 - 0.5), 'PRIMARY BEAM 400 x 900 ON THE FRAME: 15 M SPAN A -> B, CROSSES THE SLOT'),
             ((M.R_EDGE - 0.2, L1 - 0.6), 'EDGE BEAM 400 x 1000 ON RING B'),
             ((10.2, L1 - 0.1), 'L1 BRIDGE R8.8-11.6, VOID BOTH SIDES'),
             ((12.3, L1 + 0.3), 'SLOT VOID 1.4 M OVER THE GF ARCADE'),
             ((20.6, a_t - M.ROOF_T - 0.25), 'STEPPED STEEL RAFTER UB 250 x 450, ON RING GIRDERS A + B'),
             ((22.5, a_t - 0.2), 'OUTER TIER 500: STANDING SEAM ALU, PIR, DECK'),
             ((16.8, m_t - 0.2), 'MIDDLE TIER 400, +1.8 M'),
             ((rc_o, (a_t + m_t - M.MID_T) / 2), 'CLERESTORY GLASS BETWEEN THE TIERS'),
             ((12.0, float(M.fun_top(12.0, B1)) - 0.2), 'FUNNEL: FALLS TO THE OCULUS (RAIN VORTEX)'),
             ((M.RING['B'] + 0.05, L1 + 3.0), 'BRONZE FINS 100 x 600 @ 2°'),
             ((17.5, GF - 0.1), 'GF SLAB 200 RC ON THE PLATEAU (+7.500)')]
    right = [n for n in notes if n[0][0] > 15.5]; left = [n for n in notes if n[0][0] <= 15.5]
    for grp, xq, wq in ((sorted(right, key=lambda n: -n[0][1]), 533, 52), (sorted(left, key=lambda n: -n[0][1]), 14, 66)):
        ys = np.linspace(50, H - 50, len(grp))
        for (p, s_), yq in zip(grp, ys):
            leader(ctx, (X_(p[0]), Y_(p[1])), (xq - 1.5 if xq > 300 else xq + wq + 2, yq), '', 3.0, wq)
            para(ctx, xq, yq + 1, wq, s_, 3.0, 3.9)
    text(ctx, 18, 30, 'SECTION THROUGH THE MODEL SLICE · 1:50', 7, BLACK)
    text(ctx, 18, H - 30, 'BLACK = CUT STRUCTURE (RC) · TEAL = STEEL · GREY LINES = SEEN BEYOND, INSIDE THE SLICE ONLY', 3.2, GREY)
    ctx.show_page(); placement(ctx, 2, 2)
    s.finish()

def main():
    tpl = [pc for pc in PIECES]
    tpl.sort(key=lambda p: (-p.h, -p.w))
    pages = pack(tpl, *A3)
    total = 1 + len(pages)
    path = os.path.join(OUT, 'TT6-structure-model-1-50-kit.pdf')
    s = cairo.PDFSurface(path, A3[0] * 72 / 25.4, A3[1] * 72 / 25.4); ctx = cairo.Context(s); ctx.scale(72 / 25.4, 72 / 25.4)
    cover(ctx, 1, total); ctx.show_page()
    templates_pages = pages
    for i, pg in enumerate(templates_pages):
        new_page(ctx, A3, 'CUTTING TEMPLATES', 2 + i, total, 'BLACK = CUT · RED DASH = POSITION MARK · TRUE 1:50 · CUT THE NUMBER OF LAYERS SHOWN')
        for pc, x, y in pg: draw_piece(ctx, pc, x, y)
        ctx.show_page()
    s.finish()
    section_sheet(os.path.join(OUT, 'TT6-structure-model-section-A2.pdf'))
    print('pieces', len(PIECES), 'template pages', len(pages)); print(path)

if __name__ == '__main__':
    main()

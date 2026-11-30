"""Figures for the Crit 2 response study (v4 strategy). python3 study_figs.py -> out/study/*.png"""
import os, sys, math, json
import numpy as np
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MP, Circle, FancyArrowPatch, Wedge, Rectangle
from matplotlib import patheffects as pe
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'v3'), os.path.join(HERE, '..', 'v2')]
import terrain4 as T
import scheme as SC, plan3 as M, rings as RG
from shapely.geometry import Point, Polygon, LineString
from shapely.ops import unary_union
OUT = os.path.join(HERE, 'out', 'study'); os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({'font.family': 'Inter', 'font.size': 8, 'axes.linewidth': 0})
INK = '#1E2226'; ACC = '#A8773A'; GREY = '#7A8087'; BG = '#F4F1EA'; RED = '#C0392B'; BLUE = '#2F7FA3'; GREEN = '#4E7D3A'; CAR = '#5A4FCF'
C = np.array(SC.C)
def P(r, b): return C + r * np.array([math.sin(math.radians(b)), math.cos(math.radians(b))])
def poly(ax, g, **k):
    for p in getattr(g, 'geoms', [g]):
        if p.is_empty: continue
        ax.add_patch(MP(np.array(p.exterior.coords), closed=True, **k))
def txt(ax, xy, s, size=7, color=INK, w='bold', ha='center', va='center', rot=0, halo=True, z=20):
    t = ax.text(xy[0], xy[1], s.upper(), fontsize=size, color=color, fontweight=w, ha=ha, va=va, rotation=rot, zorder=z)
    if halo: t.set_path_effects([pe.withStroke(linewidth=2.4, foreground='white')])
    return t
def arrow(ax, pts, color, lw=2.0, z=15, hw=6, ls='-'):
    pts = np.array(pts, float)
    ax.plot(pts[:-1, 0], pts[:-1, 1], color=color, lw=lw, zorder=z, solid_capstyle='round', ls=ls)
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle=f'-|>,head_width={hw / 10:.2f},head_length={hw / 6:.2f}', mutation_scale=10, color=color, lw=lw, zorder=z, shrinkA=0, shrinkB=0))
def roads(ax):
    S = SC.SITE
    ax.plot([-20, 130], [2.8, -18.4], color='#CFCBC2', lw=16, zorder=1, solid_capstyle='butt')
    ax.plot([115.5, 104], [-40, 92], color='#CFCBC2', lw=14, zorder=1, solid_capstyle='butt')
    txt(ax, (40, -6.5), 'JALAN TOK MUDA AWANG NGAH  (MAIN ROAD)', 6.5, GREY, rot=-8, halo=False)
    txt(ax, (114.2, 50), 'JALAN IBRAHIM', 6.5, GREY, rot=-85, halo=False)
def site(ax, lw=1.0):
    ax.add_patch(MP(np.array(SC.SITE.exterior.coords), closed=True, fill=False, ec=INK, lw=lw, ls=(0, (6, 2, 1, 2)), zorder=6))
def frame(ax, xl=(-20, 130), yl=(-40, 92)):
    ax.set_xlim(*xl); ax.set_ylim(*yl); ax.set_aspect('equal'); ax.axis('off')
def north(ax, x, y, s=6):
    ax.add_patch(MP([(x, y + s), (x - s * 0.4, y - s * 0.5), (x, y - s * 0.2)], closed=True, fc=INK, zorder=30))
    ax.add_patch(MP([(x, y + s), (x + s * 0.4, y - s * 0.5), (x, y - s * 0.2)], closed=True, fc='white', ec=INK, lw=0.6, zorder=30))
    txt(ax, (x, y + s + 3), 'N', 8)
def save(fig, name):
    p = os.path.join(OUT, name); fig.savefig(p, dpi=170, facecolor=BG, bbox_inches='tight', pad_inches=0.15); plt.close(fig); return p

# ------------------------------------------------------------------ F1 site levels
def f1_levels():
    xs, ys, Z = T.dem()
    fig, ax = plt.subplots(figsize=(8.6, 7.2)); fig.patch.set_facecolor(BG)
    from matplotlib.colors import LinearSegmentedColormap, LightSource
    cm = LinearSegmentedColormap.from_list('t', ['#BCD6C8', '#E4E8CF', '#EFE3C4', '#E2C79B', '#C9A27A'])
    ls = LightSource(azdeg=315, altdeg=40)
    rgb = ls.shade(Z, cmap=cm, vert_exag=2.5, blend_mode='soft', vmin=-1, vmax=6.5, dx=T.D, dy=T.D)
    ax.imshow(rgb, extent=(xs[0], xs[-1], ys[0], ys[-1]), origin='lower', zorder=0, alpha=0.95)
    cs = ax.contour(xs, ys, Z, levels=np.arange(-1, 7, 0.5), colors=[INK], linewidths=[0.25 if (l % 1) else 0.6 for l in np.arange(-1, 7, 0.5)], alpha=0.55, zorder=2)
    ax.clabel(cs, levels=[l for l in np.arange(-1, 7, 1.0)], fmt=lambda v: f'{v:+.0f}', fontsize=6, inline=True)
    roads(ax); site(ax, 1.2)
    ax.add_patch(Circle(C, 28.3, fc='none', ec=RED, lw=1.4, ls='--', zorder=8))
    txt(ax, P(31, 205), 'V3 BUILDING\nGF +0.900 = SUNK\n2.1 M INTO THE PLATEAU', 6.5, RED, ha='right')
    for nm, xy, s in (('PLATEAU +3.0', (66, 44), 8), ('WEST RIDGE +6.0', (14, 48), 7), ('BANK DOWN TO THE ROAD', (78, 1.5), 6.5),
                      ('BANK DOWN TO JALAN IBRAHIM', (103, 26), 6.5), ('ROAD ±0 TO +0.8', (66, -15), 6.5), ('ROAD +2.2', (6, -8), 6.5), ('JUNCTION', (116, -21), 6.5)):
        txt(ax, xy, nm, s, INK, rot=-84 if 'IBRAHIM' in nm else (-8 if 'ROAD' in nm or 'BANK DOWN TO THE' in nm else 0))
    # context
    txt(ax, (66, -33), '↓  TEMERLOH STADIUM  (ACROSS THE ROAD)', 7.5, BLUE)
    txt(ax, (126, 30), 'SUNGAI PAHANG  →\n(≈150 M EAST)', 7, BLUE, ha='right', rot=-85)
    txt(ax, (-6, 82), '↖ ISTANA SRI UDARA HILL', 7, GREEN, ha='left')
    txt(ax, (92, 84), 'AD FUTSAL COURT ↗', 7, GREY)
    north(ax, -10, 70)
    frame(ax)
    ax.set_title('SITE LEVELS (V4 DATUM ±0.000 = MAIN ROAD AT THE SELATAN GATE)', fontsize=9, fontweight='bold', loc='left', color=INK)
    return save(fig, 'f1_levels.png')

# ------------------------------------------------------------------ F2 section SE-NW, existing vs proposed
def profile(b_from=315.0, L=(-60, 60), n=480):
    d = np.array([math.sin(math.radians(b_from)), math.cos(math.radians(b_from))])
    s = np.linspace(L[0], L[1], n); pts = C[None, :] + s[:, None] * d[None, :]
    return s, np.array([float(T.rl(x, y)) for x, y in pts])

def man(ax, x, z, h=1.7, c=INK):
    ax.add_patch(Circle((x, z + h - 0.13), 0.13, fc=c, ec='none', zorder=12))
    ax.plot([x, x], [z, z + h - 0.28], color=c, lw=1.6, zorder=12, solid_capstyle='round')

def f2_section():
    s, z = profile(315.0, (-64, 58))     # s<0 = towards the SE junction, s>0 = towards the NW
    fig, axs = plt.subplots(2, 1, figsize=(11.5, 7.4), gridspec_kw=dict(hspace=0.25)); fig.patch.set_facecolor(BG)
    for k, ax in enumerate(axs):
        ax.axhline(0, color=GREY, lw=0.4, ls=':', zorder=0); ax.text(57.5, 0.15, '±0.000 MAIN ROAD AT SELATAN', fontsize=6, color=GREY, ha='right')
        ax.text(-63, -3.3, 'SE · JUNCTION → STADIUM + SUNGAI PAHANG', fontsize=7, fontweight='bold', color=BLUE)
        ax.text(57.5, -3.3, 'NW · WEST RIDGE + ISTANA HILL', fontsize=7, fontweight='bold', color=GREEN, ha='right')
        ax.set_xlim(-64, 58); ax.set_ylim(-4, 22); ax.set_aspect('equal'); ax.axis('off')
    def slab(ax, a, b_, zz, t=0.25, c=INK): ax.add_patch(Rectangle((a, zz - t), b_ - a, t, fc=c, zorder=5))
    def col(ax, x, z0, z1): ax.plot([x, x], [z0, z1], color=INK, lw=1.0, zorder=4)
    def roof(ax, dz):
        ax.plot([-28.3, -16.6, -1.5, 1.5, 16.6, 28.3], np.array([10.2, 13.8, 11.4, 11.4, 15.6, 12.0]) + dz, color=INK, lw=1.8, zorder=5, solid_joinstyle='round')
    # NOW
    ax = axs[0]
    ax.fill_between(s, z, -4, color='#E6DCC8', zorder=1); ax.plot(s, z, color=INK, lw=1.3, zorder=3)
    ax.set_title('NOW (V3): DRAWN AS IF THE SITE WERE FLAT AT ROAD LEVEL — GF +0.900 ENDS UP ≈ 2 M BELOW THE PLATEAU', fontsize=8.5, fontweight='bold', loc='left', color=RED)
    slab(ax, -26.5, 26.5, 0.9)
    for a, b_ in ((-26.5, -21.5), (21.5, 26.5), (-15.5, -9.5), (9.5, 15.5)): slab(ax, a, b_, 5.4)
    for a, b_ in ((-15.5, -9.5), (9.5, 15.5)): slab(ax, a, b_, 9.6)
    for x in (-23, -18.5, -15.5, -11, 11, 15.5, 18.5, 23): col(ax, x, 0.9, 9.4 if abs(x) < 16 else 5.2)
    roof(ax, 0)
    ax.add_patch(Rectangle((-26.5, 0.9), 53, 2.1, fc=RED, alpha=0.2, zorder=2)); ax.text(0, 1.75, 'GROUND FLOOR CUT ≈ 2 M INTO THE PLATEAU · RETAINING ALL ROUND · NO VIEW OUT', fontsize=7, color=RED, ha='center', fontweight='bold', zorder=9)
    # PROPOSED
    ax = axs[1]
    g, l1, l2 = 3.3, 7.8, 12.0
    zg = z.copy()
    m = s < -26.0
    zg[m] = np.interp(s[m], [-52.0, -26.0], [0.7, g])
    zg[s < -52] = np.interp(s[s < -52], s, z)
    zg[(s > -26) & (s < 40)] = g
    ax.plot(s, z, color=GREY, lw=0.9, ls='--', zorder=2)
    # terraced plaza
    xt = np.linspace(-26.0, -52.0, 7); zt = np.linspace(g, 0.7, 7)
    pts = [(-26.0, g)]
    for k_ in range(1, 7): pts += [(xt[k_ - 1] - 0.0, zt[k_]), (xt[k_], zt[k_])] if False else [(xt[k_ - 1], zt[k_]), (xt[k_], zt[k_])]
    pts = [(-9.0, g)] + pts + [(-64, float(np.interp(-64, s, z))), (-64, -4), (40, -4), (40, g)]
    ax.add_patch(MP(pts, closed=True, fc='#E6DCC8', ec='none', zorder=1))
    ax.plot([p[0] for p in pts[:-3]], [p[1] for p in pts[:-3]], color=INK, lw=1.3, zorder=3)
    ax.fill_between(s[s >= 40], z[s >= 40], -4, color='#E6DCC8', zorder=1); ax.plot(s[s >= 40], z[s >= 40], color=INK, lw=1.3, zorder=3)
    ax.plot([40, 40], [g, float(np.interp(40, s, z))], color=INK, lw=1.3, zorder=3)
    ax.set_title('PROPOSED (V4): GF ON THE PLATEAU +3.300 · L1 CANTILEVERS 6.5 M OVER LAMAN TEMU · TERRACES STEP DOWN TO THE JUNCTION', fontsize=8.5, fontweight='bold', loc='left', color=GREEN)
    slab(ax, -9.5, 26.5, g); slab(ax, -26.5, -9.5, g, 0.15, '#8C949C')
    for a, b_ in ((-33.0, -21.5), (21.5, 26.5), (-15.5, -9.5), (9.5, 15.5)): slab(ax, a, b_, l1)
    slab(ax, -20.0, -17.0, l1 - 0.1, 0.3, '#8C949C'); slab(ax, 17.0, 20.0, l1 - 0.1, 0.3, '#8C949C')
    for a, b_ in ((-15.5, -9.5), (9.5, 15.5)): slab(ax, a, b_, l2)
    for x in (-23, -18.5, -15.5, -11, 11, 15.5, 18.5, 23): col(ax, x, g, l2 - 0.2 if abs(x) < 16 else l1 - 0.2)
    roof(ax, 1.6)
    ax.plot([-33.0, -28.3], [11.8, 11.8], color=INK, lw=1.8, zorder=5)
    ax.add_patch(Rectangle((-33.0, l1), 11.5, 3.8, fc='none', ec=ACC, lw=1.2, ls='--', zorder=6))
    for i_ in range(6): ax.plot([-33 + i_ * 11.5 / 6, -33 + (i_ + 1) * 11.5 / 6], [l1 + (3.8 if i_ % 2 == 0 else 0), l1 + (0 if i_ % 2 == 0 else 3.8)], color=ACC, lw=0.8, ls='--', zorder=6)
    ax.text(-27.2, l1 + 4.5, 'MEDIUM-SPAN TRUSS (BEYOND)\n+ CANTILEVER DECK "ANJUNG"', fontsize=6.5, color=ACC, ha='center', fontweight='bold')
    ax.add_patch(Rectangle((40.0, g), 0.35, float(np.interp(40.5, s, z)) - g + 0.2, fc='#8C949C', zorder=5))
    ax.text(30, g + 0.5, 'LOADING YARD +3.300', fontsize=6, ha='center', color=INK)
    for x, zz in ((-30.5, float(np.interp(-30.5, xt, zt)) if False else 2.85), (-36.5, 2.0), (-44, 1.4), (-5, g), (6, g), (-28, l1), (-31, l1)): man(ax, x, zz)
    ax.annotate('', xy=(-64, 3.4), xytext=(-30, l1 + 1.5), arrowprops=dict(arrowstyle='->', color=BLUE, lw=1.0, ls='--'))
    ax.text(-63, 4.4, 'VIEW TO THE STADIUM + RIVER', fontsize=6.5, color=BLUE, fontweight='bold')
    ax.text(-39, -1.6, 'LAMAN TEMU: 6 TERRACES (SEATS + 1:20 RAMP), +3.300 → +0.700', fontsize=6.5, ha='center', fontweight='bold', zorder=9)
    for zz, t in ((g, '+3.300 GF'), (l1, '+7.800 L1'), (l2, '+12.000 L2')): ax.text(57.5, zz + 0.15, t, fontsize=6.5, ha='right', va='bottom', fontweight='bold')
    ax.text(-3.5, g + 0.4, 'TALAM COURT', fontsize=6.5, color=INK, ha='center')
    ax.text(-20, g + 0.4, 'OPEN TO THE PLAZA', fontsize=6, color=ACC, ha='center')
    ax.text(-62, 8.2, 'EXISTING GROUND DASHED', fontsize=6, color=GREY)
    return save(fig, 'f2_section.png')

# ------------------------------------------------------------------ F3 access + circulation
def f3_access():
    xs, ys, Z = T.dem()
    fig, ax = plt.subplots(figsize=(8.6, 7.2)); fig.patch.set_facecolor(BG)
    ax.contour(xs, ys, Z, levels=np.arange(-1, 7, 1.0), colors=['#B8AE98'], linewidths=0.5, zorder=1)
    roads(ax); site(ax)
    poly(ax, SC.disc(26.5), fc='#E2E4E6', ec=INK, lw=0.6, zorder=4); poly(ax, SC.disc(9.0), fc='#F2E6CF', ec=INK, lw=0.5, zorder=5)
    # Laman Temu plaza (SE)
    pl = Polygon([P(26.5, b) for b in np.linspace(120, 158, 12)] + [(108, -9.5), (96, -10)] + [P(26.5, 120)]).buffer(0)
    pl = Polygon([P(27, 120), P(40, 118), (104, -6), (112, -12.5), (95, -10.6), P(42, 160), P(27, 158)] + [P(27, b) for b in np.linspace(158, 120, 10)])
    poly(ax, pl, fc='#E8D6B0', ec=ACC, lw=0.8, zorder=3); txt(ax, (93, -2), 'LAMAN TEMU\nSTEPPED PLAZA', 6.5, ACC)
    # vehicles: one entry/exit at the SW, drop-off at Tengah, parking SW of the building, lorry yard NW
    drv = [(15.0, 0.5), (20, 6), (30, 10), (40.5, 11.5)]
    ax.plot(*np.array(drv).T, color='#9A9FA6', lw=7, zorder=6, solid_capstyle='round')
    svc = [(40.5, 11.5), (33.5, 20), (30.5, 30), (32, 38)]
    ax.plot(*np.array(svc).T, color='#9A9FA6', lw=6, zorder=6, solid_capstyle='round')
    for i in range(6): ax.add_patch(Rectangle((19.5 + i * 2.7, 9.4 + i * 0.75), 2.5, 5.0, angle=14, fc='white', ec=INK, lw=0.4, zorder=7))
    txt(ax, (24, 22), 'PARKING\n5 STAFF + 1 OKU', 6, INK)
    ax.add_patch(MP([(25, 34), (39, 33), (41, 45), (28, 47)], closed=True, fc='#D6D8DB', ec=INK, lw=0.6, zorder=7)); txt(ax, (33, 41), 'LORRY YARD\n+ TURNING', 6, INK)
    arrow(ax, [(12, -12), (15, 0.5), (19, 5.5)], CAR, 2.4)
    txt(ax, (2, -17), 'ONE VEHICLE ENTRY / EXIT FROM THE MAIN ROAD\n(ROAD ≈ +2.2, ONLY ≈ 1 M BELOW THE PLATEAU)', 6.5, CAR, ha='left')
    txt(ax, (46, 6.5), 'DROP-OFF', 6, CAR)
    arrow(ax, [(36, 15), (31.5, 26), (31.5, 33)], '#6B6F75', 1.6, ls='--'); txt(ax, (22, 31), 'SERVICE', 6, '#6B6F75')
    txt(ax, (8, 5), 'MOTOR\n+ BICYCLE', 5.5, INK)
    # pedestrians by origin (line weight = how many)
    peds = [([(118, -26), (110, -12), (96, -4), P(30, 140)], 5.0, 'STADIUM + ESPLANADE + RIVERSIDE\n(MATCH DAYS, EVENING CROWD)', (122, -34)),
            ([(70, -26), (69, -10), P(30, 182.7)], 3.6, 'MAIN-ROAD FOOTPATH', (70, -31)),
            ([(44, 10), P(28.5, 242.8)], 2.6, '', None),
            ([(60, 90), (58, 66), P(30, 317.7)], 1.6, 'ISTANA HILL PATH', (54, 89)),
            ([(110, 80), (98, 66), P(30, 27.9)], 1.6, 'FUTSAL + RIVERSIDE NORTH', (112, 86))]
    for pts, lw, lab, lp in peds:
        arrow(ax, pts, RED, lw, z=16)
        if lab: txt(ax, lp, lab, 6.5, RED)
    for s_, rank in (('SELATAN', 'MAIN'), ('TENGAH', 'ARRIVAL BY CAR'), ('UTARA', 'MINOR'), ('TIMUR', 'MINOR')):
        b = [x for x in SC.SPINES if x['k'] == s_][0]['b']
        txt(ax, P(20.5, b), f'{s_}\n{rank}', 6, ACC)
    txt(ax, P(20.5, 139), 'LAMAN TEMU\nMAIN', 6, ACC)
    north(ax, -10, 70); frame(ax)
    ax.set_title('ACCESS: VEHICLES (BLUE-VIOLET) · SERVICE (GREY) · PEOPLE BY WHERE THEY COME FROM (RED, THICKER = MORE)', fontsize=8.5, fontweight='bold', loc='left')
    return save(fig, 'f3_access.png')

# ------------------------------------------------------------------ F4 plan problems + principle
def f4_plan():
    from PIL import Image
    fig, axs = plt.subplots(1, 2, figsize=(12, 6.2), gridspec_kw=dict(width_ratios=[1, 1.05])); fig.patch.set_facecolor(BG)
    im = Image.open(os.path.join(HERE, 'out', 'study', '_lect_gf.png'))
    axs[0].imshow(im); axs[0].axis('off')
    axs[0].set_title("NOW: GF (V3) WITH THE LECTURER'S MARKS", fontsize=8.5, fontweight='bold', loc='left', color=RED)
    ax = axs[1]
    for r in (9.0, 11.0, 23.0, 26.5): ax.add_patch(Circle(C, r, fc='none', ec=GREY, lw=0.5))
    for b in np.arange(0, 360, 10): ax.plot(*np.array([P(11, b), P(23, b)]).T, color='#D5D8DB', lw=0.4, zorder=1)
    def sector(r0, r1, b0, b1, fc, lab=None, size=5.6, ec=INK, z=3):
        if b1 < b0: b1 += 360
        pts = [P(r1, b) for b in np.linspace(b0, b1, 16)] + [P(r0, b) for b in np.linspace(b1, b0, 16)]
        ax.add_patch(MP(pts, closed=True, fc=fc, ec=ec, lw=0.6, zorder=z))
        if lab: txt(ax, P((r0 + r1) / 2, (b0 + b1) / 2), lab, size, INK, halo=False)
    gates = {x['k']: x['b'] for x in SC.SPINES}
    Z = [(35, 98, '#CFE1D2', 'TOILETS\nNURSING\nFIRST AID'), (98, 120, '#F1D2B8', 'CAFE\n+ KITCHEN'),
         (191, 222, '#E8D9B7', 'KUIH\nSHOPS\nA2 x4'), (250, 282, '#E8D0A8', 'INGREDIENT\nSHOPS\nA1 x4'), (282, 296, '#C9CDD2', 'LOADING\nSTORES'),
         (325, 20, '#D9DCE8', 'INFO · SECURITY\nMDB · LAN · JANITOR')]
    for b0, b1, fc, lab in Z: sector(11, 23, b0, b1, fc, lab)
    sector(11, 30, 120, 160, '#EFE5CF', None, ec=ACC); txt(ax, P(22, 140), 'LAMAN TEMU\nOPEN PLAZA\n(L1 OVER)', 6, ACC, halo=False)
    for b0, b1, lab in ((160, 174, 'CORE 1\nLIFT'), (222, 236, 'CORE 2\nLIFT'), (296, 310, 'CORE 3\nGOODS')):
        sector(11, 23, b0, b1, '#8C949C'); txt(ax, P(17, (b0 + b1) / 2), lab, 5.2, 'white', halo=False)
    for k_, b in gates.items():
        sector(11, 26.5, b - 7.5, b + 7.5, BG, None, ec=ACC)
        ax.plot(*np.array([P(9, b), P(31, b)]).T, color=ACC, lw=1.0, ls='--', zorder=5)
        txt(ax, P(31, b), f'{k_} GATE', 6.2, ACC)
    ax.add_patch(Circle(C, 9.0, fc='#F2E6CF', ec=INK, lw=0.5, zorder=3)); txt(ax, C, 'TALAM\nCOURT', 6.5, INK, halo=False)
    ax.set_xlim(C[0] - 34, C[0] + 34); ax.set_ylim(C[1] - 34, C[1] + 34); ax.set_aspect('equal'); ax.axis('off')
    ax.set_title('PROPOSED GF ZONES: WHOLE 10° BAYS · GATES KEPT OPEN · CORES BESIDE THE GATES', fontsize=8.5, fontweight='bold', loc='left', color=GREEN)
    return save(fig, 'f4_plan.png')

# ------------------------------------------------------------------ F5 core types
def f5_core():
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.4)); fig.patch.set_facecolor(BG)
    for k, ax in enumerate(axs):
        c = np.array([0.0, -60.0])
        def Pc(r, b): return c + r * np.array([math.sin(math.radians(b)), math.cos(math.radians(b))])
        for r in (55.5, 61.5): ax.plot(*np.array([Pc(r, b) for b in np.linspace(-9, 9, 40)]).T, color=INK, lw=1.2)
        for b in (-6.5, 6.5): ax.plot(*np.array([Pc(55.5, b), Pc(61.5, b)]).T, color=INK, lw=1.2)
        if k == 0:
            ax.add_patch(Rectangle((-5.2, -4.4), 10.4, 6.2, fc='#D3D7DB', ec=INK, lw=1.0))
            for i in range(9): ax.plot([-4.6 + i * 0.28 * 4, -4.6 + i * 0.28 * 4], [-4.2, -1.4], color=INK, lw=0.4)
            for i in range(9): ax.plot([-4.6 + i * 0.28 * 4, -4.6 + i * 0.28 * 4], [-1.2, 1.6], color=INK, lw=0.4)
            arc_out = Polygon([tuple(Pc(61.5, b)) for b in np.linspace(-6.5, 6.5, 30)] + [tuple(Pc(55.5, b)) for b in np.linspace(6.5, -6.5, 30)])
            left = arc_out.difference(Polygon([(-5.2, -4.4), (5.2, -4.4), (5.2, 1.8), (-5.2, 1.8)]))
            poly(ax, left, fc=RED, alpha=0.35, ec='none')
            ax.set_title('V3: STRAIGHT STAIR IN A ROUND RING\n= 4 LEFTOVER CORNERS (RED)', fontsize=8.5, fontweight='bold', color=RED, loc='left')
        else:
            for b in np.linspace(-5.8, 5.8, 15):
                ax.plot(*np.array([Pc(56.2, b), Pc(58.4, b)]).T, color=INK, lw=0.45)
                ax.plot(*np.array([Pc(58.6, b), Pc(60.8, b)]).T, color=INK, lw=0.45)
            ax.plot(*np.array([Pc(58.5, b) for b in np.linspace(-6.0, 6.0, 30)]).T, color=INK, lw=1.0)
            ax.add_patch(MP([tuple(Pc(56.2, b)) for b in np.linspace(-6.4, -5.9, 3)] + [tuple(Pc(60.8, b)) for b in np.linspace(-5.9, -6.4, 3)], closed=True, fc='#9AA3AD'))
            txt(ax, Pc(58.5, -7.9), 'RISER\nDUCT', 6, INK)
            ax.add_patch(MP([tuple(Pc(56.2, b)) for b in np.linspace(6.4, 8.9, 6)] + [tuple(Pc(60.8, b)) for b in np.linspace(8.9, 6.4, 6)], closed=True, fc='#C9CDD2', ec=INK, lw=0.8))
            txt(ax, Pc(58.5, 7.65), 'LIFT', 6, INK, halo=False)
            ax.set_title('V4: STAIR FOLLOWS THE RING (CURVED FLIGHTS,\nGOING ≥ 280 AT THE WALKING LINE) = NO LEFTOVERS', fontsize=8.5, fontweight='bold', color=GREEN, loc='left')
        ax.set_xlim(-9, 9); ax.set_ylim(-6.5, 3.5); ax.set_aspect('equal'); ax.axis('off')
    return save(fig, 'f5_core.png')

# ------------------------------------------------------------------ F6 medium span (Laman Temu truss)
def f6_span():
    fig, ax = plt.subplots(figsize=(11, 5.2)); fig.patch.set_facecolor(BG)
    L = 2 * 23 * math.sin(math.radians(18)); g, l1, rf = 3.3, 7.8, 11.9
    ax.fill_between([-6, L + 6], [-1.2, -1.2], [-4, -4], color='#E6DCC8')
    # steps of the plaza below
    xs = np.linspace(-6, L + 6, 2); ax.plot(xs, [0.6, 0.6], color=INK, lw=0.8)
    for i in range(8): ax.add_patch(Rectangle((-6 + i * 0.0, 0.6 - i * 0.22 - 0.0), 0, 0))
    ax.fill_between([-6, L + 6], [0.6, 0.6], [-1.2, -1.2], color='#D9CBB0')
    ax.text(L / 2, -0.4, 'LAMAN TEMU STEPS BELOW (COLUMN-FREE)', ha='center', fontsize=7, fontweight='bold')
    for x in (0, L):
        ax.add_patch(Rectangle((x - 0.2, -1.2), 0.4, rf + 1.2, fc=INK)); ax.add_patch(Rectangle((x - 0.8, -2.4), 1.6, 1.0, fc='#8C949C'))
    n = 6; bay = L / n
    ax.plot([0, L], [l1 - 0.1, l1 - 0.1], color=ACC, lw=4); ax.plot([0, L], [rf - 0.4, rf - 0.4], color=ACC, lw=4)
    for i in range(n + 1): ax.plot([i * bay, i * bay], [l1, rf - 0.4], color=ACC, lw=2)
    for i in range(n):
        x0, x1 = i * bay, (i + 1) * bay
        if i < n / 2: ax.plot([x0, x1], [rf - 0.4, l1], color=ACC, lw=2)
        else: ax.plot([x0, x1], [l1, rf - 0.4], color=ACC, lw=2)
    ax.add_patch(Rectangle((-6, l1 - 0.15), L + 12, 0.15, fc=INK)); ax.add_patch(Rectangle((-6, rf - 0.2), L + 12, 0.35, fc='#C9CDD2', ec=INK, lw=0.5))
    for x in (2, 6, 9.5): man(ax, x, l1)
    for x in (3.5, 8, 12): man(ax, x, 0.6)
    ax.text(L / 2, -3.0, 'PILE CAP + 2 BORED PILES UNDER EACH COLUMN', ha='center', fontsize=6.5, color=INK)
    ax.annotate('', xy=(0, 13.6), xytext=(L, 13.6), arrowprops=dict(arrowstyle='<->', color=INK, lw=0.8))
    ax.text(L / 2, 13.9, f'MEDIUM SPAN {L:.1f} M (COLUMN E TO COLUMN E, ON THE CHORD)', ha='center', fontsize=8, fontweight='bold')
    ax.annotate('', xy=(L + 2.2, l1), xytext=(L + 2.2, rf - 0.4), arrowprops=dict(arrowstyle='<->', color=INK, lw=0.8))
    ax.text(L + 2.6, (l1 + rf) / 2, 'STOREY-DEEP\nPRATT TRUSS\n≈ 3.7 M', fontsize=7, va='center')
    ax.text(-5.8, l1 + 0.4, '+7.800 L1 DECK\n(150 SLAB ON BOTTOM CHORD)', fontsize=6.5)
    ax.text(-5.8, rf + 0.5, 'OUTER ROOF TIER ON TOP CHORD', fontsize=6.5)
    ax.text(L / 2, 5.6, 'CLEAR HEIGHT 4.0-7.0 M OVER THE STEPS · VIEW OUT TO THE STADIUM + RIVER', ha='center', fontsize=7, color=BLUE, fontweight='bold')
    ax.set_xlim(-6.5, L + 7.5); ax.set_ylim(-4.2, 15); ax.set_aspect('equal'); ax.axis('off')
    ax.set_title('THE MEDIUM-SPAN STRUCTURE: ONE TRUSS LIFTS THE FIRST FLOOR OVER LAMAN TEMU (ELEVATION, UNROLLED)', fontsize=8.5, fontweight='bold', loc='left')
    return save(fig, 'f6_span.png')

if __name__ == '__main__':
    for f in (f1_levels, f2_section, f3_access, f4_plan, f5_core, f6_span):
        print(f())

"""Board figures in the user's look (white paper, black line, teal dot screens), drawn as vectors with matplotlib and
screened by style.halftone:

  peninsula_map()      CONCEPT: the 11 states + KL/Putrajaya, each flavour drawn to the knot at Temerloh
  topo_fig()           SITE: hill-shaded terrain from the user's site_c contours (the plateau, the fall to the river)
  analysis_fig(kind)   SITE: 'sun' | 'access' | 'noise' | 'views' over the site plan (local metres, site6 frame)
  site_section(img)    SITE: terrain W-E through the centre, the section render dropped in at its true scale

Every figure is two passes of the same axes: 'fill' (grey = tone, see G) and 'line' (black ink on transparent).
Coordinates = v6/site6.py local metres (origin SW site corner); centre C = (44.0, 27.8).
"""
import os, sys, io, json, math
import numpy as np
from PIL import Image
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPoly, FancyArrowPatch, Circle, Wedge
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..'))
import style

plt.rcParams.update({'font.family': 'Liberation Sans', 'font.size': 7})
INK = '#141414'; DEEP = '#3F7A80'; TEAL = '#72AEB4'
C = np.array([44.0, 27.8]); QIBLA = 292.3
GATES = {'TIMUR': 32.7, 'SELATAN': 182.7, 'TENGAH': 242.7, 'UTARA': 317.7}   # plan6 bay centres B0 + 15k
ENTRY = (1.38, 14.5)                                                          # vehicle entry, west lane
LAT, LON = 3.448, 102.418


def G(d):
    """grey for a tone 'darkness' d (style.halftone bands: .10-.22 sparse pale dots, .22 PALE, .32-.45 PALE+MID dots,
    .45 MID, .55-.68 MID+TEAL dots, .68 TEAL, .86 DEEP)"""
    return (1 - d, 1 - d, 1 - d)


def two_pass(draw, xlim, ylim, width_in, dpi=300, cell=5, pasted=()):
    """pasted = [(RGBA image already screened, (x0, x1, y0, y1) data extent)]: laid between the tone and the ink"""
    w = width_in; h = w * (ylim[1] - ylim[0]) / (xlim[1] - xlim[0]); ims = []
    for mode in ('fill', 'line'):
        fig = plt.figure(figsize=(w, h)); ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(*xlim); ax.set_ylim(*ylim); ax.set_aspect('equal'); ax.axis('off')
        draw(ax, mode)
        b = io.BytesIO(); fig.savefig(b, dpi=dpi, facecolor='white' if mode == 'fill' else 'none', transparent=mode == 'line')
        plt.close(fig); b.seek(0); ims.append(Image.open(b).convert('RGBA' if mode == 'line' else 'RGB'))
    res = style.halftone(ims[0], None, cell, sky_white=False, veg_lift=0, norm=False).convert('RGBA')
    W, H = res.size
    for im, (a, b, c, d) in pasted:
        u0 = (a - xlim[0]) / (xlim[1] - xlim[0]) * W; u1 = (b - xlim[0]) / (xlim[1] - xlim[0]) * W
        v0 = (ylim[1] - d) / (ylim[1] - ylim[0]) * H; v1 = (ylim[1] - c) / (ylim[1] - ylim[0]) * H
        im = im.convert('RGBA').resize((max(1, round(u1 - u0)), max(1, round(v1 - v0))), Image.LANCZOS)
        res.alpha_composite(im, (round(u0), round(v0)))
    res.alpha_composite(ims[1].resize(res.size))
    return res.convert('RGB')


def sun_dir(month, day, hour_local):
    doy = (np.datetime64(f'2026-{month:02d}-{day:02d}') - np.datetime64('2026-01-01')).astype(int) + 1
    g = 2 * math.pi / 365 * (doy - 1 + (hour_local - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g) \
          - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    tst = hour_local * 60 + eqt + 4 * LON - 60 * 8
    ha = math.radians(tst / 4 - 180); lat = math.radians(LAT)
    cz = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(ha)
    zen = math.acos(max(-1, min(1, cz)))
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(lat) - math.tan(dec) * math.cos(lat))) + 180
    return az % 360, 90 - math.degrees(zen)


def polys(geom):
    if geom.is_empty: return []
    return list(geom.geoms) if hasattr(geom, 'geoms') else [geom]


def add_poly(ax, g, **kw):
    for p in polys(g):
        if p.geom_type != 'Polygon': continue
        ax.add_patch(MPoly(np.asarray(p.exterior.coords), closed=True, **kw))
        for r in p.interiors: ax.add_patch(MPoly(np.asarray(r.coords), closed=True, fc='white' if kw.get('fc') not in (None, 'none') else 'none', ec=kw.get('ec', 'none'), lw=kw.get('lw', 0)))


def arrow(ax, p0, p1, lw=1.4, col=INK, ms=10, style_='-|>', ls='-'):
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle=style_, mutation_scale=ms, lw=lw, color=col, ls=ls, shrinkA=0, shrinkB=0))


def tag(ax, x, y, s, size=6.5, bold=True, col=INK, ha='center', va='center', rot=0, box=False):
    kw = dict(boxstyle='square,pad=0.25', fc='white', ec='none') if box else None
    ax.text(x, y, s.upper(), fontsize=size, fontweight='bold' if bold else 'normal', color=col, ha=ha, va=va, rotation=rot,
            bbox=kw, linespacing=1.25)


def num(ax, x, y, n, r=2.6, size=6.5):
    ax.add_patch(Circle((x, y), r, fc='white', ec=INK, lw=0.8, zorder=9)); ax.text(x, y, str(n), fontsize=size, fontweight='bold', ha='center', va='center', zorder=10)


# ------------------------------------------------------------------------------------------------ CONCEPT: the peninsula
FLAVOUR = {   # signature dish of each state (as commonly known) -> the guest shops / host spaces of the interior study
    'Perlis': 'HARUMANIS', 'Kedah': 'LAKSA KEDAH', 'Pulau Pinang': 'CHAR KUEY TEOW', 'Perak': 'IPOH WHITE COFFEE',
    'Kelantan': 'NASI KERABU', 'Terengganu': 'KEROPOK LEKOR', 'Pahang': 'PATIN TEMPOYAK', 'Selangor': 'NASI LEMAK',
    'Negeri Sembilan': 'MASAK LEMAK CILI API', 'Melaka': 'ASAM PEDAS', 'Johor': 'LAKSA JOHOR'}
TEMERLOH = (102.418, 3.448)


def peninsula_map(width_in=7.2, threads=True):
    from shapely.geometry import shape
    from shapely.ops import unary_union
    gj = json.load(open(os.path.join(HERE, '..', '..', 'v3', 'peninsula_states.geojson')))
    S = {f['properties']['name']: shape(f['geometry']) for f in gj['features']}
    S['Selangor'] = unary_union([S['Selangor'], S.pop('Kuala Lumpur'), S.pop('Putrajaya')])
    k = math.cos(math.radians(4.0))
    tr = lambda x, y: ((x - 102.0) * k * 111.0, (y - 4.0) * 111.0)     # km, local equirectangular
    from shapely import affinity
    S = {n: affinity.affine_transform(g, [k * 111, 0, 0, 111, -102 * k * 111, -4 * 111]) for n, g in S.items()}
    T = np.array(tr(*TEMERLOH))
    # label anchors (km) pushed off the coast so the names sit in the sea, west states left, east states right
    LAB = {'Perlis': (-330, 330), 'Kedah': (-330, 255), 'Pulau Pinang': (-330, 180), 'Perak': (-330, 95), 'Selangor': (-330, -20),
           'Negeri Sembilan': (-330, -105), 'Melaka': (-330, -185), 'Johor': (240, -265), 'Pahang': (250, -60),
           'Terengganu': (250, 150), 'Kelantan': (250, 300)}

    def draw(ax, mode):
        if mode == 'fill':
            for n, g in S.items():
                add_poly(ax, g, fc=G(0.56 if n == 'Pahang' else 0.17), ec='none')
            ax.add_patch(Circle(T, 30, fc=G(0.9), ec='none'))
            return
        for n, g in S.items():
            add_poly(ax, g, fc='none', ec=INK, lw=0.45)
        for n, g in S.items():
            c = np.array(g.representative_point().coords[0]); lab = np.array(LAB[n], float)
            ax.plot(*c, 'o', ms=2.6, color=INK)
            if n != 'Pahang' and threads:   # the flavour travels: a curved thread from each state to the knot
                m = (c + T) / 2; nrm = np.array([-(T - c)[1], (T - c)[0]]); nrm /= np.linalg.norm(nrm) + 1e-9
                ctrl = m + nrm * 0.18 * np.linalg.norm(T - c) * (1 if c[0] < T[0] else -1)
                tt = np.linspace(0, 1, 60)[:, None]; pts = (1 - tt) ** 2 * c + 2 * (1 - tt) * tt * ctrl + tt ** 2 * T
                ax.plot(pts[:, 0], pts[:, 1], color=DEEP, lw=1.1, solid_capstyle='round')
                arrow(ax, tuple(pts[-8]), tuple(pts[-2]), lw=1.1, col=DEEP, ms=7)
            ax.plot([c[0], lab[0] + (40 if lab[0] < 0 else -40)], [c[1], lab[1]], color=INK, lw=0.35, ls=(0, (2, 2)))
            ha = 'right' if lab[0] < 0 else 'left'
            ax.text(lab[0] + (36 if lab[0] < 0 else -36), lab[1] + 7, n.upper() + (' + KL + PUTRAJAYA' if n == 'Selangor' else ''),
                    fontsize=6.3, fontweight='bold', ha=ha, va='bottom', color=INK)
            ax.text(lab[0] + (36 if lab[0] < 0 else -36), lab[1] + 2, FLAVOUR[n], fontsize=5.6, ha=ha, va='top', color=DEEP)
        for r in (14, 24, 34):
            ax.add_patch(Circle(T, r, fc='none', ec=INK, lw=0.5))
        ax.text(T[0] + 40, T[1] - 18, 'TEMERLOH', fontsize=8, fontweight='bold', ha='left', va='top')
        ax.text(T[0] + 40, T[1] - 31, 'TITIK TEMU · WHERE SUNGAI SEMANTAN\nMEETS SUNGAI PAHANG', fontsize=5.4, ha='left', va='top', color=INK)
        ax.text(-490, -320, 'PENINSULAR MALAYSIA · STATES FROM NATURAL EARTH ADMIN-1 · NTS', fontsize=4.8, ha='left', color=INK)
    return two_pass(draw, (-500, 420), (-335, 360), width_in)


# ------------------------------------------------------------------------------------------------ SITE helpers
def site_mod():
    import site6
    return site6


XL, YL = (-28.0, 128.0), (-42.0, 96.0)        # site analysis frame (local m) - site + its four edges


def base(ax, mode, s6, tone_site=0.0, trees=True, contours=True, bldg_tone=0.4, roads_tone=0.12):
    """the user's site-plan language: roads pale teal, neighbours hatched, contours thin, trees as circles"""
    if mode == 'fill':
        add_poly(ax, s6.ROADS_ALL, fc=G(roads_tone), ec='none')
        add_poly(ax, s6.RIVER, fc=G(0.5), ec='none')
        for b in s6.BLDGS: add_poly(ax, b['poly'], fc=G(bldg_tone), ec='none')
        if tone_site: add_poly(ax, s6.SITE, fc=G(tone_site), ec='none')
        return
    if contours:
        for z, g in s6.LAYERS:
            for p in polys(g):
                if p.geom_type == 'Polygon': ax.plot(*np.asarray(p.exterior.coords).T, color=INK, lw=0.25, alpha=0.8)
    add_poly(ax, s6.ROADS_ALL, fc='none', ec=INK, lw=0.4)
    for b in s6.BLDGS: add_poly(ax, b['poly'], fc='none', ec=INK, lw=0.5, hatch='/////')
    if trees:
        for t in s6.trees():
            ax.add_patch(Circle((t['x'], t['y']), 2.2 * t['s'], fc='white', ec=INK, lw=0.35, alpha=0.95))
    ax.add_patch(MPoly(np.asarray(s6.SITE.exterior.coords), closed=True, fc='none', ec=INK, lw=1.1, ls=(0, (8, 2, 1.5, 2))))


def building_ring(ax, mode, r_out=24.0, r_in=9.0, tone=0.75):
    if mode == 'fill':
        ax.add_patch(Wedge(tuple(C), r_out, 0, 360, width=r_out - r_in, fc=G(tone), ec='none'))
    else:
        for r in (r_out, r_in): ax.add_patch(Circle(tuple(C), r, fc='none', ec=INK, lw=0.7))


def north(ax, x, y, s=6):
    ax.add_patch(MPoly([(x, y + s), (x - s * 0.4, y - s * 0.5), (x, y - s * 0.2)], closed=True, fc=INK, ec=INK, lw=0.5))
    ax.add_patch(MPoly([(x, y + s), (x + s * 0.4, y - s * 0.5), (x, y - s * 0.2)], closed=True, fc='white', ec=INK, lw=0.5))
    ax.text(x, y + s + 1.2, 'N', fontsize=7, fontweight='bold', ha='center', va='bottom')


def topo_fig(width_in=4.6):
    s6 = site_mod(); xs, ys, Z = s6.dem()
    from matplotlib.colors import LightSource
    m = (xs >= XL[0] - 2) & (xs <= XL[1] + 2); n = (ys >= YL[0] - 2) & (ys <= YL[1] + 2)
    Zc = Z[np.ix_(n, m)]; ls = LightSource(azdeg=315, altdeg=40)
    hs = ls.hillshade(Zc, vert_exag=2.5, dx=s6.D, dy=s6.D)
    band = np.floor(Zc / 2.0)                                       # 2 m terraces of the user's contour model
    tone = np.clip(0.08 + band * 0.07 + (0.55 - hs) * 0.55, 0, 0.95)

    def draw(ax, mode):
        if mode == 'fill':
            ax.imshow(1 - tone, cmap='gray', vmin=0, vmax=1, extent=(xs[m][0], xs[m][-1], ys[n][0], ys[n][-1]), origin='lower', interpolation='bilinear')
            return
        cs = ax.contour(xs[m], ys[n], Zc, levels=np.arange(0, 14, 1.0), colors=INK, linewidths=[0.6 if l % 2 == 0 else 0.25 for l in np.arange(0, 14, 1.0)])
        ax.clabel(cs, levels=np.arange(2, 14, 2.0), fmt='+%.0f', fontsize=5, inline_spacing=2)
        add_poly(ax, s6.ROADS_ALL, fc='none', ec=INK, lw=0.4)
        ax.add_patch(MPoly(np.asarray(s6.SITE.exterior.coords), closed=True, fc='none', ec=INK, lw=1.1, ls=(0, (8, 2, 1.5, 2))))
        ax.add_patch(Circle(tuple(C), 24, fc='none', ec=INK, lw=0.6, ls=(0, (3, 2))))
        tag(ax, C[0], C[1], 'PLATEAU\n+6.4 TO +7.0', 6, box=True)
        tag(ax, 60, -16, 'MAIN ROAD +0.1 TO +1.0', 5.5, box=True, rot=-7)
        tag(ax, 112, 50, 'FALL TO THE RIVER', 5.5, box=True, rot=-83)
        north(ax, 118, 82)
    return two_pass(draw, XL, YL, width_in)


def analysis_fig(kind, width_in=4.6):
    s6 = site_mod()

    def draw(ax, mode):
        if kind == 'sun':
            base(ax, mode, s6, trees=False); building_ring(ax, mode, tone=0.3)
            if mode == 'fill': return
            R = 52
            for (mo, lab, ls_) in ((6, '21 JUN', '-'), (3, '21 MAR / SEP', (0, (4, 2))), (12, '21 DEC', '-')):
                pts = []
                for h in np.arange(6.5, 19.6, 0.1):
                    az, el = sun_dir(mo, 21, h)
                    if el < 0: continue
                    rr = R * (90 - el) / 90; a = math.radians(az); pts.append((C[0] + rr * math.sin(a), C[1] + rr * math.cos(a)))
                pts = np.array(pts); ax.plot(pts[:, 0], pts[:, 1], color=DEEP, lw=1.3, ls=ls_)
                end = pts[-1]; ax.text(end[0] - 2, end[1] + (3 if mo == 6 else -4), lab, fontsize=5.4, fontweight='bold', color=DEEP, ha='right')
            for h in (9, 12, 15, 18):
                az, el = sun_dir(12, 21, h + 0.17); rr = R * (90 - el) / 90; a = math.radians(az)
                ax.text(C[0] + rr * math.sin(a), C[1] + rr * math.cos(a) - 4, f'{h:02d}:00', fontsize=5, ha='center', color=INK)
            ax.add_patch(Circle(tuple(C), R, fc='none', ec=INK, lw=0.4, ls=(0, (2, 2))))
            # monsoons (regional pattern, MetMalaysia): NE Nov-Mar wet, SW May-Sep
            arrow(ax, (118, 88), (88, 58), lw=3.2, col=INK, ms=16); tag(ax, 112, 93, 'NE MONSOON\nNOV-MAR · WET', 5.6, box=True)
            arrow(ax, (-22, -36), (8, -6), lw=3.2, col=INK, ms=16); tag(ax, -8, -30, 'SW MONSOON\nMAY-SEP', 5.6, box=True)
            arrow(ax, (98, 26), (74, 26), lw=1.2, col=INK, ms=9, ls=(0, (3, 2))); tag(ax, 110, 20, 'RIVER BREEZE\n(AFTERNOON)', 5, box=True)
            north(ax, 118, 0)
        elif kind == 'access':
            base(ax, mode, s6); building_ring(ax, mode, tone=0.3)
            if mode == 'fill':
                for gk, b in GATES.items():
                    a = math.radians(b); ax.add_patch(Wedge(tuple(C), 34, 90 - b - 7, 90 - b + 7, width=10, fc=G(0.72), ec='none'))
                return
            for gk, b in GATES.items():
                a = math.radians(b); p = C + 40 * np.array([math.sin(a), math.cos(a)])
                tag(ax, p[0], p[1], gk, 6, box=True)
            arrow(ax, (44, -30), (44, -2), lw=2.2, ms=13); tag(ax, 44, -35, 'PEDESTRIANS FROM THE MAIN ROAD\n+ BUS STOP', 5.4, box=True)
            arrow(ax, (-24, 14.5), (ENTRY[0] + 6, ENTRY[1]), lw=2.2, ms=13, ls=(0, (4, 2)))
            tag(ax, -14, 22, 'CARS · DROP-OFF\nWEST LANE', 5.4, box=True)
            arrow(ax, (20, 92), (34, 62), lw=1.6, ms=11, ls=(0, (4, 2))); tag(ax, 14, 94, 'SERVICE · NORTH LANE', 5.4, box=True)
            arrow(ax, (124, 30), (86, 30), lw=2.2, ms=13); tag(ax, 112, 38, 'FROM JALAN IBRAHIM\n+ ESPLANADE', 5.4, box=True)
            north(ax, 118, 82)
        elif kind == 'noise':
            base(ax, mode, s6, trees=False); building_ring(ax, mode, tone=0.3)
            s = np.asarray(s6.SITE.exterior.coords)
            for (a, b), lab, d0 in (((s[0], s[1]), 'JALAN TOK MUDA AWANG NGAH', 0), ((s[1], s[2]), 'JALAN IBRAHIM', 1)):
                v = (b - a) / np.linalg.norm(b - a); nrm = np.array([-v[1], v[0]])
                for i, (off, d) in enumerate(((2, 0.72), (8, 0.5), (14, 0.3), (20, 0.16))):
                    q0, q1 = a + nrm * off, b + nrm * off
                    if mode == 'fill': ax.plot([q0[0], q1[0]], [q0[1], q1[1]], color=G(d), lw=9, solid_capstyle='butt')
                if mode == 'line':
                    m_ = (a + b) / 2 - nrm * 6; ang = math.degrees(math.atan2(v[1], v[0]))
                    ax.text(*m_, lab + ' · TRAFFIC NOISE', fontsize=5.4, fontweight='bold', ha='center', va='center', rotation=ang, bbox=dict(fc='white', ec='none', pad=1))
            if mode == 'fill': return
            tag(ax, 72, 10, 'NOISE FALLS OFF\nACROSS 20 M OF\nSTEPPED PLAZA', 5.4, box=True)
            tag(ax, C[0], C[1], 'COURT\n(QUIET CORE)', 5.6, box=True)
            north(ax, 118, 82)
        elif kind == 'views':
            base(ax, mode, s6); building_ring(ax, mode, tone=0.3)
            if mode == 'fill':
                ax.add_patch(Wedge(tuple(C), 95, 90 - 120, 90 - 60, width=70, fc=G(0.14), ec='none'))   # view cone to the river
                return
            for b0, b1, lab in ((60, 120, 'VIEW TO THE RIVER\n+ ESPLANADE'), (150, 210, 'FRONTAGE TO\nTHE MAIN ROAD')):
                for b in (b0, b1):
                    a = math.radians(b); ax.plot([C[0] + 26 * math.sin(a), C[0] + 90 * math.sin(a)], [C[1] + 26 * math.cos(a), C[1] + 90 * math.cos(a)], color=INK, lw=0.6, ls=(0, (4, 2)))
                a = math.radians((b0 + b1) / 2); rr = 62 if b0 == 60 else 48; tag(ax, C[0] + rr * math.sin(a), C[1] + rr * math.cos(a), lab, 5.6, box=True)
            a = math.radians(QIBLA); ax.plot([C[0], C[0] + 80 * math.sin(a)], [C[1], C[1] + 80 * math.cos(a)], color=DEEP, lw=1.4)
            tag(ax, C[0] + 60 * math.sin(a), C[1] + 60 * math.cos(a) + 4, 'KIBLAT 292.3°', 5.6, col=DEEP, box=True)
            tag(ax, 8, 70, 'MATURE TREES ON THE\nSLOPES ARE KEPT', 5.4, box=True)
            north(ax, 118, 82)
    return two_pass(draw, XL, YL, width_in)


def site_section(sec_img=None, width_in=10.0, z_c=13.0, scale=96.0, aspect=0.5):
    """W-E terrain through C (from the DEM) with the model's section render at its true scale in the middle"""
    s6 = site_mod(); xs, ys, Z = s6.dem()
    i = int(round((C[1] - s6.Y0) / s6.D)); prof = Z[i]
    x0, x1 = -80.0, 168.0; m = (xs >= x0) & (xs <= x1)
    zlo, zhi = -1.0, 30.0; VE = 1.0

    xa, xb = C[0] - scale / 2, C[0] + scale / 2                     # the section render covers xa..xb
    out_ = m & ((xs < xa + 0.5) | (xs > xb - 0.5))

    def draw(ax, mode):
        if mode == 'fill':
            for sel in (m & (xs <= xa + 0.5), m & (xs >= xb - 0.5)):
                ax.fill_between(xs[sel], zlo, prof[sel], color=G(0.62), lw=0)
            return
        for sel in (m & (xs <= xa + 0.5), m & (xs >= xb - 0.5)):
            ax.plot(xs[sel], prof[sel], color=INK, lw=1.0)
        for z in range(0, 30, 2):
            ax.plot([x0, x0 + 3], [z, z], color=INK, lw=0.4)
            ax.text(x0 + 4, z, f'+{z}', fontsize=4.6, va='center', bbox=dict(fc='white', ec='none', pad=0.5))
        for x, lab in ((-40, 'WEST LANE'), (112, 'JALAN IBRAHIM'), (150, 'TO SUNGAI PAHANG')):
            ax.text(x, float(np.interp(x, xs, prof)) + 1.5, lab, fontsize=5.4, fontweight='bold', ha='center')
        for z, lab in ((6.4, 'GF +6.400'), (12.0, 'L1 +12.000'), (26.4, 'FUNNEL RIM +26.400')):
            ax.plot([xb - 4, xb + 6], [z, z], color=INK, lw=0.6)
            ax.text(xb + 7, z, lab, fontsize=5, va='center', bbox=dict(fc='white', ec='none', pad=0.5))
    ext = (xa, xb, z_c - scale * aspect / 2, z_c + scale * aspect / 2)
    if sec_img is not None:      # keep only the part of the render inside the figure's z range
        H = sec_img.height; top = ext[3]; bot = ext[2]
        r0 = int(max(0, (top - zhi) / (top - bot) * H)); r1 = int(min(H, (top - zlo) / (top - bot) * H))
        sec_img = sec_img.crop((0, r0, sec_img.width, r1)); ext = (xa, xb, top - r1 / H * (top - bot), top - r0 / H * (top - bot))
    return two_pass(draw, (x0, x1), (zlo, zhi), width_in, pasted=[(sec_img, ext)] if sec_img is not None else ())


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
    peninsula_map().save(os.path.join(out, 'f_map.png')); topo_fig().save(os.path.join(out, 'f_topo.png'))
    for k in ('sun', 'access', 'noise', 'views'): analysis_fig(k).save(os.path.join(out, f'f_{k}.png'))
    site_section().save(os.path.join(out, 'f_sect.png'))

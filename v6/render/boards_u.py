"""A1 landscape boards in the style of the user's Crit 2 sheets (white, thin frame, Arial-type caps, teal, the same title
block columns PROJECT | COURSE | TITLE | SCALE | DATE | DWGNO):

    python3 v6/render/boards_u.py <render_dir> <climate.npz> <out_dir>

  A-901 PERSPECTIVES        Cycles renders of the user's own SketchUp model (render_u.py)
  A-902 CLIMATE RESPONSE    sun path, sun hours, GF shading, roof drainage to the rain vortex, sky view (climate_u.py)
Outputs PNG (150 dpi) + PDF (A1, 841 x 594 mm) per board.
"""
import sys, os, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, ListedColormap

DPI = 150; S = DPI / 72.0                         # board units = points (A1 = 2384 x 1684 pt), like the user's sheets
W_PT, H_PT = 2383.92, 1683.6
INK = (20, 20, 20); TEAL = (94, 158, 160); TEAL_L = (184, 216, 216); GREY = (110, 110, 110)
FD = '/usr/share/fonts/truetype/liberation/'
TEAL_HEX = '#5E9EA0'; TEAL_L_HEX = '#B8D8D8'
CMAP_SUN = LinearSegmentedColormap.from_list('sun', ['#24464F', '#3F7A80', '#5E9EA0', '#A9D3D3', '#F2E6B8', '#F2C14E'])
JUN_COL, QIB_COL, DEC_COL = '#C9822B', '#8B2E2E', '#24464F'     # sun path date / kiblat colours (sheets_u.py sets teal)
CMAP_SVF = LinearSegmentedColormap.from_list('svf', ['#EEF3F3', '#A9D3D3', '#5E9EA0', '#24464F'])

_F = {}
def F(size, bold=False):
    k = (round(size * S), bold)
    if k not in _F: _F[k] = ImageFont.truetype(FD + ('LiberationSans-Bold.ttf' if bold else 'LiberationSans-Regular.ttf'), k[0])
    return _F[k]
def px(v): return int(round(v * S))


class Board:
    def __init__(self, title, dwg, scale='NTS'):
        self.im = Image.new('RGB', (px(W_PT), px(H_PT)), 'white'); self.d = ImageDraw.Draw(self.im)
        d = self.d; lw = max(1, px(1.2))
        d.rectangle([px(57), px(23), px(2355), px(1655)], outline=INK, width=lw)            # frame
        d.line([px(57), px(1559), px(2355), px(1559)], fill=INK, width=lw)                  # title block
        cols = [57, 397, 709, 1817, 2016, 2186, 2355]
        for x in cols[1:-1]: d.line([px(x), px(1559), px(x), px(1655)], fill=INK, width=max(1, px(0.8)))
        for x, lab in zip(cols, ['PROJECT', 'COURSE', 'TITLE', 'SCALE', 'DATE', 'DWGNO']):
            self.t(x + 7, 1567, lab, 5.2)
        self.t(64, 1585, 'TITIK TEMU · SIMPUL RASA SEMENANJUNG', 9.5, True)
        self.t(64, 1606, 'ESPLANADE LOCAL COMMERCIAL HUB, SITE C, TEMERLOH', 5.8)
        self.t(64, 1624, 'MEGAT MUHAMMAD IHSAN', 5.8)
        self.t(404, 1589, 'BAAR 3101 ARCHITECTURAL DESIGN 5', 7.5, True)
        self.t(716, 1594, title, 13, True)
        self.t(1824, 1594, scale, 9, True)
        self.t(2193, 1594, dwg, 9, True)

    def t(self, x, y, s, size, bold=False, fill=INK, anchor='la'):
        self.d.text((px(x), px(y)), s.upper(), font=F(size, bold), fill=fill, anchor=anchor)

    def para(self, x, y, s, size, width, bold=False, fill=INK, lh=1.45):
        f = F(size, bold); words = s.upper().split(' '); line = ''; yy = y
        for w in words + [None]:
            test = (line + ' ' + w).strip() if w else None
            if w is not None and f.getlength(test) <= px(width): line = test; continue
            self.d.text((px(x), px(yy)), line, font=f, fill=fill); yy += size * lh; line = w or ''
        return yy

    def label(self, x, y, title, sub='', w=420):
        """the user's drawing title: circle, bold caps title on a rule, small caps line below"""
        r = 12; lw = max(1, px(0.9))
        self.d.ellipse([px(x), px(y), px(x + 2 * r), px(y + 2 * r)], outline=INK, width=lw)
        self.t(x + 2 * r + 8, y + 4, title, 9.5, True)
        self.d.line([px(x + 2 * r + 6), px(y + 2 * r - 6), px(x + 2 * r + 6 + w), px(y + 2 * r - 6)], fill=INK, width=lw)
        if sub: self.t(x + 2 * r + 8, y + 2 * r - 2, sub, 5.6)

    def image(self, path_or_im, box, fit='cover'):
        im = path_or_im if isinstance(path_or_im, Image.Image) else Image.open(path_or_im)
        im = im.convert('RGB'); x, y, w, h = box; W, H = px(w), px(h)
        r = max(W / im.width, H / im.height) if fit == 'cover' else min(W / im.width, H / im.height)
        im = im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS)
        if fit == 'cover':
            l = (im.width - W) // 2; tp = (im.height - H) // 2; im = im.crop((l, tp, l + W, tp + H)); ox = oy = 0
        else:
            ox = (W - im.width) // 2; oy = (H - im.height) // 2
        self.im.paste(im, (px(x) + ox, px(y) + oy))

    def save(self, out, name):
        self.im.save(os.path.join(out, name + '.png'))
        self.im.save(os.path.join(out, name + '.pdf'), resolution=DPI)
        print('saved', name)


def fig_to_im(fig, dpi=DPI * 1.2):
    import io
    b = io.BytesIO(); fig.savefig(b, dpi=dpi, transparent=False, facecolor='white'); plt.close(fig); b.seek(0)
    return Image.open(b).convert('RGB')


plt.rcParams.update({'font.family': 'Liberation Sans', 'font.size': 7, 'axes.edgecolor': '#141414', 'axes.linewidth': 0.6,
                     'xtick.color': '#141414', 'ytick.color': '#141414', 'axes.labelcolor': '#141414'})


# ------------------------------------------------------------------------------------------------ A-901 perspectives
def board_perspectives(rd, out):
    B = Board('PERSPECTIVES', 'A-901')
    P = lambda v: os.path.join(rd, f'tt6_{v}.png')
    B.image(P('hero'), (70, 45, 1500, 905));   B.label(70, 958, 'PERSPECTIVE 1 · LAMAN TEMU STEPS UP TO THE HALL', 'MORNING, LOOKING NORTH-WEST FROM THE PLAZA', 560)
    B.image(P('aerial'), (1600, 45, 740, 420)); B.label(1600, 473, 'AERIAL FROM THE SOUTH-EAST', 'THE WAVE ROOF ON THE PLATEAU, JALAN TOK MUDA AWANG NGAH IN FRONT', 520)
    B.image(P('dusk'), (1600, 530, 740, 420));  B.label(1600, 958, 'DUSK FROM THE SOUTH-WEST', 'THE RING LIT FROM INSIDE: A LANTERN FOR THE ESPLANADE', 520)
    for i, (v, t, s) in enumerate([('court', 'THE COURT · RAIN VORTEX', 'GF, LOOKING UP TO THE OCULUS'),
                                   ('bridge', 'L1 RING BRIDGE', 'ACROSS THE COURT VOID TO THE VORTEX'),
                                   ('west', 'VEHICLE ENTRY · WEST LANE', 'AFTERNOON, DROP-OFF AT TENGAH')]):
        x = 70 + i * 765
        B.image(P(v), (x, 1015, 740, 455)); B.label(x, 1478, t, s, 520)
    B.save(out, 'TT6_A-901_PERSPECTIVES')


# ------------------------------------------------------------------------------------------------ A-902 climate
def sun_path_fig(Z, sun_dir):
    fig = plt.figure(figsize=(4.4, 4.4)); ax = fig.add_axes([0.06, 0.06, 0.88, 0.88]); ax.set_aspect('equal'); ax.axis('off')
    st = lambda alt: np.tan(np.radians(90 - np.asarray(alt)) / 2)               # stereographic radius, horizon = 1
    xy = lambda az, alt: (st(alt) * np.sin(np.radians(az)), st(alt) * np.cos(np.radians(az)))
    for a in (0, 15, 30, 45, 60, 75):
        c = plt.Circle((0, 0), st(a), fill=False, lw=0.6 if a == 0 else 0.3, color='#141414' if a == 0 else '#9aa')
        ax.add_patch(c)
        if a: ax.text(0.01, st(a) + 0.01, f'{a}°', fontsize=5, color='#677')
    for az in range(0, 360, 30):
        x, y = xy(az, 0); ax.plot([0, x], [0, y], lw=0.25, color='#bcc')
        lab = {0: 'N', 90: 'E', 180: 'S', 270: 'W'}.get(az, f'{az}°')
        ax.text(x * 1.08, y * 1.08, lab, ha='center', va='center', fontsize=7 if len(lab) == 1 else 5, fontweight='bold' if len(lab) == 1 else 'normal')
    # building roof outline, scaled into the centre
    rz = Z['roof_z']; m = ~np.isnan(rz)
    ax.contourf((Z['roof_x'] - Z['roof_x'].mean()) / 32 * 0.28, (Z['roof_y'] - Z['roof_y'].mean()) / 32 * 0.28, m.astype(float),
                levels=[0.5, 1.5], colors=[TEAL_L_HEX])
    # date arcs
    for (mo, dy), lab, col in [((6, 21), '21 JUN', JUN_COL), ((3, 21), '21 MAR / 23 SEP', TEAL_HEX), ((12, 21), '21 DEC', DEC_COL),
                               ((4, 21), '', '#9aa'), ((5, 21), '', '#9aa'), ((2, 21), '', '#9aa'), ((1, 21), '', '#9aa')]:
        hs = np.arange(6.0, 20.0, 0.1); pts = [sun_dir(mo, dy, h) for h in hs]; pts = [(a, e) for a, e in pts if e > -1]
        x, y = xy(*zip(*pts)); ax.plot(x, y, lw=1.3 if lab else 0.4, color=col)
        if lab:
            i = len(x) // 2; ax.text(x[i], y[i] + 0.035, lab, color=col, fontsize=5.5, ha='center', fontweight='bold')
    # hour lines (analemma-free: hour marks on the three main dates)
    for h in range(8, 19):
        p = [xy(*sun_dir(mo, 21, h)) for mo in (6, 3, 12)]
        p = [q for q, mo in zip(p, (6, 3, 12)) if sun_dir(mo, 21, h)[1] > 0]
        if len(p) > 1:
            ax.plot([q[0] for q in p], [q[1] for q in p], lw=0.35, color='#678', ls='--')
            ax.text(p[-1][0], p[-1][1] - 0.05, f'{h:02d}:00', fontsize=4.5, ha='center', color='#456')
    # qibla
    x, y = xy(292.3, 0); ax.annotate('', xy=(x * 0.98, y * 0.98), xytext=(0, 0), arrowprops=dict(arrowstyle='-|>', lw=0.9, color=QIB_COL))
    ax.text(x * 0.8, y * 0.8 + 0.06, 'KIBLAT 292.3°', fontsize=5.5, color=QIB_COL, ha='center', rotation=-22)
    # monsoons
    for az, lab in [(45, 'NE MONSOON\nNOV - MAR'), (225, 'SW MONSOON\nMAY - SEP')]:
        x, y = xy(az, 0); ax.annotate('', xy=(x * 0.62, y * 0.62), xytext=(x * 1.22, y * 1.22),
                                      arrowprops=dict(arrowstyle='-|>', lw=1.6, color='#3F7A80'))
        ax.text(x * 1.32, y * 1.32, lab, fontsize=5, ha='center', va='center', color='#3F7A80')
    ax.set_xlim(-1.42, 1.42); ax.set_ylim(-1.42, 1.42)
    return fig


def map_fig(x, y, v, cmap, vmin, vmax, unit, outline=None, ring=None, size=(3.2, 3.2), title=None):
    fig = plt.figure(figsize=size); ax = fig.add_axes([0.02, 0.17, 0.96, 0.81]); ax.set_aspect('equal'); ax.axis('off')
    im = ax.pcolormesh(x, y, np.ma.masked_invalid(v), cmap=cmap, vmin=vmin, vmax=vmax, shading='nearest', rasterized=True)
    if outline is not None:
        ox, oy, oz = outline; ax.contour(ox, oy, (~np.isnan(oz)).astype(float), levels=[0.5], colors='#141414', linewidths=0.7)
    if ring is not None:
        cx, cy, radii = ring
        for r in radii: ax.add_patch(plt.Circle((cx, cy), r, fill=False, lw=0.5, ls='--', color='#141414'))
    ax.set_xlim(x.min(), x.max()); ax.set_ylim(y.min(), y.max())
    cax = fig.add_axes([0.18, 0.1, 0.64, 0.022]); cb = fig.colorbar(im, cax=cax, orientation='horizontal')
    cb.ax.tick_params(labelsize=5, length=2, width=0.4); cb.outline.set_linewidth(0.4); cb.set_label(unit, fontsize=5.5, labelpad=1)
    # north arrow
    ax.annotate('N', xy=(0.94, 0.97), xytext=(0.94, 0.86), xycoords='axes fraction', ha='center', fontsize=6, fontweight='bold',
                arrowprops=dict(arrowstyle='-|>', lw=0.8, color='#141414'))
    return fig


def shade_fig(Z):
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.3), sharey=True); fig.subplots_adjust(left=0.08, right=0.99, bottom=0.2, top=0.86, wspace=0.08)
    cols = {'21 JUN': '#C9822B', '21 MAR': TEAL_HEX, '21 DEC': '#24464F'}
    for ax, z in zip(axs, ('COURT', 'ARCADE')):
        for k, c in cols.items():
            a = Z[f'shade_{z}_{k}']; ax.plot(a[:, 0], a[:, 1], color=c, lw=1.4, label=k)
        ax.set_title(f'{z} IN SHADE', fontsize=7, fontweight='bold', loc='left')
        ax.set_xlim(7, 19.5); ax.set_ylim(0, 102); ax.set_xticks(range(8, 20, 2)); ax.set_xticklabels([f'{h:02d}:00' for h in range(8, 20, 2)])
        ax.axvspan(11, 16, color='#F2E6B8', alpha=0.45, lw=0); ax.text(13.5, 4, 'HOT HOURS 11:00-16:00', ha='center', fontsize=5, color='#7a6')
        ax.grid(axis='y', lw=0.3, color='#ccd'); ax.spines[['top', 'right']].set_visible(False); ax.tick_params(labelsize=5.5, length=2)
    axs[0].set_ylabel('% OF FLOOR AREA IN SHADE', fontsize=5.5); axs[1].legend(fontsize=5.5, frameon=False, loc='lower right')
    return fig


def drainage(Z, smooth=5, pond_tol=0.15, oc=3.0):
    """roof run-off by priority-flood (Barnes et al. 2014) on the roof heightfield:
    - a 2.5 m median filter takes the fin ribs and mullions off the surface
    - outlets: the OCULUS zone (r < oc: the open eye of the glass funnel, partly bridged by its ring) and the ROOF EDGE
      (any roof cell next to open air); every other cell is reached by the flood from its lowest spill path, i.e. it
      drains to that outlet
    - cells the flood has to raise by more than pond_tol are dished (they would pond)
    returns label grid (0 none, 1 oculus, 2 edge, 3 ponding), areas m2 (plan), oculus radius m"""
    import heapq
    from scipy.ndimage import generic_filter
    x, y, z0 = Z['roof_x'], Z['roof_y'], Z['roof_z']; d = float(x[1] - x[0]); cx, cy = x.mean(), y.mean()
    ny, nx = z0.shape; XX, YY = np.meshgrid(x, y); RR = np.hypot(XX - cx, YY - cy)
    valid = ~np.isnan(z0)
    from scipy.ndimage import label as cc_label
    holes, _ = cc_label(~valid & (RR < 12.0))                   # the open eye = the gap region that reaches the centre
    ids = set(np.unique(holes[(RR < oc) & ~valid])) - {0}
    eye = (RR < oc) | np.isin(holes, list(ids))
    oc = float(np.sqrt(eye.sum() * d * d / np.pi))              # equivalent radius of the open eye
    z = generic_filter(np.where(valid, z0, np.nan), np.nanmedian, size=smooth, mode='nearest')
    z = np.where(valid, z, np.nan)
    filled = z.copy(); out = np.zeros((ny, nx), int); seen = ~valid | eye; hq = []
    nb = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    for j in range(ny):
        for i in range(nx):
            if seen[j, i]: continue
            lab = 0
            for dj, di in nb:
                jj, ii = j + dj, i + di
                inside = 0 <= jj < ny and 0 <= ii < nx
                if inside and eye[jj, ii]: lab = 1
                elif (not inside or not valid[jj, ii]) and lab != 1: lab = 2
            if lab:
                out[j, i] = lab; seen[j, i] = True; heapq.heappush(hq, (z[j, i], j, i))
    while hq:
        h, j, i = heapq.heappop(hq)
        for dj, di in nb:
            jj, ii = j + dj, i + di
            if 0 <= jj < ny and 0 <= ii < nx and not seen[jj, ii]:
                seen[jj, ii] = True; filled[jj, ii] = max(z[jj, ii], h); out[jj, ii] = out[j, i]
                heapq.heappush(hq, (filled[jj, ii], jj, ii))
    lab = np.where(valid & ~eye, out, 0); lab = np.where(eye & valid, 1, lab)
    lab = np.where(valid & ~eye & (filled - z > pond_tol), 3, lab)
    area = {k: float((lab == k).sum() * d * d) for k in (1, 2, 3)}
    return lab, area, oc


def board_climate(Z, out, sun_dir):
    B = Board('CLIMATE RESPONSE', 'A-902')
    ext = (Z['site_x'], Z['site_y']); outline = (Z['roof_x'], Z['roof_y'], Z['roof_z'])
    ring = (Z['gf_x'].mean(), Z['gf_y'].mean(), (8.8, 13.0, 24.0))
    # ---- row 1: sun path + site sun hours
    B.image(fig_to_im(sun_path_fig(Z, sun_dir)), (70, 40, 600, 600), fit='contain')
    B.label(70, 645, 'SUN PATH · TEMERLOH 3.4°N', 'STEREOGRAPHIC · LOCAL TIME UTC+8 · SOLAR NOON ABOUT 13:10', 430)
    for i, k in enumerate(('21 MAR', '21 JUN', '21 DEC')):
        f = map_fig(*ext, Z[f'sun_site_{k}'], CMAP_SUN, 0, 12, 'HOURS OF DIRECT SUN', outline=outline)
        x = 720 + i * 545; B.image(fig_to_im(f), (x, 40, 525, 600), fit='contain')
        B.label(x, 645, f'SUN HOURS ON THE SITE · {k}', 'TOP SURFACES · 150 X 150 M · 1 M GRID', 420)
    # ---- row 2: GF floor sun hours, shade chart, drainage
    for i, k in enumerate(('21 DEC', '21 JUN')):
        f = map_fig(Z['gf_x'], Z['gf_y'], Z[f'sun_gf_{k}'], CMAP_SUN, 0, 6, 'HOURS OF DIRECT SUN ON THE GF FLOOR', ring=ring, size=(2.8, 3.0))
        x = 70 + i * 400; B.image(fig_to_im(f), (x, 715, 380, 405), fit='contain')
        B.label(x, 1125, f'GF FLOOR SUN · {k}', 'RINGS: COURT R8.8 · ARCADE R13 · COLUMNS R24', 300)
    B.image(fig_to_im(shade_fig(Z)), (880, 715, 900, 330), fit='contain')
    B.label(880, 1125, 'COURT AND ARCADE · % OF FLOOR IN SHADE', 'RAY-CAST TO THE SUN EVERY 15 MIN · GLASS LETS THE SUN THROUGH · NO TREES', 560)
    lab, area, oc = drainage(Z)
    fig = plt.figure(figsize=(3.0, 3.2)); ax = fig.add_axes([0.02, 0.16, 0.96, 0.82]); ax.set_aspect('equal'); ax.axis('off')
    cm = ListedColormap(['#ffffff', TEAL_HEX, '#D9DEDE', '#C9822B'])
    ax.pcolormesh(Z['roof_x'], Z['roof_y'], lab, cmap=cm, vmin=-0.5, vmax=3.5, shading='nearest', rasterized=True)
    ax.contour(Z['roof_x'], Z['roof_y'], np.ma.masked_invalid(Z['roof_z']), levels=np.arange(14, 28, 1.0), colors='#141414', linewidths=0.25)
    cx, cy = Z['roof_x'].mean(), Z['roof_y'].mean(); ax.contourf(Z['roof_x'], Z['roof_y'], (np.isnan(Z['roof_z']) & (np.hypot(*np.meshgrid(Z['roof_x'] - cx, Z['roof_y'] - cy)) < 12)).astype(float), levels=[0.5, 1.5], colors=['#24464F'])
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=TEAL_HEX, label=f'DRAINS TO THE OCULUS   {area[1]:,.0f} M²'), Patch(color='#D9DEDE', label=f'DRAINS TO THE ROOF EDGE   {area[2]:,.0f} M²'),
                       Patch(color='#C9822B', label=f'DISHED (WOULD POND)   {area[3]:,.0f} M²')], loc='upper center', bbox_to_anchor=(0.5, 0.0), fontsize=5.2, frameon=False)
    B.image(fig_to_im(fig), (1830, 715, 510, 405), fit='contain')
    B.label(1830, 1125, 'ROOF RUN-OFF', 'PRIORITY-FLOOD ON THE ROOF SURFACE · 1 M CONTOURS', 380)
    # ---- row 3: sky view, findings, rain table
    f = map_fig(Z['gf_x'][::2], Z['gf_y'][::2], Z['svf_gf'][::2, ::2] * 100, CMAP_SUN, 0, 50, 'SKY VIEW AT DESK HEIGHT (%)', ring=ring, size=(2.8, 3.0))
    B.image(fig_to_im(f), (70, 1185, 330, 330), fit='contain')
    B.label(70, 1515, 'GF SKY VIEW', 'A DAYLIGHT PROXY, NOT A DF SIMULATION', 260)

    def avg(z, k, h0=11, h1=16):
        a = Z[f'shade_{z}_{k}']; m = (a[:, 0] >= h0) & (a[:, 0] <= h1); return a[m, 1].mean()
    A1 = area[1]; Cr = 0.95
    fx = 440; y = 1185
    B.t(fx, y, 'WHAT THE MODEL SHOWS', 10, True); y += 24
    B.d.line([px(fx), px(y), px(1760), px(y)], fill=INK, width=max(1, px(0.7))); y += 10
    items = [
        f'1. THE SUN STAYS HIGH ALL YEAR: NOON ALTITUDE ABOUT {90 - abs(3.45 - 23.44):.0f}° IN JUNE (FROM THE NORTH), ABOUT 90° AT THE EQUINOXES AND {90 - abs(3.45 + 23.44):.0f}° IN DECEMBER (FROM THE SOUTH). THE WAVE ROOF AND THE L1 RING DO MOST OF THE SHADING; LOW SUN COMES IN ONLY BEFORE 09:00 AND AFTER 17:00, FROM THE EAST AND WEST, SO THE FINS MATTER MOST ON THE TIMUR AND TENGAH FACES.',
        f'2. 11:00-16:00, THE HOTTEST HOURS: THE ARCADE IS {avg("ARCADE", "21 MAR"):.0f}% SHADED IN MARCH, {avg("ARCADE", "21 JUN"):.0f}% IN JUNE, {avg("ARCADE", "21 DEC"):.0f}% IN DECEMBER. THE COURT UNDER THE GLASS FUNNEL IS {avg("COURT", "21 MAR"):.0f}% / {avg("COURT", "21 JUN"):.0f}% / {avg("COURT", "21 DEC"):.0f}% SHADED: A PATCH OF SUN MOVES ACROSS THE COURT AND THE POOL AROUND NOON.',
        f'3. {A1:,.0f} M² OF ROOF (THE FUNNEL AND THE INNER TIER) FALLS TO THE OCULUS: A 50 MM STORM POURS ABOUT {A1 * 0.05 * Cr:,.0f} M³ INTO THE COURT POOL. THE OTHER {area[2]:,.0f} M² SHEDS TO THE EDGE: GUTTERS AND DOWNPIPES TO A RAINWATER HARVESTING TANK.',
        (f'4. {area[3]:,.0f} M² OF ROOF IS DISHED IN THE MODEL (WATER WOULD SIT THERE): GIVE IT A FALL OF AT LEAST 1:50 OR A SUMP AND OUTLET.' if area[3] >= 1 else
         '4. NO PART OF THE ROOF IS DISHED: EVERY SURFACE FALLS TO THE OCULUS OR TO THE EDGE. KEEP THE GLASS FUNNEL AT 1:50 MINIMUM WHERE IT FLATTENS ON THE NORTH (LOW-WAVE) SIDE.'),
        '5. THE NE MONSOON (NOV - MAR) DRIVES RAIN INTO THE TIMUR AND UTARA FACES; THE SW MONSOON (MAY - SEP) BRINGS AFTERNOON STORMS FROM THE TENGAH AND SELATAN SIDE.',
    ]
    for it in items: y = B.para(fx, y, it, 8.0, 1320, lh=1.4) + 9
    # rain table
    rx = 1830; y = 1185
    B.t(rx, y, 'RAIN VORTEX · WATER IN', 10, True); y += 24
    B.d.line([px(rx), px(y), px(2340), px(y)], fill=INK, width=max(1, px(0.7))); y += 12
    q100 = Cr * 100 * A1 / 3.6e6 * 1000
    rows = [(f'{mm} MM STORM', f'{A1 * mm / 1000 * Cr:,.0f} M³') for mm in (25, 50, 100)] + \
           [('PEAK FLOW AT 100 MM/H', f'{q100:,.0f} L/S'), ('A YEAR (2,000 MM ASSUMED)', f'{A1 * 2.0 * Cr:,.0f} M³'),
            ('CATCHMENT TO THE OCULUS', f'{A1:,.0f} M²'), ('OCULUS (EQUIVALENT RADIUS)', f'{oc:.1f} M')]
    for a, b in rows:
        B.t(rx, y, a, 7.0); B.t(2340, y, b, 7.0, True, anchor='ra'); y += 19
    y += 8
    B.para(rx, y, 'RUN-OFF COEFFICIENT 0.95. STORM DEPTHS ARE ROUND NUMBERS: CHECK THEM AGAINST THE MSMA 2ND ED. IDF CURVES FOR TEMERLOH BEFORE SIZING THE POOL OVERFLOW AND THE TANK.', 5.8, 505)
    B.save(out, 'TT6_A-902_CLIMATE')


if __name__ == '__main__':
    rd, npz, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    which = sys.argv[4:] or ['901', '902']
    if '901' in which: board_perspectives(rd, out)
    if '902' in which:
        import importlib.util, types
        # sun_dir without bpy: load the function source from render_u.py
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'render_u.py')).read()
        ns = {'math': math, 'np': np, 'LAT': 3.448, 'LON': 102.418}
        i0 = src.index('def sun_dir'); i1 = src.index('\ndef world')
        exec(src[i0:i1], ns)
        board_climate(dict(np.load(npz)), out, ns['sun_dir'])

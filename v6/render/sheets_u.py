"""The v6 presentation set in the user's own sheet style (A1 landscape, their title block, all caps), monotone teal with
dot screens (style.py) over black linework:

    python3 v6/render/sheets_u.py <render_dir> <climate.npz> <out_dir> [900 901 902 903]

  A-900 CONCEPT            peninsula map -> Temerloh, form steps (renders), exploded axo, rain-vortex section
  A-901 PERSPECTIVES       the Cycles views of the user's SketchUp model, screened
  A-902 SITE ANALYSIS      halftone site plan render + topography, sun/wind, access, noise, views, site section
  A-903 CLIMATE RESPONSE   section with low sun / rain / air, sun path, sun hours, shade, roof run-off, sky view
render_dir = render_u.py output (tt6_<view>.png + tt6_<view>_lines.png); climate.npz = climate_u.py output.
"""
import os, sys, math, io
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import style, figs_u as FG
import boards_u as BU
from boards_u import Board, F, px, INK, fig_to_im
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, ListedColormap

PALE, MID, TEAL, DEEP = '#C0DEDE', '#9CC0C6', '#72AEB4', '#3F7A80'
TEAL_RGB = (0x3F, 0x7A, 0x80)
CM_TEAL = LinearSegmentedColormap.from_list('teal', ['#FFFFFF', PALE, MID, TEAL, DEEP, '#1E3F44'])
CM_SUNH = LinearSegmentedColormap.from_list('sunh', [TEAL, MID, PALE, '#EEF6F6', '#FFFFFF'])          # hours of sun: shade = teal like the user's drawn shadows, full sun = paper
CMODEL = np.array([274.40, 311.48])          # building centre in the render model
RD = None


# ------------------------------------------------------------------------------------------------ images
def ht(v, cell=5, lines=True, crop=None):
    """screened render (cached next to the render)"""
    p = os.path.join(RD, f'ht_{v}.png')
    if not os.path.exists(p) or os.path.getmtime(p) < os.path.getmtime(os.path.join(RD, f'tt6_{v}.png')):
        c = Image.open(os.path.join(RD, f'tt6_{v}.png')); lp = os.path.join(RD, f'tt6_{v}_lines.png')
        l = Image.open(lp) if lines and os.path.exists(lp) else None
        kw = dict(glow=1.0, gamma=1.5) if v == 'dusk' else {}           # dusk: warm lit glass, darker teal night
        style.halftone(c, l, cell, despeckle=2500 if v in ('hero', 'south', 'west', 'aerial') else 0, **kw).save(p)
    im = Image.open(p)
    return im.crop(crop) if crop else im


def overlay(img, draw, xlim, ylim, dpi=200):
    """draw ink (matplotlib, data units) on top of an image whose edges are xlim/ylim"""
    w, h = img.size; fig = plt.figure(figsize=(w / dpi, h / dpi)); ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(*xlim); ax.set_ylim(*ylim); ax.axis('off'); draw(ax)
    b = io.BytesIO(); fig.savefig(b, dpi=dpi, transparent=True); plt.close(fig); b.seek(0)
    lay = Image.open(b).convert('RGBA').resize(img.size, Image.LANCZOS)
    out = img.convert('RGBA'); out.alpha_composite(lay); return out.convert('RGB')


def ortho_px(P, eye_off, tgt_off, scale, W, H):
    """pixel of model point P (offset from C, z absolute) in an ORTHO render of render_u"""
    eye = np.array([0, 0, 0.0]) + np.array(eye_off, float); tgt = np.array(tgt_off, float)
    f = tgt - eye; f /= np.linalg.norm(f); r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); u = np.cross(r, f)
    d = np.array(P, float) - eye; s = scale / max(W, H)
    return W / 2 + d @ r / s, H / 2 - d @ u / s


# ------------------------------------------------------------------------------------------------ text blocks
def heading(B, x, y, w, s, size=10):
    B.t(x, y, s, size, True); y += size * 2.3
    B.d.line([px(x), px(y), px(x + w), px(y)], fill=INK, width=max(1, px(0.7))); return y + 10


def step_no(B, x, y, n, r=15):
    B.d.ellipse([px(x), px(y), px(x + 2 * r), px(y + 2 * r)], fill=TEAL_RGB)
    B.t(x + r, y + r + 0.5, f'{n:02d}', 9, True, fill=(255, 255, 255), anchor='mm')


def leader(B, p, q, text, sub='', side='r', size=7.2):
    """dot at p (pt), elbow to q, caps text after q"""
    lw = max(1, px(0.6)); B.d.ellipse([px(p[0] - 2.4), px(p[1] - 2.4), px(p[0] + 2.4), px(p[1] + 2.4)], fill=INK)
    B.d.line([px(p[0]), px(p[1]), px(q[0]), px(q[1])], fill=INK, width=lw)
    e = q[0] + (40 if side == 'r' else -40); B.d.line([px(q[0]), px(q[1]), px(e), px(q[1])], fill=INK, width=lw)
    a = 'la' if side == 'r' else 'ra'; tx = e + (6 if side == 'r' else -6)
    B.t(tx, q[1] - size * 0.75, text, size, True, anchor=a)
    if sub: B.t(tx, q[1] + size * 0.75, sub, size * 0.78, anchor=a)


# ------------------------------------------------------------------------------------------------ A-900 CONCEPT
EXPL_CAM = ((150, -150, 140), (0, 0, 22), 92)


def board_concept(out):
    B = Board('CONCEPT · SIMPUL RASA', 'A-900')
    # -- left: the peninsula
    m = FG.peninsula_map(9.0)
    B.image(m, (70, 40, 860, 652), fit='contain')
    B.label(70, 700, 'SIMPUL RASA SEMENANJUNG', 'ELEVEN STATES, ONE TABLE: EVERY FLAVOUR OF THE PENINSULA IS DRAWN TO TEMERLOH', 520)
    y = heading(B, 70, 760, 860, 'THE IDEA')
    for s in ['TEMERLOH IS WHERE SUNGAI SEMANTAN MEETS SUNGAI PAHANG, IN THE MIDDLE OF THE PENINSULA. TITIK TEMU TAKES THAT MEETING POINT LITERALLY: ONE ROUND ROOM WITH ONE CENTRE, WHERE THE FOOD OF EVERY STATE IS SERVED UNDER THE SAME ROOF.',
              'THE PLAN IS A KNOT (SIMPUL): FOUR GATES TIE THE PATHS OF THE SITE TO A RING OF STALLS AND SHOPS, THE RING TIES TO THE COURT, AND THE COURT TIES TO THE SKY THROUGH THE OCULUS. RAIN, PEOPLE AND LIGHT ALL MEET IN THE MIDDLE.',
              'PAHANG IS THE HOST (THE COURT, THE ARCADE, THE GATES, THE BRIDGE); THE OTHER STATES ARE GUESTS IN THE SHOPS AND STALLS, EACH WITH ITS OWN SCREEN, COLOUR AND SIGNATURE DISH.']:
        y = B.para(70, y, s, 8.6, 860, lh=1.45) + 9
    y += 6; y = heading(B, 70, y, 860, 'THREE MOVES')
    for n, (t, s) in enumerate([('ONE CENTRE', 'THE BUILDING SITS ON THE PLATEAU, ITS AXIS ON THE KIBLAT (292.3°). THE CENTRE IS THE COURT AND THE RAIN VORTEX.'),
                                ('OPEN RING', 'TWELVE RADIAL FRAMES, TWO COLUMNS EACH, 15 M SPAN: THE GROUND FLOOR STAYS OPEN, THE ARCADE AND THE GATES ARE PUBLIC ALL DAY.'),
                                ('WAVE ROOF', 'THE ROOF RISES OVER THE GATES AND DIPS BETWEEN THEM; THE INNER TIER FOLDS DOWN INTO A GLASS FUNNEL THAT POURS THE RAIN INTO THE COURT POOL.')], 1):
        step_no(B, 70, y - 2, n, 12); B.t(104, y + 2, t, 9.0, True); y = B.para(104, y + 20, s, 8.0, 826, lh=1.4) + 12
    # -- top right: form steps
    X0 = 975; W = 1365; w = (W - 3 * 20) / 4
    B.t(X0, 46, 'FORM · FOUR STEPS FROM THE SAME MODEL', 10, True)
    B.d.line([px(X0), px(70), px(X0 + W), px(70)], fill=INK, width=max(1, px(0.7)))
    STEPS = [('TITIK', 'THE POINT: A PLATEAU ABOVE THE MAIN ROAD, ONE CENTRE ON THE KIBLAT AXIS'),
             ('GELUNG', 'THE RING: STALLS AND SHOPS ROUND A COURT, FOUR GATES LEFT OPEN'),
             ('JAMBATAN', 'THE BRIDGE: L1 RING WALK WITH VOIDS TO THE COURT AND THE ARCADE'),
             ('GELOMBANG', 'THE WAVE: ROOF HIGH OVER THE GATES, FUNNEL TO THE RAIN VORTEX')]
    for i, (t, s) in enumerate(STEPS):
        x = X0 + i * (w + 20)
        try: im = ht(f'step{i + 1}', 4, crop=None)
        except FileNotFoundError: im = Image.new('RGB', (800, 600), 'white')
        if i == 0 and im.width > 800:      # TITIK: the centre, the ring to come and the kiblat axis on the bare plateau
            im = im.copy(); d = ImageDraw.Draw(im); Wp, Hp = im.size; cam = ((150, -150, 140), (0, 0, 12), 84)
            pt = lambda r, b, z=6.4: ortho_px((r * math.sin(math.radians(b)), r * math.cos(math.radians(b)), z), *cam, Wp, Hp)
            lw = max(2, Wp // 400)
            for R_, dash in ((24.0, True), (9.0, False)):
                ps = [pt(R_, b) for b in range(0, 361, 3)]
                for j in range(len(ps) - 1):
                    if not dash or j % 2 == 0: d.line([ps[j], ps[j + 1]], fill=(20, 20, 20), width=lw)
            q0, q1 = pt(0, 0), pt(40, 292.3); d.line([pt(40, 112.3), q1], fill=TEAL_RGB, width=lw * 2)
            cx, cy = q0; rr = Wp / 90; d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(20, 20, 20))
            from boards_u import F as _F
            d.text((q1[0] + 8, q1[1] - 30), 'KIBLAT 292.3°', font=ImageFont.truetype('/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf', Wp // 45), fill=TEAL_RGB)
        B.image(im, (x, 82, w, w * 0.75), fit='cover')
        step_no(B, x, 82 + w * 0.75 + 10, i + 1, 13); B.t(x + 34, 82 + w * 0.75 + 14, t, 9, True)
        B.para(x + 34, 82 + w * 0.75 + 32, s, 7.6, w - 36, lh=1.38)
    # -- middle right: exploded axo with leaders
    try:
        ex = ht('expl', 4)
        bx, by, bw = 975, 430, 960
        B.image(ex, (bx, by, bw, bw), fit='cover')
        Wp, Hp = ex.size
        def at(r, brg, z):
            P = (r * math.sin(math.radians(brg)), r * math.cos(math.radians(brg)), z)
            u, v = ortho_px(P, *EXPL_CAM, Wp, Hp); return bx + u / Wp * bw, by + v / Hp * bw
        lx = 1975
        for (r, b, z, t, s, ty) in [(4, 0, 26.4 + 30, 'OCULUS + GLASS FUNNEL', 'RAIN FALLS THROUGH THE EYE TO THE POOL', 480),
                                    (26, 40, 21 + 30, 'WAVE ROOF · THREE TIERS', 'HIGH OVER THE GATES, LOW BETWEEN · +26.400 RIM', 600),
                                    (10.2, 20, 12 + 14.3, 'L1 RING BRIDGE R8.8-11.6', 'VOIDS BOTH SIDES · SURAU ON THE KIBLAT SIDE', 760),
                                    (24.4, 70, 12 + 14 + 3, 'VERTICAL FINS', 'OPEN AT THE GATES, CLOSE ON EAST + WEST', 890),
                                    (18, 75, 7.5, 'GF RING · STALLS + SHOPS', 'ARCADE R9-13 · 12 FRAMES @ 30° · 24 COLUMNS', 1060),
                                    (3, 30, 6.6, 'COURT + RAIN-VORTEX POOL', 'THE MEETING POINT: TITIK TEMU', 1190),
                                    (34, 150, 4.0, 'LAMAN TEMU STEPS', 'FROM THE MAIN ROAD UP TO THE PLATEAU', 1320)]:
            p = at(r, b, z); leader(B, p, (lx, ty), t, s, 'r', 7.0)
        B.label(975, 1400, 'EXPLODED AXONOMETRIC', 'THE USER\'S SKETCHUP MODEL · L1 LIFTED 14 M, ROOF 30 M · NTS', 520)
    except FileNotFoundError:
        pass
    # -- bottom right: rain vortex section crop
    try:
        sec = ht('section', 4); Ws, Hs = sec.size
        # section frame: 96 m wide, z 13 +- 24; keep z -1 .. 30
        z_top, z_bot = 30.0, -1.0; y0 = int((37 - z_top) / 48 * Hs); y1 = int((37 - z_bot) / 48 * Hs)
        sec = sec.crop((int(Ws * 0.08), y0, int(Ws * 0.92), y1))
        def dr(ax):
            for (x0, z0, x1, z1) in [(-1.5, 30, -0.6, 14), (0.4, 30, 1.2, 14), (1.8, 29, 2.4, 14)]:
                ax.annotate('', xy=(x1, z1), xytext=(x0, z0), arrowprops=dict(arrowstyle='-|>', lw=1.0, color='#141414', ls=(0, (3, 2))))
            ax.text(3.0, 28.2, 'RAIN THROUGH THE OCULUS', fontsize=5.5, fontweight='bold')
            ax.text(3.0, 8.0, 'COURT POOL', fontsize=5.5, fontweight='bold', bbox=dict(fc='white', ec='none', pad=1))
            for x, lab in ((-24, 'ARCADE'), (24, 'ARCADE')):
                ax.text(x, 7.6, lab, fontsize=5, fontweight='bold', ha='center', bbox=dict(fc='white', ec='none', pad=1))
            ax.text(-10.2, 13.6, 'L1 BRIDGE', fontsize=5, fontweight='bold', ha='center', bbox=dict(fc='white', ec='none', pad=1))
        half = 96 * 0.84 / 2
        sec = overlay(sec, dr, (-half, half), (z_bot, z_top))
        sh = 860 * sec.height / sec.width; sy = 1500 - sh
        B.image(sec, (70, sy, 860, sh), fit='contain')
        B.label(70, sy + sh + 4, 'SECTION THROUGH THE RAIN VORTEX', 'E-W THROUGH THE CENTRE, LOOKING NORTH · NTS', 520)
    except FileNotFoundError:
        pass
    B.save(out, 'TT6_A-900_CONCEPT')


# ------------------------------------------------------------------------------------------------ A-901 PERSPECTIVES
def board_perspectives(out):
    B = Board('PERSPECTIVES', 'A-901')
    B.image(ht('hero'), (70, 40, 1500, 938)); B.label(70, 986, 'LAMAN TEMU · THE STEPS UP TO THE HALL', 'MORNING, LOOKING NORTH-WEST FROM THE PLAZA ON JALAN TOK MUDA AWANG NGAH', 620)
    B.image(ht('aerial'), (1600, 40, 740, 463)); B.label(1600, 511, 'AERIAL FROM THE SOUTH-EAST', 'THE WAVE ROOF ON THE PLATEAU AMONG THE RAIN TREES', 520)
    B.image(ht('dusk'), (1600, 576, 740, 402)); B.label(1600, 986, 'DUSK FROM THE SOUTH-WEST', 'THE RING LIT FROM INSIDE: A WARM LANTERN ON THE PLATEAU', 520)
    cw = (2270 - 3 * 25) / 4
    for i, (v, t, s_) in enumerate([('court', 'THE COURT · RAIN VORTEX', 'GF, LOOKING UP TO THE OCULUS'),
                                    ('bridge', 'L1 RING BRIDGE', 'ACROSS THE COURT VOID TO THE VORTEX'),
                                    ('south', 'SELATAN GATE', 'THE STAIR AND THE HALL FACADE FROM THE MAIN ROAD'),
                                    ('west', 'TENGAH GATE · WEST LANE', 'AFTERNOON, DROP-OFF AND PARKING')]):
        x = 70 + i * (cw + 25)
        B.image(ht(v), (x, 1050, cw, 432)); B.label(x, 1490, t, s_, cw - 40)
    B.save(out, 'TT6_A-901_PERSPECTIVES')


# ------------------------------------------------------------------------------------------------ A-902 SITE ANALYSIS
def board_site(out):
    B = Board('SITE ANALYSIS', 'A-902', 'AS SHOWN')
    s6 = FG.site_mod()
    # -- site plan render (ortho top, 150 m square on C) with names
    try:
        pl = ht('plan', 4); half = 75.0
        def dr(ax):
            c = FG.C
            ax.add_patch(plt.Polygon(np.asarray(s6.SITE.exterior.coords) - c, closed=True, fc='none', ec='#141414', lw=1.6, ls=(0, (8, 2, 1.5, 2))))
            kw = dict(fontsize=7, fontweight='bold', ha='center', va='center', bbox=dict(fc='white', ec='none', pad=1.5))
            ax.text(0, -62, 'JALAN TOK MUDA AWANG NGAH (MAIN ROAD)', rotation=-7, **kw)
            ax.text(63, 5, 'JALAN IBRAHIM', rotation=-83, **kw)
            ax.text(-64, -6, 'WEST LANE', rotation=90, **kw)
            ax.text(-5, 40, 'NORTH LANE', **kw)
            ax.text(-55, 55, 'HILL + MATURE TREES', **kw)
            ax.text(48, 62, 'NEIGHBOURS', **kw)
            for k, (gk, b) in enumerate(FG.GATES.items()):
                a = math.radians(b); ax.text(31 * math.sin(a), 31 * math.cos(a), gk, fontsize=6.5, fontweight='bold', ha='center', va='center', bbox=dict(fc='white', ec='none', pad=1))
            ax.annotate('N', xy=(66, 70), xytext=(66, 58), ha='center', fontsize=9, fontweight='bold', arrowprops=dict(arrowstyle='-|>', lw=1.2, color='#141414'))
        pl = overlay(pl, dr, (-half, half), (-half, half))
        B.image(pl, (70, 40, 900, 900), fit='contain')
        B.label(70, 948, 'SITE · LOT 10150, 5,370 M²', 'TOP VIEW OF THE MODEL ON THE USER\'S SITE_C · 21 DEC 10:00 SHADOWS · 150 X 150 M', 560)
    except FileNotFoundError:
        pass
    # -- five diagrams + data
    X0 = 1010; w = 425; gap = 32; h = w * (FG.YL[1] - FG.YL[0]) / (FG.XL[1] - FG.XL[0])
    D = [('topo', 'TOPOGRAPHY', 'A PLATEAU +6.4 TO +7.0 ABOVE THE ROAD; THE HILL RISES WEST, THE GROUND FALLS EAST TO THE RIVER', FG.topo_fig),
         ('sun', 'SUN + WIND', 'HIGH SUN ALL YEAR: NORTH IN JUNE, SOUTH IN DECEMBER; NE AND SW MONSOONS', lambda: FG.analysis_fig('sun')),
         ('access', 'ACCESS + GATES', 'PEOPLE FROM THE MAIN ROAD AND THE ESPLANADE, CARS FROM THE WEST LANE, SERVICE NORTH', lambda: FG.analysis_fig('access')),
         ('noise', 'NOISE', 'TWO TRAFFIC EDGES; THE STEPPED PLAZA AND THE RING KEEP THE COURT QUIET', lambda: FG.analysis_fig('noise')),
         ('views', 'VIEWS + GREEN', 'OPEN TO THE RIVER AND THE ESPLANADE; THE TREES ON THE SLOPES STAY', lambda: FG.analysis_fig('views'))]
    for i, (k, t, s, fn) in enumerate(D):
        col, row = i % 3, i // 3; x = X0 + col * (w + gap); y = 40 + row * (h + 110)
        B.image(fn(), (x, y, w, h), fit='contain')
        step_no(B, x, y + h + 8, i + 1, 12); B.t(x + 30, y + h + 12, t, 8.5, True)
        B.para(x + 30, y + h + 30, s, 6.0, w - 32, lh=1.35)
    # data block in the 6th slot
    x = X0 + 2 * (w + gap); y = 40 + (h + 110) + 4
    y = heading(B, x, y, w, 'SITE DATA', 9)
    rows = [('LOCATION', 'SITE C, JALAN TOK MUDA AWANG NGAH, TEMERLOH'), ('LOT / AREA', 'LOT 10150 · 5,370 M²'),
            ('LATITUDE', '3.45° N · 102.42° E · UTC+8'), ('ROAD LEVEL', '+0.1 TO +1.0 (MAIN ROAD)'),
            ('PLATEAU', '+6.4 TO +7.0 · GF +6.400'), ('L1 / RIM', '+12.000 / +26.400'),
            ('CLIMATE', 'HOT-HUMID, ~2,000 MM RAIN A YEAR'), ('KIBLAT', '292.3°')]
    for a, b in rows:
        B.t(x, y, a, 6.2, True); B.t(x + 105, y, b, 6.2); y += 17
    # -- site section across the whole sheet
    try:
        sec = ht('section', 4)                       # screened render; its white = paper -> transparent
        a = np.asarray(sec.convert('RGB')).copy(); alpha = np.where(a.min(axis=2) > 250, 0, 255).astype(np.uint8)
        sec = Image.fromarray(np.dstack([a, alpha]), 'RGBA')
        f = FG.site_section(sec, width_in=14.0)
    except FileNotFoundError:
        f = FG.site_section(None, width_in=14.0)
    fh = 2270 * f.height / f.width; fy = 1035
    B.image(f, (70, fy, 2270, fh), fit='contain')
    B.label(70, fy + fh + 8, 'SITE SECTION W-E THROUGH THE CENTRE', 'WEST LANE · PLATEAU · JALAN IBRAHIM · TOWARDS SUNGAI PAHANG · TERRAIN FROM THE SITE_C CONTOURS · 1:1 VERTICAL', 700)
    # -- what the site asks for -> what the design does
    y0 = fy + fh + 56; cw = (2270 - 3 * 40) / 4
    for i, (t, s_) in enumerate([
            ('PLATEAU', 'THE BUILDING SITS ON THE EXISTING PLATEAU (+6.4) SO THE CUT IS SMALL; LAMAN TEMU STEPS TAKE UP THE 6 M TO THE MAIN ROAD AND BECOME SEATING.'),
            ('SUN + RAIN', 'THE SUN IS HIGH ALL YEAR: A DEEP ROOF, NOT WALLS, DOES THE SHADING. HEAVY TROPICAL RAIN IS COLLECTED, NOT HIDDEN: IT FALLS THROUGH THE OCULUS INTO THE COURT POOL.'),
            ('ACCESS', 'FOUR GATES ANSWER FOUR APPROACHES: SELATAN TO THE MAIN ROAD, TIMUR TO THE ESPLANADE, TENGAH TO THE DROP-OFF, UTARA TO THE SERVICE LANE AND THE HILL.'),
            ('QUIET + VIEW', 'THE STEPPED PLAZA AND THE RING STAND BETWEEN THE TRAFFIC AND THE COURT, SO THE COURT IN THE MIDDLE IS THE QUIETEST PLACE ON THE SITE; THE TIMUR SIDE OPENS TO THE RIVER.')]):
        x = 70 + i * (cw + 40); step_no(B, x, y0 - 4, i + 1, 12); B.t(x + 32, y0, t, 9, True)
        B.para(x + 32, y0 + 22, s_, 8.6, cw - 34, lh=1.42)
    B.save(out, 'TT6_A-902_SITE_ANALYSIS')


# ------------------------------------------------------------------------------------------------ A-903 CLIMATE
def board_climate(Z, out):
    BU.CMAP_SUN = CM_TEAL; BU.TEAL_HEX = DEEP; BU.TEAL_L_HEX = PALE; BU.JUN_COL = TEAL; BU.QIB_COL = '#141414'; BU.DEC_COL = '#1E3F44'
    B = Board('CLIMATE RESPONSE', 'A-903', 'AS SHOWN')
    sun = FG.sun_dir
    # -- section with low sun, rain and air (E-W cut, looking north: x = east)
    try:
        sec = ht('section', 4); Ws, Hs = sec.size
        def prof(mo, h):    # sun profile angle in the E-W plane
            az, el = sun(mo, 21, h); return math.degrees(math.atan2(math.tan(math.radians(el)), abs(math.sin(math.radians(az))))), az
        pm, am = prof(3, 9.0); pe, ae = prof(3, 17.0)
        def dr(ax):
            ink = '#141414'
            for ang, side, lab in ((pm, 1, f'21 MAR 09:00 · {pm:.0f}°'), (pe, -1, f'21 MAR 17:00 · {pe:.0f}°')):
                for dz in (0, 4, 8):
                    x1 = side * 26.5; z1 = 14 + dz; L = 22
                    x0 = x1 + side * L * math.cos(math.radians(ang)); z0 = z1 + L * math.sin(math.radians(ang))
                    ax.annotate('', xy=(x1, z1), xytext=(x0, z0), arrowprops=dict(arrowstyle='-|>', lw=1.1, color=DEEP))
                ax.text(side * 40, 33.0, 'LOW ' + ('EAST' if side > 0 else 'WEST') + ' SUN\n' + lab + '\nCUT BY THE FINS', fontsize=6, fontweight='bold', ha='center', color=DEEP)
            for x0 in (-1.6, 0.0, 1.6):
                ax.annotate('', xy=(x0 * 0.6, 9.5), xytext=(x0, 33), arrowprops=dict(arrowstyle='-|>', lw=1.0, color=ink, ls=(0, (3, 2))))
            ax.text(2.6, 32, 'RAIN TO THE\nCOURT POOL', fontsize=6.2, fontweight='bold')
            for x0 in (-6.5, 6.5):     # warm air up the funnel and out at the clerestories
                ax.annotate('', xy=(x0 * 0.4, 30), xytext=(x0, 10.5), arrowprops=dict(arrowstyle='-|>', lw=1.3, color=TEAL, connectionstyle='arc3,rad=0.25' if x0 < 0 else 'arc3,rad=-0.25'))
            ax.text(-15.5, 21.5, 'STACK: WARM AIR\nOUT AT THE EYE', fontsize=6.2, fontweight='bold', color=DEEP, ha='center', bbox=dict(fc='white', ec='none', pad=1))
            for side in (-1, 1):       # cross ventilation through the open GF ring
                ax.annotate('', xy=(side * 12, 8.2), xytext=(side * 44, 8.2), arrowprops=dict(arrowstyle='-|>', lw=1.6, color=TEAL))
            ax.text(-36, 9.6, 'BREEZE THROUGH\nTHE OPEN ARCADE', fontsize=6, fontweight='bold', color=DEEP, ha='center')
        sec2 = overlay(sec, dr, (-48, 48), (13 - 24, 13 + 24))
        z_top, z_bot = 36.0, 2.0; y0 = int((37 - z_top) / 48 * Hs); y1 = int((37 - z_bot) / 48 * Hs)
        sec2 = sec2.crop((0, y0 * sec2.height // Hs, sec2.width, y1 * sec2.height // Hs))
        B.image(sec2, (70, 40, 1420, 1420 * sec2.height / sec2.width), fit='contain')
        sh = 1420 * sec2.height / sec2.width
        B.label(70, 40 + sh + 6, 'CLIMATE SECTION · E-W THROUGH THE RAIN VORTEX', 'LOW SUN ONLY FROM THE EAST AND WEST · RAIN IN AT THE EYE · AIR UP THE FUNNEL · NTS', 680)
    except FileNotFoundError:
        sh = 500
    # -- sun path (top right)
    B.image(fig_to_im(BU.sun_path_fig(Z, sun)), (1530, 40, 520, 520), fit='contain')
    B.label(1530, 560, 'SUN PATH · 3.4°N', 'STEREOGRAPHIC · SOLAR NOON ABOUT 13:10', 300)
    # findings column at far right
    def avg(z, k, h0=11, h1=16):
        a = Z[f'shade_{z}_{k}']; m = (a[:, 0] >= h0) & (a[:, 0] <= h1); return a[m, 1].mean()
    lab, area, oc = BU.drainage(Z); A1 = area[1]; Cr = 0.95
    x = 2075; y = heading(B, x, 46, 265, 'RAIN VORTEX', 9)
    rows = [(f'{mm} MM STORM', f'{A1 * mm / 1000 * Cr:,.0f} M³') for mm in (25, 50, 100)] + \
           [('PEAK AT 100 MM/H', f'{Cr * 100 * A1 / 3.6e6 * 1000:,.0f} L/S'), ('A YEAR (2,000 MM)', f'{A1 * 2.0 * Cr:,.0f} M³'),
            ('TO THE OCULUS', f'{A1:,.0f} M²'), ('TO THE EDGE', f'{area[2]:,.0f} M²'), ('OCULUS (EQ. R)', f'{oc:.1f} M')]
    for a, b in rows:
        B.t(x, y, a, 6.4); B.t(2340, y, b, 6.6, True, anchor='ra'); y += 17
    y = B.para(x, y + 6, 'RUN-OFF 0.95. ROUND STORM DEPTHS: CHECK THE MSMA 2ND ED. IDF CURVES FOR TEMERLOH BEFORE SIZING THE OVERFLOW AND THE TANK.', 5.4, 265, lh=1.35)
    # -- row 2: site sun hours (3) + GF sun (2)
    y2 = 640; hh = 400                         # row 2: five plan maps, all the same height
    ext = (Z['site_x'], Z['site_y']); outline = (Z['roof_x'], Z['roof_y'], Z['roof_z'])
    ring = (Z['gf_x'].mean(), Z['gf_y'].mean(), (8.8, 13.0, 24.0))
    xs_ = [70, 530, 990, 1450, 1900]; ww = 440
    for i, k in enumerate(('21 MAR', '21 JUN', '21 DEC')):
        f = BU.map_fig(*ext, Z[f'sun_site_{k}'], CM_SUNH, 0, 12, 'HOURS OF DIRECT SUN', outline=outline)
        x = xs_[i]; B.image(fig_to_im(f), (x, y2, ww, hh), fit='contain'); B.label(x, y2 + hh + 6, f'SITE SUN HOURS · {k}', '1 M GRID · TOP SURFACES · 150 M SQUARE', 300)
    for i, k in enumerate(('21 DEC', '21 JUN')):
        gx, gy = np.meshgrid(Z['gf_x'], Z['gf_y']); vv = np.where(np.hypot(gx - gx.mean(), gy - gy.mean()) <= 25.0, Z[f'sun_gf_{k}'], np.nan)
        f = BU.map_fig(Z['gf_x'], Z['gf_y'], vv, CM_SUNH, 0, 6, 'HOURS OF SUN ON THE GF FLOOR', ring=ring, size=(3.2, 3.2))
        x = xs_[3 + i]; B.image(fig_to_im(f), (x, y2, ww - 20, hh), fit='contain'); B.label(x, y2 + hh + 6, f'GF FLOOR SUN · {k}', 'COURT R8.8 · ARCADE R13 · R24', 260)
    fig = plt.figure(figsize=(3.2, 3.2)); ax = fig.add_axes([0.02, 0.17, 0.96, 0.81]); ax.set_aspect('equal'); ax.axis('off')
    ax.pcolormesh(Z['roof_x'], Z['roof_y'], lab, cmap=ListedColormap(['#ffffff', TEAL, PALE, '#141414']), vmin=-0.5, vmax=3.5, shading='nearest', rasterized=True)
    ax.contour(Z['roof_x'], Z['roof_y'], np.ma.masked_invalid(Z['roof_z']), levels=np.arange(14, 28, 1.0), colors='#141414', linewidths=0.25)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=TEAL, label=f'TO THE OCULUS  {A1:,.0f} M²'), Patch(color=PALE, label=f'TO THE EDGE  {area[2]:,.0f} M²')],
              loc='upper center', bbox_to_anchor=(0.5, 0.0), fontsize=5.4, frameon=False, ncol=1)
    B.image(fig_to_im(fig), (2075, 250, 265, 290), fit='contain')
    B.label(2075, 548, 'ROOF RUN-OFF', 'PRIORITY-FLOOD · 1 M CONTOURS', 180)
    yb = y2 + hh + 80
    # -- bottom row: shade chart, sky view, findings
    yb = y2 + hh + 60
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.3), sharey=True); fig.subplots_adjust(left=0.08, right=0.99, bottom=0.2, top=0.86, wspace=0.08)
    for ax, z in zip(axs, ('COURT', 'ARCADE')):
        for k, c, ls in (('21 JUN', TEAL, '-'), ('21 MAR', DEEP, (0, (4, 2))), ('21 DEC', '#141414', '-')):
            a = Z[f'shade_{z}_{k}']; ax.plot(a[:, 0], a[:, 1], color=c, lw=1.4, ls=ls, label=k)
        ax.set_title(f'{z} IN SHADE', fontsize=7, fontweight='bold', loc='left')
        ax.set_xlim(7, 19.5); ax.set_ylim(0, 102); ax.set_xticks(range(8, 20, 2)); ax.set_xticklabels([f'{h:02d}:00' for h in range(8, 20, 2)])
        ax.axvspan(11, 16, color=PALE, alpha=0.5, lw=0); ax.text(13.5, 4, 'HOT HOURS 11:00-16:00', ha='center', fontsize=5, color=DEEP)
        ax.grid(axis='y', lw=0.3, color='#ccd'); ax.spines[['top', 'right']].set_visible(False); ax.tick_params(labelsize=5.5, length=2)
    axs[0].set_ylabel('% OF FLOOR IN SHADE', fontsize=5.5); axs[1].legend(fontsize=5.5, frameon=False, loc='lower right')
    B.image(fig_to_im(fig), (70, yb, 860, 1545 - yb - 40), fit='contain'); B.label(70, 1545 - 36, 'COURT + ARCADE SHADE', 'RAY-CAST EVERY 15 MIN · GLASS LETS SUN THROUGH', 360)
    f = BU.map_fig(Z['gf_x'][::2], Z['gf_y'][::2], Z['svf_gf'][::2, ::2] * 100, CM_TEAL, 0, 50, 'SKY VIEW AT DESK HEIGHT (%)', ring=ring, size=(2.8, 3.0))
    B.image(fig_to_im(f), (960, yb, 300, 1545 - yb - 40), fit='contain'); B.label(960, 1545 - 36, 'GF SKY VIEW', 'DAYLIGHT PROXY', 180)
    x = 1300; y = heading(B, x, yb + 20, 1040, 'WHAT THE MODEL SHOWS', 11)
    items = [f'1. HIGH SUN ALL YEAR (NOON ~{90 - abs(3.45 - 23.44):.0f}° IN JUNE FROM THE NORTH, ~{90 - abs(3.45 + 23.44):.0f}° IN DECEMBER FROM THE SOUTH): THE WAVE ROOF AND THE L1 RING DO THE SHADING; LOW SUN ONLY BEFORE 09:00 AND AFTER 17:00, SO THE FINS WORK HARDEST ON THE EAST AND WEST.',
             f'2. 11:00-16:00 THE ARCADE IS {avg("ARCADE", "21 MAR"):.0f}% / {avg("ARCADE", "21 JUN"):.0f}% / {avg("ARCADE", "21 DEC"):.0f}% SHADED (MAR / JUN / DEC); THE COURT {avg("COURT", "21 MAR"):.0f}% / {avg("COURT", "21 JUN"):.0f}% / {avg("COURT", "21 DEC"):.0f}%: A PATCH OF SUN CROSSES THE POOL AT NOON.',
             f'3. {A1:,.0f} M² OF ROOF FALLS TO THE OCULUS: A 50 MM STORM POURS ~{A1 * 0.05 * Cr:,.0f} M³ INTO THE COURT POOL. {area[2]:,.0f} M² SHEDS TO THE EDGE: GUTTERS TO A HARVESTING TANK. ' + ('NO PART OF THE ROOF IS DISHED.' if area[3] < 1 else f'{area[3]:,.0f} M² IS DISHED: ADD FALL.'),
             '4. THE OPEN GF RING AND THE FUNNEL MAKE A STACK: BREEZE IN THROUGH THE ARCADE AND THE GATES, WARM AIR OUT AT THE EYE. NE MONSOON RAIN (NOV-MAR) HITS THE TIMUR AND UTARA FACES.']
    for it in items: y = B.para(x, y, it, 9.0, 1040, lh=1.42) + 9
    B.save(out, 'TT6_A-903_CLIMATE')


if __name__ == '__main__':
    RD, npz, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
    which = sys.argv[4:] or ['900', '901', '902', '903']
    if '900' in which: board_concept(out)
    if '901' in which: board_perspectives(out)
    if '902' in which: board_site(out)
    if '903' in which: board_climate(dict(np.load(npz)), out)

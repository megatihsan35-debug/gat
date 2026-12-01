"""Crit 2 boards for v4: 13 x A2 portrait, all text uppercase, drawings at TRUE scale taken straight from the AutoCAD
DXF set (so the boards and the CAD drawings are the same drawings). Board engine = v3/crit2.py (Board class).
python3 v4/boards4.py [01 02 ...] -> v4/out/boards/TT4_CRIT2_BOARD_XX.pdf/.png + TITIK-TEMU_V4_CRIT2_A2_BOARDS.pdf"""
import os, sys, json, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'v3')]
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import ezdxf
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import Configuration, LineweightPolicy, BackgroundPolicy, ColorPolicy
from PIL import Image
import crit2 as CR
from crit2 import Board, ACC, GREY, INK, BG, X0, X1, W, H, tw
import plan4 as M
OUT = os.path.join(HERE, 'out', 'boards'); os.makedirs(OUT, exist_ok=True)
CAD = os.path.join(HERE, 'out', 'cad'); IMGD = os.path.join(OUT, 'img'); os.makedirs(IMGD, exist_ok=True)
RND = os.path.join(HERE, 'out', 'render'); STUDY = os.path.join(HERE, 'out', 'study')
CR.OUT = OUT
_DOCS = {}

def dxf_img(name, crop, scale, key, dpi=330, layers_off=()):
    """crop = (x0, y0, x1, y1) in MODEL mm -> transparent PNG at true paper size for 1:scale; returns (path, w_mm, h_mm)"""
    path = os.path.join(IMGD, f'{key}.png')
    wmm, hmm = (crop[2] - crop[0]) / scale, (crop[3] - crop[1]) / scale
    if not os.path.exists(path) or os.path.getmtime(path) < os.path.getmtime(os.path.join(CAD, name)):
        doc = _DOCS.get(name) or ezdxf.readfile(os.path.join(CAD, name)); _DOCS[name] = doc
        for ly in doc.layers:
            ly.on = ly.dxf.name not in layers_off and ly.dxf.name != 'A-ANNO-VPRT'
        fig = plt.figure(figsize=(wmm / 25.4, hmm / 25.4)); ax = fig.add_axes([0, 0, 1, 1])
        cfg = Configuration(lineweight_policy=LineweightPolicy.ABSOLUTE, background_policy=BackgroundPolicy.OFF,
                            color_policy=ColorPolicy.BLACK, lineweight_scaling=1.0, min_lineweight=0.10)
        # linetype scaling: model-space dashes drawn at the plotted scale
        doc.header['$LTSCALE'] = scale
        Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(doc.modelspace(), finalize=True)
        ax.set_xlim(crop[0], crop[2]); ax.set_ylim(crop[1], crop[3]); ax.set_aspect('auto'); ax.axis('off')
        fig.set_size_inches(wmm / 25.4, hmm / 25.4)
        fig.savefig(path, dpi=dpi, transparent=True); plt.close(fig)
        doc.header['$LTSCALE'] = 1.0
    return path, wmm, hmm

def mcrop(cx, cy, w_mm, h_mm, scale):
    """crop in model mm centred on (cx, cy) metres for a paper window w x h mm at 1:scale"""
    return (cx * 1000 - w_mm * scale / 2, cy * 1000 - h_mm * scale / 2, cx * 1000 + w_mm * scale / 2, cy * 1000 + h_mm * scale / 2)

def place(B, name, crop, scale, key, x, y, **kw):
    p, wmm, hmm = dxf_img(name, crop, scale, key, **kw)
    B.img(p, x, y, wmm, z=3)
    return y + hmm

def title_strip(B, y, num, title, scale_txt, sub=None, w=None):
    return B.dtitle(X0, y, num, title, scale_txt, sub, w)

def tag(B, x, y, s, size=3.0, color=ACC):
    B.text(x, y, s, size, 'bold', color)

GF_DXF, L1_DXF, L2_DXF, RF_DXF = 'TT4-A-101-GROUND-FLOOR-PLAN.dxf', 'TT4-A-102-FIRST-FLOOR-PLAN.dxf', 'TT4-A-103-SECOND-FLOOR-PLAN.dxf', 'TT4-A-104-ROOF-PLAN.dxf'
SITE_DXF, SEC_DXF, ELV_DXF = 'TT4-A-001-SITE-PLAN.dxf', 'TT4-A-201-SECTIONS.dxf', 'TT4-A-301-ELEVATIONS.dxf'
F2R_DXF, TRU_DXF = 'TT4-A-501-FOUNDATION-TO-ROOF.dxf', 'TT4-A-502-LAMAN-TEMU-TRUSS.dxf'
C = M.C
M.build()

# ============================================================================================ boards
RESPONSE = [
    ('SITE IS A SLOPE, RESPOND TO IT', 'BUILDING NOW STANDS ON THE PLATEAU +3.000 (GF +3.300); THE SE BANK BECOMES LAMAN TEMU, 6 TERRACES DOWN TO THE JUNCTION'),
    ('CANTILEVER + OPEN GROUND WITH THE VIEW (MY IDEA)', 'GF OPENS ON 2 BAYS; THE L1 HALL FLIES OVER ON ONE 13.7 M TRUSS; ANJUNG TEMU DECK CANTILEVERS 6.5 M TO THE STADIUM + RIVER'),
    ('VEHICLE ENTRANCE FROM THE MAIN ROAD?', 'ONE ENTRY / EXIT AT THE HIGH SW END (ROAD ≈ +2.200): DRIVE ON A RING R34, DROP-OFF AT TENGAH, STAFF + OKU PARKING'),
    ('PEOPLE: FROM WHERE?', 'GATES RANKED BY ORIGIN: 1 LAMAN TEMU (STADIUM, ESPLANADE), 2 SELATAN (FOOTPATH), 3 TENGAH (DROP-OFF), 4 UTARA, 5 TIMUR'),
    ('SERVICE / LOADING AREA', 'LORRY YARD + TURNING HEAD IN THE NW, BESIDE LOADING; THE LORRY NEVER CROSSES THE PUBLIC SIDE'),
    ('AWKWARD, NARROW, NEGATIVE SPACES', 'EVERY ROOM IS WHOLE 15° BAYS (MIN 2.4 M AT THE NARROW END), CHECKED AGAINST THE BRIEF AREA BY AREA'),
    ('STAIRS FIGHT THE RADIAL SHAPE', 'NEW CORE TYPE: A CURVED DOG-LEG STAIR THAT FOLLOWS THE RING + LIFT + RISER IN 3 BAYS (CORE A + CORE B)'),
    ('SLAB TOO THICK, BEAMS DEEPER', 'SLAB 150 RC; RADIAL BEAMS 300 x 600, RING 300 x 750, EDGE 300 x 900 (≈ SPAN / 10-12)'),
    ('STRUCTURE: I CAN\'T READ IT', 'ONE MEDIUM-SPAN STORY: THE BRONZE TRUSS IS THE ONLY COLOURED ELEMENT IN THE STRUCTURE AXO'),
    ('NOT RIGHT SECTION, NOT ARCHITECTURE', 'SECTIONS THROUGH THE SLOPE WITH GROUND, FOUNDATIONS, THE COURT BEYOND, PEOPLE, STADIUM + RIVER'),
    ('DETAIL: MAKE IT IN AUTOCAD / X WHERE?', 'ALL DRAWINGS ARE AUTOCAD (LAYERS, BLOCKS, HATCHES); EVERY DETAIL HAS A KEY PLAN + SECTION MARK'),
]

PROG = [('A', 'SHOPS (8) + CAFE'), ('B', 'GALLERY, HALL, HAND WASH'), ('C', 'MANAGEMENT + FIRST AID'), ('D', 'PUBLIC FACILITIES: TOILETS, SURAU, SECURITY'), ('E', 'SERVICES: STORES, LOADING, MDB, LAN, HOUSEKEEPING')]
def programme_rows():
    rows = []; tb = tv = 0
    for code, nm in PROG:
        b = v = 0
        for r in M.ROOMS:
            if r['brief'] and r['brief'][0].startswith(code):
                if r['brief'][1]: b += r['brief'][1]
                v += r['poly'].buffer(-0.075, join_style=2).area
        rows.append((code, nm, f'{b:.0f}', f'{v:.0f}')); tb += b; tv += v
    rows.append(('', 'TOTAL NET (BRIEF ROOMS ONLY; TERRACES, BALCONIES, CORES EXTRA)', f'{tb:.0f}', f'{tv:.0f}'))
    return rows

def board01():
    B = Board('01', 'CRIT 2 RESPONSE + DESIGN CONCEPT', 'WHAT CHANGED AFTER THE CONSULTATION (1 DEC 2026) · V4')
    y = B.img(os.path.join(RND, 'laman.png'), X0, 36, 392, 150, z=2, focus=(0.5, 0.45))
    B.text(X0, y + 1.2, 'LAMAN TEMU: THE GROUND OPENS TO THE STADIUM + RIVER, THE HALL FLIES OVER ON ONE BRONZE TRUSS', 2.8, 'semibold', GREY)
    y = B.head(X0, y + 8, '1', 'THE ROOT PROBLEM WAS THE SITE', 392)
    y = B.para(X0, y, 'THE COMMENTS COME DOWN TO ONE THING: THE DESIGN WAS DRAWN AS IF THE SITE WERE FLAT AT ROAD LEVEL. THE SITE IS A PLATEAU ABOUT 3 M ABOVE THE MAIN ROAD, WITH BANKS DOWN TO THE ROAD AND JALAN IBRAHIM. FIXING THE LEVELS ANSWERS THE ENTRANCE, PARKING, PLAZA AND SECTION COMMENTS TOGETHER; THE PLAN AND STRUCTURE COMMENTS ARE FIXED BY A STRICT 15° RADIAL MODULE AND ONE CLEAR MEDIUM SPAN. THE CONCEPT STAYS: ONE CENTRE (THE TITIK), FOUR GATES ON THE TRUE BEARINGS TO THE REGIONS OF THE PENINSULA.', 392, 3.3) + 2
    y = B.head(X0, y, '2', 'COMMENT → RESPONSE', 392)
    y = B.table(X0, y, [('LECTURER COMMENT', 112, 'left'), ('V4 RESPONSE', 280, 'left')], RESPONSE, size=2.9, lh=4.9) + 3
    y2 = B.head(X0, y, '3', 'THE MOVES', 392)
    w = 126.0
    yy1 = B.img(os.path.join(STUDY, 'f1_levels.png'), X0, y2, w, z=2)
    B.text(X0, yy1 + 1.2, 'LEVELS: PLATEAU +3.000, BANKS TO THE ROADS', 2.7, 'semibold', GREY, width=w)
    yy2 = B.img(os.path.join(STUDY, 'f3_access.png'), X0 + w + 7, y2, w, z=2)
    B.text(X0 + w + 7, yy2 + 1.2, 'ONE VEHICLE ENTRY, GATES BY ORIGIN', 2.7, 'semibold', GREY, width=w)
    xc = X0 + 2 * (w + 7)
    yy3 = B.img(os.path.join(STUDY, 'f5_core.png'), xc, y2, w, z=2)
    yy3 = B.text(xc, yy3 + 1.2, 'A STAIR THAT FOLLOWS THE RING LEAVES NO CORNERS', 2.7, 'semibold', GREY, width=w) + 3
    yy3 = B.head(xc, yy3, '4', 'PROGRAMME (M² NET)', w, size=4.2)
    B.table(xc, yy3, [('', 6, 'left'), ('GROUP', 72, 'left'), ('BRIEF', 24, 'right'), ('V4', 24, 'right')], programme_rows(), size=2.5, lh=4.0, bold_last=True)
    y = max(yy1, yy2) + 9
    y = B.head(X0, y, '5', 'BEFORE / AFTER: THE GROUND FLOOR', 392)
    hh = 570.0 - y - 8
    im = Image.open(os.path.join(STUDY, '_lect_gf.png')); ww = min(192.0, hh * im.size[0] / im.size[1])
    yl = B.img(os.path.join(STUDY, '_lect_gf.png'), X0, y, ww, z=2)
    B.text(X0, yl + 1.2, 'V3 WITH THE LECTURER\'S MARKS: NEGATIVE SPACE, NARROW ROOMS, CORES', 2.7, 'semibold', GREY, width=ww)
    yr = place(B, GF_DXF, mcrop(70.3, 27.0, 192, hh, 500 if hh < 130 else 400), 500 if hh < 130 else 400, 'gfthumb', X0 + 200, y)
    B.text(X0 + 200, yr + 1.2, 'V4: WHOLE BAYS, CURVED CORES, LAMAN TEMU OPEN TO THE SE', 2.7, 'semibold', GREY, width=192)
    return B

def board02():
    B = Board('02', 'SITE PLAN + ACCESS', 'ON THE PLATEAU · ONE VEHICLE ENTRY · GATES BY ORIGIN · SCALE 1:500')
    cr = mcrop(55.0, 22.0, 392, 300, 500)
    y = place(B, SITE_DXF, cr, 500, 'site', X0, 36)
    B.north(X1 - 12, 52)
    y = title_strip(B, y + 3, '1', 'SITE PLAN', 'SCALE 1:500 @ A2', 'EXISTING CONTOURS 0.5 M (APPROXIMATE, FROM THE CONTOUR MODEL)', w=300) + 4
    y0 = y
    yy = B.head(X0, y, '2', 'VEHICLES', 190)
    yy = B.bullets(X0, yy, ['ONE ENTRY / EXIT AT THE SW END OF JALAN TOK MUDA AWANG NGAH, WHERE THE ROAD (≈ +2.200) IS ONLY ABOUT 1 M BELOW THE PLATEAU, 90 M FROM THE JUNCTION.',
                            'DRIVE 6.0 M TWO-WAY ON A RING R34 ROUND THE WEST SIDE (SAME CENTRE AS THE BUILDING). IT IS ALSO THE BOMBA ACCESS.',
                            'DROP-OFF AT TENGAH; 5 STAFF + 1 OKU BAYS (OKU NEAREST THE GATE); 10 MOTOR + 10 BICYCLE BY THE ENTRY.',
                            'LORRY YARD + TURNING HEAD IN THE NW, BESIDE LOADING. NO VISITOR PARKING ON SITE (BRIEF): STADIUM + ESPLANADE PARKING ACROSS THE ROAD.'], 190, 3.0, gap=1.0) + 2
    yy = B.head(X0, yy, '3', 'PEOPLE, BY WHERE THEY COME FROM', 190)
    B.table(X0, yy, [('#', 7, 'left'), ('GATE', 30, 'left'), ('FROM', 153, 'left')],
            [('1', 'LAMAN TEMU', 'STADIUM, ESPLANADE, RIVERSIDE: MATCH DAYS + EVENINGS, THE BIGGEST CROWD'),
             ('2', 'SELATAN', 'MAIN-ROAD FOOTPATH, STEPS UP THE BANK'), ('3', 'TENGAH', 'DROP-OFF + PARKING'),
             ('4', 'UTARA', 'ISTANA HILL PATH'), ('5', 'TIMUR', 'FUTSAL + RIVERSIDE NORTH')], size=2.9, lh=5.0)
    yi = B.img(os.path.join(STUDY, 'f3_access.png'), X0 + 198, y0, 194, z=2)
    B.text(X0 + 198, yi + 1.5, 'ACCESS DIAGRAM: VEHICLES (BLUE), SERVICE (GREY), PEOPLE BY ORIGIN (RED)', 2.8, 'semibold', GREY, width=194)
    return B

def area_rows(fl):
    rows = []
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        if r['key'].endswith('S') and r['kind'] == 'store' and fl == 'GF': continue
        if r['kind'] in ('balcony', 'terrace', 'reading'): continue
        net = r['poly'].buffer(-0.075, join_style=2).area
        b = r['brief'][1] if r['brief'] and r['brief'][1] else None
        nm = r['name'].split(' · ')[0] if r['kind'] == 'shop' else r['name']
        rows.append((r['key'], nm, f'{b:.0f}' if b else '—', f'{net:.1f}'))
    return rows

def area_table(B, fl, y, title):
    y = B.head(X0, y, '2', title, 392)
    rows = area_rows(fl); half = (len(rows) + 1) // 2
    cols = [('NO', 13, 'left'), ('ROOM', 119, 'left'), ('BRIEF M²', 30, 'right'), ('V4 NET', 26, 'right')]
    B.table(X0, y, cols, rows[:half], size=2.7, lh=4.25)
    return B.table(X0 + 200, y, cols, rows[half:], size=2.7, lh=4.25)

def plan_board(no, title, sub, dxf, key, cx, cy, notes, legend=True, fl=None):
    B = Board(no, title, sub)
    cr = mcrop(cx, cy, 392, 392, 200)
    y = place(B, dxf, cr, 200, key, X0, 36)
    B.north(X1 - 12, 52)
    y = title_strip(B, y + 2, '1', title.split(' +')[0], 'SCALE 1:200 @ A2', sub.split(' · ')[0]) + 3
    y = B.keynotes(X0, y, notes, 392, size=3.0, gap=0.8) + 2
    if fl: area_table(B, fl, y, 'ROOMS AGAINST THE BRIEF (NET = INSIDE THE WALLS; SHOPS ALSO HAVE A 13 M² STORE)' if fl == 'GF' else 'ROOMS AGAINST THE BRIEF (NET = INSIDE THE WALLS)')
    return B

def board03():
    return plan_board('03', 'GROUND FLOOR PLAN', 'FFL +3.300 · ON THE PLATEAU · SCALE 1:200', GF_DXF, 'gf', 70.0, 25.5, [
        'GF +3.300 STANDS ON THE PLATEAU (+3.000). THE TALAM COURT (100 SEATS) OPENS STRAIGHT OUT TO LAMAN TEMU ON TWO WHOLE BAYS (GRID 10-12).',
        'EVERY ROOM IS WHOLE 15° BAYS BETWEEN TWO RING WALLS: SHOPS = SALES (32 M²) AT THE FRONT + STORE / PREP BEHIND WITH A BACK DOOR TO THE VERANDAH.',
        'CORE A (EAST) + CORE B (SW): CURVED DOG-LEG STAIR THAT FOLLOWS THE RING (26 RISERS x 173, GOING 275) + LIFT + RISER. NO LEFTOVER CORNERS.',
        'PUBLIC TOILETS + PARENTS ROOM BEHIND CORE A, ON THE EAST VERANDAH NEAR THE PLAZA; SECURITY + FIRST AID AT THE SELATAN GATE; STAFF ROOMS ON THE STAFF SIDE.',
        'CAFE (KELANTAN) ON GRID 8-10: SERVERY TO THE ARCADE, DINING OPENS ONTO LAMAN TEMU. LOADING + FREEZER + DUMBWAITER ON THE NW YARD.'], fl='GF')

def board04():
    return plan_board('04', 'FIRST FLOOR PLAN', 'FFL +7.800 · RING BRIDGE · HALL OVER LAMAN TEMU · SCALE 1:200', L1_DXF, 'l1', 70.3, 25.0, [
        'INNER RING (GALLERY, DINING BALCONY, DRY STORE) | GAP | FREE-STANDING RING BRIDGE | GAP | OUTER RING (ADMIN, HALL, TOILETS, STORES). THE BRIDGE TOUCHES ONLY THE 4 GATE WALKWAYS.',
        'THE HALL (DAPUR REWANG, 86 M²) SITS OVER LAMAN TEMU. ITS FACADE IS THE 13.7 M STOREY-DEEP BRONZE TRUSS; THE ANJUNG TEMU DECK CANTILEVERS TO R33 TOWARDS THE STADIUM.',
        'GALLERY OVER THE PLAZA IS DOUBLE HEIGHT AND IS SEEN FROM LAMAN TEMU THROUGH THE GAP.',
        'ESCAPE: CORES A + B (VIA THE WALKWAYS), TANGGA ANJUNG E1 (DECK → PLAZA) AND E2 (NORTH). SERAMBI = SHADED OPEN TERRACES BEHIND THE FINS.'], fl='L1')

def board05():
    B = Board('05', 'SECOND FLOOR + ROOF PLAN', 'FFL +12.000 · THREE ROOF TIERS ON THE WAVE · SCALE 1:200')
    cr = mcrop(70.3, 27.0, 392, 190, 200)
    y = place(B, L2_DXF, cr, 200, 'l2', X0, 36)
    y = title_strip(B, y + 1, '1', 'SECOND FLOOR PLAN', 'SCALE 1:200', 'CRESCENT FROM CORE B ROUND THE NORTH TO CORE A') + 2
    cr = mcrop(70.3, 27.0, 392, 300, 200)
    y = place(B, RF_DXF, cr, 200, 'rf', X0, y)
    B.north(X1 - 12, 52)
    y = title_strip(B, y + 1, '2', 'ROOF PLAN', 'SCALE 1:200', 'V3 ROOF + 2.400; OUTER W, MIDDLE W + 1.8, FUNNEL W + 3.6 TO THE OCULUS') + 2
    B.keynotes(X0, y, ['MALE PRAYER ROOM (GRID 20-22) FACES THE KIBLAT 292.3° SQUARE-ON; WUDHU BESIDE EACH PRAYER ROOM; FAMILY WAITING NEXT TO THEM.',
                       'OUTER TIER SHEDS TO THE EDGE GUTTER + RWDP IN THE F-RING COLUMN CASINGS; THE FUNNEL SHEDS IN TO THE OCULUS AND THE RAIN POOL (TITIK).'], 392, 3.1)
    return B

def board06():
    B = Board('06', 'SECTIONS THROUGH THE SLOPE', 'LAMAN TEMU + CORE A / TENGAH · SCALE 1:200 · RL ±0.000 = MAIN ROAD CROWN')
    cr = (-30000, -4500, -30000 + 392 * 200, -4500 + 185 * 200)
    y = place(B, SEC_DXF, cr, 200, 'secA', X0, 36)
    y = title_strip(B, y + 1, 'A', 'SECTION A-A · LAMAN TEMU AXIS', 'SCALE 1:200', 'LOOKING NE · THE STADIUM STAND IS 60 M BEYOND →') + 3
    cr = (-48000, -64500, -48000 + 392 * 200, -64500 + 185 * 200)
    y = place(B, SEC_DXF, cr, 200, 'secB', X0, y)
    y = title_strip(B, y + 1, 'B', 'SECTION B-B · CORE A → TENGAH GATE', 'SCALE 1:200', 'LOOKING NW · SUNGAI PAHANG BEYOND JALAN IBRAHIM →') + 3
    y = B.keynotes(X0, y, ['GROUND IS DRAWN AS IT IS: THE PLATEAU +3.000, THE BANK TO THE ROAD, THE TERRACES OF LAMAN TEMU (6 x 450). FOUNDATIONS: PILE CAPS + GROUND BEAMS ON EVERY RING.',
                       'A-A: THE COURT FLOWS UNDER THE HALL TO THE TERRACES; THE DECK AND THE RADIAL TRUSS (BRONZE) LOOK OVER THE ROAD TO THE STADIUM.',
                       'B-B: CORE A IS CUT AT ITS HALF LANDINGS; THE TENGAH WALKWAY CROSSES THE GAPS; THE DRIVE + PARKING SIT ON THE PLATEAU AT +3.000.'], 392, 3.1) + 4
    avail = 570.0 - y - 8
    kh = min(110.0, avail); yk = place(B, SITE_DXF, mcrop(70.3, 24.0, 120, kh, 500), 500, 'seckey', X0, y)
    B.text(X0, yk + 1.5, 'KEY PLAN 1:500: SECTION LINES A-A + B-B', 2.8, 'semibold', GREY)
    cx_, cy_ = 70.3, 24.0
    def kp(p): return X0 + (p[0] - (cx_ - 120 * 0.25)) * 2.0, y + ((cy_ + kh * 0.25) - p[1]) * 2.0
    for nm_, bb in (('A', M.bc(10)), ('B', M.bc(4))):
        a_, c_ = kp(M.P(29.0, bb)), kp(M.P(29.0, bb + 180))
        B.ax.plot([a_[0], c_[0]], [H - a_[1], H - c_[1]], lw=0.6 * CR.PT, color=ACC, ls=(0, (6, 2, 1, 2)), zorder=25)
        for q in (a_, c_):
            B.ax.add_patch(CR.MCircle((q[0], H - q[1]), 2.6, fc=ACC, ec='none', zorder=26))
            B.ax.text(q[0], H - q[1], nm_, fontsize=2.8 * CR.PT, ha='center', va='center', color='white', fontweight='bold', family='Inter', zorder=27)
    im = Image.open(os.path.join(STUDY, 'f2_section.png')); ar = im.size[1] / im.size[0]
    fw = min(392 - 130, avail / ar)
    yi = B.img(os.path.join(STUDY, 'f2_section.png'), X1 - fw, y, fw, z=2)
    B.text(X1 - fw, yi + 1.5, 'WHY THE SECTION CHANGED: V3 WAS SUNK INTO THE PLATEAU, V4 STANDS ON IT', 2.8, 'semibold', GREY, width=fw)
    return B

def board07():
    B = Board('07', 'ELEVATIONS', 'FIN FACADE OPEN AT THE GATES · BRONZE TRUSS OVER LAMAN TEMU · SCALE 1:200')
    y = 36
    for i, (nm, sub) in enumerate((('SOUTH', 'FROM THE MAIN ROAD + STADIUM'), ('EAST', 'FROM JALAN IBRAHIM + THE RIVER'), ('NORTH', 'FROM THE ISTANA HILL PATH'), ('WEST', 'FROM THE DRIVE + PARKING'))):
        x0 = 0.0 if i in (0, 2) else 140.0; y0 = 0.0 if i < 2 else -55.0
        cr = ((x0 - 39.0) * 1000, (y0 - 1.0) * 1000, (x0 - 39.0) * 1000 + 392 * 200, (y0 - 1.0) * 1000 + 112 * 200)
        y = place(B, ELV_DXF, cr, 200, f'elv{i}', X0, y)
        y = title_strip(B, y + 0.5, str(i + 1), f'{nm} ELEVATION', 'SCALE 1:200', sub) + 1.5
    return B

def board08():
    B = Board('08', 'STRUCTURAL SYSTEM', 'RC FRAME ON PILES · 150 SLABS · ONE MEDIUM SPAN (BRONZE)')
    p = os.path.join(RND, 'structure.png')
    im = Image.open(p); bb = im.getchannel('A').getbbox(); W0, H0 = im.size
    pc = os.path.join(IMGD, 'structure_crop.png'); im.crop(bb).save(pc)
    w = 245.0; h = w * (bb[3] - bb[1]) / (bb[2] - bb[0])
    if h > 320: h = 320.0; w = h * (bb[2] - bb[0]) / (bb[3] - bb[1])
    B.img(pc, X0, 36, w, z=2)
    lab = json.load(open(os.path.join(RND, 'structure_cam.json')))
    names = dict(ROOF='ROOF: 3 STEEL-FRAMED TIERS ON THE WAVE, RADIAL UB RAFTERS ON EVERY GRID, ON COLUMNS FROM L1 / L2',
                 L2='L2: 150 SLAB ON THE INNER RING, ON THE L1 COLUMNS (RINGS A-C)',
                 L1='L1: 150 SLAB ON RADIAL BEAMS 300x600, RING BEAMS 300x750, EDGE 300x900, ON THE GF COLUMNS + CORES',
                 GF='GF COLUMNS: RC Ø400 ON 6 RINGS x 24 GRIDS + 2 RC CORES (SHOWN HANGING UNDER THE L1 PLATE THEY CARRY)',
                 TRUSS='THE MEDIUM SPAN: 13.7 M STOREY-DEEP PRATT TRUSS + 3 RADIAL CANTILEVER TRUSSES + ITS 2 COLUMNS',
                 BASE='PILE CAPS + GROUND BEAMS ON EVERY RING, GF GROUND SLAB 150')
    order = ['ROOF', 'L2', 'L1', 'GF', 'TRUSS', 'BASE']
    xt = X0 + w + 8; prev = -1e9
    for k in order:
        u, v = lab[k]
        px = X0 + (u * W0 - bb[0]) / (bb[2] - bb[0]) * w; py = 36 + ((1 - v) * H0 - bb[1]) / (bb[3] - bb[1]) * h
        ty = max(py - 2, prev + 11); prev = ty
        col = ACC if k == 'TRUSS' else INK
        B.ax.plot([px, xt - 3], [H - py, H - ty - 1.5], lw=0.25 * CR.PT, color=col, zorder=25)
        B.ax.add_patch(CR.MCircle((px, H - py), 0.9, fc=col, ec='none', zorder=26))
        B.text(xt, ty, names[k], 3.0, 'bold' if k == 'TRUSS' else 'semibold', col, width=X1 - xt)
    h = max(h, prev - 36 + 12)
    y = 34 + h + 2
    y = B.head(X0, y, '1', 'MEMBER SIZES (AFTER THE CRIT 2 COMMENT)', 392)
    y = B.table(X0, y, [('MEMBER', 90, 'left'), ('V3', 70, 'left'), ('V4', 120, 'left'), ('RULE OF THUMB', 112, 'left')],
                [('FLOOR SLAB', '250 RC', '150 RC C30, SPANS ≤ 3.5 M', 'SPAN / 30'), ('RADIAL BEAMS', 'NOT SHOWN', '300 x 600 ON EVERY GRID', 'SPAN / 12'),
                 ('SECONDARY BEAMS', '—', '300 x 500 AT MID-BAY (OUTER RINGS)', 'SPAN / 12'), ('RING BEAMS', 'NOT SIZED', '300 x 750 (RING E SPANS ≈ 6 M)', 'SPAN / 8-10'),
                 ('EDGE BEAM (RING F)', '600', '300 x 900, CARRIES THE FINS', '—'), ('COLUMNS', 'Ø350', 'Ø400 GF / Ø350 ABOVE, RC', '—'),
                 ('MEDIUM SPAN', '4 GATE TRUSSES', 'ONE 13.7 M PRATT, SHS 250 CHORDS / SHS 150 WEB', 'BRIEF 10-15 M')], size=3.0, lh=5.0) + 3
    y = B.head(X0, y, '2', 'LOAD PATH', 392)
    y = B.para(X0, y, 'ROOF → RADIAL RAFTERS → COLUMNS ON RINGS D-F + THE FUNNEL ON RINGS A-C → L1 / L2 BEAMS → COLUMNS → PILE CAPS → PILES. OVER LAMAN TEMU THE TWO COLUMNS ON GRID 11 ARE TAKEN OUT: THE HALL FLOOR HANGS ON THE FACADE TRUSS, WHICH LANDS ON THE GRID 10 + 12 COLUMNS; THE DECK IS BALANCED BY THE RADIAL TRUSSES BACK-SPANNED 11 M TO RING C.', 392, 3.1) + 3
    # the slab + beams at the L1 edge, from the AutoCAD detail (zone 2 of A-501)
    yz = 3.2 + 0.45
    yd = place(B, F2R_DXF, (21300, (yz + 0.55) * 1000, 21300 + 248 * 25, (yz + 0.55) * 1000 + 92 * 25), 25, 'slabedge', X0, y)
    B.dtitle(X0, yd + 1, '3', 'SLAB 150 + BEAMS AT THE L1 EDGE', 'SCALE 1:25', 'FROM DETAIL A-501')
    B.keynotes(X0 + 256, y + 4, ['SLAB 150 RC (WAS 250): IT ONLY SPANS ≤ 3.5 M BETWEEN THE RADIAL + SECONDARY BEAMS.',
                                 'RING BEAM 300 x 750 ON RING E; EDGE BEAM 300 x 900 ON RING F CARRIES THE FINS + BALUSTRADE.',
                                 'RADIAL BEAMS 300 x 600 ON EVERY GRID LINE (HIDDEN LINE, BEYOND).'], 136, size=2.9, gap=1.2)
    return B

def board09():
    B = Board('09', 'MEDIUM SPAN · LAMAN TEMU TRUSS', '13.7 M STOREY-DEEP PRATT TRUSS · ELEVATION 1:50 · X-X 1:25 · NODE 1:10 · KEY 1:500')
    cr = (-2600, 2300, -2600 + 392 * 50, 2300 + 212 * 50)
    y = place(B, TRU_DXF, cr, 50, 'truss', X0, 36)
    y = title_strip(B, y + 1, '1', 'TRUSS ELEVATION', 'SCALE 1:50', 'LOOKING FROM LAMAN TEMU · GRID 10 → 12') + 3
    cr = (40000 - 2900, 7100 - 150, 40000 + 1300, 7100 + 4950)
    yx = place(B, TRU_DXF, cr, 25, 'xx', X0, y)
    B.dtitle(X0, yx + 1, 'X', 'SECTION X-X', 'SCALE 1:25')
    cr = (60000 - 450, 20000 - 1050, 60000 + 1000, 20000 + 1000)
    yn = place(B, TRU_DXF, cr, 10, 'n1', X0 + 176, y)
    B.dtitle(X0 + 176, yn + 1, 'N1', 'SUPPORT NODE', 'SCALE 1:10')
    pm = (M.TRUSS['p0'] + M.TRUSS['p1']) / 2
    kx, ky = pm[0] - (pm[0] - C[0]) * 0.35, pm[1] - (pm[1] - C[1]) * 0.35
    cr = (120000 + (kx - C[0]) * 1000 - 15000, 20000 + (ky - C[1]) * 1000 - 21000, 120000 + (kx - C[0]) * 1000 + 15000, 20000 + (ky - C[1]) * 1000 + 21000)
    yk = place(B, TRU_DXF, cr, 500, 'trusskey', X1 - 62, y)
    B.text(X1 - 62, yk + 1.5, 'KEY PLAN 1:500: THE TRUSS (THICK), 3 RADIAL TRUSSES, X-X', 2.6, 'semibold', GREY, width=62)
    ny = max(yx, yn, yk + 8) + 16
    import details4 as DT
    n = DT.TRUSS_NOTES; half = (len(n) + 1) // 2
    B.keynotes(X0, ny, n[:half], 192, size=2.6, gap=0.4)
    B.keynotes(X0 + 200, ny, n[half:], 192, size=2.6, gap=0.4, start=half + 1)
    return B

def title_strip_x(B, x, y, num, title, sc):
    return B.dtitle(x, y, num, title, sc)

def board10():
    B = Board('10', 'CONSTRUCTION DETAIL · FOUNDATION TO ROOF', 'TYPICAL OUTER BAY (GRID 23-24) · SCALE 1:25 · BREAK LINES')
    cr = (20550, -300, 20550 + 392 * 25, -300 + 392 * 25)
    y = place(B, F2R_DXF, cr, 25, 'f2r', X0, 36)
    y = title_strip(B, y + 1, '1', 'FOUNDATION TO ROOF', 'SCALE 1:25', 'PILE CAP → GROUND SLAB → VERANDAH → L1 EDGE → FINS → ROOF') + 3
    import details4 as DT
    n = DT.F2R_NOTES; half = (len(n) + 1) // 2
    B.keynotes(X0, y, n[:half], 192, size=2.8, gap=0.5)
    B.keynotes(X0 + 200, y, n[half:], 192, size=2.8, gap=0.5, start=half + 1)
    return B

def board11():
    B = Board('11', 'LAMAN TEMU', 'THE OPEN GROUND UNDER THE CANTILEVER · VIEW TO THE STADIUM + SUNGAI PAHANG')
    y = B.img(os.path.join(RND, 'laman.png'), X0, 36, 392, 210, z=2) + 3
    w = 194
    yy = B.img(os.path.join(RND, 'under.png'), X0, y, w, 112, z=2)
    B.img(os.path.join(RND, 'deck.png'), X0 + w + 4, y, w, 112, z=2)
    B.text(X0, yy + 1.5, 'UNDER THE HALL: THE COURT RUNS OUT TO THE TERRACES', 3.0, 'semibold', GREY)
    B.text(X0 + w + 4, yy + 1.5, 'ANJUNG TEMU DECK: THE STADIUM ACROSS THE ROAD', 3.0, 'semibold', GREY)
    y = yy + 9
    # the plaza in plan + section, 1:200
    ys = place(B, SEC_DXF, (6000, -1500, 6000 + 212 * 200, -1500 + 118 * 200), 200, 'plazasec', X0, y)
    B.dtitle(X0, ys + 1, '1', 'SECTION A-A AT LAMAN TEMU', 'SCALE 1:200')
    pm = M.P(36.0, 146.0)
    yp = place(B, GF_DXF, mcrop(pm[0] + 1.0, pm[1] + 1.0, 174, 118, 200), 200, 'plazaplan', X0 + 218, y)
    B.dtitle(X0 + 218, yp + 1, '2', 'LAMAN TEMU PLAN', 'SCALE 1:200')
    y = max(ys, yp) + 17
    y = B.head(X0, y, '3', 'HOW IT WORKS', 392)
    B.bullets(X0, y, ['THE SE CORNER IS THE REAL FRONTAGE: THE STADIUM, THE ESPLANADE AND THE RIVER WALK ARE THERE, AND IT IS WHERE THE MATCH-DAY AND EVENING CROWDS ARRIVE.',
                      'THE GF OPENS ON TWO WHOLE BAYS; 6 TERRACES x 450 STEP DOWN 2.7 M FROM +3.300 TO THE JUNCTION. ON MATCH DAYS THEY ARE A GRANDSTAND, AT NIGHT RIVER-VIEW SEATING. OKU: RAMP 1:15 ON THE EAST SIDE.',
                      'PRECEDENTS: MASP SÃO PAULO (THE LIFTED GALLERY GIVES THE GROUND TO THE CITY), CENTRE POMPIDOU PIAZZA (THE SLOPING SQUARE IS THE FRONT DOOR), OSLO OPERA (ARRIVING IS PART OF THE VIEW).'], 392, 3.1, gap=1.0)
    return B

def board12():
    B = Board('12', 'SITE RESPONSE + ENVIRONMENT', 'SLOPE · TERRAIN · CLIMATE')
    y = B.img(os.path.join(RND, 'aerial.png'), X0, 36, 392, 215, z=2)
    B.text(X0, y + 1.2, 'FROM ABOVE THE JUNCTION: THE BUILDING ON THE PLATEAU, LAMAN TEMU ON THE BANK', 2.8, 'semibold', GREY)
    y += 9
    y = B.head(X0, y, '1', 'CLIMATE SECTION (SECTION A-A, 1:250)', 392)
    s0, s1, z0, z1, k = -31.0, 67.0, -4.0, 33.0, 4.0
    ys = place(B, SEC_DXF, (s0 * 1000, z0 * 1000, s0 * 1000 + 392 * 250, z0 * 1000 + (z1 - z0) * k * 250), 250, 'climsec', X0, y)
    def bp(s, z): return X0 + (s - s0) * k, H - (y + (z1 - z) * k)
    def arr(pts, col, lw=1.1, label=None, lp=None, ls='-'):
        xs, ys_ = zip(*[bp(*p) for p in pts])
        B.ax.plot(xs, ys_, color=col, lw=lw * CR.PT, ls=ls, zorder=30, solid_capstyle='round')
        B.ax.annotate('', xy=(xs[-1], ys_[-1]), xytext=(xs[-2], ys_[-2]), arrowprops=dict(arrowstyle='-|>', color=col, lw=lw * CR.PT, mutation_scale=9), zorder=31)
        if label: B.text(*lp, label, 2.7, 'bold', col, width=70)
    SUN, AIR, RAIN, HOT = '#D08A1E', '#3C7DA6', '#5A8FB0', '#C2452D'
    for dx in (0, 6, 12):
        arr([(62 + dx * 0.3, 30), (40 + dx, 17)], SUN, 0.9)
    B.text(X0 + 292, y + 2, 'LOW EAST + WEST SUN: STOPPED BY THE FINS + THE 1.8 M ROOF OVERHANG', 2.7, 'bold', SUN, width=96)
    arr([(60, 2.5), (40, 3.6), (22, 4.6), (6, 4.6)], AIR, 1.2)
    B.text(X0 + 272, y + (z1 - 1.5) * k - 2, 'BREEZE OFF THE RIVER + STADIUM FIELD, UP THE TERRACES, UNDER THE HALL, INTO THE COURT', 2.7, 'bold', AIR, width=110)
    arr([(2, 6), (1.2, 12), (0.6, 18)], HOT, 1.2); arr([(-14, 9.5), (-15.8, 15), (-16.3, 19)], HOT, 1.0)
    B.text(X0 + 2, y + 2, 'STACK EFFECT: WARM AIR OUT THROUGH THE OCULUS AND THE CLERESTORIES BETWEEN THE TIERS', 2.7, 'bold', HOT, width=110)
    for sx in (-12, -7, 7, 12):
        arr([(sx, 21.5 if abs(sx) > 9 else 19), (sx * 0.15, 14.5)], RAIN, 0.7, ls=(0, (2, 1.5)))
    arr([(0.3, 14), (0.3, 3.4)], RAIN, 0.9, ls=(0, (2, 1.5)))
    B.text(X0 + (8 - s0) * k, y + (z1 - 25) * k, 'RAIN: THE FUNNEL SHEDS TO THE OCULUS → THE TITIK POOL', 2.7, 'bold', RAIN, width=70)
    y = ys + 6
    y = B.head(X0, y, '2', 'PASSIVE DESIGN (MS 1525) + THE SLOPE', 392)
    B.bullets(X0, y, ['DEEP ROOF OVERHANG (R28.3) + FINS ON RING F SHADE THE FACADE; THE FINS OPEN AT THE GATES SO THE BREEZE AND THE VIEW COME IN.',
                      'THE GAPS + CLERESTORIES BETWEEN THE ROOF TIERS PULL HOT AIR UP AND OUT (STACK EFFECT); RAIN FROM THE FUNNEL FALLS INTO THE POOL AT THE TITIK.',
                      'THE BUILDING SITS ON THE PLATEAU (+3.000), CLEAR OF THE ROAD RUN-OFF; THE TERRACES AND THE DRIVE FOLLOW THE NATURAL FALL TO THE SE AND THE ROADS, SO THERE IS LITTLE CUT AND FILL.'], 392, 3.1, gap=1.0)
    return B

def board13():
    B = Board('13', 'PERSPECTIVES', 'FROM THE STADIUM SIDE · LAMAN TEMU AT DUSK')
    y = B.img(os.path.join(RND, 'hero.png'), X0, 36, 392, 258, z=2)
    B.text(X0, y + 1.2, 'FROM ACROSS JALAN TOK MUDA AWANG NGAH: THE BRONZE TRUSS AND THE DECK FACE THE STADIUM', 2.8, 'semibold', GREY)
    y = B.img(os.path.join(RND, 'dusk.png'), X0, y + 7, 392, 258, z=2)
    B.text(X0, y + 1.2, 'LAMAN TEMU AT DUSK: THE TERRACES AS RIVER-VIEW SEATING', 2.8, 'semibold', GREY)
    return B

BOARDS = {f'{i:02d}': globals()[f'board{i:02d}'] for i in range(1, 14)}

def save(B):
    fn = os.path.join(OUT, f'TT4_CRIT2_BOARD_{B.no}')
    B.S.fig.savefig(fn + '.pdf'); B.S.fig.savefig(fn + '.png', dpi=110)
    plt.close(B.S.fig)
    return fn

if __name__ == '__main__':
    keys = sys.argv[1:] or list(BOARDS)
    for k in keys:
        B = BOARDS[k](); print('board', k, save(B))
    if not sys.argv[1:]:
        from pypdf import PdfWriter
        w = PdfWriter()
        for k in BOARDS: w.append(os.path.join(OUT, f'TT4_CRIT2_BOARD_{k}.pdf'))
        w.write(os.path.join(OUT, 'TITIK-TEMU_V4_CRIT2_A2_BOARDS.pdf')); print('merged')

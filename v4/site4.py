"""v4 site plan 1:500 -> DXF. Existing contours (from the traced 1 m mock-up layers, smoothed: APPROXIMATE), proposed
levels, the one vehicle entry, drive, parking, lorry yard, Laman Temu, pedestrian routes ranked by where people come from.
python3 v4/site4.py -> v4/out/cad/TT4-A-001-SITE-PLAN.dxf"""
import os, sys, math
import numpy as np
from shapely.geometry import Polygon, Point, LineString
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import plan4 as M
import cad4 as K
import plans4 as PL
import terrain4 as T
from plan4 import P, d, tdir, g, C, RING
from cad4 import mm, text, mtext, draw_shape, add_poly, rot_for
S = 500
PL.SCALE = S

def contours(msp):
    from skimage import measure
    xs, ys, Z = T.dem()
    for lv in np.arange(-0.5, 8.01, 0.5):
        major = abs(lv - round(lv)) < 1e-6
        for cs in measure.find_contours(Z, lv):
            if len(cs) < 6: continue
            pts = [(xs[0] + c[1] * T.D, ys[0] + c[0] * T.D) for c in cs]
            ln = LineString(pts).simplify(0.15)
            # the proposed works replace the ground inside the building + plaza; draw existing contours dashed there
            msp.add_lwpolyline([mm(q) for q in ln.coords], dxfattribs=dict(layer='C-TOPO-MAJR' if major else 'C-TOPO'))
            if major and ln.length > 25:
                q = ln.interpolate(0.5, normalized=True); q2 = ln.interpolate(min(ln.length, ln.project(q) + 1.0))
                a = K.ang(np.array(q2.coords[0]) - np.array(q.coords[0]))
                if a > 90: a -= 180
                if a < -90: a += 180
                text(msp, f'{lv:+.1f}'.replace('+-', '-'), mm(q.coords[0]), 1.6 * S, 'C-TOPO-MAJR', rot=a)

def building(msp):
    msp.add_circle(mm(C), M.T_OUT[1] * 1000, dxfattribs=dict(layer='A-ROOF'))
    msp.add_circle(mm(C), M.R_OR1 * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
    msp.add_circle(mm(C), M.R_GF * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
    msp.add_circle(mm(C), M.R_COURT * 1000, dxfattribs=dict(layer='A-FLOR-OTLN'))
    msp.add_circle(mm(C), M.R_POOL * 1000, dxfattribs=dict(layer='L-WATR'))
    msp.add_circle(mm(C), M.R_FUN * 1000, dxfattribs=dict(layer='A-ROOF-OTLN'))
    for k in M.GATES.values():
        for b in (g(k), g(k) + M.DB):
            msp.add_line(mm(P(M.R_SHOP, b)), mm(P(M.R_GF, b)), dxfattribs=dict(layer='A-FLOR-OTLN'))
    deck = M.sector(g(9), g(11), M.R_OR1 - 1.0, M.R_DECK).difference(M.chord_cut(g(9), g(11), RING['F'])).difference(M.disc(M.T_OUT[1]))
    draw_shape(msp, deck, 'A-FLOR-OTLN')
    msp.add_line(mm(M.TRUSS['p0']), mm(M.TRUSS['p1']), dxfattribs=dict(layer='S-TRUS'))
    mtext(msp, 'TITIK TEMU\\PGF +3.300 · L1 +7.800 · L2 +12.000\\PROOF +15.0 TO +21.0 · MAST +32.400', mm(C + np.array([0, -4.0])), 2.2 * S, width=24000, layer='A-ANNO-TEXT')
    for gk, k in M.GATES.items():
        mtext(msp, gk, mm(P(17.5, M.bc(k))), 1.8 * S, width=8000, layer='A-ANNO-TEXT')

def routes(msp):
    L = 'A-ANNO-NOTE'
    def arrow(pts, w, label, lp):
        pts = [np.asarray(p, float) for p in pts]
        ln = LineString(pts)
        draw_shape(msp, ln.buffer(w / 2, cap_style=2, join_style=2), L, hatch=True, hatch_layer=L, pattern='ANSI31', pscale=40)
        tip = pts[-1]; v = (pts[-1] - pts[-2]) / np.linalg.norm(pts[-1] - pts[-2]); n = np.array([-v[1], v[0]])
        head = Polygon([tip + v * w * 1.4, tip + n * w * 1.3, tip - n * w * 1.3])
        draw_shape(msp, head, L, hatch=True, hatch_layer=L)
        mtext(msp, label, mm(lp), 1.8 * S, width=30000, layer=L)
    arrow([(124.0, -34.0), (113.0, -18.0), (101.0, -9.0)], 3.2, '1  LAMAN TEMU · FROM THE STADIUM, ESPLANADE + RIVERSIDE\\P   (MATCH DAYS + EVENING: THE BIGGEST CROWD)', (124.0, -43.0))
    arrow([(72.0, -26.0), (71.6, -14.0)], 2.4, '2  SELATAN · MAIN-ROAD FOOTPATH (STEPS)', (60.0, -31.0))
    arrow([(20.0, -1.0), (34.0, 8.0), (41.5, 11.5)], 1.6, '3  TENGAH · DROP-OFF + PARKING', (10.0, -20.5))
    arrow([(60.0, 82.0), (58.0, 62.0)], 1.4, '4  UTARA · ISTANA HILL PATH', (46.0, 88.0))
    arrow([(118.0, 76.0), (100.0, 60.0), (94.5, 52.0)], 1.4, '5  TIMUR · FUTSAL + RIVERSIDE NORTH', (100.0, 84.0))
    text(msp, 'VEHICLE ENTRY / EXIT', mm(np.array(M.ENTRY) + np.array([-6.0, -9.0])), 2.0 * S, 'A-ANNO-TEXT')

def spot_levels(msp):
    for p, z in (((71.5, -16.5), 0.0), (M.ENTRY, 2.2), ((96.0, -14.5), 0.6), ((118.5, 25.0), -0.6), (P(30.0, 60.0), 3.0), (P(30.0, 330.0), 3.0),
                 (P(14.0, 182.7), 3.3), (P(38.0, 302.0), 3.0), (P(39.0, 250.0), 3.0), (P(36.5, 120.0), 3.0)):
        PL.level(msp, p, PL.zfmt(z))

def run():
    M.build()
    doc = K.new_doc(); msp = doc.modelspace()
    contours(msp)
    PL.site_context(msp)
    PL.plaza(msp)
    PL.ext_stair(msp, 'E1')
    building(msp); routes(msp); spot_levels(msp)
    env = SC_ENV()
    draw_shape(msp, env, 'C-PROP') if False else None
    PL.section_marks(msp, 'SITE')
    lay = K.sheet(doc, 'A-001', 'A2', 'SITE PLAN', 'ON THE PLATEAU · ONE VEHICLE ENTRY · GATES BY ORIGIN', '1:500 @ A2', 'A-001')
    W, H = 330.0, 318.0; cx, cy = 26 + W / 2, 420 - 14 - H / 2
    K.viewport(lay, cx, cy, W, H, 55.0 * 1000, 24.0 * 1000, S)
    lay.add_blockref('NORTH', (cx + W / 2 - 16, cy + H / 2 - 22), dxfattribs=dict(layer='A-ANNO-SYMB'))
    K.dwg_title(lay, (cx - W / 2 + 8, 52), '1', 'A-001', 'SITE PLAN', 'SCALE 1:500')
    x0 = cx + W / 2 + 10; y = 410 - 12
    notes = ['DATUM ±0.000 = MAIN ROAD CROWN AT THE SELATAN GATE. EXISTING CONTOURS 0.5 M (TRACED FROM THE 1:500 CONTOUR MODEL: APPROXIMATE, CHECK AGAINST THE SURVEY).',
             'THE SITE IS A PLATEAU AT +3.000 WITH BANKS DOWN TO THE MAIN ROAD AND JALAN IBRAHIM. THE BUILDING STANDS ON THE PLATEAU: GF +3.300.',
             'ONE VEHICLE ENTRY / EXIT AT THE HIGH SOUTH-WEST END OF THE MAIN ROAD (ROAD ≈ +2.200, ABOUT 90 M FROM THE JUNCTION).',
             'DRIVE 6.0 M TWO-WAY ON A RING R34 ROUND THE WEST SIDE: DROP-OFF AT TENGAH, 5 STAFF + 1 OKU BAYS, 10 MOTOR + 10 BICYCLE, LORRY YARD NW. THE DRIVE IS ALSO THE BOMBA ACCESS.',
             'NO VISITOR CAR PARKING ON SITE (BRIEF): VISITORS USE THE STADIUM + ESPLANADE PARKING ACROSS THE ROAD.',
             'LAMAN TEMU: THE SE CORNER FACING THE STADIUM + SUNGAI PAHANG. 6 TERRACES x 450 FROM +3.300 TO +0.600, RAMP 1:15 (OKU), TANGGA ANJUNG FROM THE DECK.',
             'PEDESTRIAN GATES RANKED BY NUMBERS: 1 LAMAN TEMU, 2 SELATAN, 3 TENGAH, 4 UTARA, 5 TIMUR.']
    text(lay, 'NOTES', (x0, y), 3.5, align='LEFT', style='TT-BOLD'); y -= 8
    for i, n in enumerate(notes):
        mtext(lay, f'{i + 1}. {n}', (x0, y), 2.0, width=190, layer='A-ANNO-TEXT', attach=7); y -= 14
    doc.set_modelspace_vport(height=150000, center=(58000, 22000))
    p = os.path.join(PL.OUT, 'TT4-A-001-SITE-PLAN.dxf'); doc.saveas(p); print('wrote', p)

def SC_ENV():
    import scheme as SC
    return SC.ENV

if __name__ == '__main__':
    run()

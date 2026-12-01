"""v4 construction details -> DXF (AutoCAD), A1 sheets:
  A-501 FOUNDATION TO ROOF 1:20 (typical outer bay, with break lines)
  A-502 LAMAN TEMU TRUSS: key plan 1:500, truss elevation 1:50, cross-section X-X 1:20, nodes N1 + N2 1:10
Real construction hatches (concrete, earth, hardcore, insulation, steel, screed), keynotes with numbered bubbles,
dimensions, levels. Model space in mm; each detail has its own origin.
python3 v4/details4.py -> v4/out/cad/TT4-A-501-*.dxf, TT4-A-502-*.dxf"""
import os, sys, math
import numpy as np
from shapely.geometry import Polygon, box, LineString, Point
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import plan4 as M
import cad4 as K
import rings as RG
from plan4 import P, d, tdir, g, C, RING, FFL
from cad4 import text, mtext
from shapely import affinity
OUT = os.path.join(HERE, 'out', 'cad')

HATCH = {  # material: (pattern, scale at 1:20 in a mm drawing, layer)
    'conc': ('AR-CONC', 0.9, 'A-DETL-PATT'), 'earth': ('EARTH', 12.0, 'A-DETL-PATT'), 'hardcore': ('GRAVEL', 8.0, 'A-DETL-PATT'),
    'insul': ('INSUL', 14.0, 'A-DETL-INSU'), 'steel': ('SOLID', 1.0, 'A-DETL-PATT'), 'screed': ('AR-SAND', 0.6, 'A-DETL-PATT'),
    'grc': ('ANSI32', 6.0, 'A-DETL-PATT'), 'glass': ('ANSI31', 2.0, 'A-DETL-PATT'), 'pile': ('AR-CONC', 0.9, 'A-DETL-PATT'),
    'grout': ('DOTS', 4.0, 'A-DETL-PATT'), 'tile': ('ANSI37', 1.5, 'A-DETL-PATT'), 'alu': ('ANSI33', 1.5, 'A-DETL-PATT')}

class Det:
    """a detail drawn in metres, placed at origin (mm) at 1:1, with optional vertical break zones"""
    def __init__(self, msp, origin, scale, zones=None, hfac=1.0):
        self.msp, self.o, self.s, self.zones = msp, np.array(origin, float), scale, zones
        self.items = []
        self.hf = hfac
    def zmap(self, z):
        if not self.zones: return z
        y = 0.0
        for i, (z0, z1) in enumerate(self.zones):
            if z0 - 1e-9 <= z <= z1 + 1e-9: return y + (z - z0)
            y += (z1 - z0) + 0.45
        # outside every zone: snap to the nearest zone edge
        best = min(((abs(z - zz), zi, zz) for zi, (a, b) in enumerate(self.zones) for zz in (a, b)))
        return self.zmap(best[2])
    def pt(self, x, z):
        zz = self.zmap(z)
        return (self.o[0] + x * 1000.0, self.o[1] + zz * 1000.0)
    def add(self, geom, layer='A-DETL-CUT', mat=None, outline=True):
        self.items.append((geom, layer, mat, outline))
    def rect(self, x0, z0, x1, z1, layer='A-DETL-CUT', mat=None, outline=True):
        self.add(box(min(x0, x1), min(z0, z1), max(x0, x1), max(z0, z1)), layer, mat, outline)
    def line(self, x0, z0, x1, z1, layer='A-DETL-MED', **kw):
        self.add(LineString([(x0, z0), (x1, z1)]), layer, None, True)
    def pline(self, pts, layer='A-DETL-MED'):
        self.add(LineString(pts), layer, None, True)
    def flush(self):
        zones = self.zones or [(-1e9, 1e9)]
        for gi, (geom, layer, mat, outline) in enumerate(self.items):
            for z0, z1 in zones:
                clip = geom.intersection(box(-1e6, z0, 1e6, z1)) if self.zones else geom
                if clip.is_empty: continue
                parts = [clip] if clip.geom_type in ('Polygon', 'LineString') else [q for q in getattr(clip, 'geoms', [])]
                for q in parts:
                    if q.geom_type == 'Polygon':
                        if q.area < 1e-8: continue
                        pts = [self.pt(x, z) for x, z in q.exterior.coords]
                        holes = [[self.pt(x, z) for x, z in i.coords] for i in q.interiors]
                        if outline:
                            self.msp.add_lwpolyline(pts, close=True, dxfattribs=dict(layer=layer))
                            for hp in holes: self.msp.add_lwpolyline(hp, close=True, dxfattribs=dict(layer=layer))
                        if mat:
                            pat, sc, hl = HATCH[mat]
                            h = self.msp.add_hatch(color=256, dxfattribs=dict(layer=hl))
                            if pat != 'SOLID': h.set_pattern_fill(pat, scale=sc * self.hf)
                            h.paths.add_polyline_path(pts, is_closed=True, flags=1)
                            for hp in holes: h.paths.add_polyline_path(hp, is_closed=True, flags=16)
                    elif q.geom_type == 'LineString' and q.length > 1e-6:
                        self.msp.add_lwpolyline([self.pt(x, z) for x, z in q.coords], dxfattribs=dict(layer=layer))
        self.items = []
        # break lines at the zone joins
        if self.zones:
            for i in range(len(self.zones) - 1):
                for z, dz in ((self.zones[i][1], 0.0), (self.zones[i + 1][0], 0.0)):
                    pass
    def brk(self, x0, x1, z, up=True):
        """zig-zag break line at true level z (on the zone edge)"""
        y = self.zmap(z) + (0.0)
        xm = (x0 + x1) / 2
        pts = [(x0, y), (xm - 0.12, y), (xm - 0.05, y + 0.12), (xm + 0.05, y - 0.12), (xm + 0.12, y), (x1, y)]
        self.msp.add_lwpolyline([(self.o[0] + x * 1000, self.o[1] + yy * 1000) for x, yy in pts], dxfattribs=dict(layer='A-DETL-MED'))
    def text(self, s, x, z, h, align='MIDDLE_CENTER', rot=0.0, layer='A-ANNO-TEXT', style='TT'):
        text(self.msp, s, self.pt(x, z), h * self.s, layer, align=align, rot=rot, style=style)
    def key(self, n, x, z, xb, zb):
        """keynote: leader from (x, z) to a numbered bubble at (xb, zb)"""
        p = self.pt(x, z); q = self.pt(xb, zb)
        self.msp.add_line(p, q, dxfattribs=dict(layer='A-ANNO-NOTE'))
        self.msp.add_circle(p, 0.6 * self.s, dxfattribs=dict(layer='A-ANNO-NOTE'))
        self.msp.add_circle(q, 2.6 * self.s, dxfattribs=dict(layer='A-ANNO-NOTE'))
        text(self.msp, str(n), q, 2.4 * self.s, 'A-ANNO-NOTE', style='TT-BOLD')
    def level(self, x, z, label, name=''):
        r = self.msp.add_blockref('LEVEL-SECT', self.pt(x, z), dxfattribs=dict(layer='A-FLOR-LEVL', xscale=self.s, yscale=self.s))
        r.add_auto_attribs(dict(LEVEL=label, NAME=name))
    def dim(self, x0, z0, x1, z1, base, vertical=False, style=None):
        st = style or f'TT-{self.s}'
        if vertical:
            dm = self.msp.add_linear_dim(base=self.pt(base, z0), p1=self.pt(x0, z0), p2=self.pt(x1, z1), angle=90, dimstyle=st, dxfattribs=dict(layer='A-ANNO-DIMS'))
        else:
            dm = self.msp.add_linear_dim(base=self.pt(x0, base), p1=self.pt(x0, z0), p2=self.pt(x1, z1), angle=0, dimstyle=st, dxfattribs=dict(layer='A-ANNO-DIMS'))
        dm.render()

def zf(z): return ('+' if z > 1e-6 else ('±' if abs(z) < 1e-6 else '-')) + f'{abs(z):.3f}'

# =========================================================================================== A-501 foundation to roof
F2R_NOTES = [
 'STANDING-SEAM ALUMINIUM ROOF 0.9 MM (PVDF, BRONZE-GREY) ON 100 ROCKWOOL + BREATHER MEMBRANE ON 0.7 STEEL LINER DECK',
 'C200 PURLINS AT 1.2 M ON RADIAL UB 406 RAFTERS AT EVERY GRID LINE (BEYOND)',
 'PERFORATED ALUMINIUM CEILING LINER (ACOUSTIC) TO THE ROOF SOFFIT',
 'EAVE GUTTER 300 x 200 ALUMINIUM, FALL TO RWDP IN THE F-RING COLUMN CASING',
 'ALUMINIUM FACADE FIN 100 x 600 AT 1.5° (≈ 690 C/C ON RING F), EDGE BEAM TO ROOF',
 'CURTAIN WALL TO THE OUTER-RING ROOMS: ALUMINIUM MULLIONS + LOW-E DGU 6+12+6',
 'FIN WALK: STAINLESS STEEL + LAMINATED GLASS BALUSTRADE 1100 HIGH BETWEEN THE FINS',
 'L1 FLOOR: 30 TERRAZZO TILE + 20 BED ON 150 RC SLAB (C30)',
 'EDGE BEAM 300 x 900 RC ON RING F (CARRIES THE FINS + BALUSTRADE)',
 'RING BEAM 300 x 750 RC ON RING E',
 'RADIAL BEAM 300 x 600 RC AT EVERY GRID LINE (BEYOND); SECONDARY 300 x 500 AT MID-BAY',
 'VERANDAH SOFFIT: PERFORATED ALUMINIUM PANELS ON HANGERS, CONCEALED LED LINE',
 'GF EXTERNAL WALL: 200 PRECAST GRC INSULATED SANDWICH PANEL (NO BRICK), FIXED TO THE SLAB + RING BEAM',
 'CLERESTORY: ALUMINIUM FRAME + DGU, HEAD AT THE RING-BEAM SOFFIT',
 'RC COLUMN Ø400 (GF) ON RING F, Ø350 ABOVE (BEYOND)',
 'GF FLOOR: 20 HOMOGENEOUS TILE + 30 SCREED ON 150 RC GROUND SLAB (C30, A252 MESH)',
 'DPM 1000G POLYTHENE ON 50 SAND BLINDING ON 150 COMPACTED HARDCORE',
 'GROUND BEAM 300 x 600 RC ON RINGS E + F',
 'PILE CAP 1200 x 1200 x 750 RC (BEYOND, ON THE GRID LINE)',
 '2 Nr Ø300 RC SPUN PILES PER CAP (LENGTH TO THE C&S DESIGN)',
 'VERANDAH: 600 x 600 GRANITE-FINISH PAVER ON SLAB, 1:80 FALL OUT',
 'PRECAST U-DRAIN 300 WITH GRATING; APRON +3.000',
 'EXISTING GROUND / PLATEAU +3.000, COMPACTED FILL WHERE MADE UP',
]

def f2r(msp):
    b = M.bc(22)                             # typical outer bay (grid 23-24, north-west)
    top = float(RG.out_top(P(26.5, b))) + M.DZ
    und = lambda r: float(RG.out_under(P(r, b))) + M.DZ
    zones = [(1.15, 4.35), (6.05, 8.95), (und(26.5) - 0.9, top + 0.35)]
    D = Det(msp, (0.0, 0.0), 20, zones)
    GF, L1 = FFL['GF'], FFL['L1']
    x0, x1 = 20.9, 29.4
    # --- ground, hardcore, foundations
    D.add(Polygon([(x0, 1.15), (x1, 1.15), (x1, 2.70), (27.6, 2.70), (27.6, 2.95), (x0, 2.95)]), 'A-DETL-FINE', 'earth', outline=False)
    D.pline([(27.3, 3.0), (x1, 3.0)], 'A-SECT-GRND')
    D.rect(x0, 2.95, 26.65, 3.10, 'A-DETL-FINE', 'hardcore')                  # hardcore 150
    D.rect(x0, 3.10, 26.65, 3.15, 'A-DETL-FINE', 'screed')                    # sand blinding (shown 50)
    D.line(x0, 3.15, 26.65, 3.15, 'A-DETL-MED')                               # DPM
    D.rect(x0, 3.15, 26.65, 3.25, 'A-DETL-CUT', 'conc')                       # ground slab (150 shown with finish below)
    D.rect(x0, 3.25, 22.9, 3.30, 'A-DETL-FINE', 'tile')                       # GF finish inside
    D.rect(23.1, 3.22, 26.65, 3.30, 'A-DETL-FINE', 'tile')                    # verandah paver
    for rr in (23.0, 26.5):
        D.rect(rr - 0.15, 2.65, rr + 0.15, 3.25, 'A-DETL-CUT', 'conc')        # ground beams 300 x 600
    for rr in (23.0, 26.5):                                                   # pile caps + piles beyond (dashed)
        D.add(box(rr - 0.6, 1.9, rr + 0.6, 2.65), 'S-FNDN')
        for dx in (-0.35, 0.35):
            D.add(box(rr + dx - 0.15, 1.15, rr + dx + 0.15, 1.9), 'S-FNDN')
    # U-drain + apron
    D.add(Polygon([(26.75, 3.0), (26.75, 2.62), (27.25, 2.62), (27.25, 3.0), (27.17, 3.0), (27.17, 2.70), (26.83, 2.70), (26.83, 3.0)]), 'A-DETL-CUT', 'conc')
    D.line(26.75, 3.0, 27.25, 3.0, 'A-DETL-FINE')
    D.rect(26.65, 2.95, 26.75, 3.30, 'A-DETL-CUT', 'conc')                    # kerb
    # --- GF wall (GRC sandwich 200) with clerestory, shop store inside
    D.rect(22.9, 3.30, 23.1, 6.00, 'A-DETL-CUT', 'grc')
    D.rect(22.95, 6.00, 23.05, 6.95, 'A-DETL-MED', 'glass')                   # clerestory DGU
    D.rect(22.88, 5.95, 23.12, 6.02, 'A-DETL-MED', 'alu'); D.rect(22.88, 6.95, 23.12, 7.02, 'A-DETL-MED', 'alu')
    D.rect(22.60, 3.30, 22.88, 5.60, 'A-DETL-FINE')                           # shelving (store) beyond
    # --- column F beyond (Ø400 GF, Ø350 L1)
    D.add(box(26.3, 3.30, 26.7, 6.85), 'A-DETL-FINE'); D.add(box(26.325, 7.80, 26.675, und(26.5)), 'A-DETL-FINE')
    # --- L1 floor: slab, beams, edge beam, finishes
    D.rect(21.5, 7.60, 26.65, 7.75, 'A-DETL-CUT', 'conc')
    D.rect(21.5, 7.75, 25.0, 7.80, 'A-DETL-FINE', 'tile'); D.rect(25.0, 7.75, 26.35, 7.79, 'A-DETL-FINE', 'tile')
    D.rect(22.85, 7.00, 23.15, 7.60, 'A-DETL-CUT', 'conc')                    # ring beam E 300 x 750 (to slab top)
    D.rect(26.35, 6.85, 26.65, 7.60, 'A-DETL-CUT', 'conc')                    # edge beam F 300 x 900
    D.add(box(21.5, 7.0, 22.85, 7.6), 'S-BEAM'); D.add(box(23.15, 7.1, 26.35, 7.6), 'S-BEAM')   # radial beams beyond (hidden)
    # verandah soffit (hung perforated panels)
    D.rect(23.1, 6.70, 26.35, 6.73, 'A-DETL-MED', 'alu')
    for rr in (23.6, 24.6, 25.6): D.line(rr, 6.73, rr, 7.10, 'A-DETL-FINE')
    # inner wall of the outer-ring room (R21.5) and the curtain wall at R25
    D.rect(21.5, 7.80, 21.7, 8.95, 'A-DETL-CUT', 'grc')
    D.rect(24.97, 7.80, 25.03, und(25.0) - 0.05, 'A-DETL-MED', 'glass')
    D.rect(24.93, 7.80, 25.07, 7.86, 'A-DETL-MED', 'alu')
    # fin + balustrade on the fin walk
    D.add(box(26.45, 6.85, 27.05, und(26.5)), 'A-DETL-MED')                   # fin (beyond, in elevation)
    D.rect(26.30, 7.80, 26.33, 8.90, 'A-DETL-MED', 'glass'); D.rect(26.27, 8.90, 26.36, 8.95, 'A-DETL-MED', 'alu')
    # --- roof (outer tier): liner deck, insulation, standing seam, purlins, ceiling liner, gutter
    rs = np.linspace(20.9, M.T_OUT[1], 40)
    tp = [(r, float(RG.out_top(P(r, b))) + M.DZ) for r in rs]
    un = [(r, und(r)) for r in rs]
    D.add(Polygon(tp + [(r, z - 0.035) for r, z in tp[::-1]]), 'A-DETL-CUT', 'steel')
    D.add(Polygon([(r, z - 0.035) for r, z in tp] + [(r, z - 0.135) for r, z in tp[::-1]]), 'A-DETL-FINE', 'insul')
    D.add(Polygon([(r, z - 0.135) for r, z in tp] + [(r, z - 0.15) for r, z in tp[::-1]]), 'A-DETL-MED', 'steel')
    for r in np.arange(21.3, 28.0, 1.2):
        z = float(RG.out_top(P(r, b))) + M.DZ - 0.15
        D.rect(r - 0.035, z - 0.2, r + 0.035, z, 'A-DETL-CUT', 'steel')
    D.pline([(r, max(z, und(r))) for r, z in [(r, float(RG.out_top(P(r, b))) + M.DZ - 0.45) for r in rs]], 'A-DETL-MED')
    for r in np.arange(21.0, 28.2, 0.6): pass
    # rafter (beyond) as hidden outline
    D.pline([(r, float(RG.out_top(P(r, b))) + M.DZ - 0.15) for r in rs], 'S-BEAM')
    D.pline([(r, float(RG.out_top(P(r, b))) + M.DZ - 0.556) for r in rs if r < 27.8], 'S-BEAM')
    # gutter at the eave
    re = M.T_OUT[1]; ze = float(RG.out_top(P(re, b))) + M.DZ
    D.add(Polygon([(re - 0.02, ze - 0.05), (re + 0.30, ze - 0.05), (re + 0.30, ze - 0.25), (re + 0.0, ze - 0.25)]), 'A-DETL-CUT')
    D.rect(re - 0.02, ze - 0.50, re + 0.01, ze + 0.0, 'A-DETL-MED', 'alu')    # fascia
    D.flush()
    for i in range(len(zones) - 1):
        D.brk(20.7, 29.6, zones[i][1] + 0.0); D.brk(20.7, 29.6, zones[i + 1][0] + 0.0)
    # levels + dims
    for z, nm in ((GF, 'GF FFL'), (3.0, 'PLATEAU'), (L1, 'L1 FFL'), (top, 'ROOF TOP')):
        D.level(29.65, z, zf(z), nm)
    D.dim(21.5, 7.80, 25.0, 7.80, 8.55); D.dim(25.0, 7.80, 26.5, 7.80, 8.55); D.dim(22.85, 2.65, 23.15, 2.65, 1.45)
    D.dim(23.0, 3.3, 26.5, 3.3, 4.2)
    D.dim(26.5, 6.85, 26.5, 7.75, 26.0, vertical=True); D.dim(23.0, 7.0, 23.0, 7.75, 24.2, vertical=True)
    D.dim(20.95, 7.60, 20.95, 7.75, 21.15, vertical=True)
    D.dim(20.95, 3.10, 20.95, 3.25, 21.15, vertical=True)
    # labels of spaces
    D.text('SHOP STORE', 22.0, 4.1, 2.4); D.text('VERANDAH', 24.8, 4.1, 2.4); D.text('OUTER-RING ROOM', 23.2, 8.55, 2.4)
    D.text('FIN WALK', 25.75, 8.55, 2.2); D.text('OUTER GAP', 21.1, 8.3, 2.0, rot=90)
    # keynotes: (n, x, z) targets, bubbles in a column at x = 30.6
    targets = [(1, 24.0, float(RG.out_top(P(24.0, b))) + M.DZ - 0.01), (2, 25.11, float(RG.out_top(P(25.1, b))) + M.DZ - 0.25),
               (3, 23.0, und(23.0) + 0.0), (4, re + 0.15, ze - 0.15), (5, 26.75, und(26.5) - 0.4), (6, 25.0, 8.7), (7, 26.31, 8.6),
               (8, 24.0, 7.77), (9, 26.5, 7.2), (10, 23.0, 7.3), (11, 22.2, 7.3), (12, 24.6, 6.72), (13, 23.0, 4.0), (14, 23.0, 6.5),
               (15, 26.5, 4.2), (16, 22.0, 3.27), (17, 22.0, 3.15), (18, 26.5, 2.9), (19, 23.0, 2.3), (20, 22.65, 1.5),
               (21, 25.0, 3.27), (22, 27.0, 2.8), (23, 28.6, 3.0)]
    zone_col = {}
    for n, x, z in targets:
        zb = z
        D.key(n, x, z, 30.9 + (0.0 if n % 2 else 0.9), zb)
    return D, top

# =========================================================================================== A-502 truss
TRUSS_NOTES = [
 'TOP CHORD SHS 250 x 250 x 12.5 S355 (COMPRESSION), RESTRAINED AT EACH NODE BY TIES TO THE PLAN-BRACED HALL CEILING AT +11.500',
 'BOTTOM CHORD SHS 250 x 250 x 12.5 S355 (TENSION), CARRIES THE L1 HALL FLOOR EDGE',
 'VERTICALS SHS 150 x 150 x 10 (COMPRESSION, PRATT)',
 'DIAGONALS SHS 150 x 150 x 10 (TENSION, PRATT: SLOPING DOWN TO MID-SPAN)',
 'NODE GUSSET 20 PL S355, FULL-PENETRATION SHOP WELDS, SITE BOLTED SPLICES AT THE QUARTER POINTS',
 'BEARING: 450 x 450 x 30 PL + 4 Nr M24 HOLDING-DOWN BOLTS, 40 NON-SHRINK GROUT; ONE END SLOTTED (THERMAL MOVEMENT)',
 'RC COLUMN Ø400 ON RING F (GRID 10 + 12), PILE CAP 1500 x 1500 BELOW',
 'L1 SLAB 150 RC ON 0.9 PROFILED STEEL DECK + UB 305 x 165 SECONDARY BEAMS INTO THE BOTTOM CHORD',
 'RADIAL CANTILEVER TRUSS (GRID 11) LANDS ON THE MID NODE N2: END PLATE + 8 Nr M24 GR 8.8',
 'FACADE: LOW-E DGU ON THE INSIDE FACE OF THE TRUSS, SO THE BRONZE TRUSS IS SEEN FROM LAMAN TEMU; GLASS ABOVE TO THE ROOF; NO FINS HERE',
 'FIRE: 60 MIN THIN-FILM INTUMESCENT, TOP COAT PVDF BRONZE (THE ONE BRONZE ELEMENT IN THE BUILDING)',
 'PRELIMINARY SIZES: CHORD FORCE ≈ 780 KN (M ≈ 2,650 KNM / 3.45 M LEVER ARM) - C&S ENGINEER TO CONFIRM',
]

def truss_geom():
    L = M.TRUSS['span']; Dp = M.TRUSS['depth']; n = M.TRUSS['panels']
    xs = [L * i / n for i in range(n + 1)]
    return L, Dp, n, xs

def member(D, a, b, w, layer='S-TRUS', mat=None, wall=None):
    a, b = np.asarray(a, float), np.asarray(b, float)
    v = (b - a) / np.linalg.norm(b - a); nn = np.array([-v[1], v[0]]) * w / 2
    D.add(Polygon([a + nn, b + nn, b - nn, a - nn]), layer, mat)
    if wall:
        k = (w / 2 - wall) / (w / 2)
        D.add(LineString([a + nn * k, b + nn * k]), 'S-BEAM'); D.add(LineString([a - nn * k, b - nn * k]), 'S-BEAM')

def truss_elev(msp, ox, oy):
    """1:50 elevation, x along the truss from the grid-10 column (m), z RL"""
    D = Det(msp, (ox, oy), 50, hfac=2.5)
    L, Dp, n, xs = truss_geom()
    zb, zt = FFL['L1'] - 0.15 - 0.125, FFL['L1'] - 0.15 - 0.125 + Dp - 0.25
    zb = FFL['L1'] + 0.125; zt = FFL['L1'] + Dp - 0.125          # chord centrelines (bottom chord at the floor)
    # set-out lines
    D.line(-1.0, zb, L + 1.0, zb, 'A-GRID'); D.line(-1.0, zt, L + 1.0, zt, 'A-GRID')
    for x in xs: D.line(x, zb - 0.6, x, zt + 0.6, 'A-GRID')
    # chords + web
    member(D, (-0.2, zb), (L + 0.2, zb), 0.25); member(D, (-0.2, zt), (L + 0.2, zt), 0.25)
    for x in xs: member(D, (x, zb + 0.125), (x, zt - 0.125), 0.15)
    for i in range(n):
        if i < n / 2: member(D, (xs[i], zt), (xs[i + 1], zb), 0.15)
        else: member(D, (xs[i], zb), (xs[i + 1], zt), 0.15)
    # gussets
    for x in xs:
        for z in (zb, zt):
            D.add(Polygon([(x - 0.32, z - 0.16), (x + 0.32, z - 0.16), (x + 0.32, z + 0.16), (x - 0.32, z + 0.16)]), 'A-DETL-FINE')
    # columns + bearings + slab + plaza below
    for x in (0.0, L):
        D.rect(x - 0.2, FFL['GF'], x + 0.2, zb - 0.165, 'A-DETL-CUT', 'conc')
        D.rect(x - 0.225, zb - 0.165, x + 0.225, zb - 0.125, 'A-DETL-CUT', 'steel')
        D.rect(x - 0.75, FFL['GF'] - 1.2, x + 0.75, FFL['GF'] - 0.35, 'S-FNDN')
    D.rect(-1.0, FFL['L1'] - 0.15 + 0.0, L + 1.0, FFL['L1'], 'A-DETL-MED')        # slab edge beyond the chord (floor)
    D.pline([(-1.6, FFL['GF']), (L + 1.6, FFL['GF'])], 'A-SECT-GRND')
    D.add(Polygon([(-1.6, FFL['GF']), (L + 1.6, FFL['GF']), (L + 1.6, FFL['GF'] - 0.4), (-1.6, FFL['GF'] - 0.4)]), 'A-DETL-FINE', 'earth', outline=False)
    # glazing between members (thin lines) + glass above
    for i in range(n):
        xm = (xs[i] + xs[i + 1]) / 2
        D.line(xm, zb + 0.2, xm, zt - 0.2, 'A-ELEV-GLAZ')
    # radial truss end seen at mid node
    xm = L / 2
    D.add(Polygon([(xm - 0.25, zb - 0.125), (xm + 0.25, zb - 0.125), (xm + 0.25, zb - 1.0), (xm - 0.25, zb - 1.0)]), 'S-TRUS-OVHD')
    # people for scale
    for x in (2.2, 5.6, 9.5, 12.0):
        msp.add_blockref('Z-PERSON-ELEV' if x < 6 else 'Z-PERSON-ELEV2', D.pt(x, FFL['GF']), dxfattribs=dict(layer='Z-PEOP', xscale=1, yscale=1))
    msp.add_blockref('Z-PERSON-ELEV', D.pt(4.0, FFL['L1']), dxfattribs=dict(layer='Z-PEOP'))
    msp.add_blockref('Z-PERSON-SIT', D.pt(10.0, FFL['L1']), dxfattribs=dict(layer='Z-PEOP'))
    D.flush()
    # dims, levels, labels, marks
    D.dim(0.0, zb, L, zb, FFL['GF'] - 1.8)
    for i in range(n): D.dim(xs[i], zt, xs[i + 1], zt, zt + 0.9)
    D.dim(L + 0.3, zb, L + 0.3, zt, L + 1.4, vertical=True)
    D.dim(L + 0.3, FFL['GF'], L + 0.3, FFL['L1'], L + 1.4, vertical=True)
    for z, nm in ((FFL['GF'], 'LAMAN TEMU TOP'), (FFL['L1'], 'L1 FFL'), (FFL['L1'] + Dp, 'TRUSS TOP')):
        D.level(-2.6, z, zf(z), nm)
    D.text('GRID 10', 0.0, zt + 1.6, 2.2); D.text('GRID 12', L, zt + 1.6, 2.2); D.text('GRID 11 (RADIAL TRUSS)', L / 2, zt + 1.6, 2.2)
    D.text('LAMAN TEMU (OPEN TO THE PLAZA)', L / 2, FFL['GF'] + 2.2, 2.4)
    D.text('HALL', L / 2 + 2.5, FFL['L1'] + 2.2, 2.4)
    for nm, x, z in (('N1', 0.0, zb), ('N2', L / 2, zb)):
        r = msp.add_blockref('DETAIL-MARK', D.pt(x + 1.0, z - 1.2), dxfattribs=dict(layer='A-ANNO-SYMB', xscale=50 * 0.8, yscale=50 * 0.8))
        r.add_auto_attribs(dict(ID=nm, SHEET='A-502'))
        msp.add_circle(D.pt(x, z), 0.55 * 1000, dxfattribs=dict(layer='A-ANNO-SYMB', linetype='DASHED'))
    # section mark X-X through the 2nd panel
    xx = (xs[1] + xs[2]) / 2 + 0.6
    msp.add_line(D.pt(xx, zt + 0.5), D.pt(xx, zb - 0.6), dxfattribs=dict(layer='A-ANNO-SYMB', linetype='PHANTOM'))
    for z, rot in ((zt + 0.9, -90), (zb - 1.0, -90)):
        r = msp.add_blockref('SECTION-MARK', D.pt(xx, z), dxfattribs=dict(layer='A-ANNO-SYMB', rotation=rot, xscale=50 * 0.7, yscale=50 * 0.7))
        r.add_auto_attribs(dict(ID='X', SHEET='A-502'))
    keys = [(1, 5.0, zt), (2, 8.5, zb), (3, xs[3], (zb + zt) / 2), (4, (xs[0] + xs[1]) / 2 + 0.3, (zb + zt) / 2 + 0.3), (5, xs[2] + 0.25, zt), (6, L, zb - 0.15),
            (7, L, FFL['GF'] + 1.5), (8, 11.0, FFL['L1'] - 0.07), (9, L / 2, zb - 0.6), (10, (xs[2] + xs[3]) / 2 + 0.6, (zb + zt) / 2 - 0.5), (11, xs[1], zt + 0.05)]
    for n_, x, z in keys:
        D.key(n_, x, z, x + (0.9 if n_ % 2 else -0.9), z + (0.9 if z > zb + 1 else -0.9))
    return D

def truss_xsec(msp, ox, oy):
    """X-X 1:20: across the truss plane (u = horizontal, + = outwards, 0 = truss centreline)"""
    D = Det(msp, (ox, oy), 20)
    zb = FFL['L1'] + 0.125; zt = FFL['L1'] + M.TRUSS['depth'] - 0.125
    # chords (SHS 250x250x12.5 hollow)
    for z in (zb, zt):
        D.add(box(-0.125, z - 0.125, 0.125, z + 0.125).difference(box(-0.1125, z - 0.1125, 0.1125, z + 0.1125)), 'A-DETL-CUT', 'steel')
        D.add(box(-0.1125, z - 0.1125, 0.1125, z + 0.1125), 'A-DETL-FINE')
    # diagonal beyond
    D.add(box(-0.075, zb + 0.125, 0.075, zt - 0.125), 'A-DETL-MED')
    # floor build-up on the inside (u < 0): UB 305 secondary into the bottom chord, deck + slab + tile
    D.rect(-2.4, FFL['L1'] - 0.03, -0.14, FFL['L1'], 'A-DETL-FINE', 'tile')
    D.rect(-2.4, FFL['L1'] - 0.18, -0.14, FFL['L1'] - 0.03, 'A-DETL-CUT', 'conc')
    D.pline([(-2.4, FFL['L1'] - 0.19), (-0.14, FFL['L1'] - 0.19)], 'A-DETL-MED')
    D.add(Polygon([(-2.4, FFL['L1'] - 0.19), (-0.14, FFL['L1'] - 0.19), (-0.14, FFL['L1'] - 0.50), (-2.4, FFL['L1'] - 0.50)]), 'S-BEAM')
    D.rect(-0.14, FFL['L1'] - 0.50, -0.125, FFL['L1'] - 0.03, 'A-DETL-CUT', 'steel')        # fin plate
    # glazing in the truss plane (outer face) + transom at the chords
    D.rect(-0.175, zb + 0.13, -0.145, zt - 0.13, 'A-DETL-MED', 'glass')
    D.rect(-0.20, zb + 0.125, -0.13, zb + 0.20, 'A-DETL-MED', 'alu'); D.rect(-0.20, zt - 0.20, -0.13, zt - 0.125, 'A-DETL-MED', 'alu')
    # ceiling tie + plan bracing at +11.500 (inside)
    D.rect(-2.4, zt - 0.13, -0.125, zt + 0.12, 'S-BEAM')
    D.text('TIE UB 254 x 146 TO THE PLAN-BRACED CEILING', -1.3, zt + 0.35, 2.2)
    # soffit below to the plaza: perforated aluminium on hangers
    D.rect(-2.4, FFL['L1'] - 0.62, 0.3, FFL['L1'] - 0.59, 'A-DETL-MED', 'alu')
    # intumescent coat (outline offset) + bronze PVDF note
    D.flush()
    D.dim(-0.125, zb - 0.125, 0.125, zb - 0.125, zb - 0.45)
    D.dim(0.3, zb, 0.3, zt, 0.75, vertical=True)
    D.dim(-2.6, FFL['L1'] - 0.18, -2.6, FFL['L1'] - 0.03, -2.85, vertical=True)
    D.text('HALL (INSIDE)', -1.3, FFL['L1'] + 1.5, 2.6); D.text('LAMAN TEMU', -1.0, FFL['L1'] - 1.0, 2.6)
    D.text('OUTSIDE', 0.8, FFL['L1'] + 1.5, 2.6, rot=90)
    D.level(0.95, FFL['L1'], zf(FFL['L1']), 'L1 FFL')
    keys = [(1, 0.0, zt + 0.12), (2, 0.0, zb - 0.12), (4, 0.0, (zb + zt) / 2), (8, -1.4, FFL['L1'] - 0.1), (10, -0.16, (zb + zt) / 2 + 0.4), (11, 0.125, zt - 0.05)]
    for n_, x, z in keys: D.key(n_, x, z, x + (0.7 if x >= 0 else -0.5), z + 0.25)
    return D

def node_n1(msp, ox, oy):
    """N1 1:10: support node on the grid-10 column"""
    D = Det(msp, (ox, oy), 10)
    zb = 0.0
    member(D, (-0.25, zb), (1.3, zb), 0.25, 'A-DETL-CUT', None, wall=0.0125)
    member(D, (0.0, zb + 0.125), (0.0, 1.2), 0.15, 'A-DETL-CUT', None, wall=0.010)
    ang = math.atan2(M.TRUSS['depth'] - 0.25, M.TRUSS['span'] / 4)
    member(D, (0.0, 0.0), (1.25 * math.cos(-ang) * 0 + 0.95, 0.95 * math.tan(ang) * 0 + 0.0), 0.0) if False else None
    member(D, (0.06, 0.06), (0.06 + 1.1 * math.cos(ang), 0.06 + 1.1 * math.sin(ang)), 0.15, 'A-DETL-MED', None, wall=0.010)
    a = math.atan2(M.TRUSS['depth'] - 0.25, M.TRUSS['span'] / 4); L = 1.3
    member(D, (0.0, zb), (L * math.cos(a) * 0.0 + 0.0, 0.0), 0.0) if False else None
    member(D, (0.0, M.TRUSS['depth'] - 0.25), (M.TRUSS['span'] / 4, 0.0), 0.15, 'A-DETL-MED') if False else None
    # gusset plate
    D.add(Polygon([(-0.18, -0.10), (0.55, -0.10), (0.55, 0.12), (0.10, 0.55), (-0.18, 0.55)]), 'A-DETL-MED')
    # bearing plate, grout, column head, HD bolts, slotted note
    D.rect(-0.225, -0.165, 0.225, -0.135, 'A-DETL-CUT', 'steel')
    D.rect(-0.225, -0.205, 0.225, -0.165, 'A-DETL-FINE', 'grout')
    D.rect(-0.2, -1.0, 0.2, -0.205, 'A-DETL-CUT', 'conc')
    for x in (-0.13, 0.13):
        D.line(x, -0.62, x, -0.10, 'A-DETL-MED'); D.rect(x - 0.025, -0.11, x + 0.025, -0.08, 'A-DETL-MED')
    for x in (0.12, 0.30, 0.48):
        D.add(Point(x, 0.0).buffer(0.012), 'A-DETL-MED')
    D.flush()
    D.dim(-0.225, -0.165, 0.225, -0.165, -1.15)
    D.dim(0.3, -0.205, 0.3, -0.135, 0.5, vertical=True)
    D.text('N1 · SUPPORT NODE ON THE COLUMN (GRID 10)', 0.4, 1.45, 2.8, style='TT-BOLD')
    for n_, x, z in ((1, 0.8, 0.12), (3, 0.0, 0.9), (5, 0.4, 0.3), (6, 0.0, -0.15), (7, 0.0, -0.7)):
        D.key(n_, x, z, x + 0.55, z + 0.15)
    return D

def node_n2(msp, ox, oy):
    """N2 1:10: mid bottom node where the radial cantilever truss lands (looking along the facade truss)"""
    D = Det(msp, (ox, oy), 10)
    # facade truss bottom chord in section (SHS 250) + vertical above
    D.add(box(-0.125, -0.125, 0.125, 0.125).difference(box(-0.1125, -0.1125, 0.1125, 0.1125)), 'A-DETL-CUT', 'steel')
    D.add(box(-0.075, 0.125, 0.075, 0.9), 'A-DETL-MED')
    # radial truss top chord (SHS 200) coming in from the left (inside), end plate + bolts
    D.add(box(-1.3, -0.08, -0.155, 0.12).difference(box(-1.3, -0.07, -0.165, 0.11)), 'A-DETL-CUT', 'steel')
    D.rect(-0.155, -0.22, -0.125, 0.24, 'A-DETL-CUT', 'steel')
    for z in (-0.17, -0.06, 0.07, 0.19):
        D.line(-0.20, z, -0.08, z, 'A-DETL-MED')
    # radial truss continues outwards under the deck (to the right)
    D.add(box(0.125, -0.08, 1.3, 0.12).difference(box(0.165, -0.07, 1.3, 0.11)), 'A-DETL-CUT', 'steel')
    D.rect(0.125, -0.22, 0.155, 0.24, 'A-DETL-CUT', 'steel')
    for z in (-0.17, -0.06, 0.07, 0.19):
        D.line(0.08, z, 0.20, z, 'A-DETL-MED')
    D.add(LineString([(-1.3, -0.08), (-0.6, -0.9)]), 'S-TRUS'); D.add(LineString([(1.3, -0.08), (0.6, -0.7)]), 'S-TRUS')
    # deck slab over
    D.rect(-1.3, 0.155, 1.3, 0.305, 'A-DETL-CUT', 'conc'); D.rect(-1.3, 0.305, 1.3, 0.335, 'A-DETL-FINE', 'tile')
    D.flush()
    D.text('N2 · MID NODE: RADIAL TRUSS ON THE FACADE TRUSS', 0.0, 1.15, 2.8, style='TT-BOLD')
    D.dim(-0.125, -0.125, 0.125, -0.125, -0.45)
    for n_, x, z in ((2, 0.0, -0.12), (9, -0.14, 0.2), (8, -0.8, 0.23)):
        D.key(n_, x, z, x + 0.4, z + 0.45)
    D.text('INSIDE (HALL)', -0.8, -0.6, 2.4); D.text('OUTSIDE (ANJUNG TEMU)', 0.8, -0.6, 2.4)
    return D

def key_plan(msp, ox, oy):
    """1:500 key plan: building outline, truss + radial trusses in bronze, X-X mark"""
    s = 500
    def pt(p): return (ox + (p[0] - C[0]) * 1000, oy + (p[1] - C[1]) * 1000)
    for r in (M.R_COURT, M.R_GF, M.R_OR1, M.T_OUT[1]):
        msp.add_circle(pt(C), r * 1000, dxfattribs=dict(layer='A-DETL-FINE'))
    msp.add_line(pt(M.TRUSS['p0']), pt(M.TRUSS['p1']), dxfattribs=dict(layer='S-TRUS', lineweight=100))
    for b in M.RADIAL_TRUSSES: msp.add_line(pt(P(RING['C'], b)), pt(P(M.R_DECK, b)), dxfattribs=dict(layer='S-TRUS', lineweight=50))
    msp.add_lwpolyline([pt(P(M.R_DECK, b)) for b in np.linspace(g(9), g(11), 30)], dxfattribs=dict(layer='A-DETL-FINE'))
    for b in (g(9), g(10), g(11)):
        q = P(M.R_DECK + 3.0, b); r = msp.add_blockref('GRID-BUBBLE', pt(q), dxfattribs=dict(layer='A-GRID-IDEN', xscale=s * 0.5, yscale=s * 0.5))
        r.add_auto_attribs(dict(GRID=str(M.grid_no(b))))
    xm = (M.TRUSS['p0'] + M.TRUSS['p1']) / 2; tv = (M.TRUSS['p1'] - M.TRUSS['p0']) / M.TRUSS['span']
    q0 = M.TRUSS['p0'] + tv * (M.TRUSS['span'] * 0.375 + 0.6); nv = np.array([-tv[1], tv[0]])
    msp.add_line(pt(q0 + nv * 4.0), pt(q0 - nv * 4.0), dxfattribs=dict(layer='A-ANNO-SYMB', linetype='PHANTOM'))
    text(msp, 'X', pt(q0 + nv * 5.5), 2.6 * s, 'A-ANNO-SYMB', style='TT-BOLD')
    msp.add_blockref('NORTH', (ox - 28000, oy + 24000), dxfattribs=dict(layer='A-ANNO-SYMB', xscale=s * 0.6, yscale=s * 0.6))
    text(msp, 'THE ONE MEDIUM SPAN: 13.7 M FACADE TRUSS + 3 RADIAL CANTILEVER TRUSSES', (ox, oy - 37000), 2.4 * s, 'A-ANNO-TEXT')

def run():
    M.build()
    # ---- A-501
    doc = K.new_doc(); msp = doc.modelspace()
    D, top = f2r(msp)
    lay = K.sheet(doc, 'A-501', 'A1', 'FOUNDATION TO ROOF', 'TYPICAL OUTER BAY (GRID 23-24) · WITH BREAK LINES', '1:20 @ A1', 'A-501')
    vw, vh = 560.0, 500.0
    K.viewport(lay, 26 + vw / 2, 594 - 12 - vh / 2, vw, vh, (21.0 + 0.5 * vw * 20 / 1000) * 1000, (0.5 * vh * 20 / 1000 - 0.25) * 1000, 20)
    K.dwg_title(lay, (34, 62), '1', 'A-501', 'FOUNDATION TO ROOF', 'SCALE 1:20 · KEYNOTES 1-23 →')
    x0 = 26 + vw + 12; y = 584 - 12
    text(lay, 'KEYNOTES', (x0, y), 3.5, align='LEFT', style='TT-BOLD'); y -= 8
    for i, n in enumerate(F2R_NOTES):
        lay.add_circle((x0 + 2.6, y - 1.0), 2.6, dxfattribs=dict(layer='A-ANNO-NOTE'))
        text(lay, str(i + 1), (x0 + 2.6, y - 1.0), 2.2, 'A-ANNO-NOTE', style='TT-BOLD')
        mtext(lay, n, (x0 + 7.5, y + 0.6), 2.0, width=200, layer='A-ANNO-TEXT', attach=7); y -= 11.5 if len(n) < 95 else 14.5
    y -= 4
    mtext(lay, 'STRUCTURE (AFTER THE CRIT 2 COMMENT): SLAB 150 RC (WAS 250), BEAMS DEEPER: RADIAL 300 x 600, RING 300 x 750, EDGE 300 x 900 (≈ SPAN / 10-12).',
          (x0, y), 2.2, width=205, layer='A-ANNO-NOTE', attach=7)
    doc.set_modelspace_vport(height=12000, center=(25000, 4000))
    p = os.path.join(OUT, 'TT4-A-501-FOUNDATION-TO-ROOF.dxf'); doc.saveas(p); print('wrote', p)
    # ---- A-502
    doc = K.new_doc(); msp = doc.modelspace()
    truss_elev(msp, 0.0, 0.0)
    truss_xsec(msp, 40000.0, 0.0)
    node_n1(msp, 60000.0, 20000.0)
    node_n2(msp, 80000.0, 20000.0)
    key_plan(msp, 120000.0, 20000.0)
    lay = K.sheet(doc, 'A-502', 'A1', 'LAMAN TEMU TRUSS (MEDIUM SPAN)', 'ELEVATION 1:50 · X-X 1:20 · NODES 1:10 · KEY PLAN 1:500', 'AS SHOWN @ A1', 'A-502')
    # elevation 1:50 (top-left), key plan 1:500 (top-right), X-X 1:20 (bottom-left), N1 + N2 1:10 (bottom)
    K.viewport(lay, 26 + 205, 594 - 12 - 120, 410, 236, (M.TRUSS['span'] / 2 - 0.3) * 1000, (FFL['L1'] - 0.3) * 1000 + 0, 50)
    K.dwg_title(lay, (34, 594 - 12 - 236 + 4), '1', 'A-502', 'TRUSS ELEVATION', 'SCALE 1:50 · LOOKING FROM LAMAN TEMU (OUTSIDE)')
    K.viewport(lay, 26 + 410 + 8 + 100, 594 - 12 - 92, 200, 180, 120000.0, 18000.0, 500)
    K.dwg_title(lay, (26 + 410 + 14, 594 - 12 - 180 + 2), '2', 'A-502', 'KEY PLAN', 'SCALE 1:500')
    K.viewport(lay, 26 + 85, 62 + 30 + 120, 170, 270, 40000.0 - 0.9 * 1000, (FFL['L1'] + 1.6) * 1000, 20)
    K.dwg_title(lay, (30, 66), 'X', 'A-502', 'SECTION X-X', 'SCALE 1:20')
    K.viewport(lay, 26 + 170 + 8 + 140, 62 + 30 + 110, 280, 260, 60000.0 + 0.45 * 1000, 20000.0 + 0.25 * 1000, 10)
    K.dwg_title(lay, (26 + 170 + 14, 66), 'N1', 'A-502', 'SUPPORT NODE', 'SCALE 1:10')
    K.viewport(lay, 26 + 170 + 8 + 280 + 8 + 130, 62 + 30 + 110, 260, 260, 80000.0, 20000.0 + 0.2 * 1000, 10)
    K.dwg_title(lay, (26 + 170 + 8 + 280 + 14, 66), 'N2', 'A-502', 'MID NODE', 'SCALE 1:10')
    x0 = 26 + 410 + 8 + 200 + 10; y = 584 - 12
    text(lay, 'KEYNOTES', (x0, y), 3.5, align='LEFT', style='TT-BOLD'); y -= 7
    for i, n in enumerate(TRUSS_NOTES):
        lay.add_circle((x0 + 2.4, y - 1.0), 2.4, dxfattribs=dict(layer='A-ANNO-NOTE'))
        text(lay, str(i + 1), (x0 + 2.4, y - 1.0), 2.0, 'A-ANNO-NOTE', style='TT-BOLD')
        mtext(lay, n, (x0 + 7.0, y + 0.6), 1.8, width=128, layer='A-ANNO-TEXT', attach=7); y -= 13
    doc.set_modelspace_vport(height=30000, center=(20000, 8000))
    p = os.path.join(OUT, 'TT4-A-502-LAMAN-TEMU-TRUSS.dxf'); doc.saveas(p); print('wrote', p)

if __name__ == '__main__':
    run()

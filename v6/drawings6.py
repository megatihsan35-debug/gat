"""v6 sections, elevations, structure, wall section and site plan -> DXF (mm, AIA layers, A1/A2 layouts at TRUE scale).
Sections and elevations are cut / projected from the 3D model (model6) with the z-buffer engine in proj6, so the CAD set
and the SketchUp model are the same building.  usage: python3 drawings6.py [A-201 A-301 A-401 A-501 A-001]"""
import os, sys, math, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, trimesh, shapely, shapely.affinity, cv2
from shapely.geometry import LineString, MultiLineString, Polygon, MultiPolygon, Point, box
from shapely.ops import unary_union, linemerge
import plan6 as M, model6 as X, proj6 as PJ, cad6 as K, site6 as ST, plans6 as PL
from cad6 import text, mtext, add_poly, draw_shape, mm
OUT = os.path.join(HERE, 'out', 'cad'); os.makedirs(OUT, exist_ok=True)
C = M.C; P = M.P

# ------------------------------------------------------------------------------------------------ model -> items
NOT_DRAWN = {'A-FURN', 'Z-PEOP', 'L-PLNT', 'Z-VEHC', 'P-FIXT'}
def all_meshes(levels=('SITE', 'GF', 'L1', 'ROOF'), skip=(), inst_layers=('A-DOOR', 'A-FINS')):
    out = []
    for lv in levels:
        for lay, mats in X.MESH[lv].items():
            if lay in skip: continue
            for mat, ms in mats.items():
                for m in ms:
                    if m is not None and len(m.faces): out.append((m, (lv, lay, str(mat))))
        for lay, its in X.INST[lv].items():
            if lay not in inst_layers or lay in skip: continue
            for comp, Tm in its:
                for pm, mat in X.LIB[comp]:
                    q = pm.copy(); q.apply_transform(Tm); out.append((q, (lv, lay, str(mat))))
    return out

_BUILT = False
def ensure_model():
    global _BUILT
    if not _BUILT:
        X.build(with_site=True); _BUILT = True

# ------------------------------------------------------------------------------------------------ DXF helpers
def to_mm(g, ox, oy): return shapely.affinity.affine_transform(g, [1000, 0, 0, 1000, ox * 1000, oy * 1000])
def add_lines(msp, g, layer, ox, oy, **kw):
    if g is None or g.is_empty: return
    for l in getattr(g, 'geoms', [g]):
        if l.geom_type == 'LineString':
            pts = [((x + ox) * 1000, (y + oy) * 1000) for x, y in l.coords]
            if len(pts) == 2: msp.add_line(pts[0], pts[1], dxfattribs=dict(layer=layer, **kw))
            elif len(pts) > 2: msp.add_lwpolyline(pts, dxfattribs=dict(layer=layer, **kw))
        elif l.geom_type in ('MultiLineString', 'GeometryCollection'): add_lines(msp, l, layer, ox, oy, **kw)
        elif l.geom_type in ('Polygon', 'MultiPolygon'): add_lines(msp, l.boundary, layer, ox, oy, **kw)
def add_area(msp, g, layer, hatch_layer, ox, oy, pattern='SOLID', pscale=1.0, color=None, outline=True):
    if g is None or g.is_empty: return
    for p in getattr(g, 'geoms', [g]):
        if p.geom_type != 'Polygon' or p.area < 1e-6: continue
        draw_shape(msp, to_mm(p, ox, oy), layer, scale=1.0, hatch=True, hatch_layer=hatch_layer, pattern=pattern, pscale=pscale, color=color, outline=outline)
def level_mark(msp, u, z, level, name, ox, oy, scale):
    r = msp.add_blockref('LEVEL-SECT', ((u + ox) * 1000, (z + oy) * 1000), dxfattribs=dict(layer='A-FLOR-LEVL', xscale=scale, yscale=scale))
    r.add_auto_attribs(dict(LEVEL=level, NAME=name))
    return r
def zfmt(z): return f'{z:+.3f}'
def leader(msp, p, q, label, ox, oy, scale, width=60.0, layer='A-ANNO-NOTE', left=False):
    """arrow from the text point q to the target p (metres); text left-aligned at q (right-aligned when left=True)"""
    a = np.array([(p[0] + ox) * 1000, (p[1] + oy) * 1000]); b = np.array([(q[0] + ox) * 1000, (q[1] + oy) * 1000])
    k = b + np.array([(3.0 if left else -3.0) * scale, 0])
    msp.add_lwpolyline([tuple(b), tuple(k), tuple(a)], dxfattribs=dict(layer=layer))
    v = (a - k) / max(np.linalg.norm(a - k), 1e-6); n = np.array([-v[1], v[0]])
    msp.add_solid([tuple(a), tuple(a - v * 2.2 * scale + n * 0.6 * scale), tuple(a - v * 2.2 * scale - n * 0.6 * scale)], dxfattribs=dict(layer=layer))
    mtext(msp, label, (b[0] + (-1.0 if left else 1.0) * scale, b[1]), 1.9 * scale, width=width * scale, layer='A-ANNO-TEXT', attach=6 if left else 4)

# ------------------------------------------------------------------------------------------------ sections
CUT_PAT = {'S-SLAB': 'ANSI31', 'S-BEAM': 'ANSI31', 'S-COLS': 'ANSI31', 'S-CORE': 'ANSI31', 'A-WALL': 'ANSI37'}
SITE_MATS = ('Grass', 'Asphalt', 'Paving', 'Paving-Dark', 'OKU-Blue', 'Road-Marking')
def ground_profile(us, lines):
    z = np.full(len(us), np.nan)
    for g in lines:
        for l in getattr(g, 'geoms', [g]):
            if l.geom_type != 'LineString': continue
            c = np.array(l.coords)
            for a, b in zip(c[:-1], c[1:]):
                lo, hi = min(a[0], b[0]), max(a[0], b[0])
                if hi - lo < 1e-6: continue
                k = (us >= lo) & (us <= hi)
                z[k] = np.fmax(z[k], a[1] + (b[1] - a[1]) * (us[k] - a[0]) / (b[0] - a[0]))
    return z

def draw_section(msp, b, ox, oy, scale=200, win=(-46.0, 46.0, -1.0, 32.0), beyond=90.0, res=0.012, band=3.0):
    """section through C along bearing b (bearing b to the right), looking along -tdir(b). win = (u0, u1, w0, w1) metres"""
    v = -M.tdir(b); u0, u1, w0, w1 = win
    view = PJ.View(C, v, dmin=0.0, dmax=beyond)
    meshes = all_meshes(skip=NOT_DRAWN | {'C-BLDG'})
    t0 = time.time()
    meshes = [(m, t) for m, t in meshes if t[2] != 'Water-Fall']
    cuts = PJ.cut(view, meshes)
    site_lines, poche = [], []
    for g, tag, ln in cuts:
        lv, lay, mat = tag
        if lv == 'SITE':
            if g is not None: site_lines.append(g.boundary)
            if ln is not None: site_lines.append(ln)
            continue
        if g is not None: poche.append((g, tag))
    sc = PJ.Scene(view, [(m, t, True, 22.0 if t[0] == 'SITE' else None) for m, t in meshes], res=res, box=(u0 - 2, u1 + 2, w0 - 1, w1 + 1))
    L = sc.lines()
    us = np.linspace(u0, u1, int((u1 - u0) / 0.05) + 1)
    zg = ground_profile(us, site_lines)
    for i, u in enumerate(us):
        if np.isnan(zg[i]): zg[i] = ST.ground_z(*(C + view.e[:2] * u))
    prof = LineString(list(zip(us, zg)))
    ground = Polygon(list(zip(us, zg)) + [(u, z - band) for u, z in zip(us[::-1], zg[::-1])]).buffer(0)
    bld = unary_union([g for g, tag in poche]) if poche else Polygon()
    clip = box(u0, w0 - 8, u1, w1)
    ground_cut = ground.difference(bld.buffer(0.003)).intersection(clip)
    below = Polygon(list(zip(us, zg)) + [(u1, w0 - 9), (u0, w0 - 9)]).buffer(0)
    for g, tag in poche:
        lv, lay, mat = tag
        g = g.intersection(clip)
        if g.is_empty: continue
        if lay in ('A-GLAZ', 'A-ROOF-GLAZ', 'A-DOOR') or mat in ('Glass', 'Glass-Balustrade'):
            add_area(msp, g, 'A-SECT-MBND', 'A-SECT-PATT', ox, oy, pattern='SOLID', color=4); continue
        if lay == 'L-WATR':
            if mat == 'Water': add_area(msp, g, 'L-WATR', 'L-WATR', ox, oy, pattern='SOLID', color=151)
            else: add_area(msp, g, 'A-SECT-CUT', 'A-SECT-PATT', ox, oy, pattern='ANSI31', pscale=0.35 * scale)
            continue
        if lay in CUT_PAT and mat != 'Steel-Dark':
            add_area(msp, g, 'A-SECT-CUT', 'A-SECT-PATT', ox, oy, pattern=CUT_PAT[lay], pscale=0.35 * scale)
        else:
            add_area(msp, g, 'A-SECT-CUT', 'A-SECT-PATT', ox, oy, pattern='SOLID', color=250 if lay == 'A-FLOR' else 7)
    add_area(msp, ground_cut, 'A-SECT-PATT', 'A-SECT-PATT', ox, oy, pattern='EARTH', pscale=0.6 * scale, color=8, outline=False)
    add_lines(msp, prof.difference(bld.buffer(0.01)).intersection(clip), 'A-SECT-GRND', ox, oy)
    mask = bld.buffer(0.01).union(below)
    for tag, segs in L.items():
        lv, lay, mat = tag
        g = PJ.merge_segments(segs).intersection(clip).difference(mask)
        if lv == 'SITE': layer = 'A-SECT-CNTX'
        elif lay in ('A-GLAZ', 'A-ROOF-GLAZ') or mat in ('Glass', 'Glass-Balustrade'): layer = 'A-ELEV-GLAZ'
        else: layer = 'A-SECT-BYND'
        add_lines(msp, g, layer, ox, oy)
    # rain vortex: the water curtain R2.42 from the oculus to the pool (cut), two dashed lines
    zt = M.Z_OC - 0.35; zb = M.FFL['GF'] - 0.10
    for s in (-1, 1):
        u = s * 2.42
        if u0 < u < u1:
            msp.add_line(((u + ox) * 1000, (zb + oy) * 1000), ((u + ox) * 1000, (zt + oy) * 1000), dxfattribs=dict(layer='L-WATR', linetype='DASHED', ltscale=scale / 50))
    if u0 < 0 < u1:
        mtext(msp, 'RAIN VORTEX\\PWATER CURTAIN FROM THE OCULUS Ø5.0\\PINTO THE COURT POOL Ø6.0', ((ox) * 1000, (oy + M.FFL['L1'] + 3.6) * 1000), 1.5 * scale, width=4.6 * 1000, layer='A-AREA-IDEN')
    print(f'  section {b:.1f}: {len(poche)} cut parts, {sum(len(s) for s in L.values())} segments, {time.time() - t0:.1f}s')
    return view, prof, bld

def room_labels(msp, view, ox, oy, scale, win):
    u0, u1 = win[0], win[1]
    line = LineString([C + view.e[:2] * u0, C + view.e[:2] * u1]); done = []
    for r in M.ROOMS:
        g = r['poly'].intersection(line)
        if g.is_empty or g.length < 1.2: continue
        mid = g.interpolate(0.5, normalized=True)
        u = float((np.array(mid.coords[0]) - C) @ view.e[:2])
        z = M.FFL[r['fl']] + (1.4 if r['fl'] == 'GF' else 1.6)
        if any(abs(u - a) < 2.0 and abs(z - c) < 1 for a, c in done): continue
        done.append((u, z))
        nm = (r['key'] + ' ' + r['name']).upper() if r['kind'] != 'passage' else r['name'].upper()
        mtext(msp, nm, ((u + ox) * 1000, (z + oy) * 1000), 1.6 * scale, width=max(g.length - 0.3, 1.6) * 1000, layer='A-AREA-IDEN', attach=5)

def gate_at(b):
    for nm, k in M.GATES.items():
        if abs(((M.bc(k) - b) + 180) % 360 - 180) < 7.6: return nm
    return None

def section_annot(msp, view, b, ox, oy, scale=200, win=(-46.0, 46.0, -1.0, 32.0)):
    u0, u1, w0, w1 = win; s = scale / 1000.0
    for nm, r in M.RING.items():
        for sgn in (-1, 1):
            u = sgn * r
            if not (u0 < u < u1): continue
            msp.add_line(((u + ox) * 1000, (oy + 3.0) * 1000), ((u + ox) * 1000, (oy + w1 - 1.0) * 1000), dxfattribs=dict(layer='A-GRID'))
            ref = msp.add_blockref('GRID-BUBBLE', ((u + ox) * 1000, (oy + w1 - 1.0 + 4 * s) * 1000), dxfattribs=dict(layer='A-GRID-IDEN', xscale=scale, yscale=scale))
            ref.add_auto_attribs(dict(GRID=nm))
    if u0 < 0 < u1:
        msp.add_line(((ox) * 1000, (oy + 3.0) * 1000), ((ox) * 1000, (oy + w1 + 1.0) * 1000), dxfattribs=dict(layer='A-GRID'))
        text(msp, 'C · COURT CENTRE', ((ox) * 1000, (oy + w1 + 1.0 + 3 * s) * 1000), 2.2 * scale, 'A-GRID-IDEN')
    y = oy + w1 - 3.0
    for sgn in (-1, 1):
        a, c_ = sgn * M.RING['A'], sgn * M.RING['B']
        if not (u0 < min(a, c_) and max(a, c_) < u1): continue
        d = msp.add_linear_dim(base=(((a + c_) / 2 + ox) * 1000, y * 1000), p1=((a + ox) * 1000, y * 1000), p2=((c_ + ox) * 1000, y * 1000), dimstyle=f'TT-{scale}', dxfattribs=dict(layer='A-ANNO-DIMS'))
        d.render()
    xr = M.R_EDGE + 4.0
    zs = [(M.FFL['GF'], 'GF FFL'), (M.FFL['L1'], 'L1 FFL'), (float(M.out_top(b)), 'OUTER TIER TOP'), (float(M.mid_top(b)), 'MIDDLE TIER TOP'),
          (float(M.fun_top(M.R_FUN, b)), 'FUNNEL RIM'), (M.Z_OC, 'OCULUS RIM')]
    last = -99
    for z, lab in sorted(zs):
        x_ = xr + (11.0 if z - last < 1.2 else 0.0); level_mark(msp, x_, z, zfmt(z), lab, ox, oy, scale)
        if x_ == xr: last = z
    for sgn, bb in ((1, b), (-1, (b + 180) % 360)):
        nm = gate_at(bb)
        lab = f'{nm} GATE SIDE' if nm else f'BEARING {bb:.1f}°'
        text(msp, lab, ((sgn * (abs(u1 if sgn > 0 else u0) - 8) + ox) * 1000, (oy + w0 - 3.2) * 1000), 2.5 * scale, 'A-ANNO-TEXT')

SECS = {'A': (M.bc(10), 'LAMAN TEMU + HALL (GRID 11) <-> RECEPTION (GRID 23)'), 'B': (M.bc(4), 'CORE A (GRID 5) <-> TENGAH GATE + FAMILY (GRID 17)')}
def sheet_A201():
    doc = K.new_doc(); msp = doc.modelspace()
    win = (-46.0, 46.0, -1.0, 30.0); scale = 200
    lay = K.sheet(doc, 'A-201', 'A1', 'SECTIONS A-A + B-B', 'CUT FROM THE 3D MODEL (SAME AS THE SKETCHUP FILE)', '1:200 @ A1', 'A-201')
    for i, (nm, (b, desc)) in enumerate(SECS.items()):
        ox, oy = 0.0, -60.0 * i
        view, prof, bld = draw_section(msp, b, ox, oy, scale, win)
        section_annot(msp, view, b, ox, oy, scale, win); room_labels(msp, view, ox, oy, scale, win)
        cx, cy = 30 + 400, 594 - 22 - 125 - 255 * i
        K.viewport(lay, cx, cy, 790, 245, (ox + 6.0) * 1000, (oy + 12.5) * 1000, scale)
        K.dwg_title(lay, (40, cy - 112), nm, 'A-201', f'SECTION {nm}-{nm} · {desc}', 'SCALE 1:200')
    doc.set_modelspace_vport(height=120000, center=(0, -30000))
    return doc

# ------------------------------------------------------------------------------------------------ elevations
ELEVS = [('SOUTH', (0.0, 1.0), 'FROM JALAN TOK MUDA AWANG NGAH (MAIN ROAD)'), ('EAST', (-1.0, 0.0), 'FROM JALAN IBRAHIM'),
         ('NORTH', (0.0, -1.0), 'FROM THE NORTH LANE'), ('WEST', (1.0, 0.0), 'FROM THE WEST LANE (VEHICLE ENTRY)')]
def silhouette(view, meshes, res, bx_):
    sc = PJ.Scene(view, [(m, t, False) for m, t in meshes], res=res, box=bx_)
    mask = np.isfinite(sc.zb).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    u0, _, w0, _ = bx_; polys = []
    for c in cs:
        if len(c) < 3: continue
        p = Polygon([(u0 + (x + 0.5) * res, w0 + (y + 0.5) * res) for x, y in c[:, 0, :]]).buffer(0)
        if p.area > 0.5: polys.append(p.simplify(res * 1.5))
    return unary_union(polys)

def draw_elevation(msp, v, ox, oy, scale=200, front=34.0, win=(-40.0, 40.0, -1.0, 30.0), res=0.012):
    v = np.array(v); u0, u1, w0, w1 = win
    view = PJ.View(C - v * front, v, dmin=0.0, dmax=200.0)
    meshes = [(m, t) for m, t in all_meshes(skip=NOT_DRAWN | {'C-BLDG'}) if t[2] != 'Water-Fall']
    t0 = time.time()
    bx_ = (u0 - 2, u1 + 2, w0 - 6, w1 + 1)
    sc = PJ.Scene(view, [(m, t, True, front + 30.0 if t[0] == 'SITE' else None) for m, t in meshes], res=res, box=bx_)
    L = sc.lines()
    cuts = PJ.cut(view, [(m, t) for m, t in meshes if t[0] == 'SITE'])
    gl = []
    for g, tag, ln in cuts:
        if g is not None: gl.append(g.boundary)
        if ln is not None: gl.append(ln)
    us = np.linspace(u0, u1, int((u1 - u0) / 0.05) + 1)
    zg = ground_profile(us, gl)
    for i, u in enumerate(us):
        if np.isnan(zg[i]): zg[i] = ST.ground_z(*(view.O[:2] + view.e[:2] * u))
    prof = LineString(list(zip(us, zg)))
    ground = Polygon(list(zip(us, zg)) + [(u, z - 2.0) for u, z in zip(us[::-1], zg[::-1])]).buffer(0)
    below = Polygon(list(zip(us, zg)) + [(u1, w0 - 9), (u0, w0 - 9)]).buffer(0)
    clip = box(u0, w0 - 9, u1, w1)
    sil = silhouette(view, [(m, t) for m, t in meshes if t[0] != 'SITE'], res, bx_).difference(below)
    add_area(msp, ground.intersection(clip), 'A-SECT-PATT', 'A-SECT-PATT', ox, oy, pattern='EARTH', pscale=0.6 * scale, color=8, outline=False)
    add_lines(msp, prof.intersection(clip), 'A-SECT-GRND', ox, oy)
    for tag, segs in L.items():
        lv, lay, mat = tag
        g = PJ.merge_segments(segs).intersection(clip).difference(below)
        if lv == 'SITE': layer = 'A-SECT-CNTX'
        elif lay in ('A-GLAZ', 'A-ROOF-GLAZ') or mat in ('Glass', 'Glass-Balustrade'): layer = 'A-ELEV-GLAZ'
        elif lay in ('A-ROOF', 'S-SLAB') and mat != 'Fin-Bronze': layer = 'A-SECT-MBND'
        else: layer = 'A-ELEV-FINE'
        add_lines(msp, g, layer, ox, oy)
    add_lines(msp, sil.boundary.intersection(clip), 'A-ELEV-OTLN', ox, oy)
    print(f'  elevation {tuple(v)}: {sum(len(s) for s in L.values())} segments, {time.time() - t0:.1f}s')
    return view, prof

def elev_annot(msp, view, ox, oy, scale, win, prof):
    u0, u1, w0, w1 = win
    xr = M.R_EDGE + 5.0
    zmax_o = max(float(M.out_top(b)) for b in range(360)); zmax_f = max(float(M.fun_top(M.R_FUN, b)) for b in range(360))
    for z, lab in ((M.FFL['GF'], 'GF FFL'), (M.FFL['L1'], 'L1 FFL'), (zmax_o, 'OUTER TIER HIGH (WAVE CREST)'), (zmax_f, 'FUNNEL RIM HIGH')):
        level_mark(msp, xr, z, zfmt(z), lab, ox, oy, scale)
    pc = np.array(prof.coords)
    for nm, k in M.GATES.items():
        b = M.bc(k)
        if M.d(b) @ view.v[:2] > -0.35: continue
        u = float((P(M.R_EDGE, b) - view.O[:2]) @ view.e[:2])
        if not (u0 + 3 < u < u1 - 3): continue
        z = float(np.interp(u, pc[:, 0], pc[:, 1]))
        text(msp, f'{nm} GATE', ((u + ox) * 1000, (min(z, M.FFL['GF']) - 3.0 + oy) * 1000), 2.5 * scale, 'A-ANNO-TEXT')

def sheet_A301():
    doc = K.new_doc(); msp = doc.modelspace()
    win = (-40.0, 40.0, -1.0, 29.0); scale = 200
    lay = K.sheet(doc, 'A-301', 'A1', 'ELEVATIONS', 'PROJECTED FROM THE 3D MODEL (HIDDEN LINES REMOVED)', '1:200 @ A1', 'A-301')
    for i, (nm, v, desc) in enumerate(ELEVS):
        ox, oy = 100.0 * (i % 2), -50.0 * (i // 2)
        view, prof = draw_elevation(msp, v, ox, oy, scale, win=win)
        elev_annot(msp, view, ox, oy, scale, win, prof)
        cx = 30 + 200 + 400 * (i % 2); cy = 594 - 20 - 120 - 255 * (i // 2)
        K.viewport(lay, cx, cy, 395, 235, (ox + 4.0) * 1000, (oy + 12.0) * 1000, scale)
        K.dwg_title(lay, (cx - 190, cy - 108), str(i + 1), 'A-301', f'{nm} ELEVATION · {desc}', 'SCALE 1:200')
    doc.set_modelspace_vport(height=120000, center=(50000, -25000))
    return doc

# ------------------------------------------------------------------------------------------------ structure (A-401)
def grid_off(msp, dx, r0=5.0, r1=29.0, scale=200):
    for i, b in enumerate(M.GRIDS):
        frame = any(abs(((b - f) + 180) % 360 - 180) < 1e-6 for f in M.FRAMES)
        msp.add_line(mm(P(r0, b) + [dx, 0]), mm(P(r1, b) + [dx, 0]), dxfattribs=dict(layer='A-GRID'))
        if frame:
            ref = msp.add_blockref('GRID-BUBBLE', mm(P(r1 + 1.0, b) + [dx, 0]), dxfattribs=dict(layer='A-GRID-IDEN', xscale=scale * 0.8, yscale=scale * 0.8))
            ref.add_auto_attribs(dict(GRID=str(i + 1)))
    for nm, r in M.RING.items():
        msp.add_circle(mm(C + [dx, 0]), r * 1000, dxfattribs=dict(layer='A-GRID'))
        ref = msp.add_blockref('GRID-BUBBLE', mm(P(r, 90.0) + [dx, 0]), dxfattribs=dict(layer='A-GRID-IDEN', xscale=scale * 0.7, yscale=scale * 0.7))
        ref.add_auto_attribs(dict(GRID=nm))

def tag(msp, p, s, scale=200, dx=0.0, w=9000, rot=0.0):
    mtext(msp, s, mm(np.array(p) + [dx, 0]), 1.5 * scale, width=w, layer='A-ANNO-NOTE', rot=rot)

def dim(msp, a, b_, off, scale=200, dx=0.0):
    a = np.array(a) + [dx, 0]; b_ = np.array(b_) + [dx, 0]
    d = msp.add_aligned_dim(p1=mm(a), p2=mm(b_), distance=off * 1000, dimstyle=f'TT-{scale}', dxfattribs=dict(layer='A-ANNO-DIMS'))
    d.render()

def sheet_A401():
    doc = K.new_doc(); msp = doc.modelspace(); scale = 200
    lay = K.sheet(doc, 'A-401', 'A1', 'STRUCTURE: L1 FLOOR + ROOF FRAMING', '12 FRAMES x 2 COLUMN RINGS · 15.0 M MEDIUM SPAN', '1:200 @ A1', 'A-401')
    # ---- L1 floor framing (site coordinates)
    draw_shape(msp, X.slab('L1'), 'A-FLOR-OTLN')
    for q, dp in X.beams('L1'):
        draw_shape(msp, q, 'S-BEAM')
    for c in M.CORE.values():
        draw_shape(msp, M.sector(c['b0'], c['b1'], M.R_GAL - 0.1, M.R_MID + 0.1), 'S-WALL', hatch=True, hatch_layer='S-WALL-PATT', pattern='ANSI31', pscale=scale * 0.4)
    for rk, b, x, y, dia in M.columns('L1'):
        msp.add_blockref(f'COL-{int(round(dia * 1000))}', mm((x, y)), dxfattribs=dict(layer='S-COLS'))
    msp.add_line(mm(M.TRUSS['p0']), mm(M.TRUSS['p1']), dxfattribs=dict(layer='S-TRUS', lineweight=70))
    grid_off(msp, 0.0)
    f0, f1 = M.FRAMES[3], M.FRAMES[4]
    dim(msp, P(M.RING['A'], f0), P(M.RING['B'], f0), 2.4)
    dim(msp, P(M.RING['B'], f0), P(M.RING['B'], f1), -2.4)
    dim(msp, P(M.RING['A'], f0), P(M.RING['A'], f1), 2.0)
    tag(msp, P(32.5, 214.0), 'B1 = PRIMARY RC BEAM 400x900 ON THE 12 FRAMES\\PB2 = SECONDARY 300x750 ON THE OTHER GRIDS\\PEB = EDGE BEAM 400x1000 ON RING B\\PRA = RING BEAM 400x750 ON RING A\\PSB = BRIDGE / SLOT EDGE 300x600', w=16000)
    tag(msp, P(4.6, 180.0), 'COURT VOID\\P(OPEN TO THE OCULUS)', w=6000)
    tag(msp, P(30.5, 150.0), 'HALL FACADE TRUSS 12.4 M\\PSTOREY-DEEP PRATT, SHS 250 CHORDS', w=9000)
    tag(msp, P(33.0, 62.0), 'COLUMNS Ø600 RC · 24 NO. PER FLOOR\\PSAME POSITION GF -> L1 -> ROOF', w=10000)
    tag(msp, P(13.7, 75.0), 'RC CORE A', w=3000); tag(msp, P(13.7, 210.0), 'RC CORE B', w=3000)
    # ---- roof framing (shifted east by DX)
    DX = 72.0; Cd = C + [DX, 0]
    for r in (M.T_OUT[1], M.T_OUT[0], M.T_MID[1], M.T_MID[0], M.R_FUN, M.R_GLASS, M.R_OC):
        msp.add_circle(mm(Cd), r * 1000, dxfattribs=dict(layer='A-ROOF-OTLN'))
    for b in M.GRIDS:
        frame = any(abs(((b - f) + 180) % 360 - 180) < 1e-6 for f in M.FRAMES)
        for r0, r1 in ((M.RING['A'] - 0.3, X.S1), (X.S1, X.S2), (X.S2, M.T_OUT[1] - 0.3)):
            msp.add_line(mm(P(r0, b) + [DX, 0]), mm(P(r1, b) + [DX, 0]), dxfattribs=dict(layer='S-TRUS' if frame else 'S-RAFT', lineweight=50 if frame else 35))
        msp.add_line(mm(P(M.R_OC + 0.15, b) + [DX, 0]), mm(P(M.R_GLASS - 0.12, b) + [DX, 0]), dxfattribs=dict(layer='S-RAFT'))
    for r in (M.RING['A'], M.RING['B']):
        msp.add_circle(mm(Cd), r * 1000, dxfattribs=dict(layer='S-TRUS', lineweight=50))
    for rk, b, x, y, dia in M.columns('L1'):
        msp.add_circle(mm((x + DX, y)), dia / 2 * 1000, dxfattribs=dict(layer='A-FLOR-OVHD'))
    grid_off(msp, DX)
    fr = M.FRAMES[3]
    for a_, b_ in ((M.RING['A'], X.S1), (X.S1, X.S2), (X.S2, M.RING['B']), (M.RING['B'], M.T_OUT[1])):
        dim(msp, P(a_, fr), P(b_, fr), 2.4, dx=DX)
    tag(msp, P(32.5, 214.0), 'R1 = STEEL RAFTER UB 250x450 ON EVERY GRID (24 NO.,\\P12 ON THE COLUMN FRAMES = BOLD), STEPPED POSTS\\PAT R14.4 + R18.6 (TIER STEPS)\\PRG = RING GIRDER 300x450 ON RINGS A + B\\PFUNNEL: 24 RIBS 160 UNDER THE GLASS, OCULUS RING', dx=DX, w=16000)
    tag(msp, P(4.6, 180.0), 'OCULUS Ø5.0', dx=DX, w=4000)
    W, H = 395.0, 470.0
    for i, (mx, title) in enumerate(((0.0, 'L1 FLOOR FRAMING · COLUMNS THE SAME ON EVERY FLOOR'), (DX, 'ROOF FRAMING (STEEL)'))):
        cx, cy = 30 + 200 + 400 * i, 594 - 20 - H / 2 - 4
        K.viewport(lay, cx, cy, W, H, (C[0] + mx) * 1000, (C[1] - 2.0) * 1000, scale)
        K.dwg_title(lay, (cx - 190, 59), str(i + 1), 'A-401', title, 'SCALE 1:200')
    doc.set_modelspace_vport(height=90000, center=((C[0] + 36) * 1000, C[1] * 1000))
    return doc

# ------------------------------------------------------------------------------------------------ wall section (A-501)
WS_B = M.bc(18)                                       # shop A1-2 under the women's prayer room (full height)
def sheet_A501():
    doc = K.new_doc(); msp = doc.modelspace(); scale = 50
    lay = K.sheet(doc, 'A-501', 'A1', 'WALL SECTION · GF TO ROOF', 'CUT ON GRID 19 (SHOP A1-2 + SURAU) · FROM THE 3D MODEL', '1:50 @ A1', 'A-501')
    win = (8.4, 27.2, 4.8, 25.6)
    view, prof, bld = draw_section(msp, WS_B, 0, 0, scale, win, beyond=4.0, res=0.006, band=1.5)
    room_labels(msp, view, 0, 0, scale, win)
    b = WS_B; ot, mt = float(M.out_top(b)), float(M.mid_top(b))
    GF, L1 = M.FFL['GF'], M.FFL['L1']
    rc_o = (M.T_OUT[0] + M.T_MID[1]) / 2
    ft = lambda r: float(M.fun_top(r, b))
    items = [
        ((22.5, ot - 0.2), 'OUTER TIER 500: 0.9 STANDING-SEAM ALUMINIUM, 100 PIR INSULATION, VAPOUR LAYER, 0.75 STEEL DECK'),
        ((M.T_OUT[1] + 0.02, ot - 0.1), 'BRONZE ANODISED ALUMINIUM FASCIA 800 + EAVE GUTTER'),
        ((rc_o, (ot + mt - M.MID_T) / 2), 'CLERESTORY: 10.10.2 LAMINATED LOW-E GLASS, BRONZE MULLION CAPS @ 6°'),
        ((16.6, mt - 0.2), 'MIDDLE TIER 400 = OUTER + 1.800, SAME BUILD-UP'),
        ((20.6, ot - M.ROOF_T - 0.25), 'STEEL RAFTER UB 250x450 ON EVERY GRID (24 NO.), STEPPED POST AT R18.6'),
        ((M.RING['B'], ot - M.ROOF_T - 0.25), 'RING GIRDER B 300x450 ON THE COLUMN HEAD'),
        ((M.RING['B'] + 0.05, L1 + 3.0), 'BRONZE FIN 100x600 @ 2° ON RING B (L1 SLAB TO RAFTER)'),
        ((M.R_GF, L1 + 2.0), 'L1 OUTER WALL 200: GRC PANEL, 50 INSULATION, 12.5 PLASTERBOARD'),
        ((19.0, L1 - 0.1), 'L1 FLOOR: 50 FINISH ON 200 RC SLAB'),
        ((M.R_EDGE - 0.2, L1 - 0.75), 'EDGE BEAM EB 400x1000 ON RING B'),
        ((M.RING['B'] + 0.25, GF + 2.0), 'COLUMN Ø600 RC (RING B) GF -> ROOF, BEYOND'),
        ((23.2, GF + 0.02), 'VERANDAH R22.1-24.3 UNDER THE L1 SLAB, 1:80 FALL OUT'),
        ((M.R_GF, GF + 1.4), 'GF BACK WALL 200 + STORE DOOR TO THE VERANDAH'),
        ((17.0, GF - 0.5), 'PODIUM: 50 TERRAZZO ON 200 RC GROUND SLAB ON COMPACTED FILL (PLATEAU)'),
        ((12.0, ft(12.0) - 0.15), 'FUNNEL 350: ALUMINIUM OUTSIDE R8.4, LAMINATED GLASS INSIDE, FALLS TO THE OCULUS'),
        ((M.R_SHOP, GF + 1.6), 'SHOPFRONT: 12 TOUGHENED GLASS, SF1 SLIDING LEAF 1000 CLEAR'),
        ((12.3, L1 - 0.1), 'LINK 1.8 M ACROSS THE SLOT; EITHER SIDE THE SLOT R11.6-13.0 IS OPEN OVER THE GF ARCADE'),
        ((10.2, L1 + 1.05), 'L1 BRIDGE R8.8-11.6 · 1100 GLASS BALUSTRADE BOTH SIDES'),
        ((M.RING['A'] + 0.05, GF + 2.2), 'COLUMN Ø600 RC (RING A) AT THE COURT EDGE, BEYOND'),
    ]
    for side in (False, True):
        its = [it for it in items if (it[0][0] < 15.5) == side]
        its.sort(key=lambda it: -it[0][1])
        zs = np.linspace(win[3] - 1.0, win[2] + 1.0, len(its)) if not side else np.linspace(win[3] - 3.0, win[2] + 3.0, len(its))
        for zq, (p, s) in zip(zs, its):
            leader(msp, p, (6.6 if side else 29.4, zq), s, 0, 0, scale, width=64.0, left=side)
    for z, lab in ((GF, 'GF FFL'), (L1, 'L1 FFL'), (ot, 'OUTER TIER TOP'), (mt, 'MIDDLE TIER TOP')):
        level_mark(msp, 26.9, z, zfmt(z), lab, 0, 0, scale)
    for nm, r in M.RING.items():
        msp.add_line(mm((r, win[2] + 0.5)), mm((r, win[3] - 0.3)), dxfattribs=dict(layer='A-GRID'))
        ref = msp.add_blockref('GRID-BUBBLE', mm((r, win[3] - 0.1)), dxfattribs=dict(layer='A-GRID-IDEN', xscale=scale, yscale=scale))
        ref.add_auto_attribs(dict(GRID=nm))
    d = msp.add_linear_dim(base=(16500, (win[3] - 1.0) * 1000), p1=(M.RING['A'] * 1000, (win[3] - 1.0) * 1000), p2=(M.RING['B'] * 1000, (win[3] - 1.0) * 1000), dimstyle='TT-50', dxfattribs=dict(layer='A-ANNO-DIMS')); d.render()
    for a_, b_ in ((GF, L1), (L1, ot)):
        d = msp.add_linear_dim(base=(7.7 * 1000, 0), p1=(8.4 * 1000, a_ * 1000), p2=(8.4 * 1000, b_ * 1000), angle=90, dimstyle='TT-50', dxfattribs=dict(layer='A-ANNO-DIMS')); d.render()
    W, H = 790.0, 480.0
    cx, cy = 30 + W / 2, 594 - 20 - H / 2 - 2
    K.viewport(lay, cx, cy, W, H, 20.6 * 1000, 15.1 * 1000, scale)
    K.dwg_title(lay, (40, 59), '1', 'A-501', 'WALL SECTION ON GRID 19 · SHOP A1-2 / SURAU (WOMEN)', 'SCALE 1:50')
    doc.set_modelspace_vport(height=30000, center=(22000, 15000))
    return doc

# ------------------------------------------------------------------------------------------------ site plan (A-001, A2 1:500)
def sheet_A001():
    M.build()
    doc = K.new_doc(); msp = doc.modelspace()
    PL.roof_dxf(doc)
    PL.site_context(msp, contours=True, window=box(-45, -45, 135, 100))
    PL.plaza(msp); PL.ext_stair(msp, 'E1'); PL.ext_stair(msp, 'E2')
    try: PL.selatan_steps(msp)
    except Exception as e: print('selatan steps', e)
    lay = K.sheet(doc, 'A-001', 'A2', 'SITE PLAN', 'LOT 10150 · SITE C · ON THE USER SITE MODEL (ROADS, CONTOURS, TREES)', '1:500 @ A2', 'A-001')
    W, H = 545.0, 345.0
    cx, cy = 30 + W / 2, 420 - 20 - H / 2 - 2
    K.viewport(lay, cx, cy, W, H, 47.0 * 1000, 27.0 * 1000, 500)
    lay.add_blockref('NORTH', (cx + W / 2 - 18, cy + H / 2 - 22), dxfattribs=dict(layer='A-ANNO-SYMB'))
    lay.add_blockref('QIBLA', (cx + W / 2 - 18, cy + H / 2 - 22), dxfattribs=dict(layer='A-ANNO-SYMB', rotation=-(M.QIBLA)))
    K.dwg_title(lay, (40, 52), '1', 'A-001', 'SITE PLAN', 'SCALE 1:500')
    doc.set_modelspace_vport(height=150000, center=(47000, 27000))
    return doc

SHEETS = {'A-201': ('SECTIONS', sheet_A201), 'A-301': ('ELEVATIONS', sheet_A301), 'A-401': ('STRUCTURE', sheet_A401),
          'A-501': ('WALL-SECTION', sheet_A501), 'A-001': ('SITE-PLAN', sheet_A001)}
def run(ids):
    out = []
    for i in ids:
        nm, fn = SHEETS[i]
        if i != 'A-001': ensure_model()
        doc = fn(); p = os.path.join(OUT, f'TT6-{i}-{nm}.dxf'); doc.saveas(p); out.append(p); print('wrote', p)
    return out

if __name__ == '__main__':
    run(sys.argv[1:] or list(SHEETS))

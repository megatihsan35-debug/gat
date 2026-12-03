"""Put Titik Temu v6 INTO the user's own site file (site_c.dae from SketchUp) -> one .dae.
  * the user's terrain (stepped contour layers, roads, river) is kept and only CUT where the project builds (the works
    footprint F: building + apron + Laman Temu + steps + drive / parking / yard + paths)
  * inside F our designed ground goes in; a soil 'cut face' closes every step between their layers and our ground
  * the user's trees inside F (or whose canopy would hit the roof) are removed; every other tree / building is untouched
  * the building is added in the user's coordinates and units (their file is in inches)
usage: python3 merge6.py <user site_c.dae> <out.dae> [exploded]"""
import os, sys, math, copy, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, trimesh, shapely
from lxml import etree
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, box
from shapely.ops import unary_union
import plan6 as M, model6 as X, plans6 as PL, site6 as ST

NS = 'http://www.collada.org/2005/11/COLLADASchema'; N = {'c': NS}
def q(tag): return '{%s}%s' % (NS, tag)
TERRAIN = ('__auto_71', '__auto_72', '__auto_73', '__auto_74')
TREES = ('__auto_69', '__auto_70')

def footprint():
    M.build(); zs = X.site_zones()
    return unary_union([PL.works(), zs['tim'], zs['pu'], zs['pad'], zs['tfoot']]).buffer(1.5, join_style=2).simplify(0.05)

# --------------------------------------------------------------------------------------------- read the user's file
class Site:
    def __init__(self, path):
        self.tree = etree.parse(path); R = self.root = self.tree.getroot()
        self.U = float(R.find('c:asset/c:unit', N).get('meter'))
        self.geoms = {g.get('id'): g for g in R.iterfind('.//c:library_geometries/c:geometry', N)}
        self.lnodes = {n.get('id'): n for n in R.iterfind('.//c:library_nodes/c:node', N)}
        self.mats = {m.get('id'): m.get('name') for m in R.iterfind('.//c:library_materials/c:material', N)}
        self.inst = []          # (instance_geometry element, world matrix (inch), {symbol: material name})
        self.nodes = []         # (node element, world matrix) for every node with a matrix
        vs = R.find('.//c:visual_scene', N)
        for n in vs.iterfind('c:node', N): self.walk(n, np.eye(4))
    @staticmethod
    def mat_of(n):
        m = n.find('c:matrix', N)
        return np.array(m.text.split(), float).reshape(4, 4) if m is not None else np.eye(4)
    def walk(self, n, Mw):
        Mw = Mw @ self.mat_of(n); self.nodes.append((n, Mw))
        for ig in n.iterfind('c:instance_geometry', N):
            bind = {im.get('symbol'): self.mats.get(im.get('target')[1:]) for im in ig.iterfind('.//c:instance_material', N)}
            self.inst.append((ig, Mw, bind))
        for ch in n.iterfind('c:node', N): self.walk(ch, Mw)
        for inn in n.iterfind('c:instance_node', N): self.walk(self.lnodes[inn.get('url')[1:]], Mw)

def read_mesh(g):
    """-> (positions Px3, list of (triangles element, {semantic: (offset, source array, set)}, idx array (ntri,3,stride)))"""
    mesh = g.find('c:mesh', N); src = {}
    for s in mesh.iterfind('c:source', N):
        fa = s.find('c:float_array', N); acc = s.find('.//c:accessor', N)
        src[s.get('id')] = np.array((fa.text or '').split(), float).reshape(-1, int(acc.get('stride')))
    vert = mesh.find('c:vertices', N)
    vin = {i.get('semantic'): src[i.get('source')[1:]] for i in vert.iterfind('c:input', N)}
    prims = []
    for tri in mesh.iterfind('c:triangles', N):
        ins = {}
        for i in tri.iterfind('c:input', N):
            sem = i.get('semantic')
            if sem == 'VERTEX':
                for k, arr in vin.items(): ins[k] = (int(i.get('offset')), arr)
            else: ins[sem] = (int(i.get('offset')), src[i.get('source')[1:]])
        stride = max(o for o, _ in ins.values()) + 1
        idx = np.array((tri.find('c:p', N).text or '').split(), int).reshape(-1, 3, stride)
        prims.append((tri, ins, idx))
    return mesh, prims

# --------------------------------------------------------------------------------------------- clip one primitive by F
def tri_pieces(P2, F):
    """2D triangle P2 (3x2) minus F -> list of 2D triangles (each 3x2); None = keep whole"""
    import triangle as TR
    t = Polygon(P2)
    if not t.is_valid or t.area < 1e-9: return None
    if not t.intersects(F): return None
    d = t.difference(F)
    if d.is_empty: return []
    if abs(d.area - t.area) < 1e-9: return None
    out = []
    for p in getattr(d, 'geoms', [d]):
        if p.geom_type != 'Polygon' or p.area < 1e-8: continue
        verts, segs, holes = [], [], []
        for ring_, hole in [(p.exterior, False)] + [(h, True) for h in p.interiors]:
            cs = list(ring_.coords)[:-1]; i0 = len(verts); verts += cs
            segs += [(i0 + i, i0 + (i + 1) % len(cs)) for i in range(len(cs))]
            if hole: holes.append(Polygon(ring_).representative_point().coords[0])
        A = dict(vertices=np.array(verts), segments=np.array(segs))
        if holes: A['holes'] = np.array(holes)
        try: T = TR.triangulate(A, 'p')
        except Exception: continue
        if 'triangles' not in T: continue
        for tr in T['triangles']: out.append(T['vertices'][tr])
    return out

def bary(P2, Q):
    """barycentric coords of points Q (n x 2) in triangle P2 (3 x 2)"""
    a, b, c = P2; v0, v1 = b - a, c - a; v2 = Q - a
    d00, d01, d11 = v0 @ v0, v0 @ v1, v1 @ v1; den = d00 * d11 - d01 * d01
    d20, d21 = v2 @ v0, v2 @ v1
    v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den
    return np.c_[1 - v - w, v, w]

def clip_geometry(g, Mw, U, F, ox, oy):
    """cut the part of geometry g (world matrix Mw, inches) that lies inside F (local metres) out of it, in place"""
    mesh, prims = read_mesh(g)
    Mi = np.linalg.inv(Mw)
    newsrc, removed, added = [], 0, 0
    allP, allN, allT = [], [], []
    tris_out = []
    for tri, ins, idx in prims:
        vo, Pos = ins['POSITION']; no, Nrm = ins.get('NORMAL', (None, None)); to, Tex = ins.get('TEXCOORD', (None, None))
        start = len(allP); cnt = 0
        for t in idx:
            P = Pos[t[:, vo]]                                              # local inch
            W = (np.c_[P, np.ones(3)] @ Mw.T)[:, :3] * U - [ox, oy, 0]      # local metres
            nrm = Nrm[t[:, no]] if no is not None else np.tile(np.cross(P[1] - P[0], P[2] - P[0]), (3, 1))
            tex = Tex[t[:, to]][:, :2] if to is not None else np.zeros((3, 2))
            fn = np.cross(W[1] - W[0], W[2] - W[0]); ln = np.linalg.norm(fn)
            if ln < 1e-12: continue
            fn /= ln
            if abs(fn[2]) > 0.05:
                C2 = W[:, :2]
            else:                                                          # vertical face: (along, z) coordinates
                h = np.cross(fn, [0, 0, 1.0]); h /= np.linalg.norm(h)
                s = (W[:, :2] - W[0, :2]) @ h[:2]
                line = LineString([W[0, :2] + h[:2] * (s.min() - 1e-3), W[0, :2] + h[:2] * (s.max() + 1e-3)])
                ins_ = line.intersection(F)
                if ins_.is_empty: C2 = None
                else:
                    C2 = np.c_[s, W[:, 2]]
                    cut = []
                    for seg in getattr(ins_, 'geoms', [ins_]):
                        if seg.geom_type != 'LineString' or seg.length < 1e-6: continue
                        ss = [(np.array(c_) - W[0, :2]) @ h[:2] for c_ in seg.coords]
                        cut.append(box(min(ss), -1e4, max(ss), 1e4))
                    Fv = unary_union(cut) if cut else Polygon()
            if abs(fn[2]) > 0.05:
                pcs = tri_pieces(C2, F)
            elif C2 is None:
                pcs = None
            else:
                pcs = tri_pieces(C2, Fv) if not Fv.is_empty else None
            if pcs is None:
                allP += list(P); allN += list(nrm); allT += list(tex); cnt += 1; continue
            removed += 1
            for pc in pcs:
                B = bary(C2, np.array(pc))
                allP += list(B @ P); allN += list(B @ nrm); allT += list(B @ tex); cnt += 1; added += 1
        tris_out.append((tri, start, cnt))
    # rewrite the mesh: one position / normal / uv source, unindexed
    gid = g.get('id')
    for s in list(mesh.iterfind('c:source', N)): mesh.remove(s)
    vert = mesh.find('c:vertices', N)
    def source(name, arr, params):
        s = etree.Element(q('source'), id=f'{gid}-{name}')
        fa = etree.SubElement(s, q('float_array'), id=f'{gid}-{name}-a', count=str(arr.size))
        fa.text = ' '.join(f'{v:.6g}' for v in arr.ravel())
        acc = etree.SubElement(etree.SubElement(s, q('technique_common')), q('accessor'), source=f'#{gid}-{name}-a', count=str(len(arr)), stride=str(len(params)))
        for p_ in params: etree.SubElement(acc, q('param'), name=p_, type='float')
        return s
    arrs = [source('pos', np.array(allP).reshape(-1, 3), 'XYZ'), source('nrm', np.array(allN).reshape(-1, 3), 'XYZ'),
            source('uv', np.array(allT).reshape(-1, 2), 'ST')]
    for i, s in enumerate(arrs): mesh.insert(i, s)
    for i in list(vert): vert.remove(i)
    etree.SubElement(vert, q('input'), semantic='POSITION', source=f'#{gid}-pos')
    for tri, start, cnt in tris_out:
        for i in list(tri): tri.remove(i)
        etree.SubElement(tri, q('input'), semantic='VERTEX', source=f'#{vert.get("id")}', offset='0')
        etree.SubElement(tri, q('input'), semantic='NORMAL', source=f'#{gid}-nrm', offset='1')
        etree.SubElement(tri, q('input'), semantic='TEXCOORD', source=f'#{gid}-uv', offset='2', set='0')
        p = etree.SubElement(tri, q('p'))
        ids = np.arange(start * 3, (start + cnt) * 3)
        p.text = ' '.join(f'{i} {i} {i}' for i in ids)
        tri.set('count', str(cnt))
    return removed, added

# --------------------------------------------------------------------------------------------- the cut faces (soil)
def cut_faces(terr, F):
    """vertical soil faces along the edge of our ground: from our ground edge to the user's terrain top"""
    gnd = [m for lay in ('C-TOPO', 'C-ROAD', 'L-SITE', 'C-PRKG') for mat, ms in X.MESH['SITE'].get(lay, {}).items()
           if mat in ('Grass', 'Asphalt', 'Paving', 'Paving-Dark', 'OKU-Blue') for m in ms if m is not None]
    G = trimesh.util.concatenate(gnd)
    eu, cnt = np.unique(np.sort(G.edges, axis=1), axis=0, return_counts=True)
    E = eu[cnt == 1]
    bd = F.boundary
    E = [e for e in E if bd.distance(Point(*(G.vertices[e[0], :2] + G.vertices[e[1], :2]) / 2)) < 0.05]
    pts = np.unique(np.array([G.vertices[i] for e in E for i in e]), axis=0)
    # user's terrain top under each point (highest hit)
    ray = trimesh.ray.ray_triangle.RayMeshIntersector(terr)
    O = np.c_[pts[:, :2], np.full(len(pts), 200.0)]
    loc, ri, _ = ray.intersects_location(O, np.tile([0, 0, -1.0], (len(O), 1)), multiple_hits=True)
    zt = np.full(len(pts), np.nan)
    for p_, i in zip(loc, ri): zt[i] = p_[2] if np.isnan(zt[i]) else max(zt[i], p_[2])
    key = {tuple(np.round(p_[:2], 6)): z for p_, z in zip(pts, zt)}
    V, Fc = [], []
    for a, b in E:
        A, B = G.vertices[a], G.vertices[b]
        za, zb = key[tuple(np.round(A[:2], 6))], key[tuple(np.round(B[:2], 6))]
        if np.isnan(za) or np.isnan(zb): continue
        if abs(za - A[2]) < 0.02 and abs(zb - B[2]) < 0.02: continue
        i = len(V); V += [A, B, [B[0], B[1], zb], [A[0], A[1], za]]
        Fc += [(i, i + 1, i + 2), (i, i + 2, i + 3)]
    m = trimesh.Trimesh(np.array(V), np.array(Fc), process=True)
    m.update_faces(m.nondegenerate_faces())
    # face both ways is not needed in SketchUp: orient outwards from F (towards the user's terrain)
    return m

# --------------------------------------------------------------------------------------------- merge
def prefix_ids(root, pre):
    ids = {}
    for e in root.iter():
        if not isinstance(e.tag, str): continue
        if e.get('id'): ids[e.get('id')] = pre + e.get('id'); e.set('id', ids[e.get('id')])
    for e in root.iter():
        if not isinstance(e.tag, str): continue
        for at in ('url', 'target', 'source'):
            v = e.get(at)
            if v and v.startswith('#') and v[1:] in ids: e.set(at, '#' + ids[v[1:]])
    for e in root.iter(q('init_from')):
        if e.text in ids: e.text = ids[e.text]

def main(site_path, out_path, exploded=False):
    t0 = time.time()
    F = footprint()
    ox, oy = ST.OX, ST.OY
    S = Site(site_path); U = S.U
    print('user site: unit', U, '| instances', len(S.inst), '| footprint area', round(F.area), 'm2')
    # 1. the user's terrain in local metres (for the cut faces) + cut it
    terr = []
    done = set()
    for ig, Mw, bind in S.inst:
        g = S.geoms[ig.get('url')[1:]]
        mesh, prims = read_mesh(g)
        for tri, ins, idx in prims:
            if bind.get(tri.get('material')) not in TERRAIN: continue
            vo, Pos = ins['POSITION']; P = Pos[idx[:, :, vo]].reshape(-1, 3)
            W = (np.c_[P, np.ones(len(P))] @ Mw.T)[:, :3] * U - [ox, oy, 0]
            terr.append(trimesh.Trimesh(W, np.arange(len(W)).reshape(-1, 3), process=False))
    T = trimesh.util.concatenate(terr)
    print('user terrain triangles', len(T.faces))
    for ig, Mw, bind in S.inst:
        gid = ig.get('url')[1:]
        if gid in done: continue
        mats = set(bind.values())
        if not mats & set(TERRAIN): continue
        done.add(gid)
        r, a = clip_geometry(S.geoms[gid], Mw, U, F, ox, oy)
        if r: print(f'  cut {gid}: {r} triangles trimmed -> {a} pieces')
    # 2. the user's trees inside the works (or touching the roof) go
    lib_tree = {}
    gone = 0
    for n, Mw in S.nodes:
        inn = n.find('c:instance_node', N)
        if inn is None: continue
        ref = S.lnodes.get(inn.get('url')[1:])
        if ref is None: continue
        # is it a tree? (its geometry uses the tree materials)
        rid = ref.get('id')
        if rid not in lib_tree:
            ms = set()
            for ig in ref.iter(q('instance_geometry')):
                ms |= {S.mats.get(im.get('target')[1:]) for im in ig.iterfind('.//c:instance_material', N)}
            if ms & set(TREES):
                pts = []
                for ig in ref.iter(q('instance_geometry')):
                    _, prims = read_mesh(S.geoms[ig.get('url')[1:]])
                    for tri, ins, idx in prims:
                        vo, Pos = ins['POSITION']; pts.append(Pos[idx[:, :, vo]].reshape(-1, 3))
                pts = np.concatenate(pts); lib_tree[rid] = (pts.min(0) + pts.max(0)) / 2
            else: lib_tree[rid] = None
        c = lib_tree[rid]
        if c is None: continue
        W = (np.r_[c, 1.0] @ (Mw @ S.mat_of(n) if False else Mw).T)[:3] * U - [ox, oy, 0]
        if F.buffer(1.0).contains(Point(W[0], W[1])) or M.rad(W[:2]) < 31.0:
            n.getparent().remove(n); gone += 1
    print('user trees removed (inside the works / over the roof):', gone)
    for ig, Mw, bind in S.inst:
        if '__auto_3' in bind.values():
            pass
    # 3. our model: only the works inside F as site, + the soil cut faces
    X.USER_SITE = F
    X.build(with_site=True)
    cf = cut_faces(T, F)
    X.put('SITE', 'C-TOPO', 'Soil', cf)
    print('soil cut faces', len(cf.faces), 'triangles')
    import dae4
    tmp = out_path + '.tt.dae'
    print(dae4.export(X.tree(X.EXPLODE if exploded else None), X.LIB, tmp, 'Titik Temu v6 on site_c', X.ROOT))
    ours = etree.parse(tmp).getroot(); os.remove(tmp)
    prefix_ids(ours, 'tt_')
    R = S.root
    for lib in ('library_effects', 'library_materials', 'library_geometries', 'library_nodes'):
        src = ours.find(q(lib)); dst = R.find(q(lib))
        if src is None: continue
        if dst is None:
            dst = etree.SubElement(R, q(lib))
            R.remove(dst); R.insert(list(R).index(R.find(q('library_visual_scenes'))), dst)
        for ch in list(src): dst.append(ch)
    wrap = etree.Element(q('node'), id='tt_wrap', name='TITIK TEMU v6')
    s = 1.0 / U
    etree.SubElement(wrap, q('matrix')).text = f'{s:.9g} 0 0 0 0 {s:.9g} 0 0 0 0 {s:.9g} 0 0 0 0 1'
    for n in ours.find(q('library_visual_scenes')).find(q('visual_scene')).iterfind(q('node')): wrap.append(n)
    top = R.find('.//c:visual_scene', N).find('c:node', N)
    top.append(wrap)
    S.tree.write(out_path, xml_declaration=True, encoding='UTF-8', standalone=False)
    print('wrote', out_path, round(os.path.getsize(out_path) / 1e6, 1), 'MB', f'{time.time() - t0:.0f}s')
    return F

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], 'exploded' in sys.argv[3:])

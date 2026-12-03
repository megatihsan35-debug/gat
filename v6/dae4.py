"""COLLADA writer for the clean v4 model: the SketchUp-safe format of v3/dae_su.py (per-triangle normals, one material per
geometry, <= 6000 triangles per geometry, no slivers, components as library_nodes + instance_node), but NESTED:
  Titik Temu -> level group (optional matrix = explode offset) -> layer group -> material geometries + component instances.
Also writes a GLB of the same tree (Y up, PBR colours) for previews."""
import os, sys, re
import numpy as np, trimesh
import xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(1, os.path.join(HERE, '..', 'v3'))
import render_model as R
from dae_su import clean, sid, fmt, tex_mean
CHUNK = 6000

def colour(k):
    md = R.MATS[k]
    if md.get('tex'):
        try: return tex_mean(md['tex'])
        except Exception: pass
    h = (md.get('color') or '#cccccc').lstrip('#'); return [int(h[j:j + 2], 16) / 255 for j in (0, 2, 4)]

def export(tree, lib, path, title, root_matrix=None):
    NS = 'http://www.collada.org/2005/11/COLLADASchema'
    root = ET.Element('COLLADA', xmlns=NS, version='1.4.1')
    asset = ET.SubElement(root, 'asset')
    ET.SubElement(ET.SubElement(asset, 'contributor'), 'authoring_tool').text = 'Titik Temu v6 model builder'
    ET.SubElement(asset, 'unit', name='meter', meter='1'); ET.SubElement(asset, 'up_axis').text = 'Z_UP'
    used = set()
    def walk_mats(n):
        used.update(n.get('meshes', {}).keys())
        for c in n.get('children', []): walk_mats(c)
    for n in tree: walk_mats(n)
    used_comps = set()
    def walk_items(n):
        used_comps.update(c for c, _ in n.get('items', []))
        for c in n.get('children', []): walk_items(c)
    for n in tree: walk_items(n)
    for cname in used_comps: used.update(k for _, k in lib[cname])
    used = sorted(used)
    lfx, lmat, lgeo = ET.SubElement(root, 'library_effects'), ET.SubElement(root, 'library_materials'), ET.SubElement(root, 'library_geometries')
    lnodes = ET.SubElement(root, 'library_nodes'); lvs = ET.SubElement(root, 'library_visual_scenes')
    mid = {}
    for i, k in enumerate(used):
        md = R.MATS[k]; mk = f'mat{i}'; mid[k] = mk; name = 'TT ' + k.replace('-', ' ')
        fx = ET.SubElement(lfx, 'effect', id=f'{mk}_fx', name=name)
        lam = ET.SubElement(ET.SubElement(ET.SubElement(fx, 'profile_COMMON'), 'technique', sid='common'), 'lambert')
        c = colour(k)
        ET.SubElement(ET.SubElement(lam, 'diffuse'), 'color').text = f'{c[0]:.4f} {c[1]:.4f} {c[2]:.4f} 1'
        if md['alpha'] < 1:
            ET.SubElement(ET.SubElement(lam, 'transparent', opaque='A_ONE'), 'color').text = f'1 1 1 {md["alpha"]:.3f}'
            ET.SubElement(ET.SubElement(lam, 'transparency'), 'float').text = '1'
        mt = ET.SubElement(lmat, 'material', id=mk, name=name); ET.SubElement(mt, 'instance_effect', url=f'#{mk}_fx')
    gc = [0]; ntri = [0]; nn = [0]
    def geometry(mesh):
        m = clean(mesh)
        if m is None: return []
        out = []
        for s0 in range(0, len(m.faces), CHUNK):
            sub = m.submesh([np.arange(s0, min(s0 + CHUNK, len(m.faces)))], append=True)
            sub = trimesh.Trimesh(sub.vertices, sub.faces, process=False)
            V, F, N = sub.vertices, sub.faces, sub.face_normals
            gid = f'g{gc[0]}'; gc[0] += 1; ntri[0] += len(F)
            gm = ET.SubElement(lgeo, 'geometry', id=gid); me = ET.SubElement(gm, 'mesh')
            for nm, arr in (('pos', V), ('nrm', N)):
                src = ET.SubElement(me, 'source', id=f'{gid}_{nm}')
                fa = ET.SubElement(src, 'float_array', id=f'{gid}_{nm}_a', count=str(arr.size)); fa.text = fmt(arr, 4)
                acc = ET.SubElement(ET.SubElement(src, 'technique_common'), 'accessor', source=f'#{gid}_{nm}_a', count=str(len(arr)), stride='3')
                for a in 'XYZ': ET.SubElement(acc, 'param', name=a, type='float')
            vt = ET.SubElement(me, 'vertices', id=f'{gid}_v'); ET.SubElement(vt, 'input', semantic='POSITION', source=f'#{gid}_pos')
            tr = ET.SubElement(me, 'triangles', count=str(len(F)), material='m')
            ET.SubElement(tr, 'input', semantic='VERTEX', source=f'#{gid}_v', offset='0')
            ET.SubElement(tr, 'input', semantic='NORMAL', source=f'#{gid}_nrm', offset='1')
            idx = np.stack([F.ravel(), np.repeat(np.arange(len(F)), 3)], 1)
            ET.SubElement(tr, 'p').text = ' '.join(map(str, idx.ravel()))
            out.append(gid)
        return out
    def inst_geom(parent, gid, k):
        ig = ET.SubElement(parent, 'instance_geometry', url=f'#{gid}')
        tc = ET.SubElement(ET.SubElement(ig, 'bind_material'), 'technique_common')
        ET.SubElement(tc, 'instance_material', symbol='m', target=f'#{mid[k]}')
    def gnode(parent, name, mesh, k):
        gids = geometry(mesh)
        if not gids: return
        el = ET.SubElement(parent, 'node', id=f'n{nn[0]}_{sid(name)[:40]}', name=name); nn[0] += 1
        for gid in gids: inst_geom(el, gid, k)
    for cname in sorted(used_comps):
        el = ET.SubElement(lnodes, 'node', id=f'def_{sid(cname)}', name=cname.replace('_', ' '))
        bym = {}
        for pm, k in lib[cname]: bym.setdefault(k, []).append(pm)
        for k, ms in bym.items():
            gids = geometry(trimesh.util.concatenate(ms))
            for gid in gids: inst_geom(el, gid, k)
    vs = ET.SubElement(lvs, 'visual_scene', id='scene', name='Titik Temu')
    top = ET.SubElement(vs, 'node', id='TitikTemu', name=title)
    if root_matrix is not None: ET.SubElement(top, 'matrix').text = fmt(np.asarray(root_matrix, float).ravel(), 6)
    def node(parent, n):
        el = ET.SubElement(parent, 'node', id=f'n{nn[0]}_{sid(n["name"])[:40]}', name=n['name']); nn[0] += 1
        if n.get('matrix') is not None: ET.SubElement(el, 'matrix').text = fmt(np.asarray(n['matrix'], float).ravel(), 6)
        for k, m in n.get('meshes', {}).items(): gnode(el, k, m, k)
        for cname, Tm in n.get('items', []):
            c = ET.SubElement(el, 'node', id=f'n{nn[0]}_i', name=cname.replace('_', ' ')); nn[0] += 1
            ET.SubElement(c, 'matrix').text = fmt(np.asarray(Tm, float).ravel(), 6)
            ET.SubElement(c, 'instance_node', url=f'#def_{sid(cname)}')
        for ch in n.get('children', []): node(el, ch)
    for n in tree: node(top, n)
    ET.SubElement(ET.SubElement(root, 'scene'), 'instance_visual_scene', url='#scene')
    ET.ElementTree(root).write(path, xml_declaration=True, encoding='utf-8')
    return dict(geometries=gc[0], triangles=ntri[0], components=len(used_comps))

def glb(tree, lib, path):
    """flattened GLB (instances baked) for previews: one node per level/layer/material, Y up"""
    sc = trimesh.Scene(); Ry = trimesh.transformations.rotation_matrix(-np.pi / 2, (1, 0, 0))
    def matl(k):
        c = colour(k); a = R.MATS[k]['alpha']
        return trimesh.visual.material.PBRMaterial(baseColorFactor=[*c, a], metallicFactor=0.0, roughnessFactor=0.8,
                                                   alphaMode='BLEND' if a < 1 else 'OPAQUE', doubleSided=True, name=k)
    def walk(n, Tp, path_):
        Tn = Tp @ (np.asarray(n['matrix']) if n.get('matrix') is not None else np.eye(4))
        bym = {}
        for k, m in n.get('meshes', {}).items(): bym.setdefault(k, []).append(m)
        for cname, Tm in n.get('items', []):
            for pm, k in lib[cname]:
                q = pm.copy(); q.apply_transform(Tm); bym.setdefault(k, []).append(q)
        for k, ms in bym.items():
            m = trimesh.util.concatenate(ms).copy(); m.apply_transform(Ry @ Tn)
            m.visual = trimesh.visual.TextureVisuals(material=matl(k))
            nm = f'{path_}|{n["name"]}|{k}'
            sc.add_geometry(m, node_name=nm, geom_name=nm)
        for ch in n.get('children', []): walk(ch, Tn, n['name'])
    for n in tree: walk(n, np.eye(4), '')
    sc.export(path)

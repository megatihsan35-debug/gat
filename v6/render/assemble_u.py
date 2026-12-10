"""Rebuild ONE complete, assembled Titik Temu v6 on its site from the user's own SketchUp export (real ttm.dae).

The SketchUp file holds four copies: A (plan copy, y~790), B and D (exploded GF/L1/ROOF, y~580 / y~100) and C (on the site,
y~310, only the GF visible because L1/ROOF tags were hidden at export). We keep C (site + GF) and take L1 + ROOF from copy D,
moved straight back:   dy = +196.03 (D -> C, found by matching 653 identical GF objects)
                       L1   dz = -18.95  (L1 edge beam bottom 30.90 -> 10.95 = FFL 12.000 - 0.150 slab - 0.900 beam)
                       ROOF dz = -63.25  (roof underside sits 44.30 above every L1 column top in D; roof top -> +26.400)
Run with the Blender 4.5 bpy venv (Blender 5 has no COLLADA importer):
    /home/claude/bpyenv/.venv/bin/python v6/render/assemble_u.py "<path>/real ttm.dae" out.blend
"""
import sys, bpy, mathutils, numpy as np

DY, DZ_L1, DZ_ROOF = 196.03, -18.95, -63.25
CENTRE = (274.40, 311.48)          # building centre C in the user's SketchUp model (m)

def main(dae, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.collada_import(filepath=dae)
    keep_c, l1, roof, drop = [], [], [], []
    for o in list(bpy.data.objects):
        if o.type == 'CAMERA': drop.append(o); continue
        if o.type != 'MESH': continue
        b = np.array([tuple(o.matrix_world @ mathutils.Vector(v)) for v in o.bound_box]); lo, hi = b.min(0), b.max(0)
        cy = (lo[1] + hi[1]) / 2
        if 150 <= cy < 480: keep_c.append(o)
        elif 0 <= cy < 150 and 20 < lo[2] < 60: l1.append(o)
        elif 0 <= cy < 150 and lo[2] >= 60: roof.append(o)
        else: drop.append(o)
    # flatten hierarchy (keep world transforms) before deleting anything
    for o in bpy.data.objects:
        if o.parent is not None:
            mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
    for o in drop: bpy.data.objects.remove(o, do_unlink=True)
    for S, dz in ((l1, DZ_L1), (roof, DZ_ROOF)):
        for o in S: o.matrix_world = mathutils.Matrix.Translation((0, DY, dz)) @ o.matrix_world
    for name, S in (('SITE+GF', keep_c), ('L1', l1), ('ROOF', roof)):
        col = bpy.data.collections.new(name); bpy.context.scene.collection.children.link(col)
        for o in S:
            for c in o.users_collection: c.objects.unlink(o)
            col.objects.link(o)
    # empty mesh parents left from SketchUp groups
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and len(o.data.polygons) == 0: bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True) if bpy.context.area else None
    print('kept', len(keep_c), 'L1', len(l1), 'ROOF', len(roof))
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)

if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    main(a[0], a[1])

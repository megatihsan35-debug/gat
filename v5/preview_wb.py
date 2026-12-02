"""quick Workbench previews of a GLB (site metres after import). usage: bpy preview_wb.py in.glb outprefix [views]"""
import bpy, sys, math, mathutils
a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
glb, pre = a[0], a[1]; views = a[2].split(',') if len(a) > 2 else ['aerial_se', 'aerial_nw', 'top']
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
keep = a[3].split(',') if len(a) > 3 and a[3] else None
if keep:
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and (not any(k in o.name for k in keep) or 'A-RFLT' in o.name): bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
sc.display.shading.show_cavity = True; sc.display.shading.show_shadows = False
sc.display.shading.show_object_outline = False
sc.render.resolution_x, sc.render.resolution_y = 1600, 1000
w = bpy.data.worlds.new('w'); sc.world = w
cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
C = mathutils.Vector((70.3, 27.0, 6.0))
V = {'aerial_se': ((140, -45, 65), C, 40), 'aerial_nw': ((0, 100, 65), C, 40), 'top': ((70.3, 27.01, 220), C, 30),
     'aerial_sw': ((0, -45, 60), C, 40), 'aerial_ne': ((140, 100, 60), C, 40), 'plaza': ((95, -18, 6), (75, 15, 8), 35), 'expl_se': ((150, -60, 75), (70.3, 27, 20), 38), 'expl_sw': ((-10, -55, 70), (70.3, 27, 20), 38), 'court': ((70.3, 33, 9.5), (70.3, 15, 4.5), 18), 'close_e': ((112, 20, 30), (85, 30, 12), 30), 'close_w': ((25, 45, 30), (52, 25, 6), 30), 'core_a': ((95, 40, 22), (83, 30, 11), 28), 'j_gf': ((62, 4, 9.5), (70.3, 15, 6.0), 26), 'j_l1': ((50, 10, 14), (60, 20, 9.5), 30), 'terr': ((40, 8, 16), (55, 22, 10), 30), 'l2top': ((45, 45, 26), (66, 32, 14), 32), 'under_roof': ((70.3, 18, 13.0), (70.3, 32, 16.0), 16), 'v_l1w': ((30, 12, 30), (47.3, 27.8, 16.8), 30), 'v_l2n': ((48, 52, 40), (63.8, 38.3, 29), 30), 'v_gfe': ((106, 40, 16), (86, 33, 4.5), 32), 'v_l1e': ((100, 58, 30), (90.2, 38.5, 16.8), 30), 'gf_top': ((70.3, 27.01, 120), (70.3, 27, 0), 40)}
for v in views:
    e, t, lens = V[v]; co.location = e
    d = mathutils.Vector(t) - mathutils.Vector(e); co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if v.endswith('top'):
        co.rotation_euler = (0, 0, 0); cam.type = 'ORTHO'; cam.ortho_scale = 84
    else: cam.type = 'PERSP'
    cam.lens = lens; cam.clip_end = 2000
    sc.render.filepath = f'{pre}_{v}.png'; bpy.ops.render.render(write_still=True)

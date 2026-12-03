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
cx, cy = 44.0, 27.8
C = mathutils.Vector((cx, cy, 12.0))
def O(dx, dy, z): return (cx + dx, cy + dy, z)
V = {'aerial_se': (O(75, -70, 75), C, 40), 'aerial_nw': (O(-70, 75, 75), C, 40), 'aerial_sw': (O(-75, -70, 70), C, 40),
     'aerial_ne': (O(75, 75, 70), C, 40), 'top': (O(0, 0.01, 260), C, 30),
     'expl_se': (O(95, -95, 95), O(0, 0, 25), 38), 'expl_sw': (O(-95, -90, 90), O(0, 0, 25), 38),
     'court': (O(0, 7.5, 13.0), O(0, -9, 9.5), 18), 'bridge': (O(-9.5, -4, 13.8), O(4, 9, 12.6), 18),
     'plaza': (O(30, -42, 9), O(8, -6, 13), 30), 'selatan': (O(2, -48, 6), O(0, 0, 13), 32), 'tengah': (O(-45, -18, 10), O(0, 0, 12), 30),
     'gate_in': (O(-0.5, -26, 9.2), O(0, -10, 9.6), 18), 'l1_pass': (O(1, -21.5, 13.6), O(0, -9, 13.0), 18),
     'gf_top': (O(0, 0.01, 140), O(0, 0, 0), 40), 'l1_cut': (O(40, -40, 45), O(0, 0, 12), 34), 'site_top': (O(5, 0.01, 400), O(5, 0, 0), 30), 'roofedge': (O(-12, -40, 30), O(0, -15, 20), 28), 'finwalk': (O(-6, -30, 13.6), O(-17, -16, 13.6), 20)}
for v in views:
    e, t, lens = V[v]; co.location = e
    d = mathutils.Vector(t) - mathutils.Vector(e); co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if v.endswith('top'):
        co.rotation_euler = (0, 0, 0); cam.type = 'ORTHO'; cam.ortho_scale = 180 if v == 'site_top' else 62
    else: cam.type = 'PERSP'
    cam.lens = lens; cam.clip_end = 2000
    sc.render.filepath = f'{pre}_{v}.png'; bpy.ops.render.render(write_still=True)

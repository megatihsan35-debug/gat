"""exploded structural axonometric (bpy venv): orthographic, light background, clay + bronze truss
/home/claude/bpyenv/.venv/bin/python v4/render_struct.py [spp] -> out/render/structure.png + structure_cam.json"""
import sys, os, math, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'v3'))
import bpy
from mathutils import Vector
import render_blender as RB
GLB = os.path.join(HERE, 'out', 'model', 'titik-temu-v4-structure.glb')
spp = int(sys.argv[1]) if len(sys.argv) > 1 else 64
sc = RB.setup_scene(GLB, context=False)
for m in bpy.data.materials:
    if not m.use_nodes: continue
    b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not b: continue
    if m.name == 'Concrete':
        for l in list(b.inputs['Base Color'].links): m.node_tree.links.remove(l)
        b.inputs['Base Color'].default_value = (0.86, 0.85, 0.83, 1); b.inputs['Roughness'].default_value = 0.8
    if m.name == 'Bronze-Anodised':
        b.inputs['Base Color'].default_value = (0.62, 0.36, 0.14, 1); b.inputs['Metallic'].default_value = 0.6; b.inputs['Roughness'].default_value = 0.35
    if m.name == 'Glass-Opal':
        b.inputs['Base Color'].default_value = (0.9, 0.93, 0.95, 1)
        if 'Transmission Weight' in b.inputs: b.inputs['Transmission Weight'].default_value = 0.0
        b.inputs['Alpha'].default_value = 0.28; m.blend_method = 'BLEND' if hasattr(m, 'blend_method') else None
RB.lights(sc, 120, 50)
C = RB.C
cd = bpy.data.cameras.new('Cam'); cd.type = 'ORTHO'; cd.ortho_scale = 92; cd.clip_end = 2000
co = bpy.data.objects.new('Cam', cd); sc.collection.objects.link(co); sc.camera = co
az = math.radians(140); el = math.radians(30); dist = 300
tgt = Vector((C[0], C[1], 26.0))
co.location = tgt + Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))) * dist
co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler()
sc.render.engine = 'CYCLES'; sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
sc.render.resolution_x, sc.render.resolution_y = 1800, 2400
sc.view_settings.view_transform = 'AgX'; sc.view_settings.exposure = 0.35
sc.render.film_transparent = True
sc.render.filepath = os.path.join(HERE, 'out', 'render', 'structure.png')
bpy.ops.render.render(write_still=True)
# camera projection for label anchors
from bpy_extras.object_utils import world_to_camera_view
lab = json.load(open(os.path.join(HERE, 'out', 'model', 'structure_labels.json')))
out = {k: list(world_to_camera_view(sc, co, Vector(v)))[:2] for k, v in lab.items()}
json.dump(out, open(os.path.join(HERE, 'out', 'render', 'structure_cam.json'), 'w'))
print('DONE')

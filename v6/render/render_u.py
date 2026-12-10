"""Cycles renders of Titik Temu v6 from the user's own SketchUp model (assembled by assemble_u.py).

    /home/claude/bpyenv/.venv/bin/python v6/render/render_u.py <assembled.blend> <out_dir> <view>[,<view>...] [samples] [width]

views: hero (main road, Selatan gate + Laman Temu), aerial (SE bird's eye), court (rain vortex, GF court looking up),
       bridge (L1 ring bridge), dusk (SW, interior lit), west (vehicle entry), check (workbench top view with trees)
Materials: the user's SketchUp colours are kept (sRGB -> linear) and each gets the finish of the nearest entry of the
project palette (v3/render_model.py MATS): glass, water, bronze, steel, terrazzo, GRC ...
Trees: site_c.json trees (the user's site model) moved into this file's coordinates by TREE_SHIFT.
"""
import sys, os, json, math, random
import bpy, mathutils, numpy as np
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
C = mathutils.Vector((274.40, 311.48, 0.0))          # building centre (user model, m)
GF, L1 = 6.40, 12.00                                   # model z of GF floor and L1 FFL
TREE_SHIFT = (274.40 - 2704.06, 311.48 - 362.02)       # site_c.json -> this model: centre C local (44.0, 27.8) + (2660.06, 334.22)
LAT, LON = 3.448, 102.418                              # Temerloh

# palette: name -> (hex, roughness, metallic, kind)  kind: solid | glass | water
PAL = {
    'Grass': ('#7FA24E', .95, 0, 'solid'), 'Paving': ('#CFC9BE', .8, 0, 'solid'), 'Paving-Dark': ('#B9B3A7', .8, 0, 'solid'),
    'Asphalt': ('#3A3C40', .9, 0, 'solid'), 'Plinth': ('#C9C2B4', .85, 0, 'solid'), 'Terrazzo': ('#C9C6C0', .35, 0, 'solid'),
    'Terrazzo-Light': ('#E3E0DA', .35, 0, 'solid'), 'GRC-White': ('#ECEAE5', .55, 0, 'solid'), 'Plaster-White': ('#F4F2EE', .7, 0, 'solid'),
    'Roof-Panel': ('#E8EAEC', .35, .3, 'solid'), 'Bronze-Anodised': ('#2E2724', .45, .55, 'solid'), 'Fin-Bronze': ('#8F7E62', .4, .6, 'solid'),
    'Stainless': ('#C9CED3', .25, 1, 'solid'), 'Steel-Dark': ('#4A4D52', .4, .8, 'solid'), 'Timber': ('#9C6B3F', .55, 0, 'solid'),
    'Timber-Light': ('#B98A5E', .55, 0, 'solid'), 'Concrete': ('#D4D0C8', .85, 0, 'solid'), 'Shrub': ('#4A7A36', .9, 0, 'solid'),
    'Champagne': ('#D8C38A', .35, .6, 'solid'), 'Upholstery-Teal': ('#2E7D74', .9, 0, 'solid'),
    'Glass': ('#9CC5D6', .03, 0, 'glass'), 'Glass-Balustrade': ('#B9DAE6', .03, 0, 'glass'), 'Water': ('#3E8DB3', .05, 0, 'water'),
}
# the user's material names whose nearest colour would mislead
FORCE = {'Glass_Basic_01': 'Glass', 'TT43': 'Bronze-Anodised', 'TT63': 'Steel-Dark', 'TT74': 'Water', 'TT75': 'Water',
         'TT44': 'Water', '__auto_73': 'Paving', 'TT22': 'Paving-Dark', 'Asphalt_02_1K': 'Asphalt', 'Asphalt_02_1K_1': 'Asphalt', '__auto_71': 'Asphalt',
         'TT20': 'Plaster-White', 'TT48': 'Terrazzo-Light', 'TT53': 'Roof-Panel', 'TT62': 'Stainless', 'TT45': 'Stainless'}


def hex2(h): return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
def lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def make_mat(name, rgb_srgb, rough, metal, kind):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(b.outputs[0], out.inputs[0])
    c = lin(np.asarray(rgb_srgb, float))
    b.inputs['Base Color'].default_value = (*c, 1); b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if kind == 'glass':
        b.inputs['Base Color'].default_value = (0.85, 0.93, 0.96, 1)
        b.inputs['Transmission Weight'].default_value = 1.0; b.inputs['IOR'].default_value = 1.05   # thin pane: no lensing
        b.inputs['Roughness'].default_value = 0.02
    if kind == 'water':
        b.inputs['Base Color'].default_value = (*lin(hex2('#2F7FA3')), 1)
        b.inputs['Transmission Weight'].default_value = 0.6; b.inputs['IOR'].default_value = 1.33; b.inputs['Roughness'].default_value = 0.03
    m.blend_method = 'HASHED' if kind != 'solid' else 'OPAQUE'
    return m


def clean_normals():
    """SketchUp exports two-sided faces as two coincident triangles (front + back) with split normals: in Cycles each
    face then shadows its own twin and renders black. Weld, drop the back twin (keep the one with a real material),
    and use the true face normals."""
    import bmesh
    BACK = {'__auto_3', 'material', 'material_2'}
    nd = 0
    for me in bpy.data.meshes:
        a = me.attributes.get('custom_normal')
        if a is not None: me.attributes.remove(a)
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-3)
        bm.verts.index_update(); bm.faces.ensure_lookup_table()
        seen, kill = {}, []
        for f in bm.faces:
            k = frozenset(v.index for v in f.verts)
            if k in seen:
                g = seen[k]
                mg = me.materials[g.material_index].name if g.material_index < len(me.materials) and me.materials[g.material_index] else '__auto_3'
                kill.append(g if mg in BACK else f)
                if mg in BACK: seen[k] = f
            else: seen[k] = f
        kill = list(set(kill)); nd += len(kill)
        if kill: bmesh.ops.delete(bm, geom=kill, context='FACES_ONLY')
        bm.to_mesh(me); bm.free()
    print('back faces removed', nd)


def setup_materials():
    clean_normals()
    P = {k: hex2(v[0]) for k, v in PAL.items()}
    cache = {}
    for m in list(bpy.data.materials):
        if m.name.startswith('R_') or not m.use_nodes: continue
        bs = m.node_tree.nodes.get('Principled BSDF')
        if bs is None: continue
        c = np.array(bs.inputs['Base Color'].default_value[:3]); a = bs.inputs['Alpha'].default_value
        if m.name in FORCE: k = FORCE[m.name]
        elif a < 0.6: k = 'Glass'
        else: k = min((k for k in P if PAL[k][3] == 'solid'), key=lambda k: np.linalg.norm(P[k] - c))
        _, r, mt, kind = PAL[k]
        col = c if kind == 'solid' and m.name not in FORCE else P[k]
        cache[m.name] = make_mat('R_' + m.name, col, r, mt, kind)
    roof_white = make_mat('R_roof_white', hex2('#ECEDEE'), .35, .25, 'solid')
    plaster = make_mat('R_plaster', hex2('#F2F0EB'), .7, 0, 'solid')
    grass = make_mat('R_grass', hex2('#6F9A47'), .95, 0, 'solid')
    terr = make_mat('R_terrace', hex2('#BDB6A6'), .9, 0, 'solid')
    furn = make_mat('R_furn', hex2('#C9A27A'), .5, 0, 'solid')
    door = make_mat('R_door', hex2('#8C6A4A'), .5, 0, 'solid')
    sani = make_mat('R_sani', hex2('#F4F4F2'), .2, 0, 'solid')
    car = make_mat('R_car', hex2('#D9DADC'), .25, .6, 'solid')
    for o in bpy.data.objects:
        if o.type != 'MESH': continue
        coll = o.users_collection[0].name
        nm = o.name.split('.')[0]
        if nm.startswith('SketchUp_Instance'):             # the user's stepped terrain: grass tops, soil-grey risers by normal
            default = grass
        elif nm.startswith('F-'): default = furn
        elif nm.startswith('P-'): default = sani
        elif nm.startswith('DOOR'): default = door
        elif nm == 'car': default = car
        elif coll == 'ROOF': default = roof_white
        else: default = plaster
        me = o.data
        if len(o.material_slots) == 0: me.materials.append(default)
        for sl in o.material_slots:                       # SketchUp groups put most materials on the OBJECT, not the mesh
            mm = sl.material
            if mm is None or mm.name in ('__auto_3', 'material', 'material_2', 'Material') or \
                    (mm.name.startswith('__auto_71') and nm.startswith('SketchUp_Instance')): sl.material = default
            elif mm.name in cache: sl.material = cache[mm.name]
        if nm.startswith('SketchUp_Instance'):            # vertical faces of the terrace steps
            if terr.name not in me.materials: me.materials.append(terr)
            ti = list(me.materials).index(terr)
            for p in me.polygons:
                if abs(p.normal.z) < 0.5: p.material_index = ti


def ground_bvh():
    vs, ts = [], []
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.users_collection[0].name == 'SITE+GF':
            mw = o.matrix_world; me = o.data; me.calc_loop_triangles(); n = len(vs)
            vs += [mw @ v.co for v in me.vertices]; ts += [tuple(n + i for i in t.vertices) for t in me.loop_triangles]
    return BVHTree.FromPolygons(vs, ts)


KEEP_CLEAR = []                                         # camera eyes: no tree right in front of the lens
SIGHT_CLEAR = []                                        # (eye, target) sight lines kept free of canopies (dusk)


def seg_dist(p, a, b):
    ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / max(1e-9, ab.dot(ab)))); return (p - (a + ab * t)).length


def leaf_mat():
    """foliage: two greens mixed per tree instance (Object Info random) + a little translucency"""
    m = bpy.data.materials.get('R_leaf') or bpy.data.materials.new('R_leaf'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    oi = nt.nodes.new('ShaderNodeObjectInfo'); ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (*lin(hex2('#3E6B2C')), 1); ramp.color_ramp.elements[1].color = (*lin(hex2('#7A9A45')), 1)
    nt.links.new(oi.outputs['Random'], ramp.inputs[0]); nt.links.new(ramp.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.7; b.inputs['Subsurface Weight'].default_value = 0.0
    b.inputs['Transmission Weight'].default_value = 0.15
    nt.links.new(b.outputs[0], out.inputs[0]); return m


def rain_tree_mesh(k, rng):
    """a rain tree (Samanea saman) of unit height: buttressed trunk, 4-6 limbs, umbrella canopy of ~2200 leaf cards"""
    import bmesh
    bm = bmesh.new(); bark = 0; leaf = 1

    def limb(p0, p1, r0, r1, seg=7):
        d = (p1 - p0); L = d.length; q = d.normalized().to_track_quat('Z', 'Y')
        ring0, ring1 = [], []
        for i in range(seg):
            a = 2 * math.pi * i / seg; c, s_ = math.cos(a), math.sin(a)
            ring0.append(bm.verts.new(p0 + q @ mathutils.Vector((r0 * c, r0 * s_, 0))))
            ring1.append(bm.verts.new(p0 + q @ mathutils.Vector((r1 * c, r1 * s_, L))))
        for i in range(seg):
            f = bm.faces.new((ring0[i], ring0[(i + 1) % seg], ring1[(i + 1) % seg], ring1[i])); f.material_index = bark
    top = mathutils.Vector((0, 0, 0.36))
    limb(mathutils.Vector((0, 0, 0)), top, 0.055, 0.04)
    ends = []
    for j in range(rng.randint(4, 6)):
        a = 2 * math.pi * j / 5 + rng.uniform(-0.4, 0.4)
        e = mathutils.Vector((0.42 * math.cos(a), 0.42 * math.sin(a), rng.uniform(0.62, 0.74)))
        limb(top, e, 0.035, 0.012); ends.append(e)
    clumps = []                                  # canopy: ~70 leaf clumps on a flattened umbrella shell
    for _ in range(70):
        a = rng.uniform(0, 2 * math.pi); r = 0.92 * math.sqrt(rng.random()) ** 0.7
        clumps.append(mathutils.Vector((r * math.cos(a), r * math.sin(a), 0.82 - 0.30 * r * r + rng.gauss(0, 0.03))))
    for c0 in clumps[:12]:                       # twigs from the limbs to some clumps
        limb(ends[rng.randrange(len(ends))], c0, 0.012, 0.005, seg=5)
    for _ in range(16000):
        c0 = clumps[rng.randrange(len(clumps))]; cr = 0.085
        c = c0 + mathutils.Vector((rng.gauss(0, cr), rng.gauss(0, cr), rng.gauss(0, cr * 0.55)))
        n = mathutils.Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1) + 1.0)).normalized()
        q = n.to_track_quat('Z', 'Y'); sz = rng.uniform(0.009, 0.016)
        vs = [bm.verts.new(c + q @ mathutils.Vector(v)) for v in ((-sz, -sz * .5, 0), (sz, -sz * .5, 0), (sz * .7, sz * .5, 0), (-sz * .7, sz * .5, 0))]
        f = bm.faces.new(vs); f.material_index = leaf
    me = bpy.data.meshes.new(f'raintree{k}'); bm.to_mesh(me); bm.free()
    me.materials.append(make_mat('R_bark', hex2('#5E4C3C'), .95, 0, 'solid')); me.materials.append(leaf_mat())
    return me


def add_trees(bvh, seed=3):
    """rain trees from the user's site model (site_c.json), linked duplicates of 4 prototypes"""
    random.seed(seed); rng = random.Random(seed)
    trees = json.load(open(os.path.join(HERE, '..', 'site_c.json')))['trees']
    col = bpy.data.collections.new('TREES'); bpy.context.scene.collection.children.link(col)
    protos = [rain_tree_mesh(k, rng) for k in range(4)]
    n = 0
    for t in trees:
        x, y = t['x'] + TREE_SHIFT[0], t['y'] + TREE_SHIFT[1]
        if (mathutils.Vector((x, y, 0)) - C).length < 34: continue                 # works area: no trees under the building
        hit = bvh.ray_cast(mathutils.Vector((x, y, 200)), mathutils.Vector((0, 0, -1)))
        if hit[0] is None: continue
        h = min(16.0, max(8.0, (t['z1'] - t['z0']) * 1.1)); w = min(22.0, max(h * 1.2, t['r'] * 2.2))   # rain tree 12-22 m wide
        if any((mathutils.Vector((x, y, 0)) - mathutils.Vector((e[0], e[1], 0))).length < w / 2 + 10 for e in KEEP_CLEAR): continue   # no canopy over a camera
        p2 = mathutils.Vector((x, y, 0))
        if any(seg_dist(p2, mathutils.Vector((e[0], e[1], 0)), mathutils.Vector((t_[0], t_[1], 0))) < w / 2 + 2 and (p2 - mathutils.Vector((C.x, C.y, 0))).length > 26
               for e, t_ in SIGHT_CLEAR): continue          # nothing between the camera and the building
        o = bpy.data.objects.new(f'tree{n}', protos[n % 4]); col.objects.link(o)
        o.location = hit[0]; o.scale = (w, w, h); o.rotation_euler.z = random.uniform(0, 6.28); n += 1
    print('trees', n)


def add_people(bvh, seed=7):
    """simple scale figures (1.6-1.8 m) on the plaza, arcade, court and L1 bridge"""
    import bmesh
    rng = random.Random(seed)
    col = bpy.data.collections.new('PEOPLE'); bpy.context.scene.collection.children.link(col)
    cloth = [make_mat(f'R_cloth{i}', hex2(h), .85, 0, 'solid') for i, h in enumerate(['#F2F2EE', '#1F2A44', '#C4572E', '#2E7D74', '#D9A1B8', '#E8C76A', '#3A3A3A', '#9BB7D4'])]
    skin = make_mat('R_skin', hex2('#A8714F'), .6, 0, 'solid')
    spots = [(rng.uniform(12, 30), rng.uniform(110, 175), 'g') for _ in range(14)] + \
            [(rng.uniform(3.8, 8.5), rng.uniform(0, 360), GF) for _ in range(12)] + \
            [(rng.uniform(9.5, 12.8), rng.uniform(0, 360), GF) for _ in range(10)] + \
            [(rng.uniform(9.2, 11.2), rng.uniform(0, 360), L1) for _ in range(10)]
    for k, (r, deg, z) in enumerate(spots):
        x, y, _ = P(r, deg, 0)
        if z == 'g':
            hit = bvh.ray_cast(mathutils.Vector((x, y, 60)), mathutils.Vector((0, 0, -1)))
            if hit[0] is None: continue
            z = hit[0].z
        h = rng.uniform(1.6, 1.8)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.17, radius2=0.22, depth=h * 0.52,
                              matrix=mathutils.Matrix.Translation((0, 0, h * 0.26)))                 # legs + skirt
        bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.21, radius2=0.17, depth=h * 0.3,
                              matrix=mathutils.Matrix.Translation((0, 0, h * 0.67)))                 # torso
        nb = len(bm.faces)
        bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.11, matrix=mathutils.Matrix.Translation((0, 0, h * 0.9)))
        for i, f in enumerate(bm.faces): f.material_index = 1 if i >= nb else 0
        me = bpy.data.meshes.new('person'); bm.to_mesh(me); bm.free()
        me.materials.append(rng.choice(cloth)); me.materials.append(skin)
        o = bpy.data.objects.new(f'person{k}', me); col.objects.link(o); o.location = (x, y, z)
        o.scale = (1, 0.7, 1); o.rotation_euler.z = rng.uniform(0, 6.28)


def interior_day_lights():
    """daytime ceiling lights (as a real mall has on): soft panels under the L1 soffit and the L1 ceiling"""
    col = bpy.data.collections.new('DAYLIGHTS'); bpy.context.scene.collection.children.link(col)
    for z, radii in ((L1 - 1.25, (10.6, 12.2, 15.5, 19.0, 22.0)), (L1 + 3.3, (9.6, 11.0, 14.5, 18.5, 22.0))):
        for R in radii:
            n = int(2 * math.pi * R / 4.0)
            for k in range(n):
                a = 2 * math.pi * (k + 0.5) / n
                ld = bpy.data.lights.new('d', 'AREA'); ld.size = 1.2; ld.energy = 260; ld.color = (1.0, 0.95, 0.88)
                o = bpy.data.objects.new('d', ld); o.location = (C.x + R * math.cos(a), C.y + R * math.sin(a), z); col.objects.link(o)


def sun_dir(month, day, hour_local):
    """sun azimuth (deg from N, clockwise) and altitude for Temerloh (UTC+8, NOAA approx)"""
    doy = (np.datetime64(f'2026-{month:02d}-{day:02d}') - np.datetime64('2026-01-01')).astype(int) + 1
    g = 2 * math.pi / 365 * (doy - 1 + (hour_local - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g) \
          - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    tst = hour_local * 60 + eqt + 4 * LON - 60 * 8
    ha = math.radians(tst / 4 - 180); lat = math.radians(LAT)
    cz = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(ha)
    zen = math.acos(max(-1, min(1, cz)))
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(lat) - math.tan(dec) * math.cos(lat))) + 180
    return az % 360, 90 - math.degrees(zen)


def world(az, alt, strength=1.0, dusk=False):
    w = bpy.context.scene.world or bpy.data.worlds.new('W'); bpy.context.scene.world = w
    w.use_nodes = True; nt = w.node_tree; nt.nodes.clear()
    sky = nt.nodes.new('ShaderNodeTexSky'); sky.sky_type = 'NISHITA'
    sky.sun_elevation = math.radians(alt); sky.sun_rotation = math.radians(180 - az)  # Blender Nishita: 0 = sun in the south (-Y), direction (sin r, -cos r)
    sky.altitude = 50; sky.air_density = 1.2; sky.dust_density = 0.5 if not dusk else 2.0; sky.sun_intensity = 0.6
    bg = nt.nodes.new('ShaderNodeBackground'); bg.inputs[1].default_value = strength
    out = nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(sky.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0])


def interior_lights():
    """warm ring lights under each ceiling for the dusk view"""
    col = bpy.data.collections.new('LIGHTS'); bpy.context.scene.collection.children.link(col)
    for z, radii in ((L1 - 1.3, (11.5, 16.0, 21.0)), (L1 + 3.4, (12.5, 17.0, 21.5))):
        for R in radii:
            for k in range(24):
                a = 2 * math.pi * (k + 0.5) / 24
                ld = bpy.data.lights.new('l', 'POINT'); ld.energy = 900; ld.color = (1.0, 0.78, 0.52); ld.shadow_soft_size = 0.6
                o = bpy.data.objects.new('l', ld); o.location = (C.x + R * math.cos(a), C.y + R * math.sin(a), z); col.objects.link(o)
    # the rain vortex: a cool light in the court
    ld = bpy.data.lights.new('v', 'POINT'); ld.energy = 2500; ld.color = (0.6, 0.85, 1.0)
    o = bpy.data.objects.new('v', ld); o.location = (C.x, C.y, GF + 2.0); col.objects.link(o)


def camera(eye, tgt, lens=24, shift_y=0.0, level=False):
    cd = bpy.data.cameras.get('CAM') or bpy.data.cameras.new('CAM')
    cam = bpy.data.objects.get('CAM') or bpy.data.objects.new('CAM', cd)
    if cam.name not in bpy.context.scene.collection.objects: bpy.context.scene.collection.objects.link(cam)
    cam.location = eye; d = mathutils.Vector(tgt) - mathutils.Vector(eye)
    # keep verticals vertical: aim horizontally, frame with shift
    cd.lens = lens; cd.clip_start = 0.1; cd.clip_end = 3000; cd.shift_y = shift_y; cd.sensor_width = 36
    if level:                                          # two-point perspective: horizontal axis, framing by lens shift
        cam.rotation_euler = (math.pi / 2, 0, math.atan2(d.y, d.x) - math.pi / 2)
    else:
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.camera = cam


def P(r, deg, z):
    """polar point about the centre: deg from north, clockwise; z = number, or ('g', h) = h above the ground there"""
    a = math.radians(deg); return [C.x + r * math.sin(a), C.y + r * math.cos(a), z]


def ground_z(bvh, p):
    if not isinstance(p[2], tuple): return p
    hit = bvh.ray_cast(mathutils.Vector((p[0], p[1], 300)), mathutils.Vector((0, 0, -1)))
    return [p[0], p[1], (hit[0].z if hit[0] else 0.0) + p[2][1]]


VIEWS = {
    #  name: (eye, target, lens, shift_y, (month, day, hour), dusk)
    'hero':   (P(45, 140, ('g', 1.7)), P(0, 0, 11.0), 16, 0.24, (12, 10, 9.5), False),
    'aerial': (P(140, 140, 78), P(0, 0, 8), 32, 0.0, (12, 10, 10.5), False),
    'court':  (P(9.0, 200, GF + 1.6), P(0, 0, GF + 9.0), 14, 0.0, (12, 10, 12.5), False),
    'bridge': (P(10.2, 200, L1 + 1.6), P(10.2, 20, L1 + 1.6), 16, 0.10, (12, 10, 11.0), False),
    'dusk':   (P(95, 230, 22), P(0, 0, 13), 30, 0.0, (12, 10, 18.95), True),
    'south':  (P(45, 200, ('g', 1.7)), P(0, 0, 11.0), 16, 0.24, (12, 10, 10.0), False),
    'west':   (P(58, 250, ('g', 1.7)), P(0, 0, 11.0), 18, 0.20, (12, 10, 16.5), False),
}
# orthographic board views: name -> (eye offset from C, target offset, ortho scale, aspect, (month, day, hour))
ORTHO = {
    'expl':    ((150, -150, 140), (0, 0, 22), 92, 1.0, (12, 10, 10.5)),     # exploded axo: L1 +14, ROOF +30, no terrain
    'section': ((0, -300, 13), (0, 0, 13), 96, 0.5, (12, 21, 13.2)),       # cut on the E-W line through the vortex, looking north
    'plan':    ((0, 0, 400), (0, 0, 0), 150, 1.0, (12, 21, 10.0)),          # site plan 150 x 150 m, 10:00 shadows
}
for _k in range(1, 5):     # concept form steps: same axo as 'expl', building added level by level, nothing moved
    ORTHO[f'step{_k}'] = ((150, -150, 140), (0, 0, 12), 84, 0.75, (12, 10, 10.5))
EXPL = {'L1': 14.0, 'ROOF': 30.0}


def ortho_camera(v):
    eo, to, sc_, asp, _ = ORTHO[v]
    cd = bpy.data.cameras.get('CAM') or bpy.data.cameras.new('CAM')
    cam = bpy.data.objects.get('CAM') or bpy.data.objects.new('CAM', cd)
    if cam.name not in bpy.context.scene.collection.objects: bpy.context.scene.collection.objects.link(cam)
    eye = C + mathutils.Vector(eo); tgt = C + mathutils.Vector(to)
    cam.location = eye; cd.type = 'ORTHO'; cd.ortho_scale = sc_; cd.shift_y = 0
    cam.rotation_euler = (tgt - eye).to_track_quat('-Z', 'Y').to_euler()
    cd.clip_start = (abs(eo[1]) if v == 'section' else 0.1); cd.clip_end = 5000
    bpy.context.scene.camera = cam
    return asp


def set_view_state(v):
    """exploded / section / normal: move the level collections, hide terrain + trees where needed"""
    for name, dz in EXPL.items():
        for o in bpy.data.collections[name].objects:
            base = o.get('z0', None)
            if base is None: o['z0'] = o.location.z; base = o.location.z
            o.location.z = base + (dz if v == 'expl' else 0.0)
    terrain = v in ('expl',)
    step = int(v[4:]) if v.startswith('step') else 0
    for o in bpy.data.collections['SITE+GF'].objects:
        if o.name.startswith('SketchUp_Instance') or o.name.startswith('car'): o.hide_render = terrain or (step and o.name.startswith('car'))
        elif step:                                  # step 1 = the plateau only: hide the GF building (bbox centre within R30)
            bb = [o.matrix_world @ mathutils.Vector(c) for c in o.bound_box]; cx = sum((p for p in bb), mathutils.Vector()) / 8
            o.hide_render = step == 1 and (mathutils.Vector((cx.x, cx.y, 0)) - mathutils.Vector((C.x, C.y, 0))).length < 30 and cx.z > C.z - 2
        else: o.hide_render = False
    if step:
        bpy.data.collections['L1'].hide_render = step < 3; bpy.data.collections['ROOF'].hide_render = step < 4
    else:
        bpy.data.collections['L1'].hide_render = False; bpy.data.collections['ROOF'].hide_render = False
    for cn in ('TREES', 'PEOPLE'):
        if cn in bpy.data.collections: bpy.data.collections[cn].hide_render = v in ('expl', 'section') or v.startswith('step')
    far = bpy.data.objects.get('FAR_GROUND')
    if far: far.hide_render = v in ('expl', 'section', 'plan') or v.startswith('step')
    if 'DAYLIGHTS' in bpy.data.collections: bpy.data.collections['DAYLIGHTS'].hide_render = v not in ('court', 'bridge', 'section')


def line_pass(path, thick=1.1):
    """Freestyle linework only (black on transparent): every material held out, 1 sample"""
    sc = bpy.context.scene; vl = bpy.context.view_layer
    hold = bpy.data.materials.get('R_hold') or bpy.data.materials.new('R_hold')
    hold.use_nodes = True; nt = hold.node_tree; nt.nodes.clear()
    nt.links.new(nt.nodes.new('ShaderNodeHoldout').outputs[0], nt.nodes.new('ShaderNodeOutputMaterial').inputs[0])
    keep = (sc.cycles.samples, sc.render.film_transparent, sc.cycles.use_denoising, vl.material_override)
    trees = bpy.data.collections.get('TREES'); th = trees.hide_render if trees else None
    if trees: trees.hide_render = True                    # canopies would be a scribble: trees stay as tone only
    sc.cycles.samples = 1; sc.cycles.use_denoising = False; sc.render.film_transparent = True; vl.material_override = hold
    sc.render.use_freestyle = True; sc.render.line_thickness_mode = 'ABSOLUTE'; sc.render.line_thickness = thick
    fs = vl.freestyle_settings; fs.crease_angle = math.radians(140); fs.use_culling = False
    ls = fs.linesets[0] if fs.linesets else fs.linesets.new('L')
    ls.select_silhouette = ls.select_border = ls.select_crease = True; ls.select_external_contour = True
    if ls.linestyle is None: ls.linestyle = bpy.data.linestyles.get('LS') or bpy.data.linestyles.new('LS')
    ls.linestyle.color = (0.05, 0.05, 0.05); ls.linestyle.thickness = thick
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)
    sc.render.use_freestyle = False
    sc.cycles.samples, sc.render.film_transparent, sc.cycles.use_denoising, vl.material_override = keep
    if trees: trees.hide_render = th


def render(blend, out, views, samples=96, width=2000, mode='both'):
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    setup_materials(); bvh = ground_bvh()
    for v in views:
        if v in VIEWS:
            VIEWS[v] = (ground_z(bvh, VIEWS[v][0]),) + VIEWS[v][1:]; KEEP_CLEAR.append(VIEWS[v][0])
            if VIEWS[v][5]: SIGHT_CLEAR.append((VIEWS[v][0], VIEWS[v][1]))     # dusk: an open view to the lit ring
    add_trees(bvh); add_people(bvh); interior_day_lights()
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=4000, fill_type='NGON', location=(C.x, C.y, -1.0))
    far = bpy.context.object; far.name = 'FAR_GROUND'; far.data.materials.append(make_mat('R_far', hex2('#5E7F44'), .95, 0, 'solid'))
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples
    sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 6; sc.cycles.transmission_bounces = 6; sc.cycles.transparent_max_bounces = 12
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.render.film_transparent = False
    lit = False
    for v in views:
        set_view_state(v)
        sc.render.film_transparent = v in ORTHO or (v in VIEWS and VIEWS[v][5])   # board drawings + dusk: sky -> paper
        if v in ORTHO:
            asp = ortho_camera(v); mo, dd, hr = ORTHO[v][4]; dusk = False
            sc.render.resolution_x = width; sc.render.resolution_y = int(width * asp)
        else:
            eye, tgt, lens, sy, (mo, dd, hr), dusk = VIEWS[v]
            bpy.data.cameras.get('CAM') and setattr(bpy.data.cameras['CAM'], 'type', 'PERSP')
            camera(eye, tgt, lens, sy, level=v in ('hero', 'south', 'west', 'bridge'))
            sc.render.resolution_x = width; sc.render.resolution_y = int(width * 0.625)
        az, alt = sun_dir(mo, dd, hr)
        world(az, alt, 0.5 if dusk else 0.16, dusk)
        if dusk and not lit: interior_lights(); lit = True
        if 'LIGHTS' in bpy.data.collections: bpy.data.collections['LIGHTS'].hide_render = not dusk
        sc.view_settings.exposure = 0.6 if dusk else (1.0 if v in ('court', 'bridge') else 0.0)
        print('render', v, 'sun az %.0f alt %.0f' % (az, alt), flush=True)
        if mode in ('both', 'color'):
            sc.render.filepath = os.path.join(out, f'tt6_{v}.png'); bpy.ops.render.render(write_still=True)
        if mode in ('both', 'lines'):
            line_pass(os.path.join(out, f'tt6_{v}_lines.png'), thick=1.0 * width / 2400 + 0.2)


if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    render(a[0], a[1], a[2].split(','), int(a[3]) if len(a) > 3 else 96, int(a[4]) if len(a) > 4 else 2000,
           a[5] if len(a) > 5 else 'both')

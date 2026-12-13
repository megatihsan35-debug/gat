"""TITIK TEMU — cinematic presentation film (narrated, captioned, 2.39:1) of the user's model in the teal monotone.

Steps (each resumable):
    <tts venv python> v6/render/cine_u.py vo     <work>      # narration: Kokoro (local) -> work/vo/*.wav + work/timeline.json
    <bpy python>      v6/render/cine_u.py frames <work> <asm.blend> [width] [every] [samples] [shot ...]   # 3D shots, 12 fps
    python3           v6/render/cine_u.py music  <work>      # original score synthesised to the timeline -> work/music.wav
    python3           v6/render/cine_u.py post   <work> <out.mp4> [shot ...]                            # grade + titles + mix

Shot kinds: '3d' (Cycles frames of the assembled model, raw frames interpolated 12 -> 24 fps BEFORE the grade so the dot
screen stays crisp), 'map' / 'form' / 'section' (board images animated: push-ins, form steps, rain path), 'card' (type).
3D shots carry pins: labels fixed to points in the model, projected per frame in Blender (work/pins/<shot>.json).
Words in {braces} in the narration are Malay and are phonemised with the Malay voice rules.
"""
import sys, os, math, json

HERE = os.path.dirname(os.path.abspath(__file__))
FPS_R = 12          # render rate of the 3D shots
FPS = 24            # film rate
ASPECT = 2.39

# ---------------------------------------------------------------------------------------------------------------------
# the film.  keys: (eye, target) with eye/target = (r, bearing from N, z) about the ring centre;
# z = number (model z), 'GF+h' / 'L1+h', ('g', h) = h above the ground there
SHOTS = [
    dict(id='open', kind='card', secs=4.5, vo=[], cap='TEMERLOH, PAHANG'),
    dict(id='map', kind='map', min=8.0,
         vo=["Eleven states. Eleven kitchens. Eleven ways of saying: come, sit, eat."]),
    dict(id='aerial', kind='3d', min=12.0, lens=35, tod=8.6,
         keys=[((210, 95, 120), (0, 0, 8)), ((182, 122, 98), (0, 0, 9)), ((150, 148, 74), (0, 0, 10)), ((122, 168, 52), (0, 0, 10))],
         vo=["At {Temerloh}, where the {Semantan} river meets the {Pahang}, two waters become one.",
             "Here, the whole peninsula comes to one table."],
         title=('TITIK TEMU', 'SIMPUL RASA SEMENANJUNG'), title_at=0.62),
    dict(id='name', kind='card', min=4.0, vo=["{Titik Temu}. {Simpul Rasa Semenanjung}."], cap='TITIK TEMU',
         sub='SIMPUL RASA SEMENANJUNG · ESPLANADE LOCAL COMMERCIAL HUB'),
    dict(id='form', kind='form', min=11.0,
         vo=["It begins with the ground: a plateau above the road.", "Then a ring, open on four sides.",
             "A floor that floats around a void.", "And over it all, a roof that moves like water."],
         steps=['GROUND', 'THE RING', 'THE FLOATING FLOOR', 'THE WAVE ROOF']),
    dict(id='plan', kind='3d', min=9.0, lens=40, tod=11.5, down=True,
         keys=[((0, 0, 205), (0, 0, 0)), ((0, 0, 178), (0, 0, 0))], roll=(-18, 8), occlude=False,
         vo=["Four gates, open to the four directions.", "And one line, turned to the {kiblat}."],
         pins=[('TIMUR', (29, 22.5, 'GF+0')), ('SELATAN', (29, 190.5, 'GF+0')), ('TENGAH', (29, 254.2, 'GF+0')),
               ('UTARA', (29, 320.2, 'GF+0'))],      # the gates as they are in the user's model (ray-probed, not plan6)
         kiblat=True),
    dict(id='laman', kind='3d', min=11.0, lens=20, tod=9.2,
         keys=[((62, 138, ('g', 1.6)), (0, 0, 12)), ((50, 140, ('g', 1.6)), (0, 0, 11.5)), ((40, 142, ('g', 1.6)), (0, 0, 11))],
         vo=["You arrive from the main road, and the ground rises to meet you.",
             "{Laman Temu}: steps to sit on, shade to wait in, a plaza for the whole town."],
         chapter=('LAMAN TEMU', 'THE STEPPED PLAZA FROM THE MAIN ROAD')),
    dict(id='gate', kind='3d', min=7.0, lens=18, tod=9.8,
         keys=[((31, 190.5, 'GF+1.6'), (0, 190.5, 'GF+3.4')), ((22, 190.5, 'GF+1.6'), (0, 190.5, 'GF+2.8')), ((13.5, 190.5, 'GF+1.6'), (0, 190.5, 'GF+2.4'))],
         vo=["Then the building lifts its edge, and lets you in."],
         chapter=('PINTU SELATAN', 'THE SOUTH GATE, FROM THE MAIN ROAD')),
    dict(id='arcade', kind='3d', min=11.0, lens=16, tod=10.5, along=('out', 11.2),
         keys=[((11.2, 28, 'GF+1.6'), None), ((11.2, 8, 'GF+1.6'), None), ((11.2, -12, 'GF+1.6'), None)],
         vo=["Inside, every shop is a state. {Pahang}. {Melaka}. {Negeri Sembilan}.",
             "Each in its own colour, each with its own story, all on one shared floor."],
         accent=['PAHANG', 'MELAKA', 'N. SEMBILAN', 'JOHOR', 'SELANGOR', 'PERAK', 'P. PINANG', 'KEDAH'], chapter=('ARKED', 'THE SHOP ARCADE')),
    dict(id='court', kind='3d', min=9.0, lens=14, tod=12.4,
         keys=[((13, 150, 'GF+1.6'), (0, 0, 'GF+3')), ((9, 152, 'GF+1.6'), (0, 0, 'GF+6')), ((6.0, 155, 'GF+1.6'), (0, 0, 'GF+24'))],
         vo=["And then the light opens.", "You are standing at the heart."],
         chapter=('LAMAN DALAM', 'THE COURT UNDER THE OCULUS')),
    dict(id='section', kind='section', min=11.0,
         vo=["Rain falls on the wave roof.", "It gathers, it turns, and it pours through the oculus, into the pool at the centre.",
             "Nothing is wasted."]),
    dict(id='pool', kind='3d', min=8.0, lens=20, tod=12.8,
         keys=[((6.9, 232, 'GF+0.9'), (0, 0, 'GF+2.0')), ((6.8, 252, 'GF+0.9'), (0, 0, 'GF+3.5')), ((6.6, 272, 'GF+1.0'), (0, 0, 'GF+6.0'))],
         vo=["Water at the centre: the first thing every kitchen needs, and the oldest reason to meet."],
         pins=[('RAIN VORTEX', (0, 0, 'GF+5.0'))], chapter=('PUSARAN HUJAN', 'THE RAIN VORTEX')),
    dict(id='bridge', kind='3d', min=10.0, lens=16, tod=11.0,
         keys=[((11.0, 199.5, 'L1+1.6'), (10.2, 24, 'L1+1.4')), ((11.0, 195, 'L1+1.6'), (10.2, 52, 'L1+1.4')), ((11.0, 190.5, 'L1+1.6'), (10.2, 80, 'L1+1.4'))],
         vo=["Above, the bridge runs round the void.", "Fifteen metre spans, two columns to a frame, so every floor stays open."],
         pins=[('RING A COLUMNS · R9.0', (9.0, 45, 'L1+2.4')), ('L1 BRIDGE · R8.8-11.6', (10.2, 70, 'L1+0.2'))],
         chapter=('JAMBATAN', 'THE L1 RING BRIDGE')),
    dict(id='roof', kind='3d', min=9.0, lens=24, tod=10.0,
         keys=[((72, 282, 34), (0, 0, 15)), ((61, 253, 37), (0, 0, 15)), ((53, 225, 40), (0, 0, 14))],
         vo=["The roof rises at the gates and dips between them, like the river outside.",
             "It shades the walk, and it catches the sky."],
         chapter=('GELOMBANG', 'THE WAVE ROOF')),
    dict(id='senja', kind='3d', min=12.0, lens=30, tod=18.95, dusk=True,
         keys=[((112, 244, 27), (0, 0, 13)), ((98, 231, 22), (0, 0, 13)), ((84, 218, 18), (0, 0, 12.5))],
         vo=["And when the sun goes down over {Temerloh}, the ring becomes a lantern:",
             "a light on the plateau, for everyone coming home."],
         chapter=('SENJA', 'DUSK')),
    dict(id='end', kind='card', min=9.0, vo=["{Titik Temu}. Where the peninsula meets."], cap='TITIK TEMU',
         sub='SIMPUL RASA SEMENANJUNG', credits=['BAAR 3101 ARCHITECTURAL DESIGN 5 · KAED IIUM', 'MEGAT MUHAMMAD IHSAN']),
]
SHOT = {s['id']: s for s in SHOTS}
VOICE, SPEED = 'af_heart', 0.86
LEAD, TAIL, GAP = 0.9, 1.3, 0.55     # narration starts LEAD s into a shot, ends >= TAIL s before the cut, GAP between lines


def timeline(work):
    with open(os.path.join(work, 'timeline.json')) as f: return json.load(f)


# ---------------------------------------------------------------------------------------------------------------------
# narration (Kokoro, local)
def vo(work):
    import re, numpy as np, soundfile as sf
    from kokoro_onnx import Kokoro
    from kokoro_onnx.tokenizer import Tokenizer
    tts = os.path.join(os.path.dirname(sys.executable), '..', '..')
    k = Kokoro(os.path.join(tts, 'kokoro-v1.0.onnx'), os.path.join(tts, 'voices-v1.0.bin')); tk = Tokenizer()
    FIX = {'titik': 'tˈitiʔ', 'kiblat': 'kˈiblat'}
    od = os.path.join(work, 'vo'); os.makedirs(od, exist_ok=True)

    def phon(line):
        out = []
        for part in re.split(r'(\{[^}]*\})', line):
            if not part: continue
            if part.startswith('{'):
                ws = [FIX.get(w.lower()) or tk.phonemize(w, 'ms') for w in part[1:-1].split()]
                out.append(' '.join(ws))
            else:
                out.append(tk.phonemize(part, 'en-us'))
        return ' '.join(out).replace(' ,', ',').replace(' .', '.').replace(' :', ':')

    t = 0.0; tl = []
    for s in SHOTS:
        lines = []
        for i, line in enumerate(s.get('vo', [])):
            fp = os.path.join(od, f"{s['id']}_{i}.wav")
            if not os.path.exists(fp):
                a, sr = k.create(phon(line), voice=VOICE, speed=SPEED, is_phonemes=True); sf.write(fp, a, sr)
            d = sf.info(fp).duration; lines.append(dict(text=line.replace('{', '').replace('}', ''), wav=fp, dur=d))
        talk = sum(l['dur'] for l in lines) + GAP * max(0, len(lines) - 1)
        secs = s.get('secs') or max(s.get('min', 4.0), LEAD + talk + TAIL)
        if s['kind'] == '3d': secs = math.ceil(secs * FPS_R) / FPS_R
        at = t + LEAD
        for l in lines: l['at'] = round(at, 3); at += l['dur'] + GAP
        tl.append(dict(id=s['id'], t0=round(t, 3), secs=round(secs, 3), lines=lines)); t += secs
    with open(os.path.join(work, 'timeline.json'), 'w') as f: json.dump(tl, f, indent=1)
    for e in tl: print(f"{e['id']:8s} {e['t0']:6.1f}  {e['secs']:5.1f}s  " + ' | '.join(l['text'] for l in e['lines']))
    print('total', round(t, 1), 's')


# ---------------------------------------------------------------------------------------------------------------------
# 3D shots (Blender)
def catmull(ps, t):
    n = len(ps) - 1
    if n == 0: return tuple(ps[0])
    u = min(t * n, n - 1e-9); i = int(u); f = u - i
    p0 = ps[max(i - 1, 0)]; p1 = ps[i]; p2 = ps[i + 1]; p3 = ps[min(i + 2, n)]
    return tuple(0.5 * ((2 * b) + (-a + c) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (-a + 3 * b - 3 * c + d) * f ** 3)
                 for a, b, c, d in zip(p0, p1, p2, p3))


def ease(t): return t * t * (3 - 2 * t)
def ease_soft(t): return 0.5 * ease(t) + 0.5 * t        # never quite stops: a slow dolly, not a stop-start


STATE_COL = {'PAHANG': '#6FB3D2', 'JOHOR': '#E8B523', 'MELAKA': '#B83A2E', 'N. SEMBILAN': '#9A6A45', 'SELANGOR': '#8CC63F',
             'PERAK': '#C9A27A', 'P. PINANG': '#E46F8C', 'KEDAH': '#4E8F3A'}      # v3/interior.py ST (Crit 1 state palette)


def shop_colours(R, sc, states, shots):
    """find the shops in the user's model (glass front, back wall behind it, ray-probed from the arcade) and give each a
    feature back wall in its state colour (interior study: one unique layer per shop); the grade keeps the arcade's
    saturated colours (an accent pass cannot see through the shop glass). Shops met first along the arcade
    shot get the first states. Returns pins [(state, (r, b, z))]."""
    import bpy, mathutils
    if not states: return []
    dg = bpy.context.evaluated_depsgraph_get()
    def xy(r, b): return R.C.x + r * math.sin(math.radians(b)), R.C.y + r * math.cos(math.radians(b))
    hits = []                                                       # (bearing, back wall R, glass R)
    for b2 in range(0, 720):
        b = b2 / 2; x, y = xy(10.5, b); o = mathutils.Vector((x, y, R.GF + 1.5)); tx, ty = xy(30, b)
        d = (mathutils.Vector((tx, ty, o.z)) - o).normalized(); r_gl = r_wall = None
        for _ in range(7):
            h, loc, nrm, idx, ob, _m = sc.ray_cast(dg, o, d, distance=25)
            if not h: break
            mat = None
            try: mat = ob.material_slots[ob.data.polygons[idx].material_index].material
            except Exception: pass
            gl = bool(mat and mat.node_tree and mat.node_tree.nodes.get('Principled BSDF') and
                      mat.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value > 0.5)
            rr = math.hypot(loc.x - R.C.x, loc.y - R.C.y); o = loc + d * 0.03
            if r_gl is None:
                if gl and 13.5 < rr < 17.5: r_gl = rr; continue
                if rr > 13.5: break                                 # a solid wall first: not a shop
                continue
            if gl or ob.name.split('.')[0].startswith(('F-', 'P-', 'DOOR')): continue   # shelves, counters, doors
            if 18.0 < rr < 23.5: r_wall = rr
            break
        if r_gl and r_wall: hits.append((b, r_wall, r_gl))
    groups = []
    for hb in hits:
        if groups and hb[0] - groups[-1][-1][0] <= 1.0: groups[-1].append(hb)
        else: groups.append([hb])
    if len(groups) > 1 and groups[0][0][0] == 0 and groups[-1][-1][0] >= 359.5: groups[0] = groups.pop() + groups[0]
    groups = [g for g in groups if len(g) >= 6]                    # >= 3 deg: a shop, not a gap between mullions
    ac = [s for s in shots if s.get('accent')]
    b0 = ac[0]['keys'][0][0][1] if ac else 0; dirn = -1 if ac and ac[0]['keys'][-1][0][1] < b0 else 1
    def along(g):                                                  # distance along the arcade route from its start
        bc = g[len(g) // 2][0]; return ((bc - b0) * dirn) % 360
    groups.sort(key=along)
    pins = []
    for st, g in zip(states, groups):
        col = R.make_mat('R_state_' + st, R.hex2(STATE_COL[st]), .6, 0, 'solid')
        g = g[1:-1]; bs = [h[0] for h in g]; rs = [h[1] for h in g]; rg = min(h[2] for h in g)
        rs = [sorted(rs[max(0, i - 3):i + 4])[len(rs[max(0, i - 3):i + 4]) // 2] - 0.06 for i in range(len(rs))]   # median: shelves out
        verts = []; faces = []
        for i, (bb, rw) in enumerate(zip(bs, rs)):
            x, y = xy(rw, bb); verts += [(x, y, R.GF + 0.15), (x, y, R.GF + 3.2)]
            if i: faces.append((2 * i - 2, 2 * i, 2 * i + 1, 2 * i - 1))
        b_lo, b_hi = bs[0], bs[-1]
        me = bpy.data.meshes.new('state_' + st); me.from_pydata(verts, [], faces); me.materials.append(col)
        ob = bpy.data.objects.new('state_' + st, me); sc.collection.objects.link(ob)
        pins.append((st, (rg - 0.5, bs[len(bs) // 2] % 360, 'GF+2.7')))
        print('shop', st, round(b_lo, 1), round(b_hi, 1), 'wall R', round(rw, 2), flush=True)
    return pins


def opal_rooflights(R):
    """the user's glass faces on the roof (TT37) outside the oculus funnel: opal rooflights (frosted), so from above they
    read as light panes, not black holes into the dark interior. The funnel glazing (inside R9.5) stays clear."""
    import bpy
    opal = R.make_mat('R_opal', R.hex2('#E6ECEC'), .5, 0, 'solid')
    b = opal.node_tree.nodes['Principled BSDF']; b.inputs['Transmission Weight'].default_value = 0.35; b.inputs['Roughness'].default_value = 0.55
    n = 0
    for o in bpy.data.collections['ROOF'].all_objects:
        if o.type != 'MESH': continue
        slots = [i for i, sl in enumerate(o.material_slots) if sl.material and sl.material.name in ('R_TT37', 'R_Glass_Basic_01')]
        if not slots: continue
        me = o.data; me.materials.append(opal); k = len(o.material_slots) - 1; o.material_slots[k].link = 'DATA'
        mw = o.matrix_world
        for p in me.polygons:
            if p.material_index in slots:
                c = mw @ p.center
                if math.hypot(c.x - R.C.x, c.y - R.C.y) > 9.5: p.material_index = k; n += 1
    print('opal rooflights', n, flush=True)
    # holes in the top shell show the dark back of the soffit under it: seen straight from the camera, a back face of a
    # roof-only material reads as lit roof (light paths unchanged, so nothing else in the scene changes)
    roof_m, other_m = set(), set()
    for o in bpy.data.objects:
        if o.type != 'MESH': continue
        ms = {sl.material.name for sl in o.material_slots if sl.material}
        (roof_m if o.users_collection[0].name == 'ROOF' else other_m).update(ms)
    for mn in roof_m - other_m - {'R_opal', 'R_TT37', 'R_Glass_Basic_01'}:
        m = bpy.data.materials[mn]; nt = m.node_tree; out = next(nd for nd in nt.nodes if nd.type == 'OUTPUT_MATERIAL')
        src = out.inputs['Surface'].links[0].from_socket if out.inputs['Surface'].links else None
        if src is None: continue
        geo = nt.nodes.new('ShaderNodeNewGeometry'); lp = nt.nodes.new('ShaderNodeLightPath')
        mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
        nt.links.new(geo.outputs['Backfacing'], mul.inputs[0]); nt.links.new(lp.outputs['Is Camera Ray'], mul.inputs[1])
        em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (0.86, 0.88, 0.88, 1); em.inputs['Strength'].default_value = 1.0
        mx = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(mul.outputs[0], mx.inputs[0]); nt.links.new(src, mx.inputs[1]); nt.links.new(em.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs['Surface'])
    print('roof back faces lit:', sorted(roof_m - other_m), flush=True)


def frames(work, blend, width=1280, every=1, samples=4, only=None, preview=False):
    import bpy, mathutils
    from bpy_extras.object_utils import world_to_camera_view
    sys.path.insert(0, HERE)
    import render_u as R
    bpy.ops.wm.open_mainfile(filepath=blend)
    R.setup_materials(); opal_rooflights(R); bvh = R.ground_bvh()
    tl = {e['id']: e for e in timeline(work)}
    shots = [s for s in SHOTS if s['kind'] == '3d' and (not only or s['id'] in only)]
    for s in SHOTS:                                         # every ground-level eye is kept clear of trees
        if s['kind'] != '3d': continue
        for e, _ in s['keys']:
            if not isinstance(e[2], (int, float)) or s.get('dusk'): R.KEEP_CLEAR.append(R.P(e[0], e[1], 0))
            if s.get('dusk') or s['id'] in ('aerial', 'roof'): R.SIGHT_CLEAR.append((R.P(e[0], e[1], 0), R.P(0, 0, 0)))
    R.add_trees(bvh); R.add_people(bvh); R.interior_day_lights()
    sc = bpy.context.scene
    shop_pins = shop_colours(R, sc, SHOT['arcade']['accent'], [SHOT['arcade']])     # always: the same building in every shot
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=4000, fill_type='NGON', location=(R.C.x, R.C.y, -1.0))
    far = bpy.context.object; far.name = 'FAR_GROUND'; far.data.materials.append(R.make_mat('R_far', R.hex2('#5E7F44'), .95, 0, 'solid'))
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples
    sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 4; sc.cycles.transmission_bounces = 4; sc.cycles.transparent_max_bounces = 8
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.render.resolution_x = width; sc.render.resolution_y = int(round(width / ASPECT / 2)) * 2
    for o in bpy.data.collections['SITE+GF'].objects: o.hide_render = False
    cd = bpy.data.cameras.new('CCAM'); cam = bpy.data.objects.new('CCAM', cd); sc.collection.objects.link(cam); sc.camera = cam
    cd.sensor_width = 36; cd.sensor_fit = 'HORIZONTAL'; cd.clip_start = 0.1; cd.clip_end = 4000
    dg = bpy.context.evaluated_depsgraph_get()

    def zof(z, x, y):
        if isinstance(z, tuple): return R.ground_z(bvh, [x, y, z])[2]
        if isinstance(z, str):
            base, dz = z.replace('-', '+-').split('+', 1); return {'GF': R.GF, 'L1': R.L1}[base] + float(dz)
        return z

    def xy(r, b): return R.C.x + r * math.sin(math.radians(b)), R.C.y + r * math.cos(math.radians(b))

    def pt(p):
        x, y = xy(p[0], p[1]); return mathutils.Vector((x, y, zof(p[2], x, y)))

    def project(co, occ=True):
        v = world_to_camera_view(sc, cam, co)
        vis = v.z > 0 and -0.05 < v.x < 1.05 and -0.05 < v.y < 1.05
        if vis and occ:                                     # hidden behind the building?
            d = co - cam.location; hit, loc, *_ = sc.ray_cast(dg, cam.location, d.normalized(), distance=d.length - 0.6)
            vis = not hit
        return [round(v.x, 4), round(1 - v.y, 4), bool(vis)]

    lit = False
    for s in shots:
        sid = s['id']; n = int(round(tl[sid]['secs'] * FPS_R)); dusk = s.get('dusk', False)
        od = os.path.join(work, 'prev' if preview else 'frames', sid); os.makedirs(od, exist_ok=True)
        if dusk:
            az, alt = R.sun_dir(12, 10, s['tod']); R.world(az, alt, 0.5, True)
            if not lit: R.interior_lights(); lit = True
        else:
            az, alt = R.sun_dir(12, 10, s['tod']); R.world(az, alt, 0.16)
        if 'LIGHTS' in bpy.data.collections: bpy.data.collections['LIGHTS'].hide_render = not dusk
        sc.render.film_transparent = dusk
        inside = sid in ('gate', 'arcade', 'court', 'pool', 'bridge')
        bpy.data.collections['DAYLIGHTS'].hide_render = not inside
        sc.view_settings.exposure = 0.25 if inside else (0.6 if dusk else 0.0)
        cd.lens = s['lens']
        keys = s['keys']; eyes = [(e[0], e[1]) for e, _ in keys]; ez = [e[2] for e, _ in keys]
        fr_list = [0, n // 2, n - 1] if preview else range(0, n, every)
        pins = {}
        for f in fr_list:
            t = ease_soft(f / max(1, n - 1))
            r, b = catmull(eyes, t); x, y = xy(r, b)
            z = catmull([(zof(zz, x, y),) for zz in ez], t)[0]
            eye = mathutils.Vector((x, y, z)); cam.location = eye
            if s.get('down'):
                roll = s['roll'][0] + (s['roll'][1] - s['roll'][0]) * t
                cam.rotation_euler = (0, 0, math.radians(-roll))
            else:
                if s.get('along'):
                    side, rr = s['along']; dirn = 1 if eyes[-1][1] > eyes[0][1] else -1
                    tx, ty = xy(rr + (2.4 if side == 'out' else -2.6), b + dirn * 17); tz = z - 0.15
                else:
                    tr = catmull([(k[1][0], k[1][1]) for k in keys], t); tx, ty = xy(tr[0], tr[1])
                    tz = catmull([(zof(k[1][2], tx, ty),) for k in keys], t)[0]
                cam.rotation_euler = (mathutils.Vector((tx, ty, tz)) - eye).to_track_quat('-Z', 'Y').to_euler()
            bpy.context.view_layer.update()
            occ = s.get('occlude', True)
            pf = {lab: project(pt(p), occ) for lab, p in s.get('pins', []) + (shop_pins if s.get('accent') else [])}
            if s.get('kiblat'):
                pf['_C'] = project(pt((0, 0, 'GF+0')), False); pf['_K'] = project(pt((62, 292.3, 'GF+0')), False)
                pf['_N'] = project(pt((40, 0, 'GF+0')), False)
                pf['KIBLAT 292.3°'] = project(pt((36, 292.3, 'GF+0')), False)
            pins[f] = pf
            fp = os.path.join(od, f'f{f:04d}.png')
            if os.path.exists(fp): continue
            sc.frame_current = f
            sc.render.filepath = fp; bpy.ops.render.render(write_still=True)
            if f % 24 == 0: print(sid, 'frame', f, '/', n, flush=True)
        if not preview:
            pd = os.path.join(work, 'pins'); os.makedirs(pd, exist_ok=True)
            with open(os.path.join(pd, sid + '.json'), 'w') as fh: json.dump(dict(n=n, pins=pins), fh)


if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    cmd, work = a[0], a[1]; os.makedirs(work, exist_ok=True)
    if cmd == 'vo': vo(work)
    elif cmd in ('frames', 'preview'):
        blend = a[2]; width = int(a[3]) if len(a) > 3 else 1280
        every = int(a[4]) if len(a) > 4 else 1; samples = int(a[5]) if len(a) > 5 else 4
        frames(work, blend, width, every, samples, a[6:] or None, preview=(cmd == 'preview'))

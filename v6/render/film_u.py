"""Walkthrough film of the user's model in the board style (teal halftone), Workbench frames screened by style.py:

    /home/claude/bpyenv/.venv/bin/python v6/render/film_u.py <assembled.blend> <frames_dir> [width] [fps] [every] [samples]
    python3 v6/render/film_u.py post <frames_dir> <out.mp4>        # halftone + titles + ffmpeg (12 fps, 24 fps file)

Cycles at 4 samples + denoise is enough under the dot screen; persistent data keeps the BVH between frames.

Shots (seconds): 1 aerial approach from the SE, 2 up the Laman Temu steps to the gate, 3 through the arcade into the
court and up to the oculus, 4 round the L1 ring bridge, 5 rise out to the aerial. Camera paths are Catmull-Rom
through the keys below (P(r, bearing, z) about the centre; ('g', h) = h above the ground there).
"""
import sys, os, math

SHOTS = [  # (title, sub, seconds, [(eye, target), ...] keys)
    ('TITIK TEMU', 'SIMPUL RASA SEMENANJUNG · TEMERLOH', 7.0,
     [((170, 135, 80), (0, 0, 12)), ((120, 140, 55), (0, 0, 11)), ((80, 145, 30), (0, 0, 10))]),
    ('LAMAN TEMU', 'THE STEPS UP FROM THE MAIN ROAD', 8.0,
     [((46, 140, ('g', 1.7)), (0, 0, 11)), ((38, 141, ('g', 1.7)), (0, 0, 10.5)), ((31, 143, ('g', 1.7)), (0, 0, 10))]),
    ('THE COURT', 'UNDER THE RAIN VORTEX', 8.0,
     [((22, 150, 'GF+1.6'), (0, 0, 'GF+3')), ((13, 152, 'GF+1.6'), (0, 0, 'GF+5')), ((6.5, 155, 'GF+1.6'), (0, 0, 'GF+24'))]),
    ('JAMBATAN', 'THE L1 RING BRIDGE, ACROSS THE COURT', 8.0,
     [((11.0, 203, 'L1+1.6'), (10.2, 25, 'L1+1.4')), ((11.0, 196, 'L1+1.6'), (10.2, 55, 'L1+1.4')), ((11.0, 189, 'L1+1.6'), (10.2, 85, 'L1+1.4'))]),
    ('GELOMBANG', 'THE WAVE ROOF FROM ABOVE', 7.0,
     [((40, 250, 30), (0, 0, 16)), ((80, 235, 50), (0, 0, 14)), ((125, 225, 70), (0, 0, 12))]),
    ('SENJA', 'DUSK: THE RING LIT FROM INSIDE', 8.0,
     [((104, 240, 25), (0, 0, 13)), ((94, 229, 21), (0, 0, 13)), ((84, 218, 18), (0, 0, 12.5))]),
]
DUSK = {'SENJA'}          # dusk shots: evening sky + warm interior lights, warm glow kept in the halftone


def catmull(ps, t):
    """Catmull-Rom through points ps (list of tuples), t in 0..1"""
    n = len(ps) - 1; u = min(t * n, n - 1e-9); i = int(u); f = u - i
    p0 = ps[max(i - 1, 0)]; p1 = ps[i]; p2 = ps[i + 1]; p3 = ps[min(i + 2, n)]
    return tuple(0.5 * ((2 * b) + (-a + c) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (-a + 3 * b - 3 * c + d) * f ** 3)
                 for a, b, c, d in zip(p0, p1, p2, p3))


def ease(t): return t * t * (3 - 2 * t)


def frames_blender(blend, out, width=960, fps=12, every=1, samples=4):
    import bpy, mathutils
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import render_u as R
    bpy.ops.wm.open_mainfile(filepath=blend)
    R.setup_materials(); bvh = R.ground_bvh()
    # keep the cameras clear of trees: every key eye is a clear point
    for _, _, _, keys in SHOTS:
        for e, _ in keys:
            if isinstance(e[2], tuple) or isinstance(e[2], str): R.KEEP_CLEAR.append(R.P(e[0], e[1], 0))
    for t, _, _, keys in SHOTS:            # dusk: nothing between the camera path and the lit ring
        if t in DUSK:
            for e, _ in keys: R.SIGHT_CLEAR.append((R.P(e[0], e[1], 0), R.P(0, 0, 0)))
    R.add_trees(bvh); R.add_people(bvh)
    R.interior_day_lights()
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=4000, fill_type='NGON', location=(R.C.x, R.C.y, -1.0))
    far = bpy.context.object; far.name = 'FAR_GROUND'; far.data.materials.append(R.make_mat('R_far', R.hex2('#5E7F44'), .95, 0, 'solid'))
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples
    sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 4; sc.cycles.transmission_bounces = 4; sc.cycles.transparent_max_bounces = 8
    sc.render.use_persistent_data = True                          # static scene: keep the BVH between frames
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    az, alt = R.sun_dir(12, 10, 10.0); R.world(az, alt, 0.16)
    sc.render.resolution_x = width; sc.render.resolution_y = int(width * 9 / 16); sc.render.film_transparent = False
    for o in bpy.data.collections['SITE+GF'].objects: o.hide_render = False
    cd = bpy.data.cameras.new('FCAM'); cam = bpy.data.objects.new('FCAM', cd); sc.collection.objects.link(cam); sc.camera = cam
    cd.sensor_width = 36; cd.clip_start = 0.1; cd.clip_end = 3000

    def zof(z, x, y):
        if isinstance(z, tuple): return R.ground_z(bvh, [x, y, z])[2]
        if isinstance(z, str):
            base, dz = z.split('+'); return {'GF': R.GF, 'L1': R.L1}[base] + float(dz)
        return z

    def xy(r, b): return R.C.x + r * math.sin(math.radians(b)), R.C.y + r * math.cos(math.radians(b))
    k = 0
    lit = False
    for si, (title, sub, secs, keys) in enumerate(SHOTS):
        n = int(round(secs * fps)); dusk = title in DUSK
        if dusk:
            az, alt = R.sun_dir(12, 10, 18.95); R.world(az, alt, 0.5, True)
            if not lit: R.interior_lights(); lit = True
        else:
            az, alt = R.sun_dir(12, 10, 10.0); R.world(az, alt, 0.16)
        if 'LIGHTS' in bpy.data.collections: bpy.data.collections['LIGHTS'].hide_render = not dusk
        sc.render.film_transparent = dusk                      # dusk sky -> paper in the post
        eyes = [(r, b) for (r, b, _), _ in keys]; ez = [z for (_, _, z), _ in keys]
        for f in range(0, n, every):
            t = ease(f / max(1, n - 1))
            r, b = catmull(eyes, t); x, y = xy(r, b)
            # height: interpolate the key heights resolved at the current eye
            zs = [zof(z, x, y) for z in ez]; z = catmull([(v,) for v in zs], t)[0]
            tgt = keys[0][1]
            if tgt[0] == 't':           # along the ring bridge: look ahead along the walk, a little inwards
                r2, b2 = catmull(eyes, min(1, t + 0.12)); tx, ty = xy(r2 - 2.5, b2 - 14); tz = zof(tgt[1], tx, ty)
            else:
                tr = catmull([(kk[1][0], kk[1][1]) for kk in keys], t); tzs = [zof(kk[1][2], x, y) for kk in keys]
                tx, ty = xy(tr[0], tr[1]); tz = catmull([(v,) for v in tzs], t)[0]
            eye = mathutils.Vector((x, y, z)); look = mathutils.Vector((tx, ty, tz))
            cam.location = eye; cam.rotation_euler = (look - eye).to_track_quat('-Z', 'Y').to_euler()
            cd.lens = 14 if si in (2, 3) else (18 if si == 1 else (30 if dusk else 26))
            inside = si in (2, 3); bpy.data.collections['DAYLIGHTS'].hide_render = not inside
            sc.view_settings.exposure = 1.0 if inside else (0.6 if dusk else 0.0)
            fp = os.path.join(out, f'f{k + f:05d}.png')
            if os.path.exists(fp): continue                     # resume: frames already made stay
            sc.render.filepath = fp; bpy.ops.render.render(write_still=True)
            if f % 12 == 0: print('shot', si, 'frame', f, '/', n, flush=True)
        k += n


def post(frames, out_mp4, fps=12):
    """screen every frame (style.halftone) and set the shot titles in the user's caps, then ffmpeg"""
    import glob, subprocess
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    import numpy as np
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import style
    fs = sorted(glob.glob(os.path.join(frames, 'f*.png'))); od = os.path.join(frames, 'ht'); os.makedirs(od, exist_ok=True)
    FD = '/usr/share/fonts/truetype/liberation/'
    starts = []; acc = 0
    for title, sub, secs, _ in SHOTS: starts.append((acc, title, sub)); acc += int(round(secs * fps))
    for i, p in enumerate(fs):
        im = Image.open(p)
        if im.mode == 'RGBA':                                       # transparent dusk sky = paper
            bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im); im = bg
        im = im.convert('RGB'); W, H = im.size
        g = np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(0.6)), float)
        gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1])); gy = np.abs(np.diff(g, axis=0, prepend=g[:1]))
        a = np.asarray(im, float); veg = (a[..., 1] > a[..., 0] + 8) & (a[..., 1] > a[..., 2] + 8)
        edge = (((gx + gy) > 40) & ~veg).astype(np.uint8) * 255         # ink where the shading jumps, not in the leaves
        ln = Image.new('RGBA', im.size, (0, 0, 0, 0)); ln.putalpha(Image.fromarray(edge).filter(ImageFilter.MaxFilter(1)))
        ln = Image.merge('RGBA', (Image.new('L', im.size, 20),) * 3 + (ln.split()[3],))
        s0_, t_, _ = max((s for s in starts if s[0] <= i), key=lambda s: s[0])
        kw = dict(glow=1.0, gamma=1.5) if t_ in DUSK else {}
        fr = style.halftone(im, ln, max(3, W // 320), sky_white=True, veg_lift=0.35, **kw)
        # title card: the shot title fades in for the first 2.5 s of each shot
        s0, t, sub = max((s for s in starts if s[0] <= i), key=lambda s: s[0]); dt = (i - s0) / fps
        if dt < 3.0:
            a = min(1, dt / 0.5, (3.0 - dt) / 0.5); d = ImageDraw.Draw(fr, 'RGBA'); u = W / 1280
            f1 = ImageFont.truetype(FD + 'LiberationSans-Bold.ttf', int(34 * u)); f2 = ImageFont.truetype(FD + 'LiberationSans-Regular.ttf', int(15 * u))
            x0, y0 = int(48 * u), int(H - 120 * u)
            d.ellipse([x0, y0, x0 + int(30 * u), y0 + int(30 * u)], outline=(20, 20, 20, int(255 * a)), width=max(1, int(2 * u)))
            d.text((x0 + int(44 * u), y0 - int(4 * u)), t, font=f1, fill=(20, 20, 20, int(255 * a)))
            d.line([x0 + int(42 * u), y0 + int(38 * u), x0 + int(560 * u), y0 + int(38 * u)], fill=(20, 20, 20, int(255 * a)), width=max(1, int(2 * u)))
            d.text((x0 + int(44 * u), y0 + int(44 * u)), sub, font=f2, fill=(63, 122, 128, int(255 * a)))
        fr.save(os.path.join(od, f'h{i:05d}.png'))
        if i % 48 == 0: print('post', i, '/', len(fs), flush=True)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(fps), '-i', os.path.join(od, 'h%05d.png'),
                    '-vf', 'minterpolate=fps=24:mi_mode=blend', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart', out_mp4], check=True)
    print('film', out_mp4)


if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if a[0] == 'post':
        post(a[1], a[2])
    else:
        frames_blender(a[0], a[1], int(a[2]) if len(a) > 2 else 960, int(a[3]) if len(a) > 3 else 12, int(a[4]) if len(a) > 4 else 1,
                       int(a[5]) if len(a) > 5 else 4)

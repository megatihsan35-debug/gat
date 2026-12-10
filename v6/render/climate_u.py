"""Climate analysis of Titik Temu v6 on the user's own SketchUp model (assembled by assemble_u.py).

    /home/claude/bpyenv/.venv/bin/python v6/render/climate_u.py <assembled.blend> <out.npz>

1. SUN HOURS   direct-sun hours on the top surfaces of the site (1.0 m grid) and on the GF floor under the building
               (0.5 m grid) for 21 Mar, 21 Jun, 21 Dec - ray cast to the sun every 15 min while it is above 5 deg.
2. SHADING     % of the court / arcade / Laman Temu plaza in shade, hour by hour (same dates).
3. RAIN        roof heightfield (0.5 m) + steepest-descent routing: which roof area drains to the rain-vortex oculus
               and which to the perimeter; storm volumes are computed in climate_fig.py from the areas.
4. SKY VIEW    cosine-weighted sky view factor on the GF floor (a proxy for daylight, NOT a daylight-factor simulation).
Sun position: NOAA approximation for Temerloh 3.448 N 102.418 E, UTC+8 (solar noon is about 13:10 local time).
No trees are included (the result is the building and terrain alone).
"""
import sys, os, math
import bpy, mathutils, numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_u as R

DATES = {'21 MAR': (3, 21), '21 JUN': (6, 21), '21 DEC': (12, 21)}
STEP = 0.25                      # h
ZONES = {'COURT': (0.0, 8.8), 'ARCADE': (9.0, 13.0)}      # radii (m) from the user's GF plan notes


GLASS = {'TT37', 'TT38', 'TT74', 'TT75', 'TT12', 'Glass_Basic_01'}     # the user's transparent materials (alpha < 0.9)


def bvh_of(colls=None, skip_glass=False):
    """one BVH of the model; skip_glass: glazing and water let the sun / sky through (they still count as roof for rain)"""
    vs, ts = [], []
    for o in bpy.data.objects:
        if o.type != 'MESH': continue
        if colls and o.users_collection[0].name not in colls: continue
        mw = o.matrix_world; me = o.data; me.calc_loop_triangles(); n = len(vs)
        glass = [bool(sl.material and sl.material.name in GLASS) for sl in o.material_slots]
        if any(glass):          # SketchUp back faces of glazing carry the default material: they are glass too
            glass = [g or not sl.material or sl.material.name in ('__auto_3', 'material', 'material_2') for g, sl in zip(glass, o.material_slots)]
        vs += [mw @ v.co for v in me.vertices]
        ts += [tuple(n + i for i in t.vertices) for t in me.loop_triangles
               if not (skip_glass and glass and t.material_index < len(glass) and glass[t.material_index])]
    return BVHTree.FromPolygons(vs, ts)


def sun_vectors(month, day):
    out = []
    for h in np.arange(6.5, 19.75, STEP):
        az, alt = R.sun_dir(month, day, h)
        if alt > 5:
            a, e = math.radians(az), math.radians(alt)
            out.append((h, mathutils.Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))))
    return out


def main(blend, out):
    bpy.ops.wm.open_mainfile(filepath=blend)
    allb = bvh_of(skip_glass=True); solid = bvh_of(); roofb = bvh_of({'ROOF'})
    C = R.C; res = {}
    # ---------------------------------------------------------------- site grid (top surfaces)
    H = 75.0; d = 1.0
    xs = np.arange(C.x - H, C.x + H + 1e-6, d); ys = np.arange(C.y - H, C.y + H + 1e-6, d)
    top = np.full((len(ys), len(xs)), np.nan); nrm = np.zeros((len(ys), len(xs), 3))
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            h = solid.ray_cast(mathutils.Vector((x, y, 200)), mathutils.Vector((0, 0, -1)))
            if h[0] is not None: top[j, i] = h[0].z; nrm[j, i] = h[1] if h[1].z >= 0 else -h[1]
    res['site_x'], res['site_y'], res['site_top'] = xs, ys, top
    # ---------------------------------------------------------------- GF floor grid (under L1 / roof)
    dg = 0.5; Rg = 30.0
    gx = np.arange(C.x - Rg, C.x + Rg + 1e-6, dg); gy = np.arange(C.y - Rg, C.y + Rg + 1e-6, dg)
    gz = np.full((len(gy), len(gx)), np.nan)
    for j, y in enumerate(gy):
        for i, x in enumerate(gx):
            if math.hypot(x - C.x, y - C.y) > Rg: continue
            h = solid.ray_cast(mathutils.Vector((x, y, R.GF + 2.2)), mathutils.Vector((0, 0, -1)), 3.0)
            if h[0] is not None and abs(h[0].z - R.GF) < 0.6: gz[j, i] = h[0].z
    res['gf_x'], res['gf_y'], res['gf_z'] = gx, gy, gz
    # ---------------------------------------------------------------- sun hours + hourly shading
    rr = np.hypot(*np.meshgrid(gx - C.x, gy - C.y))
    for key, (mo, dy) in DATES.items():
        suns = sun_vectors(mo, dy)
        sh = np.zeros_like(top); gh = np.zeros_like(gz)
        hourly = {z: [] for z in ZONES}
        for hr, v in suns:
            lit_g = np.zeros_like(gz, dtype=bool)
            for j in range(len(ys)):
                for i in range(len(xs)):
                    if np.isnan(top[j, i]) or nrm[j, i] @ np.array(v) <= 0: continue
                    p = mathutils.Vector((xs[i], ys[j], top[j, i] + 0.05))
                    if allb.ray_cast(p, v)[0] is None: sh[j, i] += STEP
            for j in range(len(gy)):
                for i in range(len(gx)):
                    if np.isnan(gz[j, i]): continue
                    p = mathutils.Vector((gx[i], gy[j], gz[j, i] + 0.05))
                    if allb.ray_cast(p, v)[0] is None: gh[j, i] += STEP; lit_g[j, i] = True
            for z, (r0, r1) in ZONES.items():
                m = (rr >= r0) & (rr <= r1) & ~np.isnan(gz)
                hourly[z].append((hr, 100.0 * (1 - lit_g[m].mean())))
            print(key, hr, flush=True)
        res[f'sun_site_{key}'] = sh; res[f'sun_gf_{key}'] = gh
        for z in ZONES: res[f'shade_{z}_{key}'] = np.array(hourly[z])
    # ---------------------------------------------------------------- roof heightfield + drainage
    dr = 0.5; Rr = 32.0
    rx = np.arange(C.x - Rr, C.x + Rr + 1e-6, dr); ry = np.arange(C.y - Rr, C.y + Rr + 1e-6, dr)
    rz = np.full((len(ry), len(rx)), np.nan)
    for j, y in enumerate(ry):
        for i, x in enumerate(rx):
            h = roofb.ray_cast(mathutils.Vector((x, y, 200)), mathutils.Vector((0, 0, -1)))
            if h[0] is not None: rz[j, i] = h[0].z
    res['roof_x'], res['roof_y'], res['roof_z'] = rx, ry, rz
    # sky view factor on the GF floor (cosine weighted, 160 directions, coarser 1 m grid)
    rng = np.random.default_rng(1); u = rng.random((160, 2))
    dirs = [mathutils.Vector((math.sqrt(a) * math.cos(2 * math.pi * b), math.sqrt(a) * math.sin(2 * math.pi * b), math.sqrt(1 - a))) for a, b in u]
    svf = np.full_like(gz, np.nan)
    for j in range(0, len(gy), 2):
        for i in range(0, len(gx), 2):
            if np.isnan(gz[j, i]): continue
            p = mathutils.Vector((gx[i], gy[j], gz[j, i] + 0.8))          # desk height
            svf[j, i] = sum(allb.ray_cast(p, v)[0] is None for v in dirs) / len(dirs)
    res['svf_gf'] = svf
    np.savez_compressed(out, **{k: np.asarray(v) for k, v in res.items()})
    print('saved', out)


if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    main(a[0], a[1])

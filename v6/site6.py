"""v6 site = the user's own SketchUp site (site_c.dae, 3 Dec 2026), extracted once into site_c.json:
2 m contour layers (+0.1 ... +12.1), roads, context buildings, trees, river.
Local frame used by every v6 script: metres, x east, y north, origin = the SW site corner on the main road
= (OX, OY) in the user's model. Levels (RL) = the heights of the user's model (their z, metres).
ground_z(x, y): smooth ground from the contours (linear between contour lines, cached to out/dem6.npz)."""
import os, json, math
import numpy as np
from shapely.geometry import shape, Polygon, Point, LineString, MultiPolygon
from shapely.ops import unary_union
from shapely import affinity
HERE = os.path.dirname(os.path.abspath(__file__))
OX, OY = 2660.06, 334.22                       # the user's model coordinates of the local origin (m)
J = json.load(open(os.path.join(HERE, 'site_c.json')))
def _loc(g): return affinity.translate(g, -OX, -OY)

# site boundary = the user's site patch without the lanes on the west and north (their road material)
SITE_PTS = [(0.0, 0.0), (101.16, -12.75), (91.73, 70.97), (61.85, 66.34), (61.78, 56.50), (14.87, 56.50), (1.38, 32.75), (1.38, 6.00)]
SITE = Polygon(SITE_PTS)
EDGE_NAMES = ['JALAN TOK MUDA AWANG NGAH (MAIN ROAD)', 'JALAN IBRAHIM', 'NORTH', 'LANE', 'NORTH LANE', 'NORTH-WEST', 'WEST LANE', 'WEST LANE']

LAYERS = sorted((float(z), _loc(shape(g))) for z, g in J['layers'].items())
ROADS_ALL = _loc(shape(J['roads'])).buffer(0)
ROADS = ROADS_ALL.difference(SITE.buffer(-0.5))          # the on-site loop + lay-by of the old tennis club go
RIVER = _loc(shape(J['river']))
BLDGS = []
for b in J['buildings']:
    p = _loc(shape(b['poly']))
    if p.intersection(SITE).area > 0.2 * p.area: continue     # old buildings on the site are demolished
    BLDGS.append(dict(poly=p, h=max(3.0, b['z1'] - b['z0'])))
TREES_RAW = [dict(x=t['x'] - OX, y=t['y'] - OY, r=t['r'], h=t['z1'] - t['z0']) for t in J['trees']]

# ------------------------------------------------------------------------------------------------ DEM
X0, X1, Y0, Y1, D = -85.0, 170.0, -104.0, 142.0, 0.5
def _build_dem():
    from scipy.ndimage import distance_transform_edt, gaussian_filter
    xs = np.arange(X0, X1 + 1e-9, D); ys = np.arange(Y0, Y1 + 1e-9, D)
    XX, YY = np.meshgrid(xs, ys)
    import shapely
    # stepped model: top z of the highest layer covering each cell
    Zs = np.full(XX.shape, 0.1)
    for z, g in LAYERS:
        m = shapely.contains_xy(g, XX, YY); Zs[m] = z
    levels = sorted(set(round(z, 2) for z, _ in LAYERS))
    # contour h = edge of {Zs >= h}; z = h + (h_next - h) * d_in / (d_in + d_out) between contours
    Z = np.zeros(XX.shape)
    for i, h in enumerate(levels):
        inside = Zs >= h - 1e-6
        if i + 1 < len(levels):
            hn = levels[i + 1]; above = Zs >= hn - 1e-6
            d_in = distance_transform_edt(inside) * D            # distance to the h contour (inside it)
            d_up = distance_transform_edt(~above) * D            # distance to the next contour
            band = inside & ~above
            if i == 0:
                d_in = np.where(inside, np.maximum(d_in, 0), 0)
            t = d_in / np.maximum(d_in + d_up, 1e-6)
            Z[band] = (h + (hn - h) * np.minimum(t, 1.0))[band]
        else:
            band = inside
            d_in = distance_transform_edt(inside) * D
            Z[band] = (h + 1.0 * (1 - np.exp(-d_in / 10.0)))[band]
    Z = gaussian_filter(Z, 1.0 / D)
    return xs, ys, Z
_DEM = None
def dem():
    global _DEM
    if _DEM is None:
        p = os.path.join(HERE, 'out', 'dem6.npz')
        if os.path.exists(p):
            f = np.load(p); _DEM = (f['xs'], f['ys'], f['Z'])
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            _DEM = _build_dem(); np.savez_compressed(p, xs=_DEM[0], ys=_DEM[1], Z=_DEM[2])
    return _DEM
def ground_z(x, y):
    xs, ys, Z = dem()
    fx = (x - X0) / D; fy = (y - Y0) / D
    i0 = int(np.clip(math.floor(fy), 0, len(ys) - 2)); j0 = int(np.clip(math.floor(fx), 0, len(xs) - 2))
    ty, tx = float(np.clip(fy - i0, 0, 1)), float(np.clip(fx - j0, 0, 1))
    return float(Z[i0, j0] * (1 - tx) * (1 - ty) + Z[i0, j0 + 1] * tx * (1 - ty) + Z[i0 + 1, j0] * (1 - tx) * ty + Z[i0 + 1, j0 + 1] * tx * ty)

# ------------------------------------------------------------------------------------------------ trees (split merged canopies)
def trees():
    out = []
    for t in TREES_RAW:
        if t['r'] <= 4.5:
            out.append(dict(x=t['x'], y=t['y'], s=float(np.clip(t['r'] / 3.0, 0.7, 1.5)))); continue
        n = int(min(12, round((t['r'] / 3.2) ** 2)))                  # a row or clump: n trees on a sunflower spiral
        for i in range(n):
            rr = t['r'] * 0.8 * math.sqrt((i + 0.5) / n); a = i * 2.39996
            out.append(dict(x=t['x'] + rr * math.cos(a), y=t['y'] + rr * math.sin(a), s=1.0))
    return out

if __name__ == '__main__':
    print('site area', round(SITE.area, 1), 'roads off site', round(ROADS.area), 'context buildings', len(BLDGS), 'trees', len(trees()))
    for p in [(0, -4), (20, -6), (44, -9), (70, -13), (-3, 20), (-3, 40), (40, 60), (44, 27.8), (80, 20), (95, 40)]:
        print(p, round(ground_z(*p), 2))

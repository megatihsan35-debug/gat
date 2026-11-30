"""v4 site terrain: smoothed DEM from the 1 m contour layers traced for the mock-up (mockup/terrain.py, approximate).
RL convention v4: +-0.000 = main road crown at the Selatan gate (stadium side); one traced layer = 1.0 m.
RL = (layer - 1.0). Plateau (layer 4) = +3.0, west ridge (7) = +6.0, Jalan Ibrahim (0) = -1.0."""
import os, sys, numpy as np
from functools import lru_cache
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'mockup'), os.path.join(HERE, '..', 'v3'), os.path.join(HERE, '..', 'v2')]
from shapely.geometry import Point
from shapely import vectorized
from scipy.ndimage import gaussian_filter
X0, X1, Y0, Y1, D = -20.0, 130.0, -40.0, 92.0, 0.5
@lru_cache(None)
def dem(sigma_m=3.0):
    import terrain as T
    xs = np.arange(X0, X1 + 1e-9, D); ys = np.arange(Y0, Y1 + 1e-9, D)
    XX, YY = np.meshgrid(xs, ys); Z = np.full(XX.shape, np.nan)
    for f, l in zip(T.FACES, T.LEVELS):
        if l is None: continue
        m = vectorized.contains(f, XX, YY); Z[m] = l
    Z = np.where(np.isnan(Z), np.nanmean(Z), Z)
    Z = gaussian_filter(Z, sigma_m / D) - 1.0
    return xs, ys, Z
def rl(x, y):
    xs, ys, Z = dem()
    i = np.clip(np.round((y - Y0) / D).astype(int), 0, len(ys) - 1); j = np.clip(np.round((x - X0) / D).astype(int), 0, len(xs) - 1)
    return Z[i, j]

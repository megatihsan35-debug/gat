"""Section + elevation engine for v6. Everything is cut / projected from the SAME 3D model the SketchUp file is written
from (model6), so the AutoCAD drawings and the SketchUp model can never disagree.
  * a z-buffer of every triangle (numba) decides what is visible: an edge sample is drawn only when nothing is in front
  * edges = creases (> CREASE deg) + open boundaries + silhouettes, per mesh
  * cut(): the section plane through the meshes -> closed cut polygons (poche) per element
Drawing coordinates: u = along the plane (m), w = RL (m)."""
import math
import numpy as np, trimesh, shapely
from numba import njit
from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.ops import unary_union, polygonize, linemerge

CREASE = 30.0

class View:
    """orthographic view looking along v (horizontal). O = point on the picture plane; only depth >= dmin is drawn."""
    def __init__(self, O, v, dmin=0.0, dmax=1e9):
        v = np.array([v[0], v[1], 0.0]); self.v = v / np.linalg.norm(v)
        self.O = np.array([O[0], O[1], 0.0])
        self.e = np.cross(self.v, [0, 0, 1.0]); self.e /= np.linalg.norm(self.e)
        self.dmin, self.dmax = dmin, dmax
    def proj(self, P3):
        P3 = np.atleast_2d(P3); Q = P3 - self.O
        return np.c_[Q @ self.e, P3[:, 2], Q @ self.v]           # u, w, depth

@njit(cache=True)
def _raster(T, x0, y0, res, nx, ny, zb, dmin, dmax):
    for t in range(T.shape[0]):
        ax, ay, ad = T[t, 0, 0], T[t, 0, 1], T[t, 0, 2]
        bx, by, bd = T[t, 1, 0], T[t, 1, 1], T[t, 1, 2]
        cx, cy, cd = T[t, 2, 0], T[t, 2, 1], T[t, 2, 2]
        if max(ad, bd, cd) < dmin or min(ad, bd, cd) > dmax: continue
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12: continue
        i0 = max(int((min(ax, bx, cx) - x0) / res), 0); i1 = min(int((max(ax, bx, cx) - x0) / res) + 1, nx - 1)
        j0 = max(int((min(ay, by, cy) - y0) / res), 0); j1 = min(int((max(ay, by, cy) - y0) / res) + 1, ny - 1)
        for j in range(j0, j1 + 1):
            py = y0 + (j + 0.5) * res
            for i in range(i0, i1 + 1):
                px = x0 + (i + 0.5) * res
                l0 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / den
                l1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / den
                l2 = 1.0 - l0 - l1
                if l0 < -1e-6 or l1 < -1e-6 or l2 < -1e-6: continue
                d = l0 * ad + l1 * bd + l2 * cd
                if d < dmin or d > dmax: continue
                if d < zb[j, i]: zb[j, i] = d

def feature_edges(m, view, crease=CREASE):
    fn = m.face_normals; front = (fn @ view.v) < -1e-6
    E = []
    if len(m.faces) > 1:
        adj = m.face_adjacency; ed = m.face_adjacency_edges; ang = m.face_adjacency_angles
        E.append(ed[ang > math.radians(crease)])
        E.append(ed[front[adj[:, 0]] != front[adj[:, 1]]])
    eu, cnt = np.unique(np.sort(m.edges, axis=1), axis=0, return_counts=True)
    E.append(eu[cnt == 1])
    E = [e for e in E if len(e)]
    if not E: return np.zeros((0, 2, 3))
    E = np.unique(np.sort(np.concatenate(E), axis=1), axis=0)
    return m.vertices[E]                                            # (n, 2, 3)

class Scene:
    def __init__(self, view, items, res=0.01, box=None):
        """items: [(mesh, tag, draw_edges)]; box = (u0, u1, w0, w1)"""
        self.view, self.res = view, res
        P = [view.proj(it[0].vertices)[it[0].faces] for it in items]
        allp = np.concatenate([p.reshape(-1, 3) for p in P])
        if box is None:
            box = (allp[:, 0].min() - 1, allp[:, 0].max() + 1, allp[:, 1].min() - 1, allp[:, 1].max() + 1)
        self.box = box; u0, u1, w0, w1 = box
        self.nx, self.ny = int((u1 - u0) / res) + 2, int((w1 - w0) / res) + 2
        self.zb = np.full((self.ny, self.nx), np.inf, np.float32)
        T = np.concatenate(P).astype(np.float64)
        _raster(T, u0, w0, res, self.nx, self.ny, self.zb, view.dmin, view.dmax)
        # lenient buffer: the farthest of the 3x3 neighbours (edges on their own silhouette stay visible)
        from scipy.ndimage import maximum_filter
        zf = np.where(np.isfinite(self.zb), self.zb, 1e9).astype(np.float32)
        self.zmax = maximum_filter(zf, size=3)
        self.items = items

    def visible(self, E3, eps=0.03, dlim=None):
        """E3: (n,2,3) world edges -> list of visible 2D polylines (u,w)"""
        v = self.view; u0, u1, w0, w1 = self.box; res = self.res
        if not len(E3): return []
        A = v.proj(E3[:, 0]); B = v.proj(E3[:, 1])
        if dlim is not None:
            k = (A[:, 2] < dlim) & (B[:, 2] < dlim); A, B = A[k], B[k]
            if not len(A): return []
        L = np.hypot(B[:, 0] - A[:, 0], B[:, 1] - A[:, 1])
        keep = L > 1e-4; A, B, L = A[keep], B[keep], L[keep]
        n = np.maximum(2, np.ceil(L / (res * 0.7)).astype(int) + 1)
        out = []
        idx = np.repeat(np.arange(len(A)), n)
        t = np.concatenate([np.linspace(0, 1, k) for k in n])
        S = A[idx] + (B[idx] - A[idx]) * t[:, None]
        i = ((S[:, 0] - u0) / res).astype(int); j = ((S[:, 1] - w0) / res).astype(int)
        inb = (i >= 0) & (i < self.nx) & (j >= 0) & (j < self.ny)
        ok = np.zeros(len(S), bool)
        ii, jj = np.clip(i, 0, self.nx - 1), np.clip(j, 0, self.ny - 1)
        ok = inb & (S[:, 2] >= v.dmin - 1e-6) & (S[:, 2] <= v.dmax) & (S[:, 2] <= self.zmax[jj, ii] + eps)
        starts = np.concatenate([[0], np.cumsum(n)[:-1]])
        for e, s0 in enumerate(starts):
            k = n[e]; o = ok[s0:s0 + k]
            if not o.any(): continue
            if o.all(): out.append((tuple(S[s0, :2]), tuple(S[s0 + k - 1, :2]))); continue
            d = np.diff(np.r_[0, o.astype(int), 0]); a_ = np.where(d == 1)[0]; b_ = np.where(d == -1)[0] - 1
            for p, q in zip(a_, b_):
                if q > p: out.append((tuple(S[s0 + p, :2]), tuple(S[s0 + q, :2])))
        return out

    def lines(self, crease=CREASE, eps=0.03):
        res = {}
        for it in self.items:
            m, tag, draw = it[:3]; dlim = it[3] if len(it) > 3 else None
            if not draw: continue
            E3 = feature_edges(m, self.view, crease)
            segs = self.visible(E3, eps, dlim)
            if segs: res.setdefault(tag, []).extend(segs)
        return res

def merge_segments(segs, tol=1e-3):
    if not segs: return MultiLineString()
    ml = MultiLineString([s for s in segs])
    m = linemerge(shapely.set_precision(ml, tol))
    return shapely.simplify(m, tol * 2)

def cut(view, meshes):
    """section of every mesh by the vertical plane through view.O, normal view.v -> [(polygon|None, tag, lines|None)]"""
    out = []
    for m, tag in meshes:
        if m is None or len(m.faces) == 0: continue
        d = (m.vertices - view.O) @ view.v
        if d.min() > 1e-7 or d.max() < -1e-7: continue
        try: lines = trimesh.intersections.mesh_plane(m, plane_normal=view.v, plane_origin=view.O)
        except Exception: continue
        if lines is None or len(lines) == 0: continue
        segs = []
        for l in lines:
            p = view.proj(l)[:, :2]
            if np.linalg.norm(p[0] - p[1]) > 1e-6: segs.append(LineString(p))
        if not segs: continue
        merged = shapely.node(shapely.set_precision(MultiLineString(segs), 1e-4))
        polys = [p for p in polygonize(merged) if p.area > 1e-5]
        if polys:
            # polygonize returns holes as separate faces: keep faces whose interior is inside the solid (even-odd)
            shells = [Polygon(p.exterior) for p in polys]
            solid = []
            for i, p in enumerate(polys):
                q = p.representative_point()
                if sum(1 for k, s in enumerate(shells) if k != i and s.contains(q)) % 2 == 0: solid.append(p)
            if solid: out.append((unary_union(solid), tag, None))
        else:
            out.append((None, tag, linemerge(merged)))
    return out

def slice_keep(m, origin, normal):
    """the part of mesh m on the +normal side of the plane (open cut, no cap)"""
    try:
        r = trimesh.intersections.slice_mesh_plane(m, plane_normal=normal, plane_origin=origin, cap=False)
        return r if r is not None and len(r.faces) else None
    except Exception:
        return None

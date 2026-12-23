"""
export_walk_surface.py - the walkable ground of an Isaac export as plain triangles, for Isaac Lab height scans + colliders
(hython or any Python with pxr; read-only on scene.usd; re-runnable, overwrites only walk_surface.usd / .json):

    hython export_walk_surface.py --seed 4 [--export isaac_export/sf_seed4]

Reads <export>/scene.usd (run export_neighbourhood_isaac.py first) and writes next to it:
    walk_surface.usd    upAxis Z, metersPerUnit 1. /World/walk_surface/<part> = one Mesh per part, world-space triangles
                        (transforms baked, no materials, no labels, no primvars): road, sidewalk (kerb ramps included),
                        kerb, driveway, steps (hillside street steps), foundation (retaining walls), park, garden,
                        stoops (house front stairs: one box per tread / landing, flat tops, vertical risers).
    walk_surface.json   triangle count and bounds per part.
Left out: the sidewalk joint strips (12 mm strips 3 mm above the slabs), road markings, cars, plants, props, houses,
stair railings, newels and cheek walls.
"""
import argparse, json, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, default=4)
ap.add_argument('--export', default=None, help='export folder (default isaac_export/sf_seed<seed>)')
a = ap.parse_args()
OUT = os.path.abspath(a.export or os.path.join(HERE, 'isaac_export', 'sf_seed%d' % a.seed))
from pxr import Usd, UsdGeom, Gf, Vt, Sdf

PARTS = (('road', '/World/content/ground/road/geo'), ('road', '/World/content/streets/road/geo'),
         ('sidewalk', '/World/content/streets/sidewalk/geo'), ('kerb', '/World/content/streets/kerb/geo'),
         ('driveway', '/World/content/streets/driveway/geo'), ('steps', '/World/content/streets/steps/geo'),
         ('foundation', '/World/content/streets/foundation/geo'), ('sidewalk', '/World/content/streets/tree_well/geo'),
         ('park', '/World/content/parks/ground/geo'), ('park', '/World/content/streets/park_paths/geo'), ('garden', '/World/content/gardens/geo'))
JOINT_W = 0.02            # sidewalk faces narrower than this are the drawn-on joint strips

import numpy as np

def triangles(P, cnt, ind, drop_thin=0.0):
    """world points P (N,3), face counts / indices -> (tris (M,3) indices into P, number of thin quads dropped).
    Quads split along their shorter diagonal; n-gons fan (the sources are all quads / triangles)."""
    cnt = np.asarray(cnt); ind = np.asarray(ind); start = np.concatenate(([0], np.cumsum(cnt)[:-1]))
    out = []; dropped = 0
    t3 = start[cnt == 3]
    if len(t3): out.append(np.stack([ind[t3], ind[t3 + 1], ind[t3 + 2]], 1))
    q = start[cnt == 4]
    if len(q):
        a, b, c, d = ind[q], ind[q + 1], ind[q + 2], ind[q + 3]
        if drop_thin > 0:
            e = np.stack([np.linalg.norm(P[a] - P[b], axis=1), np.linalg.norm(P[b] - P[c], axis=1),
                          np.linalg.norm(P[c] - P[d], axis=1), np.linalg.norm(P[d] - P[a], axis=1)], 1).min(1)
            keep = e >= drop_thin; dropped = int((~keep).sum()); a, b, c, d = a[keep], b[keep], c[keep], d[keep]
        ac = np.linalg.norm(P[a] - P[c], axis=1) <= np.linalg.norm(P[b] - P[d], axis=1)
        out.append(np.where(ac[:, None], np.stack([a, b, c], 1), np.stack([a, b, d], 1)))
        out.append(np.where(ac[:, None], np.stack([a, c, d], 1), np.stack([b, c, d], 1)))
    for s0, n in zip(start[cnt > 4], cnt[cnt > 4]):
        out.append(np.array([[ind[s0], ind[s0 + k], ind[s0 + k + 1]] for k in range(1, n - 1)]))
    T = np.concatenate(out) if out else np.zeros((0, 3), int)
    area = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
    return T[area > 1e-8], dropped

t0 = time.time()
src = Usd.Stage.Open(os.path.join(OUT, 'scene.usd'), load=Usd.Stage.LoadNone)     # street meshes live in the root layer
xc = UsdGeom.XformCache(Usd.TimeCode.Default())
acc = {}; stats = {'dropped_joint_strips': 0}
for part, path in PARTS:
    prim = src.GetPrimAtPath(path)
    if not prim: continue
    m = UsdGeom.Mesh(prim); X = np.array(xc.GetLocalToWorldTransform(prim))
    P = np.array(m.GetPointsAttr().Get(), dtype=np.float64); P = P @ X[:3, :3] + X[3, :3]
    T, dr = triangles(P, m.GetFaceVertexCountsAttr().Get(), m.GetFaceVertexIndicesAttr().Get(),
                      JOINT_W if path.endswith('/sidewalk/geo') else 0.0)
    stats['dropped_joint_strips'] += dr
    used, T = np.unique(T, return_inverse=True); T = T.reshape(-1, 3)
    acc.setdefault(part, []).append((P[used], T))

# ---- house stoops: one solid box per tread / landing (flat top, vertical riser), from the tread down to the stair base.
# Read from each house's stairs_*/geo in its own (house-local, Y-up) frame: horizontal up-facing triangles grouped by height;
# newel caps and cheek-wall tops are dropped by width across the flight (< MIN_W). Railings, newels, cheek walls: left out.
MIN_W = 0.6
BOX_T = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                  [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])

def clusters(lo, hi, tol=0.05):
    """1-D interval clustering: label per interval, touching / overlapping intervals share a label"""
    order = np.argsort(lo); lab = np.zeros(len(lo), int); cur = -1; end = -1e9
    for i in order:
        if lo[i] > end + tol: cur += 1; end = hi[i]
        else: end = max(end, hi[i])
        lab[i] = cur
    return lab

def stair_boxes(prim):
    m = UsdGeom.Mesh(prim)
    P = np.array(m.GetPointsAttr().Get(), dtype=np.float64)
    T, _ = triangles(P, m.GetFaceVertexCountsAttr().Get(), m.GetFaceVertexIndicesAttr().Get())
    A, B, C = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    n = np.cross(B - A, C - A); ln = np.linalg.norm(n, axis=1); n /= ln[:, None]
    if m.GetOrientationAttr().Get() == UsdGeom.Tokens.leftHanded: n = -n
    up = n[:, 1] > 0.95
    if not up.any(): return None
    A, B, C = A[up], B[up], C[up]
    lo = np.minimum(np.minimum(A, B), C); hi = np.maximum(np.maximum(A, B), C); h = (A[:, 1] + B[:, 1] + C[:, 1]) / 3
    cen = (lo + hi) / 2
    run = 2 if abs(np.corrcoef(h, cen[:, 2])[0, 1] if np.std(cen[:, 2]) > 1e-6 else 0) >= \
               abs(np.corrcoef(h, cen[:, 0])[0, 1] if np.std(cen[:, 0]) > 1e-6 else 0) else 0
    wide = 0 if run == 2 else 2
    keep = (hi[:, wide] - lo[:, wide]) >= MIN_W
    lo, hi, h = lo[keep], hi[keep], h[keep]
    if not len(h): return None
    base = P[:, 1].min(); boxes = []
    for lev in np.unique(np.round(h, 2)):
        s = np.round(h, 2) == lev
        for cx in np.unique(lab_x := clusters(lo[s, 0], hi[s, 0])):
            sx = lab_x == cx
            for cz in np.unique(lab_z := clusters(lo[s][sx, 2], hi[s][sx, 2])):
                sz = lab_z == cz
                L, H = lo[s][sx][sz], hi[s][sx][sz]
                x0, x1, z0, z1 = L[:, 0].min(), H[:, 0].max(), L[:, 2].min(), H[:, 2].max()
                if (x1 - x0) * (z1 - z0) < 0.05 or lev - base < 0.02: continue
                boxes.append([(x0, base, z0), (x1, base, z0), (x1, base, z1), (x0, base, z1),
                              (x0, lev, z0), (x1, lev, z0), (x1, lev, z1), (x0, lev, z1)])
    if not boxes: return None
    V = np.array(boxes, dtype=np.float64).reshape(-1, 3)
    X = np.array(xc.GetLocalToWorldTransform(prim)); V = V @ X[:3, :3] + X[3, :3]
    F = np.concatenate([BOX_T + 8 * k for k in range(len(boxes))])
    return V, F, len(boxes)

hs = Usd.Stage.Open(os.path.join(OUT, 'scene.usd'), load=Usd.Stage.LoadAll)     # houses are references: load them
xc = UsdGeom.XformCache(Usd.TimeCode.Default())
houses = hs.GetPrimAtPath('/World/content/houses'); nstairs = nboxes = 0
for hp in (houses.GetChildren() if houses else []):
    for ch in hp.GetChildren():
        if not ch.GetName().startswith('stairs_'): continue
        g = ch.GetChild('geo')
        if not g or not g.IsA(UsdGeom.Mesh): continue
        r = stair_boxes(g)
        if r is None: continue
        acc.setdefault('stoops', []).append((r[0], r[1])); nstairs += 1; nboxes += r[2]
stats['stoops_n'] = nstairs; stats['stoop_boxes'] = nboxes

dst_path = os.path.join(OUT, 'walk_surface.usd')
if os.path.exists(dst_path): os.remove(dst_path)
dst = Usd.Stage.CreateNew(dst_path)
UsdGeom.SetStageUpAxis(dst, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(dst, 1.0)
world = UsdGeom.Xform.Define(dst, '/World'); dst.SetDefaultPrim(world.GetPrim())
UsdGeom.Scope.Define(dst, '/World/walk_surface')
total = 0
for part, chunks in acc.items():
    pts = []; tris = []; off = 0
    for Pp, T in chunks: pts.append(Pp); tris.append(T + off); off += len(Pp)
    pts = np.concatenate(pts); tris = np.concatenate(tris)
    if not len(tris): continue
    me = UsdGeom.Mesh.Define(dst, '/World/walk_surface/' + part)
    me.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(pts.astype(np.float32)))
    me.CreateFaceVertexCountsAttr(Vt.IntArray([3] * len(tris)))
    me.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(tris.astype(np.int32).ravel()))
    me.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none); me.CreateDoubleSidedAttr(True)
    lo = [float(x) for x in pts.min(0)]; hi = [float(x) for x in pts.max(0)]
    me.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*lo), Gf.Vec3f(*hi)]))
    stats[part] = {'triangles': len(tris), 'points': len(pts), 'min': [round(x, 3) for x in lo], 'max': [round(x, 3) for x in hi]}
    total += len(tris)
dst.GetRootLayer().Save()
stats['total_triangles'] = total; stats['seed'] = a.seed; stats['entry'] = 'walk_surface.usd'
json.dump(stats, open(os.path.join(OUT, 'walk_surface.json'), 'w'), indent=1)
print('walk_surface: %d triangles, %s (%.0fs)' % (total, {k: v['triangles'] for k, v in stats.items() if isinstance(v, dict)}, time.time() - t0))

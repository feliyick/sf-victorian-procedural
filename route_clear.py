# route_clear (Python SOP): keeps the robot routes clear of what stands on the sidewalk.
#   input 0: robot routes (closed polys from street_dress, 1 m samples, group robot_route)
#   input 1: house_points (group house_pts: P, orient, file = library variant)
#   input 2: street_dress output (point groups street_trees, lamps, hydrant_pts, bin_pts)
# For every waypoint it measures the horizontal gap to the nearest house geometry 3 cm..1.3 m up (stoop steps, newels,
# railings, bay walls), from a per-variant footprint grid. Where the robot's side would come closer than CLEAR, the waypoint slides out toward the kerb, but
# never into a tree well, lamp, hydrant or bin and never off the sidewalk; the slide is spread over a few metres so the
# robot eases round the stoop instead of zig-zagging. Where a stoop faces a tree well and both gaps can't be met, the
# robot is centred between them. Writes per point f@clear_m / f@kerb_clear_m (gap from the robot's side to a house /
# a kerb prop) and f@route_shift, per route f@min_clear_m / f@min_kerb_clear_m.
import hou, math
import numpy as np
HALF_W, CLEAR, KERB_CLEAR = 0.2, 0.35, 0.1       # robot half width (Sprout ~0.4 m), wanted gap to houses / kerb props
MAX_SHIFT = 1.0                                  # route is 1.65 m from the property line on a 3 m sidewalk
SPREAD = 4                                       # samples (1 m) the detour eases in and out over
node = hou.pwd(); geo = node.geometry()
hpg = node.inputs()[1].geometry(); dg = node.inputs()[2].geometry()
lib = hou.text.expandString('$HIP/library/houses/')
up = hou.Vector3(0, 1, 0)

CELL, YLO, YHI = 0.5, 0.03, 1.3                 # footprint grid (m); what the robot can hit: 3 cm .. 1.3 m up
def footprint(g):
    """Edge samples (every 0.1 m) of the variant's geometry between YLO and YHI, as {grid cell: numpy (N, 2) x, z}."""
    xs, zs = [], []
    for pr in g.prims():
        ps = [v.point().position() for v in pr.vertices()]
        if len(ps) < 2 or min(p[1] for p in ps) > YHI or max(p[1] for p in ps) < YLO: continue
        for a, b in zip(ps, ps[1:] + ps[:1]):
            k = max(1, int((b - a).length() / 0.1))
            for j in range(k + 1):
                q = a + (b - a) * (j / float(k))
                if YLO <= q[1] <= YHI: xs.append(q[0]); zs.append(q[2])
    cells = {}
    for x, z in zip(xs, zs): cells.setdefault((int(math.floor(x / CELL)), int(math.floor(z / CELL))), []).append((x, z))
    return {k: np.array(v) for k, v in cells.items()}

variants, houses = {}, []
grp = hpg.findPointGroup('house_pts')
for pt in (grp.points() if grp else []):
    f = pt.attribValue('file')
    sf = pt.attribValue('stair_file') if hpg.findPointAttrib('stair_file') else ''
    if sf: f = f + '|' + sf                      # the house without its stairs + this lot's own stairs (stair_kit.py)
    if f not in variants:
        g = hou.Geometry(); g.loadFromFile(lib + f.split('|')[0])
        if sf:
            gs = hou.Geometry(); gs.loadFromFile(hou.text.expandString('$HIP/library/stairs/') + sf); g.merge(gs)
        variants[f] = (footprint(g), g.boundingBox().sizevec().length() * 0.5 + 2.0)
    q = pt.attribValue('orient')
    m = hou.Matrix4(hou.Quaternion(q[0], q[1], q[2], q[3]).extractRotationMatrix3())
    m.setAt(3, 0, pt.position()[0]); m.setAt(3, 1, pt.position()[1]); m.setAt(3, 2, pt.position()[2])
    cells = variants[f][0]
    n = pt.attribValue('xsteps') if hpg.findPointAttrib('xsteps') else 0
    if n > 0:                                    # extra bottom steps street_dress adds on a slope: their outline too
        x0, x1, z0 = pt.attribValue('xx0'), pt.attribValue('xx1'), pt.attribValue('xz0')
        z1 = z0 + n * 0.28
        cells = {k: v.copy() for k, v in cells.items()}
        ring = [(x, z0) for x in np.arange(x0, x1, 0.1)] + [(x, z1) for x in np.arange(x0, x1 + 0.05, 0.1)] + \
               [(x0, z) for z in np.arange(z0, z1, 0.1)] + [(x1, z) for z in np.arange(z0, z1, 0.1)]
        for x, z in ring:
            k = (int(math.floor(x / CELL)), int(math.floor(z / CELL)))
            cells[k] = np.vstack([cells[k], [[x, z]]]) if k in cells else np.array([[x, z]])
    houses.append((pt.position(), m.inverted(), cells, variants[f][1]))

R = 3                                            # search 3 cells (1.5 m) round the query: gaps beyond that don't matter
def house_gap(P):
    best = 1.5
    for c, inv, cells, r in houses:
        if (P[0] - c[0]) ** 2 + (P[2] - c[2]) ** 2 > r * r: continue
        L = P * inv; cx, cz = int(math.floor(L[0] / CELL)), int(math.floor(L[2] / CELL))
        for i in range(cx - R, cx + R + 1):
            for j in range(cz - R, cz + R + 1):
                a = cells.get((i, j))
                if a is not None: best = min(best, float(np.min(np.hypot(a[:, 0] - L[0], a[:, 1] - L[2]))))
    return best - HALF_W

obst = []                                        # kerb props as capsules: (x0, z0, x1, z1, radius) in the ground plane
for gname, r in (('street_trees', 0.5), ('lamps', 0.2), ('hydrant_pts', 0.3)):   # tree well: 1 m square
    pg = dg.findPointGroup(gname)
    for pt in (pg.points() if pg else []):
        p = pt.position(); obst.append((p[0], p[2], p[0], p[2], r))
pg = dg.findPointGroup('bin_pts')               # three bins side by side along local x: 1.96 m long, 0.82 m deep
for pt in (pg.points() if pg else []):
    p = pt.position(); q = pt.attribValue('orient')
    ax = hou.Vector3(1, 0, 0) * hou.Quaternion(q[0], q[1], q[2], q[3]).extractRotationMatrix3()
    obst.append((p[0] - ax[0] * 0.57, p[2] - ax[2] * 0.57, p[0] + ax[0] * 0.57, p[2] + ax[2] * 0.57, 0.44))

def kerb_gap(P):
    """Gap from the robot's side to the nearest kerb prop (tree well, lamp, hydrant, bins)."""
    best = 9.0
    for x0, z0, x1, z1, r in obst:
        if abs(P[0] - x0) > 3 or abs(P[2] - z0) > 3: continue
        dx, dz = x1 - x0, z1 - z0; L2 = dx * dx + dz * dz
        t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((P[0] - x0) * dx + (P[2] - z0) * dz) / L2))
        best = min(best, math.hypot(P[0] - x0 - dx * t, P[2] - z0 - dz * t) - r)
    return best - HALF_W

STEPS = [k * 0.05 for k in range(int(MAX_SHIFT / 0.05) + 1)]
def best_shift(P, nv):
    """Smallest slide giving CLEAR to the houses and KERB_CLEAR to the kerb props; where the sidewalk is too narrow
    for both (a stoop facing a tree well), the slide that centres the robot in the gap."""
    best, score = 0.0, -1e9
    for s in STEPS:
        Q = P + nv * s; hg, kg = house_gap(Q), kerb_gap(Q)
        if hg >= CLEAR and kg >= KERB_CLEAR: return s
        sc = min(hg, kg)
        if sc > score + 1e-4: best, score = s, sc
    return best

def kerb_room(P, nv):
    """How far a waypoint that needs no slide of its own may be eased out without getting closer to a kerb prop."""
    lim = min(KERB_CLEAR, kerb_gap(P)); r = 0.0
    for s in STEPS[1:]:
        if kerb_gap(P + nv * s) < lim: break
        r = s
    return r

for pr in geo.prims():
    vs = pr.vertices(); pts = [v.point() for v in vs]; n = len(pts)
    if n < 4: continue
    P = [p.position() for p in pts]
    cx = sum(p[0] for p in P) / n; cz = sum(p[2] for p in P) / n
    nor = []
    for i in range(n):
        t = P[(i + 1) % n] - P[(i - 1) % n]; nv = hou.Vector3(-t[2], 0, t[0]).normalized()
        if nv.dot(hou.Vector3(P[i][0] - cx, 0, P[i][2] - cz)) < 0: nv = -nv     # outward = toward the street
        nor.append(nv)
    need = [house_gap(P[i]) < CLEAR for i in range(n)]
    want = [best_shift(P[i], nor[i]) if need[i] else 0.0 for i in range(n)]
    near = [any(want[(i + k) % n] > 0 for k in range(-SPREAD, SPREAD + 1)) for i in range(n)]
    room = [want[i] if need[i] else (kerb_room(P[i], nor[i]) if near[i] else 0.0) for i in range(n)]
    ease = [max(want[(i + k) % n] * (1 - abs(k) / (SPREAD + 1.0)) for k in range(-SPREAD, SPREAD + 1)) for i in range(n)]
    shift = [min(ease[i], max(room[i], want[i])) for i in range(n)]
    shift = [max(want[i], sum(shift[(i + k) % n] for k in (-1, 0, 1)) / 3.0) if need[i] else
             min(room[i], sum(shift[(i + k) % n] for k in (-1, 0, 1)) / 3.0) for i in range(n)]   # take the corners off
    newP = [P[i] + nor[i] * shift[i] for i in range(n)]
    for i, p in enumerate(pts): p.setPosition(newP[i])
    gaps = [house_gap(q) for q in newP]; kgaps = [kerb_gap(q) for q in newP]
    for a in ('clear_m', 'kerb_clear_m', 'route_shift'):
        if geo.findPointAttrib(a) is None: geo.addAttrib(hou.attribType.Point, a, 0.0)
    for a in ('min_clear_m', 'min_kerb_clear_m'):
        if geo.findPrimAttrib(a) is None: geo.addAttrib(hou.attribType.Prim, a, 0.0)
    for i, p in enumerate(pts):
        p.setAttribValue('route_shift', shift[i]); p.setAttribValue('clear_m', min(gaps[i], 99.0)); p.setAttribValue('kerb_clear_m', min(kgaps[i], 99.0))
    pr.setAttribValue('min_clear_m', min(gaps)); pr.setAttribValue('min_kerb_clear_m', min(kgaps))
    L = sum((newP[(i + 1) % n] - newP[i]).length() for i in range(n))
    if geo.findPrimAttrib('route_len'): pr.setAttribValue('route_len', L)

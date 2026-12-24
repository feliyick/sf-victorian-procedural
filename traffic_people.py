"""
traffic_people.py - moving traffic and pedestrian routes for one seed (hython; deterministic per seed; re-runnable).

Run after build_neighbourhood.py + export_neighbourhood_isaac.py for the same seed:
    hython traffic_people.py --seed 5 [--cars 30] [--people 30] [--seconds S (default: the scene's own length, i.e. the robot walk)]

Writes into isaac_export/sf_seed<N>/:
  traffic.usd           moving cars: the same car assets as the parked ones (CC BY 4.0, credited in README) (native instances, labelled "car"),
                        animated by time-sampled transforms at 60 fps. They drive the street_dress lanes (kerb on the
                        driver's right), stop at every corner (SF intersections are all-way stops), wrap at the map edge.
  wind.usd              tree sway: each tree prototype rocks about its trunk base (~1 deg, gusts); --no-wind skips it.
  scene_traffic.usda    entry file: scene.usd + traffic.usd + wind.usd (scene.usd itself stays static for robot training).
  people.json           pedestrians: spawn point, speed, waypoints along the sidewalks (stage Z-up metres), pauses.
  people_commands.txt   the same walks as Isaac Sim people commands ("Character_03 GoTo x y z _" / "Idle s"),
                        for the IRA (isaacsim.replicator.agent) people extension. UNTESTED in Isaac: check there first.
"""
import os, sys, json, math, argparse, random
import hou
from pxr import Usd, UsdGeom, Sdf, Gf

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, required=True)
ap.add_argument('--hip', default=os.path.join(HERE, 'SF_Neighbourhood_v1.hipnc'))
ap.add_argument('--cars', type=int, default=30)
ap.add_argument('--people', type=int, default=30)
ap.add_argument('--no-wind', action='store_true', help='skip wind.usd (tree sway)')
ap.add_argument('--wind-deg', type=float, default=0.9, help='tree sway amplitude, degrees')
ap.add_argument('--seconds', type=float, default=0.0, help='0 = match scene.usd endTimeCode (robot walk), min 60 s')
a = ap.parse_args()
OUT = os.path.join(HERE, 'isaac_export', 'sf_seed%d' % a.seed)
FPS = 60
rng = random.Random(a.seed * 7919 + 17)

hou.hipFile.load(a.hip, suppress_save_prompt=True, ignore_load_warnings=True)
geo = [n for n in hou.node('/obj').children() if n.node('OUT_LANES')][0]
ctrl = geo.node('NB_CONTROLS')
if ctrl and ctrl.parm('seed') and ctrl.evalParm('seed') != a.seed:
    # the hip holds another seed: re-cook it in memory (never saved) with the parameters this seed was exported with
    _mf = os.path.join(OUT, 'manifest.json')
    if not os.path.exists(_mf):
        raise SystemExit('the hip was built for seed %d, not %d, and %s has no manifest: run make_seed.py --seed %d'
                         % (ctrl.evalParm('seed'), a.seed, OUT, a.seed))
    for _k, _v in json.load(open(_mf))['parms'].items():
        _p = ctrl.parm(_k)
        if _p is not None and not isinstance(_v, str): _p.set(_v)
    print('hip re-cooked in memory for seed %d (parameters from manifest.json)' % a.seed, flush=True)
lanes = geo.node('OUT_LANES').geometry()
road = geo.node('OUT_STREETS').geometry()

def v3(p): return hou.Vector3(p)
def road_heights(xz):
    """road surface (nb_height - 0.02, same as the lanes and the road mesh) at plan points, via nb_lib.h in a wrangle"""
    if not xz: return []
    g = hou.Geometry()
    for x, z in xz: g.createPoint().setPosition((x, 0, z))
    tmpf = os.path.join(OUT, '_tp_heights.bgeo.sc'); g.saveToFile(tmpf)
    fl = geo.createNode('file', 'tp_pts'); fl.parm('file').set(tmpf)
    w = geo.createNode('attribwrangle', 'tp_h'); w.setInput(0, fl); w.setInput(1, geo.node('OUT_PLAN'))
    w.parm('snippet').set('#include "nb_lib.h"\nfloat hx[] = detail(1, "hill_x"), hz[] = detail(1, "hill_z"), hh[] = detail(1, "hill_h"), hr[] = detail(1, "hill_r");\n'
                          '@P.y = nb_height(@P.x, @P.z, hx, hz, hh, hr, detail(1, "tilt_x"), detail(1, "tilt_z")) - 0.02;')
    ys = [p.position()[1] for p in w.geometry().points()]
    if w.errors(): raise SystemExit('road_heights: %s' % (w.errors(),))
    w.destroy(); fl.destroy(); os.remove(tmpf)
    return ys

# ---------------------------------------------------------------- 1. lanes -> chains along each street line
segs = {}
for pr in lanes.prims():
    pts = [v.point().position() for v in pr.vertices()]
    if len(pts) < 2: continue
    d = pr.attribValue('lane_dir'); ang = int(round(math.degrees(math.atan2(d[2], d[0])) / 10.0)) % 36
    segs.setdefault((pr.attribValue('edge_key'), ang), []).append(pts)
chains = []
for (key, ang), ss in segs.items():
    d = (ss[0][-1] - ss[0][0]).normalized()
    ss.sort(key=lambda p: p[0].dot(d))
    cur, stops = list(ss[0]), []
    for nxt in ss[1:]:
        nxt = [q for q in nxt if q.dot(d) > cur[-1].dot(d) + 0.5]          # pieces can overlap: only what lies ahead
        if len(nxt) < 2: continue
        gap = nxt[0] - cur[-1]
        lat = abs(gap.cross(d)[1])
        if gap.length() < 35.0 and lat < 2.5:
            if gap.length() > 4.0: stops.append((len(cur) - 1, gap.length()))   # a crossing: stop line at the block end + its length
            cur += nxt
        else:
            chains.append((cur, stops)); cur, stops = list(nxt), []
    chains.append((cur, stops))
# resample every 2 m along the plan, heights from the road surface itself (exact over the crossings too)
res = []
for pts, stops in chains:
    S0 = [0.0]
    for i in range(1, len(pts)):
        dv = pts[i] - pts[i - 1]; S0.append(S0[-1] + math.hypot(dv[0], dv[2]))
    if S0[-1] < 20: continue
    n = int(S0[-1] / 2.0) + 1
    q, j = [], 0
    for k in range(n + 1):
        sk = min(S0[-1], k * S0[-1] / n)
        while j < len(S0) - 2 and S0[j + 1] < sk: j += 1
        t = (sk - S0[j]) / max(S0[j + 1] - S0[j], 1e-6)
        q.append(pts[j] * (1 - t) + pts[j + 1] * t)
    stop_k = sorted({int(round(S0[i] / (S0[-1] / n))): gl for i, gl in stops}.items())   # (index, crossing length)
    res.append((q, stop_k))
_all = [(ci, k) for ci, (pts, _) in enumerate(res) for k in range(len(pts))]
_ys = road_heights([(res[ci][0][k][0], res[ci][0][k][2]) for ci, k in _all])
for (ci, k), y in zip(_all, _ys): res[ci][0][k] = hou.Vector3(res[ci][0][k][0], y, res[ci][0][k][2])
chains = res

def arclen(pts):
    s = [0.0]
    for i in range(1, len(pts)): s.append(s[-1] + (pts[i] - pts[i - 1]).length())
    return s
def at(pts, S, s):
    s = max(0.0, min(s, S[-1]))
    lo, hi = 0, len(S) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if S[m] <= s: lo = m
        else: hi = m
    t = (s - S[lo]) / max(S[hi] - S[lo], 1e-6)
    return pts[lo] * (1 - t) + pts[hi] * t

# ---------------------------------------------------------------- 2. cars: drive, stop at corners, wrap
cars_files = sorted(f for f in os.listdir(os.path.join(HERE, 'isaac_export', 'props')) if f.startswith('car_m') and f.endswith('.usd'))
if not cars_files: raise SystemExit('no car_m*.usd props: run the export first')
info = [(c, arclen(c[0])) for c in chains]
info.sort(key=lambda x: -x[1][-1])
total = sum(x[1][-1] for x in info)
if a.seconds <= 0:                                   # cover the whole robot walk so the street never freezes mid-route
    _end = Usd.Stage.Open(os.path.join(OUT, 'scene.usd')).GetEndTimeCode()
    a.seconds = max(60.0, math.ceil(_end / FPS))
NF = int(a.seconds * FPS)
cars = []
for ci in range(a.cars):
    r = rng.random() * total; k = 0
    while k < len(info) - 1 and r > info[k][1][-1]: r -= info[k][1][-1]; k += 1
    (pts, stops), S = info[k]
    taken = [c['s0'] for c in cars if c['chain'] == k]
    s0 = rng.uniform(0, S[-1])
    if any(abs(s0 - t) < 25.0 for t in taken): continue                 # keep cars on one street apart
    cars.append(dict(chain=k, s0=s0, v=rng.uniform(7.0, 10.0), wait=rng.uniform(1.2, 2.6), file=rng.choice(cars_files)))

A_DEC, A_ACC, GAP = 2.6, 2.0, 7.5
# all cars together, frame by frame: each keeps GAP behind the car ahead on its street, stops at every corner, and
# after its stop waits until no other car is inside that intersection (9 m of its middle): no overlaps, SF manners
for c in cars:
    (pts, stops), S = info[c['chain']]
    c['stop_s'] = sorted(S[i] for i, _ in stops)
    c['mid'] = {S[i]: at(pts, S, S[i] + gl * 0.5) for i, gl in stops}     # middle of the crossing after each stop
    c['clen'] = {S[i]: gl for i, gl in stops}
    c.update(commit=-999, s=c['s0'], vel=0.0, waiting=0.0, done=set(x for x in c['stop_s'] if x < c['s0']), track=[], wrapped=[], want=None)
# intersections: the crossing middles of every approach (all streets, not only those with cars), joined when < 22 m
# apart (blocks are >= 76 m, so neighbours never merge). A car must hold an intersection to drive through it: after
# its stop, or, on a street that passes a T-junction without a stop, before it gets there. One holder at a time.
mids = [(ki, S[i], at(pts, S, S[i] + gl * 0.5)) for ki, ((pts, stops), S) in enumerate(info) for i, gl in stops]
zid = list(range(len(mids)))
def zroot(i):
    while zid[i] != i: zid[i] = zid[zid[i]]; i = zid[i]
    return i
for i in range(len(mids)):
    for j in range(i + 1, len(mids)):
        if (mids[i][2] - mids[j][2]).length() < 22.0: zid[zroot(i)] = zroot(j)
zone_pts = {}
for i, m in enumerate(mids): zone_pts.setdefault(zroot(i), []).append(m[2])
stop_zone = {(ki, round(s, 3)): zroot(i) for i, (ki, s, _) in enumerate(mids)}
pass_zones = {}                                                           # chain -> [(arc at closest approach, zone)]
for ki, ((pts, stops), S) in enumerate(info):
    own = {stop_zone[(ki, round(S[i], 3))] for i, _ in stops}
    for z, zp in zone_pts.items():
        if z in own: continue
        best = min(((min((p - q).length() for q in zp), S[k]) for k, p in enumerate(pts)), key=lambda x: x[0])
        if best[0] < 10.0: pass_zones.setdefault(ki, []).append((best[1], z))
    pass_zones.setdefault(ki, []).sort()
owner, release = {}, {}                                                   # zone -> car index, zone -> arc to let go at
def world(c): return at(info[c['chain']][0][0], info[c['chain']][1], c['s'])
for f in range(NF + 1):
    dt = 1.0 / FPS
    P_now = [world(c) for c in cars]
    for ci, c in enumerate(cars):
        S = info[c['chain']][1]
        for z in [z for z, o in owner.items() if o == ci and c['s'] > release[z]]: del owner[z]
        nxt = next((x for x in c['stop_s'] if x not in c['done'] and x > c['s'] - 0.05), None)
        ahead = [o['s'] for o in cars if o is not c and o['chain'] == c['chain'] and o['s'] > c['s']]
        limit = (min(ahead) - GAP) if ahead else 1e9
        for sc, z in pass_zones[c['chain']]:                              # T-junctions crossed without a stop
            if sc + 10.0 < c['s'] or owner.get(z) == ci: continue
            if sc - 10.0 - c['s'] > c['vel'] ** 2 / (2 * A_DEC) + 3.0: break  # not near yet
            if owner.get(z) is None and c['s'] < sc - 9.0: owner[z], release[z] = ci, sc + 10.0
            elif c['s'] < sc - 9.0: limit = min(limit, sc - 11.0)       # someone is in it: wait short of it
            break
        if c['waiting'] > 0:
            c['waiting'] -= dt; c['vel'] = 0.0
            if c['waiting'] <= 0 and nxt is not None:
                m = c['mid'][nxt]; z = stop_zone[(c['chain'], round(nxt, 3))]
                busy = owner.get(z) not in (None, ci) or any(
                    (P_now[oi] - m).length() < 10.0 and o['vel'] > 0.3 for oi, o in enumerate(cars) if o is not c)
                if busy: c['waiting'] = 0.2                                  # yield, look again
                else:
                    c['done'].add(nxt); c['commit'] = f
                    owner[z], release[z] = ci, nxt + c['clen'][nxt] + 4.0   # hold it until the tail is across
        else:
            stop_at = min(nxt if nxt is not None else 1e9, limit)
            dist = stop_at - c['s']
            if nxt is not None and nxt - c['s'] < 0.02 and nxt <= limit:
                c['s'], c['vel'], c['waiting'] = nxt, 0.0, c['wait']               # at the stop line (< 2 cm left)
            elif dist < c['vel'] ** 2 / (2 * A_DEC) + 1.0:
                # brake along v = sqrt(2 a d) so the car arrives at the line itself (it used to creep at 0.8 m/s and then
                # snap up to 0.8 m forward in one frame)
                ease = min(0.8, math.sqrt(2 * A_DEC * max(dist, 0.0)))
                c['vel'] = max(0.0 if dist < 0.02 else ease, c['vel'] - A_DEC * dt)
            else:
                c['vel'] = min(c['v'], c['vel'] + A_ACC * dt)
            c['s'] = min(c['s'] + c['vel'] * dt, max(c['s'], limit), nxt if nxt is not None else 1e9)   # never past an undone stop
        if c['s'] >= S[-1] - 0.5:                                          # map edge: start the street again
            behind = [o['s'] for o in cars if o is not c and o['chain'] == c['chain']]
            if not behind or min(behind) > GAP + 1.0:
                c['s'], c['vel'], c['waiting'] = 0.5, c['v'] * 0.6, 0.0; c['done'] = set(); c['wrapped'].append(f)
                for z in [z for z, o in owner.items() if o == ci]: del owner[z]
            else:
                c['s'], c['vel'] = S[-1] - 0.5, 0.0                          # wait off the end until the start is clear
        c['track'].append(c['s'])
def simulate(c): return c['track'], c['wrapped']

layer_path = os.path.join(OUT, 'traffic.usd')                            # binary crate: ~4x smaller than usda
for old in ('traffic.usda', 'traffic.usd'):
    if os.path.exists(os.path.join(OUT, old)): os.remove(os.path.join(OUT, old))
tl = Sdf.Layer.CreateNew(layer_path)
st = Usd.Stage.Open(tl)
st.SetTimeCodesPerSecond(FPS); st.SetStartTimeCode(0); st.SetEndTimeCode(NF)
st.OverridePrim('/World'); st.OverridePrim('/World/content')
UsdGeom.Xform.Define(st, '/World/content/traffic')
def label(prim, cls):
    prim.AddAppliedSchema('SemanticsLabelsAPI:class')
    prim.CreateAttribute('semantics:labels:class', Sdf.ValueTypeNames.TokenArray).Set([cls])
    prim.AddAppliedSchema('SemanticsAPI:Semantics')
    prim.CreateAttribute('semantic:Semantics:params:semanticType', Sdf.ValueTypeNames.String).Set('class')
    prim.CreateAttribute('semantic:Semantics:params:semanticData', Sdf.ValueTypeNames.String).Set(cls)
out_cars = []
for i, c in enumerate(cars):
    (pts, stops), S = info[c['chain']]
    track, wrapped = simulate(c)
    x = UsdGeom.Xform.Define(st, '/World/content/traffic/car_%02d' % i)
    x.GetPrim().GetReferences().AddReference('../props/' + c['file'])
    x.GetPrim().SetInstanceable(True)
    label(x.GetPrim(), 'car')
    op = x.AddTransformOp()
    vis = x.CreateVisibilityAttr()
    for f, s in enumerate(track):
        pf, pb = at(pts, S, s + 1.4), at(pts, S, s - 1.4)
        P = at(pts, S, s)
        t = (pf - pb).normalized()
        side = hou.Vector3(0, 1, 0).cross(t).normalized()                 # left of travel, level
        up = t.cross(side).normalized()
        if up[1] < 0: up = -up
        b = t.cross(up).normalized()
        y = (pf[1] + pb[1]) * 0.5
        op.Set(Gf.Matrix4d(t[0], t[1], t[2], 0, up[0], up[1], up[2], 0, b[0], b[1], b[2], 0, P[0], y, P[2], 1), f)
    vis.Set('inherited', 0)                                               # tokens hold: hidden for the jump only
    for w in wrapped:
        vis.Set('invisible', max(0, w - 1)); vis.Set('inherited', min(NF, w + 2))
    out_cars.append({'prim': '/World/content/traffic/car_%02d' % i, 'asset': c['file'], 'cruise_mps': round(c['v'], 2),
                     'stop_s': round(c['wait'], 2), 'street_length_m': round(S[-1], 1), 'wraps_at_frames': wrapped})
tl.defaultPrim = 'World'
tl.Save()

# ---------------------------------------------------------------- 2b. wind: every tree prototype rocks about its trunk base
# The tree PointInstancer has ~16 prototypes (one mesh each, origin at the trunk base, Y-up inside /World/content).
# Animating the prototype Xform moves all its copies: 16 prims x a sample every 6 frames instead of 8,000 trees per frame.
# Each prototype has its own phase / frequency; instance yaw makes copies of one prototype lean different ways.
# Rigid sway (crown and trunk lean together, ~0.5-1.2 deg); bending would need per-vertex animation.
wind_path = os.path.join(OUT, 'wind.usd')
if os.path.exists(wind_path): os.remove(wind_path)
n_wind = 0
if not a.no_wind:
    sc = Usd.Stage.Open(os.path.join(OUT, 'scene.usd'))
    protos = sc.GetPrimAtPath('/World/content/trees/instancer/Prototypes')
    wl = Sdf.Layer.CreateNew(wind_path)
    ws = Usd.Stage.Open(wl)
    ws.SetTimeCodesPerSecond(FPS); ws.SetStartTimeCode(0); ws.SetEndTimeCode(NF)
    wr = random.Random(a.seed * 7919 + 3)
    for pr in (protos.GetChildren() if protos else []):
        o = ws.OverridePrim(pr.GetPath())
        x = UsdGeom.Xformable(o)
        rx = x.AddRotateXOp(opSuffix='wind'); rz = x.AddRotateZOp(opSuffix='wind')
        f1, f2 = wr.uniform(0.17, 0.3), wr.uniform(0.45, 0.7)              # sway Hz, flutter Hz
        p1, p2, p3 = (wr.uniform(0, 2 * math.pi) for _ in range(3))
        A = a.wind_deg * wr.uniform(0.75, 1.15)
        for f in range(0, NF + 1, 6):
            t = f / FPS
            g = 0.55 + 0.45 * math.sin(2 * math.pi * t / 13.0 + p3) ** 2    # gusts every ~13 s
            ang = A * g * (math.sin(2 * math.pi * f1 * t + p1) + 0.25 * math.sin(2 * math.pi * f2 * t + p2))
            rx.Set(ang + 0.3 * A * g, f)                                    # lean a little downwind on average
            rz.Set(0.4 * A * g * math.sin(2 * math.pi * f1 * 0.77 * t + p2), f)
        n_wind += 1
    wl.defaultPrim = 'World'
    wl.Save()

root = os.path.join(OUT, 'scene_traffic.usda')
if os.path.exists(root): os.remove(root)
rl = Sdf.Layer.CreateNew(root)
rl.subLayerPaths.append('traffic.usd')
if n_wind: rl.subLayerPaths.append('wind.usd')
rl.subLayerPaths.append('scene.usd')
rl.defaultPrim = 'World'
rs = Usd.Stage.Open(rl)
rs.SetTimeCodesPerSecond(FPS); rs.SetStartTimeCode(0)
sc_end = Usd.Stage.Open(os.path.join(OUT, 'scene.usd')).GetEndTimeCode()
rs.SetEndTimeCode(max(NF, sc_end))
UsdGeom.SetStageUpAxis(rs, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(rs, 1.0)
rl.Save()

# ---------------------------------------------------------------- 3. pedestrians along the sidewalks (stage Z-up)
routes = json.load(open(os.path.join(OUT, 'robot_routes.json')))['routes']
people, cmds = [], []
for i in range(a.people if routes else 0):
    rt = routes[rng.randrange(len(routes))]
    P = [tuple(p) for p in rt['points']]
    if len(P) < 20: continue
    n = len(P)
    lat = rng.uniform(-0.75, 0.75)                                       # route is 1.65 m from the property line
    fwd = rng.random() < 0.5
    start = rng.randrange(n)
    walk = int(min(n - 1, rng.uniform(80, 400) / max(rt.get('length_m', n * 0.5) / n, 0.1)))
    idx = [(start + (k if fwd else -k)) % n for k in range(0, walk, 8)]   # a waypoint every ~4 m
    wps = []
    for j in idx:
        p0, p1 = P[(j - 1) % n], P[(j + 1) % n]
        tx, ty = p1[0] - p0[0], p1[1] - p0[1]; L = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / L, tx / L
        wps.append([round(P[j][0] + nx * lat, 3), round(P[j][1] + ny * lat, 3), round(P[j][2], 3)])
    name = 'Character_%02d' % i
    speed = round(rng.uniform(1.0, 1.5), 2)
    pauses = sorted(rng.sample(range(1, len(wps)), min(2, len(wps) - 1))) if len(wps) > 3 and rng.random() < 0.5 else []
    people.append({'name': name, 'route': rt['id'], 'spawn': wps[0], 'speed_mps': speed, 'waypoints': wps,
                   'pause_at_waypoint': pauses})
    for k, w in enumerate(wps[1:], 1):
        cmds.append('%s GoTo %.3f %.3f %.3f _' % (name, w[0], w[1], w[2]))
        if k in pauses: cmds.append('%s Idle %d' % (name, rng.randint(3, 8)))
json.dump({'seed': a.seed, 'upAxis': 'Z', 'metersPerUnit': 1.0, 'frame': 'scene.usd world',
           'note': 'sidewalk walks for Isaac Sim people (IRA); untested in Isaac', 'people': people},
          open(os.path.join(OUT, 'people.json'), 'w'), indent=1)
open(os.path.join(OUT, 'people_commands.txt'), 'w').write('\n'.join(cmds) + '\n')

print(json.dumps({'seed': a.seed, 'lanes': len(lanes.prims()), 'streets': len(chains), 'cars': len(out_cars),
                  'frames': NF, 'wind_protos': n_wind, 'people': len(people), 'wraps': sum(len(c['wraps_at_frames']) for c in out_cars),
                  'entry': 'scene_traffic.usda'}))

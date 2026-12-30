"""
stoops_export.py - the front stoop of every address, for training a stair-climbing robot (hython; read-only on the
export, re-runnable).

    hython stoops_export.py 1 2 3 ... 10          -> isaac_export/sf_seed<N>/stoops.json per seed
                                                   + isaac_export/stoops_summary.json (distributions over the seeds)

Per address (joined with addresses.json by address / lot_id):
    steps, risers, riser_h, tread, width, landing_d, climb  - the stair numbers the house HDA built the flight with
                                                              (detail attributes of library/stairs/<file>.bgeo.sc)
    rail / newel                                             - balustrade and newel style ids (0 = none)
    foot      [x, y, z]  stage metres (Z-up): centre of the bottom step's front edge, on the sidewalk
    top       [x, y, z]  centre of the top landing (addresses.json 'door' is the door's centre, ~1.4 m higher)
    facing    [x, y]     unit vector pointing out of the house, down the stairs (from the door towards the foot)
    stairs_prim          the prim to target / label (class 'stairs')
Street-level doors have no flight: steps 0, foot = top.
"""
import json, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
STAIRS = os.path.join(HERE, 'library', 'stairs')
NUMS = ('stair_steps', 'stair_risers', 'stair_riser_h', 'stair_tread', 'stair_width', 'stair_landing_d', 'stair_climb')


def stair_numbers(name, cache={}):
    import hou
    if name not in cache:
        g = hou.Geometry(); g.loadFromFile(os.path.join(STAIRS, name))
        d = {k: g.attribValue(k) for k in NUMS + ('bal_style', 'newel_style') if g.findGlobalAttrib(k)}
        cache[name] = d
    return cache[name]


def measure(sprim, door, drop_cm):
    """the flight as built, from stairs_*/geo in the house's own frame (Y-up, metres): flat up-facing faces at least
    0.6 m wide across the flight are treads / the landing (newel caps and cheek-wall tops are narrower); the street at
    the foot is at y = -drop (the file's Street Drop: the stair mesh itself starts below the pavement)"""
    import numpy as np
    from pxr import Usd, UsdGeom, Gf
    g = sprim.GetChild('geo')
    if not g or not g.IsA(UsdGeom.Mesh): return None
    m = UsdGeom.Mesh(g)
    P = np.array(m.GetPointsAttr().Get(), float); cnt = m.GetFaceVertexCountsAttr().Get()
    ind = np.array(m.GetFaceVertexIndicesAttr().Get()); left = m.GetOrientationAttr().Get() == UsdGeom.Tokens.leftHanded
    F = []; o = 0
    for c in cnt:
        v = P[ind[o:o + c]]; o += c
        n = np.cross(v[1] - v[0], v[2] - v[0]); L = np.linalg.norm(n)
        if L < 1e-12: continue
        n = -n / L if left else n / L
        if n[1] > 0.95: F.append(v)
    if not F: return None
    lo = np.array([v.min(0) for v in F]); hi = np.array([v.max(0) for v in F]); h = np.array([v[:, 1].mean() for v in F])
    ground = -drop_cm / 100.0
    # width axis: the one the treads are wide along (area-free: the largest face extents); the run is the other
    big = h > ground + 0.02
    ex = np.max(hi[big, 0] - lo[big, 0]) if big.any() else 0; ez = np.max(hi[big, 2] - lo[big, 2]) if big.any() else 0
    wide, run = (0, 2) if ex >= ez else (2, 0)
    keep = (hi[:, wide] - lo[:, wide] >= 0.6) & (h > ground + 0.02)
    if not keep.any(): return None
    lv = {}
    for i in np.where(keep)[0]:
        k = round(h[i], 2); lv.setdefault(k, []).append(i)
    levels = sorted(lv)
    depth = [max(hi[i, run] for i in lv[k]) - min(lo[i, run] for i in lv[k]) for k in levels]
    width = [max(hi[i, wide] for i in lv[k]) - min(lo[i, wide] for i in lv[k]) for k in levels]
    rises = np.diff([ground] + [float(np.mean(h[lv[k]])) for k in levels])
    # down-stairs direction along the run axis: from the top level towards the lowest tread
    c_low = np.mean([(lo[i, run] + hi[i, run]) / 2 for i in lv[levels[0]]]); c_top = np.mean([(lo[i, run] + hi[i, run]) / 2 for i in lv[levels[-1]]])
    sgn = 1.0 if c_low >= c_top else -1.0
    mid = np.mean([(lo[i, wide] + hi[i, wide]) / 2 for i in lv[levels[0]]])
    edge = max(hi[i, run] for i in lv[levels[0]]) if sgn > 0 else min(lo[i, run] for i in lv[levels[0]])
    foot_l = np.zeros(3); foot_l[wide] = mid; foot_l[run] = edge; foot_l[1] = ground
    top_l = np.zeros(3); top_l[wide] = mid; top_l[run] = c_top; top_l[1] = float(np.mean(h[lv[levels[-1]]]))
    dir_l = np.zeros(3); dir_l[run] = sgn
    X = UsdGeom.Xformable(g).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    foot = X.Transform(Gf.Vec3d(*foot_l)); top = X.Transform(Gf.Vec3d(*top_l)); d = X.TransformDir(Gf.Vec3d(*dir_l))
    dh = np.array([d[0], d[1]]); dh /= np.linalg.norm(dh) or 1
    treads = depth[:-1] if len(depth) > 1 else depth
    return dict(steps=len(levels) - 1, risers=len(levels), riser_h=round(float(np.median(rises)), 4),
                riser_h_minmax=[round(float(rises.min()), 4), round(float(rises.max()), 4)],
                tread=round(float(np.median(treads)), 4), landing_d=round(float(depth[-1]), 3),
                width=round(float(np.median(width)), 3), climb=round(float(top_l[1] - ground), 3),
                foot=[round(v, 3) for v in foot], top=[round(v, 3) for v in top], facing=[round(float(dh[0]), 4), round(float(dh[1]), 4)])


def seed_stoops(seed):
    from pxr import Usd, UsdGeom
    out_dir = os.path.join(HERE, 'isaac_export', 'sf_seed%d' % seed)
    st = Usd.Stage.Open(os.path.join(out_dir, 'scene.usd'))
    addr = json.load(open(os.path.join(out_dir, 'addresses.json')))['addresses']
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render'])
    rows = []
    for a in addr:
        hp = st.GetPrimAtPath(a['prim'])
        door = a['door']
        stairs = [c for c in hp.GetChildren() if c.GetName().startswith('stairs_')] if hp else []
        row = dict(address=a['address'], lot_id=a['lot_id'], unit=a.get('unit', 1), top=door, steps=0, foot=door,
                   facing=None, stairs_prim=None)
        src = None
        for s in stairs:
            for spec in s.GetPrimStack():                     # the house references its stair file; the stairs
                m = re.search(r'(stairs_s\d+_p\d+_d[-+]\d+)\.usd', spec.layer.identifier)   # prim comes from it
                if m: src = (s, m.group(1) + '.bgeo.sc')
            if src: break
        if src:
            s, name = src
            n = stair_numbers(name)
            m = measure(s, door, int(re.search(r'_d([-+]\d+)', name).group(1)))
            if m:
                row.update(m)
                row.update(design_riser_h=round(n.get('stair_riser_h', 0), 4), design_tread=round(n.get('stair_tread', 0), 4),
                           rail=int(n.get('bal_style', 0)), newel=int(n.get('newel_style', 0)),
                           stairs_prim=str(s.GetPath()), stairs_file=name)
        rows.append(row)
    json.dump(dict(seed=seed, units='metres, stage Z-up', stoops=rows), open(os.path.join(out_dir, 'stoops.json'), 'w'), indent=1)
    return rows


def pct(v, q):
    v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))] if v else None


if __name__ == '__main__':
    seeds = [int(x) for x in sys.argv[1:]] or list(range(1, 11))
    allr = []
    for sd in seeds:
        r = seed_stoops(sd); allr += r
        fl = [x for x in r if x['steps']]
        print('seed %d: %d addresses, %d with a flight' % (sd, len(r), len(fl)), flush=True)
    # summary over every seed measured so far (make_seed runs this for one seed at a time)
    import glob
    allr, seeds = [], []
    for f in sorted(glob.glob(os.path.join(HERE, 'isaac_export', 'sf_seed*', 'stoops.json'))):
        d = json.load(open(f)); seeds.append(d['seed']); allr += d['stoops']
    seeds.sort()
    fl = [x for x in allr if x['steps']]
    summ = dict(seeds=seeds, addresses=len(allr), with_flight=len(fl))
    for k in ('steps', 'riser_h', 'tread', 'width', 'climb'):
        v = [x[k] for x in fl]
        summ[k] = dict(min=min(v), p10=pct(v, 0.1), median=pct(v, 0.5), p90=pct(v, 0.9), max=max(v))
    summ['with_rail_share'] = round(sum(1 for x in fl if x['rail']) / max(len(fl), 1), 3)
    json.dump(summ, open(os.path.join(HERE, 'isaac_export', 'stoops_summary.json'), 'w'), indent=1)
    print(json.dumps(summ, indent=1))

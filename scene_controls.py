"""
scene_controls.py - change an exported neighbourhood without Houdini: one small override layer on top of a seed's USD
(any Python with pxr: hython, Isaac Sim's python, usd-core; never edits the export itself; re-runnable).

    python scene_controls.py isaac_export/sf_seed5 --name dusk_sparse --set time_of_day=dusk --set parked_cars=0.4
        -> isaac_export/sf_seed5/controls_dusk_sparse.usda   (open this in Isaac Sim instead of scene_traffic.usda)
    python scene_controls.py isaac_export/sf_seed5 --list           settings, ranges and what each one touches

Live, in a stage already open in Isaac Sim (Script Editor):
    import scene_controls; scene_controls.apply(omni.usd.get_context().get_stage(), {'time_of_day': 'night', 'trees': 0.5})
    -> writes the same overrides into a 'controls' sublayer at the top of the open stage (replaced on every call).

Every setting only touches its own prims, and every random pick is hashed from (control seed, setting, prim path), so the
same settings always give the same scene. A setting left out keeps the export's value.
"""
import argparse, hashlib, json, os, re

SETTINGS = {
    # name: (type, default, range / choices, what it touches)
    'time_of_day':   (str, None, ('morning', 'midday', 'afternoon', 'golden', 'overcast', 'fog', 'dusk', 'night'),
                      '/World variant time_of_day (sun, sky, street lamps, porch lights, lit rooms)'),
    'fog':           (bool, None, (0, 1), 'RTX fog render settings in the layer metadata (file mode only)'),
    'sky_exposure':  (float, None, (-4.0, 4.0), '/World/lights/sky inputs:exposure, in stops (x2 per stop)'),
    'sun_exposure':  (float, None, (-4.0, 4.0), '/World/lights/sun inputs:exposure, in stops'),
    'traffic':       (bool, None, (0, 1), '/World/content/traffic active (the moving cars)'),
    'wind':          (bool, None, (0, 1), 'tree prototype wind rotations held at rest when off'),
    'parked_cars':   (float, None, (0.0, 1.0), 'share of /World/content/props/cars/* kept active'),
    'car_paints':    (int, None, (0, 999), 'reshuffle parked car paints: each car keeps its model, gets a hashed paint slot'),
    'trees':         (float, None, (0.0, 1.0), 'share of /World/content/trees/instancer instances kept (invisibleIds)'),
    'lit_rooms':     (float, None, (0.0, 1.0), "share of houses with lit rooms, at the time of day's own room level"),
    'porch_lights':  (float, None, (0.0, 1.0), 'share of /World/lights/porch/* kept on (only turns lights off)'),
    'camera_lift':   (float, None, (-0.8, 1.5), 'raise / lower /World/content/cam_robot, metres (0 = the 1.1 m eye height)'),
    'seed':          (int, 0, (0, 99999), 'control seed for every hashed pick'),
}


def u01(seed, key, path):
    return int(hashlib.md5(('%d:%s:%s' % (seed, key, path)).encode()).hexdigest()[:8], 16) / 4294967296.0


def parse(pairs):
    out = {}
    for p in pairs:
        k, _, v = p.partition('=')
        if k not in SETTINGS: raise SystemExit('unknown setting %r (see --list)' % k)
        typ, _, rng, _ = SETTINGS[k]
        val = (v.lower() in ('1', 'true', 'on', 'yes')) if typ is bool else typ(v)
        if typ is str and val not in rng: raise SystemExit('%s must be one of %s' % (k, ', '.join(rng)))
        if typ in (float, int) and not (rng[0] <= val <= rng[1]): raise SystemExit('%s must be in %s..%s' % (k, rng[0], rng[1]))
        out[k] = val
    return out


def _room_levels(stage, tod):
    """per-house room emission the time_of_day variant authors (house path -> value), read from the layer stack"""
    from pxr import Sdf
    levels = {}
    for layer in stage.GetLayerStack():
        ps = layer.GetPrimAtPath('/World')
        if not ps or 'time_of_day' not in ps.variantSets: continue
        vs = ps.variantSets['time_of_day']
        if tod not in vs.variants: continue
        spec = vs.variants[tod].primSpec
        def walk(s, path):
            for k, a in s.attributes.items():
                if k.endswith('room_emission') or k.endswith('_emission'):
                    m = re.match(r'(/World/content/houses/house_\d+)/', path + '/')
                    if m: levels[path] = (k, a.default)
            for c in s.nameChildren: walk(c, path + '/' + c.name)
        walk(spec, '/World')
    return levels


def author(stage, s, report):
    """write the overrides for settings s into stage's current edit target"""
    from pxr import Sdf, UsdGeom, Vt, Gf
    seed = s.get('seed', 0)
    W = stage.GetPrimAtPath('/World')
    tod = s.get('time_of_day') or ('fog' if s.get('fog') else None)
    if tod:
        stage.OverridePrim('/World').GetVariantSets().GetVariantSet('time_of_day').SetVariantSelection(tod)
        report['time_of_day'] = tod
    cur_tod = W.GetVariantSets().GetVariantSet('time_of_day').GetVariantSelection()
    for k, path in (('sky_exposure', '/World/lights/sky'), ('sun_exposure', '/World/lights/sun')):
        if s.get(k) is not None:
            stage.OverridePrim(path).CreateAttribute('inputs:exposure', Sdf.ValueTypeNames.Float).Set(float(s[k]))
            report[k] = s[k]
    if s.get('traffic') is not None:
        tr = stage.GetPrimAtPath('/World/content/traffic')
        if tr:
            stage.OverridePrim('/World/content/traffic').SetActive(bool(s['traffic'])); report['traffic'] = bool(s['traffic'])
        else: report['traffic'] = 'no traffic layer in this stage'
    if s.get('wind') is False:
        n = 0
        inst = stage.GetPrimAtPath('/World/content/trees/instancer/Prototypes')
        for p in (inst.GetChildren() if inst else []):
            for a in p.GetAttributes():
                if a.GetName().endswith(':wind') and a.GetNumTimeSamples():
                    # a default in a stronger layer wins over the weaker layer's time samples: the tree stands still
                    stage.OverridePrim(p.GetPath()).CreateAttribute(a.GetName(), a.GetTypeName()).Set(0.0); n += 1
        report['wind'] = 'off (%d rotations held)' % n
    cars = stage.GetPrimAtPath('/World/content/props/cars')
    cars = cars.GetChildren() if cars else []
    if s.get('parked_cars') is not None:
        keep = 0
        for c in cars:
            on = u01(seed, 'parked_cars', c.GetPath()) < s['parked_cars']
            stage.OverridePrim(c.GetPath()).SetActive(on); keep += on
        report['parked_cars'] = '%d of %d' % (keep, len(cars))
    if s.get('car_paints') is not None:
        n = 0
        for c in cars:
            refs = [r for spec in c.GetPrimStack() for r in spec.referenceList.GetAddedOrExplicitItems()]
            m = next((re.search(r'(.*car_m\d+)_c(\d+)\.usd$', r.assetPath) for r in refs if 'car_m' in r.assetPath), None)
            if not m: continue
            slot = int(u01(s['car_paints'], 'car_paints', c.GetPath()) * 8) % 8
            ov = stage.OverridePrim(c.GetPath())
            ov.GetReferences().SetReferences([Sdf.Reference('%s_c%d.usd' % (m.group(1), slot))])
            n += 1
        report['car_paints'] = 'reshuffled %d cars (control seed %d)' % (n, s['car_paints'])
    if s.get('trees') is not None:
        ti = stage.GetPrimAtPath('/World/content/trees/instancer')
        if ti:
            pi = UsdGeom.PointInstancer(ti)
            n = len(pi.GetProtoIndicesAttr().Get() or [])
            ids = pi.GetIdsAttr().Get()
            ids = list(ids) if ids is not None and len(ids) == n else list(range(n))
            hide = [i for i in ids if u01(seed, 'trees', i) >= s['trees']]
            UsdGeom.PointInstancer(stage.OverridePrim(ti.GetPath())).CreateInvisibleIdsAttr().Set(Vt.Int64Array(hide))
            report['trees'] = '%d of %d shown' % (n - len(hide), n)
    if s.get('lit_rooms') is not None:
        lv = _room_levels(stage, cur_tod)
        level = max((v for _, v in lv.values() if v is not None), default=0.0)
        if level <= 0: report['lit_rooms'] = 'time of day %s has no lit rooms (daylight): unchanged' % cur_tod
        else:
            on = 0
            for path, (attr, _) in sorted(lv.items()):
                house = re.match(r'(/World/content/houses/house_\d+)', path).group(1)
                lit = u01(seed, 'lit_rooms', house) < s['lit_rooms']; on += lit
                stage.OverridePrim(path).CreateAttribute(attr, Sdf.ValueTypeNames.Float).Set(float(level if lit else 0.0))
            report['lit_rooms'] = '%d of %d houses at %s %.0f' % (on, len(lv), cur_tod, level)
    if s.get('porch_lights') is not None:
        pl = stage.GetPrimAtPath('/World/lights/porch'); n = off = 0
        for p in (pl.GetChildren() if pl else []):
            n += 1
            if u01(seed, 'porch_lights', p.GetPath()) >= s['porch_lights']:
                stage.OverridePrim(p.GetPath()).CreateAttribute('inputs:intensity', Sdf.ValueTypeNames.Float).Set(0.0); off += 1
        report['porch_lights'] = '%d of %d on (where the time of day lights them)' % (n - off, n)
    if s.get('camera_lift') is not None:
        cam = stage.GetPrimAtPath('/World/content/cam_robot')
        if cam:
            order = list(cam.GetAttribute('xformOpOrder').Get() or [])
            order = [o for o in order if o != 'xformOp:translate:lift']
            ov = stage.OverridePrim(cam.GetPath())
            # outermost op, in the parent's frame (/World/content is Y-up): a pure height change
            ov.CreateAttribute('xformOp:translate:lift', Sdf.ValueTypeNames.Double3).Set(Gf.Vec3d(0, float(s['camera_lift']), 0))
            ov.CreateAttribute('xformOpOrder', Sdf.ValueTypeNames.TokenArray).Set(Vt.TokenArray(['xformOp:translate:lift'] + order))
            report['camera_lift'] = '%+.2f m' % s['camera_lift']
    return report


def write(export_dir, name, s):
    """file mode: <export>/controls_<name>.usda over traffic + wind + scene"""
    from pxr import Sdf, Usd
    base = [f for f in ('traffic.usd', 'wind.usd', 'scene.usd') if os.path.exists(os.path.join(export_dir, f))]
    ref = Sdf.Layer.FindOrOpen(os.path.join(export_dir, 'scene_traffic.usda')) or Sdf.Layer.FindOrOpen(os.path.join(export_dir, 'scene.usd'))
    out = os.path.join(export_dir, 'controls_%s.usda' % name)
    if os.path.exists(out): os.remove(out)
    lay = Sdf.Layer.CreateNew(out)
    lay.subLayerPaths = base
    if ref.HasStartTimeCode(): lay.startTimeCode = ref.startTimeCode
    if ref.HasEndTimeCode(): lay.endTimeCode = ref.endTimeCode
    lay.timeCodesPerSecond = ref.timeCodesPerSecond; lay.framesPerSecond = ref.framesPerSecond
    lay.defaultPrim = 'World'
    meta = {'sfh:controls': json.dumps(s, sort_keys=True)}
    if s.get('fog'):
        fog = Sdf.Layer.FindOrOpen(os.path.join(export_dir, 'scene_fog.usda'))
        if fog and 'renderSettings' in fog.customLayerData: meta['renderSettings'] = fog.customLayerData['renderSettings']
    lay.customLayerData = meta
    lay.Save()
    st = Usd.Stage.Open(out)
    from pxr import UsdGeom
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(st, 1.0)
    st.SetEditTarget(st.GetRootLayer())
    report = author(st, s, {'file': out})
    st.GetRootLayer().Save()
    return report


def apply(stage, s):
    """live mode: (re)write the overrides into a 'controls' sublayer at the top of an open stage"""
    from pxr import Sdf, Usd
    s = dict(s)
    for k in s:
        if k not in SETTINGS: raise ValueError('unknown setting %r' % k)
    root = stage.GetRootLayer()
    tag = 'sfh_controls'
    lay = next((Sdf.Layer.Find(p) for p in root.subLayerPaths if tag in p), None)
    if lay is None:
        lay = Sdf.Layer.CreateAnonymous(tag); root.subLayerPaths.insert(0, lay.identifier)
    lay.Clear()
    with Usd.EditContext(stage, Usd.EditTarget(lay)):
        return author(stage, s, {'layer': lay.identifier})


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('export', help='seed folder, e.g. isaac_export/sf_seed5')
    ap.add_argument('--name', default='custom')
    ap.add_argument('--set', action='append', default=[], metavar='NAME=VALUE')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()
    if a.list:
        for k, (t, d, r, what) in SETTINGS.items():
            print('%-13s %-6s %-28s %s' % (k, t.__name__, ', '.join(map(str, r)) if t is str else '%s..%s' % r, what))
        raise SystemExit
    print(json.dumps(write(os.path.abspath(a.export), a.name, parse(a.set)), indent=1))

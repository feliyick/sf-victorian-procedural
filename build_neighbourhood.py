"""
build_neighbourhood.py - builds the SF neighbourhood network in its own scene file (hython; re-runnable):

    hython build_neighbourhood.py [--seed N] [--set NAME=VALUE ...] [--out SF_Neighbourhood_v1.hipnc] [--json render/neighbourhood/plan_N.json]

Creates /obj/sf_neighbourhood with NB_CONTROLS (every parameter, artist-facing) driving sf_layout (sf_layout.vfl),
saves the .hipnc (never touches SanFranciscoHouse_v4_hda.hipnc) and dumps the plan (blocks, parks, lots, roads,
hills) to JSON for previews and for the next stages.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--out', default=os.path.join(HERE, 'SF_Neighbourhood_v1.hipnc'))
ap.add_argument('--json', default=None)
ap.add_argument('--set', action='append', default=[], metavar='NAME=VALUE',
                help='override any NB_CONTROLS parameter, e.g. --set car_density=0.3 --set hills=5 (repeatable; see PARMS)')
a = ap.parse_args()

import hou

# name, label, default, (min, max), help
PARMS = [
    ('seed', 'Seed', 1, (0, 1000), 'same seed + same parameters = the same neighbourhood'),
    ('size', 'Area Size (m)', 600.0, (150, 2000), 'side of the square area'),
    ('block_w', 'Block Length', 120.0, (60, 250), 'block length along its street (SF: ~125-180 m)'),
    ('block_d', 'Block Depth', 76.0, (40, 120), 'two lots back to back (SF: 2 x 100 ft ~ 61-84 m)'),
    ('street_w', 'Street Width', 20.0, (10, 40), 'kerb to kerb plus sidewalks (SF: ~20 m / 66 ft)'),
    ('avenue_w', 'Diagonal Avenue Width', 36.0, (15, 60), 'the Market St style avenue between the two grids'),
    ('grid_a_deg', 'Grid A Angle', 0.0, (-90, 90), 'first street grid'),
    ('grid_b_deg', 'Grid B Angle', 28.0, (-90, 90), 'second street grid, beyond the avenue'),
    ('avenue_deg', 'Avenue Angle', -35.0, (-90, 90), 'direction of the diagonal avenue'),
    ('hills', 'Hills', 3, (0, 8), 'number of hills'),
    ('hill_h_min', 'Hill Height Min', 18.0, (0, 200), ''),
    ('hill_h_max', 'Hill Height Max', 60.0, (0, 300), 'Twin Peaks ~ 280 m, Alamo Square ~ 70 m above the flats'),
    ('hill_r_min', 'Hill Radius Min', 110.0, (20, 400), ''),
    ('hill_r_max', 'Hill Radius Max', 220.0, (20, 600), ''),
    ('tilt', 'Ground Tilt', 0.02, (0, 0.1), 'overall slope of the land'),
    ('max_grade', 'Max Street Grade', 0.30, (0.05, 0.6), 'steeper blocks become hillside park (SF steepest ~ 31.5%; houses on steep lots get a Grade Line: buried ground-floor windows become solid wall)'),
    ('contour_frac', 'Contour Road Height', 0.7, (0.1, 0.95), 'where the curving road rings the tallest hill'),
    ('park_chance', 'Park Chance', 0.06, (0, 0.5), 'random squares like Alamo Square'),
    ('lot_w_min', 'Lot Width Min', 6.4, (4, 20), 'SF standard lot is 25 ft = 7.6 m'),
    ('lot_w_max', 'Lot Width Max', 9.6, (4, 30), ''),
    ('yard_trees', 'Back Garden Trees', 0.6, (0, 1.5), 'average trees per back garden (0 = none)'),
    ('sidewalk_w', 'Sidewalk Width', 3.0, (1.5, 6), 'SF sidewalks ~ 3 m (10 ft)'),
    ('kerb_h', 'Kerb Height', 0.15, (0.05, 0.3), ''),
    ('lamp_spacing', 'Street Lamp Spacing', 28.0, (0, 80), 'metres between lamps along each sidewalk (0 = none)'),
    ('car_density', 'Parked Cars', 0.65, (0, 1), 'chance each free parking space along a kerb has a car'),
    ('street_trees', 'Street Trees', 0.55, (0, 1), 'chance of a street tree (in a sidewalk well) every ~8 m'),
    ('bin_chance', 'Bins Out', 0.35, (0, 1), 'share of houses with their three bins out at the kerb'),
    ('trolley', 'Muni Trolley Line', 1, (0, 1), 'a trolley-bus line (overhead wires + stops) along the longest street (0 = none)'),
    ('pole_spacing', 'Utility Pole Spacing', 34.0, (0, 80), 'wood poles + overhead wires along one side of each street (0 = none)'),
    ('backdrop_r', 'Backdrop Radius', 2500.0, (0, 6000), 'terrain + far hills continue this far out (0 = no backdrop)'),
    ('city_r', 'Distant City Radius', 1400.0, (0, 5000), 'hazy row-house blocks continue grid A this far out'),
]
INTS = {'seed', 'hills', 'trolley'}

hou.hipFile.clear(suppress_save_prompt=True)
hou.hipFile.setName(a.out)
geo = hou.node('/obj').createNode('geo', 'sf_neighbourhood')
for c in geo.children(): c.destroy()

ctrl = geo.createNode('null', 'NB_CONTROLS')
ptg = ctrl.parmTemplateGroup()
for name, label, d, (lo, hi), helptext in PARMS:
    if name in INTS: t = hou.IntParmTemplate(name, label, 1, default_value=(int(d),), min=lo, max=hi, help=helptext)
    else: t = hou.FloatParmTemplate(name, label, 1, default_value=(float(d),), min=lo, max=hi, help=helptext)
    ptg.append(t)
ctrl.setParmTemplateGroup(ptg)
ctrl.parm('seed').set(a.seed)
_names = {n for n, *_ in PARMS}
for kv in a.set:                                              # agentic / batch control: any parameter by name
    k, _, v = kv.partition('=')
    if k not in _names: raise SystemExit('--set %s: unknown parameter (known: %s)' % (k, ' '.join(sorted(_names))))
    ctrl.parm(k).set(int(float(v)) if k in INTS else float(v))

lay = geo.createNode('attribwrangle', 'sf_layout')
lay.parm('class').set(0)                                    # detail: runs once
lay.parm('snippet').set(open(os.path.join(HERE, 'sf_layout.vfl')).read())
lptg = lay.parmTemplateGroup()
for name, label, d, (lo, hi), _ in PARMS:                   # spare parms on the wrangle, driven by NB_CONTROLS
    t = hou.IntParmTemplate(name, label, 1) if name in INTS else hou.FloatParmTemplate(name, label, 1)
    lptg.append(t)
lay.setParmTemplateGroup(lptg)
for name, *_ in PARMS:
    lay.parm(name).setExpression('ch("../NB_CONTROLS/%s")' % name)

lib_file = os.path.join(HERE, 'library', 'houses', 'library_points.bgeo.sc')
libsop = geo.createNode('file', 'house_library')            # one point per library variant (build_house_library.py)
libsop.parm('file').set('$HIP/library/houses/library_points.bgeo.sc')
if os.path.exists(lib_file): lay.setInput(1, libsop)
out = geo.createNode('null', 'OUT_PLAN'); out.setInput(0, lay)
hp = geo.createNode('attribwrangle', 'house_points')         # where each library house goes
hp.parm('class').set(0); hp.parm('snippet').set(open(os.path.join(HERE, 'house_points.vfl')).read())
hp.setInput(0, out); hp.setInput(1, libsop)
hptg = hp.parmTemplateGroup()
for nm in ('sidewalk_w', 'kerb_h'): hptg.append(hou.FloatParmTemplate(nm, nm, 1))
hptg.append(hou.IntParmTemplate('corner_sides', 'corner_sides', 1, default_value=(1,)))   # exposed side walls get windows / bays
hp.setParmTemplateGroup(hptg)
hp.parm('sidewalk_w').setExpression('ch("../NB_CONTROLS/sidewalk_w")')    # camera targets sit on the sidewalk
hp.parm('kerb_h').setExpression('ch("../NB_CONTROLS/kerb_h")')            # house bases sit on the sidewalk (ground + kerb)
cc = geo.createNode('python', 'cam_check')                   # security cameras: re-mount any whose view a neighbour blocks
cc.parm('python').set(open(os.path.join(HERE, 'cam_check.py')).read())
cc.setInput(0, hp)
hk = geo.createNode('python', 'houses_packed')               # packed disk prims = instanced houses
hk.parm('python').set(open(os.path.join(HERE, 'houses_packed.py')).read())
hk.setInput(0, hp)                                            # (cam_check only feeds the optional security cameras)
outh = geo.createNode('null', 'OUT_HOUSES'); outh.setInput(0, hk)
strs = geo.createNode('attribwrangle', 'sf_streets')          # sidewalks, kerbs, the curving hill road
strs.parm('class').set(0); strs.parm('snippet').set(open(os.path.join(HERE, 'sf_streets.vfl')).read())
strs.setInput(0, out)
sptg = strs.parmTemplateGroup()
for nm in ('sidewalk_w', 'kerb_h', 'street_w', 'lamp_spacing'): sptg.append(hou.FloatParmTemplate(nm, nm, 1))
strs.setParmTemplateGroup(sptg)
for nm in ('sidewalk_w', 'kerb_h', 'street_w', 'lamp_spacing'): strs.parm(nm).setExpression('ch("../NB_CONTROLS/%s")' % nm)
dress = geo.createNode('attribwrangle', 'street_dress')       # driveways, markings, tree wells, car / hydrant / bin points
dress.parm('class').set(0); dress.parm('snippet').set(open(os.path.join(HERE, 'street_dress.vfl')).read())
dress.setInput(0, strs); dress.setInput(1, hp); dress.setInput(2, libsop)
dtg = dress.parmTemplateGroup()
for nm in ('sidewalk_w', 'kerb_h', 'car_density', 'street_trees', 'bin_chance', 'pole_spacing'): dtg.append(hou.FloatParmTemplate(nm, nm, 1))
dtg.append(hou.IntParmTemplate('seed', 'seed', 1))
# realistic library cars (car_kit.py -> library/props/cars.json); without it street_dress keeps the procedural kit
dtg.append(hou.StringParmTemplate('car_len', 'car_len', 1)); dtg.append(hou.StringParmTemplate('car_w', 'car_w', 1))
dtg.append(hou.IntParmTemplate('car_slots', 'car_slots', 1))
dtg.append(hou.IntParmTemplate('sign_names', 'sign_names', 1))   # corner signs (sign_kit.py); 0 = none
dtg.append(hou.IntParmTemplate('pole_files', 'pole_files', 1))   # utility pole variants (pole_kit.py); 0 = none
dtg.append(hou.StringParmTemplate('muni_routes', 'muni_routes', 1))   # Muni stop routes (sign_kit.py muni.json); "" = none
dtg.append(hou.IntParmTemplate('trolley', 'trolley', 1))
dtg.append(hou.IntParmTemplate('sweep_signs', 'sweep_signs', 1))   # street-cleaning sign variants (sign_kit.py); 0 = none
dtg.append(hou.IntParmTemplate('tactile_pads', 'tactile_pads', 1))  # yellow dome pads at the crosswalk kerbs (sign_kit tactile_pad)
dtg.append(hou.IntParmTemplate('name_stamps', 'name_stamps', 1))    # street names set in the corner sidewalk (sign_kit stamp_<n>)
dress.setParmTemplateGroup(dtg)
_cj = os.path.join(HERE, 'library', 'props', 'cars.json')
if os.path.exists(_cj):
    _cars = json.load(open(_cj))
    _ms = _cars.get('models') or []
    if _ms and all(m and all(os.path.exists(os.path.join(HERE, 'library', 'props', f)) for f in m['files']) for m in _ms):
        dress.parm('car_len').set(' '.join('%.3f' % m['length'] for m in _ms))
        dress.parm('car_w').set(' '.join('%.3f' % m['weight'] for m in _ms))
        dress.parm('car_slots').set(_cars.get('slots', 8))
        print('library cars: %d models x %d paint / dirt slots' % (len(_ms), _cars.get('slots', 8)), flush=True)
_sj = os.path.join(HERE, 'library', 'props', 'signs.json')
if os.path.exists(_sj) and os.path.exists(os.path.join(HERE, 'library', 'props', 'stop_sign.bgeo.sc')):
    dress.parm('sign_names').set(len(json.load(open(_sj))['names']))
_mj = os.path.join(HERE, 'library', 'props', 'muni.json')
if os.path.exists(_mj) and os.path.exists(os.path.join(HERE, 'library', 'props', 'trolley_pole.bgeo.sc')):
    _mu = json.load(open(_mj))
    if all(os.path.exists(os.path.join(HERE, 'library', 'props', f)) for f in _mu['files']):
        dress.parm('muni_routes').set(' '.join(_mu['routes']))
dress.parm('trolley').setExpression('ch("../NB_CONTROLS/trolley")')
_wj = os.path.join(HERE, 'library', 'props', 'street_wear.json')
if os.path.exists(_wj) and all(os.path.exists(os.path.join(HERE, 'library', 'props', f)) for f in json.load(open(_wj))['sweep']):
    dress.parm('sweep_signs').set(len(json.load(open(_wj))['sweep']))
    _w = json.load(open(_wj)); dress.parm('tactile_pads').set(int('tactile_pad' in _w)); dress.parm('name_stamps').set(int('stamps' in _w))
_pj = os.path.join(HERE, 'library', 'props', 'poles.json')
if os.path.exists(_pj) and all(os.path.exists(os.path.join(HERE, 'library', 'props', f)) for f in json.load(open(_pj))['files']):
    dress.parm('pole_files').set(len(json.load(open(_pj))['files']))
for nm in ('sidewalk_w', 'kerb_h', 'car_density', 'street_trees', 'bin_chance', 'pole_spacing', 'seed'): dress.parm(nm).setExpression('ch("../NB_CONTROLS/%s")' % nm)
keep = geo.createNode('blast', 'streets_only'); keep.setInput(0, dress)  # keep only the new street faces
keep.parm('group').set('sidewalk kerb road_ribbon driveway markings tree_well well_plants park_paths fences leaf_litter foundation steps wires trolley_wires'); keep.parm('negate').set(1)
props = geo.createNode('blast', 'props_only'); props.setInput(0, dress)       # car / hydrant / bin points (no prims)
props.parm('grouptype').set(3); props.parm('group').set('car_pts hydrant_pts bin_pts sign_pts pole_pts addr_pts furn_pts paving_pts'); props.parm('negate').set(1); props.parm('removegrp').set(0)
outp = geo.createNode('null', 'OUT_PROPS'); outp.setInput(0, props)
strees = geo.createNode('blast', 'street_trees_only'); strees.setInput(0, dress)
strees.parm('grouptype').set(3); strees.parm('group').set('street_trees park_trees'); strees.parm('negate').set(1); strees.parm('removegrp').set(0)
outst = geo.createNode('null', 'OUT_STREET_TREES')                  # wired below: + the distant city's street trees
lamps = geo.createNode('blast', 'lamps_only'); lamps.setInput(0, dress)       # lamp points (no prims)
lamps.parm('grouptype').set(3); lamps.parm('group').set('lamps'); lamps.parm('negate').set(1); lamps.parm('removegrp').set(0)
outl = geo.createNode('null', 'OUT_LAMPS'); outl.setInput(0, lamps)
outs = geo.createNode('null', 'OUT_STREETS'); outs.setInput(0, keep)
rts = geo.createNode('blast', 'routes_only'); rts.setInput(0, dress)        # robot routes: sidewalk loops per block
rts.parm('group').set('robot_route'); rts.parm('negate').set(1)
rcl = geo.createNode('python', 'route_clear')                 # slide the routes round stoops (robot clearance)
rcl.parm('python').set(open(os.path.join(HERE, 'route_clear.py')).read())
rcl.setInput(0, rts); rcl.setInput(1, hp); rcl.setInput(2, dress)
outr = geo.createNode('null', 'OUT_ROUTES'); outr.setInput(0, rcl)
bd = geo.createNode('attribwrangle', 'nb_backdrop')           # terrain beyond the map, far hills, distant city, Sutro Tower
bd.parm('class').set(0); bd.parm('snippet').set(open(os.path.join(HERE, 'nb_backdrop.vfl')).read())
bd.setInput(0, out)
btg = bd.parmTemplateGroup()
for nm in ('size', 'grid_a_deg', 'block_w', 'block_d', 'street_w', 'backdrop_r', 'city_r'): btg.append(hou.FloatParmTemplate(nm, nm, 1))
btg.append(hou.IntParmTemplate('seed', 'seed', 1))
for nm in ('lod_w', 'lod_fz', 'lod_d'): btg.append(hou.StringParmTemplate(nm, nm, 1))
btg.append(hou.FloatParmTemplate('lod_r', 'lod_r', 1))
bd.setParmTemplateGroup(btg)
_lj = os.path.join(HERE, 'library', 'houses_lod', 'lod.json')               # lod_kit.py: simplified houses for the distant city
if os.path.exists(_lj):
    _l = json.load(open(_lj))
    bd.parm('lod_w').set(' '.join('%.3f' % e['W'] for e in _l)); bd.parm('lod_fz').set(' '.join('%.3f' % e['front_z'] for e in _l))
    bd.parm('lod_d').set(' '.join('%.3f' % e['D'] for e in _l)); bd.parm('lod_r').set(1500.0)                # every distant block (instances are cheap)
for nm in ('size', 'grid_a_deg', 'block_w', 'block_d', 'street_w', 'backdrop_r', 'city_r', 'seed'): bd.parm(nm).setExpression('ch("../NB_CONTROLS/%s")' % nm)
bdk = geo.createNode('blast', 'backdrop_only'); bdk.setInput(0, bd)
bdk.parm('group').set('bd_terrain bd_city bd_tower'); bdk.parm('negate').set(1)
outb = geo.createNode('null', 'OUT_BACKDROP'); outb.setInput(0, bdk)
bdh = geo.createNode('blast', 'backdrop_houses_only'); bdh.setInput(0, bd)
bdh.parm('grouptype').set(3); bdh.parm('group').set('bd_house_pts'); bdh.parm('negate').set(1); bdh.parm('removegrp').set(0)
outbh = geo.createNode('null', 'OUT_BACKDROP_HOUSES'); outbh.setInput(0, bdh)
lanes = geo.createNode('blast', 'lanes_only'); lanes.setInput(0, dress)     # driving lanes for traffic_people.py
lanes.parm('group').set('traffic_lanes'); lanes.parm('negate').set(1)
outln = geo.createNode('null', 'OUT_LANES'); outln.setInput(0, lanes)
bdt = geo.createNode('blast', 'backdrop_trees_only'); bdt.setInput(0, bd)     # distant street trees (group street_trees too)
bdt.parm('grouptype').set(3); bdt.parm('group').set('bd_trees'); bdt.parm('negate').set(1); bdt.parm('removegrp').set(0)
stm = geo.createNode('merge', 'street_trees_all'); stm.setInput(0, strees); stm.setInput(1, bdt)
outst.setInput(0, stm)
out.setDisplayFlag(True); out.setRenderFlag(True)
geo.layoutChildren()

g = out.geometry()
sys.path.insert(0, HERE); import stair_kit
stair_kit.ensure(hp.geometry())                              # this plan's front stairs (Street Drop per lot), cached
errs = lay.errors()
if errs: raise SystemExit('sf_layout errors: %s' % errs)
hou.hipFile.save(a.out)

# ---------- plan JSON (previews, next stages) ----------
def poly(p): return [[round(v.point().position()[0], 2), round(v.point().position()[2], 2)] for v in p.vertices()]
plan = {'seed': a.seed, 'parms': {n: ctrl.evalParm(n) for n, *_ in PARMS},
        'hills': {k: list(g.attribValue(k)) for k in ('hill_x', 'hill_z', 'hill_h', 'hill_r')},
        'contour_h': g.attribValue('contour_h'), 'blocks': [], 'parks': [], 'lots': [], 'roads': {}}
for grp, key in (('blocks', 'blocks'), ('parks', 'parks')):
    pg = g.findPrimGroup(grp)
    if pg: plan[key] = [{'poly': poly(p), 'slope': round(p.attribValue('slope'), 3), 'grid': p.attribValue('grid')} for p in pg.prims()]
lg = g.findPrimGroup('lots')
if lg:
    for p in lg.prims():
        plan['lots'].append({'poly': poly(p), 'id': p.attribValue('lot_id'), 'block': p.attribValue('block_id'),
                             'front': [round(c, 3) for c in p.attribValue('front')], 'frontage': round(p.attribValue('frontage'), 2),
                             'ground_y': round(p.attribValue('ground_y'), 2), 'house_seed': p.attribValue('house_seed')})
for grp in ('road_avenue', 'road_contour'):
    pg = g.findPrimGroup(grp)
    if pg: plan['roads'][grp] = [poly(p) for p in pg.prims()]
jpath = a.json or os.path.join(HERE, 'render', 'neighbourhood', 'plan_%d.json' % a.seed)
os.makedirs(os.path.dirname(jpath), exist_ok=True)
json.dump(plan, open(jpath, 'w'))
hg = outh.geometry()
print(json.dumps({'hip': a.out, 'json': jpath, 'blocks': len(plan['blocks']), 'parks': len(plan['parks']),
                  'lots': len(plan['lots']), 'houses': len(hg.prims()), 'street_faces': len(outs.geometry().prims()), 'street_errors': strs.errors() or dress.errors(), 'cars': len(outp.geometry().findPointGroup('car_pts').points()) if outp.geometry().findPointGroup('car_pts') else 0, 'street_trees': len(outst.geometry().points()), 'house_errors': hk.errors() or hp.errors(),
                  'contour_h': round(plan['contour_h'], 1), 'backdrop_errors': bd.errors(), 'backdrop_faces': len(outb.geometry().prims())}))

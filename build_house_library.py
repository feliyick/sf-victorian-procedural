"""
build_house_library.py - the house library for neighbourhood mode (hython; never saves the scene):

    hython build_house_library.py [--shapes 40] [--palettes 4] [--out library/houses]

Cooks the house HDA (all menus on Auto) for N seeds = N SHAPES, and each shape in K palettes = K colour variants
(the palette only changes paint, so every variant of a shape has identical geometry). Saves each variant as
<out>/house_s<seed>_p<palette>.bgeo.sc and writes <out>/library_points.bgeo.sc: one point per variant with
  i@proto (0..N*K-1), i@shape, i@seed, i@palette, f@W (house width), f@D (depth), f@front_z (how far the stoop /
  bays reach out in front of the facade), i@entry_type, s@file.
The neighbourhood layout sizes each lot to a library house width, so every house fits its lot exactly.
"""
import argparse, json, os, random, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--shapes', type=int, default=40)
ap.add_argument('--palettes', type=int, default=4)
ap.add_argument('--first-seed', type=int, default=1000)
ap.add_argument('--out', default=os.path.join(HERE, 'library', 'houses'))
a = ap.parse_args()
import hou

t0 = time.time()
hou.hipFile.load(os.path.join(HERE, 'SanFranciscoHouse_v4_hda.hipnc'), suppress_save_prompt=True, ignore_load_warnings=True)
g = hou.node('/obj/sf_house_geometry')
h = g.createNode('sfh::victorian_house', 'library_house')      # in memory only: every parm at its default (Auto)
sys.path.insert(0, HERE); from stair_kit import FLATS_CHANCE
h.parm('flats_chance').set(FLATS_CHANCE)                       # some wide entries get 2-3 front doors (flats)
# relative per-object USD paths (door_300/geo, bay_100/window_201/geo ...): the same rule as usd_structure, rooted at
# the house itself, so each placed copy nests its labelled objects under its own transform
rel = g.createNode('attribwrangle', 'library_paths'); rel.setInput(0, h); rel.parm('class').set(1)
snip = open(os.path.join(HERE, 'usd_structure.vfl')).read()
old_root = 'string house = sprintf("/World/houses/house_%d", i@house_id);'
assert old_root in snip
snip = snip.replace(old_root, 'string house = "";')
snip += '\n// library: make the path relative to the house ("/door_300/geo" -> "door_300/geo")\nif (startswith(s@path, "/")) s@path = s@path[1:];\n'
rel.parm('snippet').set(snip)
os.makedirs(a.out, exist_ok=True)
pts = hou.Geometry()
for name, default in (('proto', 0), ('shape', 0), ('seed', 0), ('palette', 0), ('entry_type', 0)):
    pts.addAttrib(hou.attribType.Point, name, default)
for name in ('W', 'D', 'front_z', 'door_x0', 'door_x1', 'door_y0', 'door_y1', 'door_rec', 'land_z',
             'garage_x0', 'garage_x1', 'garage_top'):
    pts.addAttrib(hou.attribType.Point, name, 0.0)
pts.addAttrib(hou.attribType.Point, 'file', '')
pts.addAttrib(hou.attribType.Point, 'units', 1)

rows = []
for s in range(a.shapes):
    seed = a.first_seed + s
    h.parm('seed').set(seed)
    h.parm('palette_choice').set(0)
    h.geometry()                                                  # cook the shape once
    bp = hou.node(h.path() + '/building_params').geometry()
    W, D = bp.attribValue('W'), bp.attribValue('D')
    sp = hou.node(h.path() + '/stair_params').geometry()
    etype = sp.attribValue('stair_entry') if sp.findGlobalAttrib('stair_entry') else -1
    # door + garage openings (house-local: x along the facade, y up, facade at z = 0): security camera mounts
    ep = hou.node(h.path() + '/entry_params').geometry()
    door = {k: ep.attribValue(v) for k, v in (('door_x0', 'ox0'), ('door_x1', 'ox1'), ('door_y0', 'oy0'), ('door_y1', 'oy1'),
                                              ('door_rec', 'rec'), ('land_z', 'land_z'))}
    units = ep.attribValue('units') if ep.findGlobalAttrib('units') else 1      # flats: one door per unit (house-local x spans)
    uspan = dict(units=units, unit_x0=[round(v, 3) for v in ep.attribValue('unit_x0')], unit_x1=[round(v, 3) for v in ep.attribValue('unit_x1')]) if units > 1 else dict(units=1)
    op = hou.node(h.path() + '/opening_params').geometry()
    gar = {'garage_x0': 0.0, 'garage_x1': 0.0, 'garage_top': 0.0}
    for gp in op.points():
        if gp.attribValue('name') == 'garage_door':
            gar = {'garage_x0': gp.attribValue('open_left'), 'garage_x1': gp.attribValue('open_right'), 'garage_top': gp.attribValue('open_top')}
    pals = random.Random(seed).sample(range(1, 13), a.palettes)     # K distinct named palettes (1..12)
    for p in pals:
        h.parm('palette_choice').set(p)
        geo = rel.geometry()
        bb = geo.boundingBox()
        fname = 'house_s%d_p%d.bgeo.sc' % (seed, p)
        geo.saveToFile(os.path.join(a.out, fname))
        pt = pts.createPoint(); pt.setPosition((len(rows) * 12.0, 0, 0))
        rec = dict(proto=len(rows), shape=s, seed=seed, palette=p, entry_type=int(etype), W=round(W, 3), D=round(D, 3),
                   front_z=round(bb.maxvec()[2], 3), file=fname, prims=len(geo.prims()))
        rec.update({k: round(v, 3) for k, v in door.items()}); rec.update({k: round(v, 3) for k, v in gar.items()}); rec.update(uspan)
        for k in ('proto', 'shape', 'seed', 'palette', 'entry_type', 'W', 'D', 'front_z', 'file', 'door_x0', 'door_x1',
                  'door_y0', 'door_y1', 'door_rec', 'land_z', 'garage_x0', 'garage_x1', 'garage_top', 'units'):
            pt.setAttribValue(k, rec[k])
        rows.append(rec)
    print('shape %2d seed %d  W %.2f  D %.2f  front %.2f  entry %s  (%.0fs)' % (s, seed, W, D, rows[-1]['front_z'], etype, time.time() - t0), flush=True)
pts.saveToFile(os.path.join(a.out, 'library_points.bgeo.sc'))
json.dump(rows, open(os.path.join(a.out, 'library.json'), 'w'), indent=1)
size = sum(os.path.getsize(os.path.join(a.out, r['file'])) for r in rows)
print('done: %d variants of %d shapes, %.0f MB, %.0fs' % (len(rows), a.shapes, size / 1e6, time.time() - t0))
# ground-level front profile per design (planters against the wall, clear of bays and stoops)
import runpy; runpy.run_path(os.path.join(HERE, 'library_front_profile.py'))

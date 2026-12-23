"""
tree_kit.py - builds the procedural tree library the neighbourhood plants (hython; re-runnable):

    hython tree_kit.py [--out library/trees] [--hip SF_Trees_v1.hipnc] [--only plane,ginkgo]

tree_build.vfl grows one tree (trunk, tapered branches, individual folded leaves) from a handful of controls:
height, crown width + shape, clear trunk height, branching levels, leaf density / size / colour / colour variation,
autumn share, bark colour. This script bakes PRESETS (SF street trees) x SEEDS into
    library/trees/tree_<preset>_s<seed>.bgeo.sc     base of trunk at the origin, up +y; prims: material bark / leaf,
                                                    Cd (linear), semantic_id 13, groups branches / leaves
    library/trees/trees.json                        file -> {preset, height, crown_w, clear_h, street, leaves}
and saves the tree network to --hip (/obj/tree_kit/tree_build, every control as a parm, so trees can be tuned by
hand there) - only if that file doesn't exist yet: an artist's edits in it are never overwritten.
"""
import argparse, json, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--out', default=os.path.join(HERE, 'library', 'trees'))
ap.add_argument('--hip', default=os.path.join(HERE, 'SF_Trees_v1.hipnc'))
ap.add_argument('--only', default='')
a = ap.parse_args()
import hou

# name: shape (0 round, 1 vase, 2 columnar, 3 spreading), height, crown_w, clear_h, levels, leaf_density, leaf_size,
#       leaf_col (sRGB), leaf_var, autumn, bark_col (sRGB), street (planted in sidewalk wells as well as gardens)
PRESETS = {
    'plane':         dict(shape=0, height=11.0, crown_w=8.5, clear_h=2.6, levels=5, leaf_density=1.0, leaf_size=0.221,
                          leaf_col=(0.34, 0.50, 0.18), leaf_var=0.35, autumn=0.0, bark_col=(0.56, 0.53, 0.44), street=1),
    'plane_autumn':  dict(shape=0, height=11.0, crown_w=8.5, clear_h=2.6, levels=5, leaf_density=0.85, leaf_size=0.221,
                          leaf_col=(0.50, 0.52, 0.22), leaf_var=0.35, autumn=0.65, bark_col=(0.56, 0.53, 0.44), street=1),
    'brisbane_box':  dict(shape=0, height=9.0, crown_w=6.0, clear_h=2.4, levels=5, leaf_density=1.8, leaf_size=0.130,
                          leaf_col=(0.20, 0.36, 0.13), leaf_var=0.30, autumn=0.0, bark_col=(0.42, 0.33, 0.26), street=1),
    'ginkgo':        dict(shape=2, height=9.0, crown_w=4.0, clear_h=2.4, levels=4, leaf_density=1.8, leaf_size=0.091,
                          leaf_col=(0.44, 0.60, 0.20), leaf_var=0.25, autumn=0.0, bark_col=(0.38, 0.34, 0.30), street=1),
    'ginkgo_autumn': dict(shape=2, height=9.0, crown_w=4.0, clear_h=2.4, levels=4, leaf_density=1.6, leaf_size=0.091,
                          leaf_col=(0.88, 0.76, 0.18), leaf_var=0.20, autumn=0.08, bark_col=(0.38, 0.34, 0.30), street=1),
    'purple_plum':   dict(shape=3, height=6.0, crown_w=6.0, clear_h=2.2, levels=5, leaf_density=1.4, leaf_size=0.078,
                          leaf_col=(0.34, 0.13, 0.15), leaf_var=0.30, autumn=0.0, bark_col=(0.25, 0.18, 0.16), street=1),
    'ficus':         dict(shape=0, height=7.0, crown_w=6.5, clear_h=2.4, levels=5, leaf_density=2.0, leaf_size=0.091,
                          leaf_col=(0.15, 0.31, 0.11), leaf_var=0.25, autumn=0.0, bark_col=(0.50, 0.48, 0.44), street=1),
    'elm':           dict(shape=1, height=12.0, crown_w=9.0, clear_h=2.8, levels=5, leaf_density=1.0, leaf_size=0.117,
                          leaf_col=(0.26, 0.44, 0.15), leaf_var=0.30, autumn=0.0, bark_col=(0.36, 0.31, 0.26), street=0),
}
SEEDS = (1, 2)
LABELS = {'seed': 'Seed', 'height': 'Height (m)', 'crown_w': 'Crown Width (m)', 'clear_h': 'Clear Trunk Height (m)',
          'shape': 'Crown Shape', 'levels': 'Branch Levels', 'leaf_density': 'Leaf Density', 'leaf_size': 'Leaf Size (m)',
          'leaf_col': 'Leaf Colour', 'leaf_var': 'Leaf Colour Variation', 'autumn': 'Autumn Share', 'bark_col': 'Bark Colour'}

hou.hipFile.clear(suppress_save_prompt=True)
kit = hou.node('/obj').createNode('geo', 'tree_kit')
tb = kit.createNode('attribwrangle', 'tree_build')
tb.parm('class').set(0)
tb.parm('snippet').set(open(os.path.join(HERE, 'tree_build.vfl')).read())
g = tb.parmTemplateGroup()
g.append(hou.IntParmTemplate('seed', LABELS['seed'], 1, default_value=(1,)))
for k in ('height', 'crown_w', 'clear_h'):
    g.append(hou.FloatParmTemplate(k, LABELS[k], 1, default_value=(PRESETS['plane'][k],), min=0.5, max=25))
g.append(hou.MenuParmTemplate('shape', LABELS['shape'], ('0', '1', '2', '3'), ('Round', 'Vase', 'Columnar', 'Spreading')))
g.append(hou.IntParmTemplate('levels', LABELS['levels'], 1, default_value=(5,), min=3, max=6, min_is_strict=True, max_is_strict=True))
for k, mx in (('leaf_density', 3.0), ('leaf_size', 0.4), ('leaf_var', 1.0), ('autumn', 1.0)):
    g.append(hou.FloatParmTemplate(k, LABELS[k], 1, default_value=(PRESETS['plane'][k],), min=0, max=mx))
for k in ('leaf_col', 'bark_col'):
    g.append(hou.FloatParmTemplate(k, LABELS[k], 3, default_value=PRESETS['plane'][k], look=hou.parmLook.ColorSquare,
                                   naming_scheme=hou.parmNamingScheme.RGBA))
tb.setParmTemplateGroup(g)
out = kit.createNode('null', 'OUT_TREE'); out.setInput(0, tb); out.setDisplayFlag(True); out.setRenderFlag(True)

def apply(preset, seed):
    for k, v in PRESETS[preset].items():
        if k == 'street': continue
        if isinstance(v, tuple): tb.parmTuple(k).set(v)
        elif k == 'shape': tb.parm(k).set(int(v))
        else: tb.parm(k).set(v)
    tb.parm('seed').set(seed)

os.makedirs(a.out, exist_ok=True)
jpath = os.path.join(a.out, 'trees.json')
lib = json.load(open(jpath)) if os.path.exists(jpath) else {}
only = set(filter(None, a.only.split(',')))
for name in PRESETS:
    if only and name not in only: continue
    for seed in SEEDS:
        t0 = time.time()
        apply(name, seed)
        geo = out.geometry()
        if tb.errors(): raise SystemExit('tree_build errors: %s' % (tb.errors(),))
        f = 'tree_%s_s%d.bgeo.sc' % (name, seed)
        geo.saveToFile(os.path.join(a.out, f))
        bb = geo.boundingBox()
        lg = geo.findPrimGroup('leaves')
        nleaf = len(lg.prims()) // 2 if lg else 0
        lib[f] = dict(preset=name, seed=seed, height=round(bb.maxvec()[1], 2), crown_w=round(max(bb.sizevec()[0], bb.sizevec()[2]), 2),
                      clear_h=PRESETS[name]['clear_h'], street=PRESETS[name]['street'], leaves=nleaf, prims=len(geo.prims()))
        print('%-28s h %5.2f  w %5.2f  leaves %6d  prims %7d  (%.1fs)' % (f, lib[f]['height'], lib[f]['crown_w'], nleaf, len(geo.prims()), time.time() - t0), flush=True)
json.dump(lib, open(jpath, 'w'), indent=1, sort_keys=True)
apply('plane', 1)
if not os.path.exists(a.hip):
    hou.hipFile.save(a.hip)
    print('saved', a.hip)
else:
    print('kept existing', a.hip, '(not overwritten)')

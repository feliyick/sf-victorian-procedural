"""
rebake_library_dressing.py - re-cook every library house after a window-dressing change (hython; re-runnable; never saves a scene)

    hython rebake_library_dressing.py [--limit N]

For each library.json row: cooks the house HDA exactly as stair_kit --prep does (seed, palette, Auto menus, flats), checks
that everything EXCEPT the window dressing (groups room / curtain / curtain_sheer / blind / plant / pot) matches the old
file (prim count per material and per object path; the stair railings may move from porch_400 to stairs_500/dress), then overwrites library/houses/<file> and, for raised entries, <file_ns> (the house without its stairs).
Only the 'prims' count in library.json changes. Graded houses (library/graded/) are NOT touched here: move them aside and
the next neighbourhood build re-bakes the ones it uses (stair_kit.ensure).
"""
import argparse, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('--limit', type=int, default=0); a = ap.parse_args()
LIB = os.path.join(HERE, 'library', 'houses')
DRESS = ('room', 'curtain', 'curtain_sheer', 'blind', 'plant', 'pot')
import hou
sys.path.insert(0, HERE); import stair_kit

import collections
MOVED = ('porch_400/geo', 'porch_400/ornament/geo', 'stairs_500/dress/geo')   # the HDA now files the stair railings /
                                                                              # newels under stairs_500/dress (as the stair files do)
def body(g):
    """everything that is not window dressing: prim count per material, and per path (the moved railings pooled)"""
    dressed = set()
    for gr in (g.findPrimGroup(x) for x in DRESS):
        if gr: dressed.update(p.number() for p in gr.prims())
    keep = [p for p in g.prims() if p.number() not in dressed]
    mats = collections.Counter(p.attribValue('material') for p in keep)
    paths = collections.Counter('railings (porch or stairs dress)' if p.attribValue('path') in MOVED else p.attribValue('path') for p in keep)
    return len(keep), mats, paths

rows = json.load(open(os.path.join(LIB, 'library.json')))
h, rel = stair_kit._house_node()
t0 = time.time(); done = 0
for r in rows[:a.limit or None]:
    h.parm('seed').set(r['seed']); h.parm('palette_choice').set(r['palette'])
    full = rel.geometry()
    if h.errors() or rel.errors(): raise SystemExit('%s: errors %s %s' % (r['file'], h.errors(), rel.errors()))
    old = hou.Geometry(); old.loadFromFile(os.path.join(LIB, r['file']))
    if body(full) != body(old): raise SystemExit('%s: the house itself changed (not only the dressing); stopping' % r['file'])
    full.saveToFile(os.path.join(LIB, r['file'])); r['prims'] = len(full.prims())
    if r.get('file_ns'):
        ns = stair_kit._stairs_only(full, keep=False)
        oldns = hou.Geometry(); oldns.loadFromFile(os.path.join(LIB, r['file_ns']))
        if body(ns) != body(oldns): raise SystemExit('%s: stair-less house changed; stopping' % r['file_ns'])
        ns.saveToFile(os.path.join(LIB, r['file_ns']))
    done += 1
    print('rebaked %-28s %6d prims  (%d/%d, %.0fs)' % (r['file'], r['prims'], done, len(rows), time.time() - t0), flush=True)
json.dump(rows, open(os.path.join(LIB, 'library.json'), 'w'), indent=1)
print('done: %d houses (%.0fs)' % (done, time.time() - t0))

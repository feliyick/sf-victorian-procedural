"""
make_submission.py - pack the work sample into one zip (plain python3; re-runnable; reads only, writes one zip).

    python3 make_submission.py --seeds 5 --dry-run        # list what goes in and the size, write nothing
    python3 make_submission.py --seeds 1 5 9              # -> submission/sf_neighbourhood_<date>.zip

Contents: README / LICENCE / credits, every script and VEX file, the house HDA, the neighbourhood .hipnc, the shared
Isaac assets (houses, props, materials) and the chosen seeds' stages (scene.usd, scene_traffic.usda + traffic.usd +
wind.usd, walk surface, routes, addresses, manifest), plus the hero renders. Backups, debug dumps, private notes
(_handoff, CLAUDE.local.md, *_HANDOFF.md, WEBSITE_UPDATE_PLAN.md) and review renders stay out.
"""
import os, sys, zipfile, argparse, datetime, fnmatch

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seeds', type=int, nargs='+', default=[5])
ap.add_argument('--dry-run', action='store_true')
ap.add_argument('--out', default=os.path.join(HERE, 'submission'))
a = ap.parse_args()

TOP = ['README.md', 'LICENSE', 'CLAUDE.md', 'SF_Neighbourhood_v1.hipnc', 'SanFranciscoHouse_v4_hda.hipnc']
TOP_GLOBS = ['*.py', '*.vfl']
DIRS = ['otls', 'vex', 'third_party', 'materials', 'isaac_export/houses', 'isaac_export/props', 'isaac_export/materials',
        'render/review/hero']
SKIP = ['patch_*.py', 'dump_*_debug.py', '*.pyc', '.DS_Store', '*_HANDOFF.md', 'CLAUDE.local.md', 'WEBSITE_UPDATE_PLAN.md',
        'CASE_STUDY_DRAFT.md']
SEED_FILES = ['scene.usd', 'scene_fog.usda', 'scene_traffic.usda', 'traffic.usd', 'wind.usd', 'walk_surface.usd',
              'walk_surface.json', 'robot_routes.json', 'addresses.json', 'stoops.json', 'manifest.json', 'people.json',
              'people_commands.txt']

def skip(rel):
    if any(fnmatch.fnmatch(os.path.basename(rel), p) for p in SKIP): return True
    parts = rel.split(os.sep)
    if any(d in ('backup', 'debug', '__pycache__') for d in parts[:-1]): return True   # e.g. otls/backup/*.hdanc
    if parts[0] == 'third_party': return not rel.endswith('.md')          # credits only: the built props are in isaac_export
    if parts[0] == 'materials':                                            # the builders + the current versions only
        keep = ('house_materials_v16.mtlx', 'house_materials_v23.mtlx', 'house_materials_v23_isaac.mtlx', 'mdl_isaac_v23', 'mdl_isaac_v24')
        return not (rel.endswith('.py') or any(k in parts[1] for k in keep))
    return False
files = [f for f in TOP if os.path.exists(os.path.join(HERE, f))]
for g in TOP_GLOBS:
    files += sorted(f for f in os.listdir(HERE) if fnmatch.fnmatch(f, g) and not skip(f))
for d in DIRS:
    for root, _, names in os.walk(os.path.join(HERE, d)):
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(root, n), HERE)
            if not skip(rel): files.append(rel)
missing = []
for s in a.seeds:
    for n in SEED_FILES:
        rel = os.path.join('isaac_export', 'sf_seed%d' % s, n)
        (files if os.path.exists(os.path.join(HERE, rel)) else missing).append(rel)
files = sorted(set(files))
size = sum(os.path.getsize(os.path.join(HERE, f)) for f in files)
print('%d files, %.2f GB uncompressed, seeds %s' % (len(files), size / 1e9, a.seeds))
for m in missing: print('  missing (run make_seed.py for that seed):', m)
if a.dry_run:
    by = {}
    for f in files: by[f.split(os.sep)[0] if os.sep in f else '.'] = by.get(f.split(os.sep)[0] if os.sep in f else '.', 0) + os.path.getsize(os.path.join(HERE, f))
    for k, v in sorted(by.items(), key=lambda x: -x[1]): print('  %-14s %8.1f MB' % (k, v / 1e6))
    sys.exit(0)
os.makedirs(a.out, exist_ok=True)
zp = os.path.join(a.out, 'sf_neighbourhood_%s.zip' % datetime.date.today().isoformat())
with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as z:
    for f in files:
        z.write(os.path.join(HERE, f), os.path.join('sf_neighbourhood', f))
print(zp, '%.2f GB' % (os.path.getsize(zp) / 1e9))

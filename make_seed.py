"""
make_seed.py - one neighbourhood, end to end, from the command line (plain python 3; calls hython).

    python3 make_seed.py --seed 5 [--set car_density=0.3 --set hills=5 ...] [--no-traffic] [--cars 30 --people 30]

Steps (each a separate hython process, stops at the first failure):
  1. build_neighbourhood.py   layout, streets, dressing, backdrop  -> SF_Neighbourhood_v1.hipnc + render/neighbourhood/plan_N.json
  2. export_neighbourhood_isaac.py   Isaac Sim stage                   -> isaac_export/sf_seedN/scene.usd (+ scene_fog.usda)
  3. export_walk_surface.py   robot walk surface                    -> isaac_export/sf_seedN/walk_surface.usd/.json
  4. traffic_people.py        moving cars + pedestrian walks        -> traffic.usda, scene_traffic.usda, people.json
  5. stoops_export.py         every front stoop measured as built   -> stoops.json
Same seed + same --set values = the same neighbourhood. Prints one JSON summary line (for agents / batch runs).
"""
import argparse, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
HYTHON = os.environ.get('HYTHON', '/Applications/Houdini/Houdini20.5.370/Frameworks/Houdini.framework/Versions/Current/Resources/bin/hython')
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, required=True)
ap.add_argument('--set', action='append', default=[], metavar='NAME=VALUE')
ap.add_argument('--no-traffic', action='store_true')
ap.add_argument('--cars', type=int, default=30)
ap.add_argument('--people', type=int, default=30)
a = ap.parse_args()

def run(script, *args):
    t = time.time()
    p = subprocess.run([HYTHON, os.path.join(HERE, script), *args], cwd=HERE, capture_output=True, text=True)
    last = [l for l in p.stdout.strip().splitlines() if l.strip()][-1:] or ['']
    if p.returncode != 0:
        sys.stderr.write(p.stdout[-3000:] + p.stderr[-3000:])
        raise SystemExit(json.dumps({'seed': a.seed, 'failed': script, 'code': p.returncode}))
    return {'script': script, 'seconds': round(time.time() - t, 1), 'last_line': last[0][:300]}

steps = [run('build_neighbourhood.py', '--seed', str(a.seed), *sum((['--set', kv] for kv in a.set), [])),
         run('export_neighbourhood_isaac.py', '--seed', str(a.seed)),
         run('export_walk_surface.py', '--seed', str(a.seed))]
if not a.no_traffic:
    steps.append(run('traffic_people.py', '--seed', str(a.seed), '--cars', str(a.cars), '--people', str(a.people)))
steps.append(run('stoops_export.py', str(a.seed)))           # the export wipes the seed folder: re-measure the stoops
out = os.path.join(HERE, 'isaac_export', 'sf_seed%d' % a.seed)
print(json.dumps({'seed': a.seed, 'set': a.set, 'out': out, 'entry': 'scene_traffic.usda' if not a.no_traffic else 'scene.usd',
                  'steps': steps}))

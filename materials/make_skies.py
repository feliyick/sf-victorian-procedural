"""
make_skies.py - gradient sky domes for the Isaac export, one per time of day (python3 + Houdini's hoiiotool):

    python3 materials/make_skies.py [--out materials/skies]

Writes <out>/sky_<tod>.exr (lat-long 1024 x 512, half float, linear): zenith -> mid -> horizon gradient above, a dim
ground colour below (the backdrop terrain hides it anyway), and skies.json with each sky's mean luminance over the
upper hemisphere, so the exporter can keep each dome light's overall strength where it was tuned.
These replace the flat-colour dome: the sky behind the city now has a real gradient, and it is also the light.
"""
import argparse, json, os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--out', default=os.path.join(HERE, 'skies'))
a = ap.parse_args()
OIIO = '/Applications/Houdini/Houdini20.5.370/Frameworks/Houdini.framework/Versions/20.5/Resources/bin/hoiiotool'
#          zenith               mid (30 deg)          horizon               ground
SKIES = {'morning': ((0.22, 0.34, 0.62), (0.50, 0.56, 0.74), (0.98, 0.80, 0.62), (0.20, 0.19, 0.17)),
         'midday':  ((0.07, 0.19, 0.58), (0.20, 0.37, 0.74), (0.62, 0.73, 0.88), (0.24, 0.23, 0.21)),   # deeper: Isaac read the first one as white
         'dusk':    ((0.06, 0.07, 0.20), (0.30, 0.20, 0.38), (1.00, 0.46, 0.20), (0.06, 0.05, 0.05)),
         'night':   ((0.003, 0.005, 0.016), (0.008, 0.012, 0.03), (0.03, 0.035, 0.06), (0.004, 0.004, 0.005))}
W, H = 1024, 512
upper, lower = int(H * 0.5 * 2 / 3), H // 2 - int(H * 0.5 * 2 / 3)        # zenith->mid band, mid->horizon band
def c(v): return ','.join('%.4f' % x for x in v)
def lum(v): return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
os.makedirs(a.out, exist_ok=True)
info = {}
for name, (zen, mid, hor, gnd) in SKIES.items():
    out = os.path.join(a.out, 'sky_%s.exr' % name)
    cmd = [OIIO, '--create', '%dx%d' % (W, H), '3',
           '--pattern', 'fill:top=%s:bottom=%s' % (c(zen), c(mid)), '%dx%d' % (W, upper), '3', '--swap', '--paste', '+0+0',
           '--pattern', 'fill:top=%s:bottom=%s' % (c(mid), c(hor)), '%dx%d' % (W, lower), '3', '--swap', '--paste', '+0+%d' % upper,
           '--pattern', 'fill:top=%s:bottom=%s' % (c(gnd), c([g * 0.7 for g in gnd])), '%dx%d' % (W, H // 2), '3', '--swap', '--paste', '+0+%d' % (H // 2),
           '-d', 'half', '-o', out]
    subprocess.run(cmd, check=True)
    # mean luminance of the upper hemisphere, weighted by solid angle (cos of elevation) - analytic from the stops
    import math
    tot = wsum = 0.0
    for k in range(90):
        el = math.radians(k + 0.5)
        t = 1 - (k + 0.5) / 90.0                                     # 0 at the horizon, 1 at the zenith
        col = [h + (m - h) * min(t / (1 / 3), 1) for h, m in zip(hor, mid)] if t < 1 / 3 else \
              [m + (z - m) * (t - 1 / 3) / (2 / 3) for m, z in zip(mid, zen)]
        tot += lum(col) * math.cos(el); wsum += math.cos(el)
    info[name] = {'file': os.path.basename(out), 'mean_luminance': round(tot / wsum, 4)}
json.dump(info, open(os.path.join(a.out, 'skies.json'), 'w'), indent=1)
print(json.dumps(info))

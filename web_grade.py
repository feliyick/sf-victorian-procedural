"""web_grade.py - grade a linear Karma EXR for the website without crushing the blacks.

    python web_grade.py render/review/hero/hill_street_golden.exr [--out x.png] [--stops 0.35] [--floor 8] [--toe 0.85]

Karma's direct PNG is a plain sRGB clip: golden-hour shadows (road, the shaded side of the street) sit at 0-10 of 255
and lose all detail. This keeps the scene linear until the end, then:
  1. exposure in stops (--stops)
  2. a soft shoulder above 0.8 so sky / windows / lamps roll off instead of clipping
  3. sRGB encode
  4. a toe: shadows lifted with a gentle gamma (--toe < 1 opens them), and a black floor (--floor, of 255) so the
     darkest pixel is deep grey, not 0
Writes <name>_web.png (lossless) and <name>_web.jpg (q92), and prints shadow statistics before / after.
Needs numpy, OpenEXR, Pillow (e.g. ~/HoudiniProjects/houdini-mcp/.venv/bin/python).
"""
import argparse, os
import numpy as np
import OpenEXR
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument('exr')
ap.add_argument('--out', default='')
ap.add_argument('--stops', type=float, default=0.35)
ap.add_argument('--floor', type=float, default=8.0)
ap.add_argument('--toe', type=float, default=0.85)
a = ap.parse_args()

with OpenEXR.File(a.exr) as f:
    ch = f.channels()
    px = (ch['RGBA'].pixels[..., :3] if 'RGBA' in ch else ch['RGB'].pixels).astype(np.float64)
x = np.clip(px, 0, None) * 2 ** a.stops
k = 0.8
x = np.where(x > k, k + (1 - k) * np.tanh((x - k) / (1 - k)), x)
y = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)
y = np.clip(y, 0, 1) ** a.toe
fl = a.floor / 255.0
y = fl + (1 - fl) * y
img = (np.clip(y, 0, 1) * 255 + 0.5).astype(np.uint8)
base = a.out[:-4] if a.out else os.path.splitext(a.exr)[0] + '_web'
Image.fromarray(img).save(base + '.png', optimize=True)
Image.fromarray(img).save(base + '.jpg', quality=92, subsampling=0)


def stats(im):
    L = im.astype(float).mean(-1)
    return 'median %.0f, p5 %.0f, darkest 1%% %.0f, below 16: %.1f%%' % (np.median(L), np.percentile(L, 5), np.percentile(L, 1), (L < 16).mean() * 100)


plain = np.where(np.clip(px, 0, 1) <= 0.0031308, 12.92 * np.clip(px, 0, 1), 1.055 * np.power(np.clip(px, 0, 1), 1 / 2.4) - 0.055)
print('plain sRGB :', stats((plain * 255).astype(np.uint8)))
print('graded     :', stats(img))
print(base + '.png')

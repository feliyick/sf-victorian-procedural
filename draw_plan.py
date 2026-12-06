"""
draw_plan.py - top-down picture of a neighbourhood plan JSON (from build_neighbourhood.py):

    python draw_plan.py render/neighbourhood/plan_1.json [more.json ...]   -> plan_N.png beside each JSON

Shaded hills with 10 m contour lines, streets (the background), house blocks, parks, lots coloured by grid,
the diagonal avenue and the contour road. Plain PIL + numpy, no Houdini needed.
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw

def height(x, z, P):
    h = P['hills']; y = 0.0
    for hx, hz, hh, hr in zip(h['hill_x'], h['hill_z'], h['hill_h'], h['hill_r']):
        y = y + hh * np.exp(-((x - hx) ** 2 + (z - hz) ** 2) / (2 * hr * hr))
    return y

def draw(path, W=1100):
    P = json.load(open(path)); S = P['parms']['size']
    m = 30; sc = (W - 2 * m) / S
    px = lambda x, z: (m + (x + S / 2) * sc, m + (z + S / 2) * sc)
    # terrain shading + contour lines
    xs = np.linspace(-S / 2, S / 2, W - 2 * m); X, Z = np.meshgrid(xs, xs)
    Y = height(X, Z, P)
    gy, gx = np.gradient(Y)
    shade = np.clip(0.75 + (-gx - gy) * 2.5, 0.45, 1.0)
    base = np.stack([0.80 * shade, 0.79 * shade, 0.76 * shade], -1)
    lines = (np.abs((Y % 10) - 5) > 4.6)
    base[lines] *= 0.82
    img = Image.new('RGB', (W, W), (250, 249, 246))
    img.paste(Image.fromarray((base * 255).astype(np.uint8)), (m, m))
    d = ImageDraw.Draw(img, 'RGBA')
    for b in P['blocks']: d.polygon([px(*q) for q in b['poly']], fill=(236, 230, 218, 255))
    for b in P['parks']: d.polygon([px(*q) for q in b['poly']], fill=(150, 196, 120, 255))
    cols = [(232, 120, 140), (110, 160, 220)]
    for l in P['lots']:
        d.polygon([px(*q) for q in l['poly']], fill=cols[0 if l['block'] % 2 == 0 else 1] + (90,), outline=(60, 60, 70, 255))
    for seg in P['roads'].get('road_avenue', []):
        d.line([px(*q) for q in seg], fill=(70, 70, 80, 120), width=max(2, int(P['parms']['avenue_w'] * sc * 0.4)))
    for ring in P['roads'].get('road_contour', []):
        d.line([px(*q) for q in ring], fill=(240, 64, 140, 255), width=max(2, int(P['parms']['street_w'] * sc * 0.35)))
    d.text((m, 6), 'seed %d  |  %d blocks, %d parks, %d lots  |  contour road at %.0f m' % (
        P['seed'], len(P['blocks']), len(P['parks']), len(P['lots']), P['contour_h']), fill=(29, 35, 64))
    out = os.path.splitext(path)[0] + '.png'
    img.save(out); return out

if __name__ == '__main__':
    for p in sys.argv[1:]: print(draw(p))

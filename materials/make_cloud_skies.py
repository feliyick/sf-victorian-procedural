"""
make_cloud_skies.py - procedural cloudy sky domes, one per time of day (hython: needs OpenImageIO + numpy).

    hython materials/make_cloud_skies.py [--out materials/skies_clouds] [--res 4096] [--seed 7]

The make_skies.py gradients (same stops) + a cloud layer + horizon haze, lat-long, half-float EXR, skies.json with
each sky's cos-weighted mean upper-hemisphere luminance (so the exporter keeps each dome's tuned strength).
Clouds: a flat cloud deck at height Hc seen from the ground, so they shrink and crowd towards the horizon like real
ones; fbm value noise thresholded by coverage; shading by sampling the noise again a little towards the light
(thicker towards the sun = darker underside). No sun disc: the scene's distant light is the sun.
"""
import argparse, json, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
#          zenith               mid (30 deg)          horizon               ground        (as make_skies.py)
GRAD = {'morning': ((0.22, 0.34, 0.62), (0.50, 0.56, 0.74), (0.98, 0.80, 0.62), (0.20, 0.19, 0.17)),
        'midday':  ((0.07, 0.19, 0.58), (0.20, 0.37, 0.74), (0.62, 0.73, 0.88), (0.24, 0.23, 0.21)),
        'dusk':    ((0.06, 0.07, 0.20), (0.30, 0.20, 0.38), (1.00, 0.46, 0.20), (0.06, 0.05, 0.05)),
        'night':   ((0.003, 0.005, 0.016), (0.008, 0.012, 0.03), (0.03, 0.035, 0.06), (0.004, 0.004, 0.005))}
#           coverage  softness  scale  lit colour            shadow colour          haze colour, haze strength
CLOUD = {'morning': (0.40, 0.22, 0.9, (1.00, 0.90, 0.80), (0.50, 0.50, 0.56), (0.85, 0.82, 0.80), 0.85),   # SF marine layer
         'midday':  (0.56, 0.14, 1.0, (1.00, 1.00, 1.00), (0.46, 0.50, 0.58), (0.72, 0.78, 0.86), 0.55),   # scattered cumulus
         'dusk':    (0.50, 0.18, 1.1, (1.00, 0.52, 0.28), (0.16, 0.11, 0.17), (0.95, 0.50, 0.28), 0.50),
         'night':   (0.35, 0.25, 0.8, (0.060, 0.042, 0.030), (0.012, 0.012, 0.018), (0.05, 0.04, 0.035), 0.60)}  # city glow


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(HERE, 'skies_clouds'))
    ap.add_argument('--res', type=int, default=4096)
    ap.add_argument('--seed', type=int, default=7)
    a = ap.parse_args()
    import numpy as np
    import OpenImageIO as oiio
    rng = np.random.default_rng(a.seed)
    N = 256
    lattice = [rng.random((N, N), dtype=np.float32) for _ in range(7)]

    def vnoise(x, y, lat):
        xi, yi = np.floor(x), np.floor(y)
        fx, fy = x - xi, y - yi
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        x0, y0 = xi.astype(np.int64) % N, yi.astype(np.int64) % N
        x1, y1 = (x0 + 1) % N, (y0 + 1) % N
        a_, b_ = lat[y0, x0], lat[y0, x1]
        c_, d_ = lat[y1, x0], lat[y1, x1]
        return (a_ + (b_ - a_) * fx) + ((c_ + (d_ - c_) * fx) - (a_ + (b_ - a_) * fx)) * fy

    def fbm(x, y, octaves=7):
        s, amp, tot = 0.0, 0.5, 0.0
        for o in range(octaves):
            s = s + amp * vnoise(x * (2 ** o) + 17.3 * o, y * (2 ** o) - 9.1 * o, lattice[o]); tot += amp; amp *= 0.5
        return s / tot

    W, H = a.res, a.res // 2
    os.makedirs(a.out, exist_ok=True)
    el = (0.5 - (np.arange(H, dtype=np.float32) + 0.5) / H) * np.pi            # +90 (top row) .. -90
    az = (np.arange(W, dtype=np.float32) + 0.5) / W * 2 * np.pi
    EL, AZ = np.meshgrid(el, az, indexing='ij')
    up = EL > 0
    lum_w = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    info = {}
    for tod, (zen, mid, hor, gnd) in GRAD.items():
        cov, soft, scl, lit, shd, haze, hs = CLOUD[tod]
        zen, mid, hor, gnd = (np.array(c, np.float32) for c in (zen, mid, hor, gnd))
        lit, shd, haze = (np.array(c, np.float32) for c in (lit, shd, haze))
        # gradient (as make_skies: horizon -> mid over the lower third of the upper hemisphere, mid -> zenith above)
        t = np.clip(EL / (np.pi / 2), 0, 1)[..., None]
        sky = np.where(t < 1 / 3, hor + (mid - hor) * (t * 3), mid + (zen - mid) * ((t - 1 / 3) * 1.5))
        g = np.clip(-EL / (np.pi / 2), 0, 1)[..., None]
        sky = np.where(up[..., None], sky, gnd + (gnd * 0.7 - gnd) * g)
        # cloud deck: ground distance to the deck point along the view ray ~ cot(elevation), capped near the horizon
        cot = 1.0 / np.tan(np.maximum(EL, 0.005))
        r = 12.0 * (1.0 - np.exp(-cot / 12.0)) * scl                           # keeps growing (no capped band = no stripes)
        px, py = r * np.cos(AZ) * 2.2, r * np.sin(AZ) * 2.2
        # far clouds are finer than a pixel: drop the fine octaves with distance (no streaks at the horizon)
        far = np.clip((r / scl - 3.0) / 4.0, 0, 1)
        n = fbm(px, py) * (1 - far) + fbm(px, py, 3) * far
        dens = np.clip((n - (1 - cov)) / soft, 0, 1)
        dens = dens * dens * (3 - 2 * dens)
        n2 = fbm(px + 0.18, py + 0.10) * (1 - far) + fbm(px + 0.18, py + 0.10, 3) * far                                         # towards the light: thicker = darker
        shade = np.clip(0.55 + 3.0 * (n - n2), 0, 1)[..., None]
        ccol = shd + (lit - shd) * shade
        fade = np.clip((EL - math.radians(2.0)) / math.radians(8.0), 0, 1); fade = fade * fade * (3 - 2 * fade)                           # clouds melt into the haze at the horizon
        alpha = (dens * fade * up)[..., None] * 0.95
        sky = sky * (1 - alpha) + ccol * alpha
        hz = (np.exp(-np.maximum(EL, 0) / math.radians(6.0)) * hs * up)[..., None]   # horizon haze band
        sky = sky * (1 - hz) + haze * hz
        sky = sky.astype(np.float32)
        lum = sky @ lum_w
        w = np.cos(el[:H // 2])[:, None] * np.ones((1, W), np.float32)
        mean = float((lum[:H // 2] * w).sum() / w.sum())
        out = oiio.ImageBuf(oiio.ImageSpec(W, H, 3, oiio.HALF))
        out.set_pixels(oiio.ROI(0, W, 0, H, 0, 1, 0, 3), np.ascontiguousarray(sky))
        out.specmod().attribute('compression', 'zip')
        fn = 'sky_%s.exr' % tod
        out.write(os.path.join(a.out, fn))
        info[tod] = {'file': fn, 'mean_luminance': round(mean, 5), 'cloud_cover': round(float((dens * up).sum() / up.sum()), 3)}
        print(tod, info[tod], flush=True)
    json.dump(info, open(os.path.join(a.out, 'skies.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()

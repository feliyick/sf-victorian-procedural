"""
make_photo_skies.py - real sky domes from CC0 Poly Haven "pure sky" HDRIs (hython: needs OpenImageIO + numpy).

    hython materials/make_photo_skies.py [--src third_party/skies/src] [--out materials/skies_photo] [--res 4096]

Per time of day: reads the 4K EXR, CLAMPS THE SUN (the scene has its own distant light as the sun; a second sun inside
the dome would double the shadows and blow out the exposure; where it was goes to skies.json as sun_u / sun_el, and
the exporter turns the dome + tilts its sun light to match), resizes, writes <out>/sky_<tod>.exr (half, zip) and
skies.json with each sky's mean luminance over the upper hemisphere (cos-weighted, after the clamp), the same number
make_skies.py writes, so the exporter keeps each dome's tuned overall strength whichever sky set is used.

Sources (CC0, polyhaven.com; no attribution required, credited anyway in third_party/skies/CREDITS.md):
"""
import argparse, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKIES = {'morning': 'kloofendal_misty_morning_puresky',       # misty: SF morning fog
         'midday': 'kloofendal_48d_partly_cloudy_puresky',
         'dusk': 'belfast_sunset_puresky',
         'night': 'kloppenheim_07_puresky'}                     # overcast night, city glow on the clouds
SUN_PCT = 99.7                                                  # clamp above this percentile of upper-sky luminance
SUN_MUL = 1.5                                                   # ... times this (keeps bright cloud edges, kills the disc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.path.join(ROOT, 'third_party', 'skies', 'src'))
    ap.add_argument('--out', default=os.path.join(HERE, 'skies_photo'))
    ap.add_argument('--res', type=int, default=4096)
    a = ap.parse_args()
    import numpy as np
    import OpenImageIO as oiio
    os.makedirs(a.out, exist_ok=True)
    info = {}
    for tod, sid in SKIES.items():
        src = os.path.join(a.src, sid + '_4k.exr')
        buf = oiio.ImageBuf(src)
        if buf.has_error: raise SystemExit(buf.geterror())
        if buf.spec().width != a.res:
            buf = oiio.ImageBufAlgo.resize(buf, roi=oiio.ROI(0, a.res, 0, a.res // 2, 0, 1, 0, 3))
        img = buf.get_pixels(oiio.FLOAT)[:, :, :3].copy()
        H, W = img.shape[:2]
        lum = img @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        upper = lum[:H // 2]
        clamp = float(np.percentile(upper, SUN_PCT)) * SUN_MUL
        peak = float(lum.max())
        # where the sun is (before the clamp): a hard sun is a tiny region far above the sky (midday: ~75000 vs ~1)
        sy, sx = np.unravel_index(int(np.argmax(lum)), lum.shape)
        has_sun = peak > 50.0 * float(np.percentile(lum[:H // 2], 99.0))
        sun_u, sun_el = (sx + 0.5) / W, 90.0 - (sy + 0.5) / H * 180.0
        scale = np.minimum(1.0, clamp / np.maximum(lum, 1e-9))[..., None]
        removed = 1.0 - float((lum * scale[..., 0])[:H // 2].sum() / upper.sum())
        img *= scale
        lum = lum * scale[..., 0]
        el = (0.5 - (np.arange(H // 2) + 0.5) / H) * np.pi                     # row -> elevation (upper half)
        w = np.cos(el)[:, None] * np.ones((1, W))
        mean = float((lum[:H // 2] * w).sum() / w.sum())
        out = oiio.ImageBuf(oiio.ImageSpec(W, H, 3, oiio.HALF))
        out.set_pixels(oiio.ROI(0, W, 0, H, 0, 1, 0, 3), img)
        out.specmod().attribute('compression', 'zip')
        fn = 'sky_%s.exr' % tod
        out.write(os.path.join(a.out, fn))
        info[tod] = {'file': fn, 'mean_luminance': round(mean, 5), 'source': sid, 'license': 'CC0 (polyhaven.com)',
                     'sun_clamp': round(clamp, 3), 'source_peak': round(peak, 1), 'energy_clamped': round(removed, 3),
                     'sun_u': round(sun_u, 4) if has_sun else None, 'sun_el': round(sun_el, 2) if has_sun else None}
        print(tod, info[tod], flush=True)
    json.dump(info, open(os.path.join(a.out, 'skies.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()

"""label_decode.py - turn label_preview.py's two flat-colour renders into label maps + COCO boxes.

    python label_decode.py render/review/labels/seed5_f5250 [--beauty render/review/clip/robot_walk.5250.png]
         [--ignore-box 0.68 0.83 1 1] [--min-area 16]

Reads <stem>_class.exr, <stem>_instance.exr, <stem>_ids.json. Writes:
  <stem>_class.png (8-bit class id, 0 background, 255 ignored), <stem>_class_vis.png (colour preview),
  <stem>_instance.png (16-bit instance id), <stem>_coco.json (bbox, area, class, prim path per object),
  <stem>_boxes.png (boxes over the beauty frame, if given), and prints a per-class summary.
A pixel counts only where both passes agree (instance's class == class pass), so edge pixels that mix two objects
are left out (255). The ignore box (fractions of the image) covers the Apprentice watermark.
Needs numpy, OpenEXR, Pillow (e.g. ~/HoudiniProjects/houdini-mcp/.venv/bin/python).
"""
import argparse, json, os
import numpy as np
import OpenEXR
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument('stem')
ap.add_argument('--beauty', default='')
ap.add_argument('--ignore-box', type=float, nargs=4, default=(0.68, 0.83, 1.0, 1.0))
ap.add_argument('--min-area', type=int, default=16)
a = ap.parse_args()


def read_rgb(path):
    with OpenEXR.File(path) as f:
        ch = f.channels()
        if 'RGB' in ch: px = ch['RGB'].pixels
        elif 'RGBA' in ch: px = ch['RGBA'].pixels[..., :3]
        else: px = np.stack([ch[c].pixels for c in ('R', 'G', 'B')], -1)
    return np.asarray(px, np.float64)


ids = json.load(open(a.stem + '_ids.json'))
classes = ids['classes']                                   # name -> id
cname = {v: k for k, v in classes.items()}
crgb = {int(k): np.array(v) for k, v in ids['class_rgb'].items()}
inst = {int(k): v for k, v in ids['instances'].items()}    # id -> [prim path, class]
C = read_rgb(a.stem + '_class.exr'); I = read_rgb(a.stem + '_instance.exr')
H, W = C.shape[:2]

# class pass: nearest palette colour, kept only if it's (almost) exact
keys = np.array(sorted(crgb)); pal = np.stack([crgb[k] for k in keys])
d = ((C[:, :, None, :] - pal[None, None]) ** 2).sum(-1)
j = d.argmin(-1); cls = keys[j]; cls[d.min(-1) > (0.6 / 255) ** 2 * 3] = 0
cls[C.sum(-1) < 1e-4] = 0
# instance pass: rgb * 255 must sit on the integer grid
q = I * 255.0; r = np.rint(q)
on_grid = (np.abs(q - r) < 0.3).all(-1)
iid = (r[..., 0] + 256 * r[..., 1] + 65536 * (r[..., 2] - 1)).astype(np.int64)
iid[~on_grid | (r[..., 2] < 1)] = 0
inst_cls = np.zeros(max(inst) + 1, np.int64)
for k, (path, c) in inst.items():
    if k < len(inst_cls): inst_cls[k] = classes[c]
iid[(iid >= len(inst_cls)) | (iid < 0)] = 0
agree = (iid > 0) & (inst_cls[iid] == cls)
bg = (cls == 0) & (iid == 0) & (C.sum(-1) < 1e-4)
out_c = np.where(agree, cls, np.where(bg, 0, 255)).astype(np.uint8)
out_i = np.where(agree, iid, 0).astype(np.uint16)
x0, y0, x1, y1 = a.ignore_box
out_c[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = 255
out_i[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = 0

Image.fromarray(out_c).save(a.stem + '_class.png')
Image.fromarray(out_i).save(a.stem + '_instance.png')
vis = np.zeros((H, W, 3), np.uint8)
for k, v in crgb.items(): vis[out_c == k] = (np.clip(v, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
vis[out_c == 255] = (255, 255, 255)
Image.fromarray(vis).save(a.stem + '_class_vis.png')

anns, per_class = [], {}
for k in np.unique(out_i):
    if k == 0: continue
    m = out_i == k; area = int(m.sum())
    if area < a.min_area: continue
    ys, xs = np.nonzero(m)
    path, c = inst[int(k)]
    anns.append({'id': len(anns) + 1, 'image_id': 1, 'category_id': classes[c], 'instance_id': int(k), 'prim_path': path,
                 'bbox': [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)],
                 'area': area, 'iscrowd': 0})
    per_class[c] = per_class.get(c, 0) + 1
coco = {'images': [{'id': 1, 'file_name': os.path.basename(a.beauty) if a.beauty else '', 'width': W, 'height': H}],
        'categories': [{'id': v, 'name': k} for k, v in sorted(classes.items(), key=lambda t: t[1])],
        'annotations': anns,
        'info': {'source': 'label_preview.py (Karma flat-colour passes)', 'ignored_label': 255}}
json.dump(coco, open(a.stem + '_coco.json', 'w'), indent=1)

if a.beauty and os.path.exists(a.beauty):
    im = Image.open(a.beauty).convert('RGB').resize((W, H)); dr = ImageDraw.Draw(im)
    for an in sorted(anns, key=lambda t: -t['area']):
        if an['area'] < 60: continue
        x, y, w, h = an['bbox']; col = tuple(int(c) for c in (np.clip(crgb[an['category_id']], 0, 1) ** (1 / 2.2) * 255))
        dr.rectangle([x, y, x + w - 1, y + h - 1], outline=col, width=1)
        if an['area'] > 400: dr.text((x + 2, y + 1), cname[an['category_id']], fill=col)
    im.save(a.stem + '_boxes.png')

labelled = float((out_c != 255).mean()); edges = float(((out_c == 255)).mean())
print('%dx%d  labelled or background %.1f%%  ignored %.1f%%  objects %d' % (W, H, 100 * labelled, 100 * edges, len(anns)))
print(sorted(per_class.items(), key=lambda t: -t[1]))

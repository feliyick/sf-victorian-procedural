"""
library_cam_mounts.py - finds a clear security-camera mount on every house variant in the library (hython; re-runnable):

    hython library_cam_mounts.py [--lib library/houses]

Run after build_house_library.py. For each variant it tries candidate mount points (house-local: x along the facade,
y up, z out of the facade) for the door, garage and corner cameras, and keeps the first one that is
  * clear: no surface within 0.2 m, and
  * unobstructed: rays out of the facade (straight, +-35 deg sideways; the corner camera only outward; 15-50 deg down) travel 1 m without a hit.
Writes the result into library_points.bgeo.sc and library.json as v@cam_door / v@cam_garage / v@cam_corner (local mount)
and i@cam_ok (bitmask, 1 door, 2 garage, 4 corner: which ones found a clear spot). house_points.vfl uses them.
"""
import argparse, json, math, os
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--lib', default=os.path.join(HERE, 'library', 'houses'))
a = ap.parse_args()
import hou

pts_path = os.path.join(a.lib, 'library_points.bgeo.sc')
rows = json.load(open(os.path.join(a.lib, 'library.json')))
pts = hou.Geometry(); pts.loadFromFile(pts_path)
for nm in ('cam_door', 'cam_garage', 'cam_corner'):
    if not pts.findPointAttrib(nm): pts.addAttrib(hou.attribType.Point, nm, (0.0, 0.0, 0.0))
if not pts.findPointAttrib('cam_ok'): pts.addAttrib(hou.attribType.Point, 'cam_ok', 0)

def rays(yaw_side, yaws=(0.0, 35.0, -35.0)):
    out = []
    for yaw in [v * yaw_side for v in yaws]:
        for pit in (15.0, 35.0, 50.0):
            y, p = math.radians(yaw), math.radians(pit)
            out.append(hou.Vector3(math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p)))
    return out

def clear(g, P, dirs, reach=1.0):
    if g.nearestPrim(P)[1] < 0.2: return False
    pos, nrm, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
    for d in dirs:
        # hou.Geometry.intersect treats the direction as an infinite ray, so compare the hit distance ourselves
        if g.intersect(P, d, pos, nrm, uvw) >= 0 and (pos - P).length() < reach: return False
    return True

stats = {'door': 0, 'garage': 0, 'corner': 0}
for pt, row in zip(pts.points(), rows):
    g = hou.Geometry(); g.loadFromFile(os.path.join(a.lib, os.path.basename(row['file'])))
    W = row['W']
    dx0, dx1, dy0, dy1 = row['door_x0'], row['door_x1'], row['door_y0'], row['door_y1']
    dc = (dx0 + dx1) * 0.5
    side = -1 if dc < W * 0.5 else 1
    ok = 0
    # door: under the porch ceiling in front of the door first (centre, then either jamb), lower and further out after
    door = None
    for z in (0.45, 0.7, 0.3, 1.0):
        for h in (2.3, 2.1, 2.5, 1.9):
            for x in (dc, dc - side * 0.35, dc + side * 0.35):
                P = hou.Vector3(x, dy0 + min(h, max(dy1 - dy0 + 0.2, 1.9)), z)
                if clear(g, P, rays(-side, (0.0, 15.0, -15.0))): door = P; break      # recessed entries: alcove walls at the sides are fine
            if door: break
        if door: break
    if door: ok |= 1; stats['door'] += 1
    else: door = hou.Vector3(dc, dy0 + 2.2, 0.6)
    # garage: over its door, clear of the hood
    gx0, gx1, gtop = row.get('garage_x0', 0), row.get('garage_x1', 0), row.get('garage_top', 0)
    gc = (gx0 + gx1) * 0.5 if gx1 > gx0 else W * 0.5
    base = gtop + 0.35 if gx1 > gx0 else 2.8
    garage = None
    for z in (0.8, 0.5, 1.1):
        for dh in (0.0, 0.3, -0.2, 0.6):
            P = hou.Vector3(gc, min(max(base + dh, 2.2), 3.4), z)
            if clear(g, P, rays(1)): garage = P; break
        if garage: break
    if garage: ok |= 2; stats['garage'] += 1
    else: garage = hou.Vector3(gc, 2.8, 0.8)
    # corner: the facade corner on the door's side, below the bays
    corner = None
    for z in (0.25, 0.5, 0.8):
        for h in (3.0, 2.6, 3.4):
            for inset in (0.2, 0.5, 0.9):
                P = hou.Vector3(inset if side < 0 else W - inset, h, z)
                if clear(g, P, rays(side, (0.0, 35.0, 60.0)), 1.5): corner = P; break
            if corner: break
        if corner: break
    if corner: ok |= 4; stats['corner'] += 1
    else: corner = hou.Vector3(0.2 if side < 0 else W - 0.2, 3.0, 0.25)
    for nm, v in (('cam_door', door), ('cam_garage', garage), ('cam_corner', corner)):
        pt.setAttribValue(nm, tuple(v)); row[nm] = [round(c, 3) for c in v]
    pt.setAttribValue('cam_ok', ok); row['cam_ok'] = ok

pts.saveToFile(pts_path)
json.dump(rows, open(os.path.join(a.lib, 'library.json'), 'w'), indent=1)
print(json.dumps({'variants': len(rows), 'clear_mounts': stats}))

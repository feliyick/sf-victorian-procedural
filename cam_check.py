# cam_check (Python SOP, input 0: house_points): makes sure every security camera can actually see.
# house_points mounts each camera on a spot that is clear of ITS OWN house (library_cam_mounts.py) and aims it at a target
# on the sidewalk (v@cam_target). Row houses stand wall to wall, so a neighbour's bay or stair can still fill the view.
# For each camera: cast a fan of rays (5 across the frame x 3 up/down) through every house within 30 m; if less than
# 70% of the fan sees 4 m, try alternatives, keep the best:
#   corner camera: the other facade corner (target mirrored), then further out from the facade, then aimed across the street,
#                  then slid 1.5-3 m in along the facade (deep front garden beside a neighbour built forward);
#   door / garage: further out and a little lower.
# Writes f@cam_clear_m (distance 70% of the fan sees) and i@cam_blocked (1 = no alternative reached 4 m; 2.5 m for door cameras).
import hou, math
node = hou.pwd()
geo = node.geometry()
lib = hou.text.expandString('$HIP/library/houses/')
UP = hou.Vector3(0, 1, 0)
houses, cache = {}, {}
hg = geo.findPointGroup('house_pts')
for pt in (hg.points() if hg else []):
    f = pt.attribValue('file')
    if f not in cache:
        g = hou.Geometry(); g.loadFromFile(lib + f); cache[f] = g.freeze()
    R = hou.Quaternion(pt.attribValue('orient')).extractRotationMatrix3()
    houses[pt.attribValue('lot_id')] = (pt.position(), R, R.transposed(), cache[f], pt.attribValue('W'))
for nm, d in (('cam_clear_m', 0.0), ('cam_blocked', 0)):
    if not geo.findPointAttrib(nm): geo.addAttrib(hou.attribType.Point, nm, d)

def aim(P, T):
    d = (T - P).normalized()
    pitch = max(min(math.asin(max(-1.0, min(1.0, d[1]))), math.radians(-10)), math.radians(-55))
    h = hou.Vector3(d[0], 0, d[2]).normalized()
    return h * math.cos(pitch) + UP * math.sin(pitch)

def free(P, d, near):
    best = 40.0
    pos, nrm, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
    for (HP, R, Ri, g, W) in near:
        lp, ld = (P - HP) * Ri, d * Ri
        if g.intersect(lp, ld, pos, nrm, uvw) >= 0:
            best = min(best, (pos - lp).length())
    return best

def score(P, fwd, near):
    side = UP.cross(-fwd).normalized()
    out = []
    for yaw in (0, 20, -20, 40, -40):                    # across the whole 90-110 deg frame
        for pit in (0, 12, -12):
            y, p = math.radians(yaw), math.radians(pit)
            d = (fwd * math.cos(y) + side * math.sin(y)).normalized()
            d = (d * math.cos(p) + UP * math.sin(p)).normalized()
            out.append(free(P, d, near))
    out.sort()
    return out[int(len(out) * 0.3)]                     # 70% of the frame sees at least this far

cg = geo.findPointGroup('sec_cams')
moved = blocked = 0
for c in (cg.points() if cg else []):
    lot = c.attribValue('lot_id')
    if lot not in houses: continue
    HP, R, Ri, g, W = houses[lot]
    near = [h for h in houses.values() if (h[0] - HP).length() < 30.0]
    P0, T0 = c.position(), hou.Vector3(c.attribValue('cam_target'))
    lp0, lt0 = (P0 - HP) * Ri, (T0 - HP) * Ri               # house-local mount and target
    cands = [(lp0, lt0)]
    if c.attribValue('cam_name') == 'cam_corner':
        mirror = lambda v: hou.Vector3(W - v[0], v[1], v[2])
        cands += [(mirror(lp0), mirror(lt0))]
        cands += [(hou.Vector3(v[0], v[1], v[2] + dz), t) for (v, t) in list(cands) for dz in (0.6, 1.2)]
        # last resort (a neighbour stands further forward): look across the street, from either corner
        across = lambda t: hou.Vector3(t[0] + (W * 0.5 - t[0]) * 0.6, t[1], t[2] + 8.0)
        cands += [(v, across(t)) for (v, t) in list(cands[:2])]
        cands += [(hou.Vector3(v[0], v[1], v[2] + 0.8), across(t)) for (v, t) in list(cands[:2])]
        # deep front garden next to a neighbour built forward: slide in along the facade so the view clears its side wall
        for (v, t) in list(cands[:2]):
            inward = 1.0 if v[0] < W * 0.5 else -1.0
            for dx in (1.5, 3.0):
                for dz in (0.3, 1.0):
                    m = hou.Vector3(v[0] + inward * dx, v[1], v[2] + dz)
                    if g.nearestPrim(m)[1] > 0.2:            # still clear of the house itself
                        cands += [(m, t), (m, across(t))]
    else:
        cands += [(hou.Vector3(lp0[0], lp0[1] - dy, lp0[2] + dz), lt0) for dz in (0.3, 0.6) for dy in (0.0, 0.3)]
    need = 2.5 if c.attribValue('cam_name') == 'cam_door' else 4.0    # door cameras look down their own stoop (newels in frame)
    best = None
    for i, (lp, lt) in enumerate(cands):
        P, T = HP + lp * R, HP + lt * R
        fwd = aim(P, T)
        s = score(P, fwd, near)
        if best is None or s > best[0] + 0.01: best = (s, P, fwd, i)
        if s >= need: break
    s, P, fwd, i = best
    if i: moved += 1
    if s < need: blocked += 1
    zc = -fwd; xc = UP.cross(zc).normalized(); yc = zc.cross(xc)
    M = hou.Matrix3(((xc[0], xc[1], xc[2]), (yc[0], yc[1], yc[2]), (zc[0], zc[1], zc[2])))
    q = hou.Quaternion(M)
    c.setPosition(P); c.setAttribValue('orient', (q[0], q[1], q[2], q[3]))
    c.setAttribValue('cam_clear_m', s); c.setAttribValue('cam_blocked', int(s < need))
msg = 'security cameras: %d moved to a clearer spot, %d still blocked' % (moved, blocked)
if node.comment() != msg:                       # no undo steps from a cook
    with hou.undos.disabler(): node.setComment(msg)

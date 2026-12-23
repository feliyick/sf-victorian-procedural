"""
library_front_profile.py - how far each library house reaches toward the street at ground level (hython; re-runnable).

For every design in library/houses/library.json: every 0.25 m along the facade (house-local x 0..W), the front-most z
of anything that starts below 1.4 m (stoop, ground-floor bay, porch, base trim). The facade is z = 0. Written to
library.json ("front_prof", "prof_dx") and to library_points.bgeo.sc (float array point attribute front_prof), so
street_dress can set planters against the wall without putting them inside a bay or a stoop.

    hython library_front_profile.py            (build_house_library.py runs it at the end)
"""
import os, json, hou
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'library', 'houses')
DX = 0.25
Y_MAX = 1.4

def profile(path, W):
    geo = hou.node('/obj').node('fp_geo') or hou.node('/obj').createNode('geo', 'fp_geo')
    fl = geo.node('f') or geo.createNode('file', 'f')
    fl.parm('file').set(path)
    pw = geo.node('w') or geo.createNode('attribwrangle', 'w')
    pw.setInput(0, fl); pw.parm('class').set(1)
    pw.parm('snippet').set('vector mn = {1e9, 1e9, 1e9}, mx = {-1e9, -1e9, -1e9};\n'
                           'foreach (int p; primpoints(0, @primnum)) { vector P = point(0, "P", p); mn = min(mn, P); mx = max(mx, P); }\n'
                           'f@x0 = mn.x; f@x1 = mx.x; f@y0 = mn.y; f@z1 = mx.z;')
    g = pw.geometry()
    x0, x1, y0, z1 = (np.array(g.primFloatAttribValues(n)) for n in ('x0', 'x1', 'y0', 'z1'))
    nb = max(1, int(np.ceil(W / DX)))
    prof = np.zeros(nb)
    keep = (y0 < Y_MAX) & (z1 > 0.0)
    for a, b, z in zip(x0[keep], x1[keep], z1[keep]):
        i0, i1 = max(0, int(np.floor(a / DX))), min(nb - 1, int(np.floor(b / DX)))
        if i1 >= i0: prof[i0:i1 + 1] = np.maximum(prof[i0:i1 + 1], z)
    return prof

rows = json.load(open(os.path.join(LIB, 'library.json')))
for r in rows:
    pr = profile(os.path.join(LIB, r['file']), r['W'])
    if r.get('file_ns') and os.path.exists(os.path.join(LIB, r['file_ns'])):
        pr = np.maximum(pr, profile(os.path.join(LIB, r['file_ns']), r['W']))
    r['front_prof'] = [round(float(v), 3) for v in pr]; r['prof_dx'] = DX
json.dump(rows, open(os.path.join(LIB, 'library.json'), 'w'), indent=1)

pts = hou.Geometry(); pts.loadFromFile(os.path.join(LIB, 'library_points.bgeo.sc'))
if not pts.findPointAttrib('front_prof'):
    pts.addArrayAttrib(hou.attribType.Point, 'front_prof', hou.attribData.Float, 1)
for pt in pts.points():
    pt.setAttribValue('front_prof', rows[pt.attribValue('proto')]['front_prof'])
pts.saveToFile(os.path.join(LIB, 'library_points.bgeo.sc'))
clear = [float(np.mean(np.array(r['front_prof']) < 0.3)) for r in rows]
print(json.dumps({'designs': len(rows), 'mean_wall_clear': round(float(np.mean(clear)), 3)}))

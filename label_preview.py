"""label_preview.py - free, local preview of synthetic-data labels for one exported seed (Karma, no GPU).

What Isaac Replicator does on the GPU, done roughly in Karma: every object is drawn flat and unlit in a colour that
encodes its label, then the colours are decoded back into a class map, an instance map and COCO boxes.
Reads the same per-prim labels Replicator reads (`semantics:labels:class`); the export is never changed.

    hython label_preview.py --seed 5 --entry scene_traffic.usda --cam /World/content/cam_robot --frame 5250 \
        --res 640 360 --out-dir render/review/labels
    then (numpy + OpenEXR + Pillow, e.g. houdini-mcp's venv):
    python label_decode.py render/review/labels/seed5_f5250 [--beauty render/review/clip/robot_walk.5250.png]

Writes <out-dir>/seed<S>_f<F>_class.exr, _instance.exr and _ids.json (id -> class / prim path).
Limits: one colour per prim, so all copies in a PointInstancer (trees, lamps, distant houses) share one instance id
per prototype (Replicator separates them); 1 sample per pixel, so thin wires may break up.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, default=5)
ap.add_argument('--entry', default='scene.usd')
ap.add_argument('--cam', default='/World/content/cam_robot')
ap.add_argument('--frame', type=float, default=1)
ap.add_argument('--res', type=int, nargs=2, default=(640, 360))
ap.add_argument('--out-dir', default=os.path.join(HERE, 'render', 'review', 'labels'))
a = ap.parse_args()
import hou

scene = os.path.join(HERE, 'isaac_export', 'sf_seed%d' % a.seed, a.entry)
out_dir = os.path.abspath(a.out_dir); os.makedirs(out_dir, exist_ok=True)
stem = os.path.join(out_dir, 'seed%d_f%d' % (a.seed, int(a.frame)))
ids_path = stem + '_ids.json'
hou.setFps(60)
st = hou.node('/stage')
sub = st.createNode('sublayer'); sub.parm('filepath1').set(scene)
lab = st.createNode('pythonscript'); lab.setInput(0, sub)
lab.parm('python').set(r'''
import json, colorsys
from pxr import Usd, UsdGeom, UsdShade, UsdLux, Sdf, Vt, Gf
stage = hou.pwd().editableStage()
MODE = hou.pwd().parent().node('mode_ctl').parm('mode').eval() if hou.pwd().parent().node('mode_ctl') else 'class'
for p in stage.Traverse():
    if p.IsInstanceable(): p.SetInstanceable(False)
for p in list(stage.Traverse()):
    if not p.IsValid(): continue
    if p.HasAPI(UsdLux.LightAPI): p.SetActive(False)                       # flat colours only: no lights, no sky
    elif p.GetPath().pathString.startswith('/World/content/robot_routes'): p.SetActive(False)
def label_of(p):
    q = p
    while q and not q.IsPseudoRoot():
        at = q.GetAttribute('semantics:labels:class')
        v = at.Get() if at else None
        if v: return str(v[0]), q
        q = q.GetParent()
    return None, None
classes, inst, cls_rgb = {}, {}, {}
def hsv(i):                                       # well-separated class colours
    h = (i * 0.61803398875) % 1.0; s = 0.55 + 0.45 * ((i * 7) % 3) / 2.0; v = 0.6 + 0.4 * ((i * 5) % 2)
    return colorsys.hsv_to_rgb(h, s, v)
n = 0
for p in stage.Traverse():
    if not p.IsA(UsdGeom.Gprim): continue
    c, owner = label_of(p)
    if c is None: continue
    if c not in classes: classes[c] = len(classes) + 1
    key = owner.GetPath().pathString
    if key not in inst: inst[key] = (len(inst) + 1, c)
    k = classes[c]; i = inst[key][0]
    rgb = hsv(k) if MODE == 'class' else ((i % 256) / 255.0, ((i // 256) % 256) / 255.0, ((i // 65536) % 256 + 1) / 255.0)
    pv = UsdGeom.PrimvarsAPI(p).CreatePrimvar('displayColor', Sdf.ValueTypeNames.Color3fArray, UsdGeom.Tokens.constant)
    pv.Set(Vt.Vec3fArray([Gf.Vec3f(*rgb)])); pv.BlockIndices(); n += 1
    cls_rgb[k] = hsv(k)
m = UsdShade.Material.Define(stage, '/label_mtl/m')
sh = UsdShade.Shader.Define(stage, '/label_mtl/m/s'); sh.CreateIdAttr('UsdPreviewSurface')
rd = UsdShade.Shader.Define(stage, '/label_mtl/m/pv'); rd.CreateIdAttr('UsdPrimvarReader_float3')
rd.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('displayColor')
sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0, 0, 0))
sh.CreateInput('useSpecularWorkflow', Sdf.ValueTypeNames.Int).Set(1)
sh.CreateInput('specularColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0, 0, 0))
sh.CreateInput('emissiveColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(rd.ConnectableAPI(), 'result')
m.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')
UsdShade.MaterialBindingAPI.Apply(stage.GetPrimAtPath('/World')).Bind(m, UsdShade.Tokens.strongerThanDescendants)
json.dump({'mode_note': 'class id = index in classes; instance id i encoded as rgb (i%256, i//256%256, i//65536+1)/255',
           'classes': classes, 'class_rgb': {str(k): v for k, v in cls_rgb.items()},
           'instances': {str(v[0]): [k, v[1]] for k, v in inst.items()}}, open(@IDS@, 'w'), indent=0)
print('labels:', MODE, n, 'gprims,', len(classes), 'classes,', len(inst), 'labelled objects')
'''.replace('@IDS@', repr(ids_path)))
ctl = st.createNode('null', 'mode_ctl')
ctl.addSpareParmTuple(hou.StringParmTemplate('mode', 'mode', 1, default_value=('class',)))
kr = st.createNode('karma'); kr.setInput(0, lab); kr.parm('camera').set(a.cam)
kr.parm('resolutionx').set(a.res[0]); kr.parm('resolutiony').set(a.res[1])
for pn, v in (('samplesperpixel', 1), ('pathtracedsamples', 1), ('varianceaa_maxsamples', 1), ('varianceaa_minsamples', 1),
              ('pixelfilter', 'box'), ('pixelfiltersize', 1.0), ('xformsamples', 1), ('geosamples', 1),
              ('denoiser', 'off'), ('diffuselimit', 0), ('reflectionlimit', 0), ('refractionlimit', 0),
              ('screendoorlimit', 0)):
    p = kr.parm(pn)
    if p is not None: p.set(v)
hou.setFrame(a.frame)
rop = kr.node('rop')
for mode in ('class', 'instance'):
    ctl.parm("mode").set(mode)
    try: lab.cook(force=True)
    except hou.OperationFailed: sys.exit("label LOP failed: %s" % (lab.errors(),))
    out = '%s_%s.exr' % (stem, mode)
    kr.parm('picture').set(out)
    (rop.render(frame_range=(a.frame, a.frame), verbose=False) if rop else kr.parm('execute').pressButton())
    print(out, os.path.exists(out))

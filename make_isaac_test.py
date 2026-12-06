"""
make_isaac_test.py - a self-contained Isaac Sim test package for one house + its MaterialX materials (hython):

    hython make_isaac_test.py [--house usd_publish/street/houses/house_0.usd] [--out isaac_test/house_mtlx]

Writes, all paths relative inside --out:
    house.usd             the house asset (geometry + labels), copied from the publish
    house_materials.mtlx  the MaterialX library the scene uses
    house_mtlx_ref.usd    ENTRY A: /World (Z-up, metersPerUnit 1, 60 fps) references house.usd and the .mtlx file
                          (needs Isaac's usdMtlx file-format plugin)
    house_mtlx_flat.usd   ENTRY B: the same stage flattened, materials as plain UsdShade MaterialX nodes in the file
    Both have a camera /World/cam_front (in front of the facade, eye height 1.6 m + a little), a sun and a dome light.
The house content is Y-up, so /World/content is rotated +90 deg about X (Y -> Z); the stage is Z-up.
"""
import argparse, os, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--house', default=os.path.join(HERE, 'usd_publish', 'street', 'houses', 'house_0.usd'))
ap.add_argument('--looks', default=os.path.join(HERE, 'usd_publish', 'street', 'looks.usd'))
ap.add_argument('--mtlx', default=os.path.join(HERE, 'materials', 'house_materials_v16.mtlx'))
ap.add_argument('--out', default=os.path.join(HERE, 'isaac_test', 'house_mtlx'))
a = ap.parse_args()
from pxr import Usd, UsdGeom, UsdShade, UsdLux, Sdf, Gf

os.makedirs(a.out, exist_ok=True)
shutil.copy(a.house, os.path.join(a.out, 'house.usd'))
shutil.copy(a.mtlx, os.path.join(a.out, 'house_materials.mtlx'))
hstage = Usd.Stage.Open(os.path.join(a.out, 'house.usd'))
hroot = hstage.GetDefaultPrim()                       # /house_0
hname = hroot.GetName()
bb = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render']).ComputeWorldBound(hroot).ComputeAlignedRange()
mn, mx = bb.GetMin(), bb.GetMax()

# bindings for this house from the looks layer: /World/houses/<hname>/... -> material name
looks = Sdf.Layer.FindOrOpen(a.looks)
binds = {}
def visit(path):
    if path.IsPrimPath() and str(path).startswith('/World/houses/%s/' % hname):
        spec = looks.GetPrimAtPath(path)
        rel = spec.relationships.get('material:binding') if spec else None
        if rel and rel.targetPathList.explicitItems:
            binds[str(path)[len('/World/houses/%s' % hname):]] = rel.targetPathList.explicitItems[0].name
looks.Traverse(Sdf.Path('/World/houses/%s' % hname), visit)

def build(path):
    st = Usd.Stage.CreateNew(path)
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(st, 1.0)
    st.SetTimeCodesPerSecond(60); st.SetStartTimeCode(0); st.SetEndTimeCode(60)
    world = UsdGeom.Xform.Define(st, '/World'); st.SetDefaultPrim(world.GetPrim())
    content = UsdGeom.Xform.Define(st, '/World/content')
    content.AddRotateXOp().Set(90.0)                  # Y-up content -> Z-up stage
    house = st.DefinePrim('/World/content/house')
    house.GetReferences().AddReference('./house.usd')
    looksp = st.DefinePrim('/World/Looks')
    looksp.GetReferences().AddReference('./house_materials.mtlx', '/MaterialX')
    n = 0
    for rel_path, mat in binds.items():
        p = st.OverridePrim('/World/content/house' + rel_path)
        UsdShade.MaterialBindingAPI.Apply(p)
        p.CreateRelationship('material:binding').SetTargets([Sdf.Path('/World/Looks/Materials/' + mat)])
        n += 1
    # camera in content space (Y-up), so it rotates with the house: in front of the facade, a little above eye height
    cam = UsdGeom.Camera.Define(st, '/World/content/cam_front')
    cx = (mn[0] + mx[0]) * 0.5
    cam.AddTranslateOp().Set(Gf.Vec3d(cx, 3.2, mx[2] + 14.0))
    cam.AddRotateXOp().Set(-6.0)
    cam.CreateFocalLengthAttr(24.0); cam.CreateHorizontalApertureAttr(36.0); cam.CreateVerticalApertureAttr(20.25)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.1, 10000))
    sun = UsdLux.DistantLight.Define(st, '/World/sun'); sun.CreateIntensityAttr(3000); sun.CreateAngleAttr(0.53)
    UsdGeom.XformCommonAPI(sun.GetPrim()).SetRotate(Gf.Vec3f(55, 0, 35))
    dome = UsdLux.DomeLight.Define(st, '/World/dome'); dome.CreateIntensityAttr(800)
    st.GetRootLayer().Save()
    return st, n

stA, n = build(os.path.join(a.out, 'house_mtlx_ref.usd'))
flat = stA.Flatten()
flat.Export(os.path.join(a.out, 'house_mtlx_flat.usd'))
sB = Usd.Stage.Open(os.path.join(a.out, 'house_mtlx_flat.usd'))
shaders = sum(1 for p in sB.Traverse() if p.IsA(UsdShade.Shader))
mats = sum(1 for p in sB.Traverse() if p.IsA(UsdShade.Material))
print('house %s  bbox %s..%s  bindings %d  flat: %d materials, %d shaders' % (hname, list(mn), list(mx), n, mats, shaders))
print('files:', sorted(os.listdir(a.out)))

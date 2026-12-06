"""
make_isaac_mdl_test.py - Isaac test: a house asset carrying its own MDL materials, placed as native instances (hython):

    hython make_isaac_mdl_test.py [--house usd_publish/street/houses/house_0.usd] [--copies 6] [--out isaac_test/house_mdl]

Writes (all paths relative inside --out):
    mdl/                 the generated MDL modules (materials/build_mdl.py) + MaterialX's MDL support library
    house_asset.usd      root /house: the house geometry + labels + /house/Looks/<mat> (one MDL shader prim each),
                         every material subset bound INSIDE the asset, so the asset can be instanced
    scene.usd            ENTRY. Z-up, metersPerUnit 1, 60 fps: <copies> instanceable references of house_asset.usd in a
                         row on a ground plane, sun + dome, camera /World/cam_row framing the row.
"""
import argparse, json, os, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--house', default=os.path.join(HERE, 'usd_publish', 'street', 'houses', 'house_0.usd'))
ap.add_argument('--looks', default=os.path.join(HERE, 'usd_publish', 'street', 'looks.usd'))
ap.add_argument('--mdl', default=os.path.join(HERE, 'materials', 'mdl'))
ap.add_argument('--copies', type=int, default=6)
ap.add_argument('--out', default=os.path.join(HERE, 'isaac_test', 'house_mdl'))
a = ap.parse_args()
from pxr import Usd, UsdGeom, UsdShade, UsdLux, Sdf, Gf, Kind

if os.path.isdir(a.out): shutil.rmtree(a.out)
shutil.copytree(a.mdl, os.path.join(a.out, 'mdl'))
index = json.load(open(os.path.join(a.mdl, 'materials.json')))

# ---------- the asset: geometry + labels + its own MDL looks ----------
src = Sdf.Layer.FindOrOpen(a.house)
hname = src.defaultPrim
asset_path = os.path.join(a.out, 'house_asset.usd')
lay = Sdf.Layer.CreateNew(asset_path)
lay.pseudoRoot.SetInfo('metersPerUnit', 1.0); lay.pseudoRoot.SetInfo('upAxis', 'Y')
Sdf.CopySpec(src, '/' + hname, lay, '/house')
lay.defaultPrim = 'house'
lay.Save()
st = Usd.Stage.Open(lay)
looks = Sdf.Layer.FindOrOpen(a.looks)
binds = {}
def visit(path):
    if path.IsPrimPath() and str(path).startswith('/World/houses/%s/' % hname):
        spec = looks.GetPrimAtPath(path)
        rel = spec.relationships.get('material:binding') if spec else None
        if rel and rel.targetPathList.explicitItems:
            binds['/house' + str(path)[len('/World/houses/%s' % hname):]] = rel.targetPathList.explicitItems[0].name
looks.Traverse(Sdf.Path('/World/houses/%s' % hname), visit)
UsdGeom.Scope.Define(st, '/house/Looks')
made = set()
for prim_path, mat in binds.items():
    if mat not in made:
        m = UsdShade.Material.Define(st, '/house/Looks/' + mat)
        sh = UsdShade.Shader.Define(st, '/house/Looks/%s/Shader' % mat)
        sh.SetSourceAsset(Sdf.AssetPath('./mdl/' + index[mat]['module']), 'mdl')
        sh.SetSourceAssetSubIdentifier(index[mat]['subIdentifier'], 'mdl')
        out = sh.CreateOutput('out', Sdf.ValueTypeNames.Token)
        for o in ('surface', 'displacement', 'volume'):
            getattr(m, 'Create%sOutput' % o.capitalize())('mdl').ConnectToSource(out)
        made.add(mat)
    p = st.GetPrimAtPath(prim_path)
    if p:
        UsdShade.MaterialBindingAPI.Apply(p).Bind(UsdShade.Material(st.GetPrimAtPath('/house/Looks/' + mat)))
Usd.ModelAPI(st.GetPrimAtPath('/house')).SetKind(Kind.Tokens.component)
st.GetRootLayer().Save()
bb = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render']).ComputeWorldBound(st.GetPrimAtPath('/house')).ComputeAlignedRange()
W = bb.GetMax()[0] - bb.GetMin()[0]

# ---------- the scene: instanced copies on a ground plane ----------
sc = Usd.Stage.CreateNew(os.path.join(a.out, 'scene.usd'))
UsdGeom.SetStageUpAxis(sc, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(sc, 1.0)
sc.SetTimeCodesPerSecond(60); sc.SetStartTimeCode(0); sc.SetEndTimeCode(60)
world = UsdGeom.Xform.Define(sc, '/World'); sc.SetDefaultPrim(world.GetPrim())
content = UsdGeom.Xform.Define(sc, '/World/content'); content.AddRotateXOp().Set(90.0)   # Y-up assets -> Z-up stage
for i in range(a.copies):
    h = UsdGeom.Xform.Define(sc, '/World/content/house_%02d' % i)
    h.AddTranslateOp().Set(Gf.Vec3d(i * (W + 0.15), 0, 0))
    h.GetPrim().GetReferences().AddReference('./house_asset.usd')
    h.GetPrim().SetInstanceable(True)
# ground (Z-up, directly under /World): 200 m square, sidewalk material from the same MDL set
g = UsdGeom.Mesh.Define(sc, '/World/ground')
g.CreatePointsAttr([(-100, -100, 0), (100, -100, 0), (100, 100, 0), (-100, 100, 0)])
g.CreateFaceVertexCountsAttr([4]); g.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
gm = UsdShade.Material.Define(sc, '/World/Looks/ground')
gs = UsdShade.Shader.Define(sc, '/World/Looks/ground/Shader')
gs.SetSourceAsset(Sdf.AssetPath('./mdl/' + index['sidewalk']['module']), 'mdl')
gs.SetSourceAssetSubIdentifier(index['sidewalk']['subIdentifier'], 'mdl')
go = gs.CreateOutput('out', Sdf.ValueTypeNames.Token)
gm.CreateSurfaceOutput('mdl').ConnectToSource(go)
UsdShade.MaterialBindingAPI.Apply(g.GetPrim()).Bind(gm)
# camera (Z-up world space): in front of the row, looking along +Y at it, slightly up
row_mid = (a.copies * (W + 0.15)) * 0.5
cam = UsdGeom.Camera.Define(sc, '/World/cam_row')
UsdGeom.XformCommonAPI(cam.GetPrim()).SetTranslate(Gf.Vec3d(row_mid, -38.0, 7.0))
UsdGeom.XformCommonAPI(cam.GetPrim()).SetRotate(Gf.Vec3f(86.0, 0, 0))   # camera looks down -Z; +86 deg about X -> looks along +Y, tipped down 4 deg
cam.CreateFocalLengthAttr(20.0); cam.CreateHorizontalApertureAttr(36.0); cam.CreateVerticalApertureAttr(20.25)
cam.CreateClippingRangeAttr(Gf.Vec2f(0.1, 10000))
sun = UsdLux.DistantLight.Define(sc, '/World/sun'); sun.CreateIntensityAttr(3000); sun.CreateAngleAttr(0.53)
UsdGeom.XformCommonAPI(sun.GetPrim()).SetRotate(Gf.Vec3f(50, 0, 30))
UsdLux.DomeLight.Define(sc, '/World/dome').CreateIntensityAttr(800)
sc.GetRootLayer().Save()

chk = Usd.Stage.Open(os.path.join(a.out, 'scene.usd'))
print('asset: %d materials (MDL), %d bindings, W %.2f m | scene: %d instances, %d prototypes'
      % (len(made), len(binds), W, sum(1 for p in chk.Traverse() if p.IsInstance()), len(chk.GetPrototypes())))

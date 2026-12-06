"""
make_isaac_label_test.py - does Isaac Replicator read semantic labels through USD instancing? (hython / any pxr)

    hython make_isaac_label_test.py [--export isaac_export]   -> <export>/tests/label_instancing/scene.usd

Three copies of one exported house asset in a row, Z-up, one camera, midday light:
  A  instanceable reference      (class labels on meshes INSIDE the prototype, as the export does now)
  B  plain (non-instanced) reference (same labels, not instanced)
  C  instanceable reference + a class label "house" on the instance root itself
One semantic_segmentation frame (semanticTypes ["class"]) shows which copies get labels.
"""
import argparse, os
from pxr import Usd, UsdGeom, UsdLux, Sdf, Gf
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('--export', default=os.path.join(HERE, 'isaac_export')); a = ap.parse_args()
houses = sorted(f for f in os.listdir(os.path.join(a.export, 'houses')) if f.endswith('.usd'))
asset = houses[0]
out = os.path.join(a.export, 'tests', 'label_instancing'); os.makedirs(out, exist_ok=True)
st = Usd.Stage.CreateNew(os.path.join(out, 'scene.usd'))
UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(st, 1.0); st.SetTimeCodesPerSecond(60)
w = UsdGeom.Xform.Define(st, '/World'); st.SetDefaultPrim(w.GetPrim())
c = UsdGeom.Xform.Define(st, '/World/content'); c.AddRotateXOp().Set(90.0)
for i, (name, inst, root_label) in enumerate((('A_instanced', True, False), ('B_plain', False, False), ('C_instanced_root_label', True, True))):
    x = UsdGeom.Xform.Define(st, '/World/content/' + name)
    x.AddTranslateOp().Set(Gf.Vec3d(i * 14.0, 0, 0))
    x.GetPrim().GetReferences().AddReference('../../houses/' + asset)
    x.GetPrim().SetInstanceable(inst)
    if root_label:
        p = x.GetPrim()
        p.AddAppliedSchema('SemanticsLabelsAPI:class'); p.CreateAttribute('semantics:labels:class', Sdf.ValueTypeNames.TokenArray).Set(['house'])
        p.AddAppliedSchema('SemanticsAPI:Semantics')
        p.CreateAttribute('semantic:Semantics:params:semanticType', Sdf.ValueTypeNames.String).Set('class')
        p.CreateAttribute('semantic:Semantics:params:semanticData', Sdf.ValueTypeNames.String).Set('house')
g = UsdGeom.Mesh.Define(st, '/World/ground')
g.CreatePointsAttr([(-100, -100, 0), (100, -100, 0), (100, 100, 0), (-100, 100, 0)]); g.CreateFaceVertexCountsAttr([4]); g.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
cam = UsdGeom.Camera.Define(st, '/World/cam')
UsdGeom.XformCommonAPI(cam.GetPrim()).SetTranslate(Gf.Vec3d(19.0, -34.0, 6.0))
UsdGeom.XformCommonAPI(cam.GetPrim()).SetRotate(Gf.Vec3f(84.0, 0, 0))
cam.CreateFocalLengthAttr(18.0); cam.CreateHorizontalApertureAttr(36.0); cam.CreateVerticalApertureAttr(20.25)
sun = UsdLux.DistantLight.Define(st, '/World/sun'); sun.CreateIntensityAttr(4000); UsdGeom.XformCommonAPI(sun.GetPrim()).SetRotate(Gf.Vec3f(15, 0, 160))
UsdLux.DomeLight.Define(st, '/World/dome').CreateIntensityAttr(900)
st.GetRootLayer().Save()
print(os.path.join(out, 'scene.usd'), 'asset', asset)

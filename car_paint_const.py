"""
car_paint_const.py - bake each car file's paint colour into its own car_paint material (Isaac fix, MDL v24).

Isaac RTX mixed displayColor between the 8 paint files of a model (meshes with equal buffer sizes share primvar data):
a red Sentra showed a black front door and a white rear door. From mdl_isaac_v24 the car_paint MDL ignores primvars
and uses its input paintcolour_13_default, so every car file sets that input on its own /prop/Looks/car_paint/Shader
to the mean displayColor of its paint faces (area-weighted, linear; dirt and the model's texture tone are kept as
one overall tint). Karma's MaterialX still reads displayColor per face.

Normals: dropped (subdivisionScheme none). Isaac RTX shades ANY authored normals on these cars as black / white
panels: the imported glTF ones and car_kit's own outward, hard-edged ones alike (tested 2026-12-30). car_kit turns every
face outward, so the normals RTX computes itself face out too.

    hython car_paint_const.py                    # patch isaac_export/props/car_m*.usd in place (re-runnable)
    from car_paint_const import bake; bake(stage, '/prop')      # inside export_neighbourhood_isaac.py export_asset
"""
import glob, os, sys

INPUT = 'paintcolour_13_default'
# models that keep their own textured colours (car_kit.py MODELS with baked=[...]): all 8 slots are identical, so they
# keep reading displayColor per face (paint_constant 0)
import re
_KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'car_kit.py')
BAKED_MODELS = {i for i, l in enumerate(l for l in open(_KIT) if l.strip().startswith('dict(uid=')) if "baked=['" in l}


def drop_normals(stage, root='/prop'):
    """remove authored normals from every mesh under root; the renderer computes them (tested clean in Isaac RTX)"""
    from pxr import Usd, UsdGeom
    for p in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if p.GetTypeName() != 'Mesh': continue
        for nm in ('normals', 'primvars:normals', 'primvars:normals:indices'):
            a = p.GetAttribute(nm)
            if a and a.HasAuthoredValue(): p.RemoveProperty(nm)
        UsdGeom.Mesh(p).CreateSubdivisionSchemeAttr().Set('none')


def bake(stage, root='/prop', model=None):
    """set the car_paint shader's colour input from the paint faces; returns the colour or None (not a car)"""
    from pxr import Usd, UsdGeom, UsdShade, Sdf, Gf
    import numpy as np
    sh = stage.GetPrimAtPath(root + '/Looks/car_paint/Shader')
    if not sh: return None
    drop_normals(stage, root)
    if model is None:
        m = re.search(r'car_m(\d+)_c\d+', stage.GetRootLayer().identifier); model = int(m.group(1)) if m else -1
    if model in BAKED_MODELS:
        UsdShade.Shader(sh).CreateInput('paint_constant', Sdf.ValueTypeNames.Float).Set(0.0)
        sh.RemoveProperty('inputs:' + INPUT)
        return 'displayColor (textured model)'
    tot = np.zeros(3); wsum = 0.0
    for p in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if p.GetTypeName() != 'GeomSubset' or p.GetName() != 'material_car_paint': continue
        mesh = UsdGeom.Mesh(p.GetParent())
        pv = UsdGeom.PrimvarsAPI(mesh).GetPrimvar('displayColor')
        if not pv or pv.GetInterpolation() != UsdGeom.Tokens.uniform:
            raise SystemExit('%s: displayColor must be uniform (one colour per face)' % mesh.GetPath())
        cd = np.array(pv.Get(), dtype=float)
        P = np.array(mesh.GetPointsAttr().Get(), dtype=float)
        cnt = np.array(mesh.GetFaceVertexCountsAttr().Get()); idx = np.array(mesh.GetFaceVertexIndicesAttr().Get())
        start = np.concatenate([[0], np.cumsum(cnt)[:-1]])
        for f in UsdGeom.Subset(p).GetIndicesAttr().Get():
            v = P[idx[start[f]:start[f] + cnt[f]]]
            a = 0.5 * np.linalg.norm(sum(np.cross(v[i] - v[0], v[i + 1] - v[0]) for i in range(1, len(v) - 1))) if len(v) > 2 else 0.0
            tot += cd[f] * a; wsum += a
    if wsum <= 0: return None
    col = tot / wsum
    UsdShade.Shader(sh).CreateInput(INPUT, Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*col))
    UsdShade.Shader(sh).CreateInput('paint_constant', Sdf.ValueTypeNames.Float).Set(1.0)
    return col


if __name__ == '__main__':
    from pxr import Usd
    here = os.path.dirname(os.path.abspath(__file__))
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(here, 'isaac_export', 'props', 'car_m*_c*.usd')))
    for f in files:
        st = Usd.Stage.Open(f)
        col = bake(st)
        st.GetRootLayer().Save()
        print('%-16s %s' % (os.path.basename(f), col if col is None or isinstance(col, str) else '(%.3f, %.3f, %.3f)' % tuple(col)))

"""
export_neighbourhood_isaac.py - one neighbourhood seed as a self-contained Isaac Sim scene (hython; never saves the .hip):

    hython export_neighbourhood_isaac.py --seed 4 [--out isaac_export/sf_seed4]

Writes (all paths relative inside --out):
    scene.usd                ENTRY. upAxis Z, metersPerUnit 1, 60 fps. /World/content is the Houdini (Y-up) world turned
                             +90 deg about X. Contains: houses (references), ground, streets, gardens, parks, tree
                             PointInstancer, 3 security cameras per house, an overview camera, /World/Looks (the .mtlx),
                             material bindings as overs, lights with a time_of_day variant set (morning/midday/dusk/night).
    houses/<variant>.usd     one asset per house variant actually used (root /house, labelled objects, material subsets)
    materials/house_materials.mtlx
    manifest.json            counts, camera list, seed, parameters
Houses are plain (non-instanced) references for now: MaterialX bindings are authored from the scene layer, which USD
does not allow inside instances. (MDL-in-asset instancing is the planned upgrade once the MDL versions match Isaac's.)
"""
import argparse, json, math, os, re, shutil, time
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, default=4)
ap.add_argument('--out', default=None)
ap.add_argument('--mtlx', default=os.path.join(HERE, 'materials', 'house_materials_v16.mtlx'))
a = ap.parse_args()
OUT = os.path.abspath(a.out or os.path.join(HERE, 'isaac_export', 'sf_seed%d' % a.seed))
t0 = time.time()
import hou
from pxr import Usd, UsdGeom, UsdShade, UsdLux, Sdf, Gf, Kind, Vt

hou.hipFile.load(os.path.join(HERE, 'SF_Neighbourhood_v1.hipnc'), suppress_save_prompt=True, ignore_load_warnings=True)
geo = hou.node('/obj/sf_neighbourhood')
ctrl = geo.node('NB_CONTROLS'); ctrl.parm('seed').set(a.seed)
S = ctrl.evalParm('size')
# shared across seeds: <export root>/houses/ (one asset per house variant) and <export root>/materials/;
# each seed folder holds only its scene.usd + manifest.json (a few MB), so hundreds of seeds stay small
SHARED = os.path.dirname(OUT)
os.makedirs(os.path.join(SHARED, 'houses'), exist_ok=True); os.makedirs(os.path.join(SHARED, 'materials'), exist_ok=True)
shutil.copy(a.mtlx, os.path.join(SHARED, 'materials', 'house_materials.mtlx'))
if os.path.isdir(OUT): shutil.rmtree(OUT)
os.makedirs(OUT)

CLASS_IDS = {'background': 0, 'wall': 1, 'window': 2, 'door': 3, 'garage': 4, 'bay': 5, 'stairs': 6, 'porch': 7, 'roof': 8,
             'ornament': 9, 'house_number': 10, 'road': 11, 'sidewalk': 12, 'vegetation': 13, 'street_furniture': 14,
             'distant_building': 15, 'doorbell': 16, 'terrain': 0}
def label(prim, cls, taxonomy='class'):
    # Isaac reads both forms. Labels inherit down the tree and Replicator joins them ("bay,window"), so class labels go
    # on LEAF meshes only, and which-house goes in its own taxonomy ("house"), never mixed into "class".
    prim.AddAppliedSchema('SemanticsLabelsAPI:' + taxonomy)
    prim.CreateAttribute('semantics:labels:' + taxonomy, Sdf.ValueTypeNames.TokenArray).Set([cls])
    inst = 'Semantics' if taxonomy == 'class' else 'Semantics_' + taxonomy
    prim.AddAppliedSchema('SemanticsAPI:' + inst)
    prim.CreateAttribute('semantic:%s:params:semanticType' % inst, Sdf.ValueTypeNames.String).Set(taxonomy)
    prim.CreateAttribute('semantic:%s:params:semanticData' % inst, Sdf.ValueTypeNames.String).Set(cls)
def fix_subsets(stage, root):
    for p in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if p.GetTypeName() == 'GeomSubset':
            fam = p.GetAttribute('familyName')
            if fam and fam.Get() == 'material':
                fam.Set('materialBind')
                UsdGeom.Subset.SetFamilyType(UsdGeom.Imageable(p.GetParent()), 'materialBind', UsdGeom.Tokens.partition)
ATTRS = 'P N Cd width base_brick base_top glow_t lamp_on lit skycol semantic_id instance_id parent_id house_id'
OBJ = re.compile(r'^([a-z_]+?)(?:_(\d{3}))?$')

# ---------------------------------------------------------------- 1. house variant assets (only those used)
hp = geo.node('house_points').geometry()
hgrp = hp.findPointGroup('house_pts')
houses = [(pt.attribValue('lot_id'), pt.attribValue('file'), pt.position(), pt.attribValue('orient')) for pt in hgrp.points()]
used = sorted({f for _, f, _, _ in houses})
lib = hou.text.expandString('$HIP/library/houses/')
tmp = geo                                  # temporary export nodes live beside the plan, in memory only (never saved)
fsop = tmp.createNode('file');
lop = hou.node('/stage').createNode('sopimport')
lop.parm('soppath').set(fsop.path())
for k, v in (('enable_pathprefix', 1), ('pathprefix', '/house'), ('enable_partitionattribs', 1), ('partitionattribs', 'material'),
             ('enable_attribs', 1), ('attribs', ATTRS)):
    lop.parm(k).set(v)
new_assets = 0
for f in used:
    if os.path.exists(os.path.join(SHARED, 'houses', f.replace('.bgeo.sc', '.usd'))): continue   # already exported by another seed
    new_assets += 1
    fsop.parm('file').set(lib + f)
    flat = lop.stage().Flatten()
    st = Usd.Stage.Open(flat)
    hroot = st.GetPrimAtPath('/house')
    if not hroot:                                  # SOP Import may nest under its own prim; find the /house root
        raise SystemExit('no /house in %s' % f)
    fix_subsets(st, '/house')
    Usd.ModelAPI(hroot).SetKind(Kind.Tokens.component)
    for p in Usd.PrimRange(hroot):
        if p.GetTypeName() == 'Xform' and p != hroot:
            m = OBJ.match(p.GetName())
            if m and m.group(1) in CLASS_IDS: Usd.ModelAPI(p).SetKind(Kind.Tokens.subcomponent)
        elif p.GetTypeName() in ('Mesh', 'BasisCurves'):
            # the class of a mesh = its nearest named ancestor (door_300/geo -> door, bay_100/window_201/geo -> window)
            q = p.GetParent()
            while q and q != hroot:
                m = OBJ.match(q.GetName())
                if m and m.group(1) in CLASS_IDS: label(p, m.group(1)); break
                q = q.GetParent()
    src = st.Flatten()
    lay = Sdf.Layer.CreateNew(os.path.join(SHARED, 'houses', f.replace('.bgeo.sc', '.usd')))
    Sdf.CopySpec(src, '/house', lay, '/house')
    lay.defaultPrim = 'house'
    lay.pseudoRoot.SetInfo('upAxis', 'Y'); lay.pseudoRoot.SetInfo('metersPerUnit', 1.0)
    lay.Save()
print('house assets: %d variants used, %d newly exported (%.0fs)' % (len(used), new_assets, time.time() - t0), flush=True)

# ---------------------------------------------------------------- 2. ground, streets, gardens, parks, trees (one SOP stream)
GROUND = r'''
#include "nb_lib.h"
float hx[] = detail(0, "hill_x"), hz[] = detail(0, "hill_z"), hh[] = detail(0, "hill_h"), hr[] = detail(0, "hill_r");
float tx = detail(0, "tilt_x"), tz = detail(0, "tilt_z"); float S = chf("size"); int N = 150;
vector parkpts[]; int ps[], pn[];
for (int pr = 0; pr < nprimitives(0); pr++) if (inprimgroup(0, "parks", pr)) {
    int pp[] = primpoints(0, pr); append(ps, len(parkpts)); append(pn, len(pp));
    foreach (int p; pp) { vector P = point(0, "P", p); append(parkpts, P); } }
for (int pr = 0; pr < nprimitives(0); pr++) removeprim(0, pr, 1);      // keep only the ground made here
int ids[];
for (int j = 0; j <= N; j++) for (int i = 0; i <= N; i++) {
    float x = -S * 0.5 + S * i / N, z = -S * 0.5 + S * j / N;
    append(ids, addpoint(0, set(x, nb_height(x, z, hx, hz, hh, hr, tx, tz) - 0.02, z))); }
for (int j = 0; j < N; j++) for (int i = 0; i < N; i++) {
    int q = addprim(0, "poly", ids[j * (N + 1) + i], ids[(j + 1) * (N + 1) + i], ids[(j + 1) * (N + 1) + i + 1], ids[j * (N + 1) + i + 1]);
    float cx = -S * 0.5 + S * (i + 0.5) / N, cz = -S * 0.5 + S * (j + 0.5) / N; int inpark = 0;
    for (int k = 0; k < len(ps) && !inpark; k++) { int pos = 0, neg = 0;
        for (int e = 0; e < pn[k]; e++) { vector a = parkpts[ps[k] + e], b = parkpts[ps[k] + (e + 1) % pn[k]];
            float cr = (b.x - a.x) * (cz - a.z) - (b.z - a.z) * (cx - a.x); if (cr > 0) pos = 1; else neg = 1; }
        if (!(pos && neg)) inpark = 1; }
    setprimattrib(0, "path", q, inpark ? "World/content/parks/ground/geo" : "World/content/ground/road/geo");
    setprimattrib(0, "material", q, inpark ? "plant" : "asphalt");
    setprimattrib(0, "Cd", q, inpark ? {0.20, 0.38, 0.12} : {0.06, 0.06, 0.065});
    setprimattrib(0, "semantic_id", q, inpark ? 13 : 11);
}
'''
gw = tmp.createNode('attribwrangle', 'ground'); gw.setInput(0, geo.node('OUT_PLAN')); gw.parm('class').set(0)
gw.parm('snippet').set(GROUND)
ptg = gw.parmTemplateGroup(); ptg.append(hou.FloatParmTemplate('size', 'size', 1)); gw.setParmTemplateGroup(ptg); gw.parm('size').set(S)
keepg = gw
# gardens (yards) from the plan, slightly above ground
yd = tmp.createNode('attribwrangle', 'gardens'); yd.setInput(0, geo.node('OUT_PLAN')); yd.parm('class').set(1)
yd.parm('snippet').set('if (!inprimgroup(0, "yards", @primnum)) { removeprim(0, @primnum, 1); return; }\n'
                       's@path = "World/content/gardens/geo"; s@material = "plant"; v@Cd = {0.24, 0.42, 0.15}; i@semantic_id = 13;\n'
                       'int pts[] = primpoints(0, @primnum); foreach (int p; pts) { vector P = point(0, "P", p); setpointattrib(0, "P", p, P + {0, 0.08, 0}); }')
# streets: sidewalk / kerb / hill road from OUT_STREETS
sw = tmp.createNode('attribwrangle', 'streets'); sw.setInput(0, geo.node('OUT_STREETS')); sw.parm('class').set(1)
sw.parm('snippet').set('s@path = "World/content/streets/" + (inprimgroup(0, "kerb", @primnum) ? "kerb" : (inprimgroup(0, "sidewalk", @primnum) ? "sidewalk" : "road")) + "/geo";\n'
                       'v@Cd = s@material == "sidewalk" ? {0.55, 0.54, 0.51} : (s@material == "granite" ? {0.42, 0.42, 0.40} : {0.06, 0.06, 0.065});')
# trees: one tree prototype (trunk + crown) instanced onto every garden tree point
TREE = r'''
int nu = 12, nv = 8, ids2[];
for (int j = 0; j <= nv; j++) for (int i = 0; i < nu; i++) {
    float t = M_PI * j / nv, ph = 2 * M_PI * i / nu, rr = 0.85 + 0.3 * rand(float(j * 17 + i));
    append(ids2, addpoint(0, set(sin(t) * cos(ph), cos(t) * 0.85, sin(t) * sin(ph)) * rr + {0, 1.4, 0})); }
for (int j = 0; j < nv; j++) for (int i = 0; i < nu; i++) {
    int q = addprim(0, "poly", ids2[j * nu + i], ids2[(j + 1) * nu + i], ids2[(j + 1) * nu + (i + 1) % nu], ids2[j * nu + (i + 1) % nu]);
    setprimattrib(0, "material", q, "leaf"); setprimattrib(0, "Cd", q, {0.16, 0.30, 0.10}); }
int tb[], tt[];
for (int k = 0; k < 6; k++) { float a = 2 * M_PI * k / 6; append(tb, addpoint(0, set(cos(a), 0, sin(a)) * 0.07)); append(tt, addpoint(0, set(cos(a) * 0.05, 1.0, sin(a) * 0.05))); }
for (int k = 0; k < 6; k++) { int q = addprim(0, "poly", tb[k], tt[k], tt[(k + 1) % 6], tb[(k + 1) % 6]); setprimattrib(0, "material", q, "bark"); setprimattrib(0, "Cd", q, {0.28, 0.21, 0.15}); }
for (int pr = 0; pr < nprimitives(0); pr++) setprimattrib(0, "path", pr, "geo");
'''
proto = tmp.createNode('attribwrangle', 'tree_proto'); proto.parm('class').set(0); proto.parm('snippet').set(TREE)
tpts = tmp.createNode('attribwrangle', 'tree_points'); tpts.setInput(0, geo.node('OUT_PLAN')); tpts.parm('class').set(2)
tpts.parm('snippet').set('if (!inpointgroup(0, "trees", @ptnum)) { removepoint(0, @ptnum); return; }\n'
                         'v@scale = set(@pscale, f@tree_h * 0.45, @pscale); @pscale = 1;')
rmprims = tmp.createNode('attribwrangle', 'points_only'); rmprims.setInput(0, tpts); rmprims.parm('class').set(1)
rmprims.parm('snippet').set('removeprim(0, @primnum, 0);')
cp = tmp.createNode('copytopoints::2.0', 'trees'); cp.setInput(0, proto); cp.setInput(1, rmprims); cp.parm('pack').set(1)
tag = tmp.createNode('attribwrangle', 'tree_tag'); tag.setInput(0, cp); tag.parm('class').set(1)
tag.parm('snippet').set('s@usdinstancerpath = "/World/content/trees/instancer"; s@path = "/World/content/trees/instancer/Prototypes/tree"; i@semantic_id = 13;')
# street lamps: the lamp asset (lamp_proto.vfl, same as the single street) instanced onto every lamp point
lproto = tmp.createNode('attribwrangle', 'lamp_proto_x'); lproto.parm('class').set(0)
lproto.parm('snippet').set(open(os.path.join(HERE, 'lamp_proto.vfl')).read() + '\nfor (int pr = 0; pr < nprimitives(0); pr++) setprimattrib(0, "path", pr, "geo");\n')
lcp = tmp.createNode('copytopoints::2.0', 'lamps_copy'); lcp.setInput(0, lproto); lcp.setInput(1, geo.node('OUT_LAMPS')); lcp.parm('pack').set(1)
ltag = tmp.createNode('attribwrangle', 'lamps_tag'); ltag.setInput(0, lcp); ltag.parm('class').set(1)
ltag.parm('snippet').set('s@usdinstancerpath = "/World/content/street_lamps/instancer"; s@path = "/World/content/street_lamps/instancer/Prototypes/lamp"; i@semantic_id = 14;')
ll = hou.node('/stage').createNode('sopimport'); ll.parm('soppath').set(ltag.path())
for k, v in (('enable_partitionattribs', 1), ('partitionattribs', 'material'), ('enable_attribs', 1), ('attribs', ATTRS),
             ('enable_packedhandling', 1), ('packedhandling', 'pointinstancer')):
    ll.parm(k).set(v)
lamps_layer = ll.stage().Flatten()
mg = tmp.createNode('merge'); [mg.setInput(i, n) for i, n in enumerate((keepg, yd, sw))]
gl = hou.node('/stage').createNode('sopimport'); gl.parm('soppath').set(mg.path())
for k, v in (('enable_pathprefix', 1), ('pathprefix', '/'), ('enable_partitionattribs', 1), ('partitionattribs', 'material'),
             ('enable_attribs', 1), ('attribs', ATTRS)):
    gl.parm(k).set(v)
tl = hou.node('/stage').createNode('sopimport'); tl.parm('soppath').set(tag.path())
for k, v in (('enable_partitionattribs', 1), ('partitionattribs', 'material'), ('enable_attribs', 1), ('attribs', ATTRS),
             ('enable_packedhandling', 1), ('packedhandling', 'pointinstancer')):
    tl.parm(k).set(v)
ground_layer = gl.stage().Flatten(); trees_layer = tl.stage().Flatten()
print('ground + trees (%.0fs)' % (time.time() - t0), flush=True)

# ---------------------------------------------------------------- 3. the scene
scene_path = os.path.join(OUT, 'scene.usd')
sc = Usd.Stage.CreateNew(scene_path)
UsdGeom.SetStageUpAxis(sc, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(sc, 1.0)
sc.SetTimeCodesPerSecond(60); sc.SetStartTimeCode(0); sc.SetEndTimeCode(600)
world = UsdGeom.Xform.Define(sc, '/World'); sc.SetDefaultPrim(world.GetPrim()); Usd.ModelAPI(world).SetKind(Kind.Tokens.assembly)
content = UsdGeom.Xform.Define(sc, '/World/content'); content.AddRotateXOp().Set(90.0)
root = sc.GetRootLayer()
for lay_src, path in ((ground_layer, '/World/content/ground'), (ground_layer, '/World/content/streets'), (ground_layer, '/World/content/gardens'),
                      (ground_layer, '/World/content/parks'), (trees_layer, '/World/content/trees'), (lamps_layer, '/World/content/street_lamps')):
    if lay_src.GetPrimAtPath(path):
        Sdf.CopySpec(lay_src, path, root, path)
fix_subsets(sc, '/World/content')
for path, cls in (('/World/content/ground/road', 'road'), ('/World/content/streets/road', 'road'), ('/World/content/streets/sidewalk', 'sidewalk'),
                  ('/World/content/streets/kerb', 'sidewalk'), ('/World/content/gardens', 'vegetation'), ('/World/content/parks', 'vegetation'),
                  ('/World/content/trees', 'vegetation'), ('/World/content/street_lamps', 'street_furniture')):
    p = sc.GetPrimAtPath(path)
    if not p: continue
    for q in Usd.PrimRange(p):
        if q.GetTypeName() in ('Mesh', 'PointInstancer'): label(q, cls)
UsdGeom.Xform.Define(sc, '/World/content/houses')
for lot, f, P, q in houses:
    hpth = '/World/content/houses/house_%04d' % lot
    x = UsdGeom.Xform.Define(sc, hpth)
    rot = hou.Quaternion(q[0], q[1], q[2], q[3]).extractRotationMatrix3()
    m = Gf.Matrix4d(*[rot.at(0, c) for c in range(3)], 0, *[rot.at(1, c) for c in range(3)], 0,
                    *[rot.at(2, c) for c in range(3)], 0, P[0], P[1], P[2], 1)
    x.AddTransformOp().Set(m)
    x.GetPrim().GetReferences().AddReference('../houses/' + f.replace('.bgeo.sc', '.usd'))
    x.GetPrim().CreateAttribute('sfh:lot_id', Sdf.ValueTypeNames.Int).Set(int(lot))
    label(x.GetPrim(), 'house_%04d' % lot, taxonomy='house')       # which house, as its own taxonomy
# materials: the .mtlx, and a binding over on every material subset (authored here in the root layer)
looks = sc.DefinePrim('/World/Looks'); looks.GetReferences().AddReference('../materials/house_materials.mtlx', '/MaterialX')
nb = 0
for p in sc.Traverse():
    if p.GetTypeName() == 'GeomSubset' and p.GetName().startswith('material_'):
        mat = sc.GetPrimAtPath('/World/Looks/Materials/' + p.GetName()[len('material_'):])
        if mat:
            UsdShade.MaterialBindingAPI.Apply(p).Bind(UsdShade.Material(mat)); nb += 1
# security cameras (Houdini world, under the same rotated content)
cams = []
UsdGeom.Scope.Define(sc, '/World/content/security')
for pt in hp.findPointGroup('sec_cams').points():
    lot, nm = pt.attribValue('lot_id'), pt.attribValue('cam_name')
    q = pt.attribValue('orient'); rot = hou.Quaternion(q[0], q[1], q[2], q[3]).extractRotationMatrix3(); P = pt.position()
    cpath = '/World/content/security/house_%04d/%s' % (lot, nm)
    cam = UsdGeom.Camera.Define(sc, cpath)
    m = Gf.Matrix4d(*[rot.at(0, c) for c in range(3)], 0, *[rot.at(1, c) for c in range(3)], 0, *[rot.at(2, c) for c in range(3)], 0, P[0], P[1], P[2], 1)
    cam.AddTransformOp().Set(m)
    cam.CreateFocalLengthAttr(pt.attribValue('focal_mm')); cam.CreateHorizontalApertureAttr(36.0); cam.CreateVerticalApertureAttr(20.25)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.05, 2000))
    cam.GetPrim().CreateAttribute('sfh:hfov_deg', Sdf.ValueTypeNames.Float).Set(110.0)
    cam.GetPrim().CreateAttribute('sfh:mount', Sdf.ValueTypeNames.String).Set(nm)
    cams.append(cpath)
# overview camera: high three-quarter view of the whole neighbourhood (Houdini Y-up content space)
ov = UsdGeom.Camera.Define(sc, '/World/content/cam_overview')
dist = S * 0.62; yaw, pitch = 35.0, 34.0
ovx = UsdGeom.XformCommonAPI(ov.GetPrim())
ovx.SetTranslate(Gf.Vec3d(-math.sin(math.radians(yaw)) * math.cos(math.radians(pitch)) * dist, math.sin(math.radians(pitch)) * dist + 45,
                          math.cos(math.radians(yaw)) * math.cos(math.radians(pitch)) * dist))
ovx.SetRotate(Gf.Vec3f(-pitch, -yaw, 0))
ov.CreateFocalLengthAttr(9.5); ov.CreateHorizontalApertureAttr(20.955)
ov.CreateVerticalApertureAttr(11.787); ov.CreateClippingRangeAttr(Gf.Vec2f(1.0, 100000))
# lights with a time-of-day variant set (Z-up world: sun rotation about X tilts it down, about Z turns it)
lights = UsdGeom.Xform.Define(sc, '/World/lights').GetPrim()
sun = UsdLux.DistantLight.Define(sc, '/World/lights/sun'); dome = UsdLux.DomeLight.Define(sc, '/World/lights/sky')
sun.CreateAngleAttr(0.53)
def zup(p):                                     # Houdini Y-up (x, y, z) -> stage Z-up (x, -z, y)
    return Gf.Vec3d(p[0], -p[2], p[1])
lamp_lights, porch_lights = [], []
lg = geo.node('OUT_LAMPS').geometry()
for pt in lg.points():
    q = pt.attribValue('orient'); rot = hou.Quaternion(q[0], q[1], q[2], q[3]).extractRotationMatrix3()
    head = hou.Vector3(0, 7.08, 2.2) * rot + pt.position()              # lamp glass, in the lamp asset's frame
    L = UsdLux.SphereLight.Define(sc, '/World/lights/street/lamp_%03d' % pt.attribValue('lamp_id'))
    UsdGeom.XformCommonAPI(L.GetPrim()).SetTranslate(zup(head))
    L.CreateRadiusAttr(0.15); L.CreateColorAttr(Gf.Vec3f(1.0, 0.72, 0.42))   # intensity only inside the variants (a direct value would win)
    sh = UsdLux.ShapingAPI.Apply(L.GetPrim()); sh.CreateShapingConeAngleAttr(70.0); sh.CreateShapingConeSoftnessAttr(0.5)
    lamp_lights.append(L)
for pt in hp.findPointGroup('porch_lights').points():
    L = UsdLux.SphereLight.Define(sc, '/World/lights/porch/porch_%04d' % pt.attribValue('lot_id'))
    UsdGeom.XformCommonAPI(L.GetPrim()).SetTranslate(zup(pt.position()))
    L.CreateRadiusAttr(0.06); L.CreateColorAttr(Gf.Vec3f(1.0, 0.78, 0.5))
    porch_lights.append(L)
vs = lights.GetVariantSets().AddVariantSet('time_of_day')
TOD = {'morning': ((70, 0, 110), 2200, (1.0, 0.86, 0.70), 500, (0.75, 0.82, 1.0)),
       'midday':  ((15, 0, 160), 4000, (1.0, 0.97, 0.92), 900, (0.80, 0.88, 1.0)),
       'dusk':    ((80, 0, 250), 900,  (1.0, 0.55, 0.30), 250, (0.55, 0.50, 0.70)),
       'night':   ((60, 0, 300), 0.0,  (0.6, 0.7, 1.0),   25,  (0.25, 0.30, 0.55))}
for name, (rot, si, sc_col, di, dc) in TOD.items():
    vs.AddVariant(name); vs.SetVariantSelection(name)
    with vs.GetVariantEditContext():
        UsdGeom.XformCommonAPI(sun.GetPrim()).SetRotate(Gf.Vec3f(*rot))
        sun.CreateIntensityAttr(si); sun.CreateColorAttr(Gf.Vec3f(*sc_col))
        dome.CreateIntensityAttr(di); dome.CreateColorAttr(Gf.Vec3f(*dc))
        on = {'dusk': 0.6, 'night': 1.0}.get(name, 0.0)                  # artificial lights: dusk and night only
        for L in lamp_lights: L.CreateIntensityAttr(40000.0 * on)
        for L in porch_lights: L.CreateIntensityAttr(9000.0 * on)
vs.SetVariantSelection('midday')
root.Save()

# ---------------------------------------------------------------- 4. manifest + checks
chk = Usd.Stage.Open(scene_path)
bc = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render'])
rng = bc.ComputeWorldBound(chk.GetPrimAtPath('/World/content')).ComputeAlignedRange()
size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs)   # this seed's own files only
man = {'seed': a.seed, 'houses': len(houses), 'house_variants': len(used), 'security_cameras': len(cams),
       'street_lamps': len(lamp_lights), 'porch_lights': len(porch_lights),
       'bindings': nb, 'tree_instances': len(rmprims.geometry().points()),
       'bounds_zup': [list(rng.GetMin()), list(rng.GetMax())], 'size_mb': round(size / 1e6, 1),
       'parms': {p.name(): p.eval() for p in ctrl.parms()}, 'entry': 'scene.usd',
       'cameras_overview': '/World/content/cam_overview', 'cameras_security_example': cams[:6],
       'time_of_day_variants': list(TOD), 'export_seconds': round(time.time() - t0, 1)}
json.dump(man, open(os.path.join(OUT, 'manifest.json'), 'w'), indent=1)
print(json.dumps({k: v for k, v in man.items() if k not in ('parms',)}, indent=1))

"""
plant_kit.py - realistic planters and tree-well greenery from CC0 Poly Haven scans (hython; re-runnable).

    hython plant_kit.py [--sheet render/review/props/plant_kit.png]

Source: third_party/polyhaven/usd/<asset>/<asset>_1k.usdc + textures/ (CC0, polyhaven.com; downloaded with the USD
"1k" files, credits in third_party/polyhaven/CREDITS.md). Each source file holds one or several plant variants; every
variant mesh is pulled out, turned Z-up -> Y-up, set on y = 0 and centred, and given ONE clean UsdPreviewSurface (base
colour sRGB, roughness, OpenGL normal map, alpha cut-out at 0.5) that Karma and Isaac RTX both read as-is. These props
keep their textures (2026-12-23 decision: the leaves are alpha-masked cards, vertex colour can't carry them).

Writes self-contained prop assets next to the street_kit ones (same frame: x along the facade, back to -z, base y = 0,
default prim /prop), so street_dress places them like any prop (prop_file = the .usd name, no .bgeo.sc):

    isaac_export/props/ph_planter_<k>.usd      k = 0 wooden crate + periwinkle / fern, 1 low crate + gazanias,
                                               2 glazed pot + elephant-ear plant (x2), 3 raised bed on legs + fern / shrub,
                                               4 three terracotta pots + periwinkle.  planter_000/geo, planter_000/vegetation_000/geo
    isaac_export/props/ph_well_<k>.usd         grass + weed tufts for a 1 m tree well, trunk kept clear.  vegetation_000/geo
    isaac_export/props/ph_textures/<asset>/    the textures (copied; referenced relatively)
    library/props/plant_kit.json               file -> {type, size, tris}
"""
import argparse, json, math, os, random, shutil, sys
import numpy as np
from pxr import Usd, UsdGeom, UsdShade, Sdf, Gf, Vt, Kind

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'third_party', 'polyhaven', 'usd')
PROPS = os.path.join(HERE, 'isaac_export', 'props')
TEX = os.path.join(PROPS, 'ph_textures')
ap = argparse.ArgumentParser()
ap.add_argument('--sheet', default='')
a = ap.parse_args()

# Isaac / Replicator semantics, same two forms as export_neighbourhood_isaac.label()
def label(prim, cls):
    prim.AddAppliedSchema('SemanticsLabelsAPI:class')
    prim.CreateAttribute('semantics:labels:class', Sdf.ValueTypeNames.TokenArray).Set([cls])
    prim.AddAppliedSchema('SemanticsAPI:Semantics')
    prim.CreateAttribute('semantic:Semantics:params:semanticType', Sdf.ValueTypeNames.String).Set('class')
    prim.CreateAttribute('semantic:Semantics:params:semanticData', Sdf.ValueTypeNames.String).Set(cls)

ZUP_TO_YUP = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)      # (x, y, z) -> (x, z, -y)

def textures_of(mat_prim):
    """diff / rough / normal / alpha file names of a Poly Haven material (alpha found beside the diffuse when unwired)"""
    out = {}
    for p in Usd.PrimRange(mat_prim):
        sh = UsdShade.Shader(p)
        if p.GetTypeName() != 'Shader' or sh.GetIdAttr().Get() != 'UsdPreviewSurface': continue
        for nm, key in (('diffuseColor', 'diff'), ('roughness', 'rough'), ('normal', 'nor'), ('opacity', 'alpha')):
            i = sh.GetInput(nm)
            if i and i.HasConnectedSource():
                f = UsdShade.Shader(i.GetConnectedSource()[0].GetPrim()).GetInput('file')
                if f: out[key] = f.Get().resolvedPath or f.Get().path
        break
    if not out:                                                       # MaterialX-only export: find the maps by name
        d = os.path.join(os.path.dirname(mat_prim.GetStage().GetRootLayer().realPath), 'textures')
        nm = mat_prim.GetName()
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not f.startswith(nm + '_'): continue
            tag = f[len(nm) + 1:]
            for key, pre in (('diff', 'diff_'), ('rough', 'rough_'), ('nor', 'nor_gl_'), ('alpha', 'alpha_'), ('alpha', 'opacity_')):
                if tag.startswith(pre) and key not in out: out[key] = os.path.join(d, f)
    if 'diff' in out and 'alpha' not in out:
        for tag in ('_alpha_', '_opacity_'):
            base = out['diff'].replace('_diff_', tag)
            for ext in ('.png', '.jpg', '.exr'):
                c = os.path.splitext(base)[0] + ext
                if os.path.exists(c): out['alpha'] = c; break
            if 'alpha' in out: break
    return out

def load(asset):
    """{variant node name: [part(dict P, N, st, idx, counts, mat)]} in Y-up metres, per top-level variant Xform"""
    st = Usd.Stage.Open(os.path.join(SRC, asset, asset + '_1k.usdc'))
    up = UsdGeom.GetStageUpAxis(st); mpu = UsdGeom.GetStageMetersPerUnit(st)
    xc = UsdGeom.XformCache()
    root = st.GetDefaultPrim()
    variants = {}
    for p in Usd.PrimRange(root):
        if not p.IsA(UsdGeom.Mesh): continue
        q = p
        while q.GetParent() and q.GetParent() != root: q = q.GetParent()      # top-level child of the default prim
        m = UsdGeom.Mesh(p)
        M = np.array(xc.GetLocalToWorldTransform(p))
        P = np.array(m.GetPointsAttr().Get(), float)
        P = (np.c_[P, np.ones(len(P))] @ M)[:, :3] * mpu
        R = M[:3, :3]
        N = m.GetNormalsAttr().Get()
        N = np.array(N, float) @ np.linalg.inv(R).T if N is not None else None
        if up == 'Z':
            P = P @ ZUP_TO_YUP.T
            if N is not None: N = N @ ZUP_TO_YUP.T
        if N is not None: N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        pv = UsdGeom.PrimvarsAPI(p).GetPrimvar('st')
        stv = np.array(pv.ComputeFlattened(), float) if pv else None
        mat = UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial()[0]
        variants.setdefault(q.GetName(), []).append(dict(
            P=P, N=N, n_interp=m.GetNormalsInterpolation(), st=stv, st_interp=pv.GetInterpolation() if pv else None,
            idx=np.array(m.GetFaceVertexIndicesAttr().Get()), counts=np.array(m.GetFaceVertexCountsAttr().Get()),
            mat=(asset + '__' + mat.GetPrim().GetName()) if mat else None, tex=textures_of(mat.GetPrim()) if mat else {}))
    return variants

# ---------------------------------------------------------------- the source library
LIB = {}
def get(asset):
    if asset not in LIB: LIB[asset] = load(asset)
    return LIB[asset]
def bounds(parts):
    P = np.concatenate([p['P'] for p in parts]); return P.min(0), P.max(0)
def piece(asset, variant=None, drop=()):
    """one plant / object: parts of a variant (or the whole file), base on y = 0, centred in x / z"""
    v = get(asset)
    parts = [p for k, ps in v.items() if (variant is None or k == variant) and not any(d in k for d in drop) for p in ps]
    if not parts: raise SystemExit('nothing for %s %s (have %s)' % (asset, variant, list(v)))
    lo, hi = bounds(parts); c = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
    return [dict(p, P=p['P'] - c) for p in parts], hi - lo
def place(parts, at=(0, 0, 0), rot=0.0, scale=1.0):
    ca, sa = math.cos(rot), math.sin(rot)
    R = np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]])
    return [dict(p, P=(p['P'] * scale) @ R.T + np.array(at, float), N=None if p['N'] is None else p['N'] @ R.T) for p in parts]

# ---------------------------------------------------------------- writing an asset
def write(fname, groups, info):
    """groups: [(object path under /prop e.g. 'planter_000/geo', class, [parts])] -> one USD file with its own Looks"""
    path = os.path.join(PROPS, fname)
    if os.path.exists(path): os.remove(path)
    st = Usd.Stage.CreateNew(path)
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.y); UsdGeom.SetStageMetersPerUnit(st, 1.0)
    root = UsdGeom.Xform.Define(st, '/prop'); st.SetDefaultPrim(root.GetPrim())
    Usd.ModelAPI(root).SetKind(Kind.Tokens.component)
    UsdGeom.Scope.Define(st, '/prop/Looks')
    mats, tris = {}, 0
    for obj, cls, parts in groups:
        x = UsdGeom.Xform.Define(st, '/prop/' + obj)
        par = x.GetPrim().GetParent()
        if par.GetPath() != Sdf.Path('/prop'): Usd.ModelAPI(par).SetKind(Kind.Tokens.subcomponent)
        bymat = {}
        for p in parts: bymat.setdefault(p['mat'], []).append(p)
        for k, (mat, ps) in enumerate(sorted(bymat.items(), key=lambda kv: str(kv[0]))):
            m = UsdGeom.Mesh.Define(st, '/prop/%s/mesh_%d' % (obj, k))
            P, idx, cnt, N, ST = [], [], [], [], []
            off = 0
            for p in ps:
                P.append(p['P']); idx.append(p['idx'] + off); cnt.append(p['counts']); off += len(p['P'])
                nfv = len(p['idx'])
                if p['N'] is not None:
                    N.append(p['N'] if p['n_interp'] == 'faceVarying' else p['N'][p['idx']] if len(p['N']) == len(p['P']) else np.tile([0, 1, 0], (nfv, 1)))
                else: N.append(np.tile([0, 1, 0], (nfv, 1)))
                if p['st'] is not None:
                    ST.append(p['st'] if p['st_interp'] == 'faceVarying' else p['st'][p['idx']])
                else: ST.append(np.zeros((nfv, 2)))
            P = np.concatenate(P); m.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(P.astype(np.float32)))
            m.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.concatenate(idx).astype(np.int32)))
            cnt = np.concatenate(cnt); m.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(cnt.astype(np.int32)))
            m.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.concatenate(N).astype(np.float32))); m.SetNormalsInterpolation('faceVarying')
            UsdGeom.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'faceVarying').Set(
                Vt.Vec2fArray.FromNumpy(np.concatenate(ST).astype(np.float32)))
            m.CreateSubdivisionSchemeAttr('none'); m.CreateDoubleSidedAttr(True)
            m.CreateExtentAttr([Gf.Vec3f(*P.min(0)), Gf.Vec3f(*P.max(0))])
            label(m.GetPrim(), cls)
            tris += int((cnt - 2).sum())
            if mat not in mats: mats[mat] = material(st, mat, ps[0]['tex'], ps[0].get('const'))
            UsdShade.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mats[mat])
    lo = np.min([np.concatenate([p['P'] for p in g[2]]).min(0) for g in groups], 0)
    hi = np.max([np.concatenate([p['P'] for p in g[2]]).max(0) for g in groups], 0)
    st.GetRootLayer().Save()
    info = dict(info, size=[round(float(v), 3) for v in hi - lo], tris=tris)
    print('%-22s %6d tris  size %s' % (fname, tris, info['size']), flush=True)
    return info

def tex_rel(src, asset):
    d = os.path.join(TEX, asset); os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, os.path.basename(src))
    if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src): shutil.copy2(src, dst)
    return './ph_textures/%s/%s' % (asset, os.path.basename(src))

def material(st, key, tex, const=None):
    name = (key or 'plain').replace('-', '_').replace('.', '_')
    mp = '/prop/Looks/' + name
    mat = UsdShade.Material.Define(st, mp)
    sh = UsdShade.Shader.Define(st, mp + '/Shader'); sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('useSpecularWorkflow', Sdf.ValueTypeNames.Int).Set(0)
    sh.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(0.0)
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')
    if const:                                                         # a plain colour (soil fill)
        sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*const))
        sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(1.0)
        return mat
    asset = key.split('__')[0]
    rd = UsdShade.Shader.Define(st, mp + '/st'); rd.CreateIdAttr('UsdPrimvarReader_float2')
    rd.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('st')
    def tx(nm, f, cs):
        t = UsdShade.Shader.Define(st, mp + '/' + nm); t.CreateIdAttr('UsdUVTexture')
        t.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(tex_rel(f, asset))
        t.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set(cs)
        t.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(rd.ConnectableAPI(), 'result')
        t.CreateInput('wrapS', Sdf.ValueTypeNames.Token).Set('repeat'); t.CreateInput('wrapT', Sdf.ValueTypeNames.Token).Set('repeat')
        return t
    if 'diff' in tex:
        t = tx('diff', tex['diff'], 'sRGB')
        sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(t.ConnectableAPI(), 'rgb')
    if 'rough' in tex:
        t = tx('rough', tex['rough'], 'raw')
        sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).ConnectToSource(t.ConnectableAPI(), 'r' if 'arm' not in tex['rough'] else 'g')
    else: sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(0.8)
    if 'nor' in tex:
        t = tx('normal', tex['nor'], 'raw')
        t.CreateInput('scale', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(2, 2, 2, 1)); t.CreateInput('bias', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
        sh.CreateInput('normal', Sdf.ValueTypeNames.Normal3f).ConnectToSource(t.ConnectableAPI(), 'rgb')
    if 'alpha' in tex:
        t = tx('alpha', tex['alpha'], 'raw')
        sh.CreateInput('opacity', Sdf.ValueTypeNames.Float).ConnectToSource(t.ConnectableAPI(), 'r')
        sh.CreateInput('opacityThreshold', Sdf.ValueTypeNames.Float).Set(0.5)
    return mat

def soil(w, d, y, at=(0, 0, 0)):
    """a flat soil fill (w x d at height y), its own plain material"""
    x0, x1, z0, z1 = at[0] - w / 2, at[0] + w / 2, at[2] - d / 2, at[2] + d / 2
    P = np.array([[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]], float)
    return dict(P=P, N=np.tile([0, 1, 0], (4, 1)).astype(float), n_interp='faceVarying', st=np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float),
                st_interp='faceVarying', idx=np.array([0, 3, 2, 1]), counts=np.array([4]), mat='soil_fill', tex={}, const=(0.09, 0.065, 0.045))
def soil_disc(r, y, at=(0, 0, 0), n=16):
    P = [[at[0], y, at[2]]] + [[at[0] + r * math.cos(2 * math.pi * k / n), y, at[2] + r * math.sin(2 * math.pi * k / n)] for k in range(n)]
    idx = []
    for k in range(n): idx += [0, 1 + (k + 1) % n, 1 + k]
    return dict(P=np.array(P, float), N=np.tile([0, 1, 0], (n + 1, 1)).astype(float), n_interp='vertex', st=np.zeros((n + 1, 2)), st_interp='vertex',
                idx=np.array(idx), counts=np.full(n, 3), mat='soil_fill', tex={}, const=(0.09, 0.065, 0.045))

def rim_disc(parts):
    """soil inside a pot: centred on the pot's own rim (the scan's pivot is the pot + leaves box, off-centre), just
    inside it and 3.5 cm below the lip"""
    P = np.concatenate([p['P'] for p in parts])
    top = P[:, 1].max(); R = P[P[:, 1] > top - 0.015]
    c = R[:, [0, 2]].mean(0); r = np.median(np.hypot(R[:, 0] - c[0], R[:, 2] - c[1]))
    return soil_disc(r * 0.86, top - 0.035, (c[0], 0, c[1]))

def fit_inside(parts, size, w, d, h):
    """scale a plant so its footprint fits w x d and height <= h"""
    return min(w / max(size[0], 1e-3), d / max(size[2], 1e-3), h / max(size[1], 1e-3))

rng = random.Random(7)
INFO = {}
# ---------------------------------------------------------------- planters
box2, s_box2 = piece('planter_box_02')                     # 1.25 x 0.45 x 0.47 wooden crate, black liner
box1, s_box1 = piece('planter_box_01')                     # 0.91 x 0.42 x 0.41
box3, s_box3 = piece('planter_box_03')                     # 0.91 x 0.86 x 0.66 raised bed on legs
peri = [piece('periwinkle_plant', 'periwinkle_plant_0%d_LOD0' % k) for k in (1, 2, 3, 4)]
gaz = [piece('flower_gazania', 'flower_gazania_%s_LOD0' % k) for k in 'abcdefgh']
fern = [piece('fern_02', [n for n in get('fern_02') if n.startswith('fern_02_%s' % k)][0]) for k in 'abcd']
shr3 = [piece('shrub_03', 'shrub_03_%s_LOD0' % k) for k in 'abcd']
shr4 = piece('shrub_04')
pot2, s_pot2 = piece('potted_plant_02', drop=('dirt',))    # the 54k-triangle dirt scan -> a soil disc
pot_clay, s_clay = piece('planter_pot_clay')

def fill_row(box_len, box_dep, top, plants, n, hmax, jitter=0.04):
    out = []
    for k in range(n):
        parts, sz = plants[k % len(plants)]
        x = -box_len / 2 + box_len * (k + 0.5) / n + rng.uniform(-jitter, jitter)
        sc = min(2.2, fit_inside(parts, sz, box_len / n * 1.6, box_dep * 1.3, hmax)) * rng.uniform(0.85, 1.0)
        out += place(parts, (x, top - 0.01, rng.uniform(-0.03, 0.03)), rng.uniform(0, 2 * math.pi), sc)
    return out

def planter(k):
    if k == 0:                                               # long crate: periwinkle, a fern in the middle
        top = s_box2[1] - 0.05
        veg = fill_row(s_box2[0] * 0.85, s_box2[2] * 0.8, top, peri, 5, 0.42)
        veg += place(fern[1][0], at=(0, top - 0.01, 0), rot=rng.uniform(0, 6.3), scale=fit_inside(fern[1][0], fern[1][1], 0.55, 0.5, 0.45))
        return [('planter_000/geo', 'planter', box2 + [soil(s_box2[0] * 0.9, s_box2[2] * 0.85, top)]), ('planter_000/vegetation_000/geo', 'vegetation', veg)]
    if k == 1:                                               # low crate of gazanias (the SF front-yard daisy)
        top = s_box1[1] - 0.025
        veg = fill_row(s_box1[0] * 0.9, s_box1[2] * 0.9, top, gaz[:6], 5, 0.34)
        veg += fill_row(s_box1[0] * 0.75, s_box1[2] * 0.5, top, gaz[3:8], 4, 0.38)
        return [('planter_000/geo', 'planter', box1 + [soil(s_box1[0] * 0.9, s_box1[2] * 0.85, top)]), ('planter_000/vegetation_000/geo', 'vegetation', veg)]
    if k == 2:                                               # two glazed pots with elephant-ear plants
        geo, veg = [], []
        for x in (-0.33, 0.33):
            ps = place(pot2, (x, 0, 0), rng.uniform(0, 6.3), 0.95)
            pot = [p for p in ps if 'leaves' not in (p['mat'] or '')]
            geo += pot + [rim_disc(pot)]
            veg += [p for p in ps if 'leaves' in (p['mat'] or '')]
        return [('planter_000/geo', 'planter', geo), ('planter_000/vegetation_000/geo', 'vegetation', veg)]
    if k == 3:                                               # raised bed on legs: shrubs and a fern
        top = s_box3[1] - 0.05
        veg = fill_row(s_box3[0] * 0.85, s_box3[2] * 0.75, top, [fern[0], peri[1], fern[2], peri[0]], 4, 0.5)
        veg += fill_row(s_box3[0] * 0.6, s_box3[2] * 0.4, top, [shr3[0], shr3[1]], 2, 0.45)
        return [('planter_000/geo', 'planter', box3 + [soil(s_box3[0] * 0.88, s_box3[2] * 0.85, top)]), ('planter_000/vegetation_000/geo', 'vegetation', veg)]
    geo, veg = [], []                                        # three terracotta pots: ferns and a gazania
    for i, x in enumerate((-0.4, 0.0, 0.4)):
        sc = 1.5                                             # the scan is a 27 cm pot; doorstep pots are ~40 cm
        pot = place(pot_clay, (x, 0, 0), rng.uniform(0, 6.3), sc)
        geo += pot + [rim_disc(pot)]
        pp, sz = [fern[0], gaz[1], fern[2]][i]                 # full, low plants (periwinkle read leggy in a pot)
        veg += place(pp, (x, s_clay[1] * sc - 0.04, 0), rng.uniform(0, 6.3), fit_inside(pp, sz, 0.42, 0.42, 0.42))
    return [('planter_000/geo', 'planter', geo), ('planter_000/vegetation_000/geo', 'vegetation', veg)]

PLANTER_SCALE = 1.3          # the scans are small (27-45 cm pots, 41 cm crates); SF front planters are knee to hip high
for k in range(5):
    parts = [(a, c, [dict(p, P=p['P'] * PLANTER_SCALE) for p in ps]) for a, c, ps in planter(k)]
    INFO['ph_planter_%d.usd' % k] = write('ph_planter_%d.usd' % k, parts, {'type': 'planter', 'kind': k})

# ---------------------------------------------------------------- tree-well greenery (1 m square, trunk in the middle)
grass = get('grass_bermuda_01')
gparts = [piece('grass_bermuda_01', k) for k in grass]
weeds = [piece('weed_plant_02', 'weed_plant_02_%s_LOD0' % k) for k in 'abcde']
sorrel = [piece('shrub_sorrel_01', k) for k in get('shrub_sorrel_01')]
for k in range(4):
    r = random.Random(100 + k); veg = []
    n_g = [60, 100, 140, 180][k]
    for i in range(n_g):
        for _ in range(20):
            x, z = r.uniform(-0.46, 0.46), r.uniform(-0.46, 0.46)
            if math.hypot(x, z) > 0.17: break
        pp, sz = gparts[r.randrange(len(gparts))]
        veg += place(pp, (x, 0.0, z), r.uniform(0, 6.3), r.uniform(1.8, 3.0))
    for i in range(3 + 2 * k):
        is_weed = r.random() < 0.5
        pp, sz = (weeds if is_weed else sorrel)[r.randrange(5)]
        x, z = r.choice((-1, 1)) * r.uniform(0.22, 0.4), r.choice((-1, 1)) * r.uniform(0.22, 0.4)
        veg += place(pp, (x, 0.0, z), r.uniform(0, 6.3), fit_inside(pp, sz, 0.35, 0.35, 0.25) if is_weed else r.uniform(2.5, 4.0))
    INFO['ph_well_%d.usd' % k] = write('ph_well_%d.usd' % k, [('vegetation_000/geo', 'vegetation', veg)], {'type': 'well_greens', 'kind': k})

# ---------------------------------------------------------------- lawn tiles (1 m square of grass blades)
# A flat procedural lawn reads as green carpet at robot eye height. These tiles are instanced (PointInstancer) on the
# strip of lawn next to sidewalks and park paths, where the robot's camera sees grass up close; further out the lawn
# material carries it. Procedural blades, not the scanned cards: one thin tapered triangle each (5-11 cm, leaning),
# normals straight up so they shade like the ground they grow from, the project's own 'lawn' material (MDL in Isaac,
# MaterialX in Karma) coloured per blade. No textures or cut-outs, ~2.5k triangles a tile. k = 0..2: thin .. thick.
def lawn_tile(fname, n, seed):
    r = np.random.default_rng(seed)
    base = np.c_[r.uniform(-0.5, 0.5, n), np.zeros(n), r.uniform(-0.5, 0.5, n)]
    h = r.uniform(0.05, 0.11, n) * np.where(r.random(n) < 0.06, 1.6, 1.0)              # a few long blades
    w = r.uniform(0.0035, 0.007, n)
    a = r.uniform(0, 2 * np.pi, n); side = np.c_[np.cos(a), np.zeros(n), np.sin(a)]
    lean = np.c_[-np.sin(a), np.zeros(n), np.cos(a)] * (r.uniform(-0.35, 0.35, n) * h)[:, None]
    tip = base + lean + np.c_[np.zeros(n), h, np.zeros(n)]
    P = np.stack([base - side * w[:, None] / 2, base + side * w[:, None] / 2, tip], 1).reshape(-1, 3)
    lush, deep, dry = np.array([0.105, 0.20, 0.045]), np.array([0.06, 0.13, 0.03]), np.array([0.28, 0.25, 0.11])
    t = r.random(n)[:, None]; cd = lush * (1 - t) + deep * t
    d = r.random(n) < 0.08; cd[d] = cd[d] * 0.4 + dry * 0.6                              # dry / straw blades
    st = Usd.Stage.CreateNew(os.path.join(PROPS, fname))
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.y); UsdGeom.SetStageMetersPerUnit(st, 1.0)
    root = UsdGeom.Xform.Define(st, '/prop'); st.SetDefaultPrim(root.GetPrim()); Usd.ModelAPI(root).SetKind(Kind.Tokens.component)
    UsdGeom.Xform.Define(st, '/prop/vegetation_000')
    m = UsdGeom.Mesh.Define(st, '/prop/vegetation_000/geo')
    m.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(P.astype(np.float32)))
    m.CreateFaceVertexCountsAttr(Vt.IntArray([3] * n)); m.CreateFaceVertexIndicesAttr(Vt.IntArray(list(range(3 * n))))
    m.CreateNormalsAttr(Vt.Vec3fArray([Gf.Vec3f(0, 1, 0)] * (3 * n))); m.SetNormalsInterpolation('faceVarying')
    m.CreateSubdivisionSchemeAttr('none'); m.CreateDoubleSidedAttr(True)
    m.CreateDisplayColorPrimvar(UsdGeom.Tokens.uniform).Set(Vt.Vec3fArray.FromNumpy(cd.astype(np.float32)))
    sub = UsdGeom.Subset.CreateGeomSubset(m, 'material_lawn', UsdGeom.Tokens.face, Vt.IntArray(list(range(n))), 'materialBind', UsdGeom.Tokens.partition)
    mat = UsdShade.Material.Define(st, '/prop/Looks/lawn'); sh = UsdShade.Shader.Define(st, '/prop/Looks/lawn/Shader')
    sh.SetSourceAsset(Sdf.AssetPath('../materials/mdl/lawn.mdl'), 'mdl'); sh.SetSourceAssetSubIdentifier('lawn', 'mdl')
    out = sh.CreateOutput('out', Sdf.ValueTypeNames.Token)
    for o in ('Surface', 'Displacement', 'Volume'): getattr(mat, 'Create%sOutput' % o)('mdl').ConnectToSource(out)
    UsdShade.MaterialBindingAPI.Apply(sub.GetPrim()).Bind(mat)
    vg = st.GetPrimAtPath('/prop/vegetation_000/geo')
    vg.AddAppliedSchema('SemanticsLabelsAPI:class'); vg.CreateAttribute('semantics:labels:class', Sdf.ValueTypeNames.TokenArray).Set(['vegetation'])
    st.GetRootLayer().Save()
    print('%-22s %6d tris' % (fname, n), flush=True)
    return {'type': 'lawn_tile', 'size': [1.0, float(h.max()), 1.0], 'tris': int(n)}
for k in range(3):
    f = 'ph_lawn_%d.usd' % k
    if os.path.exists(os.path.join(PROPS, f)): os.remove(os.path.join(PROPS, f))
    INFO[f] = lawn_tile(f, [1800, 2500, 3200][k], 300 + k)

json.dump(INFO, open(os.path.join(HERE, 'library', 'props', 'plant_kit.json'), 'w'), indent=1)
print(json.dumps({'assets': len(INFO), 'tris': sum(v['tris'] for v in INFO.values())}))

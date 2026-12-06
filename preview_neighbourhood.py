"""
preview_neighbourhood.py - quick 3D massing render of a neighbourhood plan (hython; in memory, never saves):

    hython preview_neighbourhood.py --seed 2 [--out render/neighbourhood/massing_2.exr] [--width 1280]

Loads SF_Neighbourhood_v1.hipnc, sets the seed, turns lots into simple house boxes (row houses 9-14 m tall,
pastel SF colours), parks green, the terrain grey, and renders a high three-quarter view in Karma.
"""
import argparse, math, os, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--out', default=None)
ap.add_argument('--width', type=int, default=1280)
a = ap.parse_args()
import hou
hou.hipFile.load(os.path.join(HERE, 'SF_Neighbourhood_v1.hipnc'), suppress_save_prompt=True, ignore_load_warnings=True)
geo = hou.node('/obj/sf_neighbourhood')
geo.node('NB_CONTROLS').parm('seed').set(a.seed)
S = geo.node('NB_CONTROLS').evalParm('size')

MASS = r'''
#include "nb_lib.h"
// detail wrangle: house boxes on lots, green parks, a terrain grid; everything coloured for the massing preview
float hx[] = detail(0, "hill_x"), hz[] = detail(0, "hill_z"), hh[] = detail(0, "hill_h"), hr[] = detail(0, "hill_r");
float tx = detail(0, "tilt_x"), tz = detail(0, "tilt_z");
vector pal[] = array({0.85,0.55,0.50},{0.52,0.66,0.82},{0.90,0.80,0.45},{0.58,0.74,0.56},{0.80,0.58,0.72},{0.93,0.90,0.82},{0.45,0.55,0.70});
for (int pr = 0; pr < nprimitives(0); pr++) {
    if (inprimgroup(0, "lots", pr) && prim(0, "proto", pr) < 0) {    // real library houses replace the boxes
        int pts[] = primpoints(0, pr);
        float base = 1e9;
        foreach (int p; pts) { vector P0 = point(0, "P", p); base = min(base, P0.y); }
        int hs = prim(0, "house_seed", pr);
        float H = 9 + 5 * rand(float(hs));
        int b[], t[];
        foreach (int p; pts) { vector P = point(0, "P", p); append(b, addpoint(0, set(P.x, base - 1.5, P.z))); append(t, addpoint(0, set(P.x, base + H, P.z))); }
        vector col = pal[int(rand(float(hs) + 3.5) * len(pal)) % len(pal)];
        int n = len(pts);
        for (int k = 0; k < n; k++) { int k1 = (k + 1) % n; int q = addprim(0, "poly", b[k], t[k], t[k1], b[k1]); setprimattrib(0, "Cd", q, col); }
        int top = addprim(0, "poly", t[3], t[2], t[1], t[0]); setprimattrib(0, "Cd", top, col * 0.85);
    }
}
// back-garden trees: a trunk and a lumpy crown per tree point (placeholder look; real tree assets come later)
for (int pt = 0; pt < npoints(0); pt++) {
    if (!inpointgroup(0, "trees", pt)) continue;
    vector P = point(0, "P", pt); float r = point(0, "pscale", pt), th = point(0, "tree_h", pt);
    int ts = point(0, "tree_seed", pt);
    // trunk
    int tb[], tt[];
    for (int k = 0; k < 6; k++) { float a = 2 * M_PI * k / 6; vector o = set(cos(a), 0, sin(a)) * r * 0.08;
        append(tb, addpoint(0, P + o)); append(tt, addpoint(0, P + o + set(0, th * 0.55, 0))); }
    for (int k = 0; k < 6; k++) { int q = addprim(0, "poly", tb[k], tt[k], tt[(k + 1) % 6], tb[(k + 1) % 6]); setprimattrib(0, "Cd", q, {0.32, 0.25, 0.2}); }
    // crown
    vector cc = P + set(0, th - r * 0.9, 0);
    vector g0 = {0.22, 0.36, 0.16}, g1 = {0.36, 0.46, 0.2}; float gt = rand(float(ts)); vector gc = lerp(g0, g1, gt);
    int nu = 10, nv = 7, ids2[];
    for (int j = 0; j <= nv; j++) for (int i = 0; i < nu; i++) {
        float t2 = M_PI * j / nv, ph = 2 * M_PI * i / nu, rr = r * (0.85 + 0.3 * rand(float(ts * 131 + j * 17 + i)));
        append(ids2, addpoint(0, cc + set(sin(t2) * cos(ph), cos(t2) * 0.85, sin(t2) * sin(ph)) * rr));
    }
    for (int j = 0; j < nv; j++) for (int i = 0; i < nu; i++) {
        int q = addprim(0, "poly", ids2[j * nu + i], ids2[(j + 1) * nu + i], ids2[(j + 1) * nu + (i + 1) % nu], ids2[j * nu + (i + 1) % nu]);
        setprimattrib(0, "Cd", q, gc);
    }
}
// terrain: a grid following the hills
int N = 120; float S = chf("size");
int ids[];
for (int j = 0; j <= N; j++) for (int i = 0; i <= N; i++) {
    float x = -S * 0.5 + S * i / N, z = -S * 0.5 + S * j / N;
    append(ids, addpoint(0, set(x, nb_height(x, z, hx, hz, hh, hr, tx, tz) - 0.3, z)));
}
// park outlines, to colour the draped ground green inside them (flat park polygons hide under the hills)
vector parkpts[]; int parkstart[], parkn[];
for (int pr = 0; pr < nprimitives(0); pr++) {
    if (!inprimgroup(0, "parks", pr)) continue;
    int pp[] = primpoints(0, pr);
    append(parkstart, len(parkpts)); append(parkn, len(pp));
    foreach (int p; pp) { vector P = point(0, "P", p); append(parkpts, P); }
}
for (int j = 0; j < N; j++) for (int i = 0; i < N; i++) {
    int q = addprim(0, "poly", ids[j * (N + 1) + i], ids[(j + 1) * (N + 1) + i], ids[(j + 1) * (N + 1) + i + 1], ids[j * (N + 1) + i + 1]);
    float cx = -S * 0.5 + S * (i + 0.5) / N, cz = -S * 0.5 + S * (j + 0.5) / N;
    int inpark = 0;
    for (int k = 0; k < len(parkstart) && !inpark; k++) {
        int pos = 0, neg = 0;
        for (int e = 0; e < parkn[k]; e++) {
            vector a = parkpts[parkstart[k] + e], b = parkpts[parkstart[k] + (e + 1) % parkn[k]];
            float cr = (b.x - a.x) * (cz - a.z) - (b.z - a.z) * (cx - a.x);
            if (cr > 0) pos = 1; else neg = 1;
        }
        if (!(pos && neg)) inpark = 1;
    }
    if (inpark) { setprimattrib(0, "Cd", q, {0.45, 0.66, 0.36}); continue; }
    setprimattrib(0, "Cd", q, {0.22, 0.22, 0.23});   // asphalt between the blocks
}
'''
w = geo.createNode('attribwrangle', 'massing')
w.setInput(0, geo.node('OUT_PLAN')); w.parm('class').set(0); w.parm('snippet').set(MASS)
ptg = w.parmTemplateGroup(); ptg.append(hou.FloatParmTemplate('size', 'size', 1)); w.setParmTemplateGroup(ptg)
w.parm('size').set(S)
col = geo.createNode('attribwrangle', 'colour_plan')    # blocks cream, parks green, lots hidden (boxes replace them)
col.setInput(0, w); col.parm('class').set(1)
col.parm('snippet').set('if (inprimgroup(0, "parks", @primnum)) v@Cd = {0.45, 0.66, 0.36};\n'
                        'else if (inprimgroup(0, "yards", @primnum)) v@Cd = {0.40, 0.58, 0.30};\n'
                        'else if (inprimgroup(0, "blocks", @primnum)) v@Cd = {0.80, 0.78, 0.72};\n'
                        'if (inprimgroup(0, "lots", @primnum) || inprimgroup(0, "road_avenue", @primnum) || inprimgroup(0, "road_contour", @primnum)) removeprim(0, @primnum, 1);\n'
                        'if (inprimgroup(0, "parks", @primnum) || inprimgroup(0, "blocks", @primnum)) { int pts[] = primpoints(0, @primnum); foreach (int p; pts) { vector P = point(0, "P", p); setpointattrib(0, "P", p, P + {0, 0.8, 0}); } }\n'
                        'if (inprimgroup(0, "yards", @primnum)) { int pts[] = primpoints(0, @primnum); foreach (int p; pts) { vector P = point(0, "P", p); setpointattrib(0, "P", p, P + {0, 0.9, 0}); } }\n')
nrm = geo.createNode('normal', 'nrm'); nrm.setInput(0, col)
mrg = geo.createNode('merge', 'with_houses'); mrg.setInput(0, nrm)
if geo.node('OUT_HOUSES'): mrg.setInput(1, geo.node('OUT_HOUSES'))
if geo.node('OUT_STREETS'):
    sc = geo.createNode('attribwrangle', 'colour_streets'); sc.setInput(0, geo.node('OUT_STREETS')); sc.parm('class').set(1)
    sc.parm('snippet').set('v@Cd = s@material == "sidewalk" ? {0.72, 0.71, 0.68} : (s@material == "granite" ? {0.55, 0.55, 0.53} : {0.16, 0.16, 0.17});')
    mrg.setInput(2, sc)
outm = geo.createNode('null', 'OUT_MASSING'); outm.setInput(0, mrg)

st = hou.node('/stage')
imp = st.createNode('sopimport'); imp.parm('soppath').set(outm.path())
mat = st.createNode('materiallibrary'); mat.setInput(0, imp)
mat.parm('matpathprefix').set('/mats/')
surf = mat.createNode('mtlxstandard_surface', 'cd')
gp = mat.createNode('mtlxgeompropvalue', 'gp'); gp.parm('signature').set('color3'); gp.parm('geomprop').set('displayColor')
surf.setInput(surf.inputIndex('base_color'), gp, 0); surf.parm('specular').set(0.1); surf.parm('specular_roughness').set(0.7)
asg = st.createNode('assignmaterial'); asg.setInput(0, mat)
asg.parm('primpattern1').set('/*')     # bind at the top: inherited into the instanced houses (never author inside an instance); asg.parm('matspecpath1').set('/mats/cd')
sun = st.createNode('distantlight::2.0'); sun.setInput(0, asg)
sun.parm('rx').set(-38); sun.parm('ry').set(-130); sun.parm('xn__inputsintensity_i0a').set(1.6)
dome = st.createNode('domelight::3.0'); dome.setInput(0, sun); dome.parm('xn__inputsintensity_i0a').set(0.45)
cam = st.createNode('camera'); cam.setInput(0, dome)
cam.parm('primpath').set('/cameras/massing')
dist = S * 0.62; yaw, pitch = 35.0, 34.0
cx = -math.sin(math.radians(yaw)) * math.cos(math.radians(pitch)) * dist
cz = math.cos(math.radians(yaw)) * math.cos(math.radians(pitch)) * dist
cy = math.sin(math.radians(pitch)) * dist + 45
cam.parmTuple('t').set((cx, cy, cz)); cam.parmTuple('r').set((-pitch, -yaw, 0))
cam.parm('focalLength').set(0.5 * 1.9); cam.parm('horizontalAperture').set(2.0955)
cam.parm('clippingRange1').set(1.0); cam.parm('clippingRange2').set(100000)
kr = st.createNode('karma'); kr.setInput(0, cam)
kr.parm('camera').set('/cameras/massing'); kr.parm('resolutionx').set(a.width); kr.parm('resolutiony').set(int(a.width * 9 / 16))
out = a.out or os.path.join(HERE, 'render', 'neighbourhood', 'massing_%d.exr' % a.seed)
os.makedirs(os.path.dirname(out), exist_ok=True)
kr.parm('picture').set(out)
if os.path.exists(out): os.remove(out)                     # a failed render must not leave the old image behind
for p in ('samplesperpixel', 'karma_samplesperpixel'):
    if kr.parm(p): kr.parm(p).set(16)
rop = kr.node('rop') if kr.node('rop') else None
(rop or kr).render(frame_range=(1, 1), verbose=False) if rop else kr.parm('execute').pressButton()
print(out, os.path.exists(out))

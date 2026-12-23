"""
street_kit.py - builds the street-prop library the neighbourhood dresses its streets with (hython; re-runnable):

    hython street_kit.py [--out library/props]

Same builders as the single street (street_build.vfl's car(), its hydrant and its three-bin set), each built once at
the origin, so the neighbourhood can place hundreds of them as references:
    car_k<kind>_c<colour>.bgeo.sc   kind 0 sedan, 1 hatchback, 2 SUV, 3 van; 6 SF-street colours. Forward +x, up +y,
                                    centred on the wheelbase, wheels on y = 0.  Object: car_000/geo
    hydrant_<n>.bgeo.sc             white body, blue or red bonnet (SF), base on y = 0.  Object: fire_hydrant_000/geo
    bins.bgeo.sc                    black / blue / green wheelie bins side by side along x, fronts facing +z, centred.
                                    Objects: trash_bin_000..002/geo
    planter_<k>.bgeo.sc             0 concrete box + shrubs, 1 painted wood box + flowers, 2 two round pots + spiky plants;
                                    along x, back on z = -0.2, base y = 0. Objects: planter_000/geo (+ /vegetation_000/geo)
    little_library_<c>.bgeo.sc      little free library (box of books on a post, glass door facing +z). little_free_library_000/geo
    park_bench.bgeo.sc              1.8 m bench facing -z (seat front), bench_000/geo
    props.json                      file -> {kind, size}
The car code is read from street_build.vfl at build time (between the "an oriented box" and "one arching blade"
comments), so both streets always share one car.
"""
import argparse, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--out', default=os.path.join(HERE, 'library', 'props'))
a = ap.parse_args()
import hou

src = open(os.path.join(HERE, 'street_build.vfl')).read()
i0, i1 = src.find('// an oriented box in a car'), src.find('// one arching blade')
if i0 < 0 or i1 < i0: raise SystemExit('car code markers not found in street_build.vfl')
CAR_CODE = src[i0:i1]

KIT = '#include "street_lib.h"\n' + CAR_CODE + r'''
int prop = chi("prop"), kind = chi("kind");
vector col = chv("colour");
if (prop == 0) {
    car({0, 0, 0}, {1, 0, 0}, {0, 1, 0}, {0, 0, 1}, kind, col, 0.0);
} else if (prop == 1) {                                             // SF hydrant: white body, coloured bonnet
    vector b = {0, 0, 0};
    cyl(b, 0.16, 0.16, 0.08, 12, "metal", {0.85, 0.84, 0.8});
    cyl(b + {0, 0.08, 0}, 0.12, 0.11, 0.5, 12, "metal", {0.88, 0.87, 0.83});
    cyl(b + {0, 0.58, 0}, 0.13, 0.05, 0.14, 12, "metal", col);
    hcyl(b + {0, 0.38, 0}, b + {0.2, 0.38, 0}, 0.045, 8, "metal", {0.88, 0.87, 0.83});
    hcyl(b + {0, 0.38, 0}, b + {-0.2, 0.38, 0}, 0.045, 8, "metal", {0.88, 0.87, 0.83});
    hcyl(b + {0, 0.3, 0}, b + {0, 0.3, 0.2}, 0.06, 8, "metal", {0.88, 0.87, 0.83});
} else if (prop == 2) {                                             // three wheelie bins (black / blue / green)
    vector bc[] = array({0.07, 0.07, 0.075}, {0.12, 0.32, 0.62}, {0.18, 0.42, 0.2});
    for (int q = 0; q < 3; q++) {
        float x = -0.96 + q * 0.64, y = 0;
        vector c = bc[q];
        lbox(set(x, y + 0.06, -0.34), set(x + 0.58, y + 0.98, 0.34), "garage", c);
        lbox(set(x - 0.02, y + 0.98, -0.38), set(x + 0.6, y + 1.03, 0.37), "garage", c * 0.8);
        lbox(set(x + 0.05, y + 0.93, -0.44), set(x + 0.53, y + 0.97, -0.36), "garage", c * 0.8);
        hcyl(set(x + 0.02, y + 0.09, -0.3), set(x + 0.1, y + 0.09, -0.3), 0.09, 10, "iron", {0.05, 0.05, 0.05});
        hcyl(set(x + 0.48, y + 0.09, -0.3), set(x + 0.56, y + 0.09, -0.3), 0.09, 10, "iron", {0.05, 0.05, 0.05});
    }
} else if (prop == 3) {                                             // front planters (SF: against the facade, on the sidewalk)
    if (kind == 0) {                                                // concrete box, clipped shrubs
        lbox({-0.8, 0, -0.225}, {0.8, 0.5, 0.225}, "concrete", {0.62, 0.6, 0.56});
        lbox({-0.74, 0.5, -0.17}, {0.74, 0.52, 0.17}, "soil", {0.22, 0.17, 0.12});
        for (int k = 0; k < 3; k++) blob_mesh(set(-0.52 + k * 0.52, 0.72, 0), 0.3 + 0.04 * rnd(k), 40 + k, "leaf", lerp({0.16, 0.3, 0.12}, {0.26, 0.4, 0.16}, rnd(k + 9)));
    } else if (kind == 1) {                                         // painted wooden box, flowers
        lbox({-0.6, 0, -0.2}, {0.6, 0.45, 0.2}, "trim", col);
        lbox({-0.62, 0.45, -0.22}, {0.62, 0.48, 0.22}, "trim", col * 0.85);
        lbox({-0.55, 0.47, -0.15}, {0.55, 0.49, 0.15}, "soil", {0.22, 0.17, 0.12});
        vector fl[] = array({0.85, 0.25, 0.45}, {0.95, 0.8, 0.2}, {0.95, 0.95, 0.9}, {0.6, 0.35, 0.75}, {0.95, 0.45, 0.2});
        for (int k = 0; k < 5; k++) blob_mesh(set(-0.45 + k * 0.225, 0.6, (rnd(k + 20) - 0.5) * 0.12), 0.13, 60 + k, "leaf", {0.2, 0.36, 0.14});
        for (int k = 0; k < 9; k++) blob_mesh(set(-0.5 + k * 0.125, 0.68 + 0.06 * rnd(k + 30), (rnd(k + 40) - 0.5) * 0.18), 0.06, 80 + k, "plant", fl[int(rnd(k + 50) * 4.999)]);
    } else {                                                        // two round pots, spiky plants (agave / phormium)
        for (int q = 0; q < 2; q++) {
            vector b = set(q ? 0.36 : -0.36, 0, 0);
            cyl(b, 0.24, 0.2, 0.5, 14, "concrete", q ? {0.55, 0.32, 0.22} : {0.3, 0.32, 0.34});
            cyl(b + {0, 0.47, 0}, 0.21, 0.21, 0.02, 14, "soil", {0.22, 0.17, 0.12});
            for (int l = 0; l < 13; l++) {
                float an = 2 * PI * (l + 0.3 * rnd(l + 100 * q)) / 13, up = radians(35 + 40 * rnd(l + 7 + 100 * q)), ln = 0.35 + 0.25 * rnd(l + 13 + 100 * q);
                vector d = set(cos(an) * cos(up), sin(up), sin(an) * cos(up)), sd = normalize(cross(d, {0, 1, 0})) * 0.045;
                vector r0 = b + {0, 0.5, 0}, tip = r0 + d * ln;
                vector P[] = array(r0 - sd, r0 + sd, tip);
                face(P, set(-d.x * d.y, 1 - d.y * d.y, -d.z * d.y), "leaf", lerp({0.24, 0.38, 0.3}, {0.36, 0.46, 0.34}, rnd(l + 60 + 100 * q)));
            }
        }
    }
} else if (prop == 5) {                                             // park bench: wood slats on two cast-iron frames, 1.8 m
    for (int sg = -1; sg <= 1; sg += 2) {
        float x = sg * 0.75;
        lbox(set(x - 0.03, 0, -0.25), set(x + 0.03, 0.45, -0.19), "iron", {0.05, 0.06, 0.05});      // front leg
        lbox(set(x - 0.03, 0, 0.17), set(x + 0.03, 0.82, 0.23), "iron", {0.05, 0.06, 0.05});        // back leg + back post
        lbox(set(x - 0.03, 0.4, -0.25), set(x + 0.03, 0.45, 0.23), "iron", {0.05, 0.06, 0.05});     // seat rail
        lbox(set(x - 0.03, 0.6, -0.24), set(x + 0.03, 0.64, 0.02), "iron", {0.05, 0.06, 0.05});     // arm
    }
    for (int k = 0; k < 4; k++) lbox(set(-0.9, 0.45, -0.24 + k * 0.11), set(0.9, 0.48, -0.16 + k * 0.11), "trim", {0.42, 0.28, 0.16});
    for (int k = 0; k < 3; k++) lbox(set(-0.9, 0.55 + k * 0.1, 0.2), set(0.9, 0.62 + k * 0.1, 0.225), "trim", {0.42, 0.28, 0.16});
} else {                                                            // little free library: a small house of books on a post
    lbox({-0.045, 0, -0.045}, {0.045, 1.12, 0.045}, "trim", col * 0.8);
    lbox({-0.3, 1.1, -0.22}, {0.3, 1.58, 0.2}, "trim", col);
    for (int sgn = -1; sgn <= 1; sgn += 2) {                         // gable roof, a little overhang
        vector P[] = array(set(0, 1.84, -0.26), set(0, 1.84, 0.26), set(sgn * 0.36, 1.55, 0.26), set(sgn * 0.36, 1.55, -0.26));
        face(P, set(sgn * 0.6, 1, 0), "roof", {0.28, 0.25, 0.24});
    }
    vector G[] = array(set(-0.3, 1.58, 0.2), set(0.3, 1.58, 0.2), set(0, 1.84, 0.2));      // front gable
    face(G, {0, 0, 1}, "trim", col);
    vector Gb[] = array(set(-0.3, 1.58, -0.22), set(0, 1.84, -0.22), set(0.3, 1.58, -0.22));
    face(Gb, {0, 0, -1}, "trim", col);
    lbox({-0.25, 1.15, 0.2}, {0.25, 1.53, 0.215}, "glass", {0.8, 0.85, 0.9});                    // glass door
    lbox({-0.24, 1.33, -0.18}, {0.24, 1.345, 0.18}, "trim", col * 0.7);                          // shelf
    vector bk[] = array({0.55, 0.12, 0.1}, {0.12, 0.25, 0.5}, {0.85, 0.75, 0.3}, {0.15, 0.4, 0.22}, {0.9, 0.9, 0.85}, {0.4, 0.2, 0.45});
    float x = -0.23;
    for (int k = 0; k < 16 && x < 0.22; k++) {                       // books on the two shelves
        float w = 0.025 + 0.02 * rnd(k), hh = 0.12 + 0.05 * rnd(k + 30), y0 = k < 8 ? 1.16 : 1.35;
        if (k == 8) x = -0.23;
        lbox(set(x, y0, -0.12), set(x + w, y0 + hh, 0.1), "trim", bk[int(rnd(k + 60) * 5.999)]);
        x += w + 0.004;
    }
}
'''
# object paths in their own node (a detail wrangle cannot loop over the prims it is still creating); relative paths,
# so the asset can be referenced anywhere
REL = ('int p = chi("../kit/prop");\n'
       'int bin = clamp(int(floor((v@P.x + 0.96) / 0.64)), 0, 2);    // which of the three bins (by position along x)\n'
       's@path = p == 0 ? "car_000/geo" : (p == 1 ? "fire_hydrant_000/geo" : sprintf("trash_bin_%03d/geo", bin));\n'
       'i@semantic_id = p == 0 ? 17 : (p == 1 ? 19 : 18);\n'
       'if (p == 3) { int veg = s@material == "leaf" || s@material == "plant"; s@path = veg ? "planter_000/vegetation_000/geo" : "planter_000/geo"; i@semantic_id = veg ? 13 : 35; }\n'
       'if (p == 4) { s@path = "little_free_library_000/geo"; i@semantic_id = 36; }\n'
       'if (p == 5) { s@path = "bench_000/geo"; i@semantic_id = 37; }')

hou.hipFile.clear(suppress_save_prompt=True)
g = hou.node('/obj').createNode('geo', 'street_kit')
kit = g.createNode('attribwrangle', 'kit'); kit.parm('class').set(0); kit.parm('snippet').set(KIT)
ptg = kit.parmTemplateGroup()
for nm in ('prop', 'kind', 'seed'): ptg.append(hou.IntParmTemplate(nm, nm, 1))
for nm in ('slope', 'xcentre'): ptg.append(hou.FloatParmTemplate(nm, nm, 1))
ptg.append(hou.FloatParmTemplate('colour', 'colour', 3))
kit.setParmTemplateGroup(ptg)
rel = g.createNode('attribwrangle', 'rel'); rel.setInput(0, kit); rel.parm('class').set(1); rel.parm('snippet').set(REL)
os.makedirs(a.out, exist_ok=True)
CAR_COLOURS = [(0.92, 0.92, 0.9), (0.08, 0.08, 0.09), (0.62, 0.63, 0.65), (0.34, 0.35, 0.37), (0.12, 0.2, 0.36), (0.62, 0.1, 0.09)]
index = {}
def build(fname, prop, kind=0, colour=(1, 1, 1), info=None):
    kit.parm('prop').set(prop); kit.parm('kind').set(kind); kit.parmTuple('colour').set(colour)
    geo = rel.geometry()
    if rel.errors() or kit.errors(): raise SystemExit('%s: %s %s' % (fname, kit.errors(), rel.errors()))
    geo.saveToFile(os.path.join(a.out, fname))
    bb = geo.boundingBox()
    index[fname] = dict(info or {}, size=[round(v, 3) for v in bb.sizevec()], prims=len(geo.prims()))
for k in range(4):
    for c, col in enumerate(CAR_COLOURS):
        build('car_k%d_c%d.bgeo.sc' % (k, c), 0, k, col, {'type': 'car', 'kind': k, 'colour': c})
for n, col in enumerate([(0.2, 0.35, 0.7), (0.75, 0.15, 0.12)]):
    build('hydrant_%d.bgeo.sc' % n, 1, 0, col, {'type': 'hydrant'})
build('bins.bgeo.sc', 2, 0, (1, 1, 1), {'type': 'bins'})
PLANTER_COLS = [(0.2, 0.32, 0.26), (0.55, 0.15, 0.12), (0.85, 0.82, 0.74)]                  # wooden box paint
for k in range(3):
    build('planter_%d.bgeo.sc' % k, 3, k, PLANTER_COLS[k], {'type': 'planter', 'kind': k})
LFL_COLS = [(0.2, 0.36, 0.55), (0.72, 0.2, 0.16), (0.9, 0.78, 0.35), (0.3, 0.45, 0.3)]
for c, col in enumerate(LFL_COLS):
    build('little_library_%d.bgeo.sc' % c, 4, 0, col, {'type': 'little_free_library'})
build('park_bench.bgeo.sc', 5, 0, (1, 1, 1), {'type': 'bench'})
json.dump(index, open(os.path.join(a.out, 'props.json'), 'w'), indent=1)
print(json.dumps({'props': len(index), 'car_sizes': {k: v['size'] for k, v in index.items() if k.endswith('_c0.bgeo.sc')}}))

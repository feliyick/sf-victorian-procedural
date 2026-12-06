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
} else {                                                            // three wheelie bins (black / blue / green)
    vector bc[] = array({0.07, 0.07, 0.075}, {0.12, 0.32, 0.62}, {0.18, 0.42, 0.2});
    for (int q = 0; q < 3; q++) {
        int n0 = nprimitives(0);
        float x = -0.96 + q * 0.64, y = 0;
        vector c = bc[q];
        lbox(set(x, y + 0.06, -0.34), set(x + 0.58, y + 0.98, 0.34), "garage", c);
        lbox(set(x - 0.02, y + 0.98, -0.38), set(x + 0.6, y + 1.03, 0.37), "garage", c * 0.8);
        lbox(set(x + 0.05, y + 0.93, -0.44), set(x + 0.53, y + 0.97, -0.36), "garage", c * 0.8);
        hcyl(set(x + 0.02, y + 0.09, -0.3), set(x + 0.1, y + 0.09, -0.3), 0.09, 10, "iron", {0.05, 0.05, 0.05});
        hcyl(set(x + 0.48, y + 0.09, -0.3), set(x + 0.56, y + 0.09, -0.3), 0.09, 10, "iron", {0.05, 0.05, 0.05});
        for (int pr = n0; pr < nprimitives(0); pr++) setprimattrib(0, "bin", pr, q + 1);
    }
}
'''
# object paths in their own node (a detail wrangle cannot loop over the prims it is still creating); relative paths,
# so the asset can be referenced anywhere
REL = ('int p = chi("../kit/prop");\n'
       's@path = p == 0 ? "car_000/geo" : (p == 1 ? "fire_hydrant_000/geo" : sprintf("trash_bin_%03d/geo", i@bin - 1));\n'
       'i@semantic_id = p == 0 ? 17 : (p == 1 ? 19 : 18);')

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
json.dump(index, open(os.path.join(a.out, 'props.json'), 'w'), indent=1)
print(json.dumps({'props': len(index), 'car_sizes': {k: v['size'] for k, v in index.items() if k.endswith('_c0.bgeo.sc')}}))

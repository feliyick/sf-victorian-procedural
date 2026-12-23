"""
lod_kit.py - light copies of our own houses for the distant city (hython; re-runnable).

    hython lod_kit.py [--n 24] [--keep 0.35]

From library/houses (the no-stairs _ns version of each design) it keeps the shell - walls, bays, window frames, roof,
cornice, garage and door - and drops what nobody sees from 150 m+: curtains / blinds / rooms (windows become dark
glass), house numbers, doorbells, roof ornament. PolyReduce then keeps --keep of the triangles.
nb_backdrop.vfl lines them up along the distant city's streets (within lod_r of the map; boxes beyond), and the
export instances them (one prototype per design, a PointInstancer at /World/content/backdrop/houses).

    library/houses_lod/lod_<k>.bgeo.sc     same frame as the library house (x 0..W, facade at z = front_z facing +z)
    library/houses_lod/lod.json            [{file, W, D, front_z, src, prims}]
"""
import argparse, json, os
import hou
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'library', 'houses')
OUT = os.path.join(HERE, 'library', 'houses_lod')
ap = argparse.ArgumentParser()
ap.add_argument('--n', type=int, default=24)
ap.add_argument('--keep', type=float, default=0.35)
a = ap.parse_args()
os.makedirs(OUT, exist_ok=True)

lib = [e for e in json.load(open(os.path.join(LIB, 'library.json'))) if e.get('file_ns') and os.path.exists(os.path.join(LIB, e['file_ns']))]
lib.sort(key=lambda e: (e['shape'], e['palette'], e['seed']))
step = max(1, len(lib) // a.n)
pick = lib[::step][:a.n]                                           # spread over shapes and palettes

geo = hou.node('/obj').createNode('geo', 'lod_kit')
fl = geo.createNode('file');
strip = geo.createNode('attribwrangle', 'strip'); strip.setInput(0, fl); strip.parm('class').set(1)
strip.parm('snippet').set(r'''
string m = s@material, p = s@path;
if (m == "curtain" || m == "room" || find(p, "house_number") >= 0 || find(p, "doorbell") >= 0 || find(p, "ornament") >= 0) {
    removeprim(0, @primnum, 1); return; }
if (m == "glass") s@material = "glass_dark";                      // no room behind it any more
s@path = "geo";
''')
clean = geo.createNode('clean'); clean.setInput(0, strip)
if clean.parm('fusepts'): clean.parm('fusepts').set(1)
red = geo.createNode('polyreduce::2.0'); red.setInput(0, clean)
red.parm('percentage').set(a.keep * 100)
for nm, v in (('keepedges', 1), ('preserveedges', 1)):
    if red.parm(nm): red.parm(nm).set(v)
attrs = geo.createNode('attribdelete'); attrs.setInput(0, red)
attrs.parm('primdel').set('* ^material ^Cd ^semantic_id ^path ^base_brick ^base_top ^glow_t ^lit')
attrs.parm('ptdel').set('* ^P ^N ^Cd'); attrs.parm('vtxdel').set('* ^N')
rear = geo.createNode('attribwrangle', 'rear_windows'); rear.setInput(0, attrs); rear.parm('class').set(0)
rear.parm('snippet').set(r'''
function void quadz(vector a; float w, h, z; string mat; vector cd) {
    int p0 = addpoint(0, set(a.x, a.y, z)), p1 = addpoint(0, set(a.x + w, a.y, z));
    int p2 = addpoint(0, set(a.x + w, a.y + h, z)), p3 = addpoint(0, set(a.x, a.y + h, z));
    int q = addprim(0, "poly", p0, p1, p2, p3);                     // seen from -z (behind the house)
    setprimattrib(0, "material", q, mat); setprimattrib(0, "Cd", q, cd); setprimattrib(0, "path", q, "geo");
    setprimattrib(0, "semantic_id", q, 2);
}
// the library designs are detailed on the street side only: from a hill you see the distant rows from behind as blank
// boxes. A grid of framed dark windows on the back wall (SF rears: sashes on every floor), over the wall's own colour.
vector bmin, bmax; getbbox(0, bmin, bmax);
float zb = bmin.z, top = bmin.y; vector wallc = {0.6, 0.6, 0.6}; int nw = 0;
for (int pr = 0; pr < nprimitives(0); pr++) {
    vector c = prim(0, "P", pr);
    string m = prim(0, "material", pr);
    if (c.z < zb + 0.6 && m == "siding") {
        int pts[] = primpoints(0, pr);
        foreach (int p; pts) { vector P = point(0, "P", p); top = max(top, P.y); }
        vector cd = prim(0, "Cd", pr); wallc = cd; nw++;
    }
}
if (nw == 0) top = bmin.y + (bmax.y - bmin.y) * 0.75;
int nf = int((top - 1.0) / 3.0);
float W = bmax.x - bmin.x;
int nc = max(1, int((W - 0.8) / 2.6));
for (int f = 0; f < nf && f < 5; f++) for (int c = 0; c < nc; c++) {
    float x = bmin.x + (W - nc * 2.6) * 0.5 + c * 2.6 + 0.75, y = 1.1 + f * 3.0;
    if (y + 1.7 > top - 0.3) continue;
    quadz(set(x, y, 0), 1.1, 1.7, zb - 0.015, "trim", pow({0.88, 0.87, 0.84}, 2.2));
    quadz(set(x + 0.1, y + 0.1, 0), 0.9, 1.5, zb - 0.025, "glass_dark", pow({0.1, 0.11, 0.12}, 2.2));
}
''')
out = []
for k, e in enumerate(pick):
    fl.parm('file').set(os.path.join(LIB, e['file_ns']))
    g = rear.geometry()
    if g is None or not g.prims(): raise SystemExit('LOD %d empty: %s %s' % (k, e['file_ns'], attrs.errors() or red.errors()))
    f = 'lod_%02d.bgeo.sc' % k
    g.saveToFile(os.path.join(OUT, f))
    src_n = len(fl.geometry().prims())
    out.append(dict(file=f, W=e['W'], D=e['D'], front_z=e['front_z'], src=e['file_ns'], prims=len(g.prims()), src_prims=src_n))
    print('%s  %6d -> %5d prims  W %.1f  (%s)' % (f, src_n, len(g.prims()), e['W'], e['file_ns']), flush=True)
json.dump(out, open(os.path.join(OUT, 'lod.json'), 'w'), indent=1)
print(json.dumps({'lods': len(out), 'mean_prims': round(sum(o['prims'] for o in out) / len(out))}))

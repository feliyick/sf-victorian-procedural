"""
car_kit.py - realistic parked cars for the neighbourhood from licence-clean library models (hython; re-runnable).

    hython car_kit.py [--only 0,3] [--sheet render/review/cars/lineup.png]

Source models: third_party/cars/src/<uid>.glb (Objaverse / Sketchfab, CC BY 4.0, credits in third_party/cars/CREDITS.md).
Each model is turned into the same prop format street_kit.py makes (forward +x, up +y, centred, wheels on y = 0,
object car_000/geo), with domain randomisation baked per variant:

    library/props/car_m<model>_c<slot>.bgeo.sc     model 0..8, slot 0..7: paint colour (US fleet colour shares:
                                                   white / black most common, then grey, silver, blue, red) and a
                                                   dirt level (grime on the lower body + wheels)
    library/props/cars.json                        per model: name, length, street weight, credits

Materials stay the project's own (no textures, nothing new for Karma or Isaac): every glTF material is mapped to a role
    paint -> car_paint (soft clear coat, colour from Cd)   glass -> glass_dark   tyre / plastic / interior -> car_plastic (v23)
    chrome / bright metal / lights -> metal
and its glTF colour (baseColor factor x texture, sampled per vertex) is baked into Cd, then averaged to one colour per face.
street_dress.vfl picks a model by weight (spare parms car_len / car_w, set by build_neighbourhood.py from cars.json).
"""
import argparse, json, math, os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'third_party', 'cars', 'src')
OUT = os.path.join(HERE, 'library', 'props')

# model table: real length (m), how common on an SF street (weight), the paint material(s), forward flip if the model
# faces -x after the length is laid along x. Credits: Sketchfab model pages (CC BY 4.0).
CARS = [
    dict(uid='3a602469d7874d1397efa67182198705', name='Tesla Model 3', author='wintrez', L=4.69, w=1.4, paint=['carpaint']),
    dict(uid='54c227442c4b42dfbaa25e474ad9d736', name='2018 Honda Accord', author='roflowhale', L=4.88, w=1.0, paint=[], baked=['material_0']),   # one textured material: keep its own colours
    dict(uid='4e261bd2d93a438ebdabf8cc6b41cf58', name='Nissan Sentra B17', author='Davidson (a0930582398)', L=4.62, w=1.0, paint=['wire_008008136_3'], flip=1),
    dict(uid='55aa80115ee04aa79c802f3baf454326', name='Chevrolet Malibu Premier 2022', author='Type_S', L=4.93, w=0.8, paint=['malibupaint']),
    dict(uid='b9604dd71c6546ec842702682019492a', name='Honda Civic Type R -98', author='tiedtke', L=4.18, w=1.0, paint=['Body_MAT']),
    dict(uid='7674a3bd168a451daf73fc0a33d39589', name='2015 Hyundai Tucson', author='razor24', L=4.48, w=1.0, paint=['varnish']),
    dict(uid='f15205a444fb42f7a2ebf6765a36026a', name='Kia Sportage (SL 2011-2014)', author='farhad.Guli', L=4.44, w=0.9, paint=['ethihad_gold']),
    dict(uid='10f799e0228d4720837b10746fb7669b', name='Volvo XC90', author='Staks (staks.ru)', L=4.95, w=0.8, paint=['OSNOVA'], flip=1),
    dict(uid='5b3898052ca64641ab1857a638551039', name='Dodge Ram 1500', author='David_Holiday', L=5.82, w=0.35, paint=['Base']),
]
# 8 slots per model (picked uniformly by street_dress): white x2, black x2, grey, silver, blue / green / beige, red / maroon
# ~ US fleet shares (white ~25 %, black ~22 %, grey ~18 %, silver ~12 %, blue ~9 %, red ~8 %). sRGB.
SLOTS = [(0.93, 0.93, 0.92), (0.86, 0.86, 0.83), (0.035, 0.035, 0.04), (0.07, 0.075, 0.085), (0.32, 0.33, 0.34),
         (0.64, 0.65, 0.66), None, None]
ALT6 = [(0.10, 0.19, 0.38), (0.14, 0.25, 0.20), (0.45, 0.38, 0.29), (0.06, 0.10, 0.22)]     # blue, green, beige, navy
ALT7 = [(0.55, 0.05, 0.05), (0.32, 0.05, 0.07), (0.62, 0.12, 0.06)]                         # red, maroon, orange-red
POLY_TARGET = 90000


def unpack(glb, texdir):
    """the GLB's materials (baseColor factor, texture written to texdir, metallic, alpha)"""
    os.makedirs(texdir, exist_ok=True)
    f = open(glb, 'rb').read()
    L = struct.unpack('<I', f[12:16])[0]; j = json.loads(f[20:20 + L])
    off = 20 + L; binL = struct.unpack('<I', f[off:off + 4])[0]; binc = f[off + 8:off + 8 + binL]
    imgs = []
    for i, im in enumerate(j.get('images', [])):
        if 'bufferView' not in im: imgs.append(''); continue
        bv = j['bufferViews'][im['bufferView']]; data = binc[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]
        p = os.path.join(texdir, 'img%d%s' % (i, '.png' if data[:4] == b'\x89PNG' else '.jpg'))
        if not os.path.exists(p): open(p, 'wb').write(data)
        imgs.append(p)
    def tex(t):
        if not t: return ''
        s = j['textures'][t['index']].get('source'); return imgs[s] if s is not None else ''
    out = {}
    for i, m in enumerate(j.get('materials', [])):
        pbr = m.get('pbrMetallicRoughness', {})
        out[m.get('name') or 'mat%d' % i] = dict(factor=[float(x) for x in pbr.get('baseColorFactor', [1, 1, 1, 1])],
                                                 tex=tex(pbr.get('baseColorTexture')), metallic=float(pbr.get('metallicFactor', 1.0)),
                                                 alpha=m.get('alphaMode', 'OPAQUE'))
    return out


BAKED = set()
def role(name, m, paint):
    n = name.lower(); f = m['factor']; lum = 0.3 * f[0] + 0.6 * f[1] + 0.1 * f[2]
    if name in paint: return 'paint'
    if name in BAKED: return 'baked'
    if re.search(r'light|lamp|hl_|brake|tail|indicator|signal|reflector', n): return 'light'
    if re.search(r'glass|window|windshield|skl', n) or m['alpha'] == 'BLEND': return 'glass'
    if re.search(r'tire|tyre|rubber', n): return 'tyre'
    if re.search(r'chrome|silver|rim|mirror|alu|metal', n) and (lum > 0.25 or m['tex']): return 'chrome'
    # a textured material's metallic factor is usually a baked atlas (body + trim), not chrome: only untextured parts
    return 'chrome' if m['metallic'] > 0.5 and lum > 0.25 and not m['tex'] else 'plastic'


BAKE = r'''
// vertex colour: glTF baseColor (factor x texture) for everything; paint = the slot colour, shaded by the paint
// texture's own light / dark detail (panel lines); dirt: grime on the lower body and the wheels
string t = prim(0, "tex", @primnum); string r = prim(0, "role", @primnum);
vector f = prim(0, "fac", @primnum);
vector c = f;
if (t != "") c *= vector(texture(t, v@uv.x, v@uv.y));
vector paint = pow(chv("paint"), 2.2);
if (r == "paint") {
    float l = t != "" ? luminance(vector(texture(t, v@uv.x, v@uv.y))) / max(chf("paint_lum"), 0.05) : 1.0;
    c = paint * clamp(l, 0.35, 1.1);
}
if (r == "glass") c = {0.01, 0.011, 0.012};
if (r == "tyre") c = {0.025, 0.025, 0.026};
float H = chf("height");
vector P = point(0, "P", vertexpoint(0, @vtxnum));
float low = 1.0 - smooth(0.06, 0.5, P.y / H);
float d = chf("dirt") * low * (0.55 + 0.45 * noise(P * 2.7 + chf("seed")));
if (r == "paint" || r == "chrome" || r == "tyre" || r == "plastic")
    c = lerp(c, c * 0.6 + {0.10, 0.085, 0.065} * 0.5, clamp(d, 0, 1));
v@Cd = c;
'''


def build(idx, cars_json, sheet_geo=None):
    import hou
    car = CARS[idx]
    glb = os.path.join(SRC, car['uid'] + '.glb')
    mats = unpack(glb, os.path.join(HERE, 'third_party', 'cars', 'tex', car['uid']))
    g = hou.node('/obj').createNode('geo', 'car_%d' % idx)
    n = g.createNode('gltf'); n.parm('filename').set(glb); n.parm('materialassigns').set(1)
    src = n.geometry()
    if src is None or n.errors(): raise SystemExit('%s: %s' % (car['name'], n.errors()))
    # ---- frame: length along x, up y, real length, wheels on y = 0 (computed on the full-res mesh)
    bb = src.boundingBox(); sz = bb.sizevec(); c = bb.center()
    along_z = sz[2] > sz[0]
    s = car['L'] / max(sz[0], sz[2])
    xf = g.createNode('xform', 'frame'); xf.setInput(0, n)
    xf.parmTuple('t').set((-c[0] * s, -bb.minvec()[1] * s, -c[2] * s)); xf.parm('scale').set(s)
    rot = g.createNode('xform', 'face_x'); rot.setInput(0, xf)
    rot.parm('ry').set((90 if along_z else 0) + (180 if car.get('flip') else 0))
    # ---- fewer polygons (a street holds ~250 cars), keeping uv seams for the bake
    red = g.createNode('polyreduce::2.0', 'reduce'); red.setInput(0, rot)
    npr = len(src.prims())
    red.parm('percentage').set(min(100.0, 100.0 * POLY_TARGET / max(npr, 1)))
    red.parm('seamattribs').set('uv shop_materialpath')
    # ---- roles + glTF colour per primitive
    py = g.createNode('python', 'roles'); py.setInput(0, red)
    BAKED.clear(); BAKED.update(car.get('baked', []))
    meta = {k: dict(v, role=role(k, v, car['paint'])) for k, v in mats.items()}
    py.parm('python').set('''
import hou, json
geo = hou.pwd().geometry(); M = json.loads(%r)
geo.addAttrib(hou.attribType.Prim, "tex", ""); geo.addAttrib(hou.attribType.Prim, "role", "")
geo.addAttrib(hou.attribType.Prim, "fac", (1.0, 1.0, 1.0))
tx, rl, fc = [], [], []
for p in geo.prims():
    m = M.get(p.attribValue("shop_materialpath").split("/")[-1], {"tex": "", "role": "plastic", "factor": [0.05, 0.05, 0.05, 1]})
    tx.append(m["tex"]); rl.append(m["role"]); fc += m["factor"][:3]
geo.setPrimStringAttribValues("tex", tx); geo.setPrimStringAttribValues("role", rl); geo.setPrimFloatAttribValues("fac", fc)
''' % json.dumps(meta))
    # mean texture luminance of the paint (so a white body texture with panel lines keeps the slot colour)
    lum = g.createNode('attribwrangle', 'paint_lum'); lum.setInput(0, py); lum.parm('class').set(0)
    lum.parm('snippet').set('float s = 0; int n = 0;\nfor (int pr = 0; pr < nprimitives(0) && n < 4000; pr += 7) {\n'
                            '  if (prim(0, "role", pr) != "paint") continue; string t = prim(0, "tex", pr); if (t == "") continue;\n'
                            '  int vx = primvertex(0, pr, 0); vector uv = vertex(0, "uv", vx); s += luminance(vector(texture(t, uv.x, uv.y))); n++; }\n'
                            'f@paint_lum = n ? s / n : 1.0;')
    plum = lum.geometry().attribValue('paint_lum')
    bk = g.createNode('attribwrangle', 'bake'); bk.setInput(0, py); bk.parm('class').set(3); bk.parm('snippet').set(BAKE)
    ptg = bk.parmTemplateGroup()
    for nm, nc in (('paint', 3), ('paint_lum', 1), ('dirt', 1), ('height', 1), ('seed', 1)):
        ptg.append(hou.FloatParmTemplate(nm, nm, nc))
    bk.setParmTemplateGroup(ptg)
    bk.parm('paint_lum').set(plum)
    H = rot.geometry().boundingBox().sizevec()[1]; bk.parm('height').set(H)
    fin = g.createNode('attribwrangle', 'tidy'); fin.setInput(0, bk); fin.parm('class').set(1)
    fin.parm('snippet').set('string r = s@role;\n'
                            's@material = (r == "paint" || r == "baked") ? "car_paint" : (r == "glass" ? "glass_dark" : '
                            '((r == "chrome" || r == "light") ? "metal" : "car_plastic"));\n'
                            'i@semantic_id = 17; s@paint = "street"; s@path = "car_000/geo";')
    clean = g.createNode('attribdelete', 'clean'); clean.setInput(0, fin)
    clean.parm('primdel').set('tex role fac shop_materialpath name'); clean.parm('vtxdel').set('uv tangentu')
    # one colour per face (mean of its corners), like every other prop: Isaac RTX reads a faceVarying displayColor by
    # point number, so per-corner colours land on the wrong faces (black / white camouflage on the body panels)
    uni = g.createNode('attribpromote', 'cd_per_face'); uni.setInput(0, clean)
    uni.parm('inname').set('Cd'); uni.parm('inclass').set(3); uni.parm('outclass').set(1); uni.parm('method').set(2)
    # metal (rims, chrome, lamps) and plastic trim no brighter than silver (linear 0.35): some models ship white-painted
    # rims (the Volvo) or stray white / cyan trim, which read as glowing white at street level
    sil = g.createNode('attribwrangle', 'metal_silver'); sil.setInput(0, uni); sil.parm('class').set(1)
    sil.parm('snippet').set('if (s@material == "metal" || s@material == "car_plastic") { float l = luminance(v@Cd); if (l > 0.35) v@Cd *= 0.35 / l; }\n'
                            '// plastic trim is black / grey: stray teal and orange source colours read as painted lines in Isaac\n'
                            'if (s@material == "car_plastic") v@Cd = lerp(v@Cd, set(1, 1, 1) * luminance(v@Cd), 0.9);')
    uni = sil
    clean = uni
    # keep only the outer shell: a face goes if none of 96 rays from it escapes the car, or if another surface lies
    # within 6 mm on its outer side. Inner door skins and doubled
    # body layers a few mm behind the paint z-fight in Isaac's realtime renderer (blocky black / white camouflage);
    # Karma ray-traces the nearest hit and never showed them. The cabin behind the dark glass goes too.
    shell = g.createNode('attribwrangle', 'outer_shell'); shell.setInput(0, uni); shell.setInput(1, uni)
    shell.parm('class').set(1)
    shell.parm('snippet').set('''
// rays from the face: count escapes on each side of it (front = along the normal)
vector n = prim_normal(0, @primnum, 0.33, 0.33);
int esc_f = 0, esc_b = 0;
for (int i = 0; i < 96; i++) {
    vector2 u = set(float(rand(i * 2.17 + 0.5)), float(rand(i * 5.31 + 1.7)));
    vector d = sample_direction_uniform(u);
    vector pos, uvw;
    // start 7 mm out, past a coincident layer (that pair is handled below)
    if (intersect(1, v@P + d * 0.007, d * 20.0, pos, uvw) < 0) { if (dot(d, n) > 0) esc_f++; else esc_b++; }
}
if (esc_f + esc_b == 0) { removeprim(0, @primnum, 1); return; }      // hidden inside the car
// covered: another surface within 6 mm on the outside of this face (a doubled layer that would z-fight)
vector o = esc_f >= esc_b ? n : -n;
i@flip = esc_b > esc_f;      // faces the inside of the car: reversed below so every kept face points out
// tested at 4 points over the face (near each corner and the centre): a big triangle under a layer with gaps
// is only partly covered and has to stay
vector2 at[] = array(set(0.1, 0.1), set(0.8, 0.1), set(0.1, 0.8), set(0.33, 0.33));
int covered = 1, h = -1, mutual = 1;
for (int k = 0; k < 4 && covered; k++) {
    vector q = primuv(0, "P", @primnum, set(at[k].x, at[k].y, 0));
    vector pos, uvw;
    int hk = intersect(1, q + o * 1e-4, o * 0.006, pos, uvw);
    if (hk < 0) { covered = 0; break; }
    h = hk;
    // two layers that cover each other (near-coincident)?
    vector pos2, uvw2;
    if (intersect(1, pos + o * 1e-4, o * 0.006, pos2, uvw2) != @primnum) mutual = 0;
}
if (covered) {
    // near-coincident pair: keep exactly one, the paint if only one is paint, else the lower prim number
    int me_p = s@material == "car_paint", it_p = prim(1, "material", h) == "car_paint";
    int keep = mutual && (me_p != it_p ? me_p : @primnum < h);
    if (!keep) removeprim(0, @primnum, 1);
}
''')
    # every kept face points outward, then our own normals with hard edges kept (45 degree cusp). The glTF normals of
    # inward-wound panels shaded black / white in Isaac RTX, and renderer-computed normals smeared light across sharp
    # lips (white patches inside the wheel arches).
    rev = g.createNode('reverse', 'face_out'); rev.setInput(0, shell); rev.parm('group').set('@flip==1')
    nrm = g.createNode('normal', 'hard_edges'); nrm.setInput(0, rev)
    nrm.parm('type').set(1); nrm.parm('cuspangle').set(45.0)
    tidy = g.createNode('attribdelete', 'drop_flip'); tidy.setInput(0, nrm); tidy.parm('primdel').set('flip')
    shell = tidy
    clean = shell
    # every paint slot of a model had byte-identical points: Isaac RTX shared them between the 8 files and showed
    # whole panels in a sibling's colour (a red car with a black and a white door). A tiny per-slot lift (0.1-0.8 mm)
    # makes each file's geometry its own.
    uniq = g.createNode('xform', 'slot_unique'); uniq.setInput(0, shell)
    clean = uniq
    os.makedirs(OUT, exist_ok=True)
    rng = __import__('random').Random(1000 + idx)
    files = []
    for slot in range(8):
        col = SLOTS[slot] or (ALT6[rng.randrange(len(ALT6))] if slot == 6 else ALT7[rng.randrange(len(ALT7))])
        dirt = [0.05, 0.35, 0.15, 0.6, 0.25, 0.1, 0.45, 0.3][slot]
        bk.parmTuple('paint').set(col); bk.parm('dirt').set(dirt); bk.parm('seed').set(slot * 3.7 + idx)
        uniq.parmTuple('t').set((0.0, 0.0001 * (slot + 1), 0.0))
        geo = clean.geometry()
        if clean.errors() or bk.errors(): raise SystemExit('%s: %s %s' % (car['name'], bk.errors(), clean.errors()))
        fn = 'car_m%d_c%d.bgeo.sc' % (idx, slot)
        geo.saveToFile(os.path.join(OUT, fn)); files.append(fn)
    bb = clean.geometry().boundingBox()
    cars_json['models'][idx] = dict(name=car['name'], author=car['author'], uid=car['uid'], url='https://sketchfab.com/3d-models/' + car['uid'],
                                    licence='CC BY 4.0', length=round(bb.sizevec()[0], 3), width=round(bb.sizevec()[2], 3),
                                    height=round(bb.sizevec()[1], 3), weight=car['w'], prims=len(clean.geometry().prims()), files=files)
    print('car %d %-30s %s prims, %.2f x %.2f x %.2f m, paint materials %s' % (idx, car['name'], len(clean.geometry().prims()),
          bb.sizevec()[0], bb.sizevec()[2], bb.sizevec()[1], [k for k, v in meta.items() if v['role'] == 'paint']), flush=True)
    if sheet_geo is not None: sheet_geo.append(clean)
    return clean


def lineup(nodes, out):
    """Karma side view of the slot-0 cars in a row, fronts to the right (+x), for checking scale / direction"""
    import hou
    g = hou.node('/obj').createNode('geo', 'lineup'); m = g.createNode('merge')
    x = 0.0
    for k, nd in enumerate(nodes):
        L = nd.geometry().boundingBox().sizevec()[0]
        o = g.createNode('object_merge'); o.parm('objpath1').set(nd.path())
        t = g.createNode('xform'); t.setInput(0, o); t.parmTuple('t').set((x + L / 2, 0, 0)); x += L + 1.0
        m.setNextInput(t)
    st = hou.node('/stage')
    imp = st.createNode('sopimport'); imp.parm('soppath').set(m.path())
    lib = st.createNode('materiallibrary'); lib.setInput(0, imp); lib.parm('matpathprefix').set('/mats/')
    surf = lib.createNode('mtlxstandard_surface', 'cd')
    gp = lib.createNode('mtlxgeompropvalue', 'gp'); gp.parm('signature').set('color3'); gp.parm('geomprop').set('displayColor')
    surf.setInput(surf.inputIndex('base_color'), gp, 0); surf.parm('specular').set(0.4); surf.parm('specular_roughness').set(0.3)
    asg = st.createNode('assignmaterial'); asg.setInput(0, lib); asg.parm('primpattern1').set('/*'); asg.parm('matspecpath1').set('/mats/cd')
    sun = st.createNode('distantlight::2.0'); sun.setInput(0, asg); sun.parm('rx').set(-40); sun.parm('ry').set(-20); sun.parm('xn__inputsintensity_i0a').set(1.2)
    dome = st.createNode('domelight::3.0'); dome.setInput(0, sun); dome.parm('xn__inputsintensity_i0a').set(0.5)
    cam = st.createNode('camera'); cam.setInput(0, dome); cam.parm('primpath').set('/cameras/c')
    cam.parmTuple('t').set((x / 2, 2.2, x * 0.62)); cam.parmTuple('r').set((-5, 0, 0)); cam.parm('focalLength').set(3.5)
    kr = st.createNode('karma'); kr.setInput(0, cam); kr.parm('camera').set('/cameras/c')
    kr.parm('resolutionx').set(1280); kr.parm('resolutiony').set(400)
    for p in ('samplesperpixel', 'karma_samplesperpixel'):
        if kr.parm(p): kr.parm(p).set(10)
    os.makedirs(os.path.dirname(out), exist_ok=True); kr.parm('picture').set(out)
    rop = kr.node('rop'); (rop.render(frame_range=(1, 1), verbose=False) if rop else kr.parm('execute').pressButton())
    print('lineup', out, os.path.exists(out))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--sheet', default='')
    a = ap.parse_args()
    import hou
    path = os.path.join(OUT, 'cars.json')
    cj = json.load(open(path)) if os.path.exists(path) else {}
    cj.setdefault('models', [None] * len(CARS))
    cj['models'] += [None] * (len(CARS) - len(cj['models']))
    cj['slots'] = 8
    todo = [int(i) for i in a.only.split(',')] if a.only else range(len(CARS))
    built = [build(i, cj) for i in todo]
    json.dump(cj, open(path, 'w'), indent=1)
    if a.sheet: lineup(built, a.sheet)

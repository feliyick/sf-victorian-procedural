"""
pole_kit.py - SF wooden utility poles for the neighbourhood (hython; re-runnable, never saves a scene).

    hython pole_kit.py [--out library/props]

    utility_pole_0.bgeo.sc   creosoted wood pole (11.6 m, tapering), crossarm with 3 insulators (power), secondary rack
                             (3 spools) and a black comm-cable clamp lower down
    utility_pole_1.bgeo.sc   the same + a grey pole-top transformer can
    trolley_pole.bgeo.sc     grey steel Muni trolley pole (8.5 m), span-wire clamp at 6.6 m
    poles.json               the wire attachment points (local frame), read by build_neighbourhood -> street_dress

Frame: base on y = 0, crossarm along x (= along the street: the wires run along x), +z = towards the road.
Object: utility_pole_000/geo (class utility_pole). The wires between poles and the service drops to the houses are
street geometry (street_dress.vfl, group "wires", class power_line).
"""
import argparse, json, os
HERE = os.path.dirname(os.path.abspath(__file__))

H = 11.6                                                     # pole top
ARM_Y = 10.6                                                 # crossarm centre height
# wire attachment points, pole frame (x along street, y up, z to road): power on the crossarm insulators,
# secondary (house service) on the rack, comm (phone / cable TV) on the clamp
ATTACH = {'power': [(-1.05, ARM_Y + 0.17, 0.0), (-0.40, ARM_Y + 0.17, 0.0), (1.05, ARM_Y + 0.17, 0.0)],
          'secondary': [(0.0, 8.75, 0.2), (0.0, 8.45, 0.2), (0.0, 8.15, 0.2)],
          'comm': [(0.0, 6.6, -0.18)]}


def lin(c): return tuple(pow(v, 2.2) for v in c)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default=os.path.join(HERE, 'library', 'props')); a = ap.parse_args()
    import hou
    hou.hipFile.clear(suppress_save_prompt=True)
    g = hou.node('/obj').createNode('geo', 'pole_kit')

    def tag(node, mat, srgb, noise=0.0):
        w = g.createNode('attribwrangle'); w.setInput(0, node); w.parm('class').set(1)
        w.parm('snippet').set('s@path = "utility_pole_000/geo"; s@material = "%s"; i@semantic_id = 24; s@paint = "street";\n'
                              'v@Cd = set(%f, %f, %f) * (1.0 + %f * (rand(@primnum * 0.37) - 0.5));' % ((mat,) + lin(srgb) + (noise,)))
        return w

    def tube(r0, r1, h, x, y, z, cols=12, rx=0.0, rz=0.0):
        t = g.createNode('tube'); t.parm('type').set('poly'); t.parm('cap').set(1); t.parm('cols').set(cols)
        t.parm('rad1').set(r0); t.parm('rad2').set(r1); t.parm('height').set(h)
        t.parmTuple('t').set((x, y, z)); t.parmTuple('r').set((rx, 0, rz))
        return t

    def box(sx, sy, sz, x, y, z):
        b = g.createNode('box'); b.parmTuple('size').set((sx, sy, sz)); b.parmTuple('t').set((x, y, z)); return b

    def merge(nodes):
        m = g.createNode('merge')
        for n in nodes: m.setNextInput(n)
        return m

    def save(nodes, fn):
        clean = g.createNode('attribdelete'); clean.setInput(0, merge(nodes)); clean.parm('ptdel').set('* ^P'); clean.parm('vtxdel').set('*')
        geo = clean.geometry()
        errs = [n.errors() for n in g.children() if n.errors()]
        if errs: raise SystemExit('%s: %s' % (fn, errs))
        geo.saveToFile(os.path.join(a.out, fn))
        return dict(size=[round(v, 3) for v in geo.boundingBox().sizevec()], prims=len(geo.prims()))

    os.makedirs(a.out, exist_ok=True)
    WOOD = (0.25, 0.19, 0.14)                                  # weathered creosote: grey-brown
    # pole: tapers 0.15 -> 0.11 m radius, in 4 stacked pieces so the wood colour varies along it
    pole = tag(tube(0.15, 0.11, H, 0, H * 0.5, 0, cols=14), 'bark', WOOD, noise=0.25)
    arm = tag(box(2.45, 0.095, 0.12, 0, ARM_Y, 0.0), 'bark', (0.30, 0.24, 0.18), noise=0.2)
    braces = tag(merge([box(0.04, 0.9, 0.02, -0.38, ARM_Y - 0.4, 0.075), box(0.04, 0.9, 0.02, 0.38, ARM_Y - 0.4, 0.075)]),
                 'metal', (0.45, 0.45, 0.43))
    ins = tag(merge([tube(0.045, 0.03, 0.17, x, y - 0.085, z, cols=8) for x, y, z in ATTACH['power']]), 'metal', (0.50, 0.40, 0.30))
    top_ins = tag(tube(0.045, 0.03, 0.17, 0, H + 0.085, 0, cols=8), 'metal', (0.50, 0.40, 0.30))
    rack = tag(merge([box(0.05, 0.75, 0.04, 0, 8.45, 0.14)] + [tube(0.035, 0.035, 0.07, x, y, z, cols=8, rz=90) for x, y, z in ATTACH['secondary']]),
               'metal', (0.55, 0.55, 0.53))
    comm = tag(box(0.08, 0.1, 0.06, 0, 6.6, -0.14), 'metal', (0.12, 0.12, 0.12))
    tag_plate = tag(box(0.09, 0.12, 0.01, 0, 2.4, 0.152), 'metal', (0.72, 0.72, 0.70))   # pole number plate
    base = [pole, arm, braces, ins, top_ins, rack, comm, tag_plate]
    index = {'utility_pole_0.bgeo.sc': dict(save(base, 'utility_pole_0.bgeo.sc'), transformer=False)}
    can = tag(merge([tube(0.27, 0.27, 1.05, 0, 9.35, -0.42, cols=16), box(0.12, 0.5, 0.18, 0, 9.4, -0.17)]), 'metal', (0.56, 0.58, 0.57))
    bush = tag(merge([tube(0.03, 0.02, 0.14, -0.1, 9.95, -0.42, cols=8), tube(0.03, 0.02, 0.14, 0.1, 9.95, -0.42, cols=8)]), 'metal', (0.50, 0.40, 0.30))
    index['utility_pole_1.bgeo.sc'] = dict(save(base + [can, bush], 'utility_pole_1.bgeo.sc'), transformer=True)
    # Muni trolley pole: grey steel, 8.5 m, tapering, a band clamp at the span-wire height (6.6 m); object utility_pole
    for n in list(g.children()): n.destroy()
    tp = tag(tube(0.13, 0.09, 8.5, 0, 4.25, 0, cols=12), 'metal', (0.46, 0.47, 0.46), noise=0.1)
    cl = tag(tube(0.11, 0.11, 0.12, 0, 6.6, 0, cols=12), 'metal', (0.30, 0.30, 0.29))
    cap = tag(tube(0.095, 0.0, 0.12, 0, 8.56, 0, cols=12), 'metal', (0.46, 0.47, 0.46))
    index['trolley_pole.bgeo.sc'] = dict(save([tp, cl, cap], 'trolley_pole.bgeo.sc'), transformer=False, span_y=6.6)
    json.dump(dict(files=index, attach=ATTACH, height=H), open(os.path.join(a.out, 'poles.json'), 'w'), indent=1)
    print('pole_kit: %d utility poles -> %s' % (len(index), a.out))


if __name__ == '__main__':
    main()

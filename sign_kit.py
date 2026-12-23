"""
sign_kit.py - SF street-corner signs for the neighbourhood (hython; re-runnable, never saves a scene).

    hython sign_kit.py [--out library/props]

    stop_sign.bgeo.sc        galvanised pole (3.05 m) + 30" (0.76 m) red octagon with white border and STOP lettering,
                             face towards +z, base on y = 0. Objects: stop_sign_000/geo (plate), street_furniture_000/geo (pole)
    blade_<n>.bgeo.sc        SF street-name blade: green (white border), white name on both faces, 0.15 m tall, long
                             axis x, centred on the origin. Object: street_sign_000/geo.  n = index into NAMES
    signs.json               names, sizes
    sweep_sign_<k>.bgeo.sc   street-cleaning sign (NO PARKING / weeks / day / 8AM-10AM), pole street_furniture_000
    parking_meter.bgeo.sc    single-space meter (1.4 m), object parking_meter_000
    kerb_plate / kerb_digit_<d>.bgeo.sc   the address stencilled on the kerb face (white patch, black 7.5 cm digits)
    muni_stop_<route>.bgeo.sc  Muni stop: pole, yellow band, maroon MUNI flag + route number (both faces), bus_stop_000
    garage_sign.bgeo.sc      white enamel "TOW-AWAY / NO PARKING / DRIVEWAY" plate (0.32 x 0.22 m), object parking_sign_000
    mailbox.bgeo.sc          black wall mailbox with brass slot (0.33 x 0.26 x 0.09 m), object mailbox_000
                             (both back on z = 0, face +z; the exporter mounts them from each design's garage / doorbell)
    digit_<0-9>.bgeo.sc      brass house-number digits (12 cm, 1 cm proud, +z out of the wall, left edge at x0 in
                             digits.json); object house_number_000/geo. The exporter spells each house's address

Lettering is real geometry (Font SOP, Lato Bold, triangulated), so the label image and an RGB camera both see text a
robot could read (OCR). street_dress.vfl places them at corners (one pole facing the traffic that has to stop, two
blades on top: this street and the cross street).
"""
import argparse, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = ['HAIGHT ST', 'PAGE ST', 'OAK ST', 'FELL ST', 'HAYES ST', 'GROVE ST', 'FULTON ST', 'WALLER ST', 'FREDERICK ST',
         'CARL ST', 'GEARY BLVD', 'POST ST', 'SUTTER ST', 'BUSH ST', 'PINE ST', 'CLAY ST', 'JACKSON ST', 'PACIFIC AVE',
         'GREEN ST', 'UNION ST', 'FILBERT ST', 'STEINER ST', 'PIERCE ST', 'SCOTT ST', 'DIVISADERO ST', 'BRODERICK ST',
         'BAKER ST', 'LYON ST', 'MASONIC AVE', 'ASHBURY ST', 'CLAYTON ST', 'COLE ST', 'SHRADER ST', 'STANYAN ST',
         'FILLMORE ST', 'WEBSTER ST', 'LAGUNA ST', 'OCTAVIA ST', 'GOUGH ST', 'FRANKLIN ST']


SWEEP = [('1ST & 3RD', 'MONDAY'), ('2ND & 4TH', 'TUESDAY'), ('1ST & 3RD', 'WEDNESDAY'), ('2ND & 4TH', 'THURSDAY'),
         ('1ST & 3RD', 'FRIDAY'), ('2ND & 4TH', 'MONDAY')]        # street-cleaning patterns (sweep_sign_<k>)
MUNI_ROUTES = ['5', '6', '7', '21', '22', '24', '33', '43']      # trolley-bus routes (styled, not real timetables)


def lin(c): return tuple(pow(v, 2.2) for v in c)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default=os.path.join(HERE, 'library', 'props')); a = ap.parse_args()
    import hou
    hou.hipFile.clear(suppress_save_prompt=True)
    g = hou.node('/obj').createNode('geo', 'sign_kit')

    def text(txt, height, x=0.0, y=0.0, z=0.0, ry=0.0):
        f = g.createNode('font'); f.parm('text').set(txt); f.parm('fontsize').set(height)
        f.parm('halign').set('center'); f.parm('valign').set('middle'); f.parm('hole').set(1)
        d = g.createNode('divide'); d.setInput(0, f)                               # triangulate (holes -> real triangles)
        t = g.createNode('xform'); t.setInput(0, d); t.parmTuple('t').set((x, y, z)); t.parm('ry').set(ry)
        return t

    def octagon(r, z, y):
        c = g.createNode('circle'); c.parm('type').set('poly'); c.parm('divs').set(8); c.parm('rz').set(22.5)
        c.parm('radx').set(r); c.parm('rady').set(r); c.parmTuple('t').set((0, y, z)); c.parm('orient').set('xy')
        return c

    def tag(node, path, mat, srgb, sem, flip=False):
        w = g.createNode('attribwrangle'); w.setInput(0, node); w.parm('class').set(1)
        w.parm('snippet').set('s@path = "%s"; s@material = "%s"; v@Cd = set(%f, %f, %f); i@semantic_id = %d; s@paint = "street";%s'
                              % ((path, mat) + lin(srgb) + (sem, '' if not flip else '')))
        if flip:
            r = g.createNode('reverse'); r.setInput(0, w); return r
        return w

    def save(nodes, fn):
        m = g.createNode('merge')
        for n in nodes: m.setNextInput(n)
        clean = g.createNode('attribdelete'); clean.setInput(0, m); clean.parm('ptdel').set('* ^P'); clean.parm('vtxdel').set('*')
        geo = clean.geometry()
        errs = [n.errors() for n in g.children() if n.errors()]
        if errs: raise SystemExit('%s: %s' % (fn, errs))
        geo.saveToFile(os.path.join(a.out, fn))
        bb = geo.boundingBox()
        return dict(size=[round(v, 3) for v in bb.sizevec()], prims=len(geo.prims()))

    os.makedirs(a.out, exist_ok=True)
    index = {}
    # ---- stop sign: pole, then the octagon 2.1 m up (bottom edge ~1.75 m), STOP on the front, bare metal back
    pole = g.createNode('tube'); pole.parm('type').set('poly'); pole.parm('cap').set(1); pole.parm('cols').set(12)
    pole.parm('rad1').set(0.03); pole.parm('rad2').set(0.03); pole.parm('height').set(3.05); pole.parmTuple('t').set((0, 1.525, 0))
    PY = 2.13
    border = tag(octagon(0.38, 0.035, PY), 'stop_sign_000/geo', 'metal', (0.92, 0.92, 0.9), 22)
    face = tag(octagon(0.355, 0.037, PY), 'stop_sign_000/geo', 'metal', (0.72, 0.04, 0.05), 22)
    back = tag(octagon(0.38, 0.033, PY), 'stop_sign_000/geo', 'metal', (0.55, 0.56, 0.57), 22, flip=True)
    word = tag(text('STOP', 0.2, 0, PY, 0.039), 'stop_sign_000/geo', 'metal', (0.95, 0.95, 0.93), 22)
    clamp_ = g.createNode('box'); clamp_.parmTuple('size').set((0.08, 0.05, 0.03)); clamp_.parmTuple('t').set((0, PY, 0.018))
    pnode = g.createNode('merge'); pnode.setNextInput(pole); pnode.setNextInput(clamp_)
    poleg = tag(pnode, 'street_furniture_000/geo', 'metal', (0.62, 0.63, 0.62), 14)
    index['stop_sign.bgeo.sc'] = dict(save([border, face, back, word, poleg], 'stop_sign.bgeo.sc'), type='stop_sign')
    # ---- street-name blades
    for k, nm in enumerate(NAMES):
        for n in list(g.children()): n.destroy()
        W = max(0.75, 0.072 * len(nm) + 0.16)
        bord = g.createNode('box'); bord.parmTuple('size').set((W, 0.155, 0.008))
        b = tag(bord, 'street_sign_000/geo', 'metal', (0.93, 0.93, 0.9), 23)
        fr = g.createNode('box'); fr.parmTuple('size').set((W - 0.016, 0.139, 0.0095))
        f2 = tag(fr, 'street_sign_000/geo', 'metal', (0.02, 0.33, 0.17), 23)
        t1 = tag(text(nm, 0.085, 0, -0.004, 0.0052), 'street_sign_000/geo', 'metal', (0.95, 0.95, 0.93), 23)
        t2 = tag(text(nm, 0.085, 0, -0.004, -0.0052, ry=180), 'street_sign_000/geo', 'metal', (0.95, 0.95, 0.93), 23)
        index['blade_%d.bgeo.sc' % k] = dict(save([b, f2, t1, t2], 'blade_%d.bgeo.sc' % k), type='street_sign', name=nm)
    # ---- house-number digits (brass, 12 cm, 1 cm proud): the exporter spells each house's real address number over
    # its door with these (the house library's own number is random per design and repeats across the street)
    digits = {}
    for d in range(10):
        for n in list(g.children()): n.destroy()
        f = g.createNode('font'); f.parm('text').set(str(d)); f.parm('fontsize').set(0.12)
        f.parm('halign').set('left'); f.parm('valign').set('middle'); f.parm('hole').set(1)
        dv = g.createNode('divide'); dv.setInput(0, f)
        ex = g.createNode('polyextrude::2.0'); ex.setInput(0, dv); ex.parm('dist').set(0.01)
        if ex.parm('outputback'): ex.parm('outputback').set(1)
        w = tag(ex, 'house_number_000/geo', 'metal', (0.80, 0.62, 0.30), 10)
        info = save([w], 'digit_%d.bgeo.sc' % d)
        bb = w.geometry().boundingBox()
        digits[str(d)] = dict(file='digit_%d.bgeo.sc' % d, x0=round(bb.minvec()[0], 4), x1=round(bb.maxvec()[0], 4), **info)
    json.dump(dict(height=0.12, gap=0.015, digits=digits), open(os.path.join(a.out, 'digits.json'), 'w'), indent=1)
    # ---- house details (placed by the exporter from each design's garage / doorbell data)
    # garage sign: white enamel plate 0.32 x 0.22 m, red lettering both lines, back on z = 0, face towards +z
    for n in list(g.children()): n.destroy()
    plate = g.createNode('box'); plate.parmTuple('size').set((0.32, 0.22, 0.004)); plate.parmTuple('t').set((0, 0, 0.002))
    pl = tag(plate, 'parking_sign_000/geo', 'metal', (0.93, 0.93, 0.90), 26)
    rim = g.createNode('box'); rim.parmTuple('size').set((0.30, 0.20, 0.0012)); rim.parmTuple('t').set((0, 0, 0.0046))
    rm = tag(rim, 'parking_sign_000/geo', 'metal', (0.95, 0.95, 0.93), 26)
    l1 = tag(text('TOW-AWAY', 0.055, 0, 0.042, 0.0055), 'parking_sign_000/geo', 'metal', (0.72, 0.06, 0.06), 26)
    l2 = tag(text('NO PARKING', 0.045, 0, -0.012, 0.0055), 'parking_sign_000/geo', 'metal', (0.72, 0.06, 0.06), 26)
    l3 = tag(text('DRIVEWAY', 0.03, 0, -0.06, 0.0055), 'parking_sign_000/geo', 'metal', (0.10, 0.10, 0.10), 26)
    house = {'garage_sign.bgeo.sc': save([pl, rm, l1, l2, l3], 'garage_sign.bgeo.sc')}
    # wall mailbox: black steel box 0.33 w x 0.26 h x 0.09 d with a hinged lid lip and a brass slot plate, back on z = 0
    for n in list(g.children()): n.destroy()
    body = g.createNode('box'); body.parmTuple('size').set((0.33, 0.24, 0.09)); body.parmTuple('t').set((0, -0.01, 0.045))
    lid = g.createNode('box'); lid.parmTuple('size').set((0.35, 0.03, 0.105)); lid.parmTuple('t').set((0, 0.12, 0.052)); lid.parm('rx').set(-6)
    mm = g.createNode('merge'); mm.setNextInput(body); mm.setNextInput(lid)
    bx = tag(mm, 'mailbox_000/geo', 'iron', (0.05, 0.05, 0.05), 27)
    slot = g.createNode('box'); slot.parmTuple('size').set((0.16, 0.025, 0.004)); slot.parmTuple('t').set((0, 0.05, 0.092))
    sl = tag(slot, 'mailbox_000/geo', 'metal', (0.80, 0.62, 0.30), 27)
    house['mailbox.bgeo.sc'] = save([bx, sl], 'mailbox.bgeo.sc')
    # flats: a bell panel per building (2 or 3 rows: white name card left, button right; unit 1 at the top), back on
    # z = 0, front at z = 0.01. The buttons are their own instanced prop (one labelled doorbell per unit, placed by the
    # export at house_details.json bell_panels[n].buttons); the export also prints each unit's number on its card.
    panels = {}
    for nrow in (2, 3):
        for n in list(g.children()): n.destroy()
        ph = 0.035 + 0.04 * nrow
        plate = g.createNode('box'); plate.parmTuple('size').set((0.10, ph, 0.01)); plate.parmTuple('t').set((0, 0, 0.005))
        pt_ = tag(plate, 'doorbell_panel_000/geo', 'metal', (0.62, 0.48, 0.24), 31)
        cards, rows = g.createNode('merge'), []
        for k in range(nrow):
            y = ph * 0.5 - 0.0375 - 0.04 * k
            c = g.createNode('box'); c.parmTuple('size').set((0.052, 0.024, 0.002)); c.parmTuple('t').set((-0.014, y, 0.011))
            cards.setNextInput(c); rows.append(dict(button=[0.03, round(y, 4), 0.01], card=[-0.014, round(y, 4), 0.012]))
        ct = tag(cards, 'doorbell_panel_000/geo', 'metal', (0.93, 0.92, 0.88), 31)
        fn = 'bell_panel_%d.bgeo.sc' % nrow
        panels[nrow] = dict(save([pt_, ct], fn), file=fn, rows=rows, card_digit_scale=0.15)
    for n in list(g.children()): n.destroy()
    btn = g.createNode('tube'); btn.parm('type').set('poly'); btn.parm('cap').set(1); btn.parm('cols').set(12)
    btn.parm('rad1').set(0.009); btn.parm('rad2').set(0.008); btn.parm('height').set(0.008); btn.parm('rx').set(90); btn.parmTuple('t').set((0, 0, 0.004))
    rim2 = g.createNode('tube'); rim2.parm('type').set('poly'); rim2.parm('cap').set(1); rim2.parm('cols').set(12)
    rim2.parm('rad1').set(0.013); rim2.parm('rad2').set(0.013); rim2.parm('height').set(0.002); rim2.parm('rx').set(90); rim2.parmTuple('t').set((0, 0, 0.001))
    house['bell_button.bgeo.sc'] = save([tag(btn, 'doorbell_000/geo', 'metal', (0.85, 0.83, 0.78), 16),
                                         tag(rim2, 'doorbell_000/geo', 'metal', (0.20, 0.18, 0.15), 16)], 'bell_button.bgeo.sc')
    house['bell_panels'] = panels
    json.dump(house, open(os.path.join(a.out, 'house_details.json'), 'w'), indent=1)
    # ---- Muni stop: galvanised pole with a yellow band, a maroon "MUNI" flag with the route in an orange panel, facing
    # +z and -z (both directions read it). One file per route number. Object bus_stop_000 (pole included)
    muni = {}
    for route in MUNI_ROUTES:
        for n in list(g.children()): n.destroy()
        pole_ = g.createNode('tube'); pole_.parm('type').set('poly'); pole_.parm('cap').set(1); pole_.parm('cols').set(12)
        pole_.parm('rad1').set(0.03); pole_.parm('rad2').set(0.03); pole_.parm('height').set(3.0); pole_.parmTuple('t').set((0, 1.5, 0))
        pg_ = tag(pole_, 'bus_stop_000/geo', 'metal', (0.62, 0.63, 0.62), 28)
        band = g.createNode('tube'); band.parm('type').set('poly'); band.parm('cap').set(0); band.parm('cols').set(12)
        band.parm('rad1').set(0.032); band.parm('rad2').set(0.032); band.parm('height').set(0.45); band.parmTuple('t').set((0, 1.55, 0))
        bd_ = tag(band, 'bus_stop_000/geo', 'street_paint', (0.95, 0.80, 0.10), 28)
        flag = g.createNode('box'); flag.parmTuple('size').set((0.34, 0.46, 0.01)); flag.parmTuple('t').set((0.2, 2.55, 0))
        fl = tag(flag, 'bus_stop_000/geo', 'metal', (0.50, 0.10, 0.12), 28)
        pan = g.createNode('box'); pan.parmTuple('size').set((0.30, 0.16, 0.012)); pan.parmTuple('t').set((0.2, 2.42, 0))
        pn = tag(pan, 'bus_stop_000/geo', 'metal', (0.95, 0.50, 0.10), 28)
        parts = [pg_, bd_, fl, pn]
        for z, ry in ((0.0065, 0), (-0.0065, 180)):
            parts.append(tag(text('MUNI', 0.075, 0.2, 2.68, z, ry), 'bus_stop_000/geo', 'metal', (0.96, 0.95, 0.92), 28))
            parts.append(tag(text(route, 0.11, 0.2, 2.42, z * 1.1, ry), 'bus_stop_000/geo', 'metal', (0.12, 0.10, 0.10), 28))
        muni['muni_stop_%s.bgeo.sc' % route] = dict(save(parts, 'muni_stop_%s.bgeo.sc' % route), route=route)
    json.dump(dict(routes=MUNI_ROUTES, files=muni), open(os.path.join(a.out, 'muni.json'), 'w'), indent=1)
    # ---- street wear: street-cleaning signs (one per day / week pattern), parking meter, kerb-painted address digits
    wear = {'sweep': [], 'kerb_digits': {}}
    for k, (weeks, day) in enumerate(SWEEP):
        for n in list(g.children()): n.destroy()
        pole_ = g.createNode('tube'); pole_.parm('type').set('poly'); pole_.parm('cap').set(1); pole_.parm('cols').set(12)
        pole_.parm('rad1').set(0.03); pole_.parm('rad2').set(0.03); pole_.parm('height').set(2.9); pole_.parmTuple('t').set((0, 1.45, 0))
        parts = [tag(pole_, 'street_furniture_000/geo', 'metal', (0.62, 0.63, 0.62), 14)]
        # two plates, one each side of the pole (SF bolts a sign to each face so both directions read it clear of the pole)
        for sg, ry in ((1, 0), (-1, 180)):
            zc = sg * 0.036
            pb = g.createNode('box'); pb.parmTuple('size').set((0.32, 0.46, 0.006)); pb.parmTuple('t').set((0, 2.45, zc))
            parts.append(tag(pb, 'street_sign_000/geo', 'metal', (0.02, 0.33, 0.17), 23))
            pf = g.createNode('box'); pf.parmTuple('size').set((0.30, 0.44, 0.002)); pf.parmTuple('t').set((0, 2.45, zc + sg * 0.003))
            parts.append(tag(pf, 'street_sign_000/geo', 'metal', (0.94, 0.94, 0.92), 23))
            z = zc + sg * 0.0045
            for txt, h, y, col in (('NO PARKING', 0.042, 2.62, (0.72, 0.06, 0.06)), (weeks, 0.034, 2.53, (0.05, 0.25, 0.12)),
                                   (day, 0.05, 2.46, (0.05, 0.25, 0.12)), ('8AM - 10AM', 0.036, 2.38, (0.05, 0.25, 0.12)),
                                   ('STREET CLEANING', 0.026, 2.29, (0.05, 0.25, 0.12))):
                parts.append(tag(text(txt, h, 0, y, z, ry), 'street_sign_000/geo', 'metal', col, 23))
        fn = 'sweep_sign_%d.bgeo.sc' % k
        save(parts, fn); wear['sweep'].append(fn)
    for n in list(g.children()): n.destroy()
    mp = g.createNode('tube'); mp.parm('type').set('poly'); mp.parm('cap').set(1); mp.parm('cols').set(10)
    mp.parm('rad1').set(0.035); mp.parm('rad2').set(0.035); mp.parm('height').set(1.05); mp.parmTuple('t').set((0, 0.525, 0))
    mh = g.createNode('box'); mh.parmTuple('size').set((0.17, 0.30, 0.13)); mh.parmTuple('t').set((0, 1.2, 0))
    mt = g.createNode('box'); mt.parmTuple('size').set((0.19, 0.05, 0.15)); mt.parmTuple('t').set((0, 1.37, 0))
    md = g.createNode('box'); md.parmTuple('size').set((0.09, 0.05, 0.004)); md.parmTuple('t').set((0, 1.26, 0.066))
    mm_ = g.createNode('merge'); mm_.setNextInput(mp); mm_.setNextInput(mh); mm_.setNextInput(mt)
    wear['meter'] = 'parking_meter.bgeo.sc'
    save([tag(mm_, 'parking_meter_000/geo', 'metal', (0.30, 0.31, 0.32), 30), tag(md, 'parking_meter_000/geo', 'glass_dark', (0.05, 0.08, 0.06), 30)],
         'parking_meter.bgeo.sc')
    # kerb numbers: SF paints the address on the kerb face, black stencil on a white patch (flat, 1 mm proud); face +z
    for n in list(g.children()): n.destroy()
    kp = g.createNode('box'); kp.parmTuple('size').set((0.30, 0.10, 0.001)); kp.parmTuple('t').set((0, 0, 0.0005))
    save([tag(kp, 'house_number_000/geo', 'street_paint', (0.88, 0.88, 0.85), 10)], 'kerb_plate.bgeo.sc')
    wear['kerb_plate'] = 'kerb_plate.bgeo.sc'
    for d in range(10):
        for n in list(g.children()): n.destroy()
        f = g.createNode('font'); f.parm('text').set(str(d)); f.parm('fontsize').set(0.075)
        f.parm('halign').set('left'); f.parm('valign').set('middle'); f.parm('hole').set(1)
        dv = g.createNode('divide'); dv.setInput(0, f)
        xf = g.createNode('xform'); xf.setInput(0, dv); xf.parmTuple('t').set((0, 0, 0.0012))
        w = tag(xf, 'house_number_000/geo', 'street_paint', (0.05, 0.05, 0.05), 10)
        save([w], 'kerb_digit_%d.bgeo.sc' % d)
        bb = w.geometry().boundingBox()
        wear['kerb_digits'][str(d)] = dict(file='kerb_digit_%d.bgeo.sc' % d, x0=round(bb.minvec()[0], 4), x1=round(bb.maxvec()[0], 4))
    # worn kerb numbers: SF repaints them rarely. Level 1 'worn' (a quarter of the patch flaked off, digits grey, some
    # strokes gone), level 2 'faded' (over half the patch gone, digits barely darker than the concrete)
    wear['kerb_wear'] = {}
    for lv, (miss, pc, dc, dmiss) in ((1, (0.25, 0.74, 0.20, 0.12)), (2, (0.55, 0.62, 0.36, 0.35))):
        for n in list(g.children()): n.destroy()
        gp = g.createNode('grid'); gp.parm('orient').set('xy'); gp.parmTuple('size').set((0.30, 0.10)); gp.parm('rows').set(5); gp.parm('cols').set(13)
        gp.parmTuple('t').set((0, 0, 0.0008))
        fl = g.createNode('attribwrangle'); fl.setInput(0, gp); fl.parm('class').set(1)
        fl.parm('snippet').set('if (rand(@primnum * 1.37 + %d) < %f) removeprim(0, @primnum, 1);' % (lv * 17, miss))
        pf = 'kerb_plate_w%d.bgeo.sc' % lv
        save([tag(fl, 'house_number_000/geo', 'street_paint', (pc, pc, pc - 0.02), 10)], pf)
        ent = {'plate': pf, 'digits': {}}
        for d in range(10):
            for n in list(g.children()): n.destroy()
            f = g.createNode('font'); f.parm('text').set(str(d)); f.parm('fontsize').set(0.075)
            f.parm('halign').set('left'); f.parm('valign').set('middle'); f.parm('hole').set(1)
            dv = g.createNode('divide'); dv.setInput(0, f)
            xf = g.createNode('xform'); xf.setInput(0, dv); xf.parmTuple('t').set((0, 0, 0.0012))
            fd = g.createNode('attribwrangle'); fd.setInput(0, xf); fd.parm('class').set(1)
            fd.parm('snippet').set('if (rand(@primnum * 0.91 + %d) < %f) removeprim(0, @primnum, 1);' % (lv * 31 + d, dmiss))
            fn = 'kerb_digit_%d_w%d.bgeo.sc' % (d, lv)
            save([tag(fd, 'house_number_000/geo', 'street_paint', (dc, dc, dc), 10)], fn); ent['digits'][str(d)] = fn
        wear['kerb_wear'][str(lv)] = ent
    # street names set into the sidewalk at the corners (old SF contractor stamps): dark letters flush in the concrete,
    # lying flat (+y up), reading along +x, letter tops towards -z. One per name; object street_name_000
    wear['stamps'] = {}
    for k, nm in enumerate(NAMES):
        for n in list(g.children()): n.destroy()
        f = g.createNode('font'); f.parm('text').set(nm); f.parm('fontsize').set(0.085)
        f.parm('halign').set('center'); f.parm('valign').set('middle'); f.parm('hole').set(1)
        dv = g.createNode('divide'); dv.setInput(0, f)
        xf = g.createNode('xform'); xf.setInput(0, dv); xf.parm('rx').set(-90); xf.parmTuple('t').set((0, 0.0015, 0))
        fn = 'stamp_%d.bgeo.sc' % k
        save([tag(xf, 'street_name_000/geo', 'street_paint', (0.30, 0.30, 0.29), 33)], fn); wear['stamps'][str(k)] = fn
    # tactile warning pad (truncated domes) where a crosswalk meets the kerb: 1.2 m along the kerb (x) x 0.6 m (z, +z =
    # towards the road), safety yellow, 20 x 10 domes 5 mm high on a 6 cm grid, bottom on y = 0; object tactile_paving_000
    for n in list(g.children()): n.destroy()
    pad = g.createNode('box'); pad.parmTuple('size').set((1.2, 0.004, 0.6)); pad.parmTuple('t').set((0, 0.002, 0))
    grd = g.createNode('grid'); grd.parm('orient').set('zx'); grd.parmTuple('size').set((1.14, 0.54)); grd.parm('rows').set(20); grd.parm('cols').set(10)
    grd.parmTuple('t').set((0, 0.004, 0))
    pts_ = g.createNode('add'); pts_.setInput(0, grd); pts_.parm('remove').set(1)
    dome = g.createNode('tube'); dome.parm('type').set('poly'); dome.parm('cap').set(1); dome.parm('cols').set(8)
    dome.parm('rad1').set(0.0115); dome.parm('rad2').set(0.006); dome.parm('height').set(0.005); dome.parmTuple('t').set((0, 0.0025, 0))
    cp = g.createNode('copytopoints::2.0'); cp.setInput(0, dome); cp.setInput(1, pts_); cp.parm('transform').set(0)   # domes stay upright
    mg = g.createNode('merge'); mg.setNextInput(pad); mg.setNextInput(cp)
    wear['tactile_pad'] = 'tactile_pad.bgeo.sc'
    tp = save([tag(mg, 'tactile_paving_000/geo', 'street_paint', (0.93, 0.72, 0.10), 32)], 'tactile_pad.bgeo.sc')
    wear['tactile_pad_info'] = tp
    json.dump(wear, open(os.path.join(a.out, 'street_wear.json'), 'w'), indent=1)
    json.dump(dict(names=NAMES, files=index), open(os.path.join(a.out, 'signs.json'), 'w'), indent=1)
    print('sign_kit: stop sign + %d street-name blades -> %s' % (len(NAMES), a.out))


if __name__ == '__main__':
    main()

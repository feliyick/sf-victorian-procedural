"""
stair_kit.py - front stairs that fit each lot of the neighbourhood (hython; re-runnable, never saves a scene).

The neighbourhood places library houses level on sloped streets, so the sidewalk at the foot of a raised entry is
rarely where the library stairs end. The house HDA has a Street Drop parm (stair_drop: how far the street at the stair
foot sits below the house base): the stairs then climb door height + drop as ONE flight in the house's own style
(same treads, risers, newels, cheek walls, paint) and land on the street. This script provides those stairs:

    hython stair_kit.py --prep          once per house library: for every raised-entry variant writes
                                        library/houses/<variant>_ns.bgeo.sc (the house WITHOUT its stairs), its stairs at
                                        drop 0 as library/stairs/, and adds the stair numbers (stair_tread, stair_riser_h,
                                        stair_land_d, stair_climb) to library_points.bgeo.sc + library.json
    hython stair_kit.py --bake jobs.json   bakes [[seed, palette, drop_cm], ...] that aren't cached yet

    library/stairs/stairs_s<seed>_p<palette>_d<drop_cm>.bgeo.sc     house-local (same frame as the house file), only
                                                                     the stairs_500 object, paths relative like the library

    library/graded/house_s<seed>_p<palette>_g<left_dm><right_dm>[_ns].bgeo.sc
                                        a house rebuilt with the HDA's Grade Line (grade_l / grade_r: sidewalk height
                                        at the facade's left / right ends above the house base, in decimetres here):
                                        ground-floor windows the pavement would bury become solid wall. --prep also
                                        records each variant's lowest ground-floor sill (low_sill) so the layout only
                                        asks for a graded house when the pavement comes within 0.3 m of a window.

From Python (build_neighbourhood.py / export_neighbourhood_isaac.py): stair_kit.ensure(house_points_geometry) bakes
every stair file and graded house the plan asks for (s@stair_file, s@file = ../graded/...) that isn't on disk, in a
separate hython.
"""
import json, os, re, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'library', 'houses')
STAIRS = os.path.join(HERE, 'library', 'stairs')
GRADED = os.path.join(HERE, 'library', 'graded')
FLATS_CHANCE = 0.5      # library houses: chance a wide entry gets 2-3 front doors (flats); build_house_library uses it too
HYTHON = os.path.join(os.environ.get('HFS', '/Applications/Houdini/Houdini20.5.370/Frameworks/Houdini.framework/Versions/Current/Resources'), 'bin', 'hython')


def stair_name(seed, palette, drop_cm):
    return 'stairs_s%d_p%d_d%+04d.bgeo.sc' % (seed, palette, drop_cm)


GRADE_OFF = -100                                                   # grade dm meaning "no Grade Line" (HDA -10 m = off)


def graded_name(seed, palette, gl_dm, gr_dm, ns, cspec=''):
    """a library house rebuilt for a sloped lot (Grade Line, decimetres) and / or a corner lot (cspec: the exposed side
    walls with their own Grade Line, e.g. 'R+02+05' or 'L-01+03R+00+00', see house_points.vfl); ns: without its stairs"""
    g = '' if gl_dm <= GRADE_OFF else '_g%+03d%+03d' % (gl_dm, gr_dm)
    return 'house_s%d_p%d%s%s%s.bgeo.sc' % (seed, palette, g, '_c' + cspec if cspec else '', '_ns' if ns else '')


def parse_cspec(cspec):
    """'L-01+03R+00+00' -> [('L', -1, 3), ('R', 0, 0)]"""
    return [(m.group(1), int(m.group(2)), int(m.group(3))) for m in re.finditer(r'([LR])([+-]\d\d)([+-]\d\d)', cspec)]


def ensure(hp_geo):
    """bake what the house points ask for and isn't on disk: s@stair_file (library/stairs/) and graded houses
    (s@file = ../graded/<name>, from i@lib_seed, i@lib_palette, i@grade_l_dm, i@grade_r_dm, i@graded_ns)"""
    if not hp_geo.findPointAttrib('stair_file'): return 0
    jobs = set()
    for pt in hp_geo.points():
        f = pt.attribValue('stair_file')
        if f and not os.path.exists(os.path.join(STAIRS, f)):
            jobs.add(('stairs', pt.attribValue('lib_seed'), pt.attribValue('lib_palette'), pt.attribValue('stair_drop_cm')))
        f = pt.attribValue('file')
        if f.startswith('../graded/') and not os.path.exists(os.path.join(GRADED, f[len('../graded/'):])):
            graded = pt.attribValue('graded') if hp_geo.findPointAttrib('graded') else 1
            cspec = pt.attribValue('corner_spec') if hp_geo.findPointAttrib('corner_spec') else ''
            job = ('house', pt.attribValue('lib_seed'), pt.attribValue('lib_palette'),
                   pt.attribValue('grade_l_dm') if graded else GRADE_OFF, pt.attribValue('grade_r_dm') if graded else GRADE_OFF,
                   pt.attribValue('graded_ns'), cspec)
            assert graded_name(*job[1:]) == f[len('../graded/'):], (f, job)      # house_points.vfl names it the same way
            jobs.add(job)
    if not jobs: return 0
    fd, path = tempfile.mkstemp(suffix='.json'); os.close(fd)
    json.dump(sorted(jobs), open(path, 'w'))
    t = time.time()
    r = subprocess.run([HYTHON, os.path.abspath(__file__), '--bake', path], capture_output=True, text=True)
    os.remove(path)
    if r.returncode != 0: raise SystemExit('stair_kit bake failed:\n' + r.stdout[-2000:] + r.stderr[-2000:])
    ns = sum(1 for j in jobs if j[0] == 'stairs')
    print('stair_kit: baked %d stair sets + %d graded houses (%.0fs)' % (ns, len(jobs) - ns, time.time() - t), flush=True)
    return len(jobs)


# Python SOP corner_combine (inputs: the house, its Left and Right side facades; parm cspec names the sides to use).
# Per side: the house's plain side wall (one quad at x = 0 or x = W) is removed; from the side build we keep the side
# facade itself - its wall with the window cuts and reveals (wall prims within 0.6 m of its facade plane), the flat
# windows, bays and bay windows with their rooms (instance ids 1..299) - re-numbered so they don't clash with the
# front's (flat windows 801.. Left / 851.. Right, bays and bay windows +40 / +70) - rotated onto the side wall: Right x = W + zs, z = -xs; Left x = -zs, z = xs - D.
COMBINE = r'''
import hou, re
node = hou.pwd(); geo = node.geometry()
sides = re.findall(r'[LR]', node.parm('cspec').eval())
if sides:
    bp = hou.node(node.inputs()[0].path() + '/building_params').geometry()
    W, D = bp.attribValue('W'), bp.attribValue('D')
    for s in sides:
        X, sgn = (W, 1) if s == 'R' else (0.0, -1)
        dead = []
        for p in geo.prims():
            if p.attribValue('instance_id') != 700 or p.numVertices() != 4: continue
            if p.normal()[0] * sgn > 0.9 and all(abs(v.point().position()[0] - X) < 0.02 for v in p.vertices()): dead.append(p)
        if len(dead) != 1: raise hou.NodeError('corner_combine: expected 1 plain side wall at x = %.2f, found %d' % (X, len(dead)))
        geo.deletePrims(dead)
        src = node.inputs()[1 if s == 'L' else 2]
        sgeo = src.geometry()
        if sgeo is None:
            bad = [(n.name(), n.errors()) for n in src.allSubChildren() if n.errors()]
            raise hou.NodeError('corner_combine: the %s side build failed: %s' % (s, bad[:2]))
        sg = hou.Geometry(); sg.merge(sgeo)
        drop = []
        for p in sg.prims():
            i = p.attribValue('instance_id')
            if p.numVertices() == 0: drop.append(p)
            elif 0 <= i < 300: pass
            elif i == 700 and sum(v.point().position()[2] for v in p.vertices()) / p.numVertices() > -0.6: pass
            else: drop.append(p)
        sg.deletePrims(drop)
        # flat windows 1..99 -> 800 + (L 0 / R 50) + n (the free 8xx range); bays 1xx and bay windows 2xx -> +40 / +70
        fo, bo = (800, 40) if s == 'L' else (850, 70)
        def shift(i): return i + fo if 0 < i < 100 else (i + bo if 100 <= i < 300 else i)
        raw = sg.primIntAttribValues('instance_id')
        if any(0 < i < 100 and i >= 50 for i in raw) or any(100 <= i < 300 and i % 100 >= 30 for i in raw):
            raise hou.NodeError('corner_combine: too many side windows / bays for the %s id range' % s)
        ids = [shift(i) for i in raw]
        par = [shift(i) for i in sg.primIntAttribValues('parent_id')]
        sg.setPrimIntAttribValues('instance_id', ids); sg.setPrimIntAttribValues('parent_id', par)
        if s == 'R': M = hou.Matrix4(((0, 0, -1, 0), (0, 1, 0, 0), (1, 0, 0, 0), (W, 0, 0, 1)))
        else:        M = hou.Matrix4(((0, 0, 1, 0), (0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, -D, 1)))
        sg.transform(M)
        geo.merge(sg)
'''


def _house_node():
    import hou
    hou.hipFile.load(os.path.join(HERE, 'SanFranciscoHouse_v4_hda.hipnc'), suppress_save_prompt=True, ignore_load_warnings=True)
    g = hou.node('/obj/sf_house_geometry')
    h = g.createNode('sfh::victorian_house', 'stair_house')        # in memory only: every parm at its default (Auto)
    if h.parm('flats_chance'): h.parm('flats_chance').set(FLATS_CHANCE)   # same doors as the library house
    # corner lots: the same house built again with Facade = Side for each side wall, combined onto the house
    sides = []
    for k, nm in enumerate(('side_l', 'side_r')):
        hs = g.createNode('sfh::victorian_house', nm)
        if hs.parm('flats_chance'): hs.parm('flats_chance').set(FLATS_CHANCE)
        hs.parm('facade_mode').set(1); hs.parm('facade_side').set(k)
        for pn in ('seed', 'palette_choice'): hs.parm(pn).setExpression('ch("../stair_house/%s")' % pn)
        sides.append(hs)
    cmb = g.createNode('python', 'corner_combine')
    ptg = cmb.parmTemplateGroup(); ptg.append(hou.StringParmTemplate('cspec', 'cspec', 1)); cmb.setParmTemplateGroup(ptg)
    cmb.parm('python').set(COMBINE)
    cmb.setInput(0, h); cmb.setInput(1, sides[0]); cmb.setInput(2, sides[1])
    rel = g.createNode('attribwrangle', 'stair_paths'); rel.setInput(0, cmb); rel.parm('class').set(1)
    snip = open(os.path.join(HERE, 'usd_structure.vfl')).read()      # the library's relative per-object paths
    old_root = 'string house = sprintf("/World/houses/house_%d", i@house_id);'
    assert old_root in snip
    snip = snip.replace(old_root, 'string house = "";')
    snip += '\nif (startswith(s@path, "/")) s@path = s@path[1:];\n'
    # the stairs = the stairs_500 object + the newel / nosing dressing porch_detail adds to it (i@stair_dress)
    snip += 'i@is_stair = startswith(s@path, "stairs_") || i@stair_dress == 1;\n'
    snip += 'if (i@stair_dress == 1 && !startswith(s@path, "stairs_")) s@path = "stairs_500/dress/geo";\n'
    rel.parm('snippet').set(snip)
    h.sides, h.combine = sides, cmb
    return h, rel


def _stairs_only(src, keep=True):
    import hou
    g = hou.Geometry(); g.merge(src)
    g.deletePrims([p for p in g.prims() if bool(p.attribValue('is_stair')) != keep])
    return g


def bake(jobs):
    os.makedirs(STAIRS, exist_ok=True); os.makedirs(GRADED, exist_ok=True)
    h, rel = _house_node()
    for nm in ('stair_drop', 'grade_l', 'grade_r', 'facade_mode'):
        if not h.parm(nm): raise SystemExit('the house HDA has no %s parm' % nm)
    for job in sorted(jobs, key=lambda j: (j[1], j[2], j)):        # by seed: a palette / drop / grade only recooks part
        kind, seed, pal = job[0], job[1], job[2]
        h.parm('seed').set(seed); h.parm('palette_choice').set(pal)
        if kind == 'stairs':
            out = os.path.join(STAIRS, stair_name(seed, pal, job[3]))
            h.parm('stair_drop').set(job[3] / 100.0); h.parm('grade_l').set(-10); h.parm('grade_r').set(-10)
            h.combine.parm('cspec').set('')
            g = _stairs_only(rel.geometry())
        else:
            gl, gr, ns = job[3], job[4], job[5]
            cspec = job[6] if len(job) > 6 else ''
            out = os.path.join(GRADED, graded_name(seed, pal, gl, gr, ns, cspec))
            off = gl <= GRADE_OFF
            h.parm('stair_drop').set(0.0); h.parm('grade_l').set(-10 if off else gl / 10.0); h.parm('grade_r').set(-10 if off else gr / 10.0)
            for side, a, b in parse_cspec(cspec):
                hs = h.sides[side == 'R']
                hs.parm('grade_l').set(a / 10.0); hs.parm('grade_r').set(b / 10.0)
            h.combine.parm('cspec').set(cspec)
            g = _stairs_only(rel.geometry(), keep=False) if ns else rel.geometry()
        if os.path.exists(out): continue
        if h.errors() or rel.errors() or h.combine.errors(): raise SystemExit('house errors %s: %s %s' % (job, h.errors(), rel.errors()))
        g.saveToFile(out)
        print('baked', os.path.basename(out), len(g.prims()), flush=True)


def prep():
    import hou
    os.makedirs(STAIRS, exist_ok=True)
    rows = json.load(open(os.path.join(LIB, 'library.json')))
    pts = hou.Geometry(); pts.loadFromFile(os.path.join(LIB, 'library_points.bgeo.sc'))
    for nm in ('stair_tread', 'stair_riser_h', 'stair_land_d', 'stair_climb'):
        if not pts.findPointAttrib(nm): pts.addAttrib(hou.attribType.Point, nm, 0.0)
    if not pts.findPointAttrib('file_ns'): pts.addAttrib(hou.attribType.Point, 'file_ns', '')
    if not pts.findPointAttrib('low_sill'): pts.addAttrib(hou.attribType.Point, 'low_sill', 99.0)
    h, rel = _house_node()
    h.parm('stair_drop').set(0.0)
    for r, pt in zip(rows, pts.points()):
        assert pt.attribValue('file') == r['file']
        h.parm('seed').set(r['seed']); h.parm('palette_choice').set(r['palette'])
        fh = hou.node(h.path() + '/building_params').geometry().attribValue('floor_h')
        og = hou.node(h.path() + '/opening_params').geometry()
        sills = [p.attribValue('open_bottom') for p in og.points() if p.attribValue('name') == 'window' and p.attribValue('open_bottom') < fh[0]]
        r['low_sill'] = round(min(sills), 3) if sills else 99.0; pt.setAttribValue('low_sill', r['low_sill'])
        if r['door_y0'] <= 0.3: continue                              # street-level door: keeps its own small step
        h.parm('seed').set(r['seed']); h.parm('palette_choice').set(r['palette'])
        full = rel.geometry()
        ref = hou.Geometry(); ref.loadFromFile(os.path.join(LIB, r['file']))
        if len(full.prims()) != len(ref.prims()): raise SystemExit('%s: the HDA no longer rebuilds the library house' % r['file'])
        st = _stairs_only(full)
        if not st.prims(): continue
        s0 = [p for p in st.prims() if p.attribValue('path').startswith('stairs_500/geo')][0]
        nums = dict(stair_tread=s0.attribValue('stair_tread'), stair_riser_h=s0.attribValue('stair_riser_h'),
                    stair_land_d=s0.attribValue('stair_landing_d'), stair_climb=s0.attribValue('stair_climb'))
        st.saveToFile(os.path.join(STAIRS, stair_name(r['seed'], r['palette'], 0)))          # drop 0 = the library's own
        ns = r['file'].replace('.bgeo.sc', '_ns.bgeo.sc')
        _stairs_only(full, keep=False).saveToFile(os.path.join(LIB, ns))
        r.update({k: round(v, 4) for k, v in nums.items()}); r['file_ns'] = ns
        for k, v in nums.items(): pt.setAttribValue(k, v)
        pt.setAttribValue('file_ns', ns)
        print('split', r['file'], len(st.prims()), 'stair prims', flush=True)
    pts.saveToFile(os.path.join(LIB, 'library_points.bgeo.sc'))
    json.dump(rows, open(os.path.join(LIB, 'library.json'), 'w'), indent=1)
    print('prep: %d raised-entry variants split' % sum(1 for r in rows if r.get('file_ns')))


if __name__ == '__main__':
    if '--prep' in sys.argv: prep()
    elif '--bake' in sys.argv: bake([tuple(j) for j in json.load(open(sys.argv[sys.argv.index('--bake') + 1]))])
    else: print(__doc__)

"""
karma_preview.py - Karma still of an Isaac export (isaac_export/sf_seed<N>/scene.usd) with the project's MaterialX looks
(hython; read-only: never writes the export, never saves a scene). For judging fidelity without an Isaac GPU run.

    hython karma_preview.py --seed 4 --cam /World/content/cam_robot --frame 1 --out render/review/x.png
    hython karma_preview.py --seed 4 --eye x y z --target x y z --out ...      (world, Z-up, metres)

The export binds MDL looks (Isaac). Here every material subset is re-bound to the same-named material of
--mtlx (default materials/house_materials_v23.mtlx, Karma), instances are made editable, and the export's own (Isaac-calibrated) sun
+ sky dome light it, scaled by --light-scale.
"""
import argparse, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--seed', type=int, default=4)
ap.add_argument('--cam', default='')
ap.add_argument('--frame', type=float, default=1)
ap.add_argument('--range', type=int, nargs=3, metavar=('START', 'END', 'STEP'),
                help='render a frame range in one session; --out gets the frame number (x.png -> x.0123.png)')
ap.add_argument('--entry', default='scene.usd', help='stage file in the seed folder, e.g. scene_traffic.usda (moving cars + wind)')
ap.add_argument('--eye', type=float, nargs=3)
ap.add_argument('--target', type=float, nargs=3)
ap.add_argument('--focal', type=float, default=18.0, help='mm on a 36 mm aperture (with --eye)')
ap.add_argument('--out', required=True)
ap.add_argument('--dir', default='', help='export folder to render instead of isaac_export/sf_seed<N> (e.g. a parameter variant)')
ap.add_argument('--mtlx', default=os.path.join(HERE, 'materials', 'house_materials_v23.mtlx'))
ap.add_argument('--res', type=int, nargs=2, default=(1280, 720))
ap.add_argument('--spp', type=int, default=48)
ap.add_argument('--dome-rx', type=float, default=90.0, help='Karma maps a dome latlong Y-up; the Z-up export needs it turned (Isaac does this itself)')
ap.add_argument('--tod', default='', help='time_of_day variant (morning, midday, dusk, night, fog); default: as exported')
ap.add_argument('--fog', type=float, default=0.0, help='Karma fog box density (1/m), e.g. 0.006 for the fog look (Isaac uses RTX fog from scene_fog.usda)')
ap.add_argument('--sky-set', default='', help="swap the dome image for another sky set: photo (materials/skies_photo) or clouds "
                "(materials/skies_clouds); its strength is rescaled by the sets' mean luminances, as the exporter does")
ap.add_argument('--light-scale', type=float, default=0.001, help="the export's lights are Isaac-calibrated (sun 4000, dome ~1600); Karma wants ~1/1000")
ap.add_argument('--sun-el', type=float, default=None, help='preview only: sun elevation in degrees (default: as exported)')
ap.add_argument('--sun-az', type=float, default=None, help='preview only: sun azimuth, degrees anticlockwise from +X in the Z-up world')
ap.add_argument('--sun-scale', type=float, default=1.0, help='preview only: multiply the sun intensity')
ap.add_argument('--dome-scale', type=float, default=1.0, help='preview only: multiply the sky dome intensity')
a = ap.parse_args()
import json
SKYSWAP = {}
if a.sky_set:
    old = json.load(open(os.path.join(HERE, 'materials', 'skies', 'skies.json')))
    new = json.load(open(os.path.join(HERE, 'materials', 'skies_' + a.sky_set, 'skies.json')))
    for tod in old:
        if tod in new:
            SKYSWAP[old[tod]['file']] = (os.path.join(HERE, 'materials', 'skies_' + a.sky_set, new[tod]['file']),
                                         old[tod]['mean_luminance'] / new[tod]['mean_luminance'])
import hou

scene = os.path.join(os.path.abspath(a.dir) if a.dir else os.path.join(HERE, 'isaac_export', 'sf_seed%d' % a.seed), a.entry)
hou.setFps(60)                                  # the export's timeCodesPerSecond: frame N = time code N
_man = os.path.join(os.path.dirname(scene), 'manifest.json')
ROOMGLOW = json.load(open(_man)).get('room_glow_by_time_of_day', {}) if os.path.exists(_man) else {}
LITHOUSES = json.load(open(_man)).get('room_lit_houses', {}) if os.path.exists(_man) else {}
st = hou.node('/stage')
sub = st.createNode('sublayer'); sub.parm('filepath1').set(scene)
mtl = st.createNode('reference::2.0'); mtl.setInput(0, sub)
mtl.parm('primpath1').set('/preview_mtlx'); mtl.parm('filepath1').set(os.path.abspath(a.mtlx))
mtl_off = st.createNode('reference::2.0'); mtl_off.setInput(0, mtl)      # a second copy: the room look with its lights off
mtl_off.parm('primpath1').set('/preview_mtlx_off'); mtl_off.parm('filepath1').set(os.path.abspath(a.mtlx))
bind = st.createNode('pythonscript'); bind.setInput(0, mtl_off)
bind.parm('python').set(r'''
from pxr import Usd, UsdShade, Sdf
stage = hou.pwd().editableStage()
if %r: stage.GetPrimAtPath('/World').GetVariantSets().GetVariantSet('time_of_day').SetVariantSelection(%r)
mats = {}
for p in Usd.PrimRange(stage.GetPrimAtPath('/preview_mtlx')):
    if p.IsA(UsdShade.Material): mats.setdefault(p.GetName(), p.GetPath())
for p in stage.Traverse():
    if p.IsInstanceable(): p.SetInstanceable(False)          # bindings can't be authored inside instances
n = 0
for p in stage.Traverse():
    if p.GetTypeName() == 'GeomSubset' and p.GetName().startswith('material_'):
        m = mats.get(p.GetName()[len('material_'):])
        if m:
            UsdShade.MaterialBindingAPI.Apply(p).Bind(UsdShade.Material(stage.GetPrimAtPath(m)), UsdShade.Tokens.strongerThanDescendants); n += 1
print('preview: bound', n, 'subsets to', len(mats), 'MaterialX looks')
# window glow follows the time of day like the Isaac export (manifest room_glow_by_time_of_day; Karma's room look is tuned at 1.0)
tod = stage.GetPrimAtPath('/World').GetVariantSets().GetVariantSet('time_of_day').GetVariantSelection()
rg = %r.get(tod)
if rg is not None and 'room' in mats:
    for q in Usd.PrimRange(stage.GetPrimAtPath(mats['room'])):
        e = q.GetAttribute('inputs:emission')
        if e: e.Set(float(rg))
    print('preview: time of day', tod, 'room glow', rg)
# golden / fog: only the households the export lit (manifest room_lit_houses); the rest get the lights-off room copy
lit_lots = %r.get(tod)
if lit_lots is not None and 'room' in mats:
    off = None
    for q in Usd.PrimRange(stage.GetPrimAtPath('/preview_mtlx_off')):
        if q.IsA(UsdShade.Material) and q.GetName() == 'room': off = q
    if off is not None:
        for q in Usd.PrimRange(off):
            e = q.GetAttribute('inputs:emission')
            if e: e.Set(0.0)
        lit_lots = set(lit_lots); k = 0
        hs = stage.GetPrimAtPath('/World/content/houses')
        for hp in (hs.GetChildren() if hs else []):
            try: lot = int(hp.GetName().split('_')[1])
            except Exception: continue
            if lot in lit_lots: continue
            for q in Usd.PrimRange(hp):
                if q.GetTypeName() == 'GeomSubset' and q.GetName() == 'material_room':
                    UsdShade.MaterialBindingAPI.Apply(q).Bind(UsdShade.Material(off), UsdShade.Tokens.strongerThanDescendants); k += 1
        print('preview: lights on in', len(lit_lots), 'houses; off-room bound on', k, 'subsets')
from pxr import UsdLux
for p in stage.Traverse():
    if p.HasAPI(UsdLux.LightAPI):
        a = p.GetAttribute('inputs:intensity')
        if a and a.Get(): a.Set(a.Get() * %r)
    if p.IsA(UsdLux.DistantLight):
        # the export's sun intensity is Isaac-style illuminance; plain UsdLux (Karma) reads it as the RADIANCE of a
        # 0.53 deg disc (~7e-5 sr), i.e. no sun at all. normalize = intensity is the total light, as in Isaac
        p.CreateAttribute('inputs:normalize', Sdf.ValueTypeNames.Bool).Set(True)
    if p.IsA(UsdLux.DomeLight):
        p.CreateAttribute('karma:light:renderlightgeo', Sdf.ValueTypeNames.Bool).Set(True)   # dome seen by the camera
    if p.IsA(UsdLux.DomeLight) and %r:
        from pxr import UsdGeom
        xc = UsdGeom.XformCommonAPI(p); rz = xc.GetXformVectors(Usd.TimeCode.Default())[1][2]   # keep the export's turn about Z
        xc.SetRotate((%r, 0, rz))
    if p.IsA(UsdLux.DomeLight):
        import os
        tf = p.GetAttribute('inputs:texture:file'); swap = %r
        cur = tf.Get().path if tf and tf.Get() else ''
        if os.path.basename(cur) in swap:
            f, k = swap[os.path.basename(cur)]
            tf.Set(Sdf.AssetPath(f)); ia = p.GetAttribute('inputs:intensity'); ia.Set(ia.Get() * k)
            print('preview: sky ->', f, 'x%%.3f' %% k)
''' % (a.tod, a.tod, ROOMGLOW, LITHOUSES, a.light_scale, a.dome_rx, a.dome_rx, SKYSWAP))
last = bind
if a.sun_el is not None or a.sun_az is not None or a.sun_scale != 1.0 or a.dome_scale != 1.0:
    lk = st.createNode('pythonscript'); lk.setInput(0, last)        # lighting test knobs (the export is untouched)
    lk.parm('python').set(r'''
import math
from pxr import Usd, UsdGeom, UsdLux
stage = hou.pwd().editableStage()
el, az, ks, kd = %r, %r, %r, %r
for p in stage.Traverse():
    if p.IsA(UsdLux.DistantLight):
        xc = UsdGeom.XformCommonAPI(p); r = xc.GetXformVectors(Usd.TimeCode.Default())[1]
        rx = 90.0 - el if el is not None else r[0]
        rz = az + 90.0 if az is not None else r[2]          # a light rotated (rx, 0, rz) points at the sun azimuth rz - 90
        xc.SetRotate((rx, 0, rz))
        ia = p.GetAttribute('inputs:intensity'); ia.Set(ia.Get() * ks)
    if p.IsA(UsdLux.DomeLight):
        ia = p.GetAttribute('inputs:intensity'); ia.Set(ia.Get() * kd)
''' % (a.sun_el, a.sun_az, a.sun_scale, a.dome_scale))
    last = lk
if a.fog > 0:                                   # Karma: a uniform fog volume over the whole map
    fb = st.createNode('karmafogbox'); fb.setInput(0, last)
    fb.parm('density').set(a.fog); fb.parm('scale').set(1500)          # a 1.5 km box round the origin: the whole map
    fb.parm('sz').set(0.14)                                            # but only ~200 m tall (stage Z-up): a low marine layer
    fb.parm('shadow').set(0.05)    # like Isaac's RTX distance fog: it hides the distance but barely dims the sun / sky light
    for c, v in zip('rgb', (0.80, 0.82, 0.84)): fb.parm('color' + c).set(v)
    last = fb
camp = a.cam
if not camp:
    cam = st.createNode('camera'); cam.setInput(0, last); cam.parm('primpath').set('/preview_cam')
    e, t = hou.Vector3(a.eye), hou.Vector3(a.target)
    d = (t - e).normalized()
    # Z-up world: build the camera matrix directly (camera looks down -Z, up +Y in its own frame)
    zc = -d; up = hou.Vector3(0, 0, 1); xc = up.cross(zc).normalized(); yc = zc.cross(xc)
    m = hou.Matrix4((xc[0], xc[1], xc[2], 0, yc[0], yc[1], yc[2], 0, zc[0], zc[1], zc[2], 0, e[0], e[1], e[2], 1))
    cam.parmTuple('t').set(m.extractTranslates()); cam.parmTuple('r').set(m.extractRotates())
    cam.parm('focalLength').set(a.focal / 10.0); cam.parm('horizontalAperture').set(3.6)
    cam.parm('verticalAperture').set(3.6 * a.res[1] / a.res[0])
    cam.parm('clippingRange2').set(5000)
    last = cam; camp = '/preview_cam'
kr = st.createNode('karma'); kr.setInput(0, last); kr.parm('camera').set(camp)
kr.parm('resolutionx').set(a.res[0]); kr.parm('resolutiony').set(a.res[1])
for p in ('samplesperpixel', 'karma_samplesperpixel'):
    if kr.parm(p): kr.parm(p).set(a.spp)
out = os.path.abspath(a.out); os.makedirs(os.path.dirname(out), exist_ok=True)
rop = kr.node('rop')
if a.range:
    base, ext = os.path.splitext(out)
    fr = list(range(a.range[0], a.range[1] + 1, a.range[2]))
    for f in fr:                                # one frame per Execute, like the single-frame path
        kr.parm('picture').set('%s.%04d%s' % (base, f, ext))
        hou.setFrame(f)
        (rop.render(frame_range=(f, f), verbose=False) if rop else kr.parm('execute').pressButton())
    done = sum(os.path.exists('%s.%04d%s' % (base, f, ext)) for f in fr)
    print(base + '.####' + ext, done, 'of', len(fr), 'frames')
else:
    kr.parm('picture').set(out)
    hou.setFrame(a.frame)
    (rop.render(frame_range=(a.frame, a.frame), verbose=False) if rop else kr.parm('execute').pressButton())
    print(out, os.path.exists(out))

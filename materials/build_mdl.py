"""
build_mdl.py - MaterialX -> MDL for Isaac Sim (hython, or any Python with MaterialX 1.38 + its MDL generator):

    hython materials/build_mdl.py [--mtlx materials/house_materials_v16.mtlx] [--out materials/mdl]

Isaac's RTX renderer translates MaterialX to MDL at load time anyway. Doing it here, with MaterialX's own MDL shader
generator, gives the same look but turns each material into ONE USD shader prim pointing at a .mdl module (instead
of a ~240-node network), which makes per-asset material copies cheap, so houses can be fully instanced.
Writes:
    <out>/<material>.mdl           one module per material, exporting material <material>
    <out>/materialx/*.mdl          MaterialX's MDL support library the generated code imports (shipped alongside)
    <out>/materials.json           name -> {module, subIdentifier} for the USD side
Karma keeps using the .mtlx (Karma can't render MDL); build_materials.py stays the single source of both.

FOR ISAAC SIM 6.2: run with MaterialX 1.39.4 or 1.39.5 (they emit "mdl 1.10"; Isaac's MDL compiler stops at 1.10 and its
bundled library /isaac-sim/kit/mdl/mtlx/materialx/ has stdlib/pbrlib _1_6.._1_10, no swizzle) and --no-support:
    uv venv mx && uv pip install --python mx/bin/python "materialx==1.39.5"
    MATERIALX_SEARCH_PATH=mx/lib/python3.11/site-packages/MaterialX mx/bin/python materials/build_mdl.py --no-support --isaac-compat
(--isaac-compat: Isaac's pbrlib_1_10 is from an earlier 1.39 release without mxp_retroreflective; 1.39.1-1.39.3 have no
macOS wheels, so the false-valued argument is dropped instead, which is exactly the default)
Houdini's MaterialX 1.38.10 output needs ::materialx::swizzle and an older mx_surface signature (fails in Isaac);
MaterialX 1.39.6 emits MDL 1.11 (unsupported).
"""
import argparse, json, os, re, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--mtlx', default=os.path.join(HERE, 'house_materials_v16.mtlx'))
ap.add_argument('--out', default=os.path.join(HERE, 'mdl'))
ap.add_argument('--no-support', action='store_true', help="don't ship MaterialX's MDL support modules (use the renderer's own, e.g. Isaac's)")
ap.add_argument('--isaac-compat', action='store_true',
                help="Isaac Sim 6.2's bundled pbrlib_1_10 predates the mxp_retroreflective argument: drop it where it is false "
                     "(false is the default, so the look is unchanged); fail if any material needs it true")
a = ap.parse_args()

import MaterialX as mx
import MaterialX.PyMaterialXGenShader as mxgs
import MaterialX.PyMaterialXGenMdl as mxmdl

# MaterialX standard libraries (Houdini ships them beside its MaterialX install)
libroot = None
for c in [os.environ.get('MATERIALX_SEARCH_PATH', ''),
          os.path.join(os.environ.get('HH', ''), 'materialx'),
          '/Applications/Houdini/Houdini20.5.370/Frameworks/Houdini.framework/Versions/20.5/Resources/houdini/materialx']:
    if c and os.path.isdir(os.path.join(c, 'libraries')):
        libroot = c; break
if not libroot: raise SystemExit('MaterialX libraries not found; set MATERIALX_SEARCH_PATH')
search = mx.FileSearchPath(libroot)
stdlib = mx.createDocument()
mx.loadLibraries(['libraries'], search, stdlib)

doc = mx.createDocument()
doc.importLibrary(stdlib)
mx.readFromXmlFile(doc, a.mtlx)
ok, msg = doc.validate()
if not ok: print('validate warnings:', msg[:2000])

gen = mxmdl.MdlShaderGenerator.create()
ctx = mxgs.GenContext(gen)
ctx.registerSourceCodeSearchPath(search)
ctx.getOptions().targetColorSpaceOverride = 'lin_rec709'

os.makedirs(a.out, exist_ok=True)
index, fails = {}, []
for elem in mxgs.findRenderableElements(doc):
    if elem.getCategory() != 'surfacematerial':
        continue
    name = elem.getName()
    try:
        shader = gen.generate(name, elem, ctx)
        code = shader.getSourceCode(mxgs.PIXEL_STAGE)
    except Exception as e:
        fails.append((name, str(e)[:300])); continue
    # the exported material in the module: "export material <name>(" (generated), keep the name stable
    if a.isaac_compat:
        if re.search(r'mxp_retroreflective:\s*true', code):
            raise SystemExit('%s needs retroreflective = true, which Isaac 6.2 cannot express' % name)
        code = re.sub(r'mxp_retroreflective:\s*false,\s*', '', code)
    # stable parameter name for the room's emission strength: the generated name (room_shader_92_emission) changes whenever
    # the network changes, and exporters override it per time of day
    code = re.sub(r'\b%s_shader_\d+_emission\b' % name, '%s_emission' % name, code)
    m = re.search(r'export\s+material\s+(\w+)\s*\(', code)
    sub = m.group(1) if m else name
    open(os.path.join(a.out, name + '.mdl'), 'w').write(code)            # materialx/ sits beside it, so imports resolve
    index[name] = {'module': '%s.mdl' % name, 'subIdentifier': sub}

# ship MaterialX's MDL support modules (materialx::stdlib..., pbrlib..., hsv, sampling ...)
src_mdl = os.path.join(libroot, 'libraries', 'mdl', 'materialx')
dst_mdl = os.path.join(a.out, 'materialx')
if os.path.isdir(dst_mdl): shutil.rmtree(dst_mdl)
if not a.no_support and os.path.isdir(src_mdl): shutil.copytree(src_mdl, dst_mdl)
json.dump(index, open(os.path.join(a.out, 'materials.json'), 'w'), indent=1)
print('MaterialX %s -> MDL: %d materials, %d failed %s; support modules: %d files'
      % (mx.getVersionString(), len(index), len(fails), fails, len(os.listdir(dst_mdl)) if os.path.isdir(dst_mdl) else 0))

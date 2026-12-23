# houses_packed (Python SOP, input 0: house_points): one packed primitive per placed house. Each library variant file
# (library/houses/<file>) is loaded ONCE and frozen; every house using that variant gets a packed prim sharing the same
# embedded geometry, rotated by the point's orient. Shared geometry = instancing: in Solaris the SOP Import turns
# identical packed geometry into native USD instances, so 300 houses cost about as much as the variants they use.
# (Houdini preview path. The Isaac path will reference per-variant USD assets instead; see SF_NEIGHBOURHOOD_PLAN.md.)
import hou
node = hou.pwd()
geo = node.geometry()
src = node.inputs()[0].geometry()
lib = hou.text.expandString('$HIP/library/houses/')
stairs = hou.text.expandString('$HIP/library/stairs/')
grp = src.findPointGroup('house_pts')
geo.clear()
for a in ('proto', 'lot_id'):
    geo.addAttrib(hou.attribType.Prim, a, 0)
geo.addAttrib(hou.attribType.Prim, 'file', '')
cache = {}
if grp is not None:
    for pt in grp.points():
        f = pt.attribValue('file')
        if f not in cache:
            g = hou.Geometry(); g.loadFromFile(lib + f)
            cache[f] = g.freeze()
        q = pt.attribValue('orient')
        rot = hou.Quaternion(q[0], q[1], q[2], q[3]).extractRotationMatrix3()
        pk = geo.createPacked('PackedGeometry')
        pk.setEmbeddedGeometry(cache[f])
        pk.setTransform(hou.Matrix4(rot))
        pk.vertex(0).point().setPosition(pt.position())
        pk.setAttribValue('proto', pt.attribValue('proto'))
        pk.setAttribValue('lot_id', pt.attribValue('lot_id'))
        pk.setAttribValue('file', f)
        sf = pt.attribValue('stair_file') if src.findPointAttrib('stair_file') else ''
        if sf:                                   # this lot's own front stairs (stair_kit.py): same frame as the house
            if sf not in cache:
                g = hou.Geometry(); g.loadFromFile(stairs + sf)
                cache[sf] = g.freeze()
            ps = geo.createPacked('PackedGeometry')
            ps.setEmbeddedGeometry(cache[sf]); ps.setTransform(hou.Matrix4(rot))
            ps.vertex(0).point().setPosition(pt.position())
            ps.setAttribValue('proto', pt.attribValue('proto')); ps.setAttribValue('lot_id', pt.attribValue('lot_id'))
            ps.setAttribValue('file', sf)

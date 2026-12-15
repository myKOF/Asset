"""Dump welded mesh (positions, triangles, dominant bone, uv, base colour sample) to an npz for offline analysis."""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a[0])
o = bpy.data.objects['Mesh_0']
me = o.data
me.calc_loop_triangles()
co = np.array([v.co[:] for v in me.vertices])
names = [g.name.replace('mixamorig:', '') for g in o.vertex_groups]
W = np.zeros((len(me.vertices), len(names)))
for v in me.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
tris = np.array([t.vertices[:] for t in me.loop_triangles])
uvl = me.uv_layers.active.data
tuv = np.array([[uvl[l].uv[:] for l in t.loops] for t in me.loop_triangles])
# base colour image
img = None
for n in o.active_material.node_tree.nodes:
    if n.type == 'BSDF_PRINCIPLED':
        lk = n.inputs['Base Color'].links
        if lk:
            img = lk[0].from_node.image
px = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4) if img else np.zeros((1, 1, 4))
rig = bpy.data.objects['SmartRigArmature']
bones = {b.name.replace('mixamorig:', ''): (list(b.head_local), list(b.tail_local)) for b in rig.data.bones}
import json
np.savez_compressed(a[1], co=co, W=W, tris=tris, tuv=tuv, tex=px[::4, ::4, :3].astype(np.float32))
open(a[1] + '.json', 'w').write(json.dumps({'names': names, 'bones': bones}))
print('DUMP_OK', co.shape, tris.shape)

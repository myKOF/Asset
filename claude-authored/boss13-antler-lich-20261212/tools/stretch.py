"""Color the mesh by edge stretch at CLIP frame F. args: OUT CLIP F views"""
import bpy, sys, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
OUT, CLIP, F = a[0], a[1], int(a[2]); VIEWS = a[3].split(',')
sc = bpy.context.scene
body = bpy.data.objects['BOSS13_Body']; rig = bpy.data.objects['BOSS13_Armature']
rig.animation_data.action = bpy.data.actions[CLIP]
try:
    rig.animation_data.action_slot = bpy.data.actions[CLIP].slots[0]
except Exception:
    pass
for o in sc.objects:
    if o not in (body, rig): o.hide_render = True
me = body.data
E = np.array([e.vertices[:] for e in me.edges])
r0 = np.array([v.co[:] for v in me.vertices])
sc.frame_set(F)
dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg); m = ev.to_mesh()
p = np.array([v.co[:] for v in m.vertices]); ev.to_mesh_clear()
l0 = np.linalg.norm(r0[E[:, 0]] - r0[E[:, 1]], axis=1); l1 = np.linalg.norm(p[E[:, 0]] - p[E[:, 1]], axis=1)
st = np.abs(np.log(np.maximum(l1, 1e-6) / np.maximum(l0, 1e-6)))
vs = np.zeros(len(r0)); np.maximum.at(vs, E[:, 0], st); np.maximum.at(vs, E[:, 1], st)
print('STRETCH >0.5 verts', int((vs > 0.5).sum()), '>1.0', int((vs > 1.0).sum()))
gn = {g.index: g.name for g in body.vertex_groups}
bad = np.where(vs > 0.7)[0]
from collections import Counter
cnt = Counter()
for i in bad:
    gs = sorted(((g.weight, gn[g.group]) for g in me.vertices[i].groups), reverse=True)
    cnt[' / '.join(n for w, n in gs[:3])] += 1
for k, v in cnt.most_common(12): print('  ', v, k)
ca = me.color_attributes.new('sc', 'FLOAT_COLOR', 'POINT')
for i in range(len(r0)):
    s = min(1.0, vs[i] / 1.0)
    ca.data[i].color = (0.15 + 0.85 * s, 0.15 + 0.6 * (1 - s) * 0.3, 0.3 * (1 - s), 1)
mt = bpy.data.materials.new('sm'); mt.use_nodes = True; nt = mt.node_tree
for n in list(nt.nodes): nt.nodes.remove(n)
at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_name = 'sc'
em = nt.nodes.new('ShaderNodeEmission'); on = nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(at.outputs['Color'], em.inputs['Color']); nt.links.new(em.outputs[0], on.inputs['Surface'])
me.materials.clear(); me.materials.append(mt)
sc.render.engine = 'BLENDER_EEVEE'; sc.view_settings.view_transform = 'Standard'
sc.render.resolution_x = sc.render.resolution_y = 520
w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (0, 0, 0, 1)
cd = bpy.data.cameras.new('C'); cd.type = 'ORTHO'; cd.ortho_scale = 2.0
cam = bpy.data.objects.new('C', cd); sc.collection.objects.link(cam); sc.camera = cam
T = Vector((0, -0.2, 1.2))
POS = {'front': (0, -7, 1.6), 'q34L': (4.6, -5.6, 2.9), 'q34': (-4.6, -5.6, 2.9), 'left': (7, -0.3, 1.5), 'top': (0.01, -0.3, 8)}
for nm in VIEWS:
    cam.location = POS[nm]; cam.rotation_euler = (T - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = f'{OUT}_{nm}.png'; bpy.ops.render.render(write_still=True)

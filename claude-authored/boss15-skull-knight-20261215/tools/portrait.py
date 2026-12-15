import bpy, sys
from mathutils import Vector
import os
src, out = [os.path.abspath(p) for p in sys.argv[sys.argv.index('--') + 1:][:2]]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=src)
arm = [o for o in scene.objects if o.type == 'ARMATURE'][0]
ad = arm.animation_data
for t in list(ad.nla_tracks): ad.nla_tracks.remove(t)
ad.action = bpy.data.actions['Walk']; ad.action_slot = ad.action.slots[0]
scene.frame_set(0)
dg = bpy.context.evaluated_depsgraph_get()
pts = []
for o in scene.objects:
    if o.type == 'MESH':
        ev = o.evaluated_get(dg)
        pts += [ev.matrix_world @ v.co for v in ev.data.vertices]
low = Vector([min(p[i] for p in pts) for i in range(3)]); high = Vector([max(p[i] for p in pts) for i in range(3)])
h = high.z - low.z
head_top = max(p.z for p in pts if abs(p.x - (arm.matrix_world @ arm.pose.bones['Head'].head).x) < 0.25 and abs(p.y - (arm.matrix_world @ arm.pose.bones['Head'].head).y) < 0.25)
head = arm.matrix_world @ arm.pose.bones['Head'].head
target = Vector((head.x - 0.10, head.y, head_top - 0.66))   # half body: horns to waist, sword guard and shield rim in frame
cd = bpy.data.cameras.new('Portrait'); cd.type = 'ORTHO'; cd.ortho_scale = 1.65
cam = bpy.data.objects.new('Portrait', cd); scene.collection.objects.link(cam)
cam.location = target + Vector((-1.1, -4.8, 0.45))   # a little to the right front: the sword side
cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.camera = cam
w = bpy.data.worlds.new('Studio'); w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (.45, .50, .58, 1)
w.node_tree.nodes['Background'].inputs[1].default_value = .7
scene.world = w
for name, loc, pw in [('Key', (-3, -4, 5), 650), ('Fill', (4, -2, 3), 450), ('Rim', (1, 3, 4), 800)]:
    l = bpy.data.lights.new(name, 'AREA'); l.energy, l.shape, l.size = pw, 'DISK', 4
    o = bpy.data.objects.new(name, l); scene.collection.objects.link(o); o.location = loc
    o.rotation_euler = (target - o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
scene.eevee.taa_render_samples = 32
scene.view_settings.view_transform = 'AgX'
scene.render.resolution_x = scene.render.resolution_y = 1080
scene.render.film_transparent = True
scene.render.image_settings.file_format = 'PNG'; scene.render.image_settings.color_mode = 'RGBA'
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print('PORTRAIT_OK', out, round(h, 2), round(head_top, 2))

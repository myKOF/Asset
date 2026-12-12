"""Re-import the exported GLB in a clean scene and render frames of one clip.

blender -b --factory-startup -P render.py -- boss12.glb OUT_DIR CLIP f1,f2,... [views] [res]
views: comma list of side,q34,front,back (default side,q34)
"""
import bpy, sys, math
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
GLB, OUT, CLIP = a[0], a[1], a[2]
FR = [int(x) for x in a[3].split(',')]
VIEWS = a[4].split(',') if len(a) > 4 else ['side', 'q34']
RES = int(a[5]) if len(a) > 5 else 400
ZOOM = float(a[6]) if len(a) > 6 else 3.0
TZ = float(a[7]) if len(a) > 7 else 1.45
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=GLB)
rig = [o for o in sc.objects if o.type == 'ARMATURE'][0]
ad = rig.animation_data
for tr in list(ad.nla_tracks):
    ad.nla_tracks.remove(tr)
act = bpy.data.actions[CLIP]
ad.action = act
ad.action_slot = act.slots[0]
bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0))
floor = bpy.context.object
m = bpy.data.materials.new('Floor'); m.use_nodes = True
nt = m.node_tree; b = nt.nodes['Principled BSDF']
chk = nt.nodes.new('ShaderNodeTexChecker'); chk.inputs['Scale'].default_value = 28
chk.inputs['Color1'].default_value = (0.36, 0.34, 0.32, 1); chk.inputs['Color2'].default_value = (0.24, 0.22, 0.21, 1)
nt.links.new(chk.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.9
floor.data.materials.append(m)
w = bpy.data.worlds.new('W'); w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.42, 0.45, 0.52, 1)
w.node_tree.nodes['Background'].inputs[1].default_value = 0.9
sc.world = w
for name, rot, power in [('Key', (math.radians(50), 0, math.radians(-35)), 4.0),
                         ('Rim', (math.radians(60), 0, math.radians(150)), 3.0)]:
    ld = bpy.data.lights.new(name, 'SUN'); ld.energy = power
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); lo.rotation_euler = rot
sc.render.engine = 'BLENDER_EEVEE'
sc.eevee.taa_render_samples = 16
sc.view_settings.view_transform = 'AgX'
sc.render.resolution_x = sc.render.resolution_y = RES
sc.render.image_settings.file_format = 'PNG'
cd = bpy.data.cameras.new('Cam'); cd.type = 'ORTHO'; cd.ortho_scale = ZOOM
cam = bpy.data.objects.new('Cam', cd); sc.collection.objects.link(cam); sc.camera = cam
target = Vector((0, -0.35 if ZOOM > 2 else -0.15, TZ))
POS = {'side': Vector((-7, -0.35, 1.6)), 'q34': Vector((-4.6, -5.6, 2.9)), 'front': Vector((0, -7, 1.6)),
       'back': Vector((0.0, 7.0, 2.2))}
for view in VIEWS:
    cam.location = POS[view]
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    for f in FR:
        sc.frame_set(f)
        sc.render.filepath = f'{OUT}/{view}_{f:03d}.png'
        bpy.ops.render.render(write_still=True)
print('RENDER_OK')

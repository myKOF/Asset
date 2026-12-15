"""Re-import the exported GLB in a clean scene and render the Run clip from two cameras.

blender -b --factory-startup -P render.py -- boss15.glb OUT_DIR CLIP [frames]
A scrolling checker floor moves at the in-place ground speed: planted feet should stick to it.
"""
import bpy, sys, math, json
from pathlib import Path
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:]
GLB, OUT, CLIP = args[0], args[1], args[2]
PARAMS = json.loads((Path(GLB).parent / 'params.json').read_text())['clips'][CLIP]
N = PARAMS['frames'] + (0 if PARAMS['speed'] else 1)   # loops skip the repeated last frame
FRAMES = [int(x) for x in args[3].split(',')] if len(args) > 3 else list(range(N))
SPEED = PARAMS['speed']   # in-place ground speed (m per frame) written by build_anim.py
TILE = 0.25

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=GLB)
rig = [o for o in sc.objects if o.type == 'ARMATURE'][0]
acts = [a.name for a in bpy.data.actions]
ad = rig.animation_data
run = bpy.data.actions[CLIP]
ad.action = run
ad.action_slot = run.slots[0]
for tr in list(ad.nla_tracks):
    ad.nla_tracks.remove(tr)
print('REIMPORT', json.dumps({'bones': len(rig.data.bones), 'actions': acts,
                              'range': list(run.frame_range)}))

# floor with checker texture
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0))
floor = bpy.context.object
mat = bpy.data.materials.new('Floor'); mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes['Principled BSDF']
chk = nt.nodes.new('ShaderNodeTexChecker')
chk.inputs['Scale'].default_value = 12 / (2 * TILE)
chk.inputs['Color1'].default_value = (0.33, 0.30, 0.28, 1)
chk.inputs['Color2'].default_value = (0.20, 0.18, 0.17, 1)
nt.links.new(chk.outputs['Color'], bsdf.inputs['Base Color'])
bsdf.inputs['Roughness'].default_value = 0.9
floor.data.materials.append(mat)

world = bpy.data.worlds.new('W'); world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0.16, 0.17, 0.2, 1)
world.node_tree.nodes['Background'].inputs[1].default_value = 0.6
sc.world = world
for name, rot, power in [('Key', (math.radians(50), 0, math.radians(-35)), 4.0),
                         ('Rim', (math.radians(60), 0, math.radians(150)), 2.5)]:
    ld = bpy.data.lights.new(name, 'SUN'); ld.energy = power; ld.angle = math.radians(8)
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); lo.rotation_euler = rot

try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.eevee.taa_render_samples = 16
sc.view_settings.view_transform = 'AgX'
sc.render.resolution_x = sc.render.resolution_y = 480
sc.render.image_settings.file_format = 'PNG'

cam_d = bpy.data.cameras.new('Cam'); cam_d.lens = 62 if CLIP == 'Die' else 70
cam = bpy.data.objects.new('Cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam
target = Vector((0.0, -0.25, 0.80)) if CLIP == 'Die' else Vector((-0.05, -0.2, 1.05))
# side: from the character's right (sword arm); q34: front-left (shield side)
VIEWS = {'side': Vector((-6.4, -0.2, 1.2)), 'q34': Vector((4.0, -5.0, 1.7))}

for view, loc in VIEWS.items():
    cam.location = loc
    cam.rotation_euler = (target - loc).to_track_quat('-Z', 'Y').to_euler()
    for f in FRAMES:
        sc.frame_set(f)
        floor.location.y = (SPEED * f) % (2 * TILE)
        sc.render.filepath = f'{OUT}/{view}_{f:03d}.png'
        bpy.ops.render.render(write_still=True)
print('RENDER_OK', sc.render.engine)


"""Apply a new BOSS14 material to the approved Blender mesh and rig."""
import sys
from pathlib import Path

import bpy

args = sys.argv[sys.argv.index('--') + 1:]
blend, variant, destination = map(Path, args[:3])
tier = int(args[3]) if len(args) > 3 else 2
if tier not in (2, 3):
    raise ValueError('Material tier must be 2 or 3')
bpy.ops.wm.open_mainfile(filepath=str(blend))
scene = bpy.context.scene
rig = bpy.data.objects['SmartRigArmature']
mesh = bpy.data.objects['Mesh_0']
initial_objects = set(scene.objects)
initial_actions = set(bpy.data.actions)
initial_materials = set(bpy.data.materials)
initial_images = set(bpy.data.images)

bpy.ops.import_scene.gltf(filepath=str(variant))
imported = [ob for ob in scene.objects if ob not in initial_objects]
surface, = [ob for ob in imported if ob.type == 'MESH' and len(ob.data.polygons) == 10000]
assert len(surface.data.materials) == 1
mesh.data.materials[0] = surface.data.materials[0]
for ob in imported:
    bpy.data.objects.remove(ob, do_unlink=True)
for action in tuple(bpy.data.actions):
    if action not in initial_actions:
        bpy.data.actions.remove(action)
for mat in initial_materials:
    if mat.users == 0:
        bpy.data.materials.remove(mat)
for image in initial_images:
    if image.users == 0:
        bpy.data.images.remove(image)

bpy.data.actions['Run_02'].name = 'Walk'
assert {act.name for act in bpy.data.actions} == {'Walk', 'Attack1', 'Attack2', 'Attack3', 'Die'}
rig.animation_data.action = None
for bone in rig.pose.bones:
    bone.matrix_basis.identity()
scene.frame_set(0)
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True)
mesh.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.export_scene.gltf(
    filepath=str(destination / f'boss14_lv{tier}.glb'), export_format='GLB', use_selection=True,
    export_animations=True, export_animation_mode='ACTIONS', export_frame_range=False,
    export_force_sampling=False, export_optimize_animation_size=True, export_image_format='AUTO',
    export_anim_single_armature=True, export_influence_nb=4, export_rest_position_armature=True
)
rig.animation_data.action = bpy.data.actions['Attack3']
scene.frame_set(0)
bpy.ops.file.pack_all()
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(destination / f'BOSS14_lv{tier}.blend'))

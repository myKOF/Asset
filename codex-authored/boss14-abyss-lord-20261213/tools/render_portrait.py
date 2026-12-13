"""Render BOSS14's face and shoulders from the approved model."""
import bpy, sys
from mathutils import Vector
source,output=sys.argv[sys.argv.index('--')+1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
bpy.ops.import_scene.gltf(filepath=source)
arm=next(obj for obj in scene.objects if obj.type=='ARMATURE')
arm.animation_data.use_nla=False
arm.animation_data.action=None
for b in arm.pose.bones:
    b.matrix_basis.identity()
bpy.context.view_layer.update()
scene.render.engine='BLENDER_EEVEE'
scene.render.resolution_x=scene.render.resolution_y=1024
scene.render.resolution_percentage=100
scene.render.film_transparent=True
scene.render.image_settings.color_mode='RGBA'
scene.view_settings.view_transform='AgX'
scene.view_settings.exposure=-.65
world=bpy.data.worlds.new('Portrait ambient')
world.use_nodes=True
world.node_tree.nodes['Background'].inputs[0].default_value=(.36,.42,.55,1)
world.node_tree.nodes['Background'].inputs[1].default_value=.24
scene.world=world

def area(name,where,power,color,size):
    data=bpy.data.lights.new(name,'AREA')
    data.energy,data.color,data.shape,data.size=power,color,'DISK',size
    ob=bpy.data.objects.new(name,data)
    scene.collection.objects.link(ob)
    ob.location=where
    ob.rotation_euler=(Vector((-.025,-.085,1.45))-ob.location).to_track_quat('-Z','Y').to_euler()
area('Key',(1.06,-2.7,3.5),380,(1,.84,.75),2.7)
area('Fill',(-1.9,-2.5,2.07),245,(.75,.83,1),2.4)
area('Rim',(.78,1.8,2.95),530,(.74,.64,1),2.25)
cam=bpy.data.objects.new('Portrait',bpy.data.cameras.new('Portrait'))
scene.collection.objects.link(cam)
cam.data.type='ORTHO'
cam.data.ortho_scale=1.24
cam.location=Vector((1.46,-5.28,2.03))
cam.rotation_euler=(Vector((-.052,-.09,1.355))-cam.location).to_track_quat('-Z','Y').to_euler()
scene.camera=cam
scene.render.filepath=output
bpy.ops.render.render(write_still=True)

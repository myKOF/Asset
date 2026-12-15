"""Static renders of a GLB from several views (rest pose or a given action frame).

blender -b --factory-startup -P still.py -- IN.glb OUT_PREFIX [views] [action:frame] [weights] [res]
views: comma list of front,back,left,right,q34,q34b,top,feet,hands
weights: 'dom' colours each vertex by its dominant bone (vertex colours, flat shading)
"""
import bpy, sys, math, colorsys
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
GLB, OUT = a[0], a[1]
VIEWS = (a[2] if len(a) > 2 else 'front,left,back,q34').split(',')
ACT = a[3] if len(a) > 3 and a[3] != '-' else None
WMODE = a[4] if len(a) > 4 and a[4] != '-' else None
RES = int(a[5]) if len(a) > 5 else 640

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=GLB)
for o in list(sc.objects):
    if o.type == 'MESH' and o.name.startswith('Icosphere'):
        bpy.data.objects.remove(o)
rig = next((o for o in sc.objects if o.type == 'ARMATURE'), None)
meshes = [o for o in sc.objects if o.type == 'MESH']
if rig and rig.animation_data:
    for tr in list(rig.animation_data.nla_tracks):
        rig.animation_data.nla_tracks.remove(tr)
    rig.animation_data.action = None
if rig:
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.rotation_euler = (0, 0, 0); pb.scale = (1, 1, 1)
if ACT and rig:
    name, fr = ACT.split(':')
    act = bpy.data.actions[name]
    rig.animation_data.action = act
    rig.animation_data.action_slot = act.slots[0]
    sc.frame_set(int(fr))

if WMODE == 'dom':
    names = sorted({vg.name for m in meshes for vg in m.vertex_groups})
    pal = {}
    for i, n in enumerate(names):
        h = (i * 0.618034) % 1.0
        pal[n] = colorsys.hsv_to_rgb(h, 0.75, 0.95)
    mat = bpy.data.materials.new('W'); mat.use_nodes = True
    nt = mat.node_tree
    at = nt.nodes.new('ShaderNodeVertexColor'); at.layer_name = 'dom'
    em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(at.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    for m in meshes:
        me = m.data
        ca = me.color_attributes.new('dom', 'FLOAT_COLOR', 'POINT')
        for v in me.vertices:
            if not v.groups:
                c = (0.2, 0.2, 0.2)
            else:
                g = max(v.groups, key=lambda g: g.weight)
                c = pal[m.vertex_groups[g.group].name]
                c = tuple(x * (0.35 + 0.65 * g.weight) for x in c)
            ca.data[v.index].color = (*c, 1)
        me.materials.clear(); me.materials.append(mat)
    print('LEGEND', {n: tuple(round(x, 2) for x in c) for n, c in pal.items()})

world = bpy.data.worlds.new('W'); world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0.16, 0.17, 0.2, 1)
world.node_tree.nodes['Background'].inputs[1].default_value = 0.7
sc.world = world
for name, rot, power in [('Key', (math.radians(50), 0, math.radians(-35)), 4.0),
                         ('Rim', (math.radians(60), 0, math.radians(150)), 2.5)]:
    ld = bpy.data.lights.new(name, 'SUN'); ld.energy = power
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); lo.rotation_euler = rot
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.eevee.taa_render_samples = 16
sc.view_settings.view_transform = 'Standard' if WMODE else 'AgX'
sc.render.resolution_x = sc.render.resolution_y = RES

cam_d = bpy.data.cameras.new('Cam'); cam_d.type = 'ORTHO'
cam = bpy.data.objects.new('Cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam
D = 6.0
V = {
    'front': (Vector((0, -D, 0.95)), Vector((0, 0, 0.95)), 2.2),
    'back': (Vector((0, D, 0.95)), Vector((0, 0, 0.95)), 2.2),
    'left': (Vector((D, 0, 0.95)), Vector((0, 0, 0.95)), 2.2),
    'right': (Vector((-D, 0, 0.95)), Vector((0, 0, 0.95)), 2.2),
    'q34': (Vector((D * 0.6, -D * 0.8, 1.6)), Vector((0, 0, 0.95)), 2.2),
    'q34b': (Vector((-D * 0.6, D * 0.8, 1.6)), Vector((0, 0, 0.95)), 2.2),
    'top': (Vector((0, -0.01, 6)), Vector((0, 0, 0)), 1.8),
    'feet': (Vector((0, -D, 0.35)), Vector((0, 0, 0.35)), 1.0),
    'feetb': (Vector((0, D, 0.35)), Vector((0, 0, 0.35)), 1.0),
    'feetl': (Vector((D, 0, 0.35)), Vector((0, 0, 0.35)), 1.0),
    'hands': (Vector((0, -D, 0.95)), Vector((0, 0, 0.95)), 1.3),
}
for vname in VIEWS:
    if ':' in vname:   # custom view dx:dy:dz:cx:cy:cz:scale (direction from target to camera)
        q = [float(x) for x in vname.split(':')]
        tgt = Vector(q[3:6]); loc = tgt + Vector(q[0:3]).normalized() * D; scale = q[6]
        vname = 'c' + str(VIEWS.index(':'.join(vname.split(':'))))
    else:
        loc, tgt, scale = V[vname]
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat('-Z', 'Y').to_euler()
    cam_d.ortho_scale = scale
    sc.render.filepath = f'{OUT}_{vname}.png'
    bpy.ops.render.render(write_still=True)
print('STILL_OK')

"""Shared QA helpers: stress poses and a 4-view render of the BOSS15 rig (run inside Blender)."""
import bpy, math, colorsys
from mathutils import Vector, Quaternion

D = math.radians
POSES = {
    'stride': [('LeftUpLeg', (1, 0, 0), -50), ('LeftLeg', (1, 0, 0), 70), ('RightUpLeg', (1, 0, 0), 30),
               ('RightLeg', (1, 0, 0), 35), ('Spine1', (0, 0, 1), 15), ('RightArm', (1, 0, 0), -60),
               ('LeftArm', (1, 0, 0), 30)],
    'arms': [('RightArm', (1, 0, 0), -110), ('RightForeArm', (1, 0, 0), -40), ('LeftArm', (0, 1, 0), -60),
             ('LeftForeArm', (1, 0, 0), -50), ('RightUpLeg', (0, 1, 0), 25), ('LeftUpLeg', (0, 1, 0), -25)],
    'crouch': [('LeftUpLeg', (1, 0, 0), -80), ('LeftLeg', (1, 0, 0), 100), ('RightUpLeg', (1, 0, 0), -20),
               ('RightLeg', (1, 0, 0), 90), ('Spine', (1, 0, 0), -20), ('LeftArm', (1, 0, 0), -70)],
    'rest': [],
}


def objects():
    return bpy.data.objects['BOSS15_Armature'], bpy.data.objects['BOSS15_Body']


def apply_pose(name):
    rig, _ = objects()
    pbs = rig.pose.bones
    rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
    for pb in pbs:
        pb.rotation_mode = 'QUATERNION'
    for n, ax, deg in POSES[name]:
        r = rest[n].to_quaternion()
        q = Quaternion(Vector(ax), D(deg))
        pbs[n].rotation_quaternion = r.inverted() @ q @ r @ pbs[n].rotation_quaternion
    bpy.context.view_layer.update()


def set_action(spec):
    rig, _ = objects()
    n, f = spec.split(':')
    rig.animation_data.action = bpy.data.actions[n]
    rig.animation_data.action_slot = bpy.data.actions[n].slots[0]
    bpy.context.scene.frame_set(int(f))


def vertex_colour_material(body, layer, emit=True):
    mat = bpy.data.materials.new(layer); mat.use_nodes = True
    nt = mat.node_tree
    at = nt.nodes.new('ShaderNodeVertexColor'); at.layer_name = layer
    if emit:
        em = nt.nodes.new('ShaderNodeEmission')
        nt.links.new(at.outputs['Color'], em.inputs['Color'])
        nt.links.new(em.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    else:
        nt.links.new(at.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
    body.data.materials.clear(); body.data.materials.append(mat)


def dominant_colours(body):
    names = [g.name for g in body.vertex_groups]
    pal = {n: colorsys.hsv_to_rgb((i * 0.618) % 1, 0.75, 0.95) for i, n in enumerate(names)}
    ca = body.data.color_attributes.new('dom', 'FLOAT_COLOR', 'POINT')
    for v in body.data.vertices:
        g = max(v.groups, key=lambda g: g.weight)
        c = pal[names[g.group]]
        ca.data[v.index].color = (*[x * (0.35 + 0.65 * g.weight) for x in c], 1)
    vertex_colour_material(body, 'dom')


def render_views(prefix, views=('front', 'left', 'back', 'q34'), res=480, target=(0, -0.1, 0.95), scale=2.3,
                 standard=False):
    sc = bpy.context.scene
    sc.view_settings.view_transform = 'Standard' if standard else 'AgX'
    if not sc.world or sc.world.name != 'QAW':
        world = bpy.data.worlds.new('QAW'); world.use_nodes = True
        world.node_tree.nodes['Background'].inputs[0].default_value = (0.16, 0.17, 0.2, 1)
        world.node_tree.nodes['Background'].inputs[1].default_value = 0.7
        sc.world = world
        for name, r, pw in [('Key', (D(50), 0, D(-35)), 4.0), ('Rim', (D(60), 0, D(150)), 2.5)]:
            ld = bpy.data.lights.new(name, 'SUN'); ld.energy = pw
            lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); lo.rotation_euler = r
        cd = bpy.data.cameras.new('QACam'); cd.type = 'ORTHO'
        cam = bpy.data.objects.new('QACam', cd); sc.collection.objects.link(cam); sc.camera = cam
    sc.render.engine = 'BLENDER_EEVEE'
    sc.eevee.taa_render_samples = 16
    sc.render.resolution_x = sc.render.resolution_y = res
    cam = sc.camera
    cam.data.ortho_scale = scale
    T = Vector(target)
    dirs = {'front': (0, -1, 0.05), 'left': (1, 0, 0.05), 'right': (-1, 0, 0.05), 'back': (0, 1, 0.05),
            'q34': (-0.7, -0.7, 0.3), 'q34l': (0.7, -0.7, 0.3), 'low': (0.3, -1, -0.25)}
    for vn in views:
        cam.location = T + Vector(dirs[vn]).normalized() * 6
        cam.rotation_euler = (T - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = f'{prefix}_{vn}.png'
        bpy.ops.render.render(write_still=True)

"""Overlay joint guesses on a see-through BOSS12 mesh (front + side).  blender -b -P overlay.py -- SRC.glb OUT.png"""
import bpy, sys, math
from mathutils import Vector
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from rigdef import BONES, SHIFT
from mathutils import Matrix

SRC, OUT = sys.argv[sys.argv.index('--') + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=SRC)
body = [o for o in sc.objects if o.type == 'MESH'][0]
body.data.transform(Matrix.Translation(-Vector(SHIFT)))
m = body.data.materials[0]
bsdf = [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]
bsdf.inputs['Alpha'].default_value = 0.35
m.surface_render_method = 'BLENDED'
cols = {'L': (0.1, 0.9, 0.2, 1), 'R': (0.95, 0.2, 0.2, 1), 'C': (1, 0.9, 0.1, 1)}
mats = {}
for k, c in cols.items():
    mm = bpy.data.materials.new(k); mm.use_nodes = True
    e = mm.node_tree.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = c
    mm.node_tree.links.new(e.outputs[0], mm.node_tree.nodes['Material Output'].inputs[0]); mats[k] = mm
for n, par, h, t in BONES:
    k = 'L' if n.startswith('Left') else 'R' if n.startswith('Right') else 'C'
    h, t = Vector(h), Vector(t)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.018, location=h); bpy.context.object.data.materials.append(mats[k])
    d = t - h
    bpy.ops.mesh.primitive_cylinder_add(radius=0.007, depth=d.length, location=(h + t) / 2)
    cy = bpy.context.object; cy.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); cy.data.materials.append(mats[k])
w = bpy.data.worlds.new('W'); w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.75, 0.77, 0.8, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 1.3
sc.world = w
sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x = sc.render.resolution_y = 640
cd = bpy.data.cameras.new('C'); cd.type = 'ORTHO'; cd.ortho_scale = 2.15
cam = bpy.data.objects.new('C', cd); sc.collection.objects.link(cam); sc.camera = cam
T = Vector((0, 0, 0))
paths = []
for name, d in [('front', (0, -1, 0)), ('side', (-1, 0, 0))]:
    loc = T + Vector(d) * 6; cam.location = loc; cam.rotation_euler = (T - loc).to_track_quat('-Z', 'Y').to_euler()
    p = OUT.replace('.png', f'_{name}.png'); sc.render.filepath = p; bpy.ops.render.render(write_still=True); paths.append(p)

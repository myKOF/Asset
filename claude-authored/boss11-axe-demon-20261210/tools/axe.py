"""BOSS11 double-bit long axe, modelled procedurally after the boss concept art.

blender -b --factory-startup --python-exit-code 1 -P axe.py -- OUT_DIR
Units: metres, Z up. Built with the bottom spike at z=0, then moved so the grip centre is the origin.
"""
import bpy, bmesh, sys, math, json, random
from pathlib import Path
import numpy as np
from mathutils import Vector, Matrix

OUT = Path(sys.argv[sys.argv.index('--') + 1]); OUT.mkdir(parents=True, exist_ok=True)
random.seed(11); np.random.seed(11)

LENGTH = 1.62
SHAFT_R = 0.021
GRIP_Z = 0.80                  # grip centre (hand), becomes the origin
HEAD_Z = 1.24                  # centre of the axe head
SOCKET = (1.12, 1.36)
BLADE_T, EDGE_T = 0.012, 0.0015  # plate half-thickness, cutting-edge half-thickness
BEVEL_W = 0.045                # width of the sharpened bevel along the cutting edge

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
parts = []


# ---------------------------------------------------------------- textures (generated, so they export with the GLB)
def value_noise(h, w, cells, rng):
    g = rng.random((cells + 1, cells + 1))
    ys = np.linspace(0, cells, h, endpoint=False); xs = np.linspace(0, cells, w, endpoint=False)
    y0 = ys.astype(int); x0 = xs.astype(int); fy = ys - y0; fx = xs - x0
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = g[y0][:, x0]; b = g[y0][:, x0 + 1]; c = g[y0 + 1][:, x0]; d = g[y0 + 1][:, x0 + 1]
    top = a + (b - a) * fx; bot = c + (d - c) * fx
    return top + (bot - top) * fy[:, None]


def fbm(h, w, base, octaves, seed):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w)); amp = 1.0; tot = 0.0
    for o in range(octaves):
        out += amp * value_noise(h, w, base * 2 ** o, rng); tot += amp; amp *= 0.5
    return out / tot


def make_image(name, rgb):
    h, w, _ = rgb.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    px = np.ones((h, w, 4), dtype=np.float32); px[..., :3] = np.clip(rgb, 0, 1)
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


# wood: dark, grain along the shaft (v), stripes across the circumference (u)
H, W = 512, 128
n = fbm(H, W, 4, 4, 1)
u = np.linspace(0, 1, W)[None, :]
grain = 0.5 + 0.5 * np.sin(u * 2 * math.pi * 9 + n * 9)
wood = np.stack([0.10 + 0.07 * grain + 0.05 * n, 0.050 + 0.035 * grain + 0.02 * n, 0.025 + 0.015 * grain], -1)
wood_img = make_image('Axe_Wood', wood)
# iron: blackened metal with mottled wear
n2 = fbm(256, 256, 6, 5, 2)
scratch = (fbm(256, 256, 24, 2, 3) > 0.62) * 0.05
iron = np.stack([0.06 + 0.10 * n2 + scratch, 0.06 + 0.09 * n2 + scratch, 0.065 + 0.085 * n2 + scratch], -1)
iron_img = make_image('Axe_Iron', iron)


def material(name, base, metal, rough, emit=None, strength=0.0, image=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*base, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    if image:
        t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = image
        m.node_tree.links.new(t.outputs['Color'], b.inputs['Base Color'])
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = strength
    return m


M = {
    'iron': material('Axe_Iron', (0.05, 0.05, 0.055), 1.0, 0.42, image=iron_img),
    # heated steel: the sharpened bevels and the spear point, a dull red glow under dark metal
    'edge': material('Axe_HotEdge', (0.32, 0.10, 0.06), 0.9, 0.28, (0.9, 0.08, 0.0), 0.35),
    # lava runes: saturated orange-red, the brightest part of the weapon
    'rune': material('Axe_Rune', (0.40, 0.05, 0.0), 0.0, 0.5, (1.0, 0.16, 0.0), 1.8),
    'wood': material('Axe_Wood', (0.12, 0.06, 0.03), 0.0, 0.7, image=wood_img),
    'leather': material('Axe_Leather', (0.09, 0.025, 0.015), 0.0, 0.6),
}


def new_obj(name, bm, mat):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(M[mat])
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    parts.append((ob, mat))
    return ob


def prim(op, mat, **kw):
    op(**kw)
    ob = bpy.context.object
    ob.data.materials.append(M[mat])
    parts.append((ob, mat))
    return ob


def band(z, h, r, studs=0, stud_r=0.0055):
    prim(bpy.ops.mesh.primitive_cylinder_add, 'iron', vertices=24, radius=r, depth=h, location=(0, 0, z))
    for i in range(studs):
        a = 2 * math.pi * i / studs + math.pi / studs
        prim(bpy.ops.mesh.primitive_ico_sphere_add, 'iron', subdivisions=1, radius=stud_r,
             location=(math.cos(a) * r, math.sin(a) * r, z))


def spike(base, direction, length, radius, verts=6, mat='iron'):
    d = Vector(direction).normalized()
    ob = prim(bpy.ops.mesh.primitive_cone_add, mat, vertices=verts, radius1=radius, radius2=0, depth=length,
              location=Vector(base) + d * length / 2)
    ob.rotation_euler = Vector((0, 0, 1)).rotation_difference(d).to_euler()
    return ob


# ---------------------------------------------------------------- shaft and fittings
prim(bpy.ops.mesh.primitive_cylinder_add, 'wood', vertices=20, radius=SHAFT_R, depth=SOCKET[0] - 0.16 + 0.02,
     location=(0, 0, (0.16 + SOCKET[0]) / 2))
# pommel: point, spiked cap, collar
spike((0, 0, 0.09), (0, 0, -1), 0.09, 0.024, verts=8)
prim(bpy.ops.mesh.primitive_cylinder_add, 'iron', vertices=16, radius=0.032, depth=0.07, location=(0, 0, 0.125))
for i in range(6):
    a = 2 * math.pi * i / 6
    spike((math.cos(a) * 0.028, math.sin(a) * 0.028, 0.125), (math.cos(a), math.sin(a), -0.25), 0.04, 0.009, verts=5)
band(0.175, 0.03, 0.027)
band(0.36, 0.028, 0.026, studs=4)
band(0.68, 0.026, 0.026, studs=4)
band(0.93, 0.03, 0.027, studs=6)
band(1.07, 0.025, 0.026)


def tube_curve(name, pts, radius, mat):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = radius; cu.bevel_resolution = 1; cu.resolution_u = 2
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts):
        p.co = (*c, 1)
    ob = bpy.data.objects.new(name, cu); sc.collection.objects.link(ob)
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target='MESH')
    ob = bpy.context.object
    ob.data.materials.clear(); ob.data.materials.append(M[mat])
    parts.append((ob, mat))


def helix(z0, z1, r, turns, phase, hand, steps_per_turn=24):
    n = int(turns * steps_per_turn)
    return [(r * math.cos(phase + hand * 2 * math.pi * turns * i / n), r * math.sin(phase + hand * 2 * math.pi * turns * i / n),
             z0 + (z1 - z0) * i / n) for i in range(n + 1)]


# lower shaft: criss-cross leather cord binding
for k in range(3):
    for hand in (1, -1):
        tube_curve(f'Cord{k}{hand}', helix(0.39, 0.655, SHAFT_R + 0.002, 2.2, 2 * math.pi * k / 3, hand), 0.0032, 'leather')
# grip: wide leather strap wrapped in a tight spiral (tilted rings)
z = 0.705
while z < 0.905:
    ob = prim(bpy.ops.mesh.primitive_cylinder_add, 'leather', vertices=20, radius=SHAFT_R + 0.0035, depth=0.017,
              location=(0, 0, z))
    ob.rotation_euler = (math.radians(7), 0, 0)
    z += 0.019

# langets: iron strips that lock the head onto the shaft
for sx in (1, -1):
    prim(bpy.ops.mesh.primitive_cube_add, 'iron', size=1, location=(0, sx * (SHAFT_R + 0.002), 1.065),
         scale=(0.014, 0.006, 0.13))
    for zz in (1.02, 1.08):
        prim(bpy.ops.mesh.primitive_ico_sphere_add, 'iron', subdivisions=1, radius=0.005,
             location=(0, sx * (SHAFT_R + 0.006), zz))

# ---------------------------------------------------------------- head: socket, spikes, top spear point
sock = prim(bpy.ops.mesh.primitive_cube_add, 'iron', size=1, location=(0, 0, sum(SOCKET) / 2),
            scale=(0.085, 0.064, SOCKET[1] - SOCKET[0]))
bv = sock.modifiers.new('bevel', 'BEVEL'); bv.width = 0.008; bv.segments = 2
for sy in (1, -1):
    spike((0, sy * 0.032, HEAD_Z), (0, sy, 0), 0.05, 0.014, verts=4)
    for zz in (SOCKET[0] + 0.03, SOCKET[1] - 0.03):
        spike((0, sy * 0.032, zz), (0, sy, 0.25 if zz > HEAD_Z else -0.25), 0.026, 0.008, verts=4)
band(SOCKET[1] + 0.012, 0.024, 0.036)
band(SOCKET[0] - 0.01, 0.02, 0.034)

# top spear point: flattened diamond section
bm = bmesh.new()
rings = [(SOCKET[1] + 0.024, 0.020, 0.016), (SOCKET[1] + 0.06, 0.034, 0.014), (SOCKET[1] + 0.10, 0.022, 0.010)]
vs = []
for z0, hx, hy in rings:
    vs.append([bm.verts.new((hx, 0, z0)), bm.verts.new((0, hy, z0)), bm.verts.new((-hx, 0, z0)), bm.verts.new((0, -hy, z0))])
tip = bm.verts.new((0, 0, LENGTH))
for a, b in zip(vs, vs[1:]):
    for i in range(4):
        bm.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
for i in range(4):
    bm.faces.new((vs[-1][i], vs[-1][(i + 1) % 4], tip))
bm.faces.new(list(reversed(vs[0])))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
new_obj('TopSpike', bm, 'edge')


# ---------------------------------------------------------------- blades
def blade_outline():
    """Right blade outline (x outward, z relative to the head centre), CCW, with a 'sharp' flag per point."""
    pts = []
    upper = [(0.040, 0.075), (0.085, 0.085), (0.130, 0.115), (0.170, 0.165), (0.195, 0.225), (0.205, 0.285)]
    # edge arc from the top horn round to the bottom horn
    arc = []
    for i in range(29):
        th = math.radians(90 - 180 * i / 28)
        arc.append((0.205 + 0.105 * math.cos(th), 0.285 * math.sin(th)))
    lower = [(x, -z) for x, z in upper]
    # CCW: neck bottom -> lower curve out -> arc (bottom->top) -> upper curve back -> neck top
    for x, z in lower:
        pts.append((x, z, False))
    for x, z in reversed(arc[1:-1]):
        pts.append((x, z, True))
    for x, z in reversed(upper):
        pts.append((x, z, False))
    return pts


BLADE_SX, BLADE_SZ = 1.08, 1.12   # concept-art proportions: blade height ~40% of the axe length


def grow(x, z):
    """Scale a blade-space point away from the socket face."""
    return 0.04 + (x - 0.04) * BLADE_SX, z * BLADE_SZ


def build_blade(sx):
    pts = blade_outline()
    n = len(pts)
    P = [Vector((p[0], p[1])) for p in pts]
    Q = []
    for i, (x, z, sharp) in enumerate(pts):
        if not sharp:
            Q.append(P[i].copy()); continue
        t = (P[(i + 1) % n] - P[i - 1]).normalized()
        nrm = Vector((t.y, -t.x))  # outward for CCW
        th = math.atan2(z, (x - 0.205) / 0.105 * 0.285)
        w = BEVEL_W * min(1.0, (math.pi / 2 - abs(th)) / math.radians(40))
        Q.append(P[i] - nrm * w)
    bm = bmesh.new()

    def v(p, y):
        gx, gz = grow(p.x, p.y)
        return bm.verts.new((sx * gx, y, HEAD_Z + gz))
    qf = [v(q, BLADE_T) for q in Q]; qb = [v(q, -BLADE_T) for q in Q]
    pf = [v(P[i], EDGE_T) if pts[i][2] else qf[i] for i in range(n)]
    pb = [v(P[i], -EDGE_T) if pts[i][2] else qb[i] for i in range(n)]
    plate = [bm.faces.new(qf), bm.faces.new(list(reversed(qb)))]
    edge_faces = []
    for i in range(n):
        j = (i + 1) % n
        if pts[i][2] or pts[j][2]:
            for f in ((qf[i], qf[j], pf[j], pf[i]), (pb[i], pb[j], qb[j], qb[i]), (pf[i], pf[j], pb[j], pb[i])):
                if len(set(f)) >= 3:
                    edge_faces.append(bm.faces.new(list(dict.fromkeys(f))))
        else:
            bm.faces.new((qb[i], qb[j], qf[j], qf[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('Blade'); bm.to_mesh(me); bm.free()
    me.materials.append(M['iron']); me.materials.append(M['edge'])
    # faces touching the sharpened rim use the hot-edge material
    for f in me.polygons:
        ys = [abs(me.vertices[i].co.y) for i in f.vertices]
        f.material_index = 1 if min(ys) < BLADE_T * 0.5 else 0
    ob = bpy.data.objects.new('Blade', me); sc.collection.objects.link(ob)
    parts.append((ob, 'iron'))

    # glowing runes on both faces: central diamond with a cross, a spine line and two small diamonds
    strokes = []
    def diamond(cx, cz, r):
        c = [(cx + r, cz), (cx, cz + r * 1.3), (cx - r, cz), (cx, cz - r * 1.3)]
        return [(c[k], c[(k + 1) % 4]) for k in range(4)]
    strokes += diamond(0.175, 0.0, 0.05)
    strokes += [((0.175, -0.04), (0.175, 0.04)), ((0.14, 0.0), (0.21, 0.0))]
    strokes += [((0.06, 0.0), (0.115, 0.0))]
    strokes += diamond(0.232, 0.175, 0.014) + diamond(0.232, -0.175, 0.014)
    strokes += [((0.13, 0.065), (0.175, 0.13)), ((0.13, -0.065), (0.175, -0.13))]
    strokes += [((0.238, 0.06), (0.256, 0.0)), ((0.256, 0.0), (0.238, -0.06))]   # chevron toward the edge
    rb = bmesh.new()
    for side in (1, -1):
        y = side * (BLADE_T + 0.0007)
        for a, b in strokes:
            (x0, z0), (x1, z1) = grow(*a), grow(*b)
            d = Vector((x1 - x0, z1 - z0)); nn = Vector((-d.y, d.x)).normalized() * 0.0045
            quad = [(x0 + nn.x, z0 + nn.y), (x1 + nn.x, z1 + nn.y), (x1 - nn.x, z1 - nn.y), (x0 - nn.x, z0 - nn.y)]
            vv = [rb.verts.new((sx * qx, y, HEAD_Z + qz)) for qx, qz in quad]
            f = rb.faces.new(vv)
            f.normal_update()
            if (f.normal.y > 0) != (side > 0):
                f.normal_flip()
    new_obj('Runes', rb, 'rune')
    # rivets at the blade neck
    for sy in (1, -1):
        for zz in (0.045, -0.045):
            prim(bpy.ops.mesh.primitive_ico_sphere_add, 'iron', subdivisions=1, radius=0.0075,
                 location=(sx * 0.058, sy * BLADE_T, HEAD_Z + zz))


build_blade(1)
build_blade(-1)

# ---------------------------------------------------------------- join, UVs, origin at the grip
bpy.ops.object.select_all(action='DESELECT')
for ob, _ in parts:
    for md in list(ob.modifiers):
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier=md.name)
for ob, _ in parts:
    ob.select_set(True)
bpy.context.view_layer.objects.active = parts[0][0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for ob, mat in parts:   # every part needs the same UV layer name; non-wood parts get a box-ish projection
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name='UVMap')
        uv = ob.data.uv_layers['UVMap']
        for loop in ob.data.loops:
            co = ob.data.vertices[loop.vertex_index].co
            uv.data[loop.index].uv = (co.x * 4 + co.y * 4, co.z * 4)
    else:
        ob.data.uv_layers[0].name = 'UVMap'
bpy.ops.object.join()
axe = bpy.context.object
axe.name = axe.data.name = 'BOSS11_Axe'
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=1e-6)
bpy.ops.object.mode_set(mode='OBJECT')
axe.data.transform(Matrix.Translation((0, 0, -GRIP_Z)))
for p in axe.data.polygons:
    p.use_smooth = False
axe.data.update()

bb = [axe.matrix_world @ Vector(c) for c in axe.bound_box]
info = {'tris': sum(len(p.vertices) - 2 for p in axe.data.polygons), 'verts': len(axe.data.vertices),
        'size_xyz': [round(max(c[i] for c in bb) - min(c[i] for c in bb), 3) for i in range(3)],
        'z_range': [round(min(c.z for c in bb), 3), round(max(c.z for c in bb), 3)],
        'materials': [m.name for m in axe.data.materials]}
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'BOSS11_Axe.blend'))
bpy.ops.export_scene.gltf(filepath=str(OUT / 'BOSS11_Axe.glb'), export_format='GLB', use_selection=False, export_yup=True)
print('AXE_OK', json.dumps(info))

"""BOSS15 greatsword, modelled procedurally after the user's reference picture (圖1).

blender -b --factory-startup --python-exit-code 1 -P sword.py -- OUT_DIR
Sword frame (metres): origin = grip centre (where the fist closes), +Z = toward the blade tip,
blade flats face +/-Y, edges along +/-X. Recurved red quillons bend back toward the hand like horns,
a gold skull sits on both faces of the guard, the blade is dark steel with bright bevelled edges and a
crimson fuller engraved with gold runes, the pommel is a small gold skull with a spike.
"""
import bpy, bmesh, sys, math, json
from pathlib import Path
import numpy as np
from mathutils import Vector, Matrix

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(ARGS[0]); OUT.mkdir(parents=True, exist_ok=True)
# --palette lv2|lv3: only write the recoloured textures (Sword_*.png) for the second / third material set;
# tools/skin_swap.cjs puts them into boss15_lv2.glb / boss15_lv3.glb (same geometry, UVs and noise as the first set, only the base colours change)
PALETTE = ARGS[ARGS.index('--palette') + 1] if '--palette' in ARGS else 'lv1'

GRIP = (-0.115, 0.105)          # leather grip span
GUARD = (0.105, 0.185)          # guard block span
BLADE0, TIP = 0.185, 1.13       # blade base, tip
HALF_W = 0.078                  # blade half-width at the base
HALF_T = 0.013                  # blade half-thickness at the centre ridge
BEVEL = 0.022                   # width of the sharpened bevel

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
parts = []


# ---------------------------------------------------------------- generated textures (sRGB values)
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


def tinted(base, var, seed, size=256, cells=6, scratches=0.0):
    n = fbm(size, size, cells, 5, seed)
    out = np.stack([base[i] + var * (n - 0.5) for i in range(3)], -1)
    if scratches:
        s = (fbm(size, size, 28, 2, seed + 7) > 0.64) * scratches
        out += s[..., None]
    return out


BASE = {
    # first set: dark steel, crimson fuller and quillons (black-gold armour, purple cloak)
    'lv1': {'steel': (0.34, 0.35, 0.38), 'edge': (0.80, 0.81, 0.84), 'gold': (0.62, 0.47, 0.27),
            'red': (0.42, 0.04, 0.06), 'leather': (0.075, 0.06, 0.055), 'bone': (0.70, 0.62, 0.47)},
    # second set (blue steel and gold armour, wine-red cloak and horns): blue-tinted blade, brighter gold,
    # wine-red fuller and quillons, navy grip, ivory skulls - sampled from BOSS15_2's base colour texture
    'lv2': {'steel': (0.30, 0.38, 0.50), 'edge': (0.82, 0.87, 0.93), 'gold': (0.66, 0.52, 0.32),
            'red': (0.34, 0.04, 0.09), 'leather': (0.05, 0.065, 0.10), 'bone': (0.76, 0.70, 0.58)},
    # third set (black and gold armour, royal purple cloak and horns): black steel blade, rich gold,
    # royal purple fuller and quillons, black grip - sampled from BOSS15_3's base colour texture
    'lv3': {'steel': (0.20, 0.19, 0.22), 'edge': (0.78, 0.78, 0.82), 'gold': (0.68, 0.53, 0.30),
            'red': (0.30, 0.06, 0.40), 'leather': (0.05, 0.04, 0.06), 'bone': (0.74, 0.66, 0.50)},
}[PALETTE]
IMG = {
    'steel': make_image('Sword_Steel', tinted(BASE['steel'], 0.08, 1, scratches=0.05)),
    'edge': make_image('Sword_Edge', tinted(BASE['edge'], 0.06, 2, scratches=0.03)),
    'gold': make_image('Sword_Gold', tinted(BASE['gold'], 0.16, 3)),
    'red': make_image('Sword_Red', tinted(BASE['red'], 0.10, 4)),
    'leather': make_image('Sword_Leather', tinted(BASE['leather'], 0.05, 5)),
    'bone': make_image('Sword_Bone', tinted(BASE['bone'], 0.14, 6)),
}
if '--palette' in ARGS:
    for img in IMG.values():
        img.filepath_raw = str(OUT / (img.name + '.png')); img.file_format = 'PNG'; img.save()
    print('PALETTE_OK', PALETTE, sorted(IMG))
    raise SystemExit(0)


def material(name, image, metal, rough, emit=None, strength=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = image
    m.node_tree.links.new(t.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = strength
    return m


M = {
    'steel': material('Sword_Steel', IMG['steel'], 0.7, 0.42),
    'edge': material('Sword_Edge', IMG['edge'], 0.55, 0.25),
    'gold': material('Sword_Gold', IMG['gold'], 1.0, 0.33),
    'red': material('Sword_Red', IMG['red'], 0.2, 0.32),
    'leather': material('Sword_Leather', IMG['leather'], 0.0, 0.7),
    'bone': material('Sword_Bone', IMG['bone'], 0.3, 0.45),
    'void': material('Sword_Void', make_image('Sword_Void', np.full((4, 4, 3), 0.02)), 0.0, 0.9),
}


def add(bm, name, mat):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(M[mat])
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    parts.append(ob)
    return ob


def loft(name, rings, mat, cap0=True, cap1=True):
    """Tube through rings of equal vertex count (lists of 3D points); optional end caps."""
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rings[0])
    for a, b in zip(vs, vs[1:]):
        for i in range(n):
            j = (i + 1) % n
            q = list(dict.fromkeys((a[i], a[j], b[j], b[i])))
            if len(q) >= 3:
                try:
                    bm.faces.new(q)
                except ValueError:
                    pass
    if cap0:
        bm.faces.new(list(reversed(vs[0])))
    if cap1:
        bm.faces.new(vs[-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return add(bm, name, mat)


def ring(c, u, v, ru, rv, n=10, phase=0.0):
    return [c + u * (ru * math.cos(phase + 2 * math.pi * i / n)) + v * (rv * math.sin(phase + 2 * math.pi * i / n))
            for i in range(n)]


def horn(name, pts, r0, r1, mat, n=8, flat=1.0):
    """Tapered tube along a polyline, closed to a point at the end."""
    pts = [Vector(p) for p in pts]
    rings = []
    prev_u = None
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        u = (prev_u - prev_u.dot(t) * t).normalized() if prev_u else t.orthogonal().normalized()
        if not prev_u and abs(t.dot(Vector((0, 1, 0)))) < 0.9:
            u = Vector((0, 1, 0)) - Vector((0, 1, 0)).dot(t) * t; u.normalize()
        prev_u = u
        v = t.cross(u)
        k = i / (len(pts) - 1)
        r = r0 + (r1 - r0) * k
        rings.append(ring(p, u, v, r * flat, r, n) if i < len(pts) - 1 else [p] * n)
    return loft(name, rings, mat, cap0=True, cap1=False)


def prim_cyl(name, z0, z1, r, mat, n=16):
    c0, c1 = Vector((0, 0, z0)), Vector((0, 0, z1))
    return loft(name, [ring(c0, Vector((1, 0, 0)), Vector((0, 1, 0)), r, r, n),
                       ring(c1, Vector((1, 0, 0)), Vector((0, 1, 0)), r, r, n)], mat)


# ---------------------------------------------------------------- blade
def half_width(z):
    """Blade half-width along z: broad base, slight waist, long taper into the point."""
    u = (z - BLADE0) / (TIP - BLADE0)
    w = HALF_W * (1.0 - 0.10 * u)
    if u > 0.80:
        k = (u - 0.80) / 0.20
        w *= math.sqrt(max(0.0, 1 - k * k)) * 0.85 + 0.15 * (1 - k)
    return max(w, 0.0)


def notch(z, side):
    """Two battle notches on one edge (as in the reference), returns how far the edge is cut in."""
    if side < 0:
        return 0.0
    out = 0.0
    for zc, depth, half in ((0.62, 0.016, 0.022), (0.78, 0.011, 0.016)):
        d = abs(z - zc)
        if d < half:
            out = max(out, depth * (1 - d / half))
    return out


def blade():
    zs = [BLADE0 + (TIP - BLADE0) * i / 60 for i in range(61)]
    zs = sorted(set(zs + [0.60, 0.62, 0.64, 0.765, 0.78, 0.795]))
    bm = bmesh.new()
    rings = []
    for z in zs:
        w = half_width(z)
        if w <= 1e-4:
            rings.append(None)
            continue
        wl, wr = w - notch(z, -1), w - notch(z, 1)
        t = HALF_T * (0.35 + 0.65 * min(1.0, w / HALF_W))
        bv = min(BEVEL, w * 0.45)
        # +X edge, +Y face, -X edge, -Y face (6 points, flat faces between the bevels)
        rings.append([(wr, 0.0, z), (wr - bv, t, z), (-wl + bv, t, z), (-wl, 0.0, z), (-wl + bv, -t, z), (wr - bv, -t, z)])
    tip = bm.verts.new((0, 0, TIP))
    V = [[bm.verts.new(p) for p in r] if r else None for r in rings]
    EDGE_FACES = {0, 2, 3, 5}   # quads between ring index i and i+1 that are bevels
    faces = []
    for a, b in zip(V, V[1:]):
        if a is None:
            continue
        for i in range(6):
            j = (i + 1) % 6
            if b is None:
                f = bm.faces.new((a[i], a[j], tip))
            else:
                f = bm.faces.new((a[i], a[j], b[j], b[i]))
            f.material_index = 1 if i in EDGE_FACES else 0
    base = bm.faces.new(list(reversed(V[0])))
    base.material_index = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('Blade'); bm.to_mesh(me); bm.free()
    me.materials.append(M['steel']); me.materials.append(M['edge'])
    ob = bpy.data.objects.new('Blade', me); sc.collection.objects.link(ob)
    parts.append(ob)


blade()


# crimson fuller on both faces, with gold rune strokes on top of it
def fuller():
    z0, z1 = BLADE0 + 0.07, BLADE0 + (TIP - BLADE0) * 0.74
    hw = 0.031
    for side in (1, -1):
        bm = bmesh.new()
        n = 24
        prev = None
        for i in range(n + 1):
            z = z0 + (z1 - z0) * i / n
            w = hw * (1 - 0.35 * i / n)
            t = HALF_T * (0.35 + 0.65 * min(1.0, half_width(z) / HALF_W)) + 0.0006
            if i == n:
                cur = [bm.verts.new((0, side * t, z + 0.03))]
            else:
                cur = [bm.verts.new((-w, side * t, z)), bm.verts.new((w, side * t, z))]
            if prev:
                q = prev + list(reversed(cur)) if len(cur) == 2 else prev + cur
                f = bm.faces.new(q)
            prev = cur
        for f in bm.faces:
            f.normal_update()
            if (f.normal.y > 0) != (side > 0):
                f.normal_flip()
        add(bm, 'Fuller', 'red')
        # runes: chevrons, diamonds and bars stacked down the fuller
        rb = bmesh.new()

        def stroke(a, b, wdt=0.0028):
            (x0, za), (x1, zb) = a, b
            d = Vector((x1 - x0, zb - za)); nn = Vector((-d.y, d.x)).normalized() * wdt
            ya = side * (HALF_T * (0.35 + 0.65 * min(1.0, half_width(za) / HALF_W)) + 0.0012)
            yb = side * (HALF_T * (0.35 + 0.65 * min(1.0, half_width(zb) / HALF_W)) + 0.0012)
            vv = [rb.verts.new((x0 + nn.x, ya, za + nn.y)), rb.verts.new((x1 + nn.x, yb, zb + nn.y)),
                  rb.verts.new((x1 - nn.x, yb, zb - nn.y)), rb.verts.new((x0 - nn.x, ya, za - nn.y))]
            f = rb.faces.new(vv); f.normal_update()
            if (f.normal.y > 0) != (side > 0):
                f.normal_flip()
        z = z0 + 0.03
        k = 0
        while z < z1 - 0.06:
            s = 0.014
            if k % 3 == 0:      # diamond with a dot bar
                stroke((0, z - s), (s, z)); stroke((s, z), (0, z + s)); stroke((0, z + s), (-s, z)); stroke((-s, z), (0, z - s))
                stroke((0, z - s * 0.4), (0, z + s * 0.4))
            elif k % 3 == 1:    # chevron pointing to the tip
                stroke((-s, z - s * 0.6), (0, z + s * 0.6)); stroke((0, z + s * 0.6), (s, z - s * 0.6))
            else:               # crossed bar
                stroke((-s, z), (s, z)); stroke((0, z - s * 0.9), (0, z + s * 0.9))
            z += 0.048
            k += 1
        add(rb, 'Runes', 'gold')


fuller()


# ---------------------------------------------------------------- skull ornament
def skull(name, c, scale, facing):
    """Small gold skull: cranium, cheek block, jaw with teeth ridge, dark eye sockets and nose. facing = +1/-1 (Y)."""
    s = scale
    fy = Vector((0, facing, 0))
    X, Z = Vector((1, 0, 0)), Vector((0, 0, 1))
    # cranium (squashed ellipsoid, rings stacked along the skull's up axis = sword -Z toward the hand)
    up = Vector((0, 0, -1))
    rings = []
    for i in range(1, 8):
        th = math.pi * i / 8
        h = math.cos(th); r = math.sin(th)
        rings.append(ring(c + up * (h * 0.045 * s) + fy * (0.004 * s * h), X, fy, r * 0.040 * s, r * 0.034 * s, 12))
    top = c + up * (0.045 * s)
    bot = c - up * (0.045 * s)
    rings = [[top] * 12] + rings + [[bot] * 12]
    loft(name + '_Cranium', rings, 'gold', cap0=False, cap1=False)
    # jaw: tapered block below the cranium (toward the blade, +Z)
    jc = c + Z * (0.040 * s) + fy * (0.010 * s)
    jaw = [ring(jc - Z * 0.012 * s, X, fy, 0.026 * s, 0.022 * s, 8, math.pi / 8),
           ring(jc + Z * 0.020 * s, X, fy, 0.018 * s, 0.016 * s, 8, math.pi / 8)]
    loft(name + '_Jaw', jaw, 'gold')
    # eye sockets and nasal cavity: dark discs on the face
    for ex in (-1, 1):
        e = c + X * (ex * 0.016 * s) + Z * (0.006 * s) + fy * (0.033 * s)
        loft(name + '_Eye', [ring(e - fy * 0.002 * s, X, Z, 0.010 * s, 0.009 * s, 10),
                              ring(e + fy * 0.003 * s, X, Z, 0.010 * s, 0.009 * s, 10)], 'void')
    n_ = c + Z * (0.022 * s) + fy * (0.034 * s)
    loft(name + '_Nose', [ring(n_ - fy * 0.002 * s, X, Z, 0.0045 * s, 0.006 * s, 6, math.pi / 2),
                           ring(n_ + fy * 0.003 * s, X, Z, 0.0045 * s, 0.006 * s, 6, math.pi / 2)], 'void')
    # teeth ridge
    tz = c + Z * (0.036 * s) + fy * (0.031 * s)
    loft(name + '_Teeth', [ring(tz - fy * 0.002 * s, X, Z, 0.018 * s, 0.004 * s, 8, math.pi / 8),
                            ring(tz + fy * 0.003 * s, X, Z, 0.018 * s, 0.004 * s, 8, math.pi / 8)], 'bone')


# ---------------------------------------------------------------- guard: gold block, skulls, recurved red horns, gold scrolls
gz = (GUARD[0] + GUARD[1]) / 2
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
# block: an elongated octagon in X, thick in Y
blk = [ring(Vector((0, 0, z)), X, Y, rx, ry, 8, math.pi / 8) for z, rx, ry in
       ((GUARD[0], 0.060, 0.028), (GUARD[0] + 0.02, 0.105, 0.036), (GUARD[1] - 0.02, 0.105, 0.036), (GUARD[1], 0.085, 0.026))]
loft('GuardBlock', blk, 'gold')
for f in (1, -1):
    skull('GuardSkull', Vector((0, f * 0.030, gz - 0.004)), 1.05, f)
# recurved quillons: out from the block, then sweeping back toward the hand like horns (red), gold collar at the root
for sx in (1, -1):
    pts = [(sx * 0.095, 0, gz), (sx * 0.15, 0, gz - 0.006), (sx * 0.195, 0, gz - 0.035), (sx * 0.215, 0, gz - 0.085),
           (sx * 0.205, 0, gz - 0.135), (sx * 0.180, 0, gz - 0.170)]
    horn('Quillon', pts, 0.024, 0.004, 'red', n=10, flat=0.8)
    loft('QuillonCollar', [ring(Vector((sx * 0.100, 0, gz)), Z, Y, 0.030, 0.030, 10),
                           ring(Vector((sx * 0.125, 0, gz)), Z, Y, 0.028, 0.028, 10)], 'gold')
    # small gold spikes downward (toward the blade) under each quillon
    horn('GuardSpike', [(sx * 0.12, 0, gz + 0.02), (sx * 0.145, 0, gz + 0.06), (sx * 0.150, 0, gz + 0.095)], 0.012, 0.002, 'gold', n=6)
    # red barbs at the blade root, hooked back toward the guard
    horn('Barb', [(sx * 0.06, 0, BLADE0 + 0.06), (sx * 0.105, 0, BLADE0 + 0.09), (sx * 0.125, 0, BLADE0 + 0.07),
                  (sx * 0.128, 0, BLADE0 + 0.04)], 0.012, 0.002, 'red', n=6, flat=0.6)
# ricasso plate: gold plate on both faces at the blade root, carrying the barbs
for f in (1, -1):
    t = HALF_T + 0.004
    loft('Ricasso', [ring(Vector((0, f * (t - 0.006), BLADE0)), X, Y, 0.068, 0.004, 8, math.pi / 8),
                     ring(Vector((0, f * (t - 0.006), BLADE0 + 0.10)), X, Y, 0.034, 0.004, 8, math.pi / 8)], 'gold')

# ---------------------------------------------------------------- grip: leather spiral wrap with gold rings
prim_cyl('GripCore', GRIP[0], GRIP[1], 0.019, 'leather', 14)
z = GRIP[0] + 0.012
while z < GRIP[1] - 0.012:
    r = loft('Wrap', [ring(Vector((0, 0, z - 0.008)), X, Y, 0.0215, 0.0215, 14),
                      ring(Vector((0, 0, z + 0.008)), X, Y, 0.0215, 0.0215, 14)], 'leather')
    r.rotation_euler = (math.radians(8), 0, 0)
    z += 0.019
for zz in (GRIP[0] + 0.004, 0.0, GRIP[1] - 0.004):
    loft('GripRing', [ring(Vector((0, 0, zz - 0.006)), X, Y, 0.0245, 0.0245, 14),
                      ring(Vector((0, 0, zz + 0.006)), X, Y, 0.0245, 0.0245, 14)], 'gold')

# ---------------------------------------------------------------- pommel: flared gold collar, small skull, spike
pz = GRIP[0]
loft('PommelCollar', [ring(Vector((0, 0, pz)), X, Y, 0.024, 0.024, 12),
                      ring(Vector((0, 0, pz - 0.018)), X, Y, 0.038, 0.034, 12),
                      ring(Vector((0, 0, pz - 0.030)), X, Y, 0.030, 0.028, 12)], 'gold')
for f in (1, -1):
    skull('PommelSkull', Vector((0, f * 0.006, pz - 0.068)), 0.85, f)
for sx in (1, -1):    # little horns on the pommel skull
    horn('PommelHorn', [(sx * 0.03, 0, pz - 0.080), (sx * 0.055, 0, pz - 0.098), (sx * 0.058, 0, pz - 0.125)],
         0.009, 0.0015, 'red', n=6)
horn('PommelSpike', [(0, 0, pz - 0.100), (0, 0, pz - 0.135), (0, 0, pz - 0.175)], 0.014, 0.002, 'gold', n=8)

# ---------------------------------------------------------------- join, UVs
bpy.ops.object.select_all(action='DESELECT')
for ob in parts:
    ob.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for ob in parts:      # box-ish projection; every part shares the UV layer name
    me = ob.data
    if not me.uv_layers:
        me.uv_layers.new(name='UVMap')
    uv = me.uv_layers[0]; uv.name = 'UVMap'
    for loop in me.loops:
        co = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = (co.x * 3 + co.y * 3, co.z * 3)
bpy.ops.object.join()
sw = bpy.context.object
sw.name = sw.data.name = 'BOSS15_Sword'
for p in sw.data.polygons:
    p.use_smooth = False
sw.data.update()

bb = [Vector(c) for c in sw.bound_box]
info = {'tris': sum(len(p.vertices) - 2 for p in sw.data.polygons), 'verts': len(sw.data.vertices),
        'size_xyz': [round(max(c[i] for c in bb) - min(c[i] for c in bb), 3) for i in range(3)],
        'z_range': [round(min(c.z for c in bb), 3), round(max(c.z for c in bb), 3)],
        'materials': [m.name for m in sw.data.materials]}
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'BOSS15_Sword.blend'))
bpy.ops.export_scene.gltf(filepath=str(OUT / 'BOSS15_Sword.glb'), export_format='GLB', use_selection=False, export_yup=True)
print('SWORD_OK', json.dumps(info))

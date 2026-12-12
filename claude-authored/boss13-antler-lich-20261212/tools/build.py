"""BOSS13 (antlered lich mage): skeleton + skin weights + Walk/Attack1-3/Die (ranged spell casts), then GLB export.

blender -b --factory-startup --python-exit-code 1 -P build.py -- SOURCE.glb OUT_DIR [NAME]
env BOSS13_STAGE=seg      stop after the staff / orb segmentation (writes OUT_DIR/seg_*.png)
env BOSS13_STAGE=weights  stop after skinning (writes OUT_DIR/w_*.png)
env BOSS13_ONLY=<clip>    bake only that clip (plus Walk)
Axes (armature = world): +X = character left, -Y = forward, +Z = up. 30 fps.
The staff is a rigid prop the right hand holds (IK onto its grip); the orb is a rigid prop that rides over the
left palm. Fx_Staff (staff skull) and Fx_Orb (orb centre) are named nodes the game's spell VFX launch from.
"""
import bpy, sys, os, math, json
from pathlib import Path
from mathutils import Vector, Matrix, Quaternion
from mathutils.kdtree import KDTree
import numpy as np
import bmesh

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rigdef import BONES, SHIFT, FLOOR, ORB_C, ORB_R, GRIP_R, STAFF_TOP_PT  # noqa: E402

_args = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT = _args[:2]
NAME = _args[2] if len(_args) > 2 else 'boss13'
OUT = Path(OUT)
OUT.mkdir(parents=True, exist_ok=True)
STAGE = os.environ.get('BOSS13_STAGE', '')
FPS = 30
HOVER = 0.07                     # the hem floats this high above the floor
Z0 = -FLOOR + HOVER
D = math.radians


def V(x, y, z):
    """Centered source coordinates -> final (armature) coordinates."""
    return Vector((x, y, z + Z0))


# ---------------------------------------------------------------- import
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
bpy.ops.import_scene.gltf(filepath=SRC)
body = [o for o in sc.objects if o.type == 'MESH'][0]
body.name = 'BOSS13_Body'
body.data.name = 'BOSS13_Body'
body.data.transform(Matrix.Translation(Vector((-SHIFT[0], -SHIFT[1], Z0 - SHIFT[2]))))
me = body.data
NV = len(me.vertices)
CO = np.array([v.co[:] for v in me.vertices])
EDGES = np.array([e.vertices[:] for e in me.edges])


def line_dist(P, a, d):
    t = (P - a) @ d
    return np.linalg.norm(P - (a + np.outer(t, d)), axis=1), t


def components(cut):
    """Connected pieces of the mesh with the vertices in `cut` removed (UV-seam duplicates count as joined)."""
    par = np.arange(NV)

    def f(i):
        r = i
        while par[r] != r:
            r = par[r]
        while par[i] != r:
            par[i], i = r, par[i]
        return r
    pairs = [tuple(e) for e in EDGES]
    key = np.round(CO, 5); order = np.lexsort(key.T[::-1]); ks = key[order]
    pairs += [(order[i], order[i + 1]) for i in np.where(np.all(ks[1:] == ks[:-1], axis=1))[0]]
    for a, b in pairs:
        if cut[a] or cut[b]:
            continue
        ra, rb = f(a), f(b)
        if ra != rb:
            par[ra] = rb
    return np.array([f(i) for i in range(NV)])


def nearest(p):
    return int(np.argmin(np.linalg.norm(CO - np.array(V(*p)), axis=1)))


# ---------------------------------------------------------------- staff segmentation
# 1) shaft axis: least-squares line through the thin cylinder below the fist
a0, b0 = np.array(V(-0.25, -0.33, -0.5)), np.array(V(-0.35, -0.29, 0.24))
d0 = (b0 - a0) / np.linalg.norm(b0 - a0)
dist0, _ = line_dist(CO, a0, d0)
zc = CO[:, 2] - Z0
pick = (dist0 < 0.035) & (zc > -0.85) & (zc < 0.18)
cen = CO[pick].mean(0)
_, _, vt = np.linalg.svd(CO[pick] - cen)
SD = vt[0] if vt[0][2] > 0 else -vt[0]          # shaft direction, pointing up toward the skull
dist, tt = line_dist(CO, cen, SD)
GRIP = np.array(V(*GRIP_R))
T_GRIP = float((GRIP - cen) @ SD)
print('STAFF fit pts', int(pick.sum()), 'centre', cen.round(3), 'dir', SD.round(3), 'grip t %.3f' % T_GRIP)
# 2) the skull head and everything above the fist come loose when the fist is cut out
in_fist = np.linalg.norm(CO - GRIP, axis=1) < 0.06
R1 = components(in_fist)
TOP = R1 == R1[nearest(STAFF_TOP_PT)]
# 3) shaft below the fist: thin cylinder (only its core inside the fist), stopping at the floor
T_BOT = float(tt[pick].min()) - 0.10
LOW = (tt > T_BOT) & (tt < T_GRIP + 0.07) & (((dist < 0.04) & ~in_fist) | (dist < 0.021)) & (zc > FLOOR + 0.003)
STAFF = TOP | LOW
# ---------------------------------------------------------------- orb segmentation (sphere over the left palm)
OC = np.array(V(*ORB_C))
dorb = np.linalg.norm(CO - OC, axis=1)
ORB = (dorb < ORB_R * 1.12) & (CO[:, 2] - OC[2] > -0.068)
print('SEG staff top', int(TOP.sum()), 'low', int((LOW & ~TOP).sum()), 'staff', int(STAFF.sum()), 'orb', int(ORB.sum()),
      'overlap', int((STAFF & ORB).sum()), 'T_BOT %.3f' % T_BOT)
ORB &= ~STAFF


def debug_render(tag, colour_fn, views=(('front', (0, -1, 0)), ('side', (-1, 0, 0)), ('back', (0, 1, 0)), ('q34', (0.7, -0.7, 0.25)))):
    """Colour vertices with colour_fn(i) -> rgb and render ortho views (diagnostic only)."""
    dm = body.data.copy()
    ca = dm.color_attributes.new('dbg', 'FLOAT_COLOR', 'POINT')
    for i in range(len(dm.vertices)):
        ca.data[i].color = (*colour_fn(i), 1)
    ob = bpy.data.objects.new('dbg', dm); sc.collection.objects.link(ob)
    if body.parent:
        ob.matrix_world = body.matrix_world
    m = bpy.data.materials.new('dbg'); m.use_nodes = True
    nt = m.node_tree; attr = nt.nodes.new('ShaderNodeAttribute'); attr.attribute_name = 'dbg'
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(attr.outputs['Color'], em.inputs[0])
    nt.links.new(em.outputs[0], nt.nodes['Material Output'].inputs[0])
    dm.materials.clear(); dm.materials.append(m)
    hide = [o for o in sc.objects if o is not ob and o.type == 'MESH']
    for o in hide:
        o.hide_render = True
    sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x = sc.render.resolution_y = 600
    cd = bpy.data.cameras.new('dbgcam'); cd.type = 'ORTHO'; cd.ortho_scale = 2.2
    cam = bpy.data.objects.new('dbgcam', cd); sc.collection.objects.link(cam); sc.camera = cam
    Tg = Vector((0, 0, Z0 - 0.05))
    for name, d in views:
        cam.location = Tg + Vector(d).normalized() * 6
        cam.rotation_euler = (Tg - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = str(OUT / f'{tag}_{name}.png'); bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(ob); bpy.data.objects.remove(cam)
    for o in hide:
        o.hide_render = False


if STAGE == 'seg':
    debug_render('seg', lambda i: (1, 0.1, 0.1) if TOP[i] else (1, 0.8, 0.1) if STAFF[i] else
                 (0.7, 0.2, 1) if ORB[i] else (0.2, 0.9, 1) if in_fist[i] else (0.35, 0.35, 0.35))
    raise SystemExit(0)

exec(compile((HERE / 'build_rig.py').read_text(encoding='utf-8'), str(HERE / 'build_rig.py'), 'exec'))

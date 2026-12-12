"""BOSS12 (scythe reaper, floating, no legs): skeleton + skin weights + Walk/Attack1-3/Die, then GLB export.

blender -b --factory-startup --python-exit-code 1 -P build.py -- SOURCE.glb OUT_DIR
env BOSS12_STAGE=seg   stop after the scythe segmentation (writes OUT_DIR/seg_*.png)
env BOSS12_ONLY=<clip> bake only that clip (plus Walk)
Axes (armature = world): +X = character left, -Y = forward, +Z = up. 30 fps.
"""
import bpy, sys, os, math, json
from pathlib import Path
from mathutils import Vector, Matrix, Quaternion
from mathutils.kdtree import KDTree
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rigdef import BONES, SHIFT  # noqa: E402

_args = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT = _args[:2]
NAME = _args[2] if len(_args) > 2 else 'boss12'   # output stem: boss12 / boss12_lv2 (same mesh, other texture set)
OUT = Path(OUT)
OUT.mkdir(parents=True, exist_ok=True)
STAGE = os.environ.get('BOSS12_STAGE', '')
FPS = 30
HOVER = 0.18                     # robe tips float this high above the floor
Z0 = 1.0 + HOVER                 # source robe tips are at z = -1.0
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
body.name = 'BOSS12_Body'
body.data.name = 'BOSS12_Body'
body.data.transform(Matrix.Translation(Vector((-SHIFT[0], -SHIFT[1], Z0 - SHIFT[2]))))
me = body.data
verts = me.vertices
NV = len(verts)
CO = np.array([v.co[:] for v in verts])

# per-vertex base colour (for telling the bone-white hands from the dark staff)
mat = me.materials[0]
img = [n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE'
       and any(l.to_socket.name == 'Base Color' for l in n.outputs[0].links)][0].image
IW, IH = img.size
PX = np.array(img.pixels[:]).reshape(IH, IW, 4)
uvd = me.uv_layers.active.data
COL = np.zeros((NV, 3)); CNT = np.zeros(NV)
for li, l in enumerate(me.loops):
    u, v = uvd[li].uv
    COL[l.vertex_index] += PX[min(IH - 1, int(v % 1 * IH)), min(IW - 1, int(u % 1 * IW)), :3]
    CNT[l.vertex_index] += 1
COL /= np.maximum(CNT, 1)[:, None]
LUM = COL @ np.array([0.2126, 0.7152, 0.0722])

# ---------------------------------------------------------------- scythe segmentation (it is welded to the body)
HAND_GRIP = {'Right': np.array(V(-0.14, -0.20, 0.47)), 'Left': np.array(V(0.01, -0.20, 0.26))}
# 1) staff axis: least-squares line through the front-most thin cylinder between the hands and the bottom end
a0, b0 = np.array(V(-0.22, -0.21, 0.75)), np.array(V(0.35, -0.19, -0.55))
d0 = (b0 - a0) / np.linalg.norm(b0 - a0)


def line_dist(P, a, d):
    t = (P - a) @ d
    return np.linalg.norm(P - (a + np.outer(t, d)), axis=1), t


dist0, _ = line_dist(CO, a0, d0)
zc = CO[:, 2] - Z0
pick = (dist0 < 0.05) & (zc > -0.45) & (zc < 0.15) & (CO[:, 1] < -0.13)
P = CO[pick]
cen = P.mean(0)
_, _, vt = np.linalg.svd(P - cen)
SD = vt[0] if vt[0][2] > 0 else -vt[0]          # staff direction, pointing up toward the blade
dist, tt = line_dist(CO, cen, SD)
print('STAFF fit pts', len(P), 'centre', cen.round(3), 'dir', SD.round(3),
      'resid p50/p90 %.4f %.4f' % tuple(np.percentile(dist[pick], [50, 90])))
# staff radius profile and colour along the staff
for t0 in np.arange(-1.2, 0.9, 0.1):
    s = (tt >= t0) & (tt < t0 + 0.1) & (dist < 0.06)
    if s.any():
        print('  t %+.1f n%3d dist p50 %.3f lum p50 %.3f z %.2f' % (t0, s.sum(), np.median(dist[s]), np.median(LUM[s]),
                                                                    np.median(CO[s, 2]) - Z0))
for side, g in HAND_GRIP.items():
    s = np.linalg.norm(CO - g, axis=1) < 0.06
    print('  HAND', side, 'n', s.sum(), 'lum p10/50/90', np.percentile(LUM[s], [10, 50, 90]).round(3),
          'staffdist p50', np.median(dist[s]).round(3))

if STAGE == 'stats':
    raise SystemExit(0)

# 2) blade + upper staff: cut the mesh at both grips, the piece holding the blade tip comes loose
in_hand = np.zeros(NV, bool)
for g in HAND_GRIP.values():
    in_hand |= np.linalg.norm(CO - g, axis=1) < 0.06
parent = list(range(NV))


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def union(i, j):
    ri, rj = find(i), find(j)
    if ri != rj:
        parent[ri] = rj


for e in me.edges:
    i, j = e.vertices
    if not (in_hand[i] or in_hand[j]):
        union(i, j)
kd_all = KDTree(NV)
for i in range(NV):
    kd_all.insert(CO[i], i)
kd_all.balance()
for i in range(NV):                      # UV-seam duplicates share a position
    if not in_hand[i]:
        for _, j, _ in kd_all.find_range(CO[i], 1e-5):
            if not in_hand[j]:
                union(i, j)
_, tip_i, _ = kd_all.find(V(-0.55, -0.31, -0.05))
blade_root = find(tip_i)
BLADE = np.array([find(i) == blade_root for i in range(NV)])
T_UPPER = float((HAND_GRIP['Right'] - cen) @ SD)
T_BOT = float(tt[pick].min())
# 3) staff below the upper grip: thin cylinder around the axis (only its core inside the grips)
STAFF = (tt > T_BOT - 0.12) & (tt < T_UPPER + 0.05) & (((dist < 0.045) & ~in_hand) | (dist < 0.022))
WEAPON = BLADE | STAFF
print('SEG blade', int(BLADE.sum()), 'staff', int((STAFF & ~BLADE).sum()), 'weapon', int(WEAPON.sum()),
      'T_BOT %.3f T_UPPER %.3f' % (T_BOT, T_UPPER))


def debug_render(tag, colour_fn, views=(('front', (0, -1, 0)), ('side', (-1, 0, 0)), ('back', (0, 1, 0)))):
    """Colour vertices with colour_fn(i) -> rgb and render ortho views (diagnostic only)."""
    dm = body.data.copy()
    ca = dm.color_attributes.new('dbg', 'FLOAT_COLOR', 'POINT')
    for i in range(NV):
        ca.data[i].color = (*colour_fn(i), 1)
    ob = bpy.data.objects.new('dbg', dm); sc.collection.objects.link(ob)
    m = bpy.data.materials.new('dbg'); m.use_nodes = True
    nt = m.node_tree; attr = nt.nodes.new('ShaderNodeAttribute'); attr.attribute_name = 'dbg'
    em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(attr.outputs['Color'], em.inputs[0])
    nt.links.new(em.outputs[0], nt.nodes['Material Output'].inputs[0])
    dm.materials.clear(); dm.materials.append(m)
    hide = [o for o in sc.objects if o is not ob and o.type == 'MESH']
    for o in hide:
        o.hide_render = True
    sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x = sc.render.resolution_y = 600
    cd = bpy.data.cameras.new('dbgcam'); cd.type = 'ORTHO'; cd.ortho_scale = 2.4
    cam = bpy.data.objects.new('dbgcam', cd); sc.collection.objects.link(cam); sc.camera = cam
    Tg = Vector((0, 0, Z0 - 0.05))
    for name, d in views:
        cam.location = Tg + Vector(d) * 6
        cam.rotation_euler = (Tg - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = str(OUT / f'{tag}_{name}.png'); bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(ob); bpy.data.objects.remove(cam)
    for o in hide:
        o.hide_render = False


if STAGE == 'seg':
    debug_render('seg', lambda i: (1, 0.1, 0.1) if BLADE[i] else (1, 0.8, 0.1) if STAFF[i] else
                 (0.2, 0.9, 1) if in_hand[i] else tuple(COL[i] * 0.8 + 0.1))
    raise SystemExit(0)

# 4) rip the scythe off the body: faces that are mostly scythe get their own copies of the shared vertices,
#    so nothing stretches between the two when the hands swing it (or drop it)
import bmesh  # noqa: E402
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table()
wfaces = [fc for fc in bm.faces if sum(WEAPON[v.index] for v in fc.verts) * 2 > len(fc.verts)]
nv0 = len(bm.verts)
res = bmesh.ops.split(bm, geom=wfaces, use_only_faces=True)
bm.verts.index_update(); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
wset = {v.index for fc in res['geom'] if isinstance(fc, bmesh.types.BMFace) for v in fc.verts}
bm.to_mesh(me); bm.free(); me.update()
verts = me.vertices
NV = len(verts)
CO = np.array([v.co[:] for v in verts])
WEAPON = np.array([i in wset for i in range(NV)])
dist, tt = line_dist(CO, cen, SD)
BLADE = WEAPON & (tt > T_UPPER + 0.05)
print('RIP weapon faces', len(wfaces), 'verts', nv0, '->', NV, 'weapon verts', int(WEAPON.sum()))

# 5) the hands slide down the staff (new grips), so rebuild the staff where the old grips covered it:
#    drop what is left of it there and paste a copy of the clean section just below, moved up the axis
PATCH = ((0.49, 0.62, 0.13), (0.745, 0.875, 0.13))      # (from t, to t, copy offset)
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
sdv = Vector(SD)
ISW = bm.verts.layers.int.new('isw')               # scythe membership survives duplicate/delete
for v in bm.verts:
    v[ISW] = int(WEAPON[v.index])


def face_t(fc):
    c = sum((v.co for v in fc.verts), Vector()) / len(fc.verts)
    t = (np.array(c) - cen) @ SD
    d = np.linalg.norm(np.array(c) - (cen + t * SD))
    return t, d


staff_faces = [(fc,) + face_t(fc) for fc in bm.faces if all(WEAPON[v.index] for v in fc.verts)]
kill, made = [], 0
for lo, hi, off in PATCH:
    kill += [fc for fc, t, d in staff_faces if lo <= t < hi and d < 0.05]
    src = [fc for fc, t, d in staff_faces if lo - off <= t < hi - off and d < 0.05]
    dup = bmesh.ops.duplicate(bm, geom=src)
    nv = [g for g in dup['geom'] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=nv, vec=sdv * off)
    for v in nv:
        v[ISW] = 1
    made += len([g for g in dup['geom'] if isinstance(g, bmesh.types.BMFace)])
bmesh.ops.delete(bm, geom=list(set(kill)), context='FACES')
bm.verts.index_update(); bm.verts.ensure_lookup_table()
bm.to_mesh(me); bm.free(); me.update()
verts = me.vertices
NV = len(verts)
CO = np.array([v.co[:] for v in verts])
dist, tt = line_dist(CO, cen, SD)
# weapon = original scythe vertices plus the pasted staff pieces (tracked through the isw layer)
_isw = np.zeros(NV, dtype=np.int32); me.attributes['isw'].data.foreach_get('value', _isw)
WEAPON = _isw.astype(bool)
me.attributes.remove(me.attributes['isw'])
BLADE = WEAPON & (tt > T_UPPER + 0.05)
print('PATCH removed faces', len(set(kill)), 'pasted faces', made, 'verts', NV, 'weapon verts', int(WEAPON.sum()))
if STAGE == 'profile':
    for t0 in np.arange(-0.40, 1.40, 0.05):
        sl = (tt >= t0) & (tt < t0 + 0.05)
        w = sl & WEAPON & (dist < 0.07); b = sl & ~WEAPON & (dist < 0.05)
        print('PROF t %+.2f weapon n%3d dist p50 %.3f p90 %.3f | body<5cm n%3d dist p10 %.3f' % (
            t0, w.sum(), np.median(dist[w]) if w.any() else 0, np.percentile(dist[w], 90) if w.any() else 0,
            b.sum(), np.percentile(dist[b], 10) if b.any() else 0))
    raise SystemExit(0)

# ================================================================ skeleton
T_LOWER = float((HAND_GRIP['Left'] - cen) @ SD)
# handle runs from the butt (t -0.35) to where the blade starts (t 1.20): right hand at its middle,
# left hand a quarter of the way up from the butt
HANDLE = (-0.35, 1.20)
GRIP_NEW = {'Right': 0.5 * (HANDLE[0] + HANDLE[1]), 'Left': HANDLE[0] + 0.25 * (HANDLE[1] - HANDLE[0])}
GRIP_OLD = {'Right': T_UPPER, 'Left': T_LOWER}
P_REST = Vector(cen + SD * 0.5 * (GRIP_NEW['Right'] + GRIP_NEW['Left']))   # weapon pivot: between the new grips
P_HOLD = Vector(cen + SD * 0.5 * (T_UPPER + T_LOWER))       # idle: pivot where the modelled hands meet the staff
SLIDE = {s: Matrix.Translation(Vector(SD) * (GRIP_NEW[s] - GRIP_OLD[s])) for s in GRIP_NEW}
S_REST = Vector(SD)
_tb = CO[BLADE & (dist > 0.06)]
_bl = Vector(_tb.mean(0)) - P_REST
B_REST = (_bl - _bl.dot(S_REST) * S_REST).normalized()      # blade side, perpendicular to the staff
WV = np.c_[CO[WEAPON], np.ones(int(WEAPON.sum()))]          # weapon vertices (homogeneous) for contact tests
TIP_I = int(np.argmin(np.linalg.norm(CO - np.array(V(-0.55, -0.31, -0.05)), axis=1)))
TOP_T, BOT_T = float(tt[WEAPON].max()), float(tt[WEAPON].min())
print('WEAPON pivot', tuple(round(x, 3) for x in P_REST), 'S', tuple(round(x, 3) for x in S_REST),
      'B', tuple(round(x, 3) for x in B_REST), 'staff t %.3f..%.3f grips %.3f %.3f' % (BOT_T, TOP_T, T_LOWER, T_UPPER))

arm_data = bpy.data.armatures.new('BOSS12_Armature')
rig = bpy.data.objects.new('BOSS12_Armature', arm_data)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
for n, par, h, t in BONES:
    eb = arm_data.edit_bones.new(n)
    eb.head, eb.tail = V(*h), V(*t)
    d = (eb.tail - eb.head).normalized()
    eb.align_roll(Vector((0, -1, 0)) if abs(d.z) > 0.7 else Vector((0, 0, 1)))
eb = arm_data.edit_bones.new('Weapon')
eb.head, eb.tail = P_REST, P_REST + S_REST * 0.3
eb.align_roll(B_REST)
for n, par, h, t in BONES:
    if par:
        e = arm_data.edit_bones[n]
        e.parent = arm_data.edit_bones[par]
        e.use_connect = (e.head - e.parent.tail).length < 1e-6
arm_data.edit_bones['Weapon'].parent = arm_data.edit_bones['Hips']
bpy.ops.object.mode_set(mode='OBJECT')
BONE_NAMES = [b.name for b in arm_data.bones]

# ================================================================ skin weights (body via a watertight proxy, scythe rigid)


def make_proxy(voxel):
    bpy.ops.object.select_all(action='DESELECT')
    px = body.copy(); px.data = body.data.copy(); px.name = 'WeightProxy'
    sc.collection.objects.link(px)
    bm = bmesh.new(); bm.from_mesh(px.data); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.where(WEAPON)[0]], context='VERTS')
    bm.to_mesh(px.data); bm.free()
    rm = px.modifiers.new('remesh', 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = voxel
    bpy.context.view_layer.objects.active = px; px.select_set(True)
    bpy.ops.object.modifier_apply(modifier='remesh')
    # keep only the largest connected shell: the solver fails outright on tiny loose shells (tatter tips)
    bm = bmesh.new(); bm.from_mesh(px.data); bm.verts.ensure_lookup_table()
    seen, shells = set(), []
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        st, comp = [v0], []
        seen.add(v0.index)
        while st:
            x = st.pop(); comp.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index); st.append(y)
        shells.append(comp)
    shells.sort(key=len, reverse=True)
    drop = [v for c in shells[1:] for v in c]
    print('PROXY shells', len(shells), 'kept', len(shells[0]), 'dropped verts', len(drop))
    bmesh.ops.delete(bm, geom=drop, context='VERTS')
    bm.to_mesh(px.data); bm.free()
    px.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    used = {g.group for v in px.data.vertices for g in v.groups if g.weight > 0.01}
    empty = [g.name for g in px.vertex_groups if g.index not in used]
    print('PROXY voxel', voxel, 'verts', len(px.data.vertices), 'empty', empty)
    return px, empty


arm_data.bones['Weapon'].use_deform = False
for voxel in (0.014, 0.018, 0.022, 0.012, 0.026):
    proxy, empty = make_proxy(voxel)
    if not empty:
        break
    bpy.data.objects.remove(proxy, do_unlink=True)
else:
    raise SystemExit('bone heat weighting failed for every voxel size')
arm_data.bones['Weapon'].use_deform = True
bpy.ops.object.select_all(action='DESELECT')
for n in BONE_NAMES:
    body.vertex_groups.new(name=n)
dt = body.modifiers.new('xfer', 'DATA_TRANSFER')
dt.object = proxy; dt.use_vert_data = True; dt.data_types_verts = {'VGROUP_WEIGHTS'}
dt.vert_mapping = 'POLYINTERP_NEAREST'; dt.layers_vgroup_select_src = 'ALL'; dt.layers_vgroup_select_dst = 'NAME'
bpy.context.view_layer.objects.active = body; body.select_set(True)
bpy.ops.object.modifier_apply(modifier='xfer')
bpy.data.objects.remove(proxy, do_unlink=True)
vg = body.vertex_groups
gname = {g.index: g.name for g in vg}
SEG = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm_data.bones}


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + t * ab)).length


# reach limit per bone: heat weighting sometimes hands a robe flap to a far bone (e.g. a hand)
REACH = {n: 0.45 for n in BONE_NAMES}
REACH.update({s + n: r for s in ('Left', 'Right') for n, r in (('Hand', 0.065), ('Fingers', 0.06),
                                                                ('ForeArm', 0.22), ('Arm', 0.28))})
W = []
fixed = 0
for v in verts:
    if WEAPON[v.index]:
        W.append({vg['Weapon'].index: 1.0}); continue
    w = {g.group: g.weight for g in v.groups if g.weight > 0 and gname[g.group] != 'Weapon'}
    keep = {k: x for k, x in w.items() if seg_dist(v.co, *SEG[gname[k]]) < REACH[gname[k]]}
    if not keep:
        near = min((n for n in BONE_NAMES if n != 'Weapon'), key=lambda n: seg_dist(v.co, *SEG[n]))
        keep = {vg[near].index: 1.0}
    fixed += keep.keys() != w.keys()
    s = sum(keep.values())
    W.append({k: x / s for k, x in keep.items()})
print('FAR influences removed on verts', fixed)
# spatial smoothing over body vertices only (seam duplicates share a position, so they stay identical)
body_idx = [i for i in range(NV) if not WEAPON[i]]
kd = KDTree(len(body_idx))
for i in body_idx:
    kd.insert(verts[i].co, i)
kd.balance()
R = 0.035
for _ in range(2):
    new = list(W)
    for i in body_idx:
        acc, tot = {}, 0.0
        for co, j, dd in kd.find_range(verts[i].co, R):
            k = 1.0 - dd / R
            tot += k
            for g, x in W[j].items():
                acc[g] = acc.get(g, 0.0) + x * k
        new[i] = {g: x / tot for g, x in acc.items()}
    W = new
for v in verts:
    for gi in [g.group for g in v.groups]:
        vg[gi].remove([v.index])
    for g, x in W[v.index].items():
        if x > 0.002:
            vg[g].add([v.index], x, 'REPLACE')
bpy.context.view_layer.objects.active = body
bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
print('UNWEIGHTED', sum(1 for v in verts if not any(g.weight > 0 for g in v.groups)))
body.parent = rig
body.matrix_parent_inverse.identity()
ARM_MOD = body.modifiers.new('Armature', 'ARMATURE'); ARM_MOD.object = rig

if STAGE == 'weights':
    pal = {}
    import colorsys
    for k, n in enumerate(BONE_NAMES):
        pal[vg[n].index] = colorsys.hsv_to_rgb((k * 0.381) % 1, 0.85, 1)

    def wc(i):
        gs = verts[i].groups
        if not gs:
            return (0, 0, 0)
        c = np.zeros(3)
        for g in gs:
            c += np.array(pal[g.group]) * g.weight
        return tuple(c)
    debug_render('w', wc)
    raise SystemExit(0)

# ================================================================ posing helpers
pbs = rig.pose.bones
REST = {b.name: b.matrix_local.copy() for b in arm_data.bones}
for pb in pbs:
    pb.rotation_mode = 'QUATERNION'
rig.animation_data_create()


def rx(a): return Quaternion((1, 0, 0), D(a))
def ry(a): return Quaternion((0, 1, 0), D(a))
def rz(a): return Quaternion((0, 0, 1), D(a))
def ypr(yaw, pitch, roll): return rz(yaw) @ rx(pitch) @ ry(roll)   # + yaw = turn to own left, + pitch = lean forward
def smooth(u): return u * u * (3 - 2 * u)
def upd(): bpy.context.view_layer.update()


def set_local(name, q_arm):
    """FK: rotate a bone by q_arm expressed on armature axes (composes with the parent's rotation)."""
    r = REST[name].to_quaternion()
    pbs[name].rotation_quaternion = r.inverted() @ q_arm @ r


def aim(name, direction):
    rd = (REST[name].to_3x3() @ Vector((0, 1, 0))).normalized()
    return rd.rotation_difference(direction.normalized())


def place(name, head, q):
    m = (q @ REST[name].to_quaternion()).to_matrix().to_4x4()
    m.translation = head
    pbs[name].matrix = m
    upd()


def two_bone(H, T_, L1, L2, pole):
    d_vec = T_ - H
    d = max(abs(L1 - L2) * 1.01, min(d_vec.length, (L1 + L2) * 0.999))
    u = d_vec.normalized()
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, L1 * L1 - a * a))
    pp = (pole - pole.dot(u) * u).normalized()
    return H + a * u + h * pp, H + d * u


def frame_q(S, B):
    """Weapon orientation from staff direction S (toward the blade end) and blade side B."""
    y = Vector(S).normalized()
    z = (Vector(B) - Vector(B).dot(y) * y).normalized()
    return Matrix((y.cross(z), y, z)).transposed().to_quaternion()


Q_W0 = frame_q(S_REST, B_REST)


def weapon_G(P, q):
    """Rigid transform taking the rest scythe to pivot P with orientation q."""
    return Matrix.Translation(P) @ (q @ Q_W0.inverted()).to_matrix().to_4x4() @ Matrix.Translation(-P_REST)


# ---- key tracks: Hermite with Catmull-Rom slopes; 'ease' keys get flat slopes (slow in / slow out)
def track(keys, chan, f):
    ks = [(k['f'], k[chan], k.get('ease', True)) for k in keys]
    if f <= ks[0][0]:
        return ks[0][1]
    if f >= ks[-1][0]:
        return ks[-1][1]
    i = max(j for j in range(len(ks) - 1) if ks[j][0] <= f)
    (f0, v0, e0), (f1, v1, e1) = ks[i], ks[i + 1]

    def slope(j):
        if ks[j][2] or j == 0 or j == len(ks) - 1:
            return v0 * 0
        return (ks[j + 1][1] - ks[j - 1][1]) / (ks[j + 1][0] - ks[j - 1][0])
    m0, m1 = slope(i), slope(i + 1)
    h = f1 - f0; s = (f - f0) / h
    h00, h10, h01, h11 = 2*s**3 - 3*s**2 + 1, s**3 - 2*s**2 + s, -2*s**3 + 3*s**2, s**3 - s**2
    return v0 * h00 + m0 * (h * h10) + v1 * h01 + m1 * (h * h11)


TRUNK = ('hx', 'hy', 'hz', 'hyaw', 'hp', 'hr', 'syaw', 'sp', 'sr', 'nyaw', 'np', 'nr')
READY = {c: 0.0 for c in TRUNK}
SPINE_W = (('Spine', 0.30), ('Spine1', 0.35), ('Spine2', 0.35))
NECK_W = (('Neck', 0.4), ('Head', 0.6))
LIMP = {'Left': 0.0, 'Right': 0.0}


def pose_trunk(c):
    for pb in pbs:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    qh = ypr(c['hyaw'], c['hp'], c['hr'])
    set_local('Hips', qh)
    pbs['Hips'].location = REST['Hips'].to_quaternion().inverted() @ Vector((c['hx'], c['hy'], c['hz']))
    for n, w in SPINE_W:
        set_local(n, ypr(c['syaw'] * w, c['sp'] * w, c['sr'] * w))
    for n, w in NECK_W:
        set_local(n, ypr(c['nyaw'] * w, c['np'] * w, c['nr'] * w))
    return qh


def robe_pose(qh, robe):
    """robe: 4 world-space (yaw, pitch, roll) triples; + pitch swings the hem backward."""
    prev = qh
    for k in range(4):
        q = ypr(*robe[k])
        set_local('Robe%d' % (k + 1), prev.inverted() @ q)
        prev = q


def chest_carry():
    """Rigid transform of the chest from rest to now (the scythe rides with it while carried)."""
    return pbs['Spine2'].matrix @ REST['Spine2'].inverted()


ARM_L = {s: ((REST[s + 'ForeArm'].translation - REST[s + 'Arm'].translation).length,
             (REST[s + 'Hand'].translation - REST[s + 'ForeArm'].translation).length) for s in ('Left', 'Right')}
STATS = {}


def solve_arm(side, Hm, chest_q):
    """Hand bone to armature matrix Hm (wrist at Hm.translation) with an analytic two-bone IK."""
    sx = 1 if side == 'Left' else -1
    arm, fore, hand, fing = (side + n for n in ('Arm', 'ForeArm', 'Hand', 'Fingers'))
    S = pbs[arm].head.copy()
    Wt = Hm.translation.copy()
    L1, L2 = ARM_L[side]
    pole = chest_q @ Vector((sx * 0.9, 0.35, -0.35))
    E, Wr = two_bone(S, Wt, L1, L2, pole)
    place(arm, S, aim(arm, E - S))
    d = (Wr - E).normalized()
    q0 = aim(fore, d)
    # twist the forearm halfway toward the hand's roll so the wrist does not candy-wrap
    xf = (q0 @ REST[fore].to_quaternion()) @ Vector((1, 0, 0))
    xh = Hm.to_quaternion() @ Vector((1, 0, 0))
    xh = (xh - xh.dot(d) * d)
    if xh.length > 1e-6:
        ang = xf.angle(xh.normalized()) * (1 if d.dot(xf.cross(xh)) > 0 else -1)
        q0 = Quaternion(d, 0.5 * ang) @ q0
    place(fore, E, q0)
    m = Hm.copy(); m.translation = Wr
    pbs[hand].matrix = m; upd()
    pbs[fing].matrix = m @ REST[hand].inverted() @ REST[fing]; upd()
    return (Wt - Wr).length


def reach_excess(side, Wt):
    S = pbs[side + 'Arm'].head
    L1, L2 = ARM_L[side]
    d = Wt - S
    return max(0.0, d.length - 0.985 * (L1 + L2)), d.normalized()


def grip(G, chest_q):
    """Both hands locked on the scythe; nudge the scythe toward the shoulders if a hand cannot reach."""
    shift = Vector()
    for _ in range(8):
        Gs = Matrix.Translation(shift) @ G
        tot = Vector(); bad = 0.0
        for s in ('Left', 'Right'):
            ex, u = reach_excess(s, (Gs @ SLIDE[s] @ REST[s + 'Hand']).translation)
            tot -= u * ex; bad = max(bad, ex)
        if bad < 1e-4:
            break
        shift += tot * 1.05
    Gs = Matrix.Translation(shift) @ G
    pbs['Weapon'].matrix = Gs @ REST['Weapon']; upd()
    miss = max(solve_arm(s, Gs @ SLIDE[s] @ REST[s + 'Hand'], chest_q) for s in ('Left', 'Right'))
    return Gs, shift.length, miss


def limp_arm(side, chest_q, hang, open_fingers):
    """Released arm: wrist pulled toward a hanging target in the chest frame, hand continues the forearm."""
    sx = 1 if side == 'Left' else -1
    arm, fore, hand, fing = (side + n for n in ('Arm', 'ForeArm', 'Hand', 'Fingers'))
    S = pbs[arm].head.copy()
    Wt = S + chest_q @ Vector((sx * hang[0], hang[1], hang[2]))
    L1, L2 = ARM_L[side]
    E, Wr = two_bone(S, Wt, L1, L2, chest_q @ Vector((sx * 0.6, 0.5, 0.0)))
    place(arm, S, aim(arm, E - S))
    qf = aim(fore, Wr - E)
    place(fore, E, qf)
    place(hand, Wr, qf)
    pbs[fing].rotation_quaternion = Quaternion((1, 0, 0), D(-open_fingers))
    upd()


# ---- contact / clearance diagnostics
WV_T = WV.T


def weapon_min_z(G):
    M = np.array(G)
    return float((M[2] @ WV_T).min())


def staff_body_clearance(G):
    """Closest approach of the staff (both ends) to the torso and head capsules, in metres (negative = inside)."""
    a = G @ Vector(cen + SD * BOT_T); b = G @ Vector(cen + SD * TOP_T)
    best = 9.0
    for c0, c1, r in ((pbs['Spine'].head, pbs['Spine2'].tail, 0.15), (pbs['Head'].head, pbs['Head'].tail, 0.11)):
        for k in range(41):
            p = a.lerp(b, k / 40)
            best = min(best, seg_dist(p, c0, c1) - r)
    return best

# ================================================================ robe follow-through (spring cascade on the hips motion)
K_DRAG = 9.0                        # degrees of hem trail per m/s of travel
OMEGA = (13.0, 10.5, 8.5, 7.0)      # rad/s per chain link, top to bottom
ZETA = 0.42                         # a little overshoot and settle (realistic: small)
FLUTTER = (1.2, 2.4, 3.6, 4.8)      # walk-only ghostly ripple, degrees


def hips_series(chans):
    out = []
    for c in chans:
        out.append((Vector((c['hx'], c['hy'], c['hz'])), c['hyaw'], c['hp'], c['hr'], c.get('vf', 0.0)))
    return out


def robe_targets(chans, f):
    hs = hips_series(chans)
    n = len(hs) - 1
    p0 = hs[max(0, f - 1)][0]; p1 = hs[min(n, f + 1)][0]
    vel = (p1 - p0) * FPS / max(1, min(n, f + 1) - max(0, f - 1))
    _, yaw, hp, hr, vf = hs[f]
    loc = rz(-yaw) @ vel                 # into the hips' heading frame
    fwd = -loc.y + vf
    side = loc.x
    return Vector((yaw, 0.7 * hp + K_DRAG * fwd, 0.7 * hr + K_DRAG * side)), fwd, side


def robe_sim(chans, loop, init=None, flutter=False):
    n = len(chans) - 1
    reps = 4 if loop else 1
    st = [None] * 4
    out = []
    for r in range(reps):
        for f in range(n + 1 if not loop else n):
            tgt, fwd, side = robe_targets(chans, f)
            if st[0] is None:
                base = [Vector(x) for x in init] if init else [tgt.copy() for _ in range(4)]
                st = [[base[k].copy(), Vector()] for k in range(4)]
                if init and not loop:     # frame 0 is exactly the idle hem
                    out.append([b.copy() for b in base])
                    continue
            res = []
            prev = tgt
            for k in range(4):
                goal = prev + Vector((0, 0.25 * K_DRAG * fwd * (k > 0), 0.25 * K_DRAG * side * (k > 0)))
                a, v = st[k]
                w = OMEGA[k]
                for _ in range(4):
                    dt = 1 / FPS / 4
                    acc = w * w * (goal - a) - 2 * ZETA * w * v
                    v = v + acc * dt
                    a = a + v * dt
                st[k] = [a, v]
                res.append(a.copy())
                prev = a
            if r == reps - 1:
                out.append(res)
    if loop:                          # the last repetition is periodic: frame n repeats frame 0
        out.append([x.copy() for x in out[0]])
    if flutter:
        for f in range(n + 1):
            for k in range(4):
                ph = 2 * math.pi * (f / n - 0.11 * k)
                out[f][k] = out[f][k] + Vector((0, FLUTTER[k] * math.sin(ph), 0.7 * FLUTTER[k] * math.sin(ph + 1.3)))
    for f in range(n + 1):            # the hem turns with the hips (no twist lag), only swing/roll trail
        for k in range(4):
            out[f][k] = Vector((chans[f]['hyaw'], out[f][k].y, out[f][k].z))
    if init and not loop:             # land back on the idle hem pose
        for f in range(max(0, n - 12), n + 1):
            u = smooth((f - (n - 12)) / 12)
            for k in range(4):
                tgt = Vector((out[f][k].x, init[k][1], init[k][2]))
                out[f][k] = out[f][k].lerp(tgt, u)
    return [[tuple(a) for a in fr] for fr in out]


# ================================================================ clips
def keys_from(spec):
    """spec: list of (frame, ease, overrides). Trunk channels carry forward; 'w' = (P, S, B) in rest-chest space."""
    out, cur = [], dict(READY, w=(P_REST.copy(), S_REST.copy(), B_REST.copy()))
    for f, ease, ov in spec:
        cur = dict(cur, **ov)
        if 'ww' not in ov:
            cur['ww'] = None
        k = dict(cur); k['f'] = f; k['ease'] = ease
        P, S, B = k['w']
        k['wp'] = Vector(P); k['wq'] = Vector(frame_q(S, B))
        out.append(k)
    for k in out:                     # 'ww' keys give the scythe in world space: convert into rest-chest space
        if 'ww' in k and k['ww'] is not None:
            pose_trunk(chans_at(out, k['f'])); upd()
            carry = chest_carry()
            P, S, B = k['ww']
            k['wp'] = carry.inverted() @ Vector(P)
            k['wq'] = Vector(carry.to_quaternion().inverted() @ frame_q(S, B))
    for i in range(1, len(out)):      # keep quaternions in one hemisphere
        if out[i]['wq'].dot(out[i - 1]['wq']) < 0:
            out[i]['wq'] = -out[i]['wq']
    return out


def swing(A, S0, deg):
    """Staff direction and leading blade side after turning S0 by deg about axis A (blade leads the cut)."""
    A = Vector(A).normalized(); S0 = Vector(S0).normalized()
    S0 = (S0 - S0.dot(A) * A).normalized()
    q = Quaternion(A, D(deg))
    S = q @ S0
    return S, A.cross(S)


def chans_at(keys, f):
    c = {ch: track(keys, ch, f) for ch in TRUNK}
    c['vf'] = 0.0
    return c


def weapon_rel(keys, f):
    P = track(keys, 'wp', f)
    q = Quaternion(track(keys, 'wq', f)).normalized()
    return P, q


# ---- Walk: in-place glide, 40 frames (1.33 s), one bob + sway per cycle
NW = 40
V_GLIDE = 1.2


def walk_chans(f):
    p = 2 * math.pi * f / NW
    return dict(hx=0.0, hy=0.0, hz=0.035 * math.sin(p), hyaw=2.0 * math.sin(p + 0.6), hp=9.0 + 1.5 * math.sin(p - 0.9),
                hr=2.2 * math.sin(p), syaw=-1.2 * math.sin(p + 0.6), sp=4.0 + 1.5 * math.sin(p - 1.4),
                sr=-1.4 * math.sin(p - 0.5), nyaw=-0.8 * math.sin(p + 0.6), np=-9.0 + 1.2 * math.sin(p - 1.9),
                nr=-0.8 * math.sin(p - 0.9), vf=V_GLIDE)


def walk_weapon(f):
    p = 2 * math.pi * f / NW
    q = Quaternion((1, 0, 0), D(1.6 * math.sin(p - 1.0))) @ Quaternion((0, 1, 0), D(1.2 * math.sin(p - 0.4)))
    return P_HOLD + Vector((0, 0, 0.008 * math.sin(p - 1.2))), (q @ Q_W0)


WALK_CHANS = [walk_chans(f) for f in range(NW + 1)]
WALK_ROBE = robe_sim(WALK_CHANS, True, flutter=True)
IDLE_ROBE = WALK_ROBE[0]
W0 = walk_chans(0)
W0_TRUNK = {k: W0[k] for k in TRUNK}

# ---- attacks (enemy telegraphs: 14-16 frame wind-ups; strike frames marked in params.json)
_p0, _q0 = walk_weapon(0)            # the idle (Walk frame 0) scythe hold every clip starts and ends on
_r0 = _q0 @ Q_W0.inverted()
RS = _r0 @ S_REST; RB = _r0 @ B_REST; RP = _p0.copy()


def ready(**ov):
    return dict(W0_TRUNK, w=(RP, RS, RB), **ov)


C = Vector((0, 0, Z0 + 0.50))      # rest chest point (between the shoulders, a little low)
# Attack1: diagonal reap -- scythe cocked behind the head (blade hanging back-right), whipped over the right
# side and down across the front to the low left, blade leading. Swing plane tilted forward so the tip reaches out.
A1_AX = Vector((0.10, -0.62, 0.78))
def a1w(deg, x, y, z):
    return (Vector((x, y, z + Z0 - 1.18)), *swing(A1_AX, S_REST, deg))
A1 = [(0, True, ready()),
      (7, True, dict(hz=-0.04, hp=13, sp=7, hyaw=6, np=-6, w=(RP + Vector((0.02, -0.08, -0.05)), RS, RB))),
      (11, False, dict(hz=0.04, hy=0.01, hyaw=-10, hp=4, hr=-1, syaw=-5, sp=0, np=-6, nyaw=6,
                       w=a1w(-60, 0.12, -0.30, 1.90))),
      (16, True, dict(hz=0.10, hy=0.04, hyaw=-24, hp=-6, hr=-3, syaw=-12, sp=-8, sr=-2, np=-6, nyaw=14,
                      w=a1w(-85, 0.16, -0.10, 2.02))),
      (20, True, dict(hz=0.11, hy=0.05, hyaw=-27, syaw=-13, nyaw=15, w=a1w(-90, 0.17, -0.08, 2.04))),
      (23, False, dict(hz=0.03, hy=-0.06, hyaw=-4, hp=10, hr=0, syaw=0, sp=6, sr=0, np=-10, nyaw=4,
                       w=a1w(30, -0.02, -0.40, 1.68))),
      (26, False, dict(hz=-0.05, hy=-0.14, hyaw=18, hp=20, hr=4, syaw=8, sp=12, sr=2, np=-12, nyaw=-6,
                       w=a1w(75, 0.02, -0.36, 1.50))),
      (30, True, dict(hz=-0.07, hy=-0.15, hyaw=26, hp=22, hr=5, syaw=12, sp=13, np=-10, nyaw=-10,
                      w=a1w(100, 0.08, -0.30, 1.42))),
      (40, True, dict(hz=-0.03, hy=-0.08, hyaw=14, hp=15, hr=2, syaw=6, sp=9, np=-9, nyaw=-4,
                      w=a1w(45, 0.00, -0.32, 1.62))),
      (54, True, ready())]
# Attack2: full-turn sweep -- coil right with the scythe drawn back, then spin a whole turn (+yaw) with the
# scythe pushed out front, blade flat-ish and leading to the left, so the tip draws a wide circle at chest height.
def sbw(P, S, lead):
    S = Vector(S).normalized(); L = Vector(lead)
    return (Vector(P), S, (L - L.dot(S) * S).normalized())
A2_COIL = sbw((-0.25, -0.10, 1.62), (-0.55, 0.45, 0.70), (0.3, -1.0, 0.2))
A2_OUT = sbw((0.05, -0.35, 1.65), (-0.45, -0.60, 0.0), (1.0, 0.0, -0.2))
A2 = [(0, True, ready()),
      (8, True, dict(hz=-0.04, hp=12, sp=6, hyaw=8, w=(RP + Vector((0.0, 0.0, -0.05)), RS, RB))),
      (16, True, dict(hz=0.08, hyaw=-50, hp=2, hr=-5, syaw=-22, sp=-2, sr=-3, nyaw=30, np=-6, w=A2_COIL)),
      (20, True, dict(hz=0.09, hyaw=-56, syaw=-24, nyaw=32, w=A2_COIL)),
      (23, False, dict(hz=0.07, hyaw=-14, hp=10, hr=4, syaw=-6, sp=4, sr=2, nyaw=10, np=-8, w=A2_OUT)),
      (26, False, dict(hz=0.05, hyaw=70, hp=12, hr=6, syaw=6, nyaw=-4, w=A2_OUT)),
      (30, False, dict(hz=0.04, hyaw=180, syaw=10, nyaw=-8)),
      (34, False, dict(hz=0.03, hyaw=285, syaw=12, nyaw=-10)),
      (38, False, dict(hz=0.02, hyaw=345, hr=4, syaw=12, nyaw=-8, hp=11)),
      (42, True, dict(hz=0.0, hyaw=368, hr=2, syaw=10, sp=5, nyaw=-6, hp=11,
                      w=sbw((0.04, -0.33, 1.62), (-0.42, -0.55, 0.15), (1.0, 0.1, -0.1)))),
      (50, True, dict(hz=0.0, hyaw=358, hr=0, syaw=2, sp=5, nyaw=-2, hp=10,
                      w=(RP + Vector((0.03, -0.05, 0.0)), RS, RB))),
      (60, True, ready(hyaw=360.0 + W0['hyaw']))]
# Attack3: overhead chop -- rise with the scythe over the right shoulder, lean back, then dive and bring it over
# so the blade hooks down onto whatever stands one metre in front (tip ~0.6 m high), wrench it back.
def s_aer(az, el, roll):
    """Staff from azimuth/elevation (az 0 = forward, - = toward own right) and blade roll about the staff."""
    a, e = D(az), D(el)
    S = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    p1 = S.cross(Vector((0, 0, 1))).normalized(); p2 = S.cross(p1)
    return S, math.cos(D(roll)) * p1 + math.sin(D(roll)) * p2


# vertical chop: the staff swings in an upright plane (turned 15 deg so the tip lands in front of the body
# centre), the blade lies in that plane and leads, so its hook points at the target the whole way down
S_IMP = Vector((0.255, -0.951, 0.174)).normalized()
B_IMP = Vector((0.045, -0.168, -0.985))
B_IMP = (B_IMP - B_IMP.dot(S_IMP) * S_IMP).normalized()
K3 = Vector((-0.966, -0.259, 0.0)).normalized()    # chop axis: + raises the blade end up and back


def a3w(deg, x, y, z):
    q = Quaternion(K3, D(deg))
    return (Vector((x, y, z)), q @ S_IMP, q @ B_IMP)


A3 = [(0, True, ready()),
      (8, True, dict(hz=-0.05, hp=14, sp=8, np=-4, w=(RP + Vector((0.0, -0.02, -0.05)), RS, RB))),
      (20, True, dict(hz=0.15, hy=0.06, hp=-10, sp=-10, np=-12, hyaw=-6, syaw=-5, nyaw=6,
                      ww=a3w(140, -0.22, 0.05, 2.12))),
      (24, True, dict(hz=0.17, hy=0.07, hp=-12, sp=-12, np=-12, hyaw=-7, syaw=-6, ww=a3w(146, -0.22, 0.06, 2.15))),
      (28, False, dict(hz=0.10, hy=-0.10, hp=6, sp=2, np=-12, hyaw=-2, syaw=-2, nyaw=2, ww=a3w(60, -0.18, -0.42, 1.78))),
      (31, False, dict(hz=-0.10, hy=-0.26, hp=24, sp=15, np=-16, hyaw=0, syaw=0, nyaw=0, ww=a3w(0, -0.14, -0.71, 1.27))),
      (34, True, dict(hz=-0.12, hy=-0.28, hp=26, sp=16, np=-15, ww=a3w(-6, -0.14, -0.73, 1.24))),
      (40, True, dict(hz=-0.10, hy=-0.27, hp=24, sp=15, np=-14, ww=a3w(-3, -0.14, -0.72, 1.26))),
      (48, True, dict(hz=0.0, hy=-0.10, hp=13, sp=8, np=-10, ww=a3w(40, -0.14, -0.45, 1.50))),
      (64, True, ready())]
ATTACKS = {'Attack1': (A1, 24), 'Attack2': (A2, 25), 'Attack3': (A3, 31)}

# ---- Die: struck back, lets go of the scythe, sinks into a heap, falls face down
RF = 11                              # frame the hands open
DIE = [(0, True, ready()),
       (5, False, dict(hy=0.08, hz=0.04, hp=-14, sp=-10, np=-16, nyaw=6, hr=-3)),
       (11, True, dict(hy=0.10, hz=0.02, hp=-9, sp=-14, np=-12, nyaw=10, hr=-4)),
       (22, False, dict(hy=0.06, hz=-0.28, hp=6, sp=12, np=22, nyaw=6, hr=5, syaw=-4)),
       (34, True, dict(hy=0.02, hz=-0.60, hp=12, sp=26, np=34, nyaw=10, hr=7, hyaw=-8, syaw=-6, sr=4)),
       (40, True, dict(hy=0.00, hz=-0.62, hp=15, sp=28, np=36, nyaw=10, hr=7, hyaw=-8)),
       (52, False, dict(hy=-0.46, hz=-0.98, hp=82, sp=10, np=6, nyaw=34, nr=10, hr=4, hyaw=-10, syaw=-4, sr=0)),
       (56, True, dict(hy=-0.50, hz=-0.95, hp=79, sp=9, np=4)),
       (61, True, dict(hy=-0.52, hz=-0.98, hp=82, sp=10, np=6)),
       (90, True, dict(hy=-0.52, hz=-0.98, hp=82, sp=10, np=6))]
for i, (f, e, ov) in enumerate(DIE):
    DIE[i] = (f, e, dict(ready(), **ov) if i == 0 else ov)
DIE_ROBE_KEYS = [(14, None), (30, ((-6, 16, 4), (-6, 48, 6), (-6, 84, 4), (-6, 96, 2))),
                 (40, ((-8, 22, 4), (-8, 55, 6), (-8, 88, 4), (-8, 98, 2))),
                 (52, ((-10, 84, 2), (-10, 90, 2), (-10, 92, 1), (-10, 93, 0))),
                 (90, ((-10, 84, 2), (-10, 90, 2), (-10, 92, 1), (-10, 93, 0)))]
HANG = (0.06, 0.06, -0.44)           # limp wrist target from the shoulder, in the chest frame
# the scythe: falls from the hands, lands on its butt end, tips over to the character's right and lies flat
FALL_END = 36
S_LIE = Vector((-0.30, -0.95, 0.0)).normalized()     # lies beside the body on its right, blade end forward
B_LIE = Vector((-0.95, 0.30, 0.0)).normalized()      # blade flat on the floor, pointing outward
P_LIE = Vector((-0.72, -0.10, 0.0))


def die_robe(f, sim):
    ks = [k for k in DIE_ROBE_KEYS if k[1] is not None]
    if f <= DIE_ROBE_KEYS[0][0]:
        return sim
    w = smooth(min(1.0, (f - 14) / 16))
    if f <= ks[0][0]:
        tgt = ks[0][1]
    else:
        i = max(j for j in range(len(ks)) if ks[j][0] <= f)
        if i == len(ks) - 1:
            tgt = ks[-1][1]
        else:
            u = smooth((f - ks[i][0]) / (ks[i + 1][0] - ks[i][0]))
            tgt = tuple(tuple(a + (b - a) * u for a, b in zip(ks[i][1][k], ks[i + 1][1][k])) for k in range(4))
    return [tuple(sv + (tv - sv) * w for sv, tv in zip(sim[k], tgt[k])) for k in range(4)]


# ================================================================ bake
def keyframe(f, prev):
    for pb in pbs:
        q = pb.rotation_quaternion.copy()
        if pb.name in prev and prev[pb.name].dot(q) < 0:
            q.negate()
        pb.rotation_quaternion = q
        prev[pb.name] = q
        pb.keyframe_insert('rotation_quaternion', frame=f)
        if pb.name in ('Hips', 'Weapon'):
            pb.keyframe_insert('location', frame=f)


def new_action(name):
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    return act


def finish(act, n, cyclic):
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, n
    act.use_cyclic = cyclic
    act.use_fake_user = True


def report(name, rows):
    shift = max(r[0] for r in rows); miss = max(r[1] for r in rows)
    clr = min(r[2] for r in rows); wz = min(r[3] for r in rows)
    print(f'CLIP {name} frames {len(rows)} GRIP_SHIFT_MAX {shift:.3f} at f{[r[0] for r in rows].index(shift)} '
          f'ARM_MISS_MAX {miss:.4f} STAFF_CLEAR_MIN {clr:.3f} at f{[r[2] for r in rows].index(clr)} '
          f'WEAPON_MIN_Z {wz:.3f} at f{[r[3] for r in rows].index(wz)}')


def pose_frame(c, robe, wrel):
    qh = pose_trunk(c)
    robe_pose(qh, robe)
    upd()
    carry = chest_carry()
    chest_q = carry.to_quaternion()
    P, q = wrel
    G = carry @ weapon_G(P, q)
    lift = -weapon_min_z(G)
    if lift > 0:                      # nothing goes through the floor: lift the scythe (the grip follows)
        G = Matrix.Translation((0, 0, lift)) @ G
    G, shift, miss = grip(G, chest_q)
    return G, shift, miss


ARM_MOD.show_viewport = False        # posing does not need the deformed mesh
CLIPS = {}
act = new_action('Walk'); prev = {}; rows = []
for f in range(NW + 1):
    sc.frame_set(f)
    G, sh, ms = pose_frame(WALK_CHANS[f], WALK_ROBE[f], walk_weapon(f))
    rows.append((sh, ms, staff_body_clearance(G), weapon_min_z(G)))
    keyframe(f, prev)
finish(act, NW, True)
report('Walk', rows)
CLIPS['Walk'] = {'frames': NW, 'loop': True, 'speed': V_GLIDE / FPS}

ONLY = os.environ.get('BOSS12_ONLY')
for name, (spec, hit) in ATTACKS.items():
    if ONLY and name != ONLY:
        continue
    keys = keys_from(spec)
    n = keys[-1]['f']
    chans = [chans_at(keys, f) for f in range(n + 1)]
    robe = robe_sim(chans, False, init=IDLE_ROBE)
    act = new_action(name); prev = {}; rows = []
    for f in range(n + 1):
        G, sh, ms = pose_frame(chans[f], robe[f], weapon_rel(keys, f))
        rows.append((sh, ms, staff_body_clearance(G), weapon_min_z(G)))
        keyframe(f, prev)
    finish(act, n, False)
    report(name, rows)
    for f in (hit - 2, hit, hit + 2, hit + 4):
        sc.frame_set(f)
        pose_frame(chans[f], robe[f], weapon_rel(keys, f))
        G = pbs['Weapon'].matrix @ REST['Weapon'].inverted()
        print('  TIP f%d' % f, tuple(round(x, 2) for x in G @ Vector(CO[TIP_I])))
    CLIPS[name] = {'frames': n, 'loop': False, 'hit': hit}


def body_min_z():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    m = ev.to_mesh()
    z = np.array([v.co.z for v in m.vertices])
    ev.to_mesh_clear()
    return float(z[~WEAPON].min())


def die_pose(f, keys, chans, robe, lift, fall):
    c = dict(chans[f]); c['hz'] += lift
    qh = pose_trunk(c)
    robe_pose(qh, die_robe(f, robe[f]))
    upd()
    carry = chest_carry(); chest_q = carry.to_quaternion()
    if f <= RF:
        G = carry @ weapon_G(*weapon_rel(keys, f))
        G, _, _ = grip(G, chest_q)
        return G
    G = fall[f]
    pbs['Weapon'].matrix = G @ REST['Weapon']; upd()
    u = smooth(min(1.0, (f - RF) / 9))
    for s in ('Left', 'Right'):
        sx = 1 if s == 'Left' else -1
        S = pbs[s + 'Arm'].head
        g0 = chest_q.inverted() @ (GRIP0[s] - S)
        g0 = Vector((g0.x * sx, g0.y, g0.z))
        limp_arm(s, chest_q, g0.lerp(Vector(HANG), u), 25 * u)
    return G


if not ONLY or ONLY == 'Die':
    keys = keys_from(DIE)
    n = keys[-1]['f']
    chans = [chans_at(keys, f) for f in range(n + 1)]
    robe = robe_sim(chans, False, init=IDLE_ROBE)
    # wrists at the release frame (chest frame) for the hand-off to the limp arms
    c = chans[RF]; qh = pose_trunk(c); robe_pose(qh, robe[RF]); upd()
    carry = chest_carry()
    G_RF, _, _ = grip(carry @ weapon_G(*weapon_rel(keys, RF)), carry.to_quaternion())
    GRIP0 = {s: pbs[s + 'Hand'].head.copy() for s in ('Left', 'Right')}
    # scythe fall: free fall + turn toward a flat lie, kept on top of the floor
    q_rf = G_RF.to_quaternion() @ Q_W0
    p_rf = G_RF @ P_REST
    q_lie = frame_q(S_LIE, B_LIE)
    if q_lie.dot(q_rf) < 0:
        q_lie.negate()
    fall = {}
    for f in range(RF + 1, n + 1):
        u = min(1.0, (f - RF) / (FALL_END - RF))
        ur = smooth(min(1.0, u ** 1.4))
        q = q_rf.slerp(q_lie, ur)
        t = (f - RF) / FPS
        P = p_rf.lerp(P_LIE, smooth(u)); P.z = p_rf.z - 0.5 * 9.81 * t * t
        if f > FALL_END:              # small bounce after the flat landing, then rest
            P.z += 0.025 * math.sin(math.pi * min(1.0, (f - FALL_END) / 6)) * (f - FALL_END <= 6)
        G = weapon_G(P, q)
        G = Matrix.Translation((0, 0, max(0.0, -weapon_min_z(G)))) @ G
        fall[f] = G
    # pass 1: how far the body sinks into the floor; pass 2: bake with a smoothed lift
    ARM_MOD.show_viewport = True
    need = []
    for f in range(n + 1):
        die_pose(f, keys, chans, robe, 0.0, fall)
        need.append(max(0.0, -body_min_z()))
    lift = [max(need[max(0, f - 3):f + 4]) for f in range(n + 1)]
    lift = [sum(lift[max(0, f - 2):f + 3]) / len(lift[max(0, f - 2):f + 3]) for f in range(n + 1)]
    lift = [max(a, b) for a, b in zip(lift, need)]
    print('DIE lift', [round(x, 3) for x in lift])
    act = new_action('Die'); prev = {}; rows = []
    for f in range(n + 1):
        G = die_pose(f, keys, chans, robe, lift[f], fall)
        rows.append((0.0, 0.0, staff_body_clearance(G), weapon_min_z(G)))
        keyframe(f, prev)
    print('DIE body_min_z final', round(body_min_z(), 3))
    finish(act, n, False)
    report('Die', rows)
    CLIPS['Die'] = {'frames': n, 'loop': False, 'release': RF}

rig.animation_data.action = bpy.data.actions['Walk']
sc.frame_start, sc.frame_end = 0, NW
sc.frame_set(0)
(OUT / (NAME + '_params.json' if NAME != 'boss12' else 'params.json')).write_text(json.dumps({'clips': CLIPS}, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / (NAME + '.blend')))
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); body.select_set(True)
bpy.ops.export_scene.gltf(
    filepath=str(OUT / (NAME + '.glb')), export_format='GLB', use_selection=True,
    export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=1,
    export_def_bones=True, export_skins=True, export_yup=True)
print('BUILD_OK', json.dumps({'bones': len(arm_data.bones), 'clips': CLIPS}))

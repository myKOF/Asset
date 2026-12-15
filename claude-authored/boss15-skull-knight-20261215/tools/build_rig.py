"""BOSS15 rig: strip the staff, split the shield off, new skeleton + coat-skirt chains, region-restricted skin
weights, greatsword on a Weapon bone. Saves OUT/boss15_rig.blend for build_anim.py.

blender -b --factory-startup --python-exit-code 1 -P build_rig.py -- SOURCE.glb SWORD.glb OUT_DIR
"""
import bpy, bmesh, sys, os, math, json
from pathlib import Path
import numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rigdef as R
import labels as LB

SRC, SWORD, OUT = sys.argv[sys.argv.index('--') + 1:][:3]
OUT = Path(OUT); OUT.mkdir(parents=True, exist_ok=True)
STAGE = os.environ.get('BOSS15_STAGE', '')

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
bpy.ops.import_scene.gltf(filepath=SRC)
for o in list(sc.objects):
    if o.type != 'MESH' or o.name.startswith('Icosphere'):
        if o.type == 'ARMATURE' or o.name.startswith('Icosphere'):
            bpy.data.objects.remove(o, do_unlink=True)
body = [o for o in sc.objects if o.type == 'MESH'][0]
body.name = body.data.name = 'BOSS15_Body'
body.parent = None
body.modifiers.clear()
body.vertex_groups.clear()
for a in list(bpy.data.actions):
    bpy.data.actions.remove(a)
me = body.data
SOURCE_ME = me.copy()          # closed source shell (staff, shield and coat included) for the heat proxy

# ---------------------------------------------------------------- labels
co = np.array([v.co[:] for v in me.vertices])
tris = np.array([p.vertices[:] for p in me.polygons])
assert tris.shape[1] == 3, 'source mesh is expected to be triangulated'
lab = LB.compute(co, tris)
print('LABELS', {k: int(v) for k, v in zip(['body', 'staff', 'shield', 'cloth', 'cape_up', 'leg'], np.bincount(lab, minlength=6))})

bm = bmesh.new(); bm.from_mesh(me)
L = bm.verts.layers.int.new('lab')
for v in bm.verts:
    v[L] = int(lab[v.index])
bm.faces.ensure_lookup_table()


def face_label(f):
    ls = [v[L] for v in f.verts]
    return max(set(ls), key=ls.count)


def adopt(verts, bad):
    """Give each vertex the most common label among its neighbours that is not in `bad` (repeat for chains)."""
    todo = list(verts)
    for _ in range(6):
        left = []
        for v in todo:
            ls = [w[L] for e in v.link_edges for w in e.verts if w is not v and w[L] not in bad]
            if ls:
                v[L] = max(set(ls), key=ls.count)
            else:
                left.append(v)
        todo = left
    for v in todo:
        v[L] = LB.BODY


# ---- delete the staff (faces with two or more staff corners), then close the openings it leaves in the fist
def pkey(v):
    return tuple(round(c, 5) for c in v.co)


def open_edges():
    """Edges with one face on the position-welded topology (every UV seam is open on the split mesh)."""
    cnt = {}
    for f in bm.faces:
        for e in f.edges:
            k = tuple(sorted((pkey(e.verts[0]), pkey(e.verts[1]))))
            cnt[k] = cnt.get(k, 0) + 1
    return {k for k, c in cnt.items() if c == 1}


staff_faces = [f for f in bm.faces if sum(v[L] == LB.STAFF for v in f.verts) >= 2]
before_open = open_edges()
bmesh.ops.delete(bm, geom=staff_faces, context='FACES')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
# corners of kept faces that touched the staff take the label of the surface they belong to
adopt([v for v in bm.verts if v[L] == LB.STAFF], {LB.STAFF})
new_open = open_edges() - before_open
adjk = {}
for ka, kb in new_open:
    adjk.setdefault(ka, set()).add(kb); adjk.setdefault(kb, set()).add(ka)
seen, loops = set(), []
for ka in adjk:
    if ka in seen:
        continue
    stack, comp = [ka], []
    while stack:
        q = stack.pop()
        if q in seen:
            continue
        seen.add(q); comp.append(q)
        stack += [r for r in adjk[q] if r not in seen]
    loops.append(comp)
filled = 0
FIST_C = Vector((-0.44, -0.37, 0.99))
for comp in loops:
    c = Vector(np.mean(np.array(comp), 0))
    if len(comp) <= 40:
        ks = set(comp)
        vs = [v for v in bm.verts if pkey(v) in ks]
        bmesh.ops.remove_doubles(bm, verts=vs, dist=1e-5)
        edges = [e for e in bm.edges if e.is_boundary and pkey(e.verts[0]) in ks and pkey(e.verts[1]) in ks]
        res = bmesh.ops.holes_fill(bm, edges=edges, sides=80)
        if res['faces']:
            bmesh.ops.triangulate(bm, faces=res['faces'])
        filled += len(res['faces'])
print('STAFF removed faces', len(staff_faces), 'new openings', [(len(c), [round(v, 2) for v in np.mean(np.array(c), 0)]) for c in loops],
      'fist fill faces', filled)

# loose pieces of the staff head: its inner red blades are separate little shells floating beside the right
# pauldron, outside the labeller's staff-head box
_ax_c, _ax_d = Vector(R.STAFF_C), Vector(R.STAFF_D).normalized()
_pk = {}
_comp = {}
for v in bm.verts:
    _pk.setdefault(pkey(v), []).append(v)
_seen = set()
_shells = []
for v0 in bm.verts:
    if v0 in _seen:
        continue
    stack, comp = [v0], []
    while stack:
        v = stack.pop()
        if v in _seen:
            continue
        _seen.add(v); comp.append(v)
        stack += [e.other_vert(v) for e in v.link_edges if e.other_vert(v) not in _seen]
        stack += [w for w in _pk[pkey(v)] if w not in _seen]
    _shells.append(comp)
_drop = []
for comp in _shells:
    if len(comp) > 60:
        continue
    c = sum((v.co for v in comp), Vector()) / len(comp)
    r = (c - _ax_c) - (c - _ax_c).dot(_ax_d) * _ax_d
    if c.z > 1.2 and r.length < 0.22:
        _drop += comp
bmesh.ops.delete(bm, geom=_drop, context='VERTS')
print('STAFF loose pieces removed', len(_drop), 'verts')

# ---- split the shield off: its faces get their own vertices (and corners) so it can stay rigid
_sv = [v.co.copy() for v in bm.verts if v[L] == LB.SHIELD]
_skd = KDTree(len(_sv))
for i, p_ in enumerate(_sv):
    _skd.insert(p_, i)
_skd.balance()
# faces lying on the shield (rim and strap bits whose corners were labelled body) go with the shield
shield_faces = [f for f in bm.faces if face_label(f) == LB.SHIELD
                or all(_skd.find(v.co)[2] < 0.025 for v in f.verts)]
print('SHIELD extra faces', sum(1 for f in shield_faces if face_label(f) != LB.SHIELD))
out = bmesh.ops.split(bm, geom=shield_faces, use_only_faces=True)
for f in [g for g in out['geom'] if isinstance(g, bmesh.types.BMFace)]:
    for v in f.verts:
        v[L] = LB.SHIELD
adopt([v for v in bm.verts if v[L] == LB.SHIELD and not any(face_label(f) == LB.SHIELD for f in v.link_faces)],
      {LB.SHIELD})
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
print('SHIELD faces', len(shield_faces))
bm.to_mesh(me); bm.free()
me.update()
co = np.array([v.co[:] for v in me.vertices])
lab = np.array([a.value for a in me.attributes['lab'].data])
N = len(co)

# ---------------------------------------------------------------- skeleton
arm_data = bpy.data.armatures.new('BOSS15_Armature')
rig = bpy.data.objects.new('BOSS15_Armature', arm_data)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
BONES = list(R.BODY)
for n, par, h, t in BONES:
    eb = arm_data.edit_bones.new(n)
    eb.head, eb.tail = Vector(h), Vector(t)
    d = Vector(t) - Vector(h)
    eb.align_roll(Vector((0, 0, 1)) if abs(d.z) < 0.5 * d.length else Vector((0, -1, 0)))
for n, par, h, t in BONES:
    if par:
        eb = arm_data.edit_bones[n]
        eb.parent = arm_data.edit_bones[par]
        eb.use_connect = (eb.head - arm_data.edit_bones[par].tail).length < 1e-6

# skirt chains: joints placed on the cloth at each angle and height
cloth = lab == LB.CLOTH
cang = np.degrees(np.arctan2(co[:, 0] - R.SKIRT_C[0], -(co[:, 1] - R.SKIRT_C[1])))
crad = np.hypot(co[:, 0] - R.SKIRT_C[0], co[:, 1] - R.SKIRT_C[1])


def adiff(a, b):
    return (a - b + 180) % 360 - 180


CHAIN_JOINTS = {}
for a in R.SKIRT_ANGLES:
    pts = []
    for zj in R.SKIRT_Z:
        m = cloth & (np.abs(adiff(cang, a)) < 22) & (np.abs(co[:, 2] - zj) < 0.07)
        if m.sum() < 3:
            m = cloth & (np.abs(adiff(cang, a)) < 40) & (np.abs(co[:, 2] - zj) < 0.12)
        r = float(np.median(crad[m])) if m.sum() else 0.3
        pts.append(Vector((R.SKIRT_C[0] + r * math.sin(math.radians(a)), R.SKIRT_C[1] - r * math.cos(math.radians(a)), zj)))
    CHAIN_JOINTS[a] = pts
    for j in range(3):
        eb = arm_data.edit_bones.new(R.chain_name(a, j))
        eb.head, eb.tail = pts[j], pts[j + 1]
        eb.align_roll(Vector((math.sin(math.radians(a)), -math.cos(math.radians(a)), 0)))
        eb.parent = arm_data.edit_bones['Hips'] if j == 0 else arm_data.edit_bones[R.chain_name(a, j - 1)]
        eb.use_connect = j > 0
print('CHAIN radii', {a: [round(((p - Vector((R.SKIRT_C[0], R.SKIRT_C[1], p.z))).length), 3) for p in pts] for a, pts in CHAIN_JOINTS.items()})

# weapon socket: grip centre on the old staff axis, sword +Z (toward the tip) = up the old staff. The fist held
# the staff thumb-up, so a blade pointing down would be an ice-pick grip; up is the normal hammer grip that the
# slashes need
sd = Vector(R.STAFF_D).normalized()
grip = Vector(R.STAFF_C) + sd * ((R.GRIP_Z - R.STAFF_C[2]) / sd.z)
wb = arm_data.edit_bones.new('Weapon')
blade_dir = sd                             # hammer grip: the blade rises on the thumb side of the fist
wb.head, wb.tail = grip, grip + blade_dir * 0.3
wb.align_roll(Vector((1, 0, 0)))           # bone Z ~ world X: flats face sideways, edges front/back (in line with the forearm)
wb.parent = arm_data.edit_bones['RightHand']
bpy.ops.object.mode_set(mode='OBJECT')
REST = {b.name: b.matrix_local.copy() for b in arm_data.bones}
DEFORM = [n for n, *_ in BONES] + [R.chain_name(a, j) for a in R.SKIRT_ANGLES for j in range(3)]

# ---------------------------------------------------------------- heat weights on a watertight proxy of body + legs
for b in arm_data.bones:
    b.use_deform = b.name in [n for n, *_ in BONES]


def make_proxy(voxel):
    px = bpy.data.objects.new('WeightProxy', SOURCE_ME.copy())
    sc.collection.objects.link(px)
    rm = px.modifiers.new('remesh', 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = voxel
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = px; px.select_set(True)
    bpy.ops.object.modifier_apply(modifier='remesh')
    # keep only the largest shell (loose bits of armour would not get heat)
    pbm = bmesh.new(); pbm.from_mesh(px.data)
    pbm.verts.ensure_lookup_table()
    comp = {}
    seen = set()
    for v in pbm.verts:
        if v in seen:
            continue
        stack, cc = [v], []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x); cc.append(x)
            stack += [e.other_vert(x) for e in x.link_edges if e.other_vert(x) not in seen]
        comp[len(comp)] = cc
    big = max(comp.values(), key=len)
    bigs = set(big)
    bmesh.ops.delete(pbm, geom=[v for v in pbm.verts if v not in bigs], context='VERTS')
    pbm.to_mesh(px.data); pbm.free()
    px.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    used = {g.group for v in px.data.vertices for g in v.groups if g.weight > 0.01}
    empty = [g.name for g in px.vertex_groups if g.index not in used]
    print('PROXY voxel', voxel, 'verts', len(px.data.vertices), 'shells', len(comp), 'empty', empty)
    return px, empty


for voxel in (0.012, 0.0125, 0.0115, 0.013, 0.011, 0.014):
    proxy, empty = make_proxy(voxel)
    if not empty:
        break
    bpy.data.objects.remove(proxy, do_unlink=True)
else:
    raise SystemExit('bone heat weighting failed for every voxel size')

for n in DEFORM:
    body.vertex_groups.new(name=n)
dt = body.modifiers.new('xfer', 'DATA_TRANSFER')
dt.object = proxy
dt.use_vert_data = True
dt.data_types_verts = {'VGROUP_WEIGHTS'}
dt.vert_mapping = 'POLYINTERP_NEAREST'
dt.layers_vgroup_select_src = 'ALL'
dt.layers_vgroup_select_dst = 'NAME'
bpy.ops.object.select_all(action='DESELECT')
bpy.context.view_layer.objects.active = body; body.select_set(True)
bpy.ops.object.modifier_apply(modifier='xfer')
bpy.data.objects.remove(proxy, do_unlink=True)
GI = {g.name: g.index for g in body.vertex_groups}
NB = len(DEFORM)
H = np.zeros((N, NB))
for v in me.vertices:
    for g in v.groups:
        H[v.index, g.group] = g.weight


# ---------------------------------------------------------------- region rules
def seg_dist(p, a, b):
    ab = b - a
    t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(p - (a + np.outer(t, ab)), axis=1)


SEG = {n: (np.array(h), np.array(t)) for n, _, h, t in BONES}
DIST = {n: seg_dist(co, *SEG[n]) for n in SEG}
LIMIT = {'Hips': 0.40, 'Spine': 0.45, 'Spine1': 0.45, 'Spine2': 0.45, 'Neck': 0.25, 'Head': 0.40,
         'Shoulder': 0.30, 'Arm': 0.17, 'ForeArm': 0.15, 'Hand': 0.13, 'UpLeg': 0.22, 'Leg': 0.17, 'Foot': 0.15,
         'ToeBase': 0.12}


def limit_of(n):
    for k in ('Shoulder', 'ForeArm', 'Arm', 'Hand', 'UpLeg', 'Leg', 'Foot', 'ToeBase'):
        if n.endswith(k) and n not in ('Hips',):
            return LIMIT[k]
    return LIMIT[n]


x, y, z = co[:, 0], co[:, 1], co[:, 2]
Wt = np.zeros((N, NB))
LEGB = {s: [s + k for k in ('UpLeg', 'Leg', 'Foot', 'ToeBase')] for s in ('Left', 'Right')}
ARMB = {s: [s + k for k in ('Shoulder', 'Arm', 'ForeArm', 'Hand')] for s in ('Left', 'Right')}
ldist = {s: np.min([DIST[n] for n in LEGB[s]], 0) for s in LEGB}
near_side = np.where(ldist['Left'] < ldist['Right'], 'Left', 'Right')

# body: heat weights, minus implausible bones
allow = np.ones((N, NB), bool)
for n in SEG:
    allow[:, GI[n]] &= DIST[n] < limit_of(n)
for n in ('Neck', 'Head'):                                  # the pauldron horns rise beside the helmet
    allow[:, GI[n]] &= np.abs(x - R.CX) < 0.22
for s, sx in (('Left', 1), ('Right', -1)):
    for n in ARMB[s][1:]:
        allow[:, GI[n]] &= (x - R.CX) * sx > 0.06          # an arm never pulls the other half of the body
    for n in LEGB[s]:
        allow[:, GI[n]] &= (z < 0.98) & ((x - R.CX) * sx > -0.06)
    for n in ARMB[s]:
        allow[:, GI[n]] &= z > 0.74                         # hands never pull the legs or the coat
body_m = lab == LB.BODY
Wt[body_m] = (H * allow)[body_m]
# legs: only their own leg chain and the hips
leg_m = lab == LB.LEG
for s in ('Left', 'Right'):
    m = leg_m & (near_side == s)
    cols = [GI['Hips']] + [GI[n] for n in LEGB[s]]
    Wt[np.ix_(m, cols)] = H[np.ix_(m, cols)]
# upper cape: spine chain by height only
cape_m = lab == LB.CAPE_UP
for n, zs in (('Hips', 0.95), ('Spine', 1.06), ('Spine1', 1.17), ('Spine2', 1.29)):
    pass
zk = np.array([0.93, 1.06, 1.17, 1.29])
for i, n in enumerate(('Hips', 'Spine', 'Spine1', 'Spine2')):
    w = np.interp(z, zk, np.eye(4)[i])
    Wt[cape_m, GI[n]] = w[cape_m]
# shield: rigid on the left hand
sh_m = lab == LB.SHIELD
Wt[sh_m] = 0; Wt[sh_m, GI['LeftHand']] = 1.0
# cloth: skirt chains (angle x height), blended into the thigh near the belt where the coat lies on the leg
cl_m = lab == LB.CLOTH
ang = np.array(R.SKIRT_ANGLES, float)
order = np.argsort(ang)
sa = ang[order]
phi = np.degrees(np.arctan2(x - R.SKIRT_C[0], -(y - R.SKIRT_C[1])))
CEN = [(R.SKIRT_Z[j] + R.SKIRT_Z[j + 1]) / 2 for j in range(3)]
for i in np.where(cl_m)[0]:
    p = phi[i]
    k = np.searchsorted(sa, p)
    a0, a1 = sa[(k - 1) % len(sa)], sa[k % len(sa)]
    span = (a1 - a0) % 360 or 360
    t = ((p - a0) % 360) / span
    hz = np.interp(z[i], [CEN[2], CEN[1], CEN[0], R.CLOTH_TOP], [0, 1, 2, 3])   # 0..2 chain segment, 3 = hips
    seg_w = {}
    f = hz - math.floor(hz)
    j0 = int(math.floor(hz))
    for j, w in ((j0, 1 - f), (j0 + 1, f)):
        if w > 0 and j <= 3:
            seg_w[j] = seg_w.get(j, 0) + w
    for aa, wa in ((a0, 1 - t), (a1, t)):
        for j, w in seg_w.items():
            if wa * w <= 0:
                continue
            if j == 3:
                Wt[i, GI['Hips']] += wa * w
            else:
                Wt[i, GI[R.chain_name(int(aa), 2 - j)]] += wa * w
# near the belt the coat lies on the thighs: blend toward the heat weights (hips/thigh) there
lam = np.clip(1 - (np.minimum(ldist['Left'], ldist['Right']) - 0.12) / 0.07, 0, 1) * np.clip((z - 0.70) / 0.12, 0, 1)
hip_leg = [GI['Hips'], GI['LeftUpLeg'], GI['RightUpLeg']]
Hl = np.zeros_like(H); Hl[:, hip_leg] = H[:, hip_leg]
s_ = Hl.sum(1, keepdims=True)
Hl = np.where(s_ > 1e-6, Hl / np.maximum(s_, 1e-9), 0)
m = cl_m & (lam > 0) & (s_[:, 0] > 1e-6)
Wt[m] = (1 - lam[m, None]) * Wt[m] + lam[m, None] * Hl[m]
# rigid fist: the right hand holds the sword
fist_c = np.array([-0.46, -0.355, 1.0])
fd = np.linalg.norm(co - fist_c, axis=1)
k = np.clip((0.105 - fd) / 0.03, 0, 1)[:, None] * body_m[:, None]
fist = np.zeros(NB); fist[GI['RightHand']] = 1
Wt = (1 - k) * Wt + k * fist

# fill vertices left without weights from the nearest weighted vertex of the same label
tot = Wt.sum(1)
for lb in np.unique(lab):
    miss = np.where((lab == lb) & (tot < 1e-6))[0]
    good = np.where((lab == lb) & (tot >= 1e-6))[0]
    if len(miss) == 0 or len(good) == 0:
        continue
    kd = KDTree(len(good))
    for j, gi in enumerate(good):
        kd.insert(co[gi], j)
    kd.balance()
    for i in miss:
        _, j, _ = kd.find(co[i])
        Wt[i] = Wt[good[j]]
print('UNWEIGHTED before fill', int((tot < 1e-6).sum()), 'after', int((Wt.sum(1) < 1e-6).sum()))
Wt /= np.maximum(Wt.sum(1, keepdims=True), 1e-9)

# allowed bones per vertex: smoothing must never carry a bone into a region that may not use it
ALLOW = np.zeros((N, NB), bool)
ALLOW[body_m] = allow[body_m]
for s_ in ('Left', 'Right'):
    m_ = leg_m & (near_side == s_)
    ALLOW[np.ix_(m_, [GI['Hips']] + [GI[n] for n in LEGB[s_]])] = True
CHAINS = [GI[R.chain_name(a_, j)] for a_ in R.SKIRT_ANGLES for j in range(3)]
ALLOW[np.ix_(cl_m, CHAINS + hip_leg)] = True
ALLOW[np.ix_(cape_m, [GI[n] for n in ('Hips', 'Spine', 'Spine1', 'Spine2')])] = True
ALLOW[sh_m, GI['LeftHand']] = True
ALLOW |= Wt > 0          # whatever the region rules themselves assigned stays allowed


def renorm(Wm, fallback):
    s_ = Wm.sum(1, keepdims=True)
    return np.where(s_ > 1e-6, Wm / np.maximum(s_, 1e-9), fallback)


# spatial smoothing (by distance: seam duplicates share a position, so they stay identical); the shield is
# rigid and is not smoothed; contributions from other regions are masked to this vertex's allowed bones
kd = KDTree(N)
for i in range(N):
    kd.insert(co[i], i)
kd.balance()
RAD = 0.035
for _ in range(2):
    new = Wt.copy()
    for i in range(N):
        if lab[i] == LB.SHIELD:
            continue
        acc = np.zeros(NB); tw = 0.0
        for _, j, d in kd.find_range(co[i], RAD):
            if lab[j] == LB.SHIELD:
                continue
            kk = (1 - d / RAD) * (1.0 if lab[j] == lab[i] else 0.35)
            acc += Wt[j] * kk; tw += kk
        new[i] = acc / tw
    Wt = renorm(new * ALLOW, Wt)


def limit4(Wm):
    Wm = Wm.copy()
    idx = np.argsort(-Wm, 1)[:, 4:]
    np.put_along_axis(Wm, idx, 0, 1)
    Wm[Wm < 0.004] = 0
    return Wm / np.maximum(Wm.sum(1, keepdims=True), 1e-9)


Wt = limit4(Wt)

# ---------------------------------------------------------------- cut the welds between independently moving parts
# The sculpt is one welded shell: the coat hem is fused to both feet, the left hand to the coat at the hip, etc.
# Every vertex gets a part (coat / left leg / right leg / left arm / right arm / core); faces take the majority
# part; edges between faces of parts that move independently are split, so the parts separate instead of
# stretching into long sheets. The coat stays joined to the legs only at the belt.
ARM_SET = {s_: [GI[s_ + k] for k in ('Arm', 'ForeArm', 'Hand')] for s_ in ('Left', 'Right')}
part = np.full(N, 'core', dtype=object)
part[cl_m] = 'cloth'
part[leg_m & (near_side == 'Left')] = 'legL'
part[leg_m & (near_side == 'Right')] = 'legR'
# arm vs trunk by distance to the arm axis (the arms hang against the torso and are welded to it from the
# armpit down to the elbow); around the shoulder joint the heat weights decide
SHOULDER = {'armL': Vector(R.BODY[7][2]), 'armR': Vector(R.BODY[11][2])}
ARMD = {}
for s_, tag in (('Left', 'armL'), ('Right', 'armR')):
    d_ = np.min([DIST[s_ + 'Arm'] / 0.10, DIST[s_ + 'ForeArm'] / 0.085, DIST[s_ + 'Hand'] / 0.10], 0)
    ARMD[tag] = d_
    near_sh = np.linalg.norm(co - np.array(SHOULDER[tag]), axis=1) < 0.13
    part[body_m & ~near_sh & (d_ < 1.0)] = tag
    part[body_m & near_sh & (Wt[:, ARM_SET[s_]].sum(1) > 0.5)] = tag
part[sh_m] = 'armL'
part[body_m & (fd < 0.13)] = 'armR'          # the sword fist is all hand (it is rigid on RightHand)


HIPC = Vector((R.SKIRT_C[0], R.SKIRT_C[1], 0))


def incompatible(p, q, c):
    zc = c.z
    if {p, q} == {'cloth', 'core'}:            # the coat joins the trunk only along the belt
        return zc < 0.85 or (Vector((c.x, c.y, 0)) - HIPC).length > 0.33
    if p == q:
        return False
    pq = {p, q}
    if 'cloth' in pq and (pq & {'legL', 'legR'}):
        return zc < 0.72                       # the coat hangs from the belt: free below the thighs
    if pq == {'legL', 'legR'}:
        return True
    if pq & {'armL', 'armR'}:
        other = (pq - {'armL', 'armR'}) or pq
        if pq == {'armL', 'armR'}:
            return True
        if other <= {'core'}:                  # an arm stays joined to the trunk only around the shoulder
            arm = (pq & {'armL', 'armR'}).pop()
            return (c - SHOULDER[arm]).length > 0.13
        return True                            # arms never stick to the coat or the legs
    return False


# separate shells of the sculpt (spikes, rivets, finger plates...), found before the cut: UV seams are welded by
# position. Small ones are rigid pieces of armour and later follow the surface they sit on as one block.
_par = list(range(N))


def _find(a):
    while _par[a] != a:
        _par[a] = _par[_par[a]]; a = _par[a]
    return a


for e in me.edges:
    ra, rb = _find(e.vertices[0]), _find(e.vertices[1])
    if ra != rb:
        _par[ra] = rb
_pos = {}
for i in range(N):
    k = tuple(np.round(co[i], 5))
    if k in _pos:
        ra, rb = _find(i), _find(_pos[k])
        if ra != rb:
            _par[ra] = rb
    else:
        _pos[k] = i
SHELL = np.array([_find(i) for i in range(N)])

bm = bmesh.new(); bm.from_mesh(me)
OL = bm.verts.layers.int.new('orig')
for v in bm.verts:
    v[OL] = v.index
fpart = {}
for f in bm.faces:
    ps = [part[v.index] for v in f.verts]
    fpart[f] = max(set(ps), key=ps.count)
cut, pairs = [], {}
nonman = 0
for e in bm.edges:
    lf = list(e.link_faces)
    if len(lf) < 2:
        continue
    nonman += len(lf) > 2
    mid = (e.verts[0].co + e.verts[1].co) / 2
    bad = [(fpart[a], fpart[b]) for ia, a in enumerate(lf) for b in lf[ia + 1:] if incompatible(fpart[a], fpart[b], mid)]
    if bad:
        cut.append(e)
        k = '-'.join(sorted(bad[0]))
        pairs[k] = pairs.get(k, 0) + 1
print('non-manifold edges', nonman)
bmesh.ops.split_edges(bm, edges=cut)
# bow-tie vertices: faces of incompatible parts that meet only at a vertex (no shared edge to cut) - detach the
# corners of the minority parts; corners of the same part are welded back together afterwards
sep = 0
for v in list(bm.verts):
    fs = list(v.link_faces)
    ps = [fpart[f] for f in fs]
    if len(set(ps)) < 2:
        continue
    major = max(set(ps), key=ps.count)
    groups = {}
    for f in fs:
        if fpart[f] != major and incompatible(major, fpart[f], v.co):
            groups.setdefault(fpart[f], []).append(f)
    for pp, gf in groups.items():
        made = []
        for f in gf:
            if v not in f.verts:
                continue
            nv = bmesh.utils.face_vert_separate(f, v)
            if nv is not v:
                nv[OL] = v[OL]; made.append(nv)
        if len(made) > 1:
            bmesh.ops.pointmerge(bm, verts=made, merge_co=v.co)
        sep += len(gf)
print('BOWTIE corners detached', sep)
bm.verts.index_update()
orig = np.array([v[OL] for v in bm.verts])
vpart = []
for v in bm.verts:
    ps = [fpart.get(f, part[v[OL]]) for f in v.link_faces] or [part[v[OL]]]
    vpart.append(max(set(ps), key=ps.count))
bridges = [e for e in bm.edges if incompatible(vpart[e.verts[0].index], vpart[e.verts[1].index], (e.verts[0].co + e.verts[1].co) / 2)]
print('BRIDGE edges left', len(bridges), [([round(c, 2) for c in (e.verts[0].co + e.verts[1].co) / 2],
      vpart[e.verts[0].index], vpart[e.verts[1].index], len(e.link_faces)) for e in bridges[:12]])
bm.to_mesh(me); bm.free()
me.update()
print('WELDS cut', len(cut), pairs, 'verts', N, '->', len(me.vertices))
co = co[orig]; lab = lab[orig]; Wt = Wt[orig]; ALLOW = ALLOW[orig]
N = len(co)
# a vertex now only belongs to one part: keep only that part's bones
PART_BONES = {
    'cloth': CHAINS + hip_leg,
    'legL': [GI['Hips']] + [GI[n] for n in LEGB['Left']],
    'legR': [GI['Hips']] + [GI[n] for n in LEGB['Right']],
    'armL': [GI[n] for n in ('Spine2', 'LeftShoulder', 'LeftArm', 'LeftForeArm', 'LeftHand')],
    'armR': [GI[n] for n in ('Spine2', 'RightShoulder', 'RightArm', 'RightForeArm', 'RightHand')],
}
fixed = 0
valid = np.ones(N, bool)
ARM_ALL = [GI[s_ + k] for s_ in ('Left', 'Right') for k in ('Arm', 'ForeArm', 'Hand')]
sh_d = np.min([np.linalg.norm(co - np.array(v_), axis=1) for v_ in SHOULDER.values()], 0)
for i, p in enumerate(vpart):
    if p == 'core':
        if sh_d[i] < 0.16 or Wt[i, ARM_ALL].sum() < 1e-6:
            continue
        m_ = np.ones(NB, bool); m_[ARM_ALL] = False      # the trunk does not follow the arms
    else:
        m_ = np.zeros(NB, bool); m_[PART_BONES[p]] = True
        if p == 'cloth' and co[i, 2] < 0.70:            # below the belt the coat hangs from its chains only
            m_[[GI['LeftUpLeg'], GI['RightUpLeg']]] = False
    w = Wt[i] * m_
    if w.sum() < 1e-6:
        valid[i] = False
        continue
    Wt[i] = w / w.sum()
vpart = np.array(vpart, dtype=object)
for p in set(vpart[~valid]):
    good = np.where(valid & (vpart == p))[0]
    kd = KDTree(len(good))
    for j, gi in enumerate(good):
        kd.insert(co[gi], j)
    kd.balance()
    for i in np.where(~valid & (vpart == p))[0]:
        _, j, _ = kd.find(co[i])
        Wt[i] = Wt[good[j]]
        fixed += 1
print('PART reweighted fallback', fixed)
# small separate shells move as one block with the nearest vertex of the rest of the body
shell = SHELL[orig]
ids, cnt = np.unique(shell, return_counts=True)
rigid_n = 0
for sid, c_ in zip(ids, cnt):
    m_ = shell == sid
    ext = np.linalg.norm(co[m_].max(0) - co[m_].min(0))
    if c_ > 250 or ext > 0.30 or (lab[m_] == LB.SHIELD).any():
        continue
    others = np.where(~m_ & (lab != LB.SHIELD))[0]
    kd = KDTree(len(others))
    for j, gi in enumerate(others):
        kd.insert(co[gi], j)
    kd.balance()
    best = min((kd.find(co[i]) for i in np.where(m_)[0]), key=lambda r: r[2])
    Wt[m_] = Wt[others[best[1]]]
    rigid_n += 1
print('SMALL SHELLS made rigid', rigid_n, 'of', len(ids))
# UV-seam twins (same position) must move together unless they sit on parts that were cut apart on purpose
Wt = limit4(Wt)
twins = {}
for i in range(N):
    twins.setdefault(tuple(np.round(co[i], 5)), []).append(i)
unified = 0
for k_, g_ in twins.items():
    if len(g_) < 2:
        continue
    pos = Vector(k_)
    groups_ = []
    for i in g_:
        if lab[i] == LB.SHIELD:
            continue
        for grp in groups_:
            if not incompatible(vpart[grp[0]], vpart[i], pos):
                grp.append(i); break
        else:
            groups_.append([i])
    for grp in groups_:
        if len(grp) > 1 and np.abs(Wt[grp] - Wt[grp[0]]).sum() > 1e-4:
            Wt[grp] = Wt[grp].mean(0)
            unified += 1
print('SEAM twins unified', unified)
PART_IDS = {'core': 0, 'cloth': 1, 'legL': 2, 'legR': 3, 'armL': 4, 'armR': 5}
for an, vals in (('shell', shell), ('part', [PART_IDS[p_] for p_ in vpart])):   # debugging aids
    at = me.attributes.new(an, 'INT', 'POINT')
    for i, v in enumerate(vals):
        at.data[i].value = int(v)
lab_attr = me.attributes.get('lab')
for i, v in enumerate(lab):
    lab_attr.data[i].value = int(v)
for g in body.vertex_groups:
    body.vertex_groups.remove(g)
for n in DEFORM:
    body.vertex_groups.new(name=n)
for j, n in enumerate(DEFORM):
    vg = body.vertex_groups[n]
    nz = np.where(Wt[:, j] > 0)[0]
    for i in nz:
        vg.add([int(i)], float(Wt[i, j]), 'REPLACE')
for b in arm_data.bones:
    b.use_deform = b.name in DEFORM
body.parent = rig
body.matrix_parent_inverse.identity()
mod = body.modifiers.new('Armature', 'ARMATURE'); mod.object = rig
np.save(OUT / 'labels.npy', lab)

# shield must be exactly rigid
shw = Wt[lab == LB.SHIELD]
print('SHIELD rigid check: max influences', int((shw > 0).sum(1).max()), 'LeftHand min', round(float(shw[:, DEFORM.index('LeftHand')].min()), 4))

# ---------------------------------------------------------------- the greatsword, rigid on the Weapon bone
before = set(sc.objects)
bpy.ops.import_scene.gltf(filepath=SWORD)
sword = [o for o in sc.objects if o not in before and o.type == 'MESH'][0]
sword.name = 'BOSS15_Sword'
for o in [o for o in sc.objects if o not in before and o is not sword]:
    bpy.data.objects.remove(o, do_unlink=True)
sword.parent = None
SWORD_TO_BONE = Matrix.Rotation(math.radians(-90), 4, 'X')   # sword +Z (tip) -> bone +Y, sword +Y (flat) -> bone +Z
sword.rotation_mode = 'QUATERNION'
sword.parent = rig; sword.parent_type = 'BONE'; sword.parent_bone = 'Weapon'
bpy.context.view_layer.update()
sword.matrix_world = arm_data.bones['Weapon'].matrix_local @ SWORD_TO_BONE
bpy.context.view_layer.update()
tip = sword.matrix_world @ Vector((0, 0, 1.13))
print('SWORD tip at rest', [round(c, 3) for c in tip], 'flat normal', [round(c, 2) for c in sword.matrix_world.to_3x3() @ Vector((0, 1, 0))])
rig['sword_to_bone'] = [list(r) for r in SWORD_TO_BONE]
rig['chain_joints'] = json.dumps({str(a): [list(p) for p in pts] for a, pts in CHAIN_JOINTS.items()})

bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'boss15_rig.blend'))
print('RIG_OK', json.dumps({'verts': N, 'bones': len(arm_data.bones), 'deform': len(DEFORM)}))

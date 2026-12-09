"""BOSS11: humanoid rig + skin weights + in-place realistic sprint cycle, then GLB export.

blender -b --factory-startup -P build.py -- SOURCE.glb OUT_DIR
"""
import bpy, sys, os, math, json
from pathlib import Path
from mathutils import Vector, Matrix, Quaternion

SRC, OUT, AXE = sys.argv[sys.argv.index('--') + 1:][:3]
OUT = Path(OUT)
OUT.mkdir(parents=True, exist_ok=True)
FPS = 30
T = 16            # frames per sprint cycle (two steps, ~3.75 steps/s)
STANCE = 0.30     # fraction of the cycle a foot is on the ground (short contact, long flight)
# The foot lands just in front of the hips (no braking) and pushes off far behind, so the whole body
# line from the stance foot to the head leans forward instead of only the trunk bending.
Y_LAND, Y_OFF = -0.08, 0.60   # flat-foot ankle y at contact / toe-off (in-place: slides backward)
# swing path of the ankle (u, y, height): toe-off -> heel kick to the butt -> knee drive (thigh ~horizontal)
# -> reach -> paw back to contact
SWING_PATH = [(0.26, 0.36, 0.62), (0.48, 0.06, 0.60), (0.66, -0.22, 0.50), (0.84, -0.27, 0.28)]
# swing foot pitch (+ = heel up / toes down): toe-off 50 -> kick 35 -> cocked toes up -> forefoot landing 8
SWING_PITCH = [(0.28, 36), (0.60, -6), (0.82, -12)]
LAND_PITCH, OFF_PITCH = 8, 50
SPEED = (Y_OFF - Y_LAND) / (STANCE * T)   # in-place ground speed, m per frame
D = math.radians

# ---------------------------------------------------------------- import
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
bpy.ops.import_scene.gltf(filepath=SRC)
body = [o for o in sc.objects if o.type == 'MESH'][0]
body.name = 'BOSS11_Body'
Z0 = -min((body.matrix_world @ v.co).z for v in body.data.vertices)
body.data.transform(Matrix.Translation((0, 0, Z0)))   # origin on the floor between the feet
FLOOR = 0.0

# ---------------------------------------------------------------- skeleton (armature space: +X = character left, -Y = forward, +Z = up)
CENTER = [
    ('Hips', None, (0, 0.01, -0.03), (0, 0.01, 0.10)),
    ('Spine', 'Hips', (0, 0.01, 0.10), (0, 0.02, 0.24)),
    ('Spine1', 'Spine', (0, 0.02, 0.24), (0, 0.02, 0.38)),
    ('Spine2', 'Spine1', (0, 0.02, 0.38), (0, 0.01, 0.52)),
    ('Neck', 'Spine2', (0, 0.01, 0.52), (0, -0.02, 0.62)),
    ('Head', 'Neck', (0, -0.02, 0.62), (0, -0.03, 0.82)),
]
SIDE = [  # defined for the left (+X) side, mirrored for the right
    ('Shoulder', 'Spine2', (0.05, 0.03, 0.47), (0.25, 0.05, 0.45)),
    ('Arm', 'Shoulder', (0.25, 0.05, 0.45), (0.50, 0.02, 0.26)),
    ('ForeArm', 'Arm', (0.50, 0.02, 0.26), (0.70, -0.04, 0.10)),
    ('Hand', 'ForeArm', (0.70, -0.04, 0.10), (0.765, -0.058, 0.045)),     # wrist -> knuckles
    ('Fingers', 'Hand', (0.765, -0.058, 0.045), (0.84, -0.08, -0.02)),   # knuckles -> claw tips
    ('UpLeg', 'Hips', (0.12, 0.0, -0.03), (0.17, -0.03, -0.47)),
    ('Leg', 'UpLeg', (0.17, -0.03, -0.47), (0.21, 0.04, -0.83)),
    ('Foot', 'Leg', (0.21, 0.04, -0.83), (0.22, -0.10, -0.93)),
    ('ToeBase', 'Foot', (0.22, -0.10, -0.93), (0.22, -0.22, -0.93)),
]
BONES = list(CENTER)
for side, sx in (('Left', 1), ('Right', -1)):
    for n, parent, h, t in SIDE:
        par = parent if parent in ('Spine2', 'Hips') else side + parent
        BONES.append((side + n, par, (h[0] * sx, h[1], h[2]), (t[0] * sx, t[1], t[2])))

arm_data = bpy.data.armatures.new('BOSS11_Armature')
rig = bpy.data.objects.new('BOSS11_Armature', arm_data)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
for n, par, h, t in BONES:
    eb = arm_data.edit_bones.new(n)
    eb.head, eb.tail = Vector(h) + Vector((0, 0, Z0)), Vector(t) + Vector((0, 0, Z0))
    eb.align_roll(Vector((0, 0, 1)) if abs(Vector(t).z - Vector(h).z) < 0.5 * (Vector(t) - Vector(h)).length else Vector((0, -1, 0)))
for n, par, h, t in BONES:
    if par:
        eb = arm_data.edit_bones[n]
        eb.parent = arm_data.edit_bones[par]
        eb.use_connect = (eb.head - arm_data.edit_bones[par].tail).length < 1e-6
bpy.ops.object.mode_set(mode='OBJECT')

# ---------------------------------------------------------------- skin weights via a watertight proxy
def make_proxy(voxel):
    bpy.ops.object.select_all(action='DESELECT')
    px = body.copy(); px.data = body.data.copy(); px.name = 'WeightProxy'
    sc.collection.objects.link(px)
    rm = px.modifiers.new('remesh', 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = voxel
    bpy.context.view_layer.objects.active = px; px.select_set(True)
    bpy.ops.object.modifier_apply(modifier='remesh')
    px.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    used = {g.group for v in px.data.vertices for g in v.groups if g.weight > 0.01}
    empty = [g.name for g in px.vertex_groups if g.index not in used]
    print('PROXY voxel', voxel, 'verts', len(px.data.vertices), 'empty', empty)
    return px, empty


for voxel in (0.014, 0.0135, 0.015, 0.0125, 0.016, 0.012):
    proxy, empty = make_proxy(voxel)
    if not empty:
        break
    bpy.data.objects.remove(proxy, do_unlink=True)
else:
    raise SystemExit('bone heat weighting failed for every voxel size')

bpy.ops.object.select_all(action='DESELECT')
for n, *_ in BONES:
    body.vertex_groups.new(name=n)
dt = body.modifiers.new('xfer', 'DATA_TRANSFER')
dt.object = proxy
dt.use_vert_data = True
dt.data_types_verts = {'VGROUP_WEIGHTS'}
dt.vert_mapping = 'POLYINTERP_NEAREST'
dt.layers_vgroup_select_src = 'ALL'
dt.layers_vgroup_select_dst = 'NAME'
bpy.context.view_layer.objects.active = body; body.select_set(True)
bpy.ops.object.modifier_apply(modifier='xfer')
bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
from mathutils.kdtree import KDTree
verts = body.data.vertices
loose = [v.index for v in verts if not any(g.weight > 0 for g in v.groups)]
kd = KDTree(len(verts) - len(loose))
for v in verts:
    if v.index not in loose:
        kd.insert(v.co, v.index)
kd.balance()
for i in loose:   # copy weights from the nearest weighted vertex
    _, j, _ = kd.find(verts[i].co)
    for g in verts[j].groups:
        body.vertex_groups[g.group].add([i], g.weight, 'REPLACE')
print('BODY unweighted verts fixed', len(loose),
      'remaining', sum(1 for v in verts if not any(g.weight > 0 for g in v.groups)))


vg = body.vertex_groups
HIPS = vg['Hips'].index


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + t * ab)).length


# 1) drop implausible influences: heat weighting sometimes hands an isolated armour spike to a far bone
#    (e.g. a knee spike fully on the hand), which tears into a long spike once that bone moves.
SEG = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm_data.bones}
gname = {g.index: g.name for g in vg}
W = []
fixed = 0
for v in verts:
    w = {g.group: g.weight for g in v.groups if g.weight > 0}
    keep = {k: x for k, x in w.items() if k == HIPS or seg_dist(v.co, *SEG[gname[k]]) < 0.35}
    if not keep:
        near = min(SEG, key=lambda n: seg_dist(v.co, *SEG[n]))
        keep = {vg[near].index: 1.0}
    if keep.keys() != w.keys():
        fixed += 1
    s = sum(keep.values())
    W.append({k: x / s for k, x in keep.items()})
print('FAR influences removed on verts', fixed)

# 2) spatial smoothing (by distance, not by edges): seam duplicates share a position, so they stay identical
kd = KDTree(len(verts))
for v in verts:
    kd.insert(v.co, v.index)
kd.balance()
R = 0.035
for _ in range(2):
    new = []
    for v in verts:
        acc = {}
        tot = 0.0
        for co, j, dist in kd.find_range(v.co, R):
            k = 1.0 - dist / R
            tot += k
            for g, x in W[j].items():
                acc[g] = acc.get(g, 0.0) + x * k
        new.append({g: x / tot for g, x in acc.items()})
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
bpy.data.objects.remove(proxy, do_unlink=True)
body.parent = rig
body.matrix_parent_inverse.identity()
mod = body.modifiers.new('Armature', 'ARMATURE'); mod.object = rig

# ---------------------------------------------------------------- weapon socket + axe
# Weapon bone under the left hand (the concept art holds the axe in the left hand). Bone Y = shaft
# (axe local +Z), bone X = blade spread (axe local +X). In the bind pose the axe hangs upright in the
# A-pose left hand like the art; animation keys the bone so the axe sits where both hands grip it.
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
hand = arm_data.edit_bones['LeftHand']
palm = hand.head + (hand.tail - hand.head).normalized() * 0.06
wb = arm_data.edit_bones.new('Weapon')
wb.head, wb.tail = palm, palm + Vector((0, 0, 0.25))
wb.align_roll(Vector((0, -1, 0)))
wb.parent = hand
bpy.ops.object.mode_set(mode='OBJECT')
AXE_TO_BONE = Matrix.Rotation(math.radians(90), 4, 'X')   # axe frame -> bone frame (axe Z -> bone Y)
before = set(sc.objects)
bpy.ops.import_scene.gltf(filepath=AXE)
axe = [o for o in sc.objects if o not in before and o.type == 'MESH'][0]
axe.name = 'BOSS11_Axe'
axe.rotation_mode = 'QUATERNION'
axe.parent = rig; axe.parent_type = 'BONE'; axe.parent_bone = 'Weapon'
bpy.context.view_layer.update()
axe.matrix_world = arm_data.bones['Weapon'].matrix_local @ AXE_TO_BONE.inverted()
SHAFT_LOW = 0.42    # lower (right) hand grip distance below the axe origin (upper grip) along the shaft

# ---------------------------------------------------------------- run cycle
pbs = rig.pose.bones
REST = {b.name: b.matrix_local.copy() for b in arm_data.bones}
for pb in pbs:
    pb.rotation_mode = 'QUATERNION'


def rx(a): return Quaternion((1, 0, 0), D(a))
def ry(a): return Quaternion((0, 1, 0), D(a))
def rz(a): return Quaternion((0, 0, 1), D(a))
def cyc(p, off=0.0, k=1): return math.cos(2 * math.pi * k * (p - off))
def smooth(u): return u * u * (3 - 2 * u)


def set_local(name, q_arm):
    """Rotate a bone about armature-space axes measured in its rest frame (FK-style)."""
    r = REST[name].to_quaternion()
    pbs[name].rotation_quaternion = r.inverted() @ q_arm @ r




ANKLE_TO_BALL = Vector((0.01, -0.14, -0.10))
ANKLE_TO_HEEL = Vector((0.0, 0.09, -0.12))


FOOT_X = 0.16   # sprinters place the feet close to the centre line


def stance_ankle(t, sx):
    """Forefoot landing: heel barely touches mid-stance, then rolls onto the ball for the push-off."""
    y = Y_LAND + (Y_OFF - Y_LAND) * t
    flat = Vector((FOOT_X * sx, y, -0.83 + Z0))
    if t < 0.3:
        pitch = LAND_PITCH * (1 - smooth(t / 0.3))
    elif t < 0.5:
        pitch = 0.0
    else:
        pitch = OFF_PITCH * ((t - 0.5) / 0.5) ** 1.6
    ball = flat + ANKLE_TO_BALL
    return ball + rx(pitch) @ (-ANKLE_TO_BALL), pitch


def hermite_path(knots, m_start, m_end, u):
    """Piecewise cubic through (u_i, value_i) with Catmull-Rom inner tangents and given end tangents."""
    us = [k[0] for k in knots]; vs = [k[1] for k in knots]
    ms = [m_start] + [(vs[i + 1] - vs[i - 1]) / (us[i + 1] - us[i - 1]) for i in range(1, len(knots) - 1)] + [m_end]
    i = max(j for j in range(len(knots) - 1) if us[j] <= u)
    h = us[i + 1] - us[i]; s = (u - us[i]) / h
    h00, h10, h01, h11 = 2*s**3 - 3*s**2 + 1, s**3 - 2*s**2 + s, -2*s**3 + 3*s**2, s**3 - s**2
    return h00 * vs[i] + h10 * h * ms[i] + h01 * vs[i + 1] + h11 * h * ms[i + 1]


def foot_state(p, sx):
    """Ankle position, foot pitch (+ = heel up) and toe pitch for cycle phase p (0 = this foot's contact)."""
    p %= 1.0
    if p < STANCE:
        a, pitch = stance_ankle(p / STANCE, sx)
        return a, pitch, 0.0          # toes stay flat on the ground while the heel rolls up
    u = (p - STANCE) / (1 - STANCE)
    a0, p0 = stance_ankle(1.0, sx)
    a1, p1 = stance_ankle(0.0, sx)
    slide = (Y_OFF - Y_LAND) / STANCE * (1 - STANCE)   # stance ground speed in swing-u units
    knots = [(0.0, Vector((a0.y, a0.z)))] + [(k, Vector((y, z))) for k, y, z in SWING_PATH] + [(1.0, Vector((a1.y, a1.z)))]
    yz = hermite_path(knots, Vector((0.5 * slide, 1.2)), Vector((0.5 * slide, -0.9)), u)
    pitch = hermite_path([(0.0, p0)] + SWING_PITCH + [(1.0, p1)], 0.0, 0.0, u)
    toe = pitch * smooth(min(1.0, u / 0.3)) * (1 - smooth(max(0.0, (u - 0.8) / 0.2)))
    return Vector((a0.x, yz.x, yz.y)), pitch, toe


def aim(name, direction):
    rd = (REST[name].to_3x3() @ Vector((0, 1, 0))).normalized()
    return rd.rotation_difference(direction.normalized())


def place(name, head, q):
    """Pose a bone in armature space: rest orientation turned by q, head at `head`."""
    m = (q @ REST[name].to_quaternion()).to_matrix().to_4x4()
    m.translation = head
    pbs[name].matrix = m
    bpy.context.view_layer.update()


def two_bone(H, T_, L1, L2, pole):
    """Analytic two-bone IK: returns (middle joint, reachable end point)."""
    d_vec = T_ - H
    d = max(abs(L1 - L2) * 1.01, min(d_vec.length, (L1 + L2) * 0.999))
    u = d_vec.normalized()
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, L1 * L1 - a * a))
    pp = (pole - pole.dot(u) * u).normalized()
    return H + a * u + h * pp, H + d * u


# ---- two-handed grip
# Planned axe in world space at frame 0 (already leaning): held diagonally across the front of the chest,
# head up-left at shoulder height, butt down-right outside the right hip (clear of the knee drive).
# Blades spread in the vertical plane of the shaft, so their rune faces look forward like the concept art.
GRIP_UP = Vector((0.24, -0.48, 1.22))          # left (upper) hand = axe origin
SHAFT_DIR = Vector((0.83, 0.05, 0.55)).normalized()   # ~33 deg above horizontal: head sits outside the left shoulder
_up = Vector((0, 0, 1))
BLADE_DIR = (_up - _up.dot(SHAFT_DIR) * SHAFT_DIR).normalized()   # blade faces look forward, upper blade clears the face
A_REL = []   # axe relative to the chest, captured at frame 0
FINGER_CURL = 75     # degrees the claws close around the shaft
# arm pump (both hands on the shaft): slide along the right-low <-> left-high diagonal, push forward,
# and arc around the chest
SWING_SLIDE, SWING_PUSH = 0.09, 0.05   # m
SWING_YAW, SWING_ROLL = 9, 7           # deg


def frame(x, z, origin):
    """4x4 with columns X, Y=Z×X, Z (orthonormalised) at origin."""
    z = z.normalized(); x = (x - x.dot(z) * z).normalized(); y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4(); m.translation = origin
    return m


AXE_REST = frame(BLADE_DIR, SHAFT_DIR, GRIP_UP)
# rest palm normal (out of the palm): A-pose claws face down and in toward the thighs
PALM_REST = {}
for _s, _sx in (('Left', 1), ('Right', -1)):
    _d = (REST[_s + 'Hand'].to_3x3() @ Vector((0, 1, 0))).normalized()
    _in = Vector((-_sx, 0, 0))
    PALM_REST[_s] = (_in - _in.dot(_d) * _d).normalized()


def grip_arm(side, sx, grip, shaft, chest_q, elb=0.0):
    """Put the hand around the shaft at `grip` (thumb toward the axe head) and solve the arm with IK.
    Returns the vector the wrist fell short by (zero when reachable). elb blends the elbow direction from
    out-back-down (carry, low swings) to out-forward (overhead)."""
    arm, fore, hnd = side + 'Arm', side + 'ForeArm', side + 'Hand'
    S = pbs[arm].head.copy()
    reach = grip - S
    hdir = (reach - reach.dot(shaft) * shaft).normalized()         # fingers wrap across the shaft
    n = shaft.cross(hdir) if side == 'Right' else hdir.cross(shaft)   # palm normal so the thumb points up the shaft
    palm_c = grip - n * (0.021 + 0.03)
    wrist = palm_c - hdir * 0.07
    L1 = (REST[fore].translation - REST[arm].translation).length
    L2 = (REST[hnd].translation - REST[fore].translation).length
    pole = chest_q @ Vector((sx * 0.8, 0.35, -0.5)).lerp(Vector((sx * 0.8, -0.45, 0.1)), elb)
    E, W = two_bone(S, wrist, L1, L2, pole)
    place(arm, S, aim(arm, E - S))
    place(fore, E, aim(fore, W - E))
    # hand: map the rest (direction, palm normal) frame onto the gripping frame
    rd = (REST[hnd].to_3x3() @ Vector((0, 1, 0))).normalized()
    Fr = Matrix((rd, PALM_REST[side], rd.cross(PALM_REST[side]))).transposed()
    Ft = Matrix((hdir, n, hdir.cross(n))).transposed()
    q = (Ft @ Fr.transposed()).to_quaternion()
    place(hnd, W, q)
    # fingers curl around the shaft: rotate from the finger direction toward the palm normal
    fng = side + 'Fingers'
    K = W + q @ (REST[fng].translation - REST[hnd].translation)
    place(fng, K, Quaternion(hdir.cross(n), D(FINGER_CURL)) @ q)
    return W - wrist


def leg_to(side, sx, A, pitch, toe_pitch, pole_yaw=0.0, foot_yaw=0.0, pole=None):
    """Two-bone leg IK to ankle target A; foot pitched (+ = heel up) and turned by foot_yaw. Returns the miss."""
    up, low, foot, toe = (side + n for n in ('UpLeg', 'Leg', 'Foot', 'ToeBase'))
    L1 = (REST[low].translation - REST[up].translation).length
    L2 = (REST[foot].translation - REST[low].translation).length
    H = pbs[up].head.copy()
    d_vec = A - H
    d = min(d_vec.length, (L1 + L2) * 0.999)
    u = d_vec.normalized()
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, L1 * L1 - a * a))
    if pole is None:
        pole = rz(pole_yaw) @ Vector((0.12 * sx, -1, 0))
    pp = (pole - pole.dot(u) * u).normalized()
    K = H + a * u + h * pp
    reached = H + d * u if d_vec.length > d else A
    place(up, H, aim(up, K - H))
    place(low, K, aim(low, reached - K))
    fq = rz(foot_yaw) @ rx(pitch)
    place(foot, reached, fq)
    ball = reached + fq @ (REST[toe].translation - REST[foot].translation)
    place(toe, ball, rz(foot_yaw) @ rx(toe_pitch))
    return (reached - A).length


def solve_leg(side, sx, p, yaw):
    A, pitch, toe_pitch = foot_state(p, sx)
    leg_to(side, sx, A, pitch, toe_pitch, pole_yaw=yaw * 0.5)


def run_pose(f):
    p = f / T
    for pb in pbs:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = Quaternion()
    # pelvis: tilted forward, bob (low at mid-stance), slight sway, yaw following the driving knee
    yaw = -10 * cyc(p, 0.90)
    off = Vector((0.015 * cyc(p, 0.15), 0.0, -0.075 - 0.03 * cyc(p, 0.15, 2)))
    pbs['Hips'].location = REST['Hips'].to_3x3().inverted() @ off
    set_local('Hips', rz(yaw) @ ry(-3 * cyc(p, 0.15)) @ rx(14 + 1.5 * cyc(p, 0.20, 2)))
    # trunk: ~28 deg total forward lean (sprint); the chest counter-rotates against the pelvis as the
    # arms pump the axe
    set_local('Spine', rz(4 * cyc(p, 0.93)) @ ry(1.5 * cyc(p, 0.18)) @ rx(5))
    set_local('Spine1', rz(6 * cyc(p, 0.95)) @ ry(1.5 * cyc(p, 0.20)) @ rx(5 + 1.5 * cyc(p, 0.25, 2)))
    set_local('Spine2', rz(6 * cyc(p, 0.97)) @ rx(4 + 1.0 * cyc(p, 0.28, 2)))
    # head looks down the track: neck/head lift back most of the lean
    set_local('Neck', rz(-3 * cyc(p, 0.98)) @ rx(-10))
    set_local('Head', rz(-3 * cyc(p, 0.0)) @ rx(-10 - 2 * cyc(p, 0.30, 2)))
    # arm pump with both hands on the shaft: once per cycle the axe swings along the diagonal,
    # up-left while the right knee drives (left arm forward), down-right on the other step.
    s = -cyc(p, 0.86)                     # +1 = up-left, -1 = down-right
    s2 = -cyc(p, 0.90)                    # shoulders/arc lag the hands slightly
    set_local('LeftShoulder', rz(-6 - 6 * s2) @ ry(4 - 3 * s2))
    set_local('RightShoulder', rz(12 - 6 * s2) @ ry(-6 - 3 * s2))
    bpy.context.view_layer.update()
    chest = pbs['Spine2'].matrix @ REST['Spine2'].inverted()
    if not A_REL:
        A_REL.append(chest.inverted() @ AXE_REST)
    A0 = chest @ A_REL[0]
    pivot = pbs['Spine2'].head.copy()            # arc around the chest
    swing = (Matrix.Translation(SHAFT_DIR * (SWING_SLIDE * s) + Vector((0, -SWING_PUSH * s, 0)))
             @ Matrix.Translation(pivot)
             @ Matrix.Rotation(D(-SWING_YAW * s2), 4, 'Z')      # left side forward on the up-left swing
             @ Matrix.Rotation(D(-SWING_ROLL * s2), 4, 'Y')     # shaft a little steeper at the top of the swing
             @ Matrix.Translation(-pivot))
    # small lagging bob of its own (weight in the hands)
    bob = Matrix.Translation((0, 0, 0.012 * cyc(p, 0.30, 2))) @ Matrix.Rotation(D(2.5 * cyc(p, 0.35, 2)), 4, 'Y')
    A_ = swing @ A0 @ bob
    shaft = (A_.to_3x3() @ Vector((0, 0, 1))).normalized()
    up = A_.translation.copy()
    miss = [grip_arm('Left', 1, up, shaft, chest.to_quaternion()).length,
            grip_arm('Right', -1, up - shaft * SHAFT_LOW, shaft, chest.to_quaternion()).length]
    pbs['Weapon'].matrix = A_ @ AXE_TO_BONE
    bpy.context.view_layer.update()
    STATS['arm'].append(max(miss))
    for side, sx, ph in (('Left', 1, 0.0), ('Right', -1, 0.5)):
        solve_leg(side, sx, p + ph, yaw)
    for pb in pbs:
        if pb.name not in ('Hips', 'Weapon'):
            pb.location = (0, 0, 0)


# ================================================================ attacks
# Every attack starts and ends on the Walk clip's frame 0 (the game's idle is Walk paused at frame 0),
# so cross-fades from walking/idle and back are seamless. The pose is driven by a small set of scalar
# channels keyed on frames and interpolated with monotone cubics (no overshoot, natural holds):
#   hips offset/rotation, spine twist/bend (spread over three bones), shoulders, feet (ball of the foot
#   on the floor + lift + pitch + yaw), the right hand's place on the shaft, elbow mode, and `s`: the
#   position along the attack's axe path (a list of axe frames relative to the chest).
# The axe rides on the chest, so twisting the torso swings the weapon; the arms follow by IK.
STATS = {'arm': []}
FZ = -0.83 + Z0                       # flat ankle height
BALL_Z = FZ + ANKLE_TO_BALL.z
C = Vector((0, 0.03, 0.45 + Z0))      # between the shoulders (rest)
SPINE_W = (('Spine', 0.30), ('Spine1', 0.35), ('Spine2', 0.35))


def L(x, y, z):
    return C + Vector((x, y, z))


def nv(x, y, z):
    return Vector((x, y, z)).normalized()


def ankle_from_ball(bx, by, lift, pitch, fyaw):
    R = rz(fyaw) @ rx(pitch)
    return Vector((bx, by, BALL_Z)) + R @ (-ANKLE_TO_BALL) + Vector((0, 0, lift))


def ball_from_ankle(A, pitch):
    o = rx(pitch) @ (-ANKLE_TO_BALL)
    return A.x - o.x, A.y - o.y, A.z - o.z - BALL_Z


def mono(keys, t):
    """Monotone cubic (Fritsch-Carlson) through (frame, value) keys; flat at both ends."""
    xs = [k[0] for k in keys]; ys = [k[1] for k in keys]
    if t <= xs[0]:
        return ys[0]
    if t >= xs[-1]:
        return ys[-1]
    n = len(xs)
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [0.0] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [0.0]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
        else:
            a, b = m[i] / d[i], m[i + 1] / d[i]
            if a * a + b * b > 9:
                tau = 3 / math.sqrt(a * a + b * b)
                m[i], m[i + 1] = tau * a * d[i], tau * b * d[i]
    i = max(j for j in range(n - 1) if xs[j] <= t)
    h = xs[i + 1] - xs[i]; s = (t - xs[i]) / h
    h00, h10, h01, h11 = 2*s**3 - 3*s**2 + 1, s**3 - 2*s**2 + s, -2*s**3 + 3*s**2, s**3 - s**2
    return h00 * ys[i] + h10 * h * m[i] + h01 * ys[i + 1] + h11 * h * m[i + 1]


def arc(S0, Smid, S1, G0, G1, n, r=0.30):
    """Axe frames along a planar swing: the shaft turns from S0 through Smid to S1 (chest space) while the
    upper grip rides r out from a pivot that slides from G0-r*S0 to G1-r*S1. The blades face along the
    motion (edge leading)."""
    S0, Smid, S1 = S0.normalized(), Smid.normalized(), S1.normalized()
    ax = S0.cross(Smid).normalized()
    total = math.atan2(S0.cross(S1).dot(ax), S0.dot(S1)) % (2 * math.pi)
    S1p = Quaternion(ax, total) @ S0
    corr = S1p.rotation_difference(S1)
    P0, P1 = G0 - S0 * r, G1 - S1 * r
    out = []
    for i in range(n + 1):
        u = i / n
        qc = Quaternion().slerp(corr, u)
        S = qc @ (Quaternion(ax, total * u) @ S0)
        B = (qc @ ax).cross(S)
        out.append(frame(B, S, P0.lerp(P1, smooth(u)) + S * r))
    return out


def held(S, G, B=None):
    """A static axe frame; blades default to the vertical plane of the shaft."""
    S = S.normalized()
    if B is None:
        B = Vector((0, 0, 1)) - Vector((0, 0, 1)).dot(S) * S
        if B.length < 1e-3:
            B = Vector((0, -1, 0))
    return frame(B, S, G)


def axe_local(path, s):
    i = max(0, min(len(path) - 2, int(math.floor(s))))
    u = min(1.0, max(0.0, s - i))
    a, b = path[i], path[i + 1]
    qa, qb = a.to_quaternion(), b.to_quaternion()
    if qa.dot(qb) < 0:
        qb.negate()
    m = qa.slerp(qb, u).to_matrix().to_4x4()
    m.translation = a.translation.lerp(b.translation, u)
    return m


def pose_trunk(c):
    """Hips, spine, neck, head and shoulders from the channels; returns the chest transform."""
    for pb in pbs:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = Quaternion()
    pbs['Hips'].location = REST['Hips'].to_3x3().inverted() @ Vector((c['hx'], c['hy'], c['hz']))
    set_local('Hips', rz(c['hyaw']) @ ry(c['hroll']) @ rx(c['hpitch']))
    for name, w in SPINE_W:
        set_local(name, rz(c['syaw'] * w) @ ry(c['sroll'] * w) @ rx(c['spitch'] * w))
    # the head keeps looking ahead: it takes back most of the trunk's turn and bend
    ny = -0.6 * (c['hyaw'] + c['syaw']) + c['nyaw']
    npit = -0.75 * (c['hpitch'] + c['spitch']) + c['npitch']
    set_local('Neck', rz(ny / 2) @ rx(npit / 2))
    set_local('Head', rz(ny / 2) @ rx(npit / 2))
    set_local('LeftShoulder', rz(c['lsz']) @ ry(c['lsy']))
    set_local('RightShoulder', rz(c['rsz']) @ ry(c['rsy']))
    bpy.context.view_layer.update()
    return pbs['Spine2'].matrix @ REST['Spine2'].inverted()


AXE_HEAD = 0.44      # axe head centre above the axe origin along the shaft
AXE_PTS = [v.co.copy() for v in axe.data.vertices]   # axe mesh in the axe frame (origin = upper grip)


def head_point(c, path):
    A_ = pose_trunk(c) @ axe_local(path, c['s'])
    shaft = A_.to_3x3() @ Vector((0, 0, 1))
    return A_.translation + shaft * (AXE_HEAD - c['gup'])


def edge_lead(A_, vel, weight):
    """Roll the axe about its shaft so a blade edge (local ±X) leads along the head's actual world motion
    (the chest turning adds sideways speed the planned arc does not know about)."""
    S = (A_.to_3x3() @ Vector((0, 0, 1))).normalized()
    t = vel - vel.dot(S) * S
    k = weight * smooth(max(0.0, min(1.0, (t.length - 0.015) / 0.05)))
    if k <= 0:
        return A_
    X = (A_.to_3x3() @ Vector((1, 0, 0))).normalized()
    t.normalize()
    phi = math.atan2(X.cross(t).dot(S), X.dot(t))
    if phi > math.pi / 2:                 # double-bit axe: either edge may lead, take the nearer one
        phi -= math.pi
    elif phi < -math.pi / 2:
        phi += math.pi
    return A_ @ Matrix.Rotation(phi * k, 4, 'Z')


def grip_fixed(side, AxG, chest_q, elb, sx):
    """Hand locked to the shaft with the same grip as in the carry pose (no flipping between overhand and
    underhand): hand frame = grip frame @ GRIP_REL. The arm reaches it by IK; returns the wrist miss."""
    arm, fore, hnd, fng = side + 'Arm', side + 'ForeArm', side + 'Hand', side + 'Fingers'
    Ht = AxG @ GRIP_REL[side]
    S = pbs[arm].head.copy()
    L1 = (REST[fore].translation - REST[arm].translation).length
    L2 = (REST[hnd].translation - REST[fore].translation).length
    pole = chest_q @ Vector((sx * 0.8, 0.35, -0.5)).lerp(Vector((sx * 0.8, -0.45, 0.1)), elb)
    E, W = two_bone(S, Ht.translation, L1, L2, pole)
    place(arm, S, aim(arm, E - S))
    place(fore, E, aim(fore, W - E))
    m = Ht.copy(); m.translation = W
    pbs[hnd].matrix = m
    bpy.context.view_layer.update()
    pbs[fng].matrix = m @ FINGER_REL[side]
    bpy.context.view_layer.update()
    return W - Ht.translation


def apply_channels(c, path, pin=None, f=0, vel=None):
    chest = pose_trunk(c)
    A_ = chest @ axe_local(path, c['s'])
    if vel is not None and c['edge'] > 0:
        A_ = edge_lead(A_, vel, c['edge'])
    if pin is not None:                  # axe stuck where it struck the ground while the body moves on
        if f == pin['frame']:
            pin['M'] = A_.copy()
        if 'M' in pin and c['pin'] > 0:
            qa, qb = A_.to_quaternion(), pin['M'].to_quaternion()
            if qa.dot(qb) < 0:
                qb.negate()
            m = qa.slerp(qb, c['pin']).to_matrix().to_4x4()
            m.translation = A_.translation.lerp(pin['M'].translation, c['pin'])
            A_ = m
    shaft = (A_.to_3x3() @ Vector((0, 0, 1))).normalized()
    # the blade stops at the ground: lift the whole axe out of the floor (the hands follow by IK)
    org = Matrix.Translation(-shaft * c['gup']) @ A_
    low = min((org @ v).z for v in AXE_PTS)
    if low < FLOOR + 0.01:
        A_ = Matrix.Translation((0, 0, FLOOR + 0.01 - low)) @ A_
    cq = chest.to_quaternion()
    off = grip_fixed('Left', A_, cq, c['elb'], 1)
    if off.length > 1e-6:                 # the axe stays in the left hand even where it can't reach the plan
        A_ = Matrix.Translation(off) @ A_
    mr = grip_fixed('Right', Matrix.Translation(-shaft * c['rlow']) @ A_, cq, c['elb'], -1)
    # gup < 0: the hands have slid down toward the butt; the path point is where the left hand holds,
    # the axe origin sits further out along the shaft
    pbs['Weapon'].matrix = Matrix.Translation(-shaft * c['gup']) @ A_ @ AXE_TO_BONE
    bpy.context.view_layer.update()
    STATS['arm'].append(mr.length)          # right hand off the shaft (the axe always follows the left hand)
    STATS.setdefault('left', []).append(off.length)
    feet = {}
    for side, sx, k in (('Left', 1, 'L'), ('Right', -1, 'R')):
        A = ankle_from_ball(c[k + 'bx'], c[k + 'by'], c[k + 'h'], c[k + 'p'], c[k + 'yaw'])
        feet[side] = (A, c[k + 'p'], c[k + 't'], 0.5 * c['hyaw'] + 0.5 * c[k + 'yaw'], c[k + 'yaw'])
        STATS['leg'].append(leg_to(side, sx, *feet[side]))
    return feet


def snapshot():
    return {pb.name: (pb.location.copy(), pb.rotation_quaternion.copy()) for pb in pbs}


# ---- Walk frame 0 = the upper-body pose every attack starts and ends on
STATS['leg'] = []
run_pose(0)
RUN0 = snapshot()
RUN0_CHEST = pbs['Spine2'].matrix @ REST['Spine2'].inverted()
_AX0 = pbs['Weapon'].matrix @ AXE_TO_BONE.inverted()
CARRY = RUN0_CHEST.inverted() @ _AX0
_S0 = (_AX0.to_3x3() @ Vector((0, 0, 1))).normalized()
# the carry grip, frozen: each hand relative to its own grip point on the shaft
GRIP_REL = {'Left': _AX0.inverted() @ pbs['LeftHand'].matrix,
            'Right': (Matrix.Translation(-_S0 * SHAFT_LOW) @ _AX0).inverted() @ pbs['RightHand'].matrix}
FINGER_REL = {s: pbs[s + 'Hand'].matrix.inverted() @ pbs[s + 'Fingers'].matrix for s in ('Left', 'Right')}
_la, _lp, _lt = foot_state(0.0, 1)
_ra, _rp, _rt = foot_state(0.5, -1)
RUN0_FEET = {'Left': (_la, _lp, _lt, -10 * cyc(0, 0.90) * 0.5, 0.0), 'Right': (_ra, _rp, _rt, -10 * cyc(0, 0.90) * 0.5, 0.0)}
_lb, _rb = ball_from_ankle(_la, _lp), ball_from_ankle(_ra, _rp)
READY = dict(
    hx=0.015 * cyc(0, 0.15), hy=0.0, hz=-0.075 - 0.03 * cyc(0, 0.15, 2),
    hyaw=-10 * cyc(0, 0.90), hroll=-3 * cyc(0, 0.15), hpitch=14 + 1.5 * cyc(0, 0.20, 2),
    syaw=4 * cyc(0, 0.93) + 6 * cyc(0, 0.95) + 6 * cyc(0, 0.97), sroll=0.0,
    spitch=5 + 5 + 1.5 * cyc(0, 0.25, 2) + 4 + cyc(0, 0.28, 2),
    nyaw=0.0, npitch=0.0,
    lsz=-6 + 6 * cyc(0, 0.90), lsy=4 + 3 * cyc(0, 0.90), rsz=12 + 6 * cyc(0, 0.90), rsy=-6 + 3 * cyc(0, 0.90),
    Lbx=_lb[0], Lby=_lb[1], Lh=_lb[2], Lp=_lp, Lt=_lt, Lyaw=0.0,
    Rbx=_rb[0], Rby=_rb[1], Rh=_rb[2], Rp=_rp, Rt=_rt, Ryaw=0.0,
    rlow=SHAFT_LOW, elb=0.0, gup=0.0, pin=0.0, edge=0.0)
# attacks start (and Attack1 ends) standing on both feet instead of mid-stride
STAND = dict(Lbx=_lb[0], Lby=_lb[1], Lh=0.0, Lp=0, Lt=0, Lyaw=4,
             Rbx=-0.19, Rby=-0.19, Rh=0.0, Rp=0, Rt=0, Ryaw=-8)
print('Z0', round(Z0, 3), 'READY feet', [round(v, 3) for v in _lb], [round(v, 3) for v in _rb], 'pitch', round(_lp, 1), round(_rp, 1))


def attack_pose(spec, f):
    n = spec['frames']
    # first/last frame: upper body as Walk frame 0 (the game's idle), feet as spec['start'] / spec['end']
    keys = ([(0, dict(READY, s=0.0, **spec.get('start', {})))] + spec['keys']
            + [(n, dict(READY, s=len(spec['path']) - 1.0, **spec.get('end', {})))])
    chans = {}
    for fr, kv in keys:
        for ch, v in kv.items():
            chans.setdefault(ch, []).append((fr, v))

    def at(t):
        return {ch: mono(kk, t) for ch, kk in chans.items()}
    c = at(f)
    vel = None
    if c['edge'] > 0:
        vel = (head_point(at(f + 0.5), spec['path']) - head_point(at(f - 0.5), spec['path']))
    feet = apply_channels(c, spec['path'], spec.get('pin'), f, vel)
    # blend in from / out to Walk frame 0 at bone level to absorb what the channels don't reproduce exactly,
    # then put the right hand back on the shaft and the feet back on their targets
    w_in = smooth(min(1.0, f / spec['blend'][0]))
    w_out = smooth(min(1.0, (n - f) / spec['blend'][1]))
    w = min(w_in, w_out)
    wf = min(1.0 if spec.get('start') else w_in, 1.0 if spec.get('end') else w_out)
    if w < 1.0:
        att = snapshot()
        for pb in pbs:
            l0, q0 = RUN0[pb.name]; l1, q1 = att[pb.name]
            if q0.dot(q1) < 0:
                q1 = -q1
            pb.location = l0.lerp(l1, w)
            pb.rotation_quaternion = q0.slerp(q1, w)
        bpy.context.view_layer.update()
        chest = pbs['Spine2'].matrix @ REST['Spine2'].inverted()
        A_ = pbs['Weapon'].matrix @ AXE_TO_BONE.inverted()
        shaft = (A_.to_3x3() @ Vector((0, 0, 1))).normalized()
        rlow = SHAFT_LOW + (c['rlow'] - SHAFT_LOW) * w
        grip_fixed('Right', Matrix.Translation(shaft * (c['gup'] * w - rlow)) @ A_, chest.to_quaternion(),
                   c['elb'] * w, -1)
        for side, sx in (('Left', 1), ('Right', -1)):
            a0, a1 = RUN0_FEET[side], feet[side]
            leg_to(side, sx, a0[0].lerp(a1[0], wf), *[x0 + (x1 - x0) * wf for x0, x1 in zip(a0[1:], a1[1:])])
    for pb in pbs:
        if pb.name not in ('Hips', 'Weapon'):
            pb.location = (0, 0, 0)


# ---- Attack1
# R_CUT: the hands ride far out from the swing pivot, so the arms reach out straight through the cuts
R_CUT = 0.48

# Attack1 follows the reference clip (mirrored: left-high -> right-low): guard, raise the axe high behind the
# head with the elbows up, hold to gather power, then one fast and very wide arc -- out past the left side,
# down to the ground in front of the right foot -- while the torso whips ~90 deg to the right and folds far
# forward over the stepping right foot; hold low and heavy, then step back and return to guard.
# Axe frames are in chest space (the chest is turned ~40 deg left at the top and ~70 deg right at the end).
S1_TOP, G1_TOP = nv(0.55, 0.19, 0.81), L(0.14, -0.12, 0.30)      # raised: head up behind the left of the head
S1_COCK, G1_COCK = nv(0.45, 0.42, 0.79), L(0.12, -0.06, 0.32)    # gathered: cocked further back
S1_SIDE = nv(0.80, -0.40, 0.45)                                  # mid-swing: flung out past the left side
S1_END, G1_END = nv(0.40, -0.82, 0.42), L(0.02, -0.58, 0.12)     # finished low in front of the right foot
CUT1 = arc(S1_COCK, S1_SIDE, S1_END, G1_COCK, G1_END, 14, R_CUT)
TOP1 = arc(S1_TOP, S1_SIDE, S1_END, G1_TOP, G1_END, 14, R_CUT)[0]
A1_PATH = [CARRY, TOP1] + CUT1 + [CARRY]
HIT1 = 2.0 + 12                                                  # path index of the hit (the arc ends at 2 + 14)
ATTACK1 = dict(frames=54, blend=(4, 6), path=A1_PATH, start=STAND, end=STAND, keys=[
    # guard
    (4, dict(hx=0.0, hy=0.0, hz=-0.08, hyaw=0, hroll=0, hpitch=6, syaw=5, sroll=0, spitch=3, edge=0.0)),
    # raise high behind the head, elbows up; weight drifts back onto the left foot
    (12, dict(s=1.0, hx=0.04, hy=0.04, hz=-0.10, hyaw=15, hroll=3, hpitch=3, syaw=22, sroll=4, spitch=-6,
              lsz=0, lsy=-12, rsz=15, rsy=10, elb=1.0, rlow=0.42, Rp=8, Lyaw=8)),
    # gather: cock further back, sink a little
    (20, dict(s=2.0, hx=0.06, hy=0.05, hz=-0.14, hyaw=22, hroll=4, hpitch=2, syaw=30, sroll=6, spitch=-9, Rp=12)),
    (22, dict(s=2.0, hx=0.06, hy=0.05, hz=-0.14, hyaw=22, syaw=30, spitch=-9, Rbx=-0.19, Rby=-0.19, Rh=0.0, Rp=12)),
    # release: the right foot strides in as the axe is flung out wide past the left side
    (24, dict(Rbx=-0.22, Rby=-0.32, Rh=0.06, Rp=0, Rt=-4, edge=1.0)),
    (25, dict(hx=0.0, hy=-0.06, hz=-0.17, hyaw=-4, hroll=-1, hpitch=10, syaw=-2, sroll=0, spitch=12, elb=0.3)),
    (27, dict(Rbx=-0.27, Rby=-0.52, Rh=0.0, Rp=0, Rt=0, Ryaw=-18)),
    # hit: torso whipped round to the right and folded deep over the front foot, left heel up
    (28, dict(s=HIT1, hx=-0.07, hy=-0.19, hz=-0.27, hyaw=-32, hroll=-5, hpitch=26, syaw=-40, sroll=-6,
              spitch=40, lsz=-26, lsy=4, rsz=6, rsy=-2, elb=0.0, rlow=0.30, Lp=30, Lyaw=-15)),
    (31, dict(s=2.0 + 14, hx=-0.08, hy=-0.20, hz=-0.30, hyaw=-35, hpitch=28, syaw=-44, spitch=44, Lp=34, Lyaw=-18, rlow=0.26)),
    # heavy hold low
    (38, dict(s=2.0 + 14, hx=-0.07, hy=-0.19, hz=-0.29, hyaw=-34, hpitch=27, syaw=-42, spitch=42, Lp=32, edge=1.0,
              Rbx=-0.27, Rby=-0.52, Rh=0.0, Rp=0, Rt=0, Ryaw=-18)),
    (41, dict(edge=0.0)),
    # step the right foot back to where it started, back to guard
    (44, dict(Rbx=-0.23, Rby=-0.36, Rh=0.05, Rp=6, Rt=0, Lp=12)),
    (47, dict(Rbx=-0.19, Rby=-0.19, Rh=0.0, Rp=0, Rt=0, Ryaw=-8, Lp=0, Lyaw=4)),
])

# ---- Attack2: the first hit is exactly Attack1's cut (raise, gather, wide arc down to the right-front ground).
# The axe is then dragged up and back round the right side at waist height, and the whole body whips round
# to the left in a wide horizontal sweep -- the axe travels ~150 deg in front of the chest, arms out straight,
# from behind the right hip to past the left side -- then holds, steps back and returns to guard.
# Chest space: +X = the character's left, -Y = forward.
SWEEP = arc(nv(-0.72, -0.66, 0.15), nv(0.15, -0.97, 0.20), nv(0.88, 0.42, 0.05),
            L(-0.40, -0.46, -0.10), L(0.52, -0.08, -0.10), 12, R_CUT)
A2_PATH = [CARRY, TOP1] + CUT1 + SWEEP + [CARRY]
SWEEP0 = 2.0 + 15                     # first sweep frame on the path (CUT1 spans 2 .. 2+14)
SWEEP1 = SWEEP0 + 12
ATTACK2 = dict(frames=64, blend=(4, 6), path=A2_PATH, start=STAND, end=STAND, keys=[
    # first hit: Attack1's keys up to the moment it bottoms out
    *[k for k in ATTACK1['keys'] if k[0] <= 31],
    # drag the axe up and back round the right side; coil the whole body to the right, straighten up
    (35, dict(s=SWEEP0, hx=-0.08, hy=-0.10, hz=-0.20, hyaw=-42, hroll=-2, hpitch=12, syaw=-58, sroll=-2, spitch=12,
              lsz=-20, lsy=2, rsz=6, rsy=0, rlow=0.24, Lp=30, Lyaw=-18,
              Rbx=-0.27, Rby=-0.52, Rh=0.0, Rp=0, Rt=0, Ryaw=-18)),
    # the sweep: hips lead, chest and arms follow through far to the left; right heel pivots up
    (38, dict(hx=0.0, hy=-0.10, hz=-0.22, hyaw=0, hroll=0, syaw=0, sroll=0, spitch=12, Lp=8, Lyaw=4)),
    (41, dict(s=SWEEP1, hx=0.08, hy=-0.09, hz=-0.23, hyaw=44, hroll=4, hpitch=12, syaw=56, sroll=5, spitch=12,
              lsz=8, lsy=0, rsz=28, rsy=4, Lp=0, Lyaw=26, Rp=34, Ryaw=20, rlow=0.30)),
    (47, dict(s=SWEEP1, hx=0.08, hz=-0.22, hyaw=46, syaw=58, Rp=34, Ryaw=20, edge=1.0,
              Rbx=-0.27, Rby=-0.52, Rh=0.0)),
    (50, dict(edge=0.0)),
    # step the right foot back to where it started, back to guard
    (53, dict(Rbx=-0.23, Rby=-0.36, Rh=0.05, Rp=6, Rt=0, Ryaw=-4, Lp=8)),
    (56, dict(Rbx=-0.19, Rby=-0.19, Rh=0.0, Rp=0, Rt=0, Ryaw=-8, Lp=0, Lyaw=4)),
])

# ---- Attack3: both hands raise the axe over the head (gripped around the front third of the handle) and sink
# into a crouch to gather power, a short hop forward with the right leg reaching out front, landing in a kneel
# (right foot planted forward, left knee down) with a straight overhead chop into the ground. The axe stays
# stuck where it struck while the body settles, then is hauled up; the feet stay where they landed.
S_OVER, G_OVER = nv(0.03, 0.62, 0.78), L(0.03, -0.20, 0.45)
S_DEEP, G_DEEP = nv(0.03, 0.88, 0.45), L(0.03, -0.12, 0.42)
S_SLAM, G_SLAM = nv(0.0, -0.80, 0.45), L(0.0, -0.58, -0.01)
CHOP_MID = nv(0.0, -0.30, 0.95)
CHOP = arc(S_DEEP, CHOP_MID, S_SLAM, G_DEEP, G_SLAM, 12, 0.40)
OVER = arc(S_OVER, CHOP_MID, S_SLAM, G_OVER, G_SLAM, 12, 0.40)[0]
LIFT = held(nv(0.30, -0.60, 0.75), L(0.05, -0.42, 0.05))
A3_PATH = [CARRY, OVER] + CHOP + [LIFT, CARRY]
SLAM = 14.0
GRIP3 = dict(gup=-0.05, rlow=0.30)             # upper hand a little below the axe origin, ~front third of the handle
HOP = -0.50                                    # hips travel forward over the hop (m)
R_LAND = (-0.20, -1.00)                        # right foot ball, planted out front
L_KNEEL = (0.17, -0.08)                        # left foot ball, behind, toes tucked under the kneeling leg
ATTACK3 = dict(frames=64, blend=(4, 6), path=A3_PATH, pin={'frame': 34},
               start=dict(STAND, Rbx=-0.24, Rby=-0.12, Ryaw=-10, Lyaw=6),
               end=dict(hy=HOP + 0.03, hz=-0.20, Rbx=R_LAND[0], Rby=R_LAND[1], Rh=0.0, Rp=0, Rt=0, Ryaw=-8,
                        Lbx=L_KNEEL[0], Lby=L_KNEEL[1], Lh=0.0, Lp=0, Lt=0, Lyaw=10), keys=[
    (7, dict(hx=0.0, hy=0.0, hz=-0.10, hyaw=0, hroll=0, hpitch=6, syaw=0, sroll=0, spitch=-2,
             Rbx=-0.24, Rby=-0.12, Rh=0.0, Rp=0, Rt=0, Ryaw=-10, Lp=0, Lyaw=6)),
    # axe up over the head, the whole body leaning back with it
    (11, dict(s=1.0, hy=0.03, hz=-0.12, hpitch=-6, spitch=-22, lsz=0, lsy=-10, rsz=0, rsy=10, elb=1.0, **GRIP3)),
    # gather: sink low, still leaning back, axe drops further behind the head
    (20, dict(s=2.0, hy=0.06, hz=-0.25, hpitch=0, spitch=-26, npitch=-4)),
    (22, dict(s=2.0, hy=0.06, hz=-0.26, hpitch=0, spitch=-26,
              Lbx=_lb[0], Lby=_lb[1], Lh=0.0, Lp=0, Lt=0, Rbx=-0.24, Rby=-0.12, Rh=0.0, Rp=0, Rt=0)),
    # take off from the balls of the feet
    (24, dict(hy=-0.10, hz=-0.04, hpitch=14, spitch=-8, Lp=38, Rp=38, Lt=0, Rt=0, Lh=0.0, Rh=0.0,
              Lby=_lb[1], Rby=-0.12)),
    # in the air the right leg reaches forward, the left trails behind with the knee bending down
    (26, dict(hy=-0.22, hz=0.08, Rh=0.12, Rp=10, Rt=8, Rby=-0.32, Lh=0.10, Lp=32, Lt=10, Lby=-0.20)),
    (29, dict(hy=-0.36, hz=0.12, hpitch=12, spitch=-15, Rh=0.20, Rp=0, Rt=0, Rbx=-0.21, Rby=-0.66,
              Lh=0.18, Lp=48, Lt=12, Lby=-0.12, Lbx=L_KNEEL[0])),
    (30, dict(s=2.0, edge=0.0)),
    (31, dict(edge=1.0)),
    (36, dict(edge=0.0)),
    (32, dict(hy=-0.46, hz=-0.04, hpitch=16, spitch=14, Rh=0.06, Rp=-6, Rt=-4, Rby=R_LAND[1] + 0.03,
              Lh=0.07, Lp=62, Lt=6, Lby=L_KNEEL[1], elb=0.6)),
    # land in the kneel and chop
    (33, dict(hy=-0.49, hz=-0.26, Rbx=R_LAND[0], Rby=R_LAND[1], Rh=0.0, Rp=0, Rt=0, Ryaw=-8,
              Lh=0.0, Lp=70, Lt=0, Lyaw=10, pin=0.0)),
    (34, dict(s=SLAM, hy=HOP, hz=-0.36, hpitch=20, spitch=30, npitch=20,
              lsz=-12, lsy=4, rsz=12, rsy=-4, elb=0.3, pin=1.0, **GRIP3)),
    (37, dict(s=SLAM, hy=HOP, hz=-0.39, hpitch=24, spitch=34, npitch=24)),
    (44, dict(s=SLAM, hy=HOP, hz=-0.37, hpitch=23, spitch=32, npitch=22, pin=1.0, Lp=70, **GRIP3)),
    # haul the axe up and rise out of the kneel (feet stay put)
    (50, dict(s=SLAM + 1, hy=HOP + 0.02, hz=-0.26, hpitch=16, spitch=14, npitch=6, elb=0.0, rlow=0.40, gup=0.0,
              pin=0.0, Lp=40)),
])

ATTACKS = {'Attack1': ATTACK1, 'Attack2': ATTACK2, 'Attack3': ATTACK3}


# ================================================================ death
# Die: both hands let go of the axe, which drops and tumbles onto the floor (a small rigid-body simulation of
# the axe mesh against the floor); the arms drop and hang, the knees give way into a kneel and the body
# pitches forward onto its face. Trunk and feet use the attack channels; the arms are free
# (two-bone IK toward a direction in chest space); the trunk never sinks into the floor (the hips are
# raised by however far the trunk's skin dips below it, so the fall stops hard on contact).
import numpy as np

ARM_BONES = [s + n for s in ('Left', 'Right') for n in ('Arm', 'ForeArm', 'Hand', 'Fingers')]
TRUNK_GROUPS = {'Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'LeftShoulder', 'RightShoulder',
                'LeftUpLeg', 'RightUpLeg'}
_dom = [max(v.groups, key=lambda g: g.weight).group if len(v.groups) else -1 for v in body.data.vertices]
# the hanging loincloth is skinned rigidly to the hips: it may brush the floor, it does not hold the body up
_skirt_z = REST['LeftUpLeg'].translation.z - 0.10
TRUNK_MASK = np.array([gname.get(d) in TRUNK_GROUPS and not (gname.get(d) == 'Hips' and v.co.z < _skirt_z)
                       for d, v in zip(_dom, body.data.vertices)])
# the head does not hold the body up either: the trunk lies flat and the neck lifts the face off the floor
HEAD_MASK = np.array([gname.get(d) == 'Head' for d in _dom])


def body_z():
    """World Z of every deformed body vertex."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get('co', co)
    ev.to_mesh_clear()
    co = co.reshape(-1, 3)
    M = np.array(ev.matrix_world)
    return co @ M[2, :3] + M[2, 3]


def arm_free(side, sx, c, chest):
    """Free arm: the wrist reaches along a chest-space direction (ext = fraction of full reach), elbow toward
    the back; hand in line with the forearm, turned by tw; fingers relaxed (curl)."""
    k = side[0]
    arm, fore, hnd, fng = side + 'Arm', side + 'ForeArm', side + 'Hand', side + 'Fingers'
    S = pbs[arm].head.copy()
    L1 = (REST[fore].translation - REST[arm].translation).length
    L2 = (REST[hnd].translation - REST[fore].translation).length
    d = (chest.to_3x3() @ Vector((c[k + 'dx'], c[k + 'dy'], c[k + 'dz']))).normalized()
    Wt = S + d * (L1 + L2) * c[k + 'ext']
    Wt.z = max(Wt.z, FLOOR + 0.07)                     # hands rest on the floor, never through it
    pole = chest.to_3x3() @ Vector((sx * 0.25, 0.7, -0.5))
    E, Wr = two_bone(S, Wt, L1, L2, pole)
    place(arm, S, aim(arm, E - S))
    qf = aim(fore, Wr - E)
    place(fore, E, qf)
    fd = (Wr - E).normalized()
    qh = Quaternion(fd, D(c[k + 'tw'] * sx)) @ qf
    place(hnd, Wr, qh)
    n = qh @ PALM_REST[side]
    K = Wr + qh @ (REST[fng].translation - REST[hnd].translation)
    place(fng, K, Quaternion(fd.cross(n), D(c['curl'])) @ qh)


# ---- the falling axe
def _rot(w, dt):
    a = np.linalg.norm(w) * dt
    if a < 1e-12:
        return np.eye(3)
    k = w / np.linalg.norm(w)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def simulate_axe(M0, v0, w0, frames, sub=20):
    """Rigid axe (unit mass spread over its vertices, so the heavy head weighs more) dropped from M0 with
    linear/angular velocity v0/w0 onto the floor. Returns one axe-frame matrix per animation frame."""
    P = np.array([tuple(v) for v in AXE_PTS])[::9]
    com = P.mean(0)
    r = P - com
    m = 1.0 / len(P)
    I = m * (np.eye(3) * (r * r).sum() - r.T @ r) + np.eye(3) * 1e-4
    Iinv_l = np.linalg.inv(I)
    R = np.array(M0.to_3x3())
    x = np.array(M0 @ Vector(com))
    v, w = np.array(v0, float), np.array(w0, float)
    g = np.array((0, 0, -9.81))
    dt = 1.0 / (FPS * sub)
    rest = 0
    out = []
    for _ in range(frames):
        for _ in range(sub):
            if rest > 30:
                break
            v = v + g * dt
            x = x + v * dt
            R = _rot(w, dt) @ R
            U, _s, Vt = np.linalg.svd(R)
            R = U @ Vt
            Wp = (R @ r.T).T + x
            if Wp[:, 2].min() < 0:
                Iinv = R @ Iinv_l @ R.T
                for _it in range(6):
                    Wp = (R @ r.T).T + x
                    below = np.where(Wp[:, 2] < 0.002)[0]
                    if not len(below):
                        break
                    rr = Wp[below] - x
                    vp = v + np.cross(w, rr)
                    i = int(np.argmin(vp[:, 2]))
                    vn = vp[i, 2]
                    if vn >= 0:
                        break
                    ri = rr[i]
                    n = np.array((0, 0, 1.0))
                    e = 0.3 if vn < -1.0 else 0.0
                    kn = 1.0 + n @ np.cross(Iinv @ np.cross(ri, n), ri)
                    j = -(1 + e) * vn / kn
                    vt = vp[i] - vn * n
                    J = j * n
                    if np.linalg.norm(vt) > 1e-6:
                        tdir = vt / np.linalg.norm(vt)
                        kt = 1.0 + tdir @ np.cross(Iinv @ np.cross(ri, tdir), ri)
                        J = J - min(np.linalg.norm(vt) / kt, 0.6 * j) * tdir
                    v = v + J
                    w = w + Iinv @ np.cross(ri, J)
                x[2] += max(0.0, -Wp[:, 2].min()) * 0.6
                v *= 0.995
                w *= 0.99
                if np.linalg.norm(v) < 0.04 and np.linalg.norm(w) < 0.4:
                    rest += 1
                else:
                    rest = 0
            if rest > 30:
                v[:] = 0; w[:] = 0
        M = Matrix([list(R[0]), list(R[1]), list(R[2])]).to_4x4()
        M.translation = Vector(x) - M.to_3x3() @ Vector(com)
        low = min((M @ v).z for v in AXE_PTS)     # contact is solved on a subset of points: no part in the floor
        if low < FLOOR:
            M = Matrix.Translation((0, 0, FLOOR - low)) @ M
        out.append(M)
    return out


ARMS0 = dict(Ldx=0.35, Ldy=-0.75, Ldz=-0.55, Lext=0.9, Ltw=0, Rdx=-0.35, Rdy=-0.75, Rdz=-0.55, Rext=0.9, Rtw=0)
HANG = dict(Ldx=0.28, Ldy=0.0, Ldz=-0.96, Lext=0.97, Ltw=0, Rdx=-0.28, Rdy=0.0, Rdz=-0.96, Rext=0.97, Rtw=0)
DIE = dict(frames=80, release=6, blend=4, start=dict(STAND, **ARMS0, grip=1.0, curl=20.0), keys=[
    # struck: a jolt back, chest up, head snaps back; hands still on the axe
    (4, dict(hx=0.0, hy=0.05, hz=-0.09, hyaw=0, hroll=0, hpitch=2, syaw=0, sroll=0, spitch=-6, npitch=-8,
             nyaw=0, lsz=0, lsy=0, rsz=0, rsy=0, grip=1.0)),
    (6, dict(grip=1.0)),
    # the hands open and the arms drop, swinging a little before they hang; shoulders sag, head droops
    (11, dict(HANG, Ldy=0.10, Rdy=0.10, grip=0.0, hy=0.04, hz=-0.10, hpitch=4, spitch=-2, npitch=0, lsz=-4, rsz=4)),
    (16, dict(HANG, Ldy=-0.06, Rdy=-0.06)),
    (22, dict(HANG, hy=0.02, hz=-0.12, hpitch=6, spitch=4, npitch=12)),
    # the knees give way (right knee first): drop into a kneel, head hanging
    (28, dict(hz=-0.15, hroll=0, Lp=0, Rp=0, npitch=14)),
    (31, dict(hroll=-5, Rp=40)),
    (35, dict(hy=-0.22, hz=-0.50, hroll=0, hpitch=8, spitch=8, npitch=20,
              Ldx=0.30, Ldy=-0.10, Ldz=-0.95, Rdx=-0.30, Rdy=-0.10, Rdz=-0.95,
              Lp=65, Rp=65, Lt=0, Rt=0, Lby=_lb[1] + 0.04, Rby=-0.15)),
    (39, dict(hy=-0.24, hz=-0.52, hpitch=10, spitch=12, npitch=26)),
    # topple forward onto the face, pivoting over the knees (thighs swing down flat): slow to start, then
    # falling fast until the trunk hits the floor (the floor check stops it there)
    (43, dict(hy=-0.28, hz=-0.48, hpitch=14, spitch=14, npitch=28, nyaw=0,
              Ldx=0.35, Ldy=-0.20, Ldz=-0.92, Rdx=-0.35, Rdy=-0.20, Rdz=-0.92)),
    (47, dict(hy=-0.45, hz=-0.50, hpitch=30, spitch=16, npitch=30)),
    (50, dict(hy=-0.70, hz=-0.62, hpitch=58, spitch=14, npitch=44, nyaw=30,
              Ldx=0.45, Ldy=0.10, Ldz=-0.88, Rdx=-0.45, Rdy=0.10, Rdz=-0.88, Lp=75, Rp=75,
              Lby=_lb[1] + 0.10, Rby=-0.09)),
    (52, dict(hy=-0.92, hz=-0.78, hpitch=78, spitch=10, npitch=54, nyaw=60)),
    # the legs stretch out behind as the body lands (feet drag back), so the whole body lies flat
    (53, dict(hy=-1.02, hz=-0.98, hpitch=86, spitch=28, npitch=42, nyaw=70, Lby=_lb[1] + 0.20, Rby=0.01,
              Ldx=0.40, Ldy=-0.30, Ldz=-0.87, Rdx=-0.40, Rdy=-0.30, Rdz=-0.87, Lext=0.97, Rext=0.97, Ltw=-60, Rtw=-60,
              Lp=85, Rp=85, curl=30)),
    (80, dict(hy=-1.04, hz=-1.00, hpitch=86, spitch=29, npitch=43, nyaw=72)),
])
_die_ch = {}
for _fr, _kv in [(0, dict(READY, **DIE['start']))] + DIE['keys']:
    for _ch, _v in _kv.items():
        _die_ch.setdefault(_ch, []).append((_fr, _v))


def die_at(t):
    c = {ch: mono(kk, t) for ch, kk in _die_ch.items()}
    return c


def die_body(c):
    """Pose everything but the weapon from the channels."""
    chest = pose_trunk(c)
    held = None
    if c['grip'] > 0:
        A_ = chest @ CARRY
        shaft = (A_.to_3x3() @ Vector((0, 0, 1))).normalized()
        cq = chest.to_quaternion()
        grip_fixed('Left', A_, cq, 0.0, 1)
        grip_fixed('Right', Matrix.Translation(-shaft * SHAFT_LOW) @ A_, cq, 0.0, -1)
        held = {n: pbs[n].rotation_quaternion.copy() for n in ARM_BONES}
    arm_free('Left', 1, c, chest)
    arm_free('Right', -1, c, chest)
    if held:
        for n in ARM_BONES:
            q1 = pbs[n].rotation_quaternion.copy(); q0 = held[n]
            if q0.dot(q1) < 0:
                q1.negate()
            pbs[n].rotation_quaternion = q1.slerp(q0, c['grip'])
        bpy.context.view_layer.update()
    die_legs(c)
    return chest


def die_legs(c):
    # knees point the way the pelvis faces (forward when upright, down into the floor when lying flat)
    hq = (pbs['Hips'].matrix @ REST['Hips'].inverted()).to_quaternion()
    for side, sx, k in (('Left', 1, 'L'), ('Right', -1, 'R')):
        A = ankle_from_ball(c[k + 'bx'], c[k + 'by'], c[k + 'h'], c[k + 'p'], c[k + 'yaw'])
        STATS['leg'].append(leg_to(side, sx, A, c[k + 'p'], c[k + 't'], 0.0, c[k + 'yaw'],
                                   pole=hq @ (rz(c[k + 'yaw']) @ Vector((0.12 * sx, -1, 0)))))


def die_axe_held(f):
    chest = pose_trunk(die_at(f))
    return chest @ CARRY


# the axe leaves the hands at the release frame with the hands' velocity plus a nudge out to the left; the
# nudge and spin were picked by a search over drops so the axe stays clear of the body all the way down and
# lands beside where the body falls (search_axe.py)
_M_rel, _M_pre = die_axe_held(DIE['release']), die_axe_held(DIE['release'] - 1)
_v_hands = (_M_rel.translation - _M_pre.translation) * FPS
AXE_FALL = simulate_axe(_M_rel, tuple(_v_hands + Vector((0.9, -0.2, 0.1))), (0.0, 2.5, 1.0),
                        DIE['frames'] - DIE['release'] + 1)
STATS['die'] = []


def death_pose(f):
    c = die_at(f)
    die_body(c)
    # the trunk stops on the floor: raise the hips by however far the trunk dips below it
    for _ in range(4):
        low = body_z()[TRUNK_MASK].min()
        if low >= FLOOR - 0.002:
            break
        c['hz'] += FLOOR - low
        die_body(c)
    # then the face rests on the floor instead of sinking into it: tip the head up by just enough
    sgn = -1.0
    for _ in range(8):
        low = body_z()[HEAD_MASK].min()
        if low >= FLOOR - 0.003:
            break
        step = min(15.0, (FLOOR - low) / 0.004)        # ~4 mm per degree at the face
        c['npitch'] += sgn * step
        die_body(c)
        if body_z()[HEAD_MASK].min() < low:              # wrong way: undo and turn the other way
            c['npitch'] -= 2 * sgn * step
            sgn = -sgn
            die_body(c)
    # blend in from Walk frame 0 (the game's idle) at bone level, then the hands back on the axe and the feet
    w = smooth(min(1.0, f / DIE['blend']))
    if w < 1.0:
        att = snapshot()
        for pb in pbs:
            l0, q0 = RUN0[pb.name]; l1, q1 = att[pb.name]
            if q0.dot(q1) < 0:
                q1 = -q1
            pb.location = l0.lerp(l1, w)
            pb.rotation_quaternion = q0.slerp(q1, w)
        bpy.context.view_layer.update()
        chest = pbs['Spine2'].matrix @ REST['Spine2'].inverted()
        A_ = chest @ CARRY
        shaft = (A_.to_3x3() @ Vector((0, 0, 1))).normalized()
        cq = chest.to_quaternion()
        grip_fixed('Left', A_, cq, 0.0, 1)
        grip_fixed('Right', Matrix.Translation(-shaft * SHAFT_LOW) @ A_, cq, 0.0, -1)
        die_legs(c)
    # weapon last (it is parented to the left hand, so any later arm change would carry it along)
    if f <= DIE['release']:
        chest = pbs['Spine2'].matrix @ REST['Spine2'].inverted()
        Ax = chest @ CARRY
    else:
        Ax = AXE_FALL[f - DIE['release']]
    pbs['Weapon'].matrix = Ax @ AXE_TO_BONE
    bpy.context.view_layer.update()
    STATS['arm'].append(0.0)
    zb = body_z()
    STATS['die'].append((f, round(float(zb.min()), 3), round(float(zb[TRUNK_MASK].min()), 3),
                         round(pbs['LeftLeg'].head.z, 3), round(pbs['RightLeg'].head.z, 3),
                         round(c['hz'], 3)))
    for pb in pbs:
        if pb.name not in ('Hips', 'Weapon'):
            pb.location = (0, 0, 0)


# ================================================================ bake
def bake(name, n, fn, cyclic):
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    prev = {}
    STATS['arm'], STATS['leg'] = [], []
    for f in range(n + 1):
        sc.frame_set(f)
        fn(f)
        for pb in pbs:
            q = pb.rotation_quaternion.copy()
            if pb.name in prev and prev[pb.name].dot(q) < 0:
                q.negate()
            pb.rotation_quaternion = q
            prev[pb.name] = q
            pb.keyframe_insert('rotation_quaternion', frame=f)
            if pb.name in ('Hips', 'Weapon'):
                pb.keyframe_insert('location', frame=f)
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, n
    act.use_cyclic = cyclic
    act.use_fake_user = True
    # report: hand/foot IK misses, lowest toe and lowest axe point per frame
    toes, axez = [], []
    av = [v.co.copy() for v in axe.data.vertices]
    for f in range(n + 1):
        sc.frame_set(f)
        toes.append(round(min((rig.matrix_world @ pbs[s].tail).z for s in ('LeftToeBase', 'RightToeBase')), 3))
        mw = axe.matrix_world
        axez.append(round(min((mw @ v).z for v in av), 3))
    am = STATS['arm']
    print('  LEFT_REACH_SHORT_MAX', round(max(STATS.get('left') or [0]), 3))
    STATS['left'] = []
    print(f'CLIP {name} frames {n + 1} ARM_MISS_MAX {max(am):.3f} at f{am.index(max(am))} LEG_MISS_MAX {max(STATS["leg"] or [0]):.3f}')
    print(f'  TOE_MIN {min(toes)} at f{toes.index(min(toes))} AXE_MIN_Z {min(axez)} at f{axez.index(min(axez))}')
    print('  AXE_Z', axez)
    return act


rig.animation_data_create()
CLIPS = {}
walk = bake('Walk', T, run_pose, True)
CLIPS['Walk'] = {'frames': T, 'speed': SPEED}
wl = []
for f in range(T + 1):
    sc.frame_set(f)
    wl.append(round(pbs['Weapon'].location.length, 3))
print('WEAPON_LOCAL_OFFSET min/max', min(wl), max(wl))
ONLY = os.environ.get('BOSS11_ONLY')         # dev shortcut: bake only this clip (plus Walk)
for name, spec in ATTACKS.items():
    if ONLY and name != ONLY:
        continue
    bake(name, spec['frames'], lambda f, spec=spec: attack_pose(spec, f), False)
    CLIPS[name] = {'frames': spec['frames'], 'speed': 0.0}
if not ONLY or ONLY == 'Die':
    bake('Die', DIE['frames'], death_pose, False)
    CLIPS['Die'] = {'frames': DIE['frames'], 'speed': 0.0}
    for row in STATS['die']:
        print('  DIE f%d body_min %.3f trunk_min %.3f kneeL %.3f kneeR %.3f hz %.3f' % row)
rig.animation_data.action = walk
sc.frame_start, sc.frame_end = 0, T - 1
(OUT / 'params.json').write_text(json.dumps({'clips': CLIPS}))

bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'BOSS11.blend'))
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); body.select_set(True); axe.select_set(True)
bpy.ops.export_scene.gltf(
    filepath=str(OUT / 'BOSS11.glb'), export_format='GLB', use_selection=True,
    export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=1,
    export_def_bones=True, export_skins=True, export_yup=True)
print('BUILD_OK', json.dumps({'bones': len(arm_data.bones), 'clips': CLIPS}))

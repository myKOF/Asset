"""BOSS15 clips baked onto the rig from build_rig.py, exported as one GLB.

blender -b exports/boss15_rig.blend --python-exit-code 1 -P tools/build_anim.py -- OUT_DIR [Clip,Clip...]

Clips (game names): Walk (in-place heavy run, also the idle at frame 0), Attack1, Attack2, Attack3, Die.
Every attack starts and ends on Walk frame 0 so the game's cross-fades are seamless.
"""
import bpy, sys, os, math, json
from pathlib import Path
from mathutils import Vector, Quaternion, Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anim_lib import *          # noqa: F401,F403  (posing helpers)
import anim_lib as A

args = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(args[0]); OUT.mkdir(parents=True, exist_ok=True)
ONLY = set(args[1].split(',')) if len(args) > 1 else None
sc.render.fps = 30
STATS = {'arm': [], 'leg': [], 'wrist': []}

# ================================================================ run cycle (Walk)
T = 20                    # frames per cycle (two steps, 3 steps/s: a heavy armoured run)
STANCE = 0.40             # fraction of the cycle a foot is on the ground
Y_LAND, Y_OFF = -0.33, 0.15
SPEED = (Y_OFF - Y_LAND) / (STANCE * T)        # in-place ground speed, m per frame
FOOT_X = {'Left': 0.11, 'Right': -0.21}
LAND_PITCH, OFF_PITCH = -14.0, 36.0
SWING_PATH = [(0.22, 0.25, 0.30), (0.50, 0.03, 0.36), (0.78, -0.28, 0.23)]   # (u, ankle y, ankle z)
SWING_PITCH = [(0.25, 32.0), (0.60, 2.0), (0.85, -10.0)]


def stance_ankle(side, t):
    """Heel strike, roll to flat, heel rise over the ball."""
    g = A.LEG[side]
    flat = Vector((FOOT_X[side], Y_LAND + (Y_OFF - Y_LAND) * t, A.FZ))
    if t < 0.22:
        pitch = LAND_PITCH * (1 - smooth(t / 0.22))
        heel = flat + g['to_heel']
        return heel + rx(pitch) @ (-g['to_heel']), pitch, pitch
    if t < 0.55:
        return flat, 0.0, 0.0
    pitch = OFF_PITCH * ((t - 0.55) / 0.45) ** 1.5
    ball = flat + g['to_ball']
    return ball + rx(pitch) @ (-g['to_ball']), pitch, 0.0


def foot_state(side, p):
    p %= 1.0
    if p < STANCE:
        return stance_ankle(side, p / STANCE)
    u = (p - STANCE) / (1 - STANCE)
    a0, p0, _ = stance_ankle(side, 1.0)
    a1, p1, _ = stance_ankle(side, 0.0)
    slide = (Y_OFF - Y_LAND) / STANCE * (1 - STANCE)
    knots = [(0.0, Vector((a0.y, a0.z)))] + [(k, Vector((y, z))) for k, y, z in SWING_PATH] + [(1.0, Vector((a1.y, a1.z)))]
    yz = hermite_path(knots, Vector((0.5 * slide, 1.0)), Vector((0.4 * slide, -0.7)), u)
    pitch = hermite_path([(0.0, p0)] + SWING_PITCH + [(1.0, p1)], 0.0, 0.0, u)
    toe = pitch * smooth(clamp(u / 0.25, 0, 1))             # toes leave the floor flat, then follow the foot
    return Vector((a0.x, yz.x, yz.y)), pitch, toe


# The sword's flat normal (+Y of the sword) must point out of the back of the fist (the knuckle side), as in the
# rest pose (-X there, the fist holds the grip with the palm toward the body); the other sign would turn the hand
# over to the far side of the grip.
# sword carried in front at the ready: blade up and forward, edges front/back
CARRY_W = sword_frame(Vector((-0.10, 0.04, 1.0)), Vector((-1, 0, 0)), Vector((-0.44, -0.48, 1.08)))
CARRY = []                # the carry relative to the chest, captured at frame 0
R_POLE = Vector((-0.8, 0.45, -0.35))
FK_BONES = ('Spine', 'Spine1', 'Spine2', 'Neck', 'Head', 'RightShoulder', 'LeftShoulder', 'LeftArm',
            'LeftForeArm', 'LeftHand')


def E(y=0.0, r=0.0, p=0.0):
    return rz(y) @ ry(r) @ rx(p)


def chest():
    return pbs['Spine2'].matrix @ REST['Spine2'].inverted()


def apply_body(B):
    """Pose the body from a channel set B (see run_channels) and solve the arm and legs."""
    reset()
    set_hips(B['off'], B['hips'])
    for n in FK_BONES:
        set_local(n, B['bones'].get(n, Quaternion()))
    update()
    S = B['sword'](chest())
    STATS['arm'].append(hold_sword(S, B['pole']))
    fa = (pbs['RightForeArm'].tail - pbs['RightForeArm'].head).normalized()
    hd = (pbs['RightHand'].tail - pbs['RightHand'].head).normalized()
    STATS['wrist'].append(math.degrees(fa.angle(hd)))
    for side in ('Left', 'Right'):
        a, pitch, toe, yaw, kyaw = B['feet'][side]
        STATS['leg'].append(leg_to(side, a, pitch, toe, yaw=yaw, pole=rz(kyaw) @ Vector((0.12 * A.LEG[side]['sx'], -1, 0))))


def run_channels(p):
    yaw = -6 * cyc(p)                                       # the hip of the forward leg leads
    B = dict(off=Vector((0.012 * cyc(p, 0.2), 0.0, -0.065 - 0.022 * cyc(p, 0.2, 2))),
             hips=rz(yaw) @ ry(-2.5 * cyc(p, 0.2)) @ rx(7 + 1.5 * cyc(p, 0.25, 2)), pole=R_POLE.copy())
    B['bones'] = {
        'Spine': rz(3 * cyc(p, 0.03)) @ rx(2),
        'Spine1': rz(3.5 * cyc(p, 0.05)) @ rx(2 + 1.0 * cyc(p, 0.3, 2)),
        'Spine2': rz(3.5 * cyc(p, 0.07)) @ rx(1),
        # the source model's head is turned 21 deg to its own left (mirror-symmetry fit of the helmet): turn it
        # back so the knight looks straight ahead (split over neck and head), and lift it against the run's lean
        'Neck': rz(-6 - 2 * cyc(p, 0.08)) @ rx(-5),
        'Head': rz(-15 - 2 * cyc(p, 0.1)) @ rx(-8 - 1.5 * cyc(p, 0.35, 2)),
        'RightShoulder': rz(3 * cyc(p, 0.1)),
        # shield held up at the front-left, swinging a little against the right leg
        'LeftShoulder': rz(-3 * cyc(p, 0.1)),
        'LeftArm': rx(-14 - 4 * cyc(p, 0.1)) @ ry(-10),
        'LeftForeArm': rx(-30 - 4 * cyc(p, 0.15)),
        'LeftHand': rx(26 + 5 * cyc(p, 0.15)),       # the wrist keeps the shield upright, not tipped forward
    }
    B['feet'] = {}
    for side, ph in (('Left', 0.0), ('Right', 0.5)):
        a, pitch, toe = foot_state(side, p + ph)
        B['feet'][side] = (a, pitch, toe, yaw * 0.5, yaw * 0.5)

    def sword_at(C):
        if not CARRY:
            CARRY.append(C.inverted() @ CARRY_W)
        pump = (Matrix.Translation((0.0, -0.035 * cyc(p, 0.05), 0.015 * cyc(p, 0.3, 2)))
                @ Matrix.Rotation(D(5 * cyc(p, 0.1)), 4, 'X'))
        S = C @ CARRY[0]
        return Matrix.Translation(S.translation) @ pump @ Matrix.Translation(-S.translation) @ S
    B['sword'] = sword_at
    B['coat'] = (10 + 3 * cyc(p, 0.3, 2), 2.0)
    return B


def run_pose(f):
    apply_body(run_channels(f / T))


def run_coat(f, now, lag):
    solve_coat(now, lag, *run_channels(f / T)['coat'])


# ================================================================ attacks
# Each attack is keyed as offsets from Walk frame 0 (READY) - all zero at the first and last frame, so the clip
# starts and ends exactly on the idle pose - plus absolute feet (ankle x, y, z, pitch, toe, yaw), sword frames in
# armature space and the elbow pole. Channels are interpolated with monotone cubics (no overshoot).
SPINE_W = (('Spine', 0.30), ('Spine1', 0.35), ('Spine2', 0.35))
READY = run_channels(0.0)
apply_body(READY)
S_READY = READY['sword'](chest())
S_READY_C = chest().inverted() @ S_READY
R_FEET = {s: READY['feet'][s] for s in ('Left', 'Right')}


def planted(side, x, y, yaw=0.0):
    return (x, y, A.FZ, 0.0, 0.0, yaw)


def on_ball(side, x, y, pitch, yaw=0.0):
    """Heel raised by pitch about the ball of a foot whose flat ankle would be at (x, y)."""
    g = A.LEG[side]
    flat = Vector((x, y, A.FZ))
    ball = flat + rz(yaw) @ g['to_ball']
    a = ball + (rz(yaw) @ rx(pitch)) @ (-g['to_ball'])
    return (a.x, a.y, a.z, pitch, 0.0, yaw)


def ready_foot(side):
    a, pitch, toe, yaw, _ = R_FEET[side]
    return (a.x, a.y, a.z, pitch, toe, yaw)


def sw(grip, tip, flat):
    return sword_frame(Vector(tip), Vector(flat), Vector(grip))


def swing_dirs(a, via, b, n):
    """n+1 tip directions turning from a through via to b about one axis (the swing plane normal)."""
    a, via, b = Vector(a).normalized(), Vector(via).normalized(), Vector(b).normalized()
    ax = a.cross(via).normalized()
    total = math.atan2(a.cross(b).dot(ax), a.dot(b)) % (2 * math.pi)
    end = Quaternion(ax, total) @ a
    corr = end.rotation_difference(b)
    return [Quaternion().slerp(corr, i / n) @ (Quaternion(ax, total * i / n) @ a) for i in range(n + 1)], ax


def interp_frames(keys, t):
    """Sword frame at time t from [(frame, Matrix)]: position by monotone cubic per axis, rotation by slerp
    along a monotone key index (keys must be dense enough to describe the arc)."""
    fs = [k[0] for k in keys]
    s = mono([(f, i) for i, f in enumerate(fs)], t)
    pos = Vector([mono([(f, m.translation[c]) for f, m in keys], t) for c in range(3)])
    i = int(clamp(math.floor(s), 0, len(keys) - 2)); u = clamp(s - i, 0.0, 1.0)
    qa, qb = keys[i][1].to_quaternion(), keys[i + 1][1].to_quaternion()
    if qa.dot(qb) < 0:
        qb.negate()
    m = qa.slerp(qb, u).to_matrix().to_4x4(); m.translation = pos
    return m


def attack_channels(spec, f):
    K = spec['keys']

    def c(name):
        return mono(K[name], f) if name in K else 0.0
    B = dict(READY)
    B['off'] = READY['off'] + Vector((c('hx'), c('hy'), c('hz')))
    B['hips'] = E(c('hyaw'), c('hroll'), c('hpitch')) @ READY['hips']
    bones = dict(READY['bones'])
    tw, bend, lat = c('tw'), c('bend'), c('lat')
    for n, w in SPINE_W:
        bones[n] = E(tw * w, lat * w, bend * w) @ bones[n]
    look_y = -0.35 * (tw + c('hyaw')) + c('nyaw')
    look_p = -0.40 * (bend + c('hpitch')) + c('npitch')
    for n in ('Neck', 'Head'):
        bones[n] = E(look_y * 0.5, 0, look_p * 0.5) @ bones[n]
    bones['RightShoulder'] = E(c('rshf'), c('rsh'), 0) @ bones['RightShoulder']
    bones['LeftShoulder'] = E(-c('lshf'), -c('lsh'), 0) @ bones['LeftShoulder']
    bones['LeftArm'] = E(c('la_y'), c('la_a'), c('la_p')) @ bones['LeftArm']
    bones['LeftForeArm'] = E(c('lf_y'), 0, c('lf_p')) @ bones['LeftForeArm']
    bones['LeftHand'] = E(0, 0, c('lh_p') - 0.75 * (c('la_p') + c('lf_p'))) @ bones['LeftHand']   # shield stays upright
    # second layer (Die): offsets found by the DieSearch tool on top of the channels above
    bones['LeftArm'] = E(c('la2_y'), c('la2_a'), c('la2_p')) @ bones['LeftArm']
    bones['LeftForeArm'] = E(c('lf2_y'), c('lf2_a'), c('lf2_p')) @ bones['LeftForeArm']
    bones['LeftHand'] = E(c('lh2_y'), c('lh2_a'), c('lh2_p')) @ bones['LeftHand']
    B['bones'] = bones
    feet = {}
    for side, tag in (('Left', 'L'), ('Right', 'R')):
        ks = K.get(tag, [])
        ks = [(0, ready_foot(side))] + ks + ([(spec['frames'], ready_foot(side))] if spec.get('end_ready', True) else [])
        v = [mono([(k[0], k[1][i]) for k in ks], f) for i in range(6)]
        r_k = R_FEET[side][4]
        feet[side] = (Vector(v[:3]), v[3], v[4], v[5], r_k + c('k' + tag))
    B['feet'] = feet
    end = spec.get('end_ready', True)
    skeys = [(0, S_READY_C)] + spec['sword'] + ([(spec['frames'], S_READY_C)] if end else [])
    S = interp_frames(skeys, f)
    B['sword'] = lambda C, S=S: C @ S                  # sword keys live in the chest frame
    pk = [(0, R_POLE)] + spec['pole'] + ([(spec['frames'], R_POLE)] if end else [])
    B['pole'] = Vector([mono([(k[0], k[1][i]) for k in pk], f) for i in range(3)])
    B['coat'] = (READY['coat'][0] + c('drag'), READY['coat'][1] + c('flare'))
    return B


def attack_pose(spec, f):
    apply_body(attack_channels(spec, f))


def attack_coat(spec, f, now, lag):
    solve_coat(now, lag, *attack_channels(spec, f)['coat'])


def keys(*pairs):
    return list(pairs)


# ---- the sword arm as a lever. The fist holds the blade at ~119 deg to the forearm (rest grip), edge on the
# finger side. Keeping that angle through a swing (blade and arm turning together about the shoulder) keeps the
# wrist straight. A key gives the blade angle alpha in a swing plane (normal ax; alpha 0 = blade pointing back,
# 90 = up, 180 = forward), the shoulder-to-grip reach and how far the plane sits outside the shoulder; the result
# is a sword frame in the chest frame with the edge leading toward increasing alpha.
SH_R = REST['RightArm'].translation.copy()
GRIP_ANGLE = 112          # a little under the rest 119: a slight ulnar bend, so the blade reads as aimed forward


def lever(alpha, reach, ax=(1, 0, 0), out=0.15, dev=0.0):
    ax = Vector(ax).normalized()
    yp = Vector((0, 1, 0)); yp = (yp - yp.dot(ax) * ax).normalized()
    zp = ax.cross(yp)
    a, g = D(alpha), D(alpha + GRIP_ANGLE - dev)
    d = math.cos(a) * yp + math.sin(a) * zp
    arm = math.cos(g) * yp + math.sin(g) * zp
    return sword_frame(d, -ax, SH_R + Vector((-out, 0, 0)) + arm * reach)


def lifted(side, x, y, lift, pitch=0.0, yaw=0.0):
    return (x, y, A.FZ + lift, pitch, pitch * 0.5, yaw)


# ---- Attack1: overhead cleave. Plant both feet, raise the sword back over the right shoulder while the trunk
# turns right, then bring blade and arm down together in front as the hips drop into a lunge.
AX1 = (1.0, 0.0, -0.18)            # swing plane leaning a little: the cut travels slightly to the left
ATTACK1 = dict(frames=36, hit=16, keys=dict(
    hyaw=keys((0, 0), (11, -18), (16, 12), (19, 14), (24, 11), (36, 0)),
    tw=keys((0, 0), (11, -32), (16, 24), (19, 28), (24, 22), (36, 0)),
    bend=keys((0, 0), (11, -10), (16, 40), (19, 46), (24, 41), (36, 0)),
    hz=keys((0, 0), (11, 0.04), (16, -0.18), (19, -0.22), (24, -0.19), (36, 0)),
    hy=keys((0, 0), (11, 0.05), (16, -0.22), (19, -0.28), (24, -0.24), (36, 0)),
    rsh=keys((0, 0), (11, 16), (16, -6), (36, 0)),
    la_p=keys((0, 0), (11, -16), (16, 20), (19, 22), (24, 18), (36, 0)),
    la_a=keys((0, 0), (11, 0), (16, -30), (19, -32), (24, -28), (36, 0)),
    lf_p=keys((0, 0), (11, -18), (16, 12), (36, 0)),
    drag=keys((0, 0), (11, -8), (16, 8), (20, 6), (36, 0)),
    L=[(7, planted('Left', 0.12, -0.36)), (11, planted('Left', 0.12, -0.36)), (13, lifted('Left', 0.12, -0.46, 0.06)),
       (15, planted('Left', 0.13, -0.58)), (28, planted('Left', 0.13, -0.58)), (32, lifted('Left', 0.12, -0.46, 0.05))],
    R=[(6, planted('Right', -0.24, 0.16)), (13, planted('Right', -0.24, 0.16)), (17, on_ball('Right', -0.24, 0.16, 30)),
       (24, on_ball('Right', -0.24, 0.16, 26)), (31, planted('Right', -0.24, 0.16))],
# the arm whips out straight (reach ~ arm length) with the wrist snapping (dev) so the blade follows the arm
), sword=[(5, lever(55, 0.47, AX1)), (8, lever(28, 0.48, AX1)), (11, lever(4, 0.48, AX1)), (12.5, lever(22, 0.53, AX1)),
          (13.5, lever(50, 0.57, AX1, dev=8)), (14.5, lever(85, 0.585, AX1, dev=18)), (15.5, lever(120, 0.585, AX1, dev=26)),
          (16.3, lever(139, 0.585, AX1, dev=32)), (17, lever(143, 0.585, AX1, dev=32)), (19, lever(146, 0.585, AX1, dev=39)),
          (23, lever(150, 0.58, AX1, dev=41)), (29, lever(135, 0.52, AX1, dev=10))],
   pole=[(11, Vector((-0.8, 0.2, -0.3))), (15, Vector((-0.6, 0.3, -0.6))), (17, Vector((-0.5, 0.5, -0.6))),
         (23, Vector((-0.5, 0.5, -0.6)))])

# ---- Attack2: horizontal sweep. Turn right and draw the sword back along the right side, step the left foot out
# toward the left-front, then unwind hips and trunk to carry the blade across the front from right to left at
# waist height. The swing plane dips forward so the blade cuts low.
AX2 = (0.0, -0.30, 1.0)
ATTACK2 = dict(frames=38, hit=15, keys=dict(
    hyaw=keys((0, 0), (9, -28), (12, -22), (16, 26), (20, 29), (24, 27), (38, 0)),
    tw=keys((0, 0), (9, -38), (12, -32), (16, 34), (20, 39), (24, 36), (38, 0)),
    bend=keys((0, 0), (9, 8), (16, 16), (22, 16), (38, 0)),
    lat=keys((0, 0), (9, -6), (16, 8), (38, 0)),
    hz=keys((0, 0), (9, -0.04), (12, -0.07), (16, -0.12), (22, -0.12), (38, 0)),
    hx=keys((0, 0), (9, -0.04), (16, 0.07), (22, 0.07), (38, 0)),
    hy=keys((0, 0), (9, 0.04), (16, -0.11), (22, -0.11), (38, 0)),
    rshf=keys((0, 0), (9, -8), (16, 12), (22, 12), (38, 0)),
    la_p=keys((0, 0), (9, -16), (16, 18), (22, 16), (38, 0)),
    la_a=keys((0, 0), (9, -8), (16, -34), (22, -30), (38, 0)),
    lf_p=keys((0, 0), (9, -14), (16, 8), (38, 0)),
    drag=keys((0, 0), (9, -5), (16, 8), (22, 6), (38, 0)),
    flare=keys((0, 0), (14, 0), (17, 8), (24, 4), (38, 0)),
    L=[(5, planted('Left', 0.12, -0.36)), (9, planted('Left', 0.12, -0.36)),
       (11, (0.18, -0.45, A.FZ + 0.09, -4.0, -4.0, 12.0)), (13, planted('Left', 0.24, -0.54, 18)),
       (30, planted('Left', 0.24, -0.54, 18)), (33, (0.18, -0.45, A.FZ + 0.05, 0.0, 0.0, 8.0))],
    R=[(5, planted('Right', -0.24, 0.12)), (12, planted('Right', -0.24, 0.12)),
       (16, on_ball('Right', -0.24, 0.12, 26, 24)), (24, on_ball('Right', -0.24, 0.12, 22, 24)),
       (31, planted('Right', -0.24, 0.12))],
), sword=[(5, lever(50, 0.50, AX2, out=0.08, dev=35)), (9, lever(4, 0.50, AX2, out=0.08, dev=35)),
          (12, lever(24, 0.52, AX2, out=0.08, dev=35)), (13, lever(56, 0.55, AX2, out=0.08, dev=35)),
          (14, lever(96, 0.57, AX2, out=0.08, dev=35)), (15, lever(132, 0.58, AX2, out=0.06, dev=35)),
          (16, lever(156, 0.58, AX2, out=0.05, dev=35)), (18, lever(166, 0.58, AX2, out=0.05, dev=35)),
          (23, lever(164, 0.57, AX2, out=0.05, dev=35)), (30, lever(112, 0.52, (1, 0, 0), out=0.12))],
   pole=[(9, Vector((-0.6, 0.6, -0.5))), (13, Vector((-0.5, 0.4, -0.75))), (16, Vector((0.0, 0.3, -1.0))),
         (23, Vector((0.0, 0.3, -1.0)))])

# ---- Attack3: leaping slam. Crouch, spring up and forward with the sword drawn back over the head, then land
# in a deep lunge and drive the blade down so its point strikes the ground in front; step back to the idle.
# The slam bends the wrist (dev 40) so the point can reach the ground while the arm still hangs in front.
AX3 = (1.0, 0.0, 0.08)


ATTACK3 = dict(frames=46, hit=22, keys=dict(
    hz=keys((0, 0), (5, -0.10), (9, -0.24), (12, -0.10), (14, 0.06), (17, 0.24), (20, 0.06), (22, -0.30), (24, -0.35),
            (31, -0.33), (38, -0.10), (46, 0)),
    hy=keys((0, 0), (9, 0.04), (17, -0.16), (22, -0.34), (31, -0.34), (39, -0.08), (46, 0)),
    hpitch=keys((0, 0), (9, 12), (14, 2), (17, -4), (22, 14), (31, 13), (46, 0)),
    bend=keys((0, 0), (9, 16), (13, 4), (17, -12), (20, 10), (22, 42), (25, 44), (31, 40), (39, 8), (46, 0)),
    tw=keys((0, 0), (9, -8), (17, -8), (22, 6), (31, 5), (46, 0)),
    rsh=keys((0, 0), (17, 14), (22, -6), (31, -5), (46, 0)),
    la_p=keys((0, 0), (9, -10), (17, -6), (22, -24), (31, -22), (46, 0)),
    la_a=keys((0, 0), (9, -6), (17, -24), (21, -12), (31, -12), (46, 0)),
    lf_p=keys((0, 0), (17, 10), (22, -10), (46, 0)),
    drag=keys((0, 0), (9, -4), (17, -8), (21, 10), (24, 6), (31, 3), (46, 0)),
    flare=keys((0, 0), (13, 0), (17, 4), (21, 12), (24, 6), (31, 3), (46, 0)),
    L=[(6, planted('Left', 0.13, -0.36)), (11, planted('Left', 0.13, -0.36)), (13, on_ball('Left', 0.13, -0.36, 30)),
       (16, lifted('Left', 0.14, -0.48, 0.34, 20)), (19, lifted('Left', 0.14, -0.62, 0.16, 4)),
       (21, planted('Left', 0.15, -0.72)), (33, planted('Left', 0.15, -0.72)),
       (36, lifted('Left', 0.13, -0.56, 0.09)), (39, planted('Left', 0.12, -0.40))],
    R=[(6, planted('Right', -0.24, 0.10)), (11, planted('Right', -0.24, 0.10)), (13, on_ball('Right', -0.24, 0.10, 36)),
       (16, lifted('Right', -0.24, 0.02, 0.40, 30)), (19, lifted('Right', -0.24, -0.06, 0.18, 12)),
       (21, on_ball('Right', -0.24, -0.02, 30)), (32, on_ball('Right', -0.24, -0.02, 28)),
       (35, lifted('Right', -0.24, 0.06, 0.09, 6)), (38, planted('Right', -0.24, 0.12))],
), sword=[(9, lever(58, 0.47, AX3)), (13, lever(30, 0.49, AX3)), (17, lever(2, 0.50, AX3)), (19, lever(40, 0.52, AX3)),
          (20, lever(94, 0.54, AX3, dev=10)), (21, lever(126, 0.56, AX3, dev=26)), (22, lever(130, 0.56, AX3, dev=40)),
          (31, lever(127, 0.55, AX3, dev=40)), (37, lever(118, 0.52, AX3, dev=20)), (42, lever(108, 0.50, AX3))],
   pole=[(9, Vector((-0.8, 0.3, -0.4))), (17, Vector((-0.8, 0.2, -0.2))), (22, Vector((-0.5, 0.5, -0.6))),
         (31, Vector((-0.5, 0.5, -0.6)))])

ATTACKS = {'Attack1': ATTACK1, 'Attack2': ATTACK2, 'Attack3': ATTACK3}


# ================================================================ Die
# Struck: recoil back a step, the sword slips out of the hand, the knees buckle onto the ground, a moment on the
# knees, then the body pitches forward face down. The right hand keeps following a (now empty) grip path; the
# sword itself falls on its own as a rigid body and comes to rest flat on the ground at the right-front.
DIE = dict(frames=80, end_ready=False, release=9, keys=dict(
    hy=keys((0, 0), (4, 0.08), (10, 0.06), (20, -0.02), (30, -0.05), (44, -0.30), (48, -0.32), (80, -0.32)),
    hz=keys((0, 0), (4, -0.02), (10, -0.10), (16, -0.28), (20, -0.42), (23, -0.39), (30, -0.42), (40, -0.55),
            (45, -0.625), (48, -0.60), (52, -0.615), (80, -0.615)),
    hpitch=keys((0, 0), (4, -8), (10, 0), (20, 8), (30, 14), (40, 50), (45, 80), (48, 76), (52, 79), (80, 79)),
    bend=keys((0, 0), (4, -14), (10, 6), (20, 14), (28, 22), (40, 10), (45, 2), (80, 0)),
    tw=keys((0, 0), (4, 8), (12, -4), (24, -6), (45, 0), (80, 0)),
    lat=keys((0, 0), (4, -4), (24, 6), (45, 8), (80, 8)),
    hroll=keys((0, 0), (24, 4), (45, 6), (80, 6)),
    npitch=keys((0, 0), (4, -18), (10, -4), (24, 22), (40, 30), (45, 30), (80, 32)),
    nyaw=keys((0, 0), (24, 0), (45, 35), (80, 40)),
    la_p=keys((0, 0), (4, 6), (20, 14), (30, 10), (45, -40), (80, -40)),
    la_a=keys((0, 0), (4, -20), (20, -8), (30, -10), (45, -45), (80, -45)),
    lf_p=keys((0, 0), (4, 10), (20, 20), (45, 0), (80, 0)),
    # the coat swings back with the drop to the knee (not after it), then settles
    drag=keys((0, 0), (4, -4), (10, 6), (16, 12), (22, 9), (30, 7), (40, 10), (46, 4), (80, 2)),
    flare=keys((0, 0), (12, 5), (20, 6), (45, 8), (80, 6)),
    # shield arm: planted shield beside the knee while kneeling, then flat on the ground (DieSearch 26 L kneel /
    # 80 L lie); right arm hangs limp after letting go of the sword, then rests on the ground (DieSearch 80 R lie)
    la2_y=keys((0, 0), (12, 0), (20, 20), (30, 20), (45, 28), (80, 28)),
    la2_a=keys((0, 0), (12, 0), (20, -25), (30, -25), (45, 7), (80, 7)),
    la2_p=keys((0, 0), (12, 0), (20, -23), (30, -23), (45, -7), (80, -7)),
    lf2_y=keys((0, 0), (12, 0), (20, -10), (30, -10), (45, 35), (80, 35)),
    lf2_a=keys((0, 0), (12, 0), (20, 1), (30, 1), (45, 1), (80, 1)),
    lf2_p=keys((0, 0), (12, 0), (20, 3), (30, 3), (45, -12), (80, -12)),
    lh2_y=keys((0, 0), (12, 0), (20, -1), (30, -1), (45, 5), (80, 5)),
    lh2_a=keys((0, 0), (12, 0), (20, 21), (30, 21), (45, -51), (80, -51)),
    lh2_p=keys((0, 0), (12, 0), (20, -10), (30, -10), (45, -19), (80, -19)),
    ra_y=keys((9, 0), (32, 0), (45, -22), (80, -22)),
    ra_a=keys((9, 0), (20, 4), (32, 4), (45, 7), (80, 7)),
    ra_p=keys((9, 0), (20, 6), (32, 6), (45, 19), (80, 19)),
    L=[(4, planted('Left', 0.12, -0.30)), (11, planted('Left', 0.12, -0.30)), (16, lifted('Left', 0.13, -0.05, 0.10, 20)),
       (20, on_ball('Left', 0.14, 0.45, 60)), (32, on_ball('Left', 0.14, 0.45, 60)), (46, on_ball('Left', 0.16, 0.48, 85)),
       (80, on_ball('Left', 0.16, 0.48, 85))],
    R=[(3, lifted('Right', -0.23, 0.22, 0.08, 10)), (6, planted('Right', -0.24, 0.30)), (12, planted('Right', -0.24, 0.30)),
       (20, on_ball('Right', -0.26, 0.46, 60)), (32, on_ball('Right', -0.26, 0.46, 60)), (46, on_ball('Right', -0.28, 0.50, 85)),
       (80, on_ball('Right', -0.28, 0.50, 85))],
), sword=[(4, lever(70, 0.50)), (9, lever(95, 0.50)), (14, lever(150, 0.48)), (24, lever(158, 0.46)),
          (40, lever(120, 0.50)), (45, lever(100, 0.52)), (80, lever(100, 0.52))],
   pole=[(4, Vector((-0.8, 0.3, -0.4))), (24, Vector((-0.8, 0.3, -0.4))), (45, Vector((-0.6, 0.0, -0.8)))])

SWORD_LOCAL_PTS = [v.co.copy() for v in sword.data.vertices][::3]


def sword_min_z(S):
    return min((S @ p).z for p in SWORD_LOCAL_PTS)


def plan_sword_fall(S_rel, f_rel, n):
    """Rigid sword frames from the release on: tumble down onto the ground at the right-front (tip first), lie
    flat, one small bounce. Never below the floor."""
    q0 = S_rel.to_quaternion()
    p0 = S_rel.translation.copy()
    final = sword_frame(Vector((-0.30, -0.95, 0.0)), Vector((0, 0, 1)), Vector((-0.82, -0.35, 0.0)))
    final.translation.z -= sword_min_z(final)
    qf = final.to_quaternion()
    if q0.dot(qf) < 0:
        qf.negate()
    land = f_rel + 13
    out = {}
    for f in range(f_rel, n + 1):
        if f <= land:
            u = (f - f_rel) / (land - f_rel)
            q = q0.slerp(qf, u ** 1.4)
            pos = p0.lerp(final.translation, u)
            pos.z = p0.z + (final.translation.z - p0.z) * u * u + 0.10 * u * (1 - u)   # small toss, then gravity
        else:
            v = min(1.0, (f - land) / 8)
            b = math.sin(math.pi * v) * (1 - v)
            blade = final.to_3x3() @ Vector((0, 0, 1))
            q = Quaternion(blade, D(9 * b)) @ qf
            pos = final.translation + Vector((0, 0, 0.05 * b))
        m = q.to_matrix().to_4x4(); m.translation = pos
        m.translation.z += max(0.0, -sword_min_z(m))
        out[f] = m
    return out


SW_FALL = {}
REL_ARM = {}
R_ARM = ('RightArm', 'RightForeArm', 'RightHand')


def limp_right_arm(K, f):
    """After the release the right arm is posed by FK offsets (ra_*, rf_*, rh_p) on top of the pose it had
    when it let go, so it simply follows the body down."""
    c = lambda n: mono(K[n], f) if n in K else 0.0
    offs = {'RightArm': E(c('ra_y'), c('ra_a'), c('ra_p')), 'RightForeArm': E(c('rf_y'), c('rf_a'), c('rf_p')),
            'RightHand': E(c('rh_y'), c('rh_a'), c('rh_p'))}
    for n in R_ARM:
        r = REST[n].to_quaternion()
        pbs[n].location = REL_ARM[n][1]
        pbs[n].rotation_quaternion = r.inverted() @ offs[n] @ r @ REL_ARM[n][0]
    update()


def die_pose(f):
    rel = DIE['release']
    if f >= rel and not REL_ARM:
        apply_body(attack_channels(DIE, rel))
        for n in R_ARM:
            REL_ARM[n] = (pbs[n].rotation_quaternion.copy(), pbs[n].location.copy())
        SW_FALL.update(plan_sword_fall(attack_channels(DIE, rel)['sword'](chest()), rel, DIE['frames']))
    apply_body(attack_channels(DIE, f))
    if f >= rel:
        limp_right_arm(DIE['keys'], f)
        pbs['Weapon'].matrix = SW_FALL[f] @ SWORD_TO_BONE.inverted()   # world-placed: it no longer follows the hand
        update()


def die_coat(f, now, lag):
    solve_coat(now, lag, *attack_channels(DIE, f)['coat'])


if ONLY and 'DieSearch' in ONLY:
    # Find arm channel values for a Die frame: no arm / shield point under the floor or inside the torso,
    # resting on the ground (mode 'lie') or planted shield beside the knee (mode 'kneel').
    import numpy as np, random
    random.seed(3)
    names = [g.name for g in body.vertex_groups]
    lab = A._labels()
    dom = [names[max(v.groups, key=lambda g: g.weight).group] if v.groups else '' for v in body.data.vertices]
    rest_co = [body.matrix_world @ v.co for v in body.data.vertices]
    frame_no, side, mode = int(args[2]), args[3], args[4]
    pre = 'Left' if side == 'L' else 'Right'
    chainb = (pre + 'Arm', pre + 'ForeArm', pre + 'Hand')
    pts = {n: [] for n in chainb}; shield = []
    for i, d in enumerate(dom):
        if lab[i] == 2 and side == 'L':
            shield.append(REST['LeftHand'].inverted() @ rest_co[i])
        elif d in chainb:
            pts[d].append(REST[d].inverted() @ rest_co[i])
    pts = {n: v[::4] for n, v in pts.items()}
    shield = shield[::1]
    if shield:
        sa = np.array([p[:] for p in shield]); sa -= sa.mean(0)
        SN = Vector(np.linalg.svd(sa)[2][2])           # shield plane normal in the hand frame
    die_pose(frame_no)
    base = {n: (pbs[n].rotation_quaternion.copy(), pbs[n].location.copy()) for n in chainb}
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    excl = set(chainb) | {pre + 'Shoulder'}
    tors = [ev.vertices[i].co.copy() for i, d in enumerate(dom) if d not in excl and lab[i] != 2 and not d.startswith('Skirt')
            and not d.startswith(('LeftArm', 'LeftFore', 'LeftHand', 'RightArm', 'RightFore', 'RightHand'))]
    kd = kdtree.KDTree(len(tors))
    for i, p in enumerate(tors):
        kd.insert(p, i)
    kd.balance()

    def pose(x):
        offs = {chainb[0]: E(x[0], x[1], x[2]), chainb[1]: E(x[3], 0, x[4]), chainb[2]: E(0, x[6], x[5])}
        for n in chainb:
            r = REST[n].to_quaternion()
            pbs[n].location = base[n][1]
            pbs[n].rotation_quaternion = r.inverted() @ offs[n] @ r @ base[n][0]
        update()

    def cost(x, verbose=False):
        pose(x)
        P = [pbs[n].matrix @ p for n in chainb for p in pts[n]]
        S = [pbs['LeftHand'].matrix @ p for p in shield]
        allp = P + S
        pen = sum(max(0.0, 0.012 - p.z) for p in allp) * 40
        inside = sum(max(0.0, 0.05 - kd.find(p)[2]) for p in allp[::2]) * 25
        c = pen + inside + 0.0004 * sum(v * v for v in x)
        low_arm = min(p.z for p in P)
        if mode == 'lie':
            c += 6 * max(0.0, low_arm - 0.03)
            if S:
                n_w = (pbs['LeftHand'].matrix.to_3x3() @ SN).normalized()
                c += 3 * (1 - abs(n_w.z)) + 6 * max(0.0, min(p.z for p in S) - 0.03)
        else:  # kneel: shield resting planted on its tip, kept upright
            if S:
                n_w = (pbs['LeftHand'].matrix.to_3x3() @ SN).normalized()
                c += 2 * abs(n_w.z) + 6 * abs(min(p.z for p in S) - 0.015)
        if verbose:
            print('  pen %.3f inside %.3f low_arm %.3f shield_low %s' % (pen, inside, low_arm,
                  '%.3f n.z %.2f' % (min(p.z for p in S), n_w.z) if S else '-'))
        return c

    x0 = [0.0] * 7
    best = (cost(x0), x0)
    print('START', round(best[0], 3)); cost(x0, True)
    for _ in range(500):
        x = [random.uniform(-110, 110), random.uniform(-90, 90), random.uniform(-150, 90), random.uniform(-90, 90),
             random.uniform(-110, 30), random.uniform(-60, 60), random.uniform(-40, 40)]
        cst = cost(x)
        if cst < best[0]:
            best = (cst, x)
    for step in (20, 10, 5, 2, 1):
        improved = True
        while improved:
            improved = False
            for i in range(7):
                for sg in (-1, 1):
                    x = list(best[1]); x[i] += sg * step
                    cst = cost(x)
                    if cst < best[0] - 1e-5:
                        best = (cst, x); improved = True
    print('BEST', round(best[0], 3), [round(v, 1) for v in best[1]]); cost(best[1], True)
    K = DIE['keys']
    cv = lambda n: mono(K[n], frame_no) if n in K else 0.0
    x = best[1]
    chn = (('la2', 'lf2', 'lh2') if side == 'L' else ('ra', 'rf', 'rh'))
    for ch, q in zip(chn, (E(x[0], x[1], x[2]), E(x[3], 0, x[4]), E(0, x[6], x[5]))):
        tot = (q @ E(cv(ch + '_y'), cv(ch + '_a'), cv(ch + '_p'))).to_euler('XYZ')
        print('ABS %s_y=%.0f %s_a=%.0f %s_p=%.0f' % (ch, math.degrees(tot.z), ch, math.degrees(tot.y), ch, math.degrees(tot.x)))
    raise SystemExit(0)


# ================================================================ bake + export


WALK_CAPS = []


def bake(name, n, pose_fn, coat_fn, cyclic):
    caps = []
    for f in range(n + 1):
        pose_fn(f)
        caps.append(capture())
    if name == 'Walk':
        WALK_CAPS[:] = caps[:n]
    for k_ in STATS:
        STATS[k_] = []
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    prev = {}
    qa = []
    for f in range(n + 1):
        sc.frame_set(f)
        pose_fn(f)
        if cyclic:
            lag = [caps[(f - k) % n] for k in (1, 2, 3)]
        else:                     # before frame 0 the coat still carries the run (Walk frame 0 is where we start)
            lag = [caps[f - k] if f - k >= 0 else WALK_CAPS[(f - k) % len(WALK_CAPS)] for k in (1, 2, 3)]
        coat_fn(f, caps[f], lag)
        for pb in pbs:
            q = pb.rotation_quaternion.copy()
            if pb.name in prev and prev[pb.name].dot(q) < 0:
                q.negate()
            pb.rotation_quaternion = q
            prev[pb.name] = q
            pb.keyframe_insert('rotation_quaternion', frame=f)
            pb.keyframe_insert('location', frame=f)
        update()
        qa.append(clearances())
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, n
    act.use_cyclic = cyclic
    act.use_fake_user = True
    am, lm = STATS['arm'] or [0], STATS['leg'] or [0]
    col = list(zip(*qa))
    wr = STATS['wrist'][-(n + 1):]
    print(f'CLIP {name} frames {n + 1} ARM_MISS_MAX {max(am):.3f} at f{am.index(max(am))} LEG_MISS_MAX {max(lm):.3f}'
          f' WRIST_MAX {max(wr):.0f} at f{wr.index(max(wr))}')
    print('  ARM_MISS', [round(v, 3) for v in am[-(n + 1):]])
    print('  WRIST', [round(v) for v in wr])
    for lbl, vals in zip(('SHIELD_LEG_MIN', 'SWORD_BODY_MIN', 'SWORD_Z_MIN', 'TOE_Z_MIN', 'BODY_Z_MIN', 'SHIELD_Z_MIN'), col):
        print(f'  {lbl} {min(vals):.3f} at f{vals.index(min(vals))}', [round(v, 2) for v in vals])
    print('  SWORD_CLOSEST (point, dist from grip)', A.WHERE[-(n + 1):][::4])
    return act


rig.animation_data_create()
CLIPS = {}
walk = bake('Walk', T, run_pose, run_coat, True)
CLIPS['Walk'] = {'frames': T, 'speed': SPEED}
for name, spec in ATTACKS.items():
    if ONLY and name not in ONLY:
        continue
    bake(name, spec['frames'], lambda f, spec=spec: attack_pose(spec, f),
         lambda f, now, lag, spec=spec: attack_coat(spec, f, now, lag), False)
    CLIPS[name] = {'frames': spec['frames'], 'speed': 0.0}

if not ONLY or 'Die' in ONLY:
    bake('Die', DIE['frames'], die_pose, die_coat, False)
    CLIPS['Die'] = {'frames': DIE['frames'], 'speed': 0.0}
rig.animation_data.action = walk
rig.animation_data.action_slot = walk.slots[0]
sc.frame_start, sc.frame_end = 0, T - 1
(OUT / 'params.json').write_text(json.dumps({'clips': CLIPS}))
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / 'boss15.blend'))
bpy.ops.object.select_all(action='DESELECT')
for o in (rig, body, sword):
    o.select_set(True)
bpy.ops.export_scene.gltf(
    filepath=str(OUT / 'boss15.glb'), export_format='GLB', use_selection=True,
    export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=1,
    export_def_bones=False, export_skins=True, export_yup=True)
print('BUILD_OK', json.dumps({'clips': CLIPS}))

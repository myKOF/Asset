"""Shared posing helpers for the BOSS15 clips (run inside Blender on exports/boss15_rig.blend).

Armature space: metres, +X = character's left, -Y = forward, +Z = up.
Rotations given to set_local / place are about armature axes:
  rx(+) tips a bone's +Z end toward -Y (forward lean) and swings a hanging (-Z) segment's bottom backward,
  ry(+) moves +X downward, rz(+) turns +X toward +Y (the left side goes back).
"""
import bpy, math, json
import numpy as np
from mathutils import Vector, Quaternion, Matrix, kdtree
import rigdef as R

D = math.radians
sc = bpy.context.scene
rig = bpy.data.objects['BOSS15_Armature']
body = bpy.data.objects['BOSS15_Body']
sword = bpy.data.objects['BOSS15_Sword']
arm_data = rig.data
pbs = rig.pose.bones
REST = {b.name: b.matrix_local.copy() for b in arm_data.bones}
for _pb in pbs:
    _pb.rotation_mode = 'QUATERNION'
SWORD_TO_BONE = Matrix.Rotation(D(-90), 4, 'X')        # same as build_rig.py: sword +Z (tip) -> bone +Y
WREL = REST['RightHand'].inverted() @ REST['Weapon']    # weapon socket in the right hand's frame
CHAIN_J = {int(a): [Vector(p) for p in pts] for a, pts in json.loads(rig['chain_joints']).items()}
SWORD_LEN = 1.13


def rx(a): return Quaternion((1, 0, 0), D(a))
def ry(a): return Quaternion((0, 1, 0), D(a))
def rz(a): return Quaternion((0, 0, 1), D(a))
def cyc(p, off=0.0, k=1): return math.cos(2 * math.pi * k * (p - off))
def smooth(u): return u * u * (3 - 2 * u)
def clamp(v, a, b): return max(a, min(b, v))


def reset():
    for pb in pbs:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = Quaternion()
        pb.scale = (1, 1, 1)


def update():
    bpy.context.view_layer.update()


def set_local(name, q_arm):
    """Rotate a bone about armature-space axes measured in its rest frame (FK; children follow)."""
    r = REST[name].to_quaternion()
    pbs[name].rotation_quaternion = r.inverted() @ q_arm @ r


def set_hips(off, q):
    pbs['Hips'].location = REST['Hips'].to_3x3().inverted() @ off
    set_local('Hips', q)


def aim(name, direction):
    rd = (REST[name].to_3x3() @ Vector((0, 1, 0))).normalized()
    return rd.rotation_difference(direction.normalized())


def aim_twist(name, direction, ref_x):
    """aim() plus a roll about the new bone axis so the bone's X axis lies as close as possible to ref_x."""
    q = aim(name, direction)
    d = direction.normalized()
    cur = q @ (REST[name].to_3x3() @ Vector((1, 0, 0)))
    want = ref_x - ref_x.dot(d) * d
    if want.length < 1e-6:
        return q
    want.normalize()
    ang = math.atan2(cur.cross(want).dot(d), cur.dot(want))
    return Quaternion(d, ang) @ q


def place(name, head, q):
    """Pose a bone in armature space: rest orientation turned by q, head at `head`."""
    m = (q @ REST[name].to_quaternion()).to_matrix().to_4x4()
    m.translation = head
    pbs[name].matrix = m
    update()


def two_bone(H, T_, L1, L2, pole):
    d_vec = T_ - H
    d = max(abs(L1 - L2) * 1.01, min(d_vec.length, (L1 + L2) * 0.999))
    u = d_vec.normalized()
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, L1 * L1 - a * a))
    pp = (pole - pole.dot(u) * u).normalized()
    return H + a * u + h * pp, H + d * u


def frame(x, z, origin):
    """4x4 with columns X, Y = Z x X, Z (orthonormalised) at origin."""
    z = z.normalized(); x = (x - x.dot(z) * z).normalized(); y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4(); m.translation = origin
    return m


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


def hermite_path(knots, m_start, m_end, u):
    """Piecewise cubic through (u_i, value_i) with Catmull-Rom inner tangents and given end tangents."""
    us = [k[0] for k in knots]; vs = [k[1] for k in knots]
    ms = [m_start] + [(vs[i + 1] - vs[i - 1]) / (us[i + 1] - us[i - 1]) for i in range(1, len(knots) - 1)] + [m_end]
    i = max(j for j in range(len(knots) - 1) if us[j] <= u)
    h = us[i + 1] - us[i]; s = (u - us[i]) / h
    h00, h10, h01, h11 = 2*s**3 - 3*s**2 + 1, s**3 - 2*s**2 + s, -2*s**3 + 3*s**2, s**3 - s**2
    return h00 * vs[i] + h10 * h * ms[i] + h01 * vs[i + 1] + h11 * h * ms[i + 1]


# ---------------------------------------------------------------- legs
LEG = {}
for _s, _sx in (('Left', 1), ('Right', -1)):
    _a = REST[_s + 'Foot'].translation.copy()
    LEG[_s] = dict(sx=_sx, ankle=_a, to_ball=REST[_s + 'ToeBase'].translation - _a,
                   to_heel=Vector((0.0, 0.055, -0.112)),
                   L1=(REST[_s + 'Leg'].translation - REST[_s + 'UpLeg'].translation).length,
                   L2=(_a - REST[_s + 'Leg'].translation).length)
FZ = LEG['Left']['ankle'].z            # flat ankle height (feet rest on the floor at z = 0)


def leg_to(side, A, pitch=0.0, toe=None, yaw=0.0, pole=None):
    """Two-bone leg IK to ankle target A; foot pitched (+ = heel up) and turned by yaw. Returns the miss."""
    g = LEG[side]
    up, low, foot, toeb = (side + n for n in ('UpLeg', 'Leg', 'Foot', 'ToeBase'))
    H = pbs[up].head.copy()
    if pole is None:
        pole = rz(yaw) @ Vector((0.12 * g['sx'], -1, 0))
    K, reached = two_bone(H, A, g['L1'], g['L2'], pole)
    place(up, H, aim(up, K - H))
    place(low, K, aim(low, reached - K))
    fq = rz(yaw) @ rx(pitch)
    place(foot, reached, fq)
    ball = reached + fq @ g['to_ball']
    place(toeb, ball, rz(yaw) @ rx(pitch if toe is None else toe))
    return (reached - A).length


def foot_on_floor(side, ball_xy, lift=0.0, pitch=0.0, yaw=0.0):
    """Ankle for a foot whose ball is at ball_xy on the floor (raised by lift), heel raised by pitch about the ball."""
    g = LEG[side]
    tb = rz(yaw) @ g['to_ball']
    ball = Vector((ball_xy[0], ball_xy[1], FZ + g['to_ball'].z + lift))
    return ball + (rz(yaw) @ rx(pitch)) @ (-g['to_ball']), ball


# ---------------------------------------------------------------- sword in the right hand
R_L1 = (REST['RightForeArm'].translation - REST['RightArm'].translation).length
R_L2 = (REST['RightHand'].translation - REST['RightForeArm'].translation).length
L_L1 = (REST['LeftForeArm'].translation - REST['LeftArm'].translation).length
L_L2 = (REST['LeftHand'].translation - REST['LeftForeArm'].translation).length


def sword_frame(tip_dir, flat_n, grip):
    """Sword object frame: +Z toward the tip, +Y = flat normal, origin = grip centre."""
    z = tip_dir.normalized()
    y = (flat_n - flat_n.dot(z) * z).normalized()
    x = y.cross(z)
    m = Matrix((x, y, z)).transposed().to_4x4(); m.translation = grip
    return m


def hold_sword(S, pole):
    """Right hand on the grip of sword frame S; the arm is solved by IK, the forearm rolls with the hand.
    Returns how far the wrist fell short."""
    Hm = S @ SWORD_TO_BONE.inverted() @ WREL.inverted()
    wrist = Hm.translation.copy()
    Sh = pbs['RightArm'].head.copy()
    # the elbow may swing around the shoulder-wrist axis: take the place that keeps the wrist least bent,
    # weighed against straying from the keyed pole (keeps the choice stable from frame to frame)
    hand_d = (Hm.to_3x3() @ Vector((0, 1, 0))).normalized()
    axis = (wrist - Sh).normalized()
    def cost(a):
        E_, W_ = two_bone(Sh, wrist, R_L1, R_L2, Quaternion(axis, D(a)) @ pole)
        return math.degrees((W_ - E_).angle(hand_d)) + 0.6 * abs(a)
    a0 = min(range(-90, 91, 6), key=cost)
    lo, hi = a0 - 6.0, a0 + 6.0
    g = (math.sqrt(5) - 1) / 2
    for _ in range(20):                           # golden section: continuous, so the elbow never pops
        m1, m2 = hi - g * (hi - lo), lo + g * (hi - lo)
        if cost(m1) < cost(m2):
            hi = m2
        else:
            lo = m1
    pole = Quaternion(axis, D((lo + hi) / 2)) @ pole
    E, W = two_bone(Sh, wrist, R_L1, R_L2, pole)
    hx = Hm.to_3x3() @ Vector((1, 0, 0))
    place('RightArm', Sh, aim_twist('RightArm', E - Sh, hx.lerp(pole, 0.5)))
    place('RightForeArm', E, aim_twist('RightForeArm', W - E, hx))
    m = Hm.copy(); m.translation = W
    pbs['RightHand'].matrix = m
    update()
    return (W - wrist).length


def shield_arm(arm_q, fore_q, hand_q=None, shoulder_q=None):
    """Left arm by FK (the shield is rigid on the hand)."""
    set_local('LeftShoulder', shoulder_q or Quaternion())
    set_local('LeftArm', arm_q)
    set_local('LeftForeArm', fore_q)
    set_local('LeftHand', hand_q or Quaternion())


# ---------------------------------------------------------------- coat chains
def _angle(p):
    return R.angle_of(p.x, p.y)


LEG_ANG = {s: _angle(REST[s + 'Leg'].translation) for s in ('Left', 'Right')}
SEG_LEN = {a: [(pts[j + 1] - pts[j]).length for j in range(3)] for a, pts in CHAIN_J.items()}
LEG_R = {'up': 0.085, 'low': 0.07}      # leg capsule radii used for the coat clearance


def _seg_closest(p, a, b):
    ab = b - a
    t = clamp((p - a).dot(ab) / max(ab.length_squared, 1e-9), 0.0, 1.0)
    return a + ab * t


def leg_capsules(src):
    """[(a, b)] axis segments of both legs from a dict of bone heads/tails."""
    out = []
    for s in ('Left', 'Right'):
        out.append((src[s + 'UpLeg'][0], src[s + 'Leg'][0]))
        out.append((src[s + 'Leg'][0], src[s + 'Foot'][0]))
    return out


REST_CAPS = leg_capsules({n: (REST[n].translation.copy(), None) for n in REST})
CLEAR = {a: [min(0.22, min((p - _seg_closest(p, ca, cb)).length for ca, cb in REST_CAPS)) for p in pts]
         for a, pts in CHAIN_J.items()}


def capture():
    """What the coat solver needs from the current body pose."""
    hips = pbs['Hips'].matrix @ REST['Hips'].inverted()
    legs = {}
    for s in ('Left', 'Right'):
        rest_d = (REST[s + 'Leg'].translation - REST[s + 'UpLeg'].translation).normalized()
        pd = (pbs[s + 'Leg'].head - pbs[s + 'UpLeg'].head).normalized()
        legs[s] = rest_d.rotation_difference(hips.to_quaternion().inverted() @ pd)   # thigh swing in hips space
    heads = {n: (pbs[n].head.copy(), pbs[n].tail.copy()) for n in
             ('LeftUpLeg', 'LeftLeg', 'LeftFoot', 'RightUpLeg', 'RightLeg', 'RightFoot')}
    return dict(hips=hips, legs=legs, caps=leg_capsules(heads))


def _coat_mesh_pts():
    """Per coat bone: the mesh points it mostly drives, each with its skin weights (the floor test uses the cloth
    itself, not just the joints: a tilted segment swings its outer surface below the bone line)."""
    names = [g.name for g in body.vertex_groups]
    out = {}
    for v in body.data.vertices:
        if not v.groups:
            continue
        g = max(v.groups, key=lambda g: g.weight)
        n = names[g.group]
        if n.startswith('Skirt'):
            tot = sum(x.weight for x in v.groups)
            out.setdefault(n, []).append((body.matrix_world @ v.co, [(names[x.group], x.weight / tot) for x in v.groups]))
    return out


COAT_PTS = _coat_mesh_pts()


def _np_pts(entries):
    bones = sorted({b for _, ws in entries for b, _ in ws})
    co = np.array([[*c, 1.0] for c, _ in entries])
    W = np.zeros((len(entries), len(bones)))
    for i, (_, ws) in enumerate(entries):
        for b, w in ws:
            W[i, bones.index(b)] += w
    return co, bones, W


COAT_NP = {n: _np_pts(e) for n, e in COAT_PTS.items()}
WL_MAX = 0.8                                 # see _skinned
LEG_CAP_R = (0.095, 0.08, 0.095, 0.08)       # thigh / shin capsule radii (order of capture()['caps'])


def _skinned(name, later=()):
    """Skinned positions (N x 3) of the cloth this bone drives; bones in `later` (the chain's next segments, not
    yet placed) are taken to follow this one."""
    out = []
    for n in (name,) + tuple(later):
        if n not in COAT_NP:
            continue
        co, bones, W = COAT_NP[n]
        P = np.zeros((len(co), 3))
        wl = np.zeros(len(co))
        for k, b in enumerate(bones):
            m = pbs[name if b in later else b].matrix @ REST[name if b in later else b].inverted()
            P += W[:, k:k + 1] * (co @ np.array(m).T)[:, :3]
            if b in later:
                wl += W[:, k]
        # points mostly driven by the later segments are theirs to fix: leave them out here, or a straight
        # continuation of the chain would lift this segment far more than the cloth needs
        out.append(P[wl <= WL_MAX])
    return np.vstack(out) if out else np.zeros((0, 3))


def _mesh_low(name, later=()):
    P = _skinned(name, later)
    return float(P[:, 2].min()) if len(P) else 9.0


def _leg_push(P, caps):
    """Mean outward direction and depth of cloth points that sink into the leg capsules (None if clear)."""
    push = np.zeros(3); depth = 0.0
    for (ca, cb), r in zip(caps, LEG_CAP_R):
        A = np.array(ca); d = np.array(cb) - A
        t = np.clip(((P - A) @ d) / max(float(d @ d), 1e-9), 0, 1)
        v = P - (A + t[:, None] * d)
        dist = np.linalg.norm(v, axis=1)
        pen = r - dist
        m = pen > 0.006
        if m.any():
            push += (v[m] / np.maximum(dist[m], 1e-6)[:, None] * pen[m][:, None]).sum(0)
            depth = max(depth, float(pen[m].max()))
    n = np.linalg.norm(push)
    return (Vector(push / n), depth) if depth > 0 and n > 1e-9 else (None, 0.0)


def adiff(a, b):
    return (a - b + 180) % 360 - 180


def solve_coat(now, lagged, drag=0.0, flare=0.0, floor=0.025):
    """Pose the 8 coat chains. now = capture() of this frame (hips, collision), lagged = [capture() per segment]
    from a few frames earlier (the cloth follows the thighs late). drag (deg) swings the back of the coat out
    behind (wind / momentum), flare (deg) opens every chain outward."""
    hq = now['hips'].to_quaternion()
    tilt = max(0.0, 1.0 - (hq @ Vector((0, 0, 1))).z - 0.06)   # 0 while standing / running, ~0.8 lying down
    for a, pts in CHAIN_J.items():
        J = now['hips'] @ pts[0]
        ar = D(a)
        radial = Vector((math.sin(ar), -math.cos(ar), 0))
        tangent = Vector((0, 0, 1)).cross(radial)
        back = (1 - math.cos(ar)) / 2                       # 0 front, 1 back
        for j in range(3):
            lg = lagged[j]
            q = Quaternion()
            for s in ('Left', 'Right'):
                w = max(0.0, math.cos(D(adiff(a, LEG_ANG[s])))) ** 1.2 * (0.8, 0.9, 0.9)[j]
                q = Quaternion().slerp(lg['legs'][s], w) @ q
            extra = Quaternion(tangent, D(flare)) @ rx(drag * back)
            d = (hq @ (extra @ (q @ (pts[j + 1] - pts[j])))).normalized()
            d = (d + Vector((0, 0, -1)) * tilt * (0.8, 1.4, 2.0)[j]).normalized()   # droops once the body tips over
            Jn = J + d * SEG_LEN[a][j]
            # keep clear of the legs (rest clearance at this joint) and above the floor
            for _ in range(2):
                for ca, cb in now['caps']:
                    axis = (cb - ca).normalized() if (cb - ca).length > 1e-6 else Vector((0, 0, 1))
                    if abs(axis.z) < 0.5:       # a leg lying down (kneeling shin): the mesh test below keeps the cloth off it
                        continue
                    c = _seg_closest(Jn, ca, cb)
                    v = Jn - c
                    need = CLEAR[a][j + 1] * 0.95
                    if v.length < need:
                        if abs(axis.z) > 0.8:   # upright leg: push sideways only (no riding up)
                            v.z *= 0.3
                        if v.length < 1e-6:
                            v = radial.copy()
                        Jn = c + v.normalized() * need
                if Jn.z < floor:
                    h = Vector((Jn.x - J.x, Jn.y - J.y, 0))
                    dz = floor - J.z
                    hl = math.sqrt(max(0.0, SEG_LEN[a][j] ** 2 - dz * dz))
                    h = h.normalized() if h.length > 1e-6 else radial.copy()
                    Jn = J + h * hl + Vector((0, 0, dz))
                Jn = J + (Jn - J).normalized() * SEG_LEN[a][j]
            name = R.chain_name(a, j)
            place(name, J, aim(name, Jn - J))
            later = tuple(R.chain_name(a, k) for k in range(j + 1, 3))
            for _ in range(12):                     # the cloth surface itself stays above the floor and off the legs
                P = _skinned(name, later)
                if not len(P):
                    break
                low = float(P[:, 2].min())
                n_leg, depth = _leg_push(P, now['caps'])
                if low >= floor - 0.003 and n_leg is None:
                    break
                if n_leg is not None:
                    Jn = Jn + n_leg * depth * 1.4
                if low < floor - 0.003:
                    dz = (floor - low) * 1.2
                    h = Vector((Jn.x - J.x, Jn.y - J.y, 0))
                    if h.length < 0.3 * SEG_LEN[a][j]:      # hanging straight down: lifting alone would not turn it
                        h = hq @ radial; h.z = 0
                    Jn = Jn + Vector((0, 0, dz)) + h.normalized() * dz
                Jn = J + (Jn - J).normalized() * SEG_LEN[a][j]
                place(name, J, aim(name, Jn - J))
            J = Jn


# ---------------------------------------------------------------- QA measurements on the deformed mesh
LAB = None


def _labels():
    global LAB
    if LAB is None:
        LAB = [a.value for a in body.data.attributes['lab'].data]
    return LAB


SWORD_PTS = [v.co.copy() for v in sword.data.vertices][::3]
WHERE = []


def clearances():
    """(shield-to-leg, sword-to-body excluding the right hand/forearm, lowest sword point, lowest toe)."""
    lab = _labels()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    mw = body.matrix_world
    co = [mw @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    shield = [p for p, l in zip(co, lab) if l == 2]
    legs = [p for p, l in zip(co, lab) if l == 5]
    kd = kdtree.KDTree(len(legs))
    for i, p in enumerate(legs):
        kd.insert(p, i)
    kd.balance()
    sh_leg = min(kd.find(p)[2] for p in shield[::2])
    # sword vs everything except the right fist region
    smw = sword.matrix_world
    grip = smw.translation
    rest_pts = [p for p, l in zip(co, lab) if (p - grip).length > 0.17]      # everything but the fist
    kd2 = kdtree.KDTree(len(rest_pts))
    for i, p in enumerate(rest_pts):
        kd2.insert(p, i)
    kd2.balance()
    sp = [smw @ p for p in SWORD_PTS]
    sp_far = [p for p in sp if (p - grip).length > 0.20]                         # guard, blade, pommel tip
    sw_body, where = 9.0, None
    for p in sp_far:
        c, i, d = kd2.find(p)
        if d < sw_body:
            sw_body, where = d, (tuple(round(x, 2) for x in p), round((p - smw.translation).length, 2))
    WHERE.append(where)
    sw_z = min(p.z for p in sp)
    toe = min((rig.matrix_world @ pbs[s].tail).z for s in ('LeftToeBase', 'RightToeBase'))
    body_z = min(p.z for p, l in zip(co, lab) if l != 2)
    shield_z = min(p.z for p in shield)
    return sh_leg, sw_body, sw_z, toe, body_z, shield_z

# BOSS13 build, part 3 (exec'd by build_rig.py): posing helpers, the five clips, bake, export.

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
    """Staff orientation from shaft direction S (toward the skull) and the way the skull faces B."""
    y = Vector(S).normalized()
    z = (Vector(B) - Vector(B).dot(y) * y).normalized()
    return Matrix((y.cross(z), y, z)).transposed().to_quaternion()


Q_W0 = frame_q(S_REST, B_REST)


def staff_G(P, q):
    """Rigid transform taking the rest staff to pivot (grip) P with orientation q."""
    return Matrix.Translation(P) @ (q @ Q_W0.inverted()).to_matrix().to_4x4() @ Matrix.Translation(-P_GRIP)


def track(keys, chan, f):
    """Hermite with Catmull-Rom slopes; 'ease' keys get flat slopes (slow in / slow out)."""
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
VEC = ('lp', 'lr', 'of')          # left wrist offset / left hand rotation (chest frame) / orb float offset (chest frame)
READY = {c: 0.0 for c in TRUNK}
SPINE_W = (('Spine', 0.30), ('Spine1', 0.35), ('Spine2', 0.35))
NECK_W = (('Neck', 0.4), ('Head', 0.6))


def pose_trunk(c):
    for pb in pbs:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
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
    return pbs['Spine2'].matrix @ REST['Spine2'].inverted()


ARM_L = {s: ((REST[s + 'ForeArm'].translation - REST[s + 'Arm'].translation).length,
             (REST[s + 'Hand'].translation - REST[s + 'ForeArm'].translation).length) for s in ('Left', 'Right')}


REST_ARM = {}
for _s in ('Left', 'Right'):
    _S0, _E0, _W0 = (REST[_s + n].translation.copy() for n in ('Arm', 'ForeArm', 'Hand'))
    _u = (_W0 - _S0).normalized(); _pr = _E0 - _S0
    REST_ARM[_s] = (_S0, _E0, _W0, (_pr - _pr.dot(_u) * _u).normalized(), (_E0 - _S0).cross(_W0 - _E0).normalized())


def basis(d, n):
    y = d.normalized(); z = (n - n.dot(y) * y).normalized()
    return Matrix((y.cross(z), y, z)).transposed()


def limb_q(d0, d, n0, n):
    """Rotation taking a rest limb (direction d0, elbow-plane normal n0) to (d, n): keeps the rest twist, so the
    sleeves on the arm keep hanging the way they were modelled instead of spinning about the arm."""
    return (basis(d, n) @ basis(d0, n0).inverted()).to_quaternion()


def arm_pole(side, chest_q, S, Wt):
    """Elbow direction: the rest elbow (down and a little back) in the chest frame; with the hand raised above
    the shoulder the elbow turns outward instead (an overhead pole along the arm axis would be degenerate)."""
    sx = 1 if side == 'Left' else -1
    u = chest_q.inverted() @ (Wt - S)
    up = max(0.0, u.normalized().z) if u.length > 1e-6 else 0.0
    k = smooth(min(1.0, up / 0.8))
    return chest_q @ REST_ARM[side][3].lerp(Vector((sx, 0.15, -0.2)).normalized(), 0.85 * k)


TWIST = {}          # last forearm share of the hand twist per side: keeps it continuous frame to frame
POLE = {}           # last elbow pole per side: follows the target pole with a lag, so the elbow never jumps
LAST_ARM = {}       # per side: (pole, forearm delta, hand delta) of the last solve_arm


def plane_normal(pole, S, Wr):
    """Elbow-plane normal from the pole (not from the bent arm, which is undefined when the arm is straight)."""
    u_ = (Wr - S).normalized()
    pp = pole - pole.dot(u_) * u_
    return pp.cross(u_) if pp.length > 1e-6 else None


def solve_arm(side, Hm, chest_q):
    """Hand bone to armature matrix Hm (wrist at Hm.translation) with an analytic two-bone IK."""
    arm, fore, hand, fing = (side + n for n in ('Arm', 'ForeArm', 'Hand', 'Fingers'))
    S0, E0, W0, _, n0 = REST_ARM[side]
    S = pbs[arm].head.copy()
    Wt = Hm.translation.copy()
    L1, L2 = ARM_L[side]
    pole = arm_pole(side, chest_q, S, Wt).normalized()
    if side in POLE and POLE[side].angle(pole) > math.radians(3):
        pole = POLE[side].lerp(pole, 0.45).normalized()
    POLE[side] = pole.copy()
    E, Wr = two_bone(S, Wt, L1, L2, pole)
    nrm = plane_normal(pole, S, Wr) or (chest_q @ n0)
    place(arm, S, limb_q(E0 - S0, E - S, n0, nrm))
    d = (Wr - E).normalized()
    q0 = limb_q(W0 - E0, Wr - E, n0, nrm)
    xf = (q0 @ REST[fore].to_quaternion()) @ Vector((1, 0, 0))
    xh = Hm.to_quaternion() @ Vector((1, 0, 0))
    xh = (xh - xh.dot(d) * d)
    if xh.length > 1e-6:
        ang = xf.angle(xh.normalized()) * (1 if d.dot(xf.cross(xh)) > 0 else -1)
        last = TWIST.get(side)
        if last is not None:                 # near +-180 the sign flips: stay on the branch of the last frame
            while ang - last > math.pi:
                ang -= 2 * math.pi
            while ang - last < -math.pi:
                ang += 2 * math.pi
        ang = max(-2.6, min(2.6, ang))
        TWIST[side] = ang
        q0 = Quaternion(d, 0.5 * ang) @ q0
    place(fore, E, q0)
    m = Hm.copy(); m.translation = Wr
    pbs[hand].matrix = m; upd()
    pbs[fing].matrix = m @ REST[hand].inverted() @ REST[fing]; upd()
    LAST_ARM[side] = (pole.copy(), q0.copy(), m.to_quaternion() @ REST[hand].to_quaternion().inverted())
    return (Wt - Wr).length


def reach_excess(side, Wt):
    S = pbs[side + 'Arm'].head
    L1, L2 = ARM_L[side]
    d = Wt - S
    return max(0.0, d.length - 0.985 * (L1 + L2)), d.normalized()


def hold_staff(G, chest_q):
    """Right fist locked on the staff; nudge the staff toward the shoulder if the hand cannot reach."""
    shift = Vector()
    for _ in range(8):
        ex, u = reach_excess('Right', (Matrix.Translation(shift) @ G @ REST['RightHand']).translation)
        if ex < 1e-4:
            break
        shift -= u * ex * 1.05
    Gs = Matrix.Translation(shift) @ G
    pbs['Staff'].matrix = Gs @ REST['Staff']; upd()
    miss = solve_arm('Right', Gs @ REST['RightHand'], chest_q)
    return Gs, shift.length, miss


W_L = REST['LeftHand'].translation.copy()


def left_hand(carry, lp, lr):
    """Left hand matrix: rest hand turned by lr (yaw, pitch, roll on chest axes) about the wrist, moved by lp."""
    q = ypr(*lr)
    m = Matrix.Translation(W_L + Vector(lp)) @ q.to_matrix().to_4x4() @ Matrix.Translation(-W_L) @ REST['LeftHand']
    return carry @ m


def place_orb(carry, of, free=None):
    """Orb rides over the left palm (plus a float offset in the chest frame), or a free world transform."""
    if free is not None:
        G = free
    else:
        G = Matrix.Translation(carry.to_quaternion() @ Vector(of)) @ (pbs['LeftHand'].matrix @ REST['LeftHand'].inverted())
    pbs['Fx_Orb'].matrix = G @ REST['Fx_Orb']; upd()
    return G


# ================================================================ hanging sleeves
# Sleeve1 hangs from the middle of the forearm, Sleeve2 below it. They hang with gravity (world down, turned with
# the chest yaw), Sleeve1 follows a little of the forearm's turn, and both swing behind the root's acceleration
# (damped pendulum cascade). Tips never go through the floor.
SIDES = ('Left', 'Right')
SLEEVE_FOLLOW = 0.35
S_GAIN = 0.9                       # how far the flap swings for a given root acceleration
S_OMEGA = (7.0, 5.5)
S_ZETA = 0.42
S_DRAG = 6.0                       # degrees of trail per m/s of glide
S_FLUTTER = ((2.2, 1.6), (3.4, 2.4))
S_FLOOR = 0.05
SLEEVE_H = {}        # last floor-clamp heading per sleeve bone (a near-vertical bone has no stable heading)


def chest_yaw(q):
    f = q @ Vector((0, -1, 0))
    return math.degrees(math.atan2(f.x, -f.y))


def sleeve_probe():
    """Sleeve roots (world) and chest yaw of the current pose: the input of sleeve_sim."""
    upd()
    return {s: pbs[s + 'Sleeve1'].head.copy() for s in SIDES}, chest_yaw(chest_carry().to_quaternion())


def sleeve_sim(probe, vfs, loop, init=None, flutter=False):
    """probe: per frame (roots, yaw). Returns per frame {side: [(pitch1, roll1), (pitch2, roll2)]} in degrees;
    + pitch swings the flap back, + roll swings it toward the character's left."""
    n = len(probe) - 1
    span = n if loop else n + 1

    def pos(f, s):
        if loop:
            return probe[f % n][0][s]
        return probe[max(0, min(n, f))][0][s]
    reps = 4 if loop else 1
    st = {s: None for s in SIDES}
    out = []
    for r in range(reps):
        for f in range(span):
            fr = {}
            for s in SIDES:
                A = (pos(f + 1, s) - 2 * pos(f, s) + pos(f - 1, s)) * FPS * FPS
                if not loop and (f == 0 or f == n):
                    A = Vector()
                loc = rz(-probe[f % (n if loop else n + 1)][1]) @ A
                eq = Vector((math.degrees(-loc.y / 9.81) * S_GAIN + S_DRAG * vfs[f],
                             math.degrees(loc.x / 9.81) * S_GAIN))
                eq = Vector((max(-40.0, min(40.0, eq.x)), max(-30.0, min(30.0, eq.y))))
                if st[s] is None:
                    base = [Vector(x) for x in init[s]] if init else [eq.copy(), eq.copy()]
                    st[s] = [[base[k].copy(), Vector((0, 0))] for k in range(2)]
                res = []
                goal = eq
                for k in range(2):
                    a, v = st[s][k]
                    w = S_OMEGA[k]
                    for _ in range(4):
                        dt_ = 1 / FPS / 4
                        acc = w * w * (goal - a) - 2 * S_ZETA * w * v
                        v = v + acc * dt_
                        a = a + v * dt_
                    st[s][k] = [a, v]
                    res.append(a.copy())
                    goal = a + 0.3 * eq
                fr[s] = res
            if r == reps - 1:
                out.append(fr)
    if loop:
        out.append({s: [x.copy() for x in out[0][s]] for s in SIDES})
    if flutter:
        for f in range(n + 1):
            for s in SIDES:
                for k in range(2):
                    ph = 2 * math.pi * (f / n - 0.12 * k) + (0.0 if s == 'Left' else 2.1)
                    ap, ar = S_FLUTTER[k]
                    out[f][s][k] = out[f][s][k] + Vector((ap * math.sin(ph), ar * math.sin(ph + 1.3)))
    if init and not loop:
        out[0] = {s: [Vector(x) for x in init[s]] for s in SIDES}
        for f in range(max(0, n - 12), n + 1):
            u = smooth((f - (n - 12)) / 12)
            for s in SIDES:
                for k in range(2):
                    out[f][s][k] = out[f][s][k].lerp(Vector(init[s][k]), u)
    return [{s: [tuple(x) for x in fr[s]] for s in SIDES} for fr in out]


def pose_sleeves(ang, follow=SLEEVE_FOLLOW):
    yaw = chest_yaw(chest_carry().to_quaternion())
    for s in SIDES:
        fore = s + 'ForeArm'
        q_fore = pbs[fore].matrix.to_quaternion() @ REST[fore].to_quaternion().inverted()
        tail = None
        for k in range(2):
            nm = s + 'Sleeve%d' % (k + 1)
            a, b = ang[s][k]
            q = rz(yaw) @ rx(a) @ ry(b)
            if k == 0:
                if q.dot(q_fore) < 0:
                    q_fore.negate()
                q = q.slerp(q_fore, follow)
            head = pbs[nm].head.copy() if k == 0 else tail
            L = arm_data.bones[nm].length
            d = q @ (REST[nm].to_3x3() @ Vector((0, 1, 0))).normalized()
            if head.z + d.z * L < S_FLOOR:
                dz = max(-1.0, min(1.0, (S_FLOOR - head.z) / L))
                h = Vector((d.x, d.y, 0))
                if nm in SLEEVE_H:
                    h = h + SLEEVE_H[nm] * 0.3
                if h.length < 1e-4:
                    h = Vector((1 if s == 'Left' else -1, 0, 0))
                SLEEVE_H[nm] = h.normalized()
                h = h.normalized() * math.sqrt(max(0.0, 1 - dz * dz))
                dn = Vector((h.x, h.y, dz))
                q = d.rotation_difference(dn) @ q
                d = dn
            place(nm, head, q)
            tail = head + d * L


# ---- contact / clearance diagnostics
SV = np.c_[CO[STAFF], np.ones(int(STAFF.sum()))].T


def staff_min_z(G):
    return float((np.array(G)[2] @ SV).min())


def staff_body_clearance(G):
    """Closest approach of the shaft to the torso and head capsules, in metres (negative = inside)."""
    a = G @ Vector(cen + SD * BOT_T); b = G @ Vector(cen + SD * (T_GRIP + 0.30))
    best = 9.0
    for c0, c1, r in ((pbs['Spine'].head, pbs['Spine2'].tail, 0.15), (pbs['Head'].head, pbs['Head'].tail, 0.10)):
        for k in range(41):
            p = a.lerp(b, k / 40)
            best = min(best, seg_dist(p, c0, c1) - r)
    return best


# ================================================================ robe follow-through (spring cascade on the hips motion)
K_DRAG = 3.0                        # floor-length robe: the hem drags only a little
OMEGA = (13.0, 10.5, 8.5, 7.0)
ZETA = 0.45
FLUTTER = (0.5, 0.9, 1.3, 1.7)


def robe_targets(chans, f):
    n = len(chans) - 1
    def hp_(c): return Vector((c['hx'], c['hy'], c['hz']))
    p0 = hp_(chans[max(0, f - 1)]); p1 = hp_(chans[min(n, f + 1)])
    vel = (p1 - p0) * FPS / max(1, min(n, f + 1) - max(0, f - 1))
    c = chans[f]
    loc = rz(-c['hyaw']) @ vel
    fwd = -loc.y + c.get('vf', 0.0)
    side = loc.x
    up = vel.z
    # rising flares nothing; a fast drop billows the hem up a little (negative pitch = forward? no: spread both)
    return Vector((c['hyaw'], 0.35 * c['hp'] + K_DRAG * fwd, 0.35 * c['hr'] + K_DRAG * side)), fwd, side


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
                if init and not loop:
                    out.append([b.copy() for b in base])
                    continue
            res = []
            prev = tgt
            for k in range(4):
                goal = prev + Vector((0, 0.25 * K_DRAG * fwd * (k > 0), 0.25 * K_DRAG * side * (k > 0)))
                a, v = st[k]
                w = OMEGA[k]
                for _ in range(4):
                    dt_ = 1 / FPS / 4
                    acc = w * w * (goal - a) - 2 * ZETA * w * v
                    v = v + acc * dt_
                    a = a + v * dt_
                st[k] = [a, v]
                res.append(a.copy())
                prev = a
            if r == reps - 1:
                out.append(res)
    if loop:
        out.append([x.copy() for x in out[0]])
    if flutter:
        for f in range(n + 1):
            for k in range(4):
                ph = 2 * math.pi * (f / n - 0.11 * k)
                out[f][k] = out[f][k] + Vector((0, FLUTTER[k] * math.sin(ph), 0.7 * FLUTTER[k] * math.sin(ph + 1.3)))
    for f in range(n + 1):
        for k in range(4):
            out[f][k] = Vector((chans[f]['hyaw'], out[f][k].y, out[f][k].z))
    if init and not loop:
        for f in range(max(0, n - 12), n + 1):
            u = smooth((f - (n - 12)) / 12)
            for k in range(4):
                tgt = Vector((out[f][k].x, init[k][1], init[k][2]))
                out[f][k] = out[f][k].lerp(tgt, u)
    return [[tuple(a) for a in fr] for fr in out]


# ================================================================ clips
def keys_from(spec):
    """spec: list of (frame, ease, overrides). Channels carry forward; 'w' = staff (P, S, B) in rest-chest space,
    'ww' = staff in world space (converted here)."""
    out, cur = [], dict(READY, w=(P_GRIP.copy(), S_REST.copy(), B_REST.copy()),
                        lp=Vector(), lr=Vector(), of=Vector())
    for f, ease, ov in spec:
        cur = dict(cur, **{k: (Vector(v) if k in VEC else v) for k, v in ov.items()})
        if 'ww' not in ov:
            cur['ww'] = None
        k = dict(cur); k['f'] = f; k['ease'] = ease
        P, S, B = k['w']
        k['wp'] = Vector(P); k['wq'] = Vector(frame_q(S, B))
        out.append(k)
    for k in out:
        if k.get('ww') is not None:
            pose_trunk(chans_at(out, k['f'])); upd()
            carry = chest_carry()
            P, S, B = k['ww']
            k['wp'] = carry.inverted() @ Vector(P)
            k['wq'] = Vector(carry.to_quaternion().inverted() @ frame_q(S, B))
    for i in range(1, len(out)):
        if out[i]['wq'].dot(out[i - 1]['wq']) < 0:
            out[i]['wq'] = -out[i]['wq']
    return out


def chans_at(keys, f):
    c = {ch: track(keys, ch, f) for ch in TRUNK + VEC}
    c['vf'] = 0.0
    return c


def staff_rel(keys, f):
    return track(keys, 'wp', f), Quaternion(track(keys, 'wq', f)).normalized()


# ---- Walk: in-place glide, 40 frames (1.33 s): one bob + sway per cycle, the orb bobs over the palm
NW = 40
V_GLIDE = 1.0


def walk_chans(f):
    p = 2 * math.pi * f / NW
    return dict(hx=0.0, hy=0.0, hz=0.022 * math.sin(p), hyaw=1.8 * math.sin(p + 0.6), hp=5.0 + 1.2 * math.sin(p - 0.9),
                hr=1.6 * math.sin(p), syaw=-1.0 * math.sin(p + 0.6), sp=2.5 + 1.2 * math.sin(p - 1.4),
                sr=-1.2 * math.sin(p - 0.5), nyaw=-0.8 * math.sin(p + 0.6), np=-5.0 + 1.0 * math.sin(p - 1.9),
                nr=-0.7 * math.sin(p - 0.9), vf=V_GLIDE,
                lp=Vector((0, -0.006 * math.sin(p - 1.0), 0.010 * math.sin(p - 1.3))),
                lr=Vector((0, 2.0 * math.sin(p - 1.1), 0)),
                of=Vector((0, 0, 0.012 + 0.010 * math.sin(2 * p - 0.5))))


def walk_staff(f):
    p = 2 * math.pi * f / NW
    q = Quaternion((1, 0, 0), D(-5.0 + 2.5 * math.sin(p - 1.0))) @ Quaternion((0, 1, 0), D(1.0 * math.sin(p - 0.4)))
    return P_GRIP + Vector((0, 0, 0.006 * math.sin(p - 1.2))), (q @ Q_W0)


WALK_CHANS = [walk_chans(f) for f in range(NW + 1)]
WALK_ROBE = robe_sim(WALK_CHANS, True, flutter=True)
IDLE_ROBE = WALK_ROBE[0]
W0 = walk_chans(0)
W0_ALL = {k: W0[k] for k in TRUNK + VEC}
_p0, _q0 = walk_staff(0)
_r0 = _q0 @ Q_W0.inverted()
RS = _r0 @ S_REST; RB = _r0 @ B_REST; RP = _p0.copy()


def ready(**ov):
    return dict(W0_ALL, w=(RP, RS, RB), **ov)


def stw(P, S, B):
    """Staff from grip point P (centered coordinates), shaft direction S and skull facing B (rest-chest space)."""
    S = Vector(S).normalized(); B = Vector(B)
    return (V(*P), S, (B - B.dot(S) * S).normalized())


def lw(x, y, z):
    """Left wrist target (centered coordinates, rest-chest space) -> lp offset."""
    return V(x, y, z) - W_L


# ---- attacks: ranged spell casts. Enemy telegraphs of 14-24 frames; release frames go to params.json.
# Attack1 "orb bolt": draw the orb back beside the head (torso coils to its left), then thrust the left palm
# straight at the target and the bolt leaves the orb.
A1 = [(0, True, ready()),
      (6, True, dict(hz=-0.015, hp=7, sp=4, lp=W0['lp'] + Vector((0, 0.02, -0.03)))),
      (16, True, dict(hz=0.03, hyaw=12, syaw=8, hp=-3, sp=-4, hr=2, nyaw=-14, np=-6,
                      lp=lw(0.32, -0.04, 0.60), lr=(10, -10, -20), of=(0, 0.01, 0.05))),
      (20, True, dict(hz=0.035, hyaw=14, syaw=9, hp=-5, sp=-5, nyaw=-16,
                      lp=lw(0.32, -0.02, 0.62), lr=(10, -12, -22), of=(0, 0.01, 0.06))),
      (24, False, dict(hz=0.0, hy=-0.07, hyaw=-10, syaw=-7, hp=12, sp=8, hr=-2, nyaw=6, np=-8,
                       lp=lw(0.26, -0.45, 0.50), lr=(-5, 62, 0), of=(0, -0.05, 0.02))),
      (28, True, dict(hy=-0.08, hyaw=-13, syaw=-9, hp=14, sp=9, nyaw=8, np=-9,
                      lp=lw(0.26, -0.46, 0.49), lr=(-6, 66, 0), of=(0, -0.04, 0.02))),
      (36, True, dict(hy=-0.05, hyaw=-10, syaw=-6, hp=10, sp=6, nyaw=6, np=-7,
                      lp=lw(0.28, -0.36, 0.45), lr=(-3, 35, 0), of=(0, -0.01, 0.02))),
      (52, True, ready())]
# Attack2 "staff hex": lift the staff high (skull above the antlers, telegraph), then swing it down level so the
# skull points at the target; the bolt flies out of the skull's mouth. Left hand opens out for balance.
_s = Vector((-0.05, -0.20, 0.98)).normalized()
A2_SLAM = (Vector((-0.26, -0.30, 0.0)) + _s * (T_GRIP - BOT_T), _s, Vector((0, -1, 0)))   # world: butt on the floor
A2 = [(0, True, ready()),
      (8, True, dict(hz=-0.02, hp=8, sp=5, np=-3, w=stw((-0.37, -0.26, 0.27), RS, RB))),
      (22, True, dict(hz=0.08, hp=-7, sp=-6, np=-14, hyaw=6, syaw=4, nyaw=-4,
                      w=stw((-0.27, -0.18, 0.84), (0.0, 0.06, 1.0), (0, -1, 0)),
                      lp=lw(0.47, -0.12, 0.40), lr=(-15, 0, -30), of=(0, 0, 0.03))),
      (26, True, dict(hz=0.09, hp=-8, sp=-7, np=-15, w=stw((-0.27, -0.17, 0.86), (0.0, 0.08, 1.0), (0, -1, 0)))),
      (30, False, dict(hz=-0.02, hy=-0.07, hp=12, sp=8, np=-6, hyaw=-8, syaw=-5, nyaw=5, ww=A2_SLAM,
                       lp=lw(0.45, -0.10, 0.36), lr=(-10, 5, -20), of=(0, 0, 0.02))),
      (34, True, dict(hz=-0.025, hy=-0.075, hp=13, sp=9, np=-7, ww=A2_SLAM)),
      (42, True, dict(hz=-0.01, hy=-0.05, hp=10, sp=6, np=-6, hyaw=-5, syaw=-3, ww=A2_SLAM)),
      (58, True, ready())]
# Attack3 "grand hex": sink, then levitate with both arms raised (staff up and out, orb lifting off the palm and
# swelling with power), hang at the top, then slam both hands forward and loose the big bolt.
A3_UP = stw((-0.36, -0.12, 0.84), (-0.22, 0.04, 0.97), (0.2, -1, 0))
A3 = [(0, True, ready()),
      (10, True, dict(hz=-0.03, hp=13, sp=9, np=2, lp=lw(0.36, -0.18, 0.36), lr=(0, 8, 0),
                      w=stw((-0.35, -0.24, 0.25), RS, RB))),
      (26, True, dict(hz=0.17, hp=-10, sp=-9, np=-16, lp=lw(0.42, -0.07, 0.86), lr=(0, -8, -25), of=(0, 0, 0.12),
                      w=A3_UP)),
      (32, True, dict(hz=0.19, hp=-11, sp=-10, np=-17, lp=lw(0.42, -0.06, 0.88), lr=(0, -9, -26), of=(0, 0, 0.14),
                      w=stw((-0.36, -0.11, 0.86), (-0.23, 0.05, 0.97), (0.2, -1, 0)))),
      (38, False, dict(hz=0.08, hy=-0.09, hp=15, sp=9, np=-9, lp=lw(0.20, -0.46, 0.52), lr=(-8, 70, 0),
                       of=(0, -0.06, 0.03), w=stw((-0.34, -0.22, 0.78), (-0.12, -0.20, 0.97), (0.1, -1, 0)))),
      (44, True, dict(hz=0.06, hy=-0.10, hp=16, sp=10, np=-10, lp=lw(0.20, -0.47, 0.51), lr=(-8, 72, 0),
                      of=(0, -0.05, 0.03), w=stw((-0.34, -0.23, 0.77), (-0.12, -0.22, 0.97), (0.1, -1, 0)))),
      (52, True, dict(hz=0.02, hy=-0.06, hp=10, sp=6, np=-7, lp=lw(0.28, -0.34, 0.45), lr=(-3, 35, 0),
                      of=(0, -0.01, 0.02), w=stw((-0.36, -0.25, 0.50), (-0.12, -0.12, 0.98), (0, -1, 0)))),
      (66, True, ready())]
ATTACKS = {'Attack1': (A1, 24, 'orb'), 'Attack2': (A2, 30, 'staff'), 'Attack3': (A3, 38, 'orb')}

# ---- Die: struck back, lets go of the staff and the orb, sinks into the robe, falls face down
RF = 11
DIE = [(0, True, ready()),
       (5, False, dict(hy=0.08, hz=0.04, hp=-14, sp=-10, np=-16, nyaw=6, hr=-3)),
       (11, True, dict(hy=0.10, hz=0.02, hp=-9, sp=-14, np=-12, nyaw=10, hr=-4)),
       (22, False, dict(hy=0.05, hz=-0.25, hp=6, sp=12, np=20, nyaw=6, hr=4, syaw=-4)),
       (34, False, dict(hy=0.0, hz=-0.55, hp=18, sp=26, np=34, nyaw=10, hr=6, hyaw=-8, syaw=-6, sr=4)),
       (39, True, dict(hy=-0.02, hz=-0.60, hp=22, sp=28, np=36, nyaw=10, hr=7, hyaw=-8)),
       (46, True, dict(hy=-0.03, hz=-0.57, hp=26, sp=29, np=38, nyaw=11, hr=8, hyaw=-9)),
       (58, True, dict(hy=-0.05, hz=-0.64, hp=34, sp=32, np=42, nyaw=12, nr=6, hr=9, hyaw=-10, syaw=-6, sr=5)),
       (90, True, dict(hy=-0.05, hz=-0.64, hp=34, sp=32, np=42, nyaw=12, nr=6, hr=9, hyaw=-10))]
# robe stays hanging (world pitch near 0) while the torso slumps over it
DIE_ROBE_KEYS = [(14, None), (34, ((-8, -4, 4), (-8, 2, 5), (-8, 6, 4), (-8, 8, 2))),
                 (58, ((-10, -6, 5), (-10, 0, 6), (-10, 5, 4), (-10, 7, 2))),
                 (90, ((-10, -6, 5), (-10, 0, 6), (-10, 5, 4), (-10, 7, 2)))]
HANG = (0.10, -0.06, -0.46)          # limp wrist target from the shoulder, in WORLD axes (hangs straight down)
FALL_END = 36
S_LIE = Vector((-0.30, -0.95, 0.0)).normalized()     # staff lies on the body's right, skull end forward
B_LIE = Vector((-0.95, 0.30, 0.0)).normalized()
P_LIE = Vector((-0.70, -0.20, 0.0))
ORB_LAND = 26                                        # orb hits the floor, bounces twice, rolls forward-left
ORB_REST = Vector((0.62, -0.55, ORB_R))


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
        if pb.name in ('Hips', 'Staff', 'Fx_Orb'):
            pb.keyframe_insert('location', frame=f)
        if pb.name == 'Robe1':               # the robe crumples (squashes) when the lich sinks in Die
            pb.keyframe_insert('scale', frame=f)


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
    clr = min(r[2] for r in rows); wz = min(r[3] for r in rows); lm = max(r[4] for r in rows)
    print(f'CLIP {name} frames {len(rows)} STAFF_SHIFT_MAX {shift:.3f} at f{[r[0] for r in rows].index(shift)} '
          f'R_MISS_MAX {miss:.4f} L_MISS_MAX {lm:.4f} at f{[r[4] for r in rows].index(lm)} '
          f'STAFF_CLEAR_MIN {clr:.3f} at f{[r[2] for r in rows].index(clr)} STAFF_MIN_Z {wz:.3f} at f{[r[3] for r in rows].index(wz)}')


def pose_frame(c, robe, srel, slv=None):
    qh = pose_trunk(c)
    robe_pose(qh, robe)
    upd()
    carry = chest_carry()
    chest_q = carry.to_quaternion()
    lmiss = solve_arm('Left', left_hand(carry, c['lp'], c['lr']), chest_q)
    place_orb(carry, c['of'])
    P, q = srel
    G = carry @ staff_G(P, q)
    lift = -staff_min_z(G)
    if lift > 0:
        G = Matrix.Translation((0, 0, lift)) @ G
    G, shift, miss = hold_staff(G, chest_q)
    if slv is not None:
        pose_sleeves(slv)
    return G, shift, miss, lmiss


def anchor(name):
    return tuple(round(x, 3) for x in pbs[name].head)


ARM_MOD.show_viewport = False
CLIPS = {}
TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
_probe = []
for f in range(NW + 1):
    pose_frame(WALK_CHANS[f], WALK_ROBE[f], walk_staff(f))
    _probe.append(sleeve_probe())
WALK_SLV = sleeve_sim(_probe, [c['vf'] for c in WALK_CHANS], True, flutter=True)
IDLE_SLV = WALK_SLV[0]
print('SLEEVE walk range', [round(min(fr[s][k][j] for fr in WALK_SLV), 1) for s in SIDES for k in range(2) for j in range(2)],
      [round(max(fr[s][k][j] for fr in WALK_SLV), 1) for s in SIDES for k in range(2) for j in range(2)])
TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
act = new_action('Walk'); prev = {}; rows = []
for f in range(NW + 1):
    sc.frame_set(f)
    G, sh, ms, lm = pose_frame(WALK_CHANS[f], WALK_ROBE[f], walk_staff(f), WALK_SLV[f])
    rows.append((sh, ms, staff_body_clearance(G), staff_min_z(G), lm))
    keyframe(f, prev)
finish(act, NW, True)
report('Walk', rows)
CLIPS['Walk'] = {'frames': NW, 'loop': True, 'speed': V_GLIDE / FPS}
print('  IDLE anchors Fx_Orb', anchor('Fx_Orb'), 'Fx_Staff', anchor('Fx_Staff'))

ONLY = os.environ.get('BOSS13_ONLY')
for name, (spec, rel, src) in ATTACKS.items():
    if ONLY and name != ONLY:
        continue
    keys = keys_from(spec)
    n = keys[-1]['f']
    chans = [chans_at(keys, f) for f in range(n + 1)]
    robe = robe_sim(chans, False, init=IDLE_ROBE)
    TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
    _probe = []
    for f in range(n + 1):
        pose_frame(chans[f], robe[f], staff_rel(keys, f))
        _probe.append(sleeve_probe())
    slv = sleeve_sim(_probe, [0.0] * (n + 1), False, init=IDLE_SLV)
    print('SLEEVE', name, 'max swing', round(max(abs(x) for fr in slv for s in SIDES for k in range(2) for x in fr[s][k]), 1))
    TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
    act = new_action(name); prev = {}; rows = []
    for f in range(n + 1):
        G, sh, ms, lm = pose_frame(chans[f], robe[f], staff_rel(keys, f), slv[f])
        rows.append((sh, ms, staff_body_clearance(G), staff_min_z(G), lm))
        keyframe(f, prev)
    finish(act, n, False)
    report(name, rows)
    for f in (rel - 4, rel, rel + 2):
        pose_frame(chans[f], robe[f], staff_rel(keys, f), slv[f])
        print('  f%d Fx_Orb' % f, anchor('Fx_Orb'), 'Fx_Staff', anchor('Fx_Staff'))
    CLIPS[name] = {'frames': n, 'loop': False, 'release': rel, 'from': 'Fx_Orb' if src == 'orb' else 'Fx_Staff',
                   'charge': [spec[1][0], rel]}


def body_min_z():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    m = ev.to_mesh()
    z = np.array([v.co.z for v in m.vertices])
    ev.to_mesh_clear()
    return float(z[~PROPS & (SLEEVE_M < 0.5)].min())


def robe_squash(hz):
    """Robe1 scale while the lich sinks: the robe folds down by as much as the hips drop and spreads a little."""
    s = max(0.42, 1 + min(0.0, hz) / 0.98)
    return (1 + 0.35 * (1 - s), s, 1 + 0.35 * (1 - s))


DIE_RF = {}


def die_pose(f, keys, chans, robe, lift, fall, orb_fall, slv=None):
    c = dict(chans[f]); c['hz'] += lift
    qh = pose_trunk(c)
    robe_pose(qh, die_robe(f, robe[f]))
    pbs['Robe1'].scale = robe_squash(chans[f]['hz'])
    upd()
    carry = chest_carry(); chest_q = carry.to_quaternion()
    if f <= RF:
        solve_arm('Left', left_hand(carry, c['lp'], c['lr']), chest_q)
        place_orb(carry, c['of'])
        G = carry @ staff_G(*staff_rel(keys, f))
        G, _, _ = hold_staff(G, chest_q)
        if f == RF:
            DIE_RF.update({s: LAST_ARM[s] for s in ('Left', 'Right')})
        if slv is not None:
            pose_sleeves(slv[f])
        return G
    G = fall[f]
    pbs['Staff'].matrix = G @ REST['Staff']; upd()
    u = smooth(min(1.0, (f - RF) / 12))
    for s in ('Left', 'Right'):
        sx = 1 if s == 'Left' else -1
        arm, fore, hand, fing = (s + n for n in ('Arm', 'ForeArm', 'Hand', 'Fingers'))
        S = pbs[arm].head.copy()
        g0 = GRIP0[s] - S
        g0 = Vector((g0.x * sx, g0.y, g0.z)).lerp(Vector(HANG), u)
        Wt = S + Vector((sx * g0.x, g0.y, g0.z))
        Wt.z = max(Wt.z, 0.06)
        L1, L2 = ARM_L[s]
        S0, E0, W0, _, n0 = REST_ARM[s]
        p_rf, qf_rf, qh_rf = DIE_RF[s]
        pole = p_rf.normalized().lerp(Vector((sx * 0.6, 0.4, 0.0)).normalized(), u)
        E, Wr = two_bone(S, Wt, L1, L2, pole)
        nrm = plane_normal(pole, S, Wr) or (E - S).cross(Wr - E)
        place(arm, S, limb_q(E0 - S0, E - S, n0, nrm))
        qf = limb_q(W0 - E0, Wr - E, n0, nrm)
        d = (Wr - E).normalized()
        d_rf = qf_rf @ (W0 - E0).normalized()
        q_keep = d_rf.rotation_difference(d) @ qf_rf          # release-frame forearm twist, pointing along d
        if q_keep.dot(qf) < 0:
            q_keep.negate()
        qf = q_keep.slerp(qf, u)
        place(fore, E, qf)
        qh = qh_rf.copy()
        if qh.dot(qf) < 0:
            qh.negate()
        place(hand, Wr, qh.slerp(qf, u))
        pbs[fing].rotation_quaternion = Quaternion((1, 0, 0), D(-25 * u))
        upd()
    place_orb(carry, None, free=orb_fall[f])
    if slv is not None:
        pose_sleeves(slv[f], SLEEVE_FOLLOW * (1 - u) + 0.1 * u)
    return G


if not ONLY or ONLY == 'Die':
    for i, (f, e, ov) in enumerate(DIE):
        DIE[i] = (f, e, dict(ready(), **ov) if i == 0 else ov)
    keys = keys_from(DIE)
    n = keys[-1]['f']
    chans = [chans_at(keys, f) for f in range(n + 1)]
    robe = robe_sim(chans, False, init=IDLE_ROBE)
    TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
    c = chans[RF]; qh = pose_trunk(c); robe_pose(qh, robe[RF]); upd()
    carry = chest_carry()
    solve_arm('Left', left_hand(carry, c['lp'], c['lr']), carry.to_quaternion())
    G_ORB_RF = place_orb(carry, c['of'])
    G_RF, _, _ = hold_staff(carry @ staff_G(*staff_rel(keys, RF)), carry.to_quaternion())
    GRIP0 = {s: pbs[s + 'Hand'].head.copy() for s in ('Left', 'Right')}
    # staff: free fall + turn toward a flat lie, kept on top of the floor
    q_rf = G_RF.to_quaternion() @ Q_W0
    p_rf = G_RF @ P_GRIP
    q_lie = frame_q(S_LIE, B_LIE)
    if q_lie.dot(q_rf) < 0:
        q_lie.negate()
    fall = {}
    for f in range(RF + 1, n + 1):
        u = min(1.0, (f - RF) / (FALL_END - RF))
        q = q_rf.slerp(q_lie, smooth(min(1.0, u ** 1.4)))
        t = (f - RF) / FPS
        P = p_rf.lerp(P_LIE, smooth(u)); P.z = p_rf.z - 0.5 * 9.81 * t * t
        if f > FALL_END:
            P.z += 0.025 * math.sin(math.pi * min(1.0, (f - FALL_END) / 6)) * (f - FALL_END <= 6)
        Gs = staff_G(P, q)
        fall[f] = Matrix.Translation((0, 0, max(0.0, -staff_min_z(Gs)))) @ Gs
    # orb: drops from the palm, two small bounces, rolls to a stop (rolling turns it about the travel's normal)
    o0 = G_ORB_RF @ P_ORB
    orb_fall = {}
    h0 = o0.z - ORB_R
    t_land = math.sqrt(2 * h0 / 9.81)
    for f in range(RF + 1, n + 1):
        t = (f - RF) / FPS
        if t < t_land:
            z = o0.z - 0.5 * 9.81 * t * t
        else:
            tb = t - t_land; z = ORB_R
            for amp, dur in ((0.06, 0.22), (0.02, 0.13)):
                if 0 <= tb < dur:
                    z = ORB_R + amp * math.sin(math.pi * tb / dur)
                    break
                tb -= dur
        u = smooth(min(1.0, t / 1.4))
        xy = Vector((o0.x, o0.y, 0)).lerp(Vector((ORB_REST.x, ORB_REST.y, 0)), u)
        P = Vector((xy.x, xy.y, z))
        travel = (Vector((ORB_REST.x - o0.x, ORB_REST.y - o0.y, 0)))
        ang = travel.length * u / ORB_R
        axis = Vector((0, 0, 1)).cross(travel).normalized() if travel.length > 1e-6 else Vector((1, 0, 0))
        R0 = G_ORB_RF.to_quaternion()
        q = Quaternion(axis, ang) @ R0
        orb_fall[f] = Matrix.Translation(P) @ q.to_matrix().to_4x4() @ Matrix.Translation(-P_ORB)
    TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
    _probe = []
    for f in range(n + 1):
        die_pose(f, keys, chans, robe, 0.0, fall, orb_fall)
        _probe.append(sleeve_probe())
    slv = sleeve_sim(_probe, [0.0] * (n + 1), False, init=IDLE_SLV)
    for f in range(n - 11, n + 1):                 # Die does not return to idle: hold the settled hang
        slv[f] = slv[n - 12]
    ARM_MOD.show_viewport = True
    TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
    need = []
    for f in range(n + 1):
        die_pose(f, keys, chans, robe, 0.0, fall, orb_fall, slv)
        need.append(max(0.0, -body_min_z()))
    lift = [max(need[max(0, f - 3):f + 4]) for f in range(n + 1)]
    lift = [sum(lift[max(0, f - 2):f + 3]) / len(lift[max(0, f - 2):f + 3]) for f in range(n + 1)]
    lift = [max(a, b) for a, b in zip(lift, need)]
    print('DIE lift', [round(x, 3) for x in lift])
    TWIST.clear(); POLE.clear(); SLEEVE_H.clear()
    act = new_action('Die'); prev = {}; rows = []
    for f in range(n + 1):
        G = die_pose(f, keys, chans, robe, lift[f], fall, orb_fall, slv)
        rows.append((0.0, 0.0, staff_body_clearance(G), staff_min_z(G), 0.0))
        keyframe(f, prev)
    print('DIE body_min_z final', round(body_min_z(), 3))
    finish(act, n, False)
    report('Die', rows)
    CLIPS['Die'] = {'frames': n, 'loop': False, 'release': RF}

rig.animation_data.action = bpy.data.actions['Walk']
sc.frame_start, sc.frame_end = 0, NW
sc.frame_set(0)
(OUT / (NAME + '_params.json' if NAME != 'boss13' else 'params.json')).write_text(json.dumps({'clips': CLIPS}, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / (NAME + '.blend')))
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); body.select_set(True)
bpy.ops.export_scene.gltf(
    filepath=str(OUT / (NAME + '.glb')), export_format='GLB', use_selection=True,
    export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=1,
    export_def_bones=True, export_skins=True, export_yup=True)
print('BUILD_OK', json.dumps({'bones': len(arm_data.bones), 'clips': CLIPS}))

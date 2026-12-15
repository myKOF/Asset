"""Part labels for the BOSS15 mesh, computed from geometry only (shared by build.py and the QA overlays).

python labels.py DUMP.npz OUT.npy       (stand-alone: writes per-vertex labels for overlay.py)
Labels: 0 body, 1 staff (deleted), 2 shield (rigid), 3 cloth (coat skirt / tabard / cape below the waist),
        4 upper cape (hangs off the back above the waist: follows the spine only), 5 leg core
"""
import numpy as np
from collections import deque
import rigdef as R
import contours as C

BODY, STAFF, SHIELD, CLOTH, CAPE_UP, LEG = 0, 1, 2, 3, 4, 5
BONES = {n: (np.array(h), np.array(t)) for n, _, h, t in R.BODY}


def seg_dist(co, a, b):
    ab = b - a
    t = np.clip((co - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(co - (a + np.outer(t, ab)), axis=1)


def staff_axis():
    c, d = np.array(R.STAFF_C), np.array(R.STAFF_D)
    return c, d / np.linalg.norm(d)


def dist_line(co, c, d):
    v = co - c
    return np.linalg.norm(v - np.outer(v @ d, d), axis=1), v @ d


def neighbours(n, tris):
    nb = [[] for _ in range(n)]
    for a, b, c in tris:
        nb[a] += (b, c); nb[b] += (a, c); nb[c] += (a, b)
    return nb


def weld_groups(co):
    """Map every vertex to a representative of its position (UV seams split vertices)."""
    key = {}
    rep = np.empty(len(co), int)
    for i, p in enumerate(np.round(co, 5)):
        rep[i] = key.setdefault(tuple(p), i)
    return rep


def flood(seed_mask, ok, nb, rep):
    """Grow from seeds over mesh edges (and across UV seams) through vertices where ok is true."""
    out = np.zeros(len(ok), bool)
    groups = {}
    for i, r in enumerate(rep):
        groups.setdefault(r, []).append(i)
    q = deque(np.where(seed_mask & ok)[0])
    for i in q:
        out[i] = True
    while q:
        i = q.popleft()
        for j in nb[i] + groups[rep[i]]:
            if not out[j] and ok[j]:
                out[j] = True
                q.append(j)
    return out


def leg_distance(co):
    d = np.full(len(co), 9.0)
    for s in ('Left', 'Right'):
        for n in ('UpLeg', 'Leg', 'Foot', 'ToeBase'):
            d = np.minimum(d, seg_dist(co, *BONES[s + n]))
    return d


def axis_point(side, z):
    """Point on the leg bone chain at height z."""
    for n in ('UpLeg', 'Leg', 'Foot'):
        a, b = BONES[side + n]
        if min(a[2], b[2]) <= z <= max(a[2], b[2]):
            return a + (b - a) * (z - a[2]) / (b[2] - a[2])
    a, b = BONES[side + 'Foot']
    return b + (0, 0, 0) if z < b[2] else BONES[side + 'UpLeg'][0]


def leg_radius(z):
    """Armoured leg radius by height: thigh 0.115, knee 0.10, shin 0.09, foot 0.11."""
    return np.interp(z, [0.0, 0.16, 0.30, 0.52, 0.75, 0.95], [0.11, 0.11, 0.09, 0.10, 0.115, 0.12])


def compute(co, tris):
    lab = np.zeros(len(co), int)
    nb = neighbours(len(co), tris)
    rep = weld_groups(co)
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    # ---- staff: shaft cylinder (not inside the fist) + the ornate head above the right shoulder
    c, d = staff_axis()
    r, s = dist_line(co, c, d)
    fist = (z > 0.90) & (z < 1.08)
    shaft = (r < np.where(z > 1.08, 0.05, 0.036)) & ~fist & (z < 1.36)
    head = (z >= 1.30) & (x < -0.41)
    lab[shaft | head] = STAFF
    # ---- shield: everything connected to the shield face that lies in front of the left forearm
    n, tv = np.array(R.SHIELD_N), np.array(R.SHIELD_T)
    n /= np.linalg.norm(n); tv /= np.linalg.norm(tv)
    sn, st = co @ n, co @ tv
    in_box = (z > 0.45) & (z < 1.42) & (x > 0.15) & (st > -0.36) & (st < 0.19)
    ok = in_box & (sn > 0.372) & (lab == BODY)
    seed = ok & (sn > 0.43) & (z > 0.7) & (z < 1.1)
    lab[flood(seed, ok, nb, rep)] = SHIELD
    # ---- below the waist: leg core vs cloth
    ld = leg_distance(co)
    below = (z < R.CLOTH_TOP) & (lab == BODY)
    # the armoured legs are closed tubes: at each height, the triangles of the small closed loop that
    # encloses the leg axis are leg (the coat skirt forms its own, larger loops around them)
    legtri = np.zeros(len(tris), bool)
    for side in ('Left', 'Right'):
        for zz in np.arange(0.005, 0.90, 0.006):
            g = axis_point(side, zz)
            for l in C.loops(co, tris, g, (0, 0, 1)):
                if l['closed'] and l['area'] < 0.055 and C.inside(l, g, g):
                    legtri[l['tris']] = True
    legcore = np.zeros(len(co), bool)
    legcore[tris[legtri].ravel()] = True
    legcore &= below
    legcore |= below & (ld < 0.8 * leg_radius(z))      # bits buried inside the leg armour
    lab[legcore] = LEG
    lab[below & ~legcore] = CLOTH
    # ---- upper cape: the sheet hanging behind the back above the waist
    cape = (lab == BODY) & (z >= R.CLOTH_TOP) & (z < 1.32) & (y > 0.075)
    lab[cape] = CAPE_UP
    # make labels consistent across UV seams (same position -> same label: take the representative's)
    lab = lab[rep]
    return lab


if __name__ == '__main__':
    import sys
    dd = np.load(sys.argv[1])
    lab = compute(dd['co'], dd['tris'])
    print('counts', {k: int(v) for k, v in zip(['body', 'staff', 'shield', 'cloth', 'cape_up', 'leg'], np.bincount(lab, minlength=6))})
    np.save(sys.argv[2], lab)

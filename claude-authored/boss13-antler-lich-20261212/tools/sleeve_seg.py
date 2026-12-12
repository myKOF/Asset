"""Sleeve membership (shared by build_rig.py and offline checks). Coordinates: final armature space."""
import numpy as np


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def sleeve_membership(co, arm_share, props, sx, z_top, edges, z_bot=0.45, x_min=0.10, margin=0.03, ramp=0.05,
                      dz=0.05, dth=np.radians(10), iters=10):
    """m in [0,1]: how much a vertex belongs to the hanging sleeve on side sx (+1 left, -1 right).
    Below the arm the robe is a closed ring around the body axis and the sleeve flaps stick out of it.
    Ring radius per (height, angle) bin = the smallest radius in that bin and its two angular neighbours
    (a bin may hold only flap points); flap = further out than the ring. The raw label is then smoothed over the
    mesh (edges: welded vertex pairs) so neighbouring vertices do not flip between sleeve and robe."""
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    r = np.hypot(x, y); th = np.arctan2(y, x)
    zone = (~props) & (z < z_top) & (z > z_bot)
    zb = np.floor((z - z_bot) / dz).astype(int); nt = int(round(2 * np.pi / dth))
    tb = np.floor((th + np.pi) / dth).astype(int) % nt
    nz = zb[zone].max() + 1 if zone.any() else 1
    mn = np.full((nz, nt), np.inf)
    idx = np.where(zone)[0]
    np.minimum.at(mn, (zb[idx], tb[idx]), r[idx])
    ring_bin = np.minimum(np.minimum(mn, np.roll(mn, 1, axis=1)), np.roll(mn, -1, axis=1))
    ring = np.full(len(co), np.inf)
    ring[idx] = ring_bin[zb[idx], tb[idx]]
    m = smoothstep((r - ring - margin) / ramp)
    m = np.maximum(m, smoothstep((arm_share - 0.35) / 0.3))
    m = np.where(zone, m * smoothstep((x * sx - x_min) / 0.05), 0.0)
    a, b = edges[:, 0], edges[:, 1]
    deg = np.bincount(np.r_[a, b], minlength=len(co)).astype(float)
    keep = zone | (m > 0)
    for _ in range(iters):
        acc = np.bincount(a, weights=m[b], minlength=len(co)) + np.bincount(b, weights=m[a], minlength=len(co))
        m = np.where(keep & (deg > 0), 0.5 * m + 0.5 * acc / np.maximum(deg, 1), m)
    return smoothstep((m - 0.3) / 0.4) * zone


def welded_edges(co, faces, tol=2e-4):
    """Mesh edges, plus links between vertices that share a position (UV-seam duplicates)."""
    e = np.r_[faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]
    key = np.round(co / tol).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    order = np.argsort(inv)
    same = order[:-1][inv[order[:-1]] == inv[order[1:]]], order[1:][inv[order[:-1]] == inv[order[1:]]]
    e = np.r_[e, np.c_[same[0], same[1]]]
    e = np.sort(e, axis=1)
    return np.unique(e, axis=0)

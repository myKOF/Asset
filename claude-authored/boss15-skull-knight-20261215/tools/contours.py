"""Closed cross-section loops of a triangle mesh against a plane, with area and area centroid.

Library: loops(co, tris, origin, normal) -> list of dict(pts (n,3), area, centroid (3,))
"""
import numpy as np
from collections import defaultdict


def loops(co, tris, origin, normal, nd=5):
    normal = np.asarray(normal, float); normal /= np.linalg.norm(normal)
    s = (co - origin) @ normal
    st = s[tris]
    hit = np.where((st.min(1) < 0) & (st.max(1) > 0))[0]
    # each crossing point is identified by its (sorted) edge, so neighbouring triangles share it
    segs = []
    seg_tri = {}
    pt = {}
    for i in hit:
        e = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            va, vb = tris[i, a], tris[i, b]
            if (s[va] < 0) != (s[vb] < 0):
                pa, pb = co[va], co[vb]
                key = tuple(np.round(np.minimum(pa, pb) if tuple(pa) < tuple(pb) else np.minimum(pb, pa), nd)) + \
                    tuple(np.round(np.maximum(pa, pb) if tuple(pa) < tuple(pb) else np.maximum(pb, pa), nd))
                key = tuple(sorted([tuple(np.round(pa, nd)), tuple(np.round(pb, nd))]))
                w = s[va] / (s[va] - s[vb])
                pt[key] = pa + w * (pb - pa)
                e.append(key)
        if len(e) == 2:
            segs.append(tuple(e))
            seg_tri[tuple(sorted(e))] = i
    adj = defaultdict(list)
    for a, b in segs:
        adj[a].append(b); adj[b].append(a)
    seen = set()
    out = []
    # basis in the plane
    u = np.cross(normal, [0, 0, 1.0] if abs(normal[2]) < 0.9 else [1.0, 0, 0]); u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    for start in adj:
        if start in seen:
            continue
        chain = [start]; seen.add(start)
        cur = start
        while True:
            nxt = [n for n in adj[cur] if n not in seen]
            if not nxt:
                break
            cur = nxt[0]; seen.add(cur); chain.append(cur)
        P = np.array([pt[k] for k in chain])
        if len(P) < 3:
            continue
        x, y = (P - origin) @ u, (P - origin) @ v
        a = x * np.roll(y, -1) - np.roll(x, -1) * y
        A = a.sum() / 2
        if abs(A) < 1e-7:
            c2 = np.array([x.mean(), y.mean()])
        else:
            c2 = np.array([((x + np.roll(x, -1)) * a).sum(), ((y + np.roll(y, -1)) * a).sum()]) / (6 * A)
        C = origin + u * c2[0] + v * c2[1]
        C = C - ((C - origin) @ normal) * normal
        tl = [seg_tri.get(tuple(sorted((chain[k], chain[(k + 1) % len(chain)])))) for k in range(len(chain))]
        out.append(dict(pts=P, tris=[t for t in tl if t is not None], xy=np.stack([x, y], 1), uv=(u, v), area=abs(A), centroid=C,
                        closed=adj[chain[0]].__contains__(chain[-1]) if len(chain) > 2 else False))
    return out


def nearest_loop(ls, guess, min_area=0.0):
    c = [l for l in ls if l['area'] >= min_area]
    if not c:
        return None
    return min(c, key=lambda l: np.linalg.norm(l['centroid'] - guess))


def inside(loop, p, origin):
    """2D point-in-polygon test of point p (projected into the loop's plane)."""
    u, v = loop['uv']
    q = np.array([(p - origin) @ u, (p - origin) @ v])
    xy = loop['xy']
    x0, y0 = xy[:, 0], xy[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    cross = ((y0 > q[1]) != (y1 > q[1])) & (q[0] < (x1 - x0) * (q[1] - y0) / (y1 - y0 + 1e-12) + x0)
    return cross.sum() % 2 == 1

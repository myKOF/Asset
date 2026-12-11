"""Quick numeric check of scythe key poses in rest-chest space (no Blender). python design.py"""
import numpy as np
P0 = np.array([-0.064, -0.194, 1.546]); S0 = np.array([-0.439, -0.011, 0.898]); B0 = np.array([-0.877, -0.212, -0.431])
def frame(S, B):
    y = S / np.linalg.norm(S); z = B - B @ y * y; z /= np.linalg.norm(z); return np.c_[np.cross(y, z), y, z]
F0 = frame(S0, B0)
POLD = P0.copy()
P0 = POLD + S0 * (0.2325 - 0.687)          # pivot between the new grips (right: handle middle, left: lower quarter)
loc = lambda p: F0.T @ (np.array(p) - P0)
TIP, BUTT, TOP = loc([-0.55, -0.31, 1.13]), loc(POLD - 1.003 * S0), loc(POLD + 0.599 * S0)
WR = {'L': loc(np.array([0.06, -0.14, 1.45]) + S0 * (0.04 - 0.560)), 'R': loc(np.array([-0.18, -0.14, 1.63]) + S0 * (0.425 - 0.814))}
SH = {'L': np.array([0.17, 0.02, 1.73]), 'R': np.array([-0.17, 0.02, 1.73])}
def segd(p, a, b):
    ab = b - a; t = np.clip((p - a) @ ab / (ab @ ab), 0, 1); return np.linalg.norm(p - (a + t * ab))
def rot(axis, deg):
    a = np.array(axis, float); a /= np.linalg.norm(a); t = np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
def swing(A, S, deg):
    A = np.array(A, float); A /= np.linalg.norm(A); S = np.array(S, float); S = S - S @ A * A; S /= np.linalg.norm(S)
    s = rot(A, deg) @ S; return s, np.cross(A, s)
def check(name, P, S, B):
    F = frame(np.array(S, float), np.array(B, float)); P = np.array(P, float)
    w = lambda l: P + F @ l
    tip, butt, top = w(TIP), w(BUTT), w(TOP)
    clr = min(min(segd(butt + (top - butt) * k / 40, np.array([0, 0, 1.25]), np.array([0, 0.01, 1.74])) - 0.15,
                  segd(butt + (top - butt) * k / 40, np.array([0, -0.01, 1.83]), np.array([0, -0.03, 2.06])) - 0.11)
              for k in range(41))
    reach = {s: np.linalg.norm(w(WR[s]) - SH[s]) - 0.49 for s in 'LR'}
    print(f'{name:10s} tip {np.round(tip, 2)} butt {np.round(butt, 2)} top {np.round(top, 2)} '
          f'clear {clr:+.2f} reachL {reach["L"]:+.2f} R {reach["R"]:+.2f}')
if __name__ == '__main__':
    check('rest', P0, S0, B0)

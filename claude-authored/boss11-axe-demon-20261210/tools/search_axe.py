import bpy, numpy as np, math, itertools, re
from mathutils import Vector, Matrix
FPS = 30
src = open(r'C:/Users/alway/AppData/Local/Temp/claude/s/757627195467/scratchpad/boss11/build.py', encoding='utf-8').read()
a = src.index('def _rot('); b = src.index('ARMS0 = dict(')
sc = bpy.context.scene
rig = bpy.data.objects['BOSS11_Armature']; axe = bpy.data.objects['BOSS11_Axe']
rig.animation_data.action = bpy.data.actions['Die']
AXE_PTS = [v.co.copy() for v in axe.data.vertices][::3]   # simulate_axe subsamples again by 3
g = dict(np=np, math=math, Matrix=Matrix, Vector=Vector, FPS=FPS, AXE_PTS=AXE_PTS)
exec(src[a:b], g)
sim = g['simulate_axe']
sc.frame_set(5); M5 = axe.matrix_world.copy()
sc.frame_set(6); M6 = axe.matrix_world.copy()
vh = (M6.translation - M5.translation) * FPS
P = np.array([tuple(v.co) for v in axe.data.vertices])[::9]
body = bpy.data.objects['BOSS11_Body']
BODY = {}
for f in range(7, 81):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); ev.to_mesh_clear()
    BODY[f] = co.reshape(-1, 3)[::4]
def pts(M):
    R = np.array(M.to_3x3()); t = np.array(M.translation)
    return P @ R.T + t
def gap(W, B):
    d = 9.0
    for i in range(0, len(W), 100):
        d = min(d, float(np.sqrt(((W[i:i+100, None, :] - B[None, :, :]) ** 2).sum(2)).min()))
    return d
res = []
for vx, vy, wy, wz in itertools.product((-1.4, -0.9, -0.4, 0.4, 0.9, 1.4), (-0.2, -0.6, -1.0), (-2.0, -0.5, 1.0, 2.5), (-3.0, -1.0, 1.0, 3.0)):
    out = sim(M6, tuple(vh + Vector((vx, vy, 0.1))), (0.0, wy, wz), 75, sub=20)
    # frame k of out = clip frame 6 + k
    worst = min(gap(pts(out[f - 6]), BODY[f]) for f in range(9, 81, 3))
    if worst > 0.05:
        W = pts(out[-1])
        res.append((vx * vx + vy * vy + 0.04 * (wy * wy + wz * wz), vx, vy, wy, wz, round(worst, 3),
                    round(W[:, 0].min(), 2), round(W[:, 0].max(), 2), round(W[:, 1].min(), 2), round(W[:, 1].max(), 2)))
res.sort()
print('NFOUND', len(res))
for r in res[:10]:
    print('CAND', r)

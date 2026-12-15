"""Edge stretch of the skinned body in a pose: counts badly stretched / squashed edges per region pair and
renders a heat image (red = stretched, blue = squashed).

blender -b RIG.blend -P stretch.py -- OUT_PREFIX pose|action:frame [render]
"""
import bpy, sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as Q

a = sys.argv[sys.argv.index('--') + 1:]
OUT, POSE = a[0], a[1]
RENDER = len(a) > 2
rig, body = Q.objects()
me = body.data
rest = np.array([v.co[:] for v in me.vertices])
if ':' in POSE:
    Q.set_action(POSE)
else:
    Q.apply_pose(POSE)
dg = bpy.context.evaluated_depsgraph_get()
ev = body.evaluated_get(dg).to_mesh()
cur = np.array([v.co[:] for v in ev.vertices])
E = np.array([e.vertices[:] for e in me.edges])
l0 = np.linalg.norm(rest[E[:, 0]] - rest[E[:, 1]], axis=1)
l1 = np.linalg.norm(cur[E[:, 0]] - cur[E[:, 1]], axis=1)
ratio = l1 / np.maximum(l0, 1e-6)
lab = np.array([x.value for x in me.attributes['lab'].data])
names = ['body', 'staff', 'shield', 'cloth', 'cape', 'leg']
bad = (ratio > 1.6) | (ratio < 0.45)
print('STRETCH', POSE, 'edges', len(E), 'stretched>1.6', int((ratio > 1.6).sum()), 'squashed<0.45', int((ratio < 0.45).sum()),
      'shield max dev', round(float(np.abs(ratio[(lab[E[:, 0]] == 2) & (lab[E[:, 1]] == 2)] - 1).max()), 6))
pairs = {}
for i in np.where(bad)[0]:
    k = '-'.join(sorted((names[lab[E[i, 0]]], names[lab[E[i, 1]]])))
    pairs[k] = pairs.get(k, 0) + 1
print('  by region', pairs)
dl = np.abs(l1 - l0)
big = bad & (dl > 0.015)
print('  real (>1.5cm change)', int(big.sum()))
pairs = {}
for i in np.where(big)[0]:
    k = '-'.join(sorted((names[lab[E[i, 0]]], names[lab[E[i, 1]]])))
    pairs[k] = pairs.get(k, 0) + 1
print('  real by region', pairs)
for i in np.argsort(-(dl * bad))[:12]:
    c = (rest[E[i, 0]] + rest[E[i, 1]]) / 2
    def top(vi):
        gs = sorted(me.vertices[vi].groups, key=lambda g: -g.weight)[:2]
        return ','.join(f'{body.vertex_groups[g.group].name}:{g.weight:.2f}' for g in gs)
    print('   worst', round(float(ratio[i]), 2), 'd', round(float(dl[i]), 3), names[lab[E[i, 0]]], names[lab[E[i, 1]]], 'at rest', np.round(c, 2),
          '|', top(E[i, 0]), '|', top(E[i, 1]))
if RENDER:
    lr = np.log(np.maximum(ratio, 1e-3))
    vmax = np.zeros(len(rest)); vmin = np.zeros(len(rest))
    np.maximum.at(vmax, E[:, 0], lr); np.maximum.at(vmax, E[:, 1], lr)
    np.minimum.at(vmin, E[:, 0], lr); np.minimum.at(vmin, E[:, 1], lr)
    col = me.color_attributes.new('st', 'FLOAT_COLOR', 'POINT')
    for i in range(len(rest)):
        s = vmax[i] if vmax[i] > -vmin[i] else vmin[i]
        t = min(1.0, abs(s) / math.log(2.0))
        c = (0.8, 0.8 - 0.7 * t, 0.8 - 0.7 * t) if s > 0 else (0.8 - 0.7 * t, 0.8 - 0.7 * t, 0.8)
        col.data[i].color = (*c, 1)
    Q.vertex_colour_material(body, 'st', emit=False)
    Q.render_views(f'{OUT}_{POSE.replace(":", "-")}_stretch', standard=True)

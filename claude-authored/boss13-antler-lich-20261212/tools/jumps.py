"""Per-frame world rotation change of arm / sleeve bones.
blender -b boss13.blend -P jumps.py -- CLIP [CLIP...]"""
import bpy, sys, math
a = sys.argv[sys.argv.index('--') + 1:]
rig = bpy.data.objects['BOSS13_Armature']
sc = bpy.context.scene
NAMES = [s + n for s in ('Left', 'Right') for n in ('Arm', 'ForeArm', 'Hand', 'Sleeve1', 'Sleeve2')]
for clip in a:
    act = bpy.data.actions[clip]
    rig.animation_data.action = act
    try: rig.animation_data.action_slot = act.slots[0]
    except Exception: pass
    f0, f1 = map(int, act.frame_range)
    prev = None
    rows = []
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        cur = {n: (rig.pose.bones[n].matrix.to_quaternion(), rig.pose.bones[n].head.copy()) for n in NAMES}
        if prev:
            d = {n: math.degrees(prev[n][0].rotation_difference(cur[n][0]).angle) for n in NAMES}
            d = {n: min(v, 360.0 - v) for n, v in d.items()}   # q and -q are the same rotation
            rows.append((f, d))
        prev = cur
    print('CLIP', clip)
    for n in NAMES:
        vals = [(r[1][n], r[0]) for r in rows]
        mx = max(vals)
        med = sorted(v for v, _ in vals)[len(vals) // 2]
        top = sorted(vals, reverse=True)[:4]
        print('  %-14s max %6.1f deg at f%d  median %5.1f  top %s' % (n, mx[0], mx[1], med, [(round(v, 1), f) for v, f in top]))

import bpy, sys
AUD = "C:/Users/alway/.claude/plugins/cache/keyframe-coach/keyframe-coach/0.2.0/skills/keyframe-coach/scripts/audit.py"
exec(open(AUD).read())
rig = bpy.data.objects['BOSS13_Armature']
for name in ('Walk', 'Attack1', 'Attack2', 'Attack3', 'Die'):
    act = bpy.data.actions[name]
    rig.animation_data.action = act
    try:
        rig.animation_data.action_slot = act.slots[0]
    except Exception:
        pass
    audit('BOSS13_Armature', engine='', loop=(name == 'Walk'))
# idle continuity: every clip starts (and attacks end) on Walk frame 0
import math
def pose(name, f):
    act = bpy.data.actions[name]; rig.animation_data.action = act
    try: rig.animation_data.action_slot = act.slots[0]
    except Exception: pass
    bpy.context.scene.frame_set(f)
    return {pb.name: (pb.matrix.copy()) for pb in rig.pose.bones}
idle = pose('Walk', 0)
for name in ('Attack1', 'Attack2', 'Attack3', 'Die'):
    n = int(bpy.data.actions[name].frame_range[1])
    for f in ([0, n] if name != 'Die' else [0]):
        p = pose(name, f)
        dpos = max((p[b].translation - idle[b].translation).length for b in p)
        print('CONT %s f%d max bone offset vs idle %.5f m' % (name, f, dpos))

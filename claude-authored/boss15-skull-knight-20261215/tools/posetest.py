"""Stress-pose the BOSS15 rig and render it.  blender -b RIG.blend -P posetest.py -- OUT_PREFIX pose [tex|dom]"""
import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as Q
a = sys.argv[sys.argv.index('--') + 1:]
OUT, POSE = a[0], a[1]
MODE = a[2] if len(a) > 2 else 'tex'
rig, body = Q.objects()
if ':' in POSE:
    Q.set_action(POSE)
else:
    Q.apply_pose(POSE)
if MODE == 'dom':
    Q.dominant_colours(body)
Q.render_views(f'{OUT}_{POSE.replace(":", "-")}_{MODE}', standard=MODE == 'dom')
print('POSE_OK')

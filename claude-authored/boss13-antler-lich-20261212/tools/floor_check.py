import bpy, numpy as np
rig = bpy.data.objects['BOSS13_Armature']; body = bpy.data.objects['BOSS13_Body']
body.modifiers['Armature'].show_viewport = True
vg = body.vertex_groups
skip = {vg['Staff'].index, vg['Fx_Orb'].index}
keep = np.array([not any(g.group in skip and g.weight > 0.5 for g in v.groups) for v in body.data.vertices])
for name in ('Walk', 'Attack1', 'Attack2', 'Attack3'):
    act = bpy.data.actions[name]; rig.animation_data.action = act
    try: rig.animation_data.action_slot = act.slots[0]
    except Exception: pass
    n = int(act.frame_range[1]); zs = []
    for f in range(0, n + 1, 2):
        bpy.context.scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg); m = ev.to_mesh()
        z = np.array([v.co.z for v in m.vertices]); ev.to_mesh_clear()
        zs.append(z[keep].min())
    zs = np.array(zs)
    print('FLOOR %s min %.3f at f%d  (f0 %.3f)  max-of-min %.3f' % (name, zs.min(), 2 * zs.argmin(), zs[0], zs.max()))

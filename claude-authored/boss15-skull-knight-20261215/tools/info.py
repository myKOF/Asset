import bpy, sys, mathutils
from collections import Counter, defaultdict
argv = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=argv[0])
for o in bpy.data.objects:
    print('OBJ', o.name, o.type, 'parent=', o.parent and o.parent.name, 'loc', tuple(round(v, 3) for v in o.location), 'rot', tuple(round(v, 3) for v in o.rotation_euler), 'scale', tuple(round(v, 3) for v in o.scale))
    if o.type == 'MESH':
        me = o.data
        print('  verts', len(me.vertices), 'polys', len(me.polygons), 'mats', [m.name for m in me.materials])
        mw = o.matrix_world
        xs = [mw @ v.co for v in me.vertices]
        mn = [min(p[i] for p in xs) for i in range(3)]
        mx = [max(p[i] for p in xs) for i in range(3)]
        print('  bbox', [round(v, 3) for v in mn], [round(v, 3) for v in mx])
        print('  vgroups', len(o.vertex_groups))
        cnt = Counter()
        inf = Counter()
        for v in me.vertices:
            gs = [g for g in v.groups if g.weight > 0.001]
            inf[len(gs)] += 1
            if gs:
                best = max(gs, key=lambda g: g.weight)
                cnt[o.vertex_groups[best.group].name] += 1
        print('  influences', sorted(inf.items()))
        for k, n in cnt.most_common():
            print('   dom', k, n)
        for m in o.modifiers:
            print('  mod', m.type, getattr(m, 'object', None))
    if o.type == 'ARMATURE':
        for b in o.data.bones:
            print('  BONE', b.name, 'parent=', b.parent and b.parent.name, 'head', tuple(round(v, 3) for v in (o.matrix_world @ b.head_local)), 'tail', tuple(round(v, 3) for v in (o.matrix_world @ b.tail_local)))
for a in bpy.data.actions:
    print('ACTION', a.name, a.frame_range[:])
for im in bpy.data.images:
    print('IMG', im.name, im.size[:])

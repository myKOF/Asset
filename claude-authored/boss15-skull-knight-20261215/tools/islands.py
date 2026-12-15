"""Connected components of the welded mesh (vertices merged by position)."""
import bpy, sys, bmesh
from collections import defaultdict, Counter
a = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a[0])
o = bpy.data.objects['Mesh_0']
me = o.data
key = {}
rep = []
for v in me.vertices:
    k = tuple(round(c, 5) for c in v.co)
    rep.append(key.setdefault(k, len(key)))
par = list(range(len(key)))
def f(x):
    while par[x] != x:
        par[x] = par[par[x]]; x = par[x]
    return x
for e in me.edges:
    a1, b1 = f(rep[e.vertices[0]]), f(rep[e.vertices[1]])
    if a1 != b1: par[a1] = b1
comp = defaultdict(list)
for v in me.vertices:
    comp[f(rep[v.index])].append(v.index)
print('UV-split verts', len(me.vertices), 'welded', len(key), 'components', len(comp))
for c, vs in sorted(comp.items(), key=lambda kv: -len(kv[1]))[:40]:
    xs = [me.vertices[i].co for i in vs]
    mn = [round(min(p[i] for p in xs), 3) for i in range(3)]
    mx = [round(max(p[i] for p in xs), 3) for i in range(3)]
    dom = Counter()
    for i in vs:
        gs = me.vertices[i].groups
        if gs:
            g = max(gs, key=lambda g: g.weight); dom[o.vertex_groups[g.group].name.replace('mixamorig:', '')] += 1
    print('COMP', len(vs), mn, mx, dom.most_common(3))
# boundary (open) edges count
bm = bmesh.new(); bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
print('welded bm verts', len(bm.verts), 'boundary edges', sum(1 for e in bm.edges if e.is_boundary), 'nonmanifold', sum(1 for e in bm.edges if not e.is_manifold))

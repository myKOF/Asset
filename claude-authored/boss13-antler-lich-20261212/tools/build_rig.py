# BOSS13 build, part 2 (exec'd by build.py after segmentation): rip props, skeleton, weights, clips, export.
# Names used from build.py: body, me, sc, CO, NV, STAFF, ORB, TOP, cen, SD, T_GRIP, OC, V, Z0, D, FPS, OUT, NAME, STAGE,
# debug_render, line_dist, BONES, ORB_R

# ================================================================ rip the props off the body
PROP = np.zeros(NV, np.int32); PROP[STAFF] = 1; PROP[ORB] = 2
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table()
LAY = bm.verts.layers.int.new('prop')
for v in bm.verts:
    v[LAY] = int(PROP[v.index])
nv0 = len(bm.verts)
for kind in (1, 2):
    faces = [fc for fc in bm.faces if sum(v[LAY] == kind for v in fc.verts) * 2 > len(fc.verts)]
    res = bmesh.ops.split(bm, geom=faces, use_only_faces=True)
    newf = {g for g in res['geom'] if isinstance(g, bmesh.types.BMFace)}
    for fc in newf:
        for v in fc.verts:
            v[LAY] = kind
    # copies left behind on the body side belong to the body
    keep = {v for fc in newf for v in fc.verts}
    for fc in bm.faces:
        if fc in newf:
            continue
        for v in fc.verts:
            if v not in keep and v[LAY] == kind:
                v[LAY] = 0
bm.verts.index_update(); bm.to_mesh(me); bm.free(); me.update()
verts = me.vertices
NV = len(verts)
CO = np.array([v.co[:] for v in verts])
_p = np.zeros(NV, dtype=np.int32); me.attributes['prop'].data.foreach_get('value', _p)
me.attributes.remove(me.attributes['prop'])
STAFF = _p == 1; ORB = _p == 2; PROPS = STAFF | ORB
dist, tt = line_dist(CO, cen, SD)
print('RIP verts', nv0, '->', NV, 'staff', int(STAFF.sum()), 'orb', int(ORB.sum()))

# ================================================================ skeleton
P_GRIP = Vector(cen + SD * T_GRIP)                    # staff pivot: on the shaft axis inside the fist
S_REST = Vector(SD)
_f = Vector((0, -1, 0)); B_REST = (_f - _f.dot(S_REST) * S_REST).normalized()   # skull faces forward
_sk = CO[STAFF & (tt > T_GRIP + 0.38)]
P_SKULL = Vector(_sk.mean(0))                          # staff skull centre (spell launch point)
_lo = CO[STAFF]; BOT_T, TOP_T = float(tt[STAFF].min()), float(tt[STAFF].max())
P_ORB = Vector(OC)
print('STAFF grip', tuple(round(x, 3) for x in P_GRIP), 'skull', tuple(round(x, 3) for x in P_SKULL),
      't %.3f..%.3f' % (BOT_T, TOP_T), 'ORB', tuple(round(x, 3) for x in P_ORB))

arm_data = bpy.data.armatures.new('BOSS13_Armature')
rig = bpy.data.objects.new('BOSS13_Armature', arm_data)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
for n, par, h, t in BONES:
    eb = arm_data.edit_bones.new(n)
    eb.head, eb.tail = V(*h), V(*t)
    d = (eb.tail - eb.head).normalized()
    eb.align_roll(Vector((0, -1, 0)) if abs(d.z) > 0.7 else Vector((0, 0, 1)))
for n, par, h, t, roll in (('Staff', 'Hips', P_GRIP, P_GRIP + S_REST * 0.3, B_REST),
                           ('Fx_Staff', 'Staff', P_SKULL, P_SKULL + S_REST * 0.1, B_REST),
                           ('Fx_Orb', 'Hips', P_ORB, P_ORB + Vector((0, 0, 0.1)), Vector((0, -1, 0)))):
    eb = arm_data.edit_bones.new(n)
    eb.head, eb.tail = h, t
    eb.align_roll(roll)
    eb.parent = arm_data.edit_bones[par]
for n, par, h, t in BONES:
    if par:
        e = arm_data.edit_bones[n]
        e.parent = arm_data.edit_bones[par]
        e.use_connect = (e.head - e.parent.tail).length < 1e-6
bpy.ops.object.mode_set(mode='OBJECT')
BONE_NAMES = [b.name for b in arm_data.bones]
PROP_BONES = ('Staff', 'Fx_Staff', 'Fx_Orb')


# ================================================================ skin weights (body via a watertight proxy, props rigid)
def make_proxy(voxel):
    bpy.ops.object.select_all(action='DESELECT')
    px = body.copy(); px.data = body.data.copy(); px.name = 'WeightProxy'
    sc.collection.objects.link(px)
    bm = bmesh.new(); bm.from_mesh(px.data); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.where(PROPS)[0]], context='VERTS')
    bm.to_mesh(px.data); bm.free()
    rm = px.modifiers.new('remesh', 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = voxel
    bpy.context.view_layer.objects.active = px; px.select_set(True)
    bpy.ops.object.modifier_apply(modifier='remesh')
    bm = bmesh.new(); bm.from_mesh(px.data); bm.verts.ensure_lookup_table()
    seen, shells = set(), []
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        st, comp = [v0], []
        seen.add(v0.index)
        while st:
            x = st.pop(); comp.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index); st.append(y)
        shells.append(comp)
    shells.sort(key=len, reverse=True)
    drop = [v for c in shells[1:] for v in c]
    print('PROXY shells', len(shells), 'kept', len(shells[0]), 'dropped verts', len(drop))
    bmesh.ops.delete(bm, geom=drop, context='VERTS')
    bm.to_mesh(px.data); bm.free()
    px.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    used = {g.group for v in px.data.vertices for g in v.groups if g.weight > 0.01}
    empty = [g.name for g in px.vertex_groups if g.index not in used]
    print('PROXY voxel', voxel, 'verts', len(px.data.vertices), 'empty', empty)
    return px, empty


for n in PROP_BONES:
    arm_data.bones[n].use_deform = False
for voxel in (0.014, 0.018, 0.022, 0.012, 0.026):
    proxy, empty = make_proxy(voxel)
    if not empty:
        break
    bpy.data.objects.remove(proxy, do_unlink=True)
else:
    raise SystemExit('bone heat weighting failed for every voxel size')
for n in PROP_BONES:
    arm_data.bones[n].use_deform = True
bpy.ops.object.select_all(action='DESELECT')
for n in BONE_NAMES:
    body.vertex_groups.new(name=n)
dt = body.modifiers.new('xfer', 'DATA_TRANSFER')
dt.object = proxy; dt.use_vert_data = True; dt.data_types_verts = {'VGROUP_WEIGHTS'}
dt.vert_mapping = 'POLYINTERP_NEAREST'; dt.layers_vgroup_select_src = 'ALL'; dt.layers_vgroup_select_dst = 'NAME'
bpy.context.view_layer.objects.active = body; body.select_set(True)
bpy.ops.object.modifier_apply(modifier='xfer')
bpy.data.objects.remove(proxy, do_unlink=True)
vg = body.vertex_groups
gname = {g.index: g.name for g in vg}
SEG = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm_data.bones}


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + t * ab)).length


REACH = {n: 0.45 for n in BONE_NAMES}
REACH.update({s + n: r for s in ('Left', 'Right') for n, r in (('Hand', 0.075), ('Fingers', 0.065),
                                                                ('ForeArm', 0.24), ('Arm', 0.30))})
BODY_BONES = [n for n in BONE_NAMES if n not in PROP_BONES]
W = []
fixed = 0
for v in verts:
    if STAFF[v.index]:
        W.append({vg['Staff'].index: 1.0}); continue
    if ORB[v.index]:
        W.append({vg['Fx_Orb'].index: 1.0}); continue
    w = {g.group: g.weight for g in v.groups if g.weight > 0 and gname[g.group] in BODY_BONES}
    keep = {k: x for k, x in w.items() if seg_dist(v.co, *SEG[gname[k]]) < REACH[gname[k]]}
    if not keep:
        near = min(BODY_BONES, key=lambda n: seg_dist(v.co, *SEG[n]))
        keep = {vg[near].index: 1.0}
    fixed += keep.keys() != w.keys()
    s = sum(keep.values())
    W.append({k: x / s for k, x in keep.items()})
print('FAR influences removed on verts', fixed)
body_idx = [i for i in range(NV) if not PROPS[i]]
kd = KDTree(len(body_idx))
for i in body_idx:
    kd.insert(verts[i].co, i)
kd.balance()
R = 0.035
for _ in range(2):
    new = list(W)
    for i in body_idx:
        acc, tot = {}, 0.0
        for co, j, dd in kd.find_range(verts[i].co, R):
            k = 1.0 - dd / R
            tot += k
            for g, x in W[j].items():
                acc[g] = acc.get(g, 0.0) + x * k
        new[i] = {g: x / tot for g, x in acc.items()}
    W = new
for v in verts:
    for gi in [g.group for g in v.groups]:
        vg[gi].remove([v.index])
    for g, x in W[v.index].items():
        if x > 0.002:
            vg[g].add([v.index], x, 'REPLACE')
bpy.context.view_layer.objects.active = body
bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
print('UNWEIGHTED', sum(1 for v in verts if not any(g.weight > 0 for g in v.groups)))
body.parent = rig
body.matrix_parent_inverse.identity()
ARM_MOD = body.modifiers.new('Armature', 'ARMATURE'); ARM_MOD.object = rig

if STAGE == 'weights':
    import colorsys
    pal = {vg[n].index: colorsys.hsv_to_rgb((k * 0.381) % 1, 0.85, 1) for k, n in enumerate(BONE_NAMES)}

    def wc(i):
        c = np.zeros(3)
        for g in verts[i].groups:
            c += np.array(pal[g.group]) * g.weight
        return tuple(c)
    debug_render('w', wc)
    raise SystemExit(0)

exec(compile((HERE / 'build_anim.py').read_text(encoding='utf-8'), str(HERE / 'build_anim.py'), 'exec'))

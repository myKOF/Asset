import hashlib, json, struct, sys
from pathlib import Path

def load(file):
    payload = Path(file).read_bytes()
    n = struct.unpack_from("<I", payload, 12)[0]
    return json.loads(payload[20:20+n]), memoryview(payload)[28+n:]

def read(data, index):
    j, b = data
    a = j["accessors"][index]
    v = j["bufferViews"][a["bufferView"]]
    size = {5126:4, 5125:4, 5123:2, 5121:1}[a["componentType"]]
    cols = {"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
    start = v.get("byteOffset", 0)+a.get("byteOffset",0)
    assert v.get("byteStride",size*cols)==size*cols
    return b[start:start+a["count"]*cols*size].tobytes()

def tracks(data):
    j,_=data
    result={}
    for anim in j["animations"]:
        for ch in anim["channels"]:
            target=ch["target"]
            sampler=anim["samplers"][ch["sampler"]]
            key=(anim["name"], j["nodes"][target["node"]]["name"], target["path"])
            result[key]=(sampler.get("interpolation","LINEAR"),read(data,sampler["input"]),read(data,sampler["output"]))
    return result

def image_digests(data, mat):
    j,b=data
    material=j["materials"][mat]
    pbr=material["pbrMetallicRoughness"]
    result={}
    for name, ref in {"baseColor":pbr["baseColorTexture"],"metallicRoughness":pbr["metallicRoughnessTexture"],"normal":material["normalTexture"]}.items():
        image=j["images"][j["textures"][ref["index"]]["source"]]
        view=j["bufferViews"][image["bufferView"]]
        start=view.get("byteOffset",0)
        result[name]=hashlib.sha256(b[start:start+view["byteLength"]]).hexdigest()
    return result

original=load(sys.argv[1])
reference=tracks(original)
for file in sys.argv[3:]:
    data=load(file)
    j,_=data
    cur=tracks(data)
    assert cur.keys()==reference.keys(), (file,len(cur),len(reference), list(set(reference)-set(cur))[:10])
    assert cur == reference, (file, 'animation samples differ')
    print(file, 'byte-identical animation channels', len(cur))
    nodes={n["name"]:n for n in j["nodes"]}
    baseline={n["name"]:n for n in original[0]["nodes"]}
    for name in baseline:
        compare=lambda model,n: {**{k:v for k,v in n.items() if k not in ("children","mesh","skin")}, "children":sorted(model["nodes"][i]["name"] for i in n.get("children",[]))}
        left,right=compare(original[0],baseline[name]),compare(j,nodes[name])
        assert left.keys()==right.keys(), (name,left,right)
        for key in left:
            if key in ("translation","rotation","scale"):
                assert max(abs(a-b) for a,b in zip(left[key],right[key],strict=True)) < 0.00001, (name,key)
            else:
                assert left[key]==right[key], (name,key,left,right)
    models = j["meshes"]
    body=models[nodes["BOSS11_Body"]["mesh"]]["primitives"][0]
    body_source=load(Path(sys.argv[2])/("BOSS11_"+Path(file).stem[-1]+".glb"))
    surface = body_source[0]["meshes"][0]["primitives"][0]
    assert body_source[0]["accessors"][surface["indices"]]["count"] == j["accessors"][body["indices"]]["count"] == 30000
    assert image_digests(body_source,0) == image_digests(data,body["material"]), (file,"body textures differ")
    print("BODY base color, metallic/roughness and normal maps are byte-identical to the supplied variant")
    weights = tuple(struct.iter_unpack("<ffff",read(data,body["attributes"]["WEIGHTS_0"])))
    assert all(abs(sum(vertex)-1)<0.0001 for vertex in weights), (file,"unnormalized weights")
    assert len(j["skins"][nodes["BOSS11_Body"]["skin"]]["joints"])==25
    ax_original=original[0]["meshes"][baseline["BOSS11_Axe"]["mesh"]]["primitives"]
    ax_variants=models[nodes["BOSS11_Axe"]["mesh"]]["primitives"]
    for a,b in zip(ax_original,ax_variants,strict=True):
        for field in ("POSITION","NORMAL","TEXCOORD_0"):
            assert read(original,a["attributes"][field])==read(data,b["attributes"][field]), (file,field)
        assert read(original,a["indices"])==read(data,b["indices"])
    print("AXE unchanged geometry, 25 joints and normalized weights for",len(weights),"vertices")

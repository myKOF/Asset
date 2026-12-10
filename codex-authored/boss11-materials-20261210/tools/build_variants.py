"""Transfer the approved BOSS11 rig to the two user-supplied texture variants."""
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix
from mathutils.kdtree import KDTree

PALETTES = {
    2: ((64, 70, 76), (173, 179, 183), (155, 163, 170), (118, 125, 131)),
    3: ((68, 41, 24), (190, 147, 94), (172, 123, 73), (142, 96, 53)),
}
CLIPS = {"Walk", "Attack1", "Attack2", "Attack3", "Die"}


def linear(rgb):
    rgb = np.array(rgb) / 255
    return np.where(rgb < 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def textured_metal(material, tier, dark, light):
    base = material.node_tree.nodes.get("Principled BSDF").inputs["Base Color"]
    node = base.links[0].from_node
    original = node.image
    width, height = original.size
    rgba = np.empty(width * height * 4, dtype=np.float32)
    original.pixels.foreach_get(rgba)
    luminance = rgba.reshape(-1, 4)[:, :3] @ [0.2126, 0.7152, 0.0722]
    low, high = np.percentile(luminance, [2, 98])
    shade = np.clip((luminance - low) / (high - low), 0, 1)[:, None]
    pixels = np.rint(np.array(dark) + shade * (np.array(light) - dark)).astype(np.uint8)
    pixels = pixels.reshape(height, width, 3)[::-1]

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    scanlines = b"".join(b"\0" + row.tobytes() for row in pixels)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(scanlines, 9)) + chunk(b"IEND", b"")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / f"BOSS11_Axe_Metal_Lv{tier}.png"
        file.write_bytes(png)
        node.image = bpy.data.images.load(str(file))
        node.image.pack()


def recolor_axe(axe, tier):
    dark, light, edge, rune = PALETTES[tier]
    materials = {slot.material.name: slot.material for slot in axe.material_slots}
    metal = materials["Axe_Iron"]
    textured_metal(metal, tier, dark, light)
    metal.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.48
    for name, rgb, metallic, roughness in (
        ("Axe_HotEdge", edge, 0.84, 0.36),
        ("Axe_Rune", rune, 0.58, 0.49),
    ):
        shader = materials[name].node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (*linear(rgb), 1)
        shader.inputs["Metallic"].default_value = metallic
        shader.inputs["Roughness"].default_value = roughness
        shader.inputs["Emission Strength"].default_value = 0


def transfer_body(body, variant):
    tree = KDTree(len(body.data.vertices))
    for vertex in body.data.vertices:
        tree.insert(vertex.co, vertex.index)
    tree.balance()
    bpy.context.view_layer.update()
    transform = body.matrix_world.inverted() @ variant.matrix_world
    ground = min((transform @ vertex.co).z for vertex in variant.data.vertices)
    new_mesh = variant.data
    new_mesh.transform(Matrix.Translation((0, 0, -ground)) @ transform)
    group_names = [group.name for group in body.vertex_groups]
    weights = [
        [(body.vertex_groups[group.group].name, group.weight) for group in vertex.groups if group.weight > 0]
        for vertex in body.data.vertices
    ]
    mappings = [tree.find(vertex.co) for vertex in new_mesh.vertices]
    worst = max(distance for _, _, distance in mappings)
    if worst > 0.001:
        raise ValueError(f"Variant geometry differs from approved rig surface: {worst:.6f} m")
    bpy.data.objects.remove(variant, do_unlink=True)
    body.data = new_mesh
    groups = {name: body.vertex_groups.new(name=name) for name in group_names}
    for target, (_, source, _) in enumerate(mappings):
        if not weights[source]:
            raise ValueError(f"Source vertex {source} has no skin weights")
        for name, weight in weights[source]:
            groups[name].add([target], weight, "REPLACE")
    print(f"WEIGHTS_OK {len(mappings)} vertices, max rest distance {worst:.8f} m")


def build(original, path, output, tier):
    bpy.ops.wm.open_mainfile(filepath=str(original))
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    body = scene.objects["BOSS11_Body"]
    rig = scene.objects["BOSS11_Armature"]
    axe = scene.objects["BOSS11_Axe"]
    for name in CLIPS:
        bpy.data.actions[name].use_fake_user = True
    existing = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    variant, = [obj for obj in scene.objects if obj not in existing and obj.type == "MESH"]
    transfer_body(body, variant)
    recolor_axe(axe, tier)
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=False, do_recursive=True)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in (rig, body, axe):
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output / f"boss11_lv{tier}.blend"), compress=True)
    bpy.ops.export_scene.gltf(
        filepath=str(output / f"boss11_lv{tier}.glb"), export_format="GLB",
        use_selection=True, export_animation_mode="ACTIONS", export_force_sampling=True,
        export_frame_step=1, export_def_bones=True, export_skins=True, export_yup=True,
    )


if __name__ == "__main__":
    original, sources, output = map(Path, sys.argv[sys.argv.index("--") + 1:])
    output.mkdir(parents=True, exist_ok=True)
    for tier in PALETTES:
        build(original, sources / f"BOSS11_{tier}.glb", output, tier)

"""Pinned Blender worker. Rebind the sidebar only in an independent local scene."""
import hashlib
import json
from pathlib import Path
import re
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from blender_editability import embed_panel, modifier_inputs, modifier_path, modifier_value
from blender_furniture import TINT, require


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode())


def inspect_scene():
    """Read native data, never evaluate code in the blend. Track editable values separately."""
    data = bpy.data
    controls, layout, assets, shaders = {}, {}, {}, {}
    meshes = hashlib.sha256()
    for mesh in sorted(data.meshes, key=lambda m: m.name):
        meshes.update(mesh.name.encode())
        arrays = [(mesh.vertices, 'co', 3, 'f'), (mesh.loops, 'vertex_index', 1, 'i'),
                  (mesh.polygons, 'material_index', 1, 'i')]
        for source, name, n, dtype in arrays + [(uv.data, 'uv', 2, 'f') for uv in mesh.uv_layers]:
            values = np.empty(len(source)*n, dtype=dtype)
            source.foreach_get(name, values)
            meshes.update(values)
    for obj in data.objects:
        layout[obj.name] = [obj.type, obj.get('instance_id'), obj.get('asset_id'), obj.get('spacebuilder_id'),
                            obj.parent and obj.parent.name, obj.data and obj.data.name,
                            [m.material.name if m.material else None for m in obj.material_slots],
                            [m.name for m in obj.modifiers], obj.hide_render]
        values = {'位置': list(obj.location), '旋转': list(obj.rotation_euler), '比例': list(obj.scale)}
        for item in json.loads(obj.get('spacebuilder_ui_parameters', '[]')):
            values[item['key']] = obj[item['key']]
        paths = {fc.data_path for fc in obj.animation_data.drivers} if obj.animation_data else set()
        for mod in obj.modifiers:
            if mod.type != 'NODES' or not mod.node_group:
                continue
            for key in modifier_inputs(mod):
                if modifier_path(mod, key) in paths:
                    continue
                value = modifier_value(mod, key)
                if value is not None and not isinstance(value, bpy.types.ID):
                    values[mod.name+'/'+key] = list(value) if hasattr(value, '__len__') and not isinstance(value, str) else value
        controls['object/'+obj.name] = values
        if obj.type == 'LIGHT':
            assets[obj.name] = [obj.data.energy, list(obj.data.color)]
        if obj.type == 'CAMERA':
            assets[obj.name] = [obj.data.type, obj.data.lens, obj.data.sensor_width]
    for mat in data.materials:
        if not mat.node_tree:
            continue
        tree = mat.node_tree
        shaders[mat.name] = sorted((link.from_node.name, link.from_socket.identifier,
                                    link.to_node.name, link.to_socket.identifier) for link in tree.links)
        values = {}
        for node in tree.nodes:
            if node.type == 'TEX_IMAGE':
                values[node.name] = node.image and node.image.name
            if node.name in (TINT, 'SB_Surface') or node.type == 'BSDF_PRINCIPLED':
                for socket in node.inputs:
                    if not socket.is_linked and hasattr(socket, 'default_value'):
                        val = socket.default_value
                        values[node.name+'/'+socket.identifier] = list(val) if hasattr(val, '__len__') else val
        controls['material/'+mat.name] = values
    images = {i.name: sha(i.packed_file.data) for i in data.images if i.packed_file}
    return dict(objects=len(layout), meshes=len(data.meshes), images=len(images),
                layout=digest(layout), geometry=meshes.hexdigest(), textures=digest(images),
                lighting=digest(assets), shaders=digest(shaders), controls=controls)


def main():
    lock = json.loads((HERE.parent/'assets/blender-lock.json').read_text(encoding='utf8'))
    require(bpy.app.version_string == lock['version'] and bpy.app.build_hash.decode() == lock['build'],
            'Blender build mismatch')
    if not bpy.app.background:
        import control_panel
        bpy.context.preferences.view.show_splash = False
        if bpy.context.scene.get('spacebuilder_ui_language') == 'zh-CN':
            bpy.context.preferences.view.language = 'zh_HANS'
        control_panel.register()
        # Blender restores the default Item tab on the first window draw.
        bpy.app.timers.register(control_panel.open_control_sidebar, first_interval=1.0)
        return
    mode, src, target, origin = sys.argv[sys.argv.index('--')+1:]
    bpy.ops.wm.open_mainfile(filepath=src, load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    require(len(bpy.data.scenes) == 1 and 'spacebuilder_ui_language' in scene, 'Expected one marked scene')
    paths = []
    bpy.data.file_path_foreach(lambda obj, name, meta: paths.append(name) if name else None)
    require(not paths and not bpy.data.libraries, 'Pack external dependencies first')
    state = inspect_scene()
    if mode == 'derive':
        require(not Path(target).exists() and not Path(target).is_symlink(), 'Destination occupied')
        # Weak provenance references are not libraries to be loaded. Retain distinct
        # identities without retaining the local directory or resolving any donor.
        for obj in bpy.data.all_ids:
            weak = obj.library_weak_reference
            if weak:
                weak.filepath = '//origin/'+sha(weak.filepath.encode())+'.blend'
        embed_panel(scene['spacebuilder_ui_language'])
        # Blender purges orphan materials on save, including their packed images
        # on the next save. Keep those blocks in the example just like its source.
        for block in (*bpy.data.materials, *bpy.data.images):
            if not block.users:
                block.use_fake_user = True
        bpy.context.preferences.filepaths.file_preview_type = 'NONE'
        scene['spacebuilder_example_origin'] = origin
        scene['spacebuilder_auto_panel'] = True
        require('FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=target, compress=True,
                                                        relative_remap=False, copy=True), 'Cannot save copy')
    require(scene.get('spacebuilder_example_origin') == origin, 'Wrong native origin')
    panel = bpy.data.texts.get('Spacebuilder_Controls.py')
    require(panel and not panel.use_module and panel.as_string() == (HERE/'control_panel.py').read_text(encoding='utf8'),
            'Unexpected embedded panel')
    weak_paths = [a.library_weak_reference.filepath for a in bpy.data.all_ids if a.library_weak_reference]
    require(all(re.fullmatch(r'//origin/[a-f0-9]{64}\.blend', name.replace(chr(92), '/'))
                for name in weak_paths), 'Unrelocated path')
    print('EXAMPLE_STATE', json.dumps(dict(**state, weak=len(weak_paths)), sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()

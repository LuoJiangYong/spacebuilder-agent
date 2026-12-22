"""Private Blender worker for a single static, textured floor instance in a large project."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_instances import require, rigid
from probe_installation import geometry, samples

TINT = 'SpaceBuilder · 单件色调'


def as_rows(matrix):
    return [list(row) for row in matrix]


def fingerprint(root, selected, *, exclude_branch=False, additional=()):
    """Protect world inputs, oriented meshes, UVs, material slots and packed image bytes."""
    h = hashlib.sha256()
    images, meshes = set(), set()
    excluded = {root, *root.children_recursive} if exclude_branch else set()
    for other in additional:
        excluded.update([other, *other.children_recursive])
    for obj in sorted(bpy.context.scene.objects, key=lambda i: i.name):
        if obj in excluded:
            continue
        identity = [obj.name, obj.type, obj.parent.name if obj.parent else None,
                    obj.get('asset_id'), obj.get('instance_id'), as_rows(obj.matrix_parent_inverse)]
        if obj != root:
            identity.append(as_rows(obj.matrix_basis))
        if obj.type == 'MESH':
            data = obj.data
            identity.append(data.name)
            for mat in data.materials:
                identity.append(mat.name if mat else None)
                if mat and mat.node_tree:
                    for node in mat.node_tree.nodes:
                        if node.type != 'TEX_IMAGE' or not node.image:
                            continue
                        image = node.image
                        identity.append(image.name)
                        if image.packed_file and image.name not in images:
                            images.add(image.name)
                            h.update(image.packed_file.data)
            if data.name not in meshes:
                meshes.add(data.name)
                props = [(data.vertices, 'co', 3, 'f'), (data.loops, 'vertex_index', 1, 'i'),
                         (data.polygons, 'material_index', 1, 'i')]
                for source, prop, n, dtype in props + [(u.data, 'uv', 2, 'f') for u in data.uv_layers]:
                    values = np.empty(len(source)*n, dtype=dtype)
                    source.foreach_get(prop, values)
                    h.update(values)
        h.update(json.dumps(identity).encode())
    return dict(sha=h.hexdigest(), objects=len(bpy.context.scene.objects), meshes=len(meshes),
                packed=len(images), selected=selected.name)


def material_input(obj, images, expected, *, shared=False):
    mat, = obj.data.materials
    require(mat and (shared or mat.users == 1) and not mat.library and mat.node_tree, 'Unexpected material binding')
    tree = mat.node_tree
    shader, = [n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED']
    socket = shader.inputs['Base Color']
    tint = tree.nodes.get(TINT)
    if tint:
        require(tint.type == 'MIX_RGB' and tint.blend_type == 'MULTIPLY' and
                socket.links[0].from_node == tint and not tint.inputs[0].is_linked and
                tint.inputs[0].default_value == 1 and not tint.inputs[2].is_linked and not tint.mute,
                'Unexpected tint graph')
        value = list(tint.inputs[2].default_value)
    else:
        value = [1]*4
    require(np.allclose(value, expected, atol=1e-6), 'Tint changed')
    link, = (tint.inputs[1] if tint else socket).links
    require(link.from_node.type == 'TEX_IMAGE' and link.from_socket.name == 'Color', 'Expected base texture')
    texture = link.from_node.image
    packed = [hashlib.sha256(n.image.packed_file.data).hexdigest() for n in tree.nodes
              if n.type == 'TEX_IMAGE' and n.image and n.image.packed_file]
    require(sorted(packed) == sorted(images) and hashlib.sha256(texture.packed_file.data).hexdigest() == images[0],
            'Image identity changed')
    return tree, socket, tint, link.from_socket


def set_colour(obj, images, old, new):
    tree, socket, tint, source = material_input(obj, images, old)
    if old == new:
        return
    if new == [1]*4:
        tree.nodes.remove(tint)
        tree.links.new(source, socket)
    else:
        if not tint:
            tint = tree.nodes.new('ShaderNodeMixRGB')
            tint.name = tint.label = TINT
            tint.location = socket.node.location + type(socket.node.location)((-210, 180))
            tint.blend_type = 'MULTIPLY'
            tint.inputs[0].default_value = 1
            tree.links.new(source, tint.inputs[1])
            tree.links.new(tint.outputs[0], socket)
        tint.inputs[2].default_value = new


def measure(root, obj, host, target, record, colour, *, shared=False):
    points, faces, meta = geometry(root)
    base, tris, _ = geometry(host)
    require(meta['parts'] == 1 and len(faces) == record['triangles'], 'Mesh binding mismatch')
    require(np.max(np.abs(np.array(meta['matrix'])-target)) <= .00001, 'Placement mismatch')
    bounds = np.array([points.min(0), points.max(0)])
    contacts = samples(points, base[tris], 2, -1)
    require(len(contacts) >= 3 and all(z is not None and abs(pt[2]-z) <= .000502 for pt, z in contacts),
            'Floor contact lost')
    material_input(obj, record['images'], colour, shared=shared)
    # Verify original local vertices and UVs survive the native import and re-open.
    data = obj.data
    uv = np.empty((len(data.loops), 2), dtype='<f4')
    data.uv_layers.active.data.foreach_get('uv', uv.ravel())
    indices = np.fromfile(record['glb'], dtype='<u4', count=len(data.loops), offset=record['index_offset'])
    text = np.fromfile(record['glb'], dtype='<f4', count=record['count']*2,
                       offset=record['uv_offset']).reshape(-1, 2)[indices]
    text[:, 1] = 1 - text[:, 1]
    require(np.max(abs(uv-text)) < 1e-6, 'UV layout changed')
    # Read the actual glTF coordinates, not accessor min/max or a preview bounding box.
    xyz = np.fromfile(record['glb'], dtype='<f4', count=record['count']*3,
                      offset=record['offset']).reshape(-1, 3)
    coords = np.empty((len(data.vertices), 3), dtype='<f4')
    data.vertices.foreach_get('co', coords.ravel())
    actual = np.empty(len(data.loops), dtype='<i4')
    data.loops.foreach_get('vertex_index', actual)
    require(np.max(abs(coords[actual]-xyz[indices][:, [0, 2, 1]]*[1, -1, 1])) < 1e-6,
            'Native triangle layout differs from the bound exchange mesh')
    world = np.asarray(target) @ np.asarray(record['fit']) @ np.asarray(record['normalization'])
    xyz = xyz[:, [0, 2, 1]] * [1., -1., 1.] @ world[:3, :3].T + world[:3, 3]
    computed = np.array([xyz.min(0), xyz.max(0)])
    require(np.max(abs(bounds-computed)) <= .0001, 'Exchange bounds mismatch')
    return dict(bounds=bounds.tolist(), placement=meta['matrix'], points=contacts, tint=colour,
                triangles=len(faces), exchange_error=float(np.max(abs(bounds-computed))))


def main():
    path = Path(sys.argv[-1])
    request = json.loads(path.read_text(encoding='utf8'))
    folder = path.parent
    lock = json.loads((Path(__file__).resolve().parents[1]/'assets/blender-lock.json').read_text(encoding='utf8'))
    require(bpy.app.background and bpy.app.version_string == lock['version'] and
            bpy.app.build_hash.decode() == lock['build'], 'Wrong Blender build')
    write = request['phase'] == 'apply'
    dest = folder/'scene.blend'
    if write:
        require(not dest.exists(), 'Attempt already contains a scene')
    bpy.ops.wm.open_mainfile(filepath=request['source'] if write else str(dest), load_ui=False, use_scripts=False)
    row = request['row']
    root, = [o for o in bpy.context.scene.objects if o.get('instance_id') == row['id']]
    obj, = [o for o in root.children_recursive if o.type == 'MESH']
    require(root.name == row['root'] and root.get('asset_id') == row['asset'] and not root.parent
            and root.type == 'EMPTY' and obj.name == row['mesh'] and obj.data.users == 1
            and not obj.modifiers and not obj.data.shape_keys and not obj.data.library
            and not any(o.constraints or o.animation_data or o.library for o in [root, *root.children_recursive]),
            'Unproven native group or driven instance')
    host = bpy.data.objects[row['host']]
    if write:
        before = measure(root, obj, host, request['old'], row, request['old_colour'])
        require(np.max(abs(np.asarray(before['bounds'])-request['bounds'])) <= .0001, 'Old bounds mismatch')
        preserved = fingerprint(root, obj)
        rigid(request['old'], request['target'])
        root.matrix_basis = Matrix(request['target'])
        set_colour(obj, row['images'], request['old_colour'], request['colour'])
        root['instance_revision'] = request['revision']
    else:
        preserved = fingerprint(root, obj)
    require(root.get('instance_revision') == request['revision'], 'Wrong instance revision')
    measured = measure(root, obj, host, request['target'], row, request['colour'])
    if write:
        bpy.context.preferences.filepaths.save_version = 0
        require('FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=False, relative_remap=False),
                'Save failed')
    result = dict(preserved=preserved, measured=measured, operation=request['revision'], build=lock['build'])
    with (folder/(request['phase']+'.json')).open('x', encoding='utf8') as f:
        json.dump(result, f, allow_nan=False, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()

"""Isolated, single-slot floor trial. No operator import or edits to the supplying object."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_furniture import as_rows, fingerprint, measure, require, rigid, set_colour


def locate(row):
    root, = [o for o in bpy.context.scene.objects if o.get('instance_id') == row['id']]
    norm, = root.children
    group, = norm.children
    mesh, = group.children
    require(root.parent is None and root.get('asset_id') == row['asset'] and
            [o.type for o in (root, norm, group, mesh)] == ['EMPTY', 'EMPTY', 'EMPTY', 'MESH']
            and not mesh.children and not mesh.data.library and not mesh.data.shape_keys
            and mesh.data.users >= 1 and not mesh.data.animation_data
            and mesh.get('asset_id') == row['asset'], 'Unexpected instance hierarchy')
    for obj in (root, norm, group, mesh):
        require(not (obj.constraints or obj.animation_data or obj.library or obj.modifiers)
                and np.allclose(as_rows(obj.matrix_parent_inverse), np.eye(4), atol=1e-6), 'Driven or offset object')
    for obj, expected in [(norm, row['normalization']), (group, np.eye(4)), (mesh, np.eye(4))]:
        require(np.allclose(as_rows(obj.matrix_basis), expected, atol=1e-6), 'Normalization changed')
    return root, norm, mesh


def original(row):
    root, norm, mesh = locate(row)
    actual = measure(root, mesh, bpy.data.objects[row['host']], row['placement'], row, [1]*4, shared=True)
    require(np.max(abs(np.array(actual['bounds'])-row['bounds'])) < .0001, 'Source bounds mismatch')
    return root, norm, mesh


def main():
    params = Path(sys.argv[-1])
    req = json.loads(params.read_text('utf8'))
    lock = json.loads((Path(__file__).resolve().parents[1]/'assets/blender-lock.json').read_text('utf8'))
    require(bpy.app.background and bpy.app.version_string == lock['version'] and
            bpy.app.build_hash.decode() == lock['build'], 'Wrong Blender build')
    first = req['phase'] == 'apply'
    dest = params.parent/'scene.blend'
    require(first != dest.exists(), 'Unexpected output state')
    bpy.ops.wm.open_mainfile(filepath=req['source'] if first else str(dest), load_ui=False, use_scripts=False)
    if first:
        root, _, obj = locate(req['slot'])
        before = fingerprint(root, obj, exclude_branch=True)
    root, obj, measured = trial_instance(req, first)
    protected = fingerprint(root, obj, exclude_branch=True)
    if first:
        require(protected == before, 'Other instances changed')
        bpy.context.preferences.filepaths.save_version = 0
        require('FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=False, relative_remap=False),
                'Trial save failed')
    result = dict(operation=req['revision'], measured=measured, protected=protected, build=lock['build'],
                  instance=root['instance_id'], asset=root['asset_id'], source=req['candidate']['asset'],
                  material=obj.data.materials[0].name, users=obj.data.materials[0].users)
    with (params.parent/(req['phase']+'.json')).open('x', encoding='utf8') as out:
        json.dump(result, out, allow_nan=False, ensure_ascii=False, indent=2)


def trial_instance(req, first):
    slot, source = req['slot'], req['candidate']
    rev, tint, matrix = req['revision'], req['colour'], req['target']
    trial = dict(slot, normalization=source['normalization'])
    if first:
        root, norm, obj = original(slot)
        rigid(slot['placement'], matrix)
        if source['id'] != slot['id']:
            _, _, donor = original(source)
            obj.data = donor.data.copy()
            norm.matrix_basis = Matrix(source['normalization'])
        elif obj.data.users > 1:
            # The material slot belongs to the mesh. Never assign it on a shared data block.
            obj.data = obj.data.copy()
        require(obj.data.users == 1, 'Trial geometry still shared')
        obj.data.materials[0] = obj.data.materials[0].copy()
        set_colour(obj, source['images'], [1]*4, tint)
        root.matrix_basis = Matrix(matrix)
        root['instance_revision'] = rev
        root['asset_revision'] = req['asset_revision']
        root['source_asset_id'] = source['asset']
        root['source_sha256'] = source['sha']
        root['trial_label'] = source['label']
    root, _, obj = locate(trial)
    require(obj.data.users == 1 and root.get('instance_revision') == rev and root.get('asset_revision') == req['asset_revision']
            and root.get('source_asset_id') == source['asset'] and root.get('source_sha256') == source['sha']
            and root.get('trial_label') == source['label'], 'Wrong trial identity')
    measured = measure(root, obj, bpy.data.objects[slot['host']], matrix, source, tint)
    return root, obj, measured


if __name__ == '__main__':
    main()

"""Replay pinned floor trials together. Never save into a parent or edit a running window."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_furniture import fingerprint, measure, require
from blender_swap import locate, original, trial_instance


def branch(row):
    root, = [obj for obj in bpy.context.scene.objects if obj.get('instance_id') == row['id']]
    return root


def guard(trials):
    roots = [branch(item['slot']) for item in trials]
    return fingerprint(roots[0], roots[0], exclude_branch=True, additional=roots[1:])


def manual_context(row):
    # Ignore only this root pose. Its new pose and geometry must match the declared delta separately.
    root, _, mesh = locate(row)
    objects = sorted(bpy.context.scene.objects, key=lambda x: x.name)
    controls = [(o.name, o.get('instance_revision'), o.hide_render, o.hide_viewport,
                 [m.type for m in o.modifiers], [c.type for c in o.constraints]) for o in objects]
    for mat in sorted(bpy.data.materials, key=lambda x: x.name):
        if not mat.node_tree or not mat.users:
            continue
        for n in sorted(mat.node_tree.nodes, key=lambda x: x.name):
            sockets = [(s.name, str(getattr(s, 'default_value', None)) if not hasattr(getattr(s, 'default_value', None),
                        '__len__') else list(s.default_value) if s.type in ('VECTOR', 'RGBA') else str(s.default_value),
                        [(link.from_node.name, link.from_socket.name) for link in s.links]) for s in n.inputs]
            controls.append((mat.name, n.name, n.type, n.mute, sockets))
    return fingerprint(root, mesh), hashlib.sha256(json.dumps(controls).encode()).hexdigest()


def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)


def main():
    params = Path(sys.argv[-1])
    req = json.loads(params.read_text('utf8'))
    lock = json.loads((Path(__file__).resolve().parents[1]/'assets/blender-lock.json').read_text('utf8'))
    require(bpy.app.background and bpy.app.version_string == lock['version']
            and bpy.app.build_hash.decode() == lock['build'], 'Wrong Blender build')
    dest = params.parent/'scene.blend'
    first = req['phase'] == 'apply'
    require(first != dest.exists(), 'Unexpected output state')
    trials, manual = req['trials'], req['manual']
    load(req['source'] if first else dest)
    if first and manual:
        row = manual['slot']
        original(row)
        expected = manual_context(row)
        load(manual['file'])
        require(manual_context(row) == expected, 'Unexpected manual changes outside declared translation')
    if first:
        before = guard(trials)
    measured = {}
    for trial in trials:
        root, obj, actual = trial_instance(trial, first)
        require(np.max(abs(np.asarray(actual['bounds'])-trial['bounds'])) < .0001, 'Trial envelope changed')
        measured[root['instance_id']] = actual
    if manual:
        row = manual['slot']
        root, _, obj = locate(row)
        measured[row['id']] = measure(root, obj, bpy.data.objects[row['host']], manual['target'], row,
                                     [1]*4, shared=True)
    protected = guard(trials)
    if first:
        require(protected == before, 'Unselected scene changed')
        bpy.context.preferences.filepaths.save_version = 0
        require('FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=False, relative_remap=False),
                'Merge save failed')
    result = dict(operation=req['revision'], build=lock['build'], measured=measured, protected=protected)
    with (params.parent/(req['phase']+'.json')).open('x', encoding='utf8') as out:
        json.dump(result, out, allow_nan=False, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()

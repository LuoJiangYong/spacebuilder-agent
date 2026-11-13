"""Real Blender conformance for source or extracted Skill, with no desktop Blender access."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from wall_linkage_fixture import DEFAULT_SKILL, create, read, raw, sha


def run(output, skill, blender):
    scripts = skill / 'scripts'
    sys.path.insert(0, str(scripts))
    from validate_contracts import validate
    from wall_edit import WallStore, initialise
    from workbench import build, build_snapshot, digest

    output.mkdir(parents=True)
    root, store_path = output / 'project', output / 'store'
    create(root, skill, blender)
    original_files = {p.relative_to(root): sha(p) for p in root.rglob('*') if p.is_file()}
    initialise(root / 'wall-project.json', root, store_path, blender)
    store = WallStore(store_path, blender)
    build(root / 'workbench.json', root, output / 'snapshot')
    checks = []

    def check(condition, label):
        if not condition:
            raise AssertionError(label)
        checks.append(label)

    def close(a, b):
        return abs(a - b) < 3e-5

    def request(op_id, *values, state=None):
        state = state or store.public()
        controls = {w['element_id']: w['controls'] for w in state['walls']}
        return dict(edit_version='1', operation_id=op_id, base_revision=state['revision'], operations=[
            {'element_id': eid, 'control': role, 'from': controls[eid][role]['value'], 'to': value, 'unit': 'm'}
            for eid, role, value in values])

    def reject(fn, fragment, label):
        try:
            fn()
        except (OSError, ValueError) as exc:
            check(fragment in str(exc), label + ' · ' + str(exc).splitlines()[0][:100])
        else:
            raise AssertionError('Unexpected success: ' + label)

    def verify_native(op_id, values):
        state = store.head()
        bundle = store_path / state['bundle']
        verification = read(bundle / 'verification.json')
        installation = verification['installation']
        check(verification['reopened'] and verification['native_controls'] and verification['retained_native_content'],
              op_id + ': actual separate reopen and retained objects/materials')
        check(len(installation['corners']) == 4 and all(c['face_samples'] == 18 and c['inner_face_samples'] == 2
              and max(c['max_error_m'], c['inner_face_error_m']) <= installation['tolerance_m']
              for c in installation['corners']), op_id + ': four joints and inner room faces')
        check({c['element_id']: (c['host_id'], c['clear_samples'], c['solid_samples']) for c in installation['openings']}
              == {'door': ('south-wall', 5, 3), 'window': ('east-wall', 5, 4)}, op_id + ': actual host void samples')
        check(all(close(c['along_m'], {'door': .6, 'window': .5}[c['element_id']]) for c in installation['openings']),
              op_id + ': directed opening station retained')
        check(len(installation['wall_floor']) == 4 and all(c['max_error_m'] <= installation['tolerance_m']
              for c in installation['wall_floor']), op_id + ': actual slab contacts')
        report = read(bundle / 'room.blend.report.json')
        check(report['output_sha256'] == sha(bundle / 'room.blend') == state['model_sha256']
              and state['native']['plan'] == read(bundle / 'plan.json'), op_id + ': same C1 and model hash')
        document = read(bundle / 'records/000-assembly.json')
        task = read(bundle / 'records/000-task.json')
        check(not validate(state['plan'], task, document) and document['outputs'][0]['sha256'] == state['model_sha256']
              and document['checks'][0]['status'] == 'not_checked', op_id + ': real new C3 binds model, check waits review')
        check(document['instances'][0]['placement'] == read(root / 'assembly.json')['instances'][0]['placement']
              and document['instances'][0]['fit'] == read(root / 'assembly.json')['instances'][0]['fit']
              and close(state['native']['instances']['f5-panel-01']['matrix'][1][3], .05), op_id + ': placement and Fit retained')
        room = state['ability']['base']
        check(all(close(room['geometry']['clear'][axis], expected) for axis, expected in values.items()),
              op_id + ': expected clear dimensions ' + str(values))
        return bundle

    steps = [
        ('endpoint', ('south-wall', 'end', 4.6), {'x': 4.5, 'y': 2}),
        ('translate', ('south-wall', 'line', .05), {'x': 4.5, 'y': 1.85}),
        ('thickness', ('east-wall', 'thickness', .24), {'x': 4.48, 'y': 1.85}),
        ('height', ('south-wall', 'height', 3.), {'x': 4.48, 'y': 1.85}),
    ]
    first_request = None
    for op_id, values, dims in steps:
        operation = request(op_id, values)
        store.save(operation['operations'], store.draft()['digest'])
        preview = store.preview(operation)
        check(preview['preview_digest'] == digest(operation), op_id + ': typed selected preview')
        store.apply(operation, preview['preview_digest'])
        bundle = verify_native(op_id, dims)
        if first_request is None:
            first_request = operation

    state = store.public()
    check(state['number'] == 4 and state['walls'][0]['controls']['height']['value'] == 3, 'four separately applied types')
    check(store.apply(first_request, digest(first_request))['replayed'] and store.public()['number'] == 4,
          'same old operation returns verified receipt without new version')
    reject(lambda: store.preview({**first_request, 'operation_id': 'old-source'}), '源版本', 'old source rejected')
    different = {**first_request, 'operations': [{**first_request['operations'][0], 'to': 4.9}]}
    reject(lambda: store.apply(different, digest(different)), 'Operation ID/content conflict', 'same ID different content rejected')

    reopened = build_snapshot(bundle / 'workbench-project.json', bundle)
    check(reopened['tasks'][0]['state'] == 'readable' and reopened['tasks'][0]['base']['sha256'] == state['model_sha256'],
          'original read-only workbench consumer reads delivered C1/C2/C3 and model')
    handoff = subprocess.run([sys.executable, '-X', 'utf8', str(scripts / 'build_handoff.py'), str(bundle / 'plan.json'),
                              '--task', str(bundle / 'records/000-task.json'), '--task', str(bundle / 'records/001-task.json'),
                              '--output', str(output / 'actual-handoff.md')], capture_output=True, encoding='utf-8')
    (output / 'handoff.log').write_text(handoff.stdout + handoff.stderr, encoding='utf-8')
    check(handoff.returncode == 0 and (output / 'actual-handoff.md').is_file(), 'existing C2 handoff consumes both new tasks')

    for variant, change, reason in (
            ('unknown', lambda d: d['layout']['walls'][1].update(structure='unknown'), '结构未知'),
            ('bearing', lambda d: d['layout']['walls'][1].update(structure='load_bearing'), '承重墙'),
            ('unsupported', lambda d: d['layout']['walls'].reverse(), '顺序')):
        spec = read(root / 'wall-project.json')
        change(spec)
        file = root / (variant + '-wall-project.json')
        file.write_bytes(raw(spec))
        directory = output / (variant + '-store')
        locked = initialise(file, root, directory, blender)
        adapter = WallStore(directory, blender)
        trial = dict(edit_version='1', operation_id=variant, base_revision=locked['revision'], operations=first_request['operations'])
        denied = adapter.preview(trial)
        check(reason in denied['blocked'] and denied['preview_digest'] is None and adapter.head()['number'] == 0,
              variant + ': no apply token against actual native base')

    # A real independent reopen process failure, after the writer has saved the whole group.
    operation = request('recover-group', ('south-wall', 'line', -.25), ('east-wall', 'height', 3.1))
    draft = store.save(operation['operations'], store.draft()['digest'])
    preview = store.preview(operation)
    key = preview['preview_digest']
    import wall_edit
    original_inspect = wall_edit.inspect_native

    def fail_reopen(executable, model, folder, layout, design=None):
        # Use the real executable with a deliberately absent file, to preserve a process log on every OS.
        return original_inspect(executable, output / 'missing-reopen.blend', folder, layout, design)

    wall_edit.inspect_native = fail_reopen
    try:
        reject(lambda: store.apply(operation, key), 'missing-reopen.blend', 'actual Blender reopen failure after save')
    finally:
        wall_edit.inspect_native = original_inspect
    attempts = store_path / 'operations/recover-group'
    prior_attempt = next(attempts.glob('attempt-*'))
    failed_hashes = {p.relative_to(prior_attempt): sha(p) for p in prior_attempt.rglob('*') if p.is_file()}
    check((prior_attempt / 'room.blend').is_file() and not (attempts / 'receipt.json').exists()
          and store.head()['number'] == 4 and store.draft() == draft, 'saved failed group kept aside; previous success and draft retained')
    reject(lambda: store.apply(operation, key), 'explicit recover', 'normal retry does not replace failed attempt')
    store.apply(operation, key, recover=True)
    bundle = verify_native('recover-group', {'x': 4.48, 'y': 2.15})
    check(all(sha(prior_attempt / p) == h for p, h in failed_hashes.items()) and len(list(attempts.glob('attempt-*'))) == 2
          and not store.draft()['operations'], 'recovered original group retained failed files and retired selected draft')

    # An actual Blender manual save against a separate copy of the project, after the baseline was captured.
    drift = output / 'manual-project'
    shutil.copytree(root, drift)
    drift_store_path = output / 'manual-store'
    drift_state = initialise(drift / 'wall-project.json', drift, drift_store_path, blender)
    drift_store = WallStore(drift_store_path, blender)
    manual_request = request('manual-conflict', ('south-wall', 'height', 3.1), state=drift_state)
    manual_preview = drift_store.preview(manual_request)
    manual_model = drift / 'room.blend'
    cmd = [str(blender), '--background', '--factory-startup', '--disable-autoexec', str(manual_model),
           '--python-exit-code', '1', '--python-expr',
           "import bpy; o=next(o for o in bpy.context.scene.objects if o.get('spacebuilder_id')=='south-wall');"
           "o['sb_height']=3.2; bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,check_existing=False)"]
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace')
    (output / 'manual-save.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    check(result.returncode == 0 and sha(manual_model) != drift_state['model_sha256'], 'actual manual save changed a copied base')
    reject(lambda: drift_store.apply(manual_request, manual_preview['preview_digest']), '人工修改', 'manual save blocks application')
    check(drift_store.head()['number'] == 0, 'last successful source kept after manual conflict')
    check(all(sha(root / ref) == expected for ref, expected in original_files.items()), 'all original project input hashes held')
    (output / 'conformance.json').write_bytes(raw(dict(passed=len(checks), checks=checks, bundle=str(bundle), model=str(bundle / 'room.blend'))))
    print(f'{len(checks)} native and contract assertions passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--skill', type=Path, default=DEFAULT_SKILL)
    parser.add_argument('--blender', type=Path, required=True)
    args = parser.parse_args()
    run(args.output.resolve(), args.skill.resolve(), args.blender.resolve())

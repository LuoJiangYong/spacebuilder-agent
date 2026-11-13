"""Bind, preview and apply selected wall edits using the local W4 version store."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import sys

from build_space import compile_build, verify_output
from build_spatial_context import file_hash, plan_ref, unique
from scene_edit import EditConflict, EditStore, local, native, require, schema, write
from validate_contracts import validate
from wall_dependencies import downstream, support_locks, update_anchors
from wall_geometry import capability, control_rows, near, rebind_plan, solve, validate_selection
from workbench import digest, encoded, read_json


OUTPUT_NAMES = {
    'plan.json', 'config.json', 'room.blend', 'room.blend.report.json', 'wall-project.json',
    'workbench-project.json', 'wall-changes.json', 'verification.json', 'build', 'reopen', 'records',
}


def inspect_native(blender, model, folder, layout, design=None):
    return native(blender, model, layout, 'inspect', folder, worker='blender_walls.py', design=design)


def validate_native(plan, config, report, model, snapshot, *, plan_sha, config_sha):
    manifest = compile_build(plan, config)
    verify_output(model, report, manifest, dict(plan=plan_sha, config=config_sha))
    evidence = read_json(report)
    require(snapshot['plan'] == plan and snapshot['config'] == config
            and snapshot['manifest'] == manifest and snapshot['snapshot_sha256'] == evidence['embedded_snapshot_sha256'],
            '原生内嵌 C1／配置与构建报告冲突')
    recorded = unique(evidence['objects'], 'element_id')
    require(set(recorded) == {o['element_id'] for o in snapshot['objects']}, '原生构件身份与构建报告冲突')
    for obj in snapshot['objects']:
        old = recorded[obj['element_id']]
        require(obj['space_refs'] == old['space_refs'] and all(
            near(obj[k], old[k], 3e-5) for k in ('bounds_min', 'bounds_max')), '原生求值几何与构建报告冲突')


def load_binding(project, root):
    require(project.is_relative_to(root), '墙体项目须位于指定工程根')
    project_ref = project.relative_to(root).as_posix()
    inputs = {}

    def watch(ref, expected=None):
        value = file_hash(local(root, ref))
        require(expected is None or expected == value, '来源文件摘要冲突 · ' + ref)
        require(ref not in inputs or inputs[ref] == value, '读取期间来源已变 · ' + ref)
        inputs[ref] = value
        return value

    def read(ref):
        watch(ref)
        return read_json(local(root, ref))

    spec = read(project_ref)
    schema('wall-project.schema.json', spec)
    plan = read(spec['plan'])
    initial_errors = validate(plan)
    require(not initial_errors, '原 C1 契约冲突 · ' + ' / '.join(initial_errors))
    require(spec['layout']['room'] in {s['space_id'] for s in plan['spaces']}, '墙体编辑房间未登记在 C1')
    config = read(spec['config'])
    schema('build-config.schema.json', config)
    compile_build(plan, config)
    require(local(root, spec['model']).suffix.lower() == '.blend', '构建基底需要原生 blend 文件')
    watch(spec['model'])
    watch(spec['report'])
    records = []
    seen = set()
    for entry in spec['records']:
        task = read(entry['task'])
        assembly = read(entry['assembly']) if 'assembly' in entry else None
        errors = validate(plan, task, assembly)
        require(not errors, '原 C1/C2/C3 契约冲突 · ' + ' / '.join(errors))
        require(task['asset_id'] not in seen, '墙体工程的 C2 资产身份重复')
        seen.add(task['asset_id'])
        records.append(dict(task=task, assembly=assembly))

    # Only actual digest-pinned evidence can authorize structure or bind a C1 dimension.
    readable = {}
    carried = {}
    for source in plan['sources']:
        ref = source.get('local_ref')
        if ref and not ref.startswith('resource:') and local(root, ref).is_file():
            carried[ref] = watch(ref, source.get('sha256'))
            if source.get('sha256'):
                readable[source['source_id']] = carried[ref]
        elif ref and not ref.startswith('resource:'):
            inputs[ref] = None
    for record in records:
        assembly = record['assembly']
        if not assembly:
            continue
        require(not assembly['instances'] or any(
            o['format'] == 'blend' and o['sha256'] == inputs[spec['model']] and not o['file_ref'].startswith('resource:')
            for o in assembly['source_files'] + assembly['outputs']),
            'C3 实例没有与本基底相符的原生文件证据 · ' + assembly['receipt_id'])
        for item in assembly['source_files'] + assembly['outputs']:
            ref = item['file_ref']
            if not ref.startswith('resource:'):
                value = watch(ref, item['sha256'])
                if item in assembly['source_files']:
                    carried[ref] = value
        evidence = assembly.get('normalization', {}).get('evidence_ref')
        if evidence and not evidence.startswith('resource:'):
            carried[evidence] = watch(evidence)
        for check in assembly['checks']:
            ref = check.get('evidence_ref')
            if ref and not ref.startswith('resource:'):
                watch(ref)
    return dict(spec=spec, plan=plan, config=config, records=records, project_root=str(root),
                inputs=inputs, readable=readable, carried=carried, project_ref=project_ref)


def check_instances(records, observed):
    items = [item for record in records for item in (record['assembly'] or {}).get('instances', [])]
    instances = unique(items, 'instance_id')
    require(set(instances) == set(observed), '原生 C3 实例需有唯一稳定 ID 和完整任务记录')
    for iid, item in instances.items():
        native_item = observed[iid]
        require(all(native_item[k] == item['asset_ref'][k] for k in ('asset_id', 'asset_revision'))
                and all(near(a, b, 3e-5) for a, b in zip(item['placement']['matrix'], native_item['matrix'])),
                'C3 实例位置／身份与原生模型冲突 · ' + iid)


def derive(state, request):
    plan, config, layout = (state[k] for k in ('plan', 'config', 'layout'))
    base = state['ability']['base']
    target = solve(layout, state['native'], state['ability'], request['operations'])
    intent = dict(intent_version='1', request=request, parent=plan_ref(plan),
                  parent_model_sha256=state['model_sha256'], target=target)
    intent_sha = hashlib.sha256(encoded(intent)).hexdigest()
    intent_ref = 'wall-intents/' + intent_sha + '.json'
    plan_new, config_new, layout_new, measures, selected = rebind_plan(
        plan, config, layout, base, target, intent_sha, intent_ref)
    require(bool(selected), '所选命令没有改变实际构件')
    for row in state['native']['parented_assets']:
        require(row['element_id'] not in selected, '原生资产依附于联动构件，当前不能保持它的位置 · ' + row['object_name'])
    anchor_changes = update_anchors(plan_new, layout_new, base, target, selected, measures)
    records, impacts = downstream(plan, plan_new, state['records'], layout, base, target, anchor_changes, measures)
    # Relocate inputs that would alias a generated file. Once moved, their references are stable across later edits.
    remapped = {ref: 'parent-files/' + digest(ref) + '/' + ref.rsplit('/', 1)[-1]
                for ref in state['carried'] if ref.split('/')[0].casefold() in OUTPUT_NAMES}
    carried = {remapped.get(ref, ref): sha for ref, sha in state['carried'].items()}
    require(len(carried) == len(state['carried']), '随包来源路径冲突')
    for source in plan_new['sources']:
        if source.get('local_ref') in remapped:
            source['local_ref'] = remapped[source['local_ref']]
    for record in records:
        assembly = record['assembly']
        if assembly:
            for source in assembly['source_files']:
                source['file_ref'] = remapped.get(source['file_ref'], source['file_ref'])
            if 'normalization' in assembly:
                evidence = assembly['normalization']['evidence_ref']
                assembly['normalization']['evidence_ref'] = remapped.get(evidence, evidence)
    require(intent_ref not in carried, '设计意图文件身份冲突')
    carried[intent_ref] = intent_sha
    readable = dict(state['readable'])
    readable[plan_new['sources'][-1]['source_id']] = intent_sha
    manifest = compile_build(plan_new, config_new)
    lock = capability(plan_new, layout_new, readable, dict(manifest=manifest, profile_issues=[]))['global_lock']
    require(not lock, '派生空间尺寸链未闭合 · ' + str(lock))

    diff = []
    names = {e['element_id']: e.get('display_name') or e['element_id'] for e in manifest['elements']}
    for kind in ('walls', 'openings'):
        old = base['openings'] if kind == 'openings' else base['geometry']['walls']
        new = target['openings'] if kind == 'openings' else target['geometry']['walls']
        for eid in new:
            if eid in selected:
                diff.append(dict(element_id=eid, kind=kind, label=names[eid], before=old[eid], after=new[eid]))
    if layout['slab'] in selected:
        diff.append(dict(element_id=layout['slab'], kind='slab', label=names[layout['slab']],
                         before=base['geometry']['slab'], after=target['geometry']['slab']))
    summary = dict(plan_ref=plan_ref(plan_new), changes=diff, anchors=anchor_changes, measures=measures,
                   before_room=base['geometry']['clear'], after_room=target['geometry']['clear'], impacts=impacts,
                   before_boundary=base['geometry']['boundary'], after_boundary=target['geometry']['boundary'],
                   design_source=plan_new['sources'][-1], selected=request['operations'])
    return dict(plan=plan_new, config=config_new, layout=layout_new, records=records, manifest=manifest, intent=intent,
                intent_ref=intent_ref, target=target, selected=sorted(selected), diff=summary, readable=readable, carried=carried,
                remapped=remapped)


class WallStore(EditStore):
    request_schema = 'wall-edit.schema.json'

    def __init__(self, folder, blender):
        super().__init__(folder, blender)
        require(self.binding.get('wall_project_version') == '1', '不是直墙编辑存储')

    def originals(self):
        for ref, expected in self.binding['inputs'].items():
            path = local(self.root, ref)
            current = file_hash(path) if path.is_file() else None
            require(current == expected, '来源已变化或发生人工修改 · ' + ref)

    def verify(self, state):
        for ref, expected in state['files'].items():
            path = local(self.folder, ref)
            require(path.is_file() and file_hash(path) == expected, '已完成副本缺失或发生人工修改 · ' + ref)

    def validate_draft(self, request, state):
        schema(self.request_schema, request)
        ids = {w['id'] for w in state['layout']['walls']}
        keys = [(op['element_id'], op['control']) for op in request['operations']]
        require(len(keys) == len(set(keys)) and all(eid in ids for eid, _ in keys), '草稿墙段未知或控制项重复')

    def validate_selection(self, request, state):
        validate_selection(request, state)

    def draft_digest(self, operations, revision):
        return digest(dict(operations=operations, base_revision=revision))

    def remaining_draft_base(self, draft, state, remaining):
        return draft['base_revision'] if remaining else state['revision']

    def public(self):
        state = self.head()
        errors = []
        try:
            self.originals()
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
        operations = []
        files = (self.folder / 'operations').glob('*/operation.json')
        for path in sorted(files, key=lambda p: (p.stat().st_mtime_ns, p.parent.name)):
            request = read_json(path)['request']
            receipt_file = path.parent / 'receipt.json'
            status = 'failed'
            if receipt_file.is_file():
                number = read_json(receipt_file)['state']['number']
                status = 'applied' if (self.folder / 'versions' / ('v%08d.json' % number)).is_file() else 'publication_pending'
            operations.append(dict(request=request, preview_digest=digest(request), status=status))
        rows = control_rows(state['layout'], state['ability'], state['native']['manifest'])
        return dict(revision=state['revision'], number=state['number'], plan_ref=state['plan_ref'],
                    model=state['model'], model_sha256=state['model_sha256'], bundle=state['bundle'],
                    walls=rows,
                    global_lock=state['ability']['global_lock'], slab_lock=state['ability']['slab_lock'],
                    room=state['ability']['base'], applied=state.get('applied'), verification=state['native'].get('installation'),
                    source_errors=errors, draft=self.draft(), operations=operations)

    def compute_preview(self, request, state, key, base):
        try:
            derived = derive(state, request)
        except ValueError as exc:
            return dict(request=request, preview_digest=None, blocked=str(exc))
        try:
            if not state['native'].get('installation'):
                inspect_native(self.blender, local(self.folder, state['model']), base / secrets.token_hex(5),
                               state['layout'], state['ability']['base'])
        except (ValueError, OSError) as exc:
            return dict(request=request, preview_digest=None, blocked='原生基底预检失败 · ' + str(exc), **derived['diff'])
        return dict(request=request, preview_digest=key, **derived['diff'])

    def apply_preview(self, request, preview, state, attempt):
        derived = derive(state, request)
        require(preview == dict(request=request, preview_digest=digest(request), **derived['diff']),
                '所选预检已变化，请重新预检')
        attempt.mkdir(parents=True)
        plan, config, layout = (derived[k] for k in ('plan', 'config', 'layout'))
        sources = local(self.folder, state['bundle'] + '/plan.json').parent
        if state['number'] == 0:
            sources = sources / 'origin-files'
        copy_carried(state['carried'], sources, attempt, derived['remapped'])
        write(attempt / derived['intent_ref'], derived['intent'])
        write(attempt / 'plan.json', plan)
        write(attempt / 'config.json', config)
        input_hashes = dict(plan=file_hash(attempt / 'plan.json'), config=file_hash(attempt / 'config.json'))
        model = local(self.folder, state['model'])
        native(self.blender, model, config, 'apply', attempt / 'build', worker='blender_walls.py',
               plan=plan, manifest=derived['manifest'], input_file_sha256=input_hashes,
               base=str(model), selected=derived['selected'])
        new_model = attempt / 'room.blend'
        report = attempt / 'room.blend.report.json'
        report_data = read_json(attempt / 'build/build-report.json')
        write(report, dict(report_data, base_sha256=state['model_sha256']))
        reopened = inspect_native(self.blender, new_model, attempt / 'reopen', layout, derived['target'])
        validate_native(plan, config, report, new_model, reopened, plan_sha=input_hashes['plan'], config_sha=input_hashes['config'])
        require(not reopened['profile_issues'], '新副本结构参数、驱动或外包络未通过')
        require(reopened['preserved'] == state['native']['preserved'], '新副本改变了非目标原生内容或材质')
        check_instances(derived['records'], reopened['instances'])
        rows = write_records(attempt, derived['records'], plan, file_hash(new_model))
        new_spec = dict(self.binding['spec'], plan='plan.json', config='config.json', model='room.blend',
                        report='room.blend.report.json', records=rows, layout=layout)
        write(attempt / 'wall-project.json', new_spec)
        write_workbench_project(attempt, new_spec)
        write(attempt / 'wall-changes.json', derived['diff'])
        write(attempt / 'verification.json', dict(reopened=True, installation=reopened['installation'],
                                                  native_controls=True, retained_native_content=True, c1_c2_c3=True))
        next_state = self.capture_state(attempt, plan, config, layout, derived['records'], reopened,
                                        derived['readable'], derived['carried'], state['number'] + 1)
        require(not next_state['ability']['global_lock'], '新副本空间链回读失败')
        next_state['applied'] = derived['diff']
        return next_state, reopened['installation']

    def capture_state(self, folder, plan, config, layout, records, observed, readable, carried, number):
        model = folder / 'room.blend'
        model_sha = file_hash(model)
        relative = lambda path: path.relative_to(self.folder).as_posix()
        state = dict(number=number, plan=plan, config=config, layout=layout, records=records, native=observed,
                     plan_ref=plan_ref(plan), model=relative(model), model_sha256=model_sha, bundle=relative(folder),
                     ability=capability(plan, layout, readable, observed), readable=readable, carried=carried,
                     files={relative(p): file_hash(p) for p in folder.rglob('*') if p.is_file()})
        if state['ability']['base']:
            try:
                support_locks(plan, layout, state['ability']['base'])
            except EditConflict as exc:
                state['ability'].update(base=None, global_lock=str(exc))
        state['revision'] = digest(dict(number=number, model=model_sha, plan=plan_ref(plan), layout=layout,
                                        original_inputs=self.binding['inputs']))
        return state


def copy_carried(carried, source, destination, remapped=None):
    remapped = remapped or {}
    for ref, sha in carried.items():
        path = local(destination, remapped.get(ref, ref))
        require(not path.exists(), '随包来源与输出冲突 · ' + ref)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local(source, ref), path)
        require(file_hash(path) == sha, '随包来源变化 · ' + ref)


def write_records(folder, records, plan, model_sha):
    rows = []
    pref = {k: plan[k] for k in ('scene_id', 'scene_revision')}
    for i, record in enumerate(records):
        task, assembly = record['task'], record['assembly']
        row = dict(task=f'records/{i:03d}-task.json')
        write(folder / row['task'], task)
        if assembly:
            if assembly['instances']:
                assembly['outputs'] = [dict(artifact_id='wall-edit-blend', format='blend', file_ref='room.blend',
                                            sha256=model_sha, purpose='editable_scene',
                                            derivation=dict(asset_revision=assembly['asset_revision'], plan_ref=pref))]
            require(not validate(plan, task, assembly), 'C3 输出证据无法绑定新空间')
            row['assembly'] = f'records/{i:03d}-assembly.json'
            write(folder / row['assembly'], assembly)
        rows.append(row)
    return rows


def write_workbench_project(folder, spec):
    tid = spec['task_id']
    record = dict(workbench_task_id=tid, label='直墙联动', plan='plan.json', space_ids=[spec['layout']['room']],
                  assets=spec['records'], base=dict(model='room.blend', report='room.blend.report.json'))
    write(folder / 'workbench-project.json', dict(workbench_version='1', label='空间工作台', default_task=tid, tasks=[record]))


def initialise(project, root, folder, blender):
    project, root, folder = Path(project).resolve(), Path(root).resolve(), Path(folder).resolve()
    binding = load_binding(project, root)
    require(not folder.exists(), '使用新的直墙编辑存储目录')
    spec = binding['spec']
    binding['wall_project_version'] = '1'
    write(folder / 'binding.json', binding)
    store = WallStore(folder, blender)
    initial = folder / 'initial'
    # Seed an immutable version. The copied C1 and the managed geometry keep their original bindings.
    original_model = local(root, spec['model'])
    snapshot = inspect_native(blender, original_model, folder / 'initial-capture', spec['layout'])
    plan, config = binding['plan'], binding['config']
    validate_native(plan, config, local(root, spec['report']), original_model, snapshot,
                    plan_sha=binding['inputs'][spec['plan']], config_sha=binding['inputs'][spec['config']])
    check_instances(binding['records'], snapshot['instances'])
    initial.mkdir()
    shutil.copyfile(original_model, initial / 'room.blend')
    # Separate original source files from the initial version's bookkeeping.
    source_root = initial / 'origin-files'
    source_root.mkdir()
    copy_carried(binding['carried'], root, source_root)
    shutil.copyfile(local(root, spec['plan']), initial / 'plan.json')
    shutil.copyfile(local(root, spec['config']), initial / 'config.json')
    shutil.copyfile(local(root, spec['report']), initial / 'room.blend.report.json')
    state = store.capture_state(initial, plan, config, spec['layout'], binding['records'], snapshot,
                                binding['readable'], binding['carried'], 0)
    require(state['model_sha256'] == binding['inputs'][spec['model']], '复制基底时母版已变化')
    store.originals()
    write(folder / 'versions/v00000000.json', state)
    return store.public()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init')
    init.add_argument('project', type=Path)
    init.add_argument('--project-root', required=True, type=Path)
    sub.add_parser('state')
    sub.add_parser('preview').add_argument('request', type=Path)
    apply = sub.add_parser('apply')
    apply.add_argument('request', type=Path)
    apply.add_argument('--preview-digest', required=True)
    apply.add_argument('--recover', action='store_true')
    for command in sub.choices.values():
        command.add_argument('--store', type=Path, required=True)
        command.add_argument('--blender', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'init':
            result = initialise(args.project, args.project_root, args.store, args.blender)
        else:
            store = WallStore(args.store, args.blender)
            if args.command == 'state':
                result = store.public()
            elif args.command == 'preview':
                result = store.preview(read_json(args.request))
            else:
                result = store.apply(read_json(args.request), args.preview_digest, args.recover)
        print(json.dumps(result, ensure_ascii=False))
        return int(bool(result.get('blocked')))
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

"""Persist a two-asset local Blender production run and its independent reviews."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import math
from pathlib import Path
import re
import subprocess
import sys

from batch_preparation import PreparationStore, copy_evidence, validate_bundle
from build_spatial_context import file_hash, plan_ref
from receive_asset import receive
from route_plan import RouteStore, publish, require
from validate_contracts import validate
from workbench import digest, encoded, load_snapshot, local, read_json


HERE = Path(__file__).resolve().parent
CHECKS = ('file_read', 'local_origin', 'dimensions', 'editable_response', 'exchange')


def utc():
    return datetime.now(timezone.utc)


def fields(document, keys, message):
    require(isinstance(document, dict) and set(document) == set(keys.split()), message)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,95}', value), '无效任务或操作ID')
    return value


def number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def coordinates(value, size):
    return isinstance(value, list) and len(value) == size and all(number(n, -100, 100) for n in value)


def write(path, value):
    publish(path, encoded(value))


def sealed(path, key):
    data = read_json(path)
    require(isinstance(data, dict) and key in data, '缺少校验摘要')
    hash_value = data[key]
    require(digest({k: v for k, v in data.items() if k != key}) == hash_value, '记录内容已变化')
    return data


def seal(path, document, key):
    result = dict(document, **{key: digest(document)})
    write(path, result)
    return result


def view_settings(view):
    return {key: value for key, value in view.items() if key != 'sha256'}


def task_dimensions(task, plan):
    measures = {m['measure_id']: m for m in plan['measures']}
    dimensions = []
    for name in ('width', 'depth', 'height'):
        measure = task['target_dimensions'].get(name, {})
        if 'measure_ref' in measure:
            measure = measures.get(measure['measure_ref'], {})
        value = measure.get('value')
        unit = measure.get('unit')
        require(unit in ('m', 'mm') and number(value, .001, 10000), '本地试点需要三项明确尺寸')
        dimensions.append(value / (1000 if unit == 'mm' else 1))
    return dimensions


def check_standard(standard, plan, tasks):
    fields(standard, 'standard_version room_ref floor_id tolerance_m samples wall_seconds reserve_seconds '
           'attempts_per_asset assets assembly_view scoring total_min', '冻结标准字段不符')
    require(standard['standard_version'] == '1', '不支持的标准版本')
    require(len(tasks) == 2 and len({task['asset_id'] for task in tasks}) == 2, '本批需要两个独立资产')
    frame = plan['coordinate_frame']
    require(frame['unit'] == 'm' and frame['up'] == 'Z' and frame['scale_status'] == 'known', '需要明确的米制Z轴基底')
    rooms = [space for space in plan['spaces'] if space['space_id'] == standard['room_ref']]
    require(len(rooms) == 1 and rooms[0].get('boundary'), '缺少同源房间边界')
    boundary = rooms[0]['boundary']
    require(len(boundary) == 4 and all(coordinates(p, 3) for p in boundary), '本批支持矩形房间')
    xs, ys, zs = [set(p[i] for p in boundary) for i in range(3)]
    require(len(xs) == len(ys) == 2 and len(zs) == 1
            and len({tuple(p) for p in boundary}) == 4, '本批支持水平轴对齐矩形房间')
    require(any(a['element_id'] == standard['floor_id'] and a['kind'] == 'slab' for a in plan['elements']),
            '楼板须来自同一C1')
    require(type(standard['wall_seconds']) is int and 120 <= standard['wall_seconds'] <= 86400
            and type(standard['reserve_seconds']) is int and 0 < standard['reserve_seconds'] < standard['wall_seconds']
            and standard['attempts_per_asset'] == 2, '无效执行预算')
    require(type(standard['samples']) is int and 1 <= standard['samples'] <= 32
            and number(standard['tolerance_m'], .0001, .005), '无效检查或出图参数')
    view = standard['assembly_view']
    require(isinstance(view, list) and len(view) == 2 and all(coordinates(p, 3) for p in view)
            and view[0] != view[1], '集成机位与目标须明确')
    scoring = standard['scoring']
    require(isinstance(scoring, dict) and 1 <= len(scoring) <= 8, '需要实际评分维度')
    weight = Decimal(0)
    for name, dimension in scoring.items():
        identifier(name)
        fields(dimension, 'description weight minimum', '评分维度字段不符')
        require(isinstance(dimension['description'], str) and dimension['description'].strip()
                and number(dimension['weight'], .01, 1) and number(dimension['minimum'], 0, 10), '无效维度门槛')
        weight += Decimal(str(dimension['weight']))
    require(weight == 1 and number(standard['total_min'], 0, 10), '无效总分门槛或权重')
    assets = standard['assets']
    require(isinstance(assets, list) and len(assets) == 2, '两个任务都须绑定明确落点')
    ids = set()
    for asset in assets:
        fields(asset, 'task_id xy host_task visual_intent', '资产标准字段不符')
        task_id = identifier(asset['task_id'])
        host_task = asset['host_task']
        require(task_id not in ids and (host_task is None or isinstance(host_task, str) and host_task in ids),
                '同一任务只能放置一次，宿主须先于附属物')
        require(coordinates(asset['xy'], 2) and isinstance(asset['visual_intent'], str)
                and asset['visual_intent'].strip(), '缺少资产落点或视觉意图')
        ids.add(task_id)
    require(ids == {task['task_id'] for task in tasks}, '标准与冻结任务不匹配')
    for task in tasks:
        identifier(task['asset_id'])
        require(task['production']['route'] == 'direct_blender' and task['production']['status'] == 'planned',
                '本批接收已冻结的本地Blender待生产任务')
        task_dimensions(task, plan)
    return [[min(xs), min(ys)], [max(xs), max(ys)]]


class RunJournal:
    def __init__(self, directory):
        self.directory = Path(directory).resolve(strict=True)
        self.definition = sealed(self.directory / 'run.json', 'run_sha256')

    def history(self):
        history = []
        prior = self.definition['run_sha256']
        for index, path in enumerate(sorted((self.directory / 'events').glob('*.json')), 1):
            require(path.name == f'{index:06d}.json' and not path.is_symlink(), '执行历史序号不连续')
            event = sealed(path, 'event_sha256')
            require(event['sequence'] == index and event['previous'] == prior, '执行历史链接不符')
            history.append(event)
            prior = event['event_sha256']
        return history

    def append(self, history, kind, payload):
        event = dict(kind=kind, payload=payload, sequence=len(history) + 1, recorded_at=utc().isoformat(),
                     previous=history[-1]['event_sha256'] if history else self.definition['run_sha256'])
        path = self.directory / 'events' / f'{event["sequence"]:06d}.json'
        try:
            return seal(path, event, 'event_sha256')
        except FileExistsError as exc:
            raise ValueError('执行记录已有并发变化，请重读原操作') from exc


class Run(RunJournal):
    def __init__(self, directory):
        super().__init__(directory)
        require(self.definition['run_version'] == '1', '不支持的执行记录版本')
        self.standard = self.definition['standard']
        self.tasks = {task['task_id']: task for task in self.definition['tasks']}
        self.project_root = Path(self.definition['project_root'])

    def sources(self):
        binding = self.definition
        snapshot = load_snapshot(Path(binding['snapshot']))
        require(snapshot['snapshot_sha256'] == binding['snapshot_sha256'], '任务快照已变化')
        store = PreparationStore(RouteStore(snapshot, self.project_root, Path(binding['route_store'])))
        prepared = store.readback(binding['task_id'], binding['package_id'])
        require(prepared['current'], '冻结任务包已失效，请重读来源和准备版本')
        folder = Path(prepared['folder'])
        manifest, plan, tasks = validate_bundle(folder)
        require(manifest['manifest_sha256'] == binding['manifest_sha256'], '冻结任务包内容变化')
        base = local(self.project_root, binding['base_ref'])
        require(file_hash(base) == binding['base_sha256'], '原生基底变化')
        return folder, manifest, plan, tasks, base

    def remaining(self, window=None):
        started_at = window['started_at'] if window else self.definition['started_at']
        seconds = window['seconds'] if window else self.standard['wall_seconds']
        elapsed = (utc() - datetime.fromisoformat(started_at)).total_seconds()
        require(elapsed >= 0, '本机时间早于冻结记录，预算待核')
        return max(0, seconds - math.ceil(elapsed))

    def job(self, operation_id):
        return local(self.directory, 'jobs/' + identifier(operation_id))

    def outcome(self, operation_id):
        job = self.job(operation_id)
        result = sealed(job / 'outcome.json', 'outcome_sha256')
        require(result['operation_id'] == operation_id and result['run_sha256'] == self.definition['run_sha256'],
                '产物属于另一执行范围')
        for name, expected in result['files'].items():
            require(file_hash(local(job, name)) == expected, '产物内容变化：' + name)
        return result

    def state(self):
        history = self.history()
        jobs, candidates, reviews = {}, {}, {}
        pending, assembly, evidence_window = None, None, None
        for event in history:
            payload = event['payload']
            kind = event['kind']
            if kind == 'start':
                op = payload['operation_id']
                require(pending is None and op not in jobs, '并发写入或重复操作历史')
                jobs[op] = dict(payload, started_at=event['recorded_at'])
                pending = op
            elif kind == 'finish':
                op = payload['operation_id']
                require(op == pending, '完成回执与原执行不符')
                result = self.outcome(op)
                require(result['outcome_sha256'] == payload['outcome_sha256']
                        and result['request'] == jobs[op]['request'], '执行回执绑定变化')
                jobs[op] = dict(jobs[op], outcome=result, finished_at=event['recorded_at'])
                pending = None
                if result['status'] == 'candidate':
                    candidates[result['request']['task_id']] = result
                if result['status'] == 'assembled':
                    assembly = result
            elif kind == 'review':
                op = payload['report']['operation_id']
                require(op in jobs and jobs[op].get('outcome'), '审稿无候选回执')
                reviews.setdefault(op, []).append(payload)
            elif kind == 'evidence_window':
                require(evidence_window is None and pending is None and assembly
                        and payload['source_outcome_sha256'] == assembly['outcome_sha256'],
                        '补拍窗口未绑定原集成回执')
                evidence_window = dict(payload, started_at=event['recorded_at'])
            else:
                raise ValueError('未知执行事件')
        return dict(history=history, jobs=jobs, candidates=candidates, reviews=reviews,
                    pending=pending, assembly=assembly, evidence_window=evidence_window)

    def begin(self, state, operation_id, request):
        identifier(operation_id)
        original = state['jobs'].get(operation_id)
        if original is not None:
            require(original['request'] == request, '相同操作ID的请求内容不同')
            return False
        require(state['pending'] is None, '存在原操作待核，先恢复该操作')
        require(not self.job(operation_id).exists(), '输出目录已存在，拒绝覆盖')
        self.append(state['history'], 'start', dict(operation_id=operation_id, request=request))
        self.job(operation_id).mkdir(parents=True, exist_ok=False)
        return True

    def finish(self, operation_id, status, data):
        state = self.state()
        require(state['pending'] == operation_id, '原操作已变化')
        job = self.job(operation_id)
        files = {}
        for path in sorted(job.rglob('*')):
            require(not path.is_symlink() and path.resolve().is_relative_to(job), '产物越出工作目录')
            if path.is_file():
                files[path.relative_to(job).as_posix()] = file_hash(path)
        seal(job / 'outcome.json', dict(operation_id=operation_id, run_sha256=self.definition['run_sha256'],
             request=state['jobs'][operation_id]['request'], status=status, files=files, data=data), 'outcome_sha256')
        return self.recover(operation_id)

    def recover(self, operation_id):
        state = self.state()
        original = state['jobs'].get(operation_id)
        require(original is not None, '没有这个原操作')
        if original.get('outcome'):
            return original['outcome']
        require(state['pending'] == operation_id, '原操作不是待恢复项')
        require((self.job(operation_id) / 'outcome.json').is_file(), '原操作尚无完整回执，保留待核状态')
        result = self.outcome(operation_id)
        require(result['request'] == original['request'], '结果不属于原请求')
        self.append(state['history'], 'finish', dict(operation_id=operation_id, outcome_sha256=result['outcome_sha256']))
        return result

    def native(self, blender, job, stage, script, args, *, reserve, window=None):
        available = self.remaining(window) - reserve
        require(available > 0, '已到预算边界，保留候选供复评')
        command = [str(Path(blender).resolve(strict=True)), '--background', '--factory-startup', '--disable-autoexec',
                   '--python-exit-code', '1', '--python', str(script), '--', *map(str, args)]
        started = utc()
        with (job / (stage + '.log')).open('xb') as log:
            with subprocess.Popen(command, cwd=job, stdout=log, stderr=subprocess.STDOUT) as process:
                write(job / (stage + '-start.json'), dict(pid=process.pid, host='blender_background',
                      started_at=started.isoformat(), script_sha256=file_hash(script)))
                timed_out = False
                try:
                    code = process.wait(timeout=min(available, 600))
                except subprocess.TimeoutExpired:
                    timed_out = True
                    process.kill()
                    code = process.wait()
        write(job / (stage + '-exit.json'), dict(pid=process.pid, returncode=code, timed_out=timed_out,
              ended_at=utc().isoformat(), elapsed_seconds=(utc() - started).total_seconds()))
        require(code == 0 and not timed_out, f'后台Blender未完成 {stage}，查看该操作日志')

    def run_candidate(self, task_id, operation_id, script, blender):
        task = self.tasks.get(task_id)
        require(task is not None, '任务超出冻结范围')
        script = Path(script).resolve(strict=True)
        require(script.is_file() and script.suffix == '.py', '需要显式的本地生产脚本')
        script_hash = file_hash(script)
        state = self.state()
        request = dict(action='produce', task_id=task_id, producer=self.definition['operator'],
                       script_sha256=script_hash)
        prior = state['jobs'].get(operation_id)
        if prior is not None:
            require(prior['request'] == request, '相同操作ID的请求内容不同')
            return self.recover(operation_id)
        folder, manifest, plan, tasks, base = self.sources()
        attempts = sum(job['request'].get('task_id') == task_id for job in state['jobs'].values())
        require(attempts < self.standard['attempts_per_asset'], '已到该资产轮次上限')
        latest = state['candidates'].get(task_id)
        repair = None
        if latest:
            last_review = state['reviews'].get(latest['operation_id'], [])
            require(last_review and not last_review[-1]['accepted'], '须依据当前独立审稿返修')
            finding = last_review[-1]
            repair = dict(operation_id=latest['operation_id'], outcome_sha256=latest['outcome_sha256'],
                          review_sha256=digest(finding), reviewer=finding['report']['reviewer'],
                          review=finding)
        require(not state['assembly'] and self.remaining() > self.standard['reserve_seconds'], '生产额度已结束')
        self.begin(state, operation_id, request)
        job = self.job(operation_id)
        source_task = next(t for t in tasks if t['task_id'] == task_id)
        spec = dict(asset_id=task['asset_id'], asset_revision=f'a{attempts + 1}',
                    dimensions=task_dimensions(source_task, plan), tolerance_m=self.standard['tolerance_m'],
                    samples=self.standard['samples'])
        try:
            write(job / 'candidate-input.json', spec)
            write(job / 'task.json', source_task)
            write(job / 'standard.json', self.standard)
            if repair:
                write(job / 'repair-context.json', repair)
            spatial_ref = 'spatial-context.json'
            copy_evidence(local(folder, spatial_ref), job / spatial_ref, manifest['files'][spatial_ref])
            copy_evidence(script, job / 'producer.py', script_hash)
            reserve = self.standard['reserve_seconds']
            self.native(blender, job, 'produce', job / 'producer.py', [job / 'candidate-input.json', job / 'asset.blend'],
                        reserve=reserve)
            self.native(blender, job, 'inspect', HERE / 'blender_production.py',
                        ['candidate', job / 'candidate-input.json', job / 'candidate-native.json'], reserve=reserve)
            data = read_json(job / 'candidate-native.json')
            if repair:
                before = {name: view_settings(view) for name, view in latest['data']['views'].items()}
                after = {name: view_settings(view) for name, view in data['views'].items()}
                require(after == before,
                        '返修图证的固定机位或渲染条件已变化')
            report = read_json(job / 'inspection.json')
            c3 = receive(plan, source_task, report, root=job, file_ref='asset.blend', report_ref='inspection.json',
                         receipt_id=task_id + '-' + spec['asset_revision'], asset_revision=spec['asset_revision'])
            c3['observed']['native_editability'] = 'parametric' if data['checks']['editable_response'] == 'passed' else 'unknown'
            require(not validate(plan, source_task, c3), 'C3回收契约不符')
            write(job / 'receipt.json', c3)
            self.sources()
            data.update(asset_revision=spec['asset_revision'], attempt=attempts + 1)
            if repair:
                data['repair_from'] = repair['operation_id']
        except (ValueError, OSError, KeyError) as exc:
            return self.finish(operation_id, 'failed', dict(reason=str(exc)))
        return self.finish(operation_id, 'candidate', data)

    def add_review(self, report):
        fields(report, 'review_version operation_id outcome_sha256 standard_sha256 reviewer scope scores issues notes',
               '审稿记录字段不符')
        require(report['review_version'] == '1' and report['scope'] in ('full', 'issues'), '不支持的审稿记录')
        reviewer = report['reviewer']
        require(isinstance(reviewer, str) and reviewer.strip() and len(reviewer) <= 120
                and reviewer != self.definition['operator'], '须由独立上下文提交审稿')
        require(isinstance(report['notes'], str) and report['notes'].strip(), '需要审稿观察或证据限制')
        operation_id = identifier(report['operation_id'])
        state = self.state()
        existing = state['reviews'].get(operation_id, [])
        for review in existing:
            if review['report'] == report:
                return review
        self.sources()
        require(state['pending'] is None, '原执行尚待核对')
        result = state['jobs'].get(operation_id, {}).get('outcome')
        require(result is not None and result['status'] in ('candidate', 'assembled'), '候选尚无真实产物')
        require(result['outcome_sha256'] == report['outcome_sha256']
                and digest(self.standard) == report['standard_sha256'], '审稿依据旧候选或旧标准')
        task_id = result['request'].get('task_id')
        require(self.remaining(None if task_id else state['evidence_window']) > 0, '审稿预算已用完')
        if task_id:
            require(state['assembly'] is None and state['candidates'].get(task_id) == result, '该资产的候选已更新')
        else:
            require(state['assembly'] == result, '该集成候选已更新')
        require(not any(review['accepted'] for review in existing), '该版本独立验收已经记录')
        valid_views = {'front.png', 'back.png'} if task_id else {'assembly.png'}
        valid_views &= result['files'].keys()
        require(valid_views, '缺少实际固定图证')

        open_issues = {}
        for event in state['history']:
            if event['kind'] != 'review' or event['payload']['task_id'] != task_id:
                continue
            for issue in event['payload']['report']['issues']:
                if issue['state'] == 'open':
                    open_issues[issue['issue_id']] = issue
                else:
                    open_issues.pop(issue['issue_id'], None)
        require(isinstance(report['issues'], list) and len(report['issues']) <= 12, '问题记录超出范围')
        seen = set()
        for issue in report['issues']:
            fields(issue, 'issue_id state blocking observation evidence close_when', '问题字段不符')
            issue_id = identifier(issue['issue_id'])
            require(issue_id not in seen and type(issue['blocking']) is bool
                    and isinstance(issue['evidence'], str) and issue['evidence'] in valid_views
                    and all(isinstance(issue[k], str) and issue[k].strip() for k in ('observation', 'close_when')),
                    '问题缺少唯一ID、证据或关闭条件')
            seen.add(issue_id)
            old = open_issues.get(issue_id)
            if old:
                require(old['close_when'] == issue['close_when'] and old['blocking'] == issue['blocking'],
                        '原问题须沿用关闭条件及阻断性质')
            if issue['state'] == 'closed':
                require(old, '复测须关联原未关闭问题')
                open_issues.pop(issue_id)
            else:
                require(issue['state'] == 'open', '问题状态不支持')
                open_issues[issue_id] = issue

        scores = report['scores']
        scoring = self.standard['scoring']
        total = None
        reached = False
        if report['scope'] == 'issues':
            require(scores == {} and seen, '专项复测只记录问题')
        else:
            require(isinstance(scores, dict) and scores.keys() == scoring.keys(), '完整审稿须覆盖全部维度')
            for dimension in scores.values():
                fields(dimension, 'value evidence observation', '评分字段不符')
                require((dimension['value'] is None or number(dimension['value'], 0, 10))
                        and isinstance(dimension['evidence'], str) and dimension['evidence'] in valid_views
                        and isinstance(dimension['observation'], str) and dimension['observation'].strip(),
                        '评分须有实际图证和观察')
            if all(dimension['value'] is not None for dimension in scores.values()):
                value = sum(Decimal(str(scores[key]['value'])) * Decimal(str(rule['weight']))
                            for key, rule in scoring.items())
                total = str(value)
                reached = (value >= Decimal(str(self.standard['total_min']))
                           and all(scores[key]['value'] >= rule['minimum'] for key, rule in scoring.items()))
        checks = result['data']['checks']
        technical = all(checks.get(key) == 'passed' for key in (CHECKS if task_id else ('native_reopen', 'support', 'exchange')))
        accepted = technical and reached and not any(issue['blocking'] for issue in open_issues.values())
        review = dict(report=report, task_id=task_id, total=total, technical_passed=technical,
                      accepted=accepted, open_issues=list(open_issues.values()))
        self.append(state['history'], 'review', review)
        return review

    def integrate(self, operation_id, blender):
        state = self.state()
        results = []
        for asset in self.standard['assets']:
            candidate = state['candidates'].get(asset['task_id'])
            require(candidate is not None, '两项候选均需实际生产和回收')
            reviews = state['reviews'].get(candidate['operation_id'], [])
            require(reviews and reviews[-1]['accepted'], '两项当前版本均须通过完整独立审稿和硬项')
            results.append(candidate)
        request = dict(action='integrate', integrator=self.definition['operator'],
                       candidates=[result['outcome_sha256'] for result in results])
        prior = state['jobs'].get(operation_id)
        if prior is not None:
            require(prior['request'] == request, '相同操作ID的集成来源不同')
            return self.recover(operation_id)
        require(state['assembly'] is None and self.remaining() > self.standard['reserve_seconds'], '已集成或已到预留复评边界')
        folder, manifest, plan, tasks, base = self.sources()
        self.begin(state, operation_id, request)
        job = self.job(operation_id)
        try:
            assets = []
            for spec, result in zip(self.standard['assets'], results):
                own = self.job(result['operation_id'])
                task = self.tasks[spec['task_id']]
                assets.append(dict(spec, blend=str(own / 'asset.blend'), asset_id=task['asset_id'],
                                   asset_revision=result['data']['asset_revision'],
                                   object_name=result['data']['object_name'], instance_id=task['asset_id'] + '-01'))
            native_input = dict(assets=assets, base=str(base), floor_id=self.standard['floor_id'],
                                room_bounds=self.definition['room_bounds'], assembly_view=self.standard['assembly_view'],
                                samples=self.standard['samples'])
            write(job / 'assembly-input.json', native_input)
            reserve = self.standard['reserve_seconds']
            for mode, result_name in (('assemble', 'assembly-native.json'), ('reopen', 'assembly-reopen.json')):
                self.native(blender, job, mode, HERE / 'blender_production.py',
                            [mode, job / 'assembly-input.json', job / result_name], reserve=reserve)
            assembled = read_json(job / 'assembly-native.json')
            reopened = read_json(job / 'assembly-reopen.json')
            require(reopened['reopened'] and reopened['baseline_preserved'], '集成未独立重开')
            self.write_assembled_c3(job, plan, tasks, results, assembled, reopened)
            self.sources()
            # Validate prior candidate hashes again after native appends and export.
            for result in results:
                self.outcome(result['operation_id'])
            data = dict(checks=dict(native_reopen='passed', support='passed', exchange='passed'),
                        instances=assembled['instances'], contacts=reopened['contacts'], view=reopened['view'],
                        candidate_ids=[result['operation_id'] for result in results])
        except (ValueError, OSError, KeyError) as exc:
            return self.finish(operation_id, 'failed', dict(reason=str(exc)))
        return self.finish(operation_id, 'assembled', data)

    def continue_evidence(self, seconds, instruction):
        """Record the user's explicit continuation of an expired assembly review."""
        require(type(seconds) is int and self.standard['reserve_seconds'] < seconds <= self.standard['wall_seconds']
                and isinstance(instruction, str) and 0 < len(instruction.strip()) <= 500,
                '需要有界时长及用户接续记录')
        state = self.state()
        previous = state['evidence_window']
        if previous:
            require(previous['seconds'] == seconds and previous['instruction'] == instruction,
                    '原接续窗口已经登记')
            return previous
        assembly = state['assembly']
        require(assembly and state['pending'] is None and self.remaining() == 0
                and not any(review['accepted'] for review in state['reviews'].get(assembly['operation_id'], [])),
                '仅接续原预算已到期的待复评集成')
        self.sources()
        event = self.append(state['history'], 'evidence_window',
                            dict(seconds=seconds, instruction=instruction, original_remaining_seconds=0,
                                 source_outcome_sha256=assembly['outcome_sha256']))
        return dict(event['payload'], started_at=event['recorded_at'])

    def reframe(self, operation_id, issue_id, lens_mm, blender):
        """Retake only the framing evidence of a previously assembled model."""
        issue_id = identifier(issue_id)
        require(number(lens_mm, 22, 44), '集成补拍需要22–44 mm的镜头')
        state = self.state()
        prior = state['jobs'].get(operation_id)
        if prior:
            original = prior['request']
            require(original['action'] == 'reframe' and original['issue_id'] == issue_id
                    and original['lens_mm'] == lens_mm, '相同操作ID的补拍条件不同')
            return self.recover(operation_id)
        assembly = state['assembly']
        require(assembly and assembly['request']['action'] == 'integrate', '需要原集成副本，最多完成一次补拍')
        source_op = assembly['operation_id']
        reviews = state['reviews'].get(source_op, [])
        review = reviews[-1] if reviews else None
        require(review and review['report']['scope'] == 'full' and not review['accepted']
                and any(issue['issue_id'] == issue_id and issue['blocking'] for issue in review['open_issues']),
                '需要针对原集成图的完整独立审稿和未关闭问题')
        require(lens_mm < assembly['data']['view']['lens_mm'], '补拍仅放宽原机位视场')
        attempts = sum(job['request']['action'] == 'reframe' for job in state['jobs'].values())
        window = state['evidence_window']
        require(attempts < 2 and self.remaining(window) > self.standard['reserve_seconds'], '已到补拍或复评预算边界')
        self.sources()
        request = dict(action='reframe', integrator=self.definition['operator'], source_operation=source_op,
                       source_outcome_sha256=assembly['outcome_sha256'], review_sha256=digest(review),
                       issue_id=issue_id, lens_mm=lens_mm)
        self.begin(state, operation_id, request)
        job = self.job(operation_id)
        try:
            model_sha = assembly['files']['assembly.blend']
            spec = dict(model=str(self.job(source_op) / 'assembly.blend'), model_sha256=model_sha,
                        assembly_view=self.standard['assembly_view'], samples=self.standard['samples'], lens_mm=lens_mm)
            write(job / 'reframe-input.json', spec)
            write(job / 'reframe-review.json', review)
            self.native(blender, job, 'reframe', HERE / 'blender_production.py',
                        ['reframe', job / 'reframe-input.json', job / 'reframe-native.json'],
                        reserve=self.standard['reserve_seconds'], window=window)
            evidence = read_json(job / 'reframe-native.json')
            previous = dict(view_settings(assembly['data']['view']), lens_mm=lens_mm)
            require(view_settings(evidence['view']) == previous and evidence['model_sha256'] == model_sha,
                    '补拍只允许改变镜头视场')
            self.outcome(source_op)
            self.sources()
            data = dict(assembly['data'], view=evidence['view'], source_assembly=source_op)
        except (ValueError, OSError, KeyError) as exc:
            return self.finish(operation_id, 'failed', dict(reason=str(exc)))
        return self.finish(operation_id, 'assembled', data)

    def write_assembled_c3(self, job, plan, tasks, results, assembled, reopened):
        from scene_edit import load_project
        identity = [[int(i == j) for j in range(4)] for i in range(4)]
        write(job / 'plan.json', plan)
        room = self.standard['room_ref']
        task_map = {task['task_id']: task for task in tasks}
        result_map = {result['request']['task_id']: result for result in results}
        records, instances, surfaces = [], [], []
        for instance in assembled['instances']:
            task_id = instance['task_id']
            task = task_map[task_id]
            result = result_map[task_id]
            own = self.job(result['operation_id'])
            c3 = read_json(own / 'receipt.json')
            native_ref = f'assets/{task_id}.blend'
            inspection_ref = f'assets/{task_id}-inspection.json'
            copy_evidence(own / 'asset.blend', job / native_ref, result['files']['asset.blend'])
            copy_evidence(own / 'inspection.json', job / inspection_ref, result['files']['inspection.json'])
            c3['source_files'][0]['file_ref'] = native_ref
            c3['observed']['native_editability'] = 'parametric'
            for check in c3['checks']:
                if check.get('evidence_ref') == 'inspection.json':
                    check['evidence_ref'] = inspection_ref
            pref = task['plan_ref']
            revision = instance['asset_revision']
            iid = instance['instance_id']
            frame = plan['coordinate_frame']
            asset_frame = dict(frame, frame_id='asset-local')
            c3.update(source_frame=asset_frame, normalized_frame=asset_frame, lifecycle='assembled')
            c3['normalization'] = dict(from_frame='asset-local', to_frame='asset-local', matrix=identity,
                                       applied_by='pipeline', already_applied=True, target_origin=[0, 0, 0],
                                       evidence_ref=inspection_ref)
            c3['instances'] = [dict(instance_id=iid, instance_revision='i1', room_ref=room, plan_ref=pref,
                                    asset_ref=dict(asset_id=task['asset_id'], asset_revision=revision),
                                    fit=dict(from_frame='asset-local', to_frame='instance-fit', matrix=identity),
                                    placement=dict(from_frame='instance-fit', to_frame=frame['frame_id'], matrix=instance['matrix']))]
            for format_name, hash_key in (('blend', 'model_sha256'), ('glb', 'exchange_sha256')):
                c3['outputs'].append(dict(artifact_id=f'{task_id}-{format_name}', format=format_name,
                    file_ref='assembly.' + format_name, sha256=reopened[hash_key], purpose='集成副本',
                    derivation=dict(asset_revision=revision, plan_ref=pref)))
            errors = validate(plan, task, c3)
            require(not errors, '集成C3校验失败：' + '；'.join(errors))
            task_ref = f'tasks/{task_id}.json'
            c3_ref = f'assemblies/{task_id}.json'
            write(job / task_ref, task)
            write(job / c3_ref, c3)
            records.append(dict(task=task_ref, assembly=c3_ref))
            surface = instance['surface']
            surfaces.append(surface)
            instances.append(dict(instance_id=iid, asset_id=task['asset_id'], asset_revision=revision,
                                  instance_revision='i1', object_name=instance['object_name'], room_ref=room,
                                  label=task['label'], support=surface['surface_id'], editable=True))
        config = dict(instance_project_version='1', task_id=self.definition['task_id'], label='双资产集成副本',
                      plan='plan.json', model='assembly.blend', model_sha256=reopened['model_sha256'],
                      records=records, instances=instances, surfaces=surfaces,
                      display_objects=assembled['display_objects'], material_groups={})
        path = job / 'instance-project.json'
        write(path, config)
        load_project(path, job)

    def public(self):
        state = self.state()
        source_error = None
        try:
            self.sources()
        except (OSError, ValueError, KeyError) as exc:
            source_error = str(exc)
        return dict(task_id=self.definition['task_id'], operator=self.definition['operator'],
                    plan_ref=self.definition['plan_ref'], standard_sha256=digest(self.standard),
                    standard=self.standard, started_at=self.definition['started_at'],
                    accepted=bool(not source_error and state['assembly'] and
                                  any(review['accepted'] for review in state['reviews'].get(
                                      state['assembly']['operation_id'], []))),
                    remaining_seconds=self.remaining(), source_error=source_error,
                    evidence_remaining_seconds=self.remaining(state['evidence_window']) if state['evidence_window'] else None,
                    tasks=list(self.tasks.values()), **state)


def initialise(snapshot_path, project_root, route_store, task_id, package_id, standard, operator, output):
    require(isinstance(operator, str) and operator.strip(), '需要真实执行者标识')
    snapshot_path = Path(snapshot_path).resolve(strict=True)
    project_root = Path(project_root).resolve(strict=True)
    route_store = Path(route_store).resolve(strict=True)
    snapshot = load_snapshot(snapshot_path)
    store = PreparationStore(RouteStore(snapshot, project_root, route_store))
    prepared = store.readback(task_id, package_id)
    require(prepared['current'], '请先冻结当前任务包')
    manifest, plan, tasks = validate_bundle(Path(prepared['folder']))
    bounds = check_standard(standard, plan, tasks)
    row, = [row for row in snapshot['tasks'] if row['workbench_task_id'] == task_id]
    base = row.get('base')
    require(base and not row['errors'], '需要通过读取核对的同源Blender基底')
    base_model = local(project_root, base['model_ref'])
    base_report = read_json(local(project_root, base['report_ref']))
    require(base_report['embedded_snapshot_sha256']['Spacebuilder_Plan.json'] == digest(plan)
            and file_hash(base_model) == base['sha256'], '基底与冻结C1不符')
    output = Path(output).resolve()
    require(not output.exists() and not output.is_relative_to(project_root)
            and not output.is_relative_to(route_store), '使用独立的新执行目录')
    output.mkdir(parents=True, exist_ok=False)
    task_rows = [{key: task[key] for key in ('task_id', 'asset_id', 'task_revision', 'design_revision', 'label')}
                 for task in tasks]
    seal(output / 'run.json', dict(run_version='1', snapshot=str(snapshot_path), snapshot_sha256=snapshot['snapshot_sha256'],
         project_root=str(project_root), route_store=str(route_store), task_id=task_id, package_id=package_id,
         manifest_sha256=manifest['manifest_sha256'], base_ref=base['model_ref'], base_sha256=base['sha256'],
         plan_ref=plan_ref(plan), room_bounds=bounds, standard=standard, operator=operator, tasks=task_rows,
         started_at=utc().isoformat()), 'run_sha256')
    return Run(output).public()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    for name in ('snapshot', 'project-root', 'route-store', 'standard', 'output'):
        init.add_argument('--' + name, type=Path, required=True)
    for name in ('task', 'package-id', 'operator'):
        init.add_argument('--' + name, required=True)
    for name in ('show', 'produce', 'review', 'integrate', 'reframe', 'recover', 'continue-evidence'):
        child = commands.add_parser(name)
        child.add_argument('run', type=Path)
        if name in ('produce', 'integrate', 'reframe', 'recover'):
            child.add_argument('--operation-id', required=True)
        if name in ('produce', 'integrate', 'reframe'):
            child.add_argument('--blender', type=Path, required=True)
        if name == 'produce':
            child.add_argument('--task', required=True)
            child.add_argument('--script', type=Path, required=True)
        if name == 'review':
            child.add_argument('--report', type=Path, required=True)
        if name == 'reframe':
            child.add_argument('--issue', required=True)
            child.add_argument('--lens-mm', type=float, required=True)
        if name == 'continue-evidence':
            child.add_argument('--seconds', type=int, required=True)
            child.add_argument('--instruction', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'init':
            result = initialise(args.snapshot, args.project_root, args.route_store, args.task, args.package_id,
                                read_json(args.standard), args.operator, args.output)
        else:
            run = Run(args.run)
            if args.command == 'show':
                result = run.public()
            elif args.command == 'produce':
                result = run.run_candidate(args.task, args.operation_id, args.script, args.blender)
            elif args.command == 'review':
                result = run.add_review(read_json(args.report))
            elif args.command == 'integrate':
                result = run.integrate(args.operation_id, args.blender)
            elif args.command == 'reframe':
                result = run.reframe(args.operation_id, args.issue, args.lens_mm, args.blender)
            elif args.command == 'continue-evidence':
                result = run.continue_evidence(args.seconds, args.instruction)
            else:
                result = run.recover(args.operation_id)
        print(encoded(result).decode('utf-8'), end='')
        return int(result.get('status') == 'failed')
    except (ValueError, OSError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

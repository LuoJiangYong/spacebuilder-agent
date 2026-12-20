"""Read-only comparisons of explicit, independently reopened whole-project revisions."""
import hashlib
from pathlib import Path
import re
import threading

from part_review import indexed, mesh_count
from project_changes import read_history, VerifiedFiles
from project_furniture import exchange, linear, target
from project_opening import difference, mm
from project_review import require
from workbench import digest, encoded, local, read_json


def check_pose(row, result, measured, receipt):
    instance, = receipt['instances']
    values = result['values']
    expected = target(row, values)
    matrix = result['placement']
    require(receipt['asset_id'] == row['asset'] and instance['instance_id'] == result['id'] == row['id']
            and instance['instance_revision'] == result['revision']
            and instance['placement']['matrix'] == matrix and instance['fit']['matrix'] == row['fit']
            and receipt['normalization']['matrix'] == row['normalization']
            and {o['format']: o['sha256'] for o in receipt['outputs']} == {'blend':result['model'], 'glb':result['sha']}
            and result['tint'] == linear(values['tint'])
            and all(result[k] == measured[k] for k in ('placement', 'bounds', 'tint', 'triangles'))
            and all(abs(expected[i][j]-matrix[i][j]) < .00001 for i in range(4) for j in range(4)),
            '调整目标、原生重开与交换记录不一致')


def wall_pair(data, result, measured, study):
    info = study['source']
    op = data['calibration']['opening']
    delta = difference(info, result['values'])
    original = difference(info, dict(x=info['start']))
    require(info['id'] == result['id'] and info['names'][:2] == op['jambs']
            and original['ends'] == list(map(mm, op['ends'])) and info['gap'] == [v*1000 for v in op['gap']]
            and delta == result['difference'] == study['target'] and measured == study['measured_m']
            and list(map(mm, measured['ends'])) == delta['ends']
            and measured['seam'] and all(mm(v) == info['seam'] for v in measured['seam'])
            and len(measured['rays']) == result['rays'] > 0, '墙端、接缝或重开测量不符')
    profiles = info['profiles']
    indices = info['indices']
    walls = data['layout']['walls']
    require(len(set(indices)) == len(indices) == len(profiles) == 3
            and all(0 <= i < len(walls) and not walls[i]['holes'] and walls[i]['points'] == ring+[ring[0]]
                    for i,ring in zip(indices,profiles)), '墙段映射已变化')
    return dict(indices=indices[:2], profiles=profiles[:2], sides=info['sides'],
                original=original, proposed=delta, affected=[v['id'] for v in info['affected']])


class Comparison(VerifiedFiles):
    def __init__(self, review, config):
        self.review = review
        self.config = Path(config)
        spec = read_json(self.config)
        self.signature = digest(spec)
        self.verified = {}
        self.lock = threading.Lock()
        snapshot = review.snapshot
        self.data = snapshot['data']
        self.rows = indexed(self.data['rows'], 'id')
        self.base = self.data['batches'][-1]['sha']
        require(spec['version'] == 1 and spec['review'] == snapshot['snapshot_sha256']
                and spec['base'] == self.base, '比较清单不是当前整屋底版')
        self.cases = spec['cases']
        indexed(self.cases, 'id')
        for case in self.cases:
            require(case['kind'] in ('repair','furniture','opening')
                    and (case['kind'] == 'repair' or all(re.fullmatch('[0-9a-f]{64}', case[k])
                         for k in ('head','proof'))), '需明确选择已重开的方案')
        self.catalog = dict(signature=self.signature, base=self.base, review=spec['review'],
                            cases=[dict(id=c['id'], kind=c['kind']) for c in self.cases])

    def version(self, case):
        root = self.review.root
        snapshot = self.review.snapshot
        identity, kind = case['id'], case['kind']
        if kind == 'repair':
            check = self.data['recheck']
            row = self.rows[identity]
            item = indexed(check['items'], 'id')[identity]
            require(check['base'] == self.base and check['scene'] in snapshot['watch'].values()
                    and item['mode'] == 'repair' and item['sha'] != row['sha']
                    and all(sha in snapshot['media'] for sha in (row['sha'], item['sha'])), '缺少独立的修复版本')
            return dict(model=check['scene'], revision=check['operation'], sha=item['sha'],
                        limit=item['limit'], reason=item['reason'], version=item['version']), None
        directory = local(root, case['store'])
        binding = read_json(local(directory, 'binding.json'))
        require(binding['version'] == 1 and binding['review'] == snapshot['snapshot_sha256']
                and snapshot['watch'][binding['model']] == self.base, '方案底版不匹配')
        first = digest(binding)
        folder = local(directory, first)
        _, events, stack, _ = read_history(folder, first, case['head'])
        require(len(stack) == 1 and len(events) >= 2 and events[-1]['command']['action'] == 'apply'
                and events[-2]['command']['action'] == 'draft', '仅比较独立单次应用版')
        result, draft = stack[0], events[-2]['command']
        revision = result['revision']
        require(result['id'] == draft['id'] == identity and result['values'] == draft['values']
                and re.fullmatch(('w' if kind == 'opening' else 'i')+'[a-f0-9]{16}', revision)
                and result['model'] != self.base, '方案对象或目标不一致')
        path = local(folder, revision)
        require(self.matches(local(path, 'scene.blend'), result['model'], True), '原生方案变化')
        proof_file = local(path, 'reopen.json')
        proof = read_json(proof_file)
        require(self.matches(proof_file, case['proof'], False) and proof['operation'] == revision, '重开凭据变化')
        view = dict(revision=revision, model=result['model'])
        if kind == 'opening':
            study = read_json(local(path, 'study.json'))
            require(binding['mode'] == 'opening_study' and study['revision'] == revision
                    and study['model'] == result['model'] and study['base_scene'] == self.base
                    and study['review'] == binding['review'] and study['draft_operation'] == draft['operation']
                    and result['proof'] == case['proof'] and result['record'] == digest(study), '开口依据变化')
            return dict(**view, **wall_pair(self.data, result, proof['measured'], study)), None
        row = self.rows[identity]
        receipt = read_json(local(path, 'assembly.json'))
        require(identity in indexed(binding['instances'], 'id') and digest(receipt) == result['record']
                and snapshot['watch'][row['file']] == row['sha'], '家具依据变化')
        check_pose(row, result, proof['measured'], receipt)
        paths = [local(root,row['file']), local(path,'scene.glb')]
        for p,sha in zip(paths,(row['sha'],result['sha'])):
            require(p.stat().st_size <= 48*1024**2 and self.matches(p, sha, True), '模型版本有变化')
        return dict(**view, **{k:result[k] for k in ('placement','values','bounds','sha')}), paths

    def check_config(self):
        require(digest(read_json(self.config)) == self.signature, '比较清单变化')

    def get(self, route, send):
        if route == 'comparison':
            return send(200, encoded(self.catalog), 'application/json')
        match = re.fullmatch(r'comparison/([0-9]{1,5})(?:/([ab]))?', route)
        if not match or int(match[1]) >= len(self.cases):
            return send(404)
        case = self.cases[int(match[1])]
        try:
            with self.lock:
                self.check_config()
                require(self.review.wait_ready(), '来源尚未就绪')
                view, paths = self.version(case)
                if match[2]:
                    if not paths:
                        return send(404)
                    row = self.rows[case['id']]
                    raw = paths[0].read_bytes()
                    require(hashlib.sha256(raw).hexdigest() == row['sha'] and mesh_count(raw), '原件变化')
                    if match[2] == 'a' and 'left' in view:
                        left = view['left']
                        raw = exchange(raw, linear(left['values']['tint']), row, left['revision'], left['placement'])
                        require(hashlib.sha256(raw).hexdigest() == left['sha'], '前版交换件变化')
                    if match[2] == 'b':
                        expected = exchange(raw, linear(view['values']['tint']), row, view['revision'], view['placement'])
                        raw = paths[1].read_bytes()
                        require(expected == raw and hashlib.sha256(raw).hexdigest() == view['sha'], '交换件未保留模型或材质')
                require(self.review.wait_ready(), '需重新核对')
            if match[2]:
                return send(200, raw, 'model/gltf-binary')
            return send(200, encoded(dict(**view, **self.catalog['cases'][int(match[1])],
                                          signature=self.signature)), 'application/json')
        except (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError, OverflowError):
            return send(409)

"""Opt-in, isolated model trials on an existing whole review. One target per active branch."""
import copy
import hashlib
import itertools
import math
from pathlib import Path
import secrets
import shutil

from part_review import indexed
from project_changes import run_native
from project_furniture import Furniture, NEUTRAL, check_space, derive_receipt, exchange, linear, texture_source
from project_library import reuse_binding
from project_review import require
from route_plan import publish
from validate_contracts import validate
from workbench import digest, encoded, file_hash, load_snapshot, local, read_json


def floor_record(row, item, contact, watch):
    require(row['id'] in item['instances'] and row['asset'] == item['key']
            and row['sha'] == item['sha'] == watch[row['file']] and row['file'] == item['file']
            and item['allowed'] and not item['historic'] and item['format'] == 'GLB'
            and item['state'] in ('check', 'reuse') and item['shape'] in ('passed', 'not_checked')
            and item['packed'] and item['meshes'] == item['materials'] == 1 and item['images'] == 2,
            '只支持同版已登记、允许本地试摆的单网格内嵌贴图件')
    require(contact['mode'] in ('floor', 'r8_floor') and contact['state'] == 'touch'
            and contact['axis'] == 2 and contact['sign'] == -1 and contact['host']
            and contact['hits'] == contact['total'] >= 3, '需要同版实测落地支撑')
    m = row['placement']
    require(row['fit'] == [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
            and all(math.isfinite(x) for line in m for x in line)
            and all(abs(a-b) < 1e-5 for a,b in zip(
                [m[0][0]**2+m[1][0]**2, m[0][1], m[1][1], m[0][2], m[1][2], *m[2][:3], *m[3]],
                [1, -m[1][0], m[0][0], 0, 0, 0, 0, 1, 0, 0, 0, 1])), '不支持倾斜、额外缩放或非刚体摆放')
    return dict(row, host=contact['host'])


def compatible(target, other):
    require(other['state'] == 'reuse' and other['shape'] == 'passed' and other['sha'] != target['sha']
            and (target['category'],target['kind']) == (other['category'],other['kind'])
            and other['frame'] == target['frame'], '候选须为同子类、同坐标约定、不同摘要的可复用项目件')


def footprint(slot, source):
    """Conservative transformed envelope at the slot origin, preserving the donor scale."""
    a, b = source['placement'], slot['placement']
    c = b[0][0]*a[0][0] + b[1][0]*a[1][0]
    s = b[1][0]*a[0][0] - b[0][0]*a[1][0]
    points = []
    for x,y,z in itertools.product(*zip(*source['bounds'])):
        u, v = x-a[0][3], y-a[1][3]
        points.append([b[0][3]+c*u-s*v, b[1][3]+s*u+c*v, b[2][3]+z-a[2][3]])
    return [[fn(axis) for axis in zip(*points)] for fn in (min, max)]


def selected_task(task, slot):
    pair, = [p for p in task['assets'] if p['assembly']['asset_id'] == slot['asset']]
    assembly = pair['assembly']
    instance, = [i for i in assembly['instances'] if i['instance_id'] == slot['id']]
    require(instance['placement']['matrix'] == slot['placement'] and instance['fit']['matrix'] == slot['fit']
            and assembly['normalization']['matrix'] == slot['normalization']
            and any(i['sha256'] == slot['sha'] for i in assembly['source_files'])
            and pair['task']['task_id'] == slot['task'], '实例与原任务不符')
    return dict(task, assets=[dict(pair, assembly=dict(assembly, instances=[instance]))])


def trial_receipt(task, slot, source, result):
    # Preserve the target task's design role. The supplying asset has its own provenance.
    c3 = derive_receipt(task, slot, result, result['model'])
    c2 = copy.deepcopy(task['assets'][0]['task'])
    rev = result['revision']
    c2.update(task_revision='trial-'+rev,
              production=dict(route='existing_asset', status='assembled', tool_preference='Blender'))
    c3['task_ref'].update(task_revision=c2['task_revision'], design_revision=c2['design_revision'])
    c3['asset_revision'] = result['asset_revision']
    c3['normalization'].update(matrix=source['normalization'], evidence_ref='provenance.json')
    c3['instances'][0]['asset_ref']['asset_revision'] = c3['asset_revision']
    if slot['asset'] != source['asset']:
        c3['observed'] = dict(anchors=[], dimensions=dict(width=None, depth=None, height=None),
                              materials=1, textures=2, parts=[], native_editability='unknown',
                              triangles=result['triangles'])
        c3['issues'] = []
    for check in c3['checks']:
        check['asset_revision'] = c3['asset_revision']
    for artifact in c3['outputs']:
        artifact['derivation']['asset_revision'] = c3['asset_revision']
    errors = validate(task['plan'], c2, c3)
    require(not errors, '试摆任务与实例记录不符 '+str(errors[:2]))
    return c2, c3


class SwapTrials(Furniture):
    artifacts = Furniture.artifacts + [('task.json','task_hash'), ('provenance.json','provenance'),
                                       ('reopen.json','reopen'), ('apply.json','applied')]

    def __init__(self, review, store, blender):
        self.review, self.directory = review, Path(store).resolve()
        self.blender = Path(blender).resolve() if blender is not None else None
        config = read_json(local(self.directory, 'binding.json'))
        snap = review.snapshot
        self.data = data = snap['data']
        require(set(config) == {'version','review','model','instances'} and config['version'] == 2
                and config['review'] == snap['snapshot_sha256']
                and (self.blender is None or self.blender.is_file()), '试摆绑定不符')
        self.base = digest(config)
        self.model = local(review.root, config['model'])
        self.original = snap['watch'][config['model']]
        latest = data['batches'][-1]
        require(self.model.suffix.lower() == '.blend' and self.original == latest['sha']
                and self.model != local(review.root, latest['model']), '请使用同摘要底版副本')
        self.inputs = {config['model'], latest['model'], snap['project_ref'], data['calibration']['report'],
                       data['library']['config'], data['library']['scope']}
        project = read_json(local(review.root, snap['project_ref']))
        report = read_json(local(review.root, data['calibration']['report']))
        require(report['model_sha256'] == self.original, '支撑测量与底版不符')
        rows, items = indexed(data['rows'], 'id'), indexed(data['library']['items'], 'key')
        self.rows, self.options, self.tasks, self.bindings, tasks = {}, {}, {}, {}, {}

        def bind(identity):
            row = rows[identity]
            item, index = items[row['asset']], row['batch']
            record = floor_record(row, item, data['calibration']['contacts'][identity], snap['watch'])
            self.inputs.update(item['evidence'])
            if index not in tasks:
                ref = project['batches'][index]['snapshot']+'/snapshot.json'
                self.inputs.add(ref)
                batch = data['batches'][index]
                snapshot = load_snapshot(local(review.root, ref).parent)
                require(snapshot['snapshot_sha256'] == batch['digest'], '任务来源改变')
                task, = [t for t in snapshot['tasks'] if t['workbench_task_id'] == batch['task']]
                frame = task['plan']['coordinate_frame']
                require(frame['unit'] == 'm' and frame['up'] == 'Z', '要求米制 Z 向上')
                tasks[index] = task
            self.tasks[identity] = selected_task(tasks[index], row)
            return record

        for key, spec in indexed(config['instances'], 'id').items():
            choices = spec['alternatives']
            require(set(spec) == {'id','alternatives'} and isinstance(choices, list)
                    and len(set(choices)) == len(choices), '请逐实例指定互异的候选')
            slot = self.rows[key] = bind(key)
            measured = report['measurements'][key]
            require(measured['instance'] == key and measured['asset'] == slot['asset'] and measured['parts'] == 1
                    and not any(c.get('host') == measured['name'] for c in data['calibration']['contacts'].values()),
                    '目标身份不符或承托其他对象，请先核对联动')
            options = self.options[key] = {slot['asset']:slot}
            target = items[slot['asset']]
            for asset in choices:
                item = items[asset]
                compatible(target, item)
                donor = bind(item['instances'][0])
                require(slot['host'] == donor['host'], '宿主不同')
                self.bindings[asset] = reuse_binding(review, item)
                options[asset] = donor
        require(self.inputs <= snap['watch'].keys(), '缺少试摆来源')
        self.folder = self.directory/self.base
        if self.blender is None:
            require(self.folder.is_dir(), '只读试摆记录缺失')
        else:
            self.folder.mkdir(exist_ok=True)
        require(self.folder.resolve() == self.folder, '试摆目录异常')
        self.verified = {}

    def model_rows(self):
        return (r for group in self.options.values() for r in group.values())

    def state(self):
        result = super().state()
        result['trials'] = {key:{k:item['id'] for k,item in group.items()} for key,group in self.options.items()}
        return result

    def save(self, command, **kwargs):
        require(self.blender is not None, '交接时仅可查看试摆')
        self.review.scan()
        require(self.review.wait_ready(10), '核对未完成或来源已变化')
        return super().save(command, **kwargs)

    def check_draft(self, identity, values, changes):
        slot = self.rows[identity]
        require(not changes or set(changes) == {identity}, '本目录仅接续同一件，请先撤销或另建独立试摆')
        require(isinstance(values, dict) and set(values) == set(NEUTRAL)|{'asset'}
                and isinstance(values['asset'], str) and values['asset'] in self.options[identity], '模型未绑定到本实例')
        source = self.options[identity][values['asset']]
        prior = changes.get(identity, {}).get('values', dict(NEUTRAL, asset=slot['asset']))
        require(values != prior, '试摆与当前版相同')
        return check_space(self.data, dict(slot, bounds=footprint(slot, source)), {k:values[k] for k in NEUTRAL}, {})

    def apply(self, stack, draft):
        require(self.blender is not None, '交接时仅可查看试摆')
        key, values = draft['id'], draft['values']
        matrix = self.check_draft(key, values, {r['id']:r for r in stack})
        self.verify(stack)
        require(shutil.disk_usage(self.folder).free > self.model.stat().st_size*1.3, '副本空间不足')
        slot, donor = self.rows[key], self.options[key][values['asset']]
        revision = 'i'+secrets.token_hex(8)
        folder = self.folder/revision
        folder.mkdir()

        def record(row):
            raw = self.media(row['sha'])
            return dict(row, glb=str(local(self.review.root, row['file'])), **texture_source(raw))

        colour = linear(values['tint'])
        # Always replay the absolute trial from the pinned base. Do not combine edits across slots.
        asset_rev = 'trial-'+revision
        request = dict(revision=revision, asset_revision=asset_rev, source=str(self.model),
                       slot=record(slot), candidate=record(donor), target=matrix, colour=colour)
        measured = run_native(self.blender, folder, request, 'blender_swap.py')
        raw = self.media(donor['sha'])
        binary = exchange(raw, colour, dict(donor, id=key), revision, measured['placement'])
        publish(folder/'scene.glb', binary)
        result = dict(id=key, revision=revision, values=values, asset_revision=asset_rev, **measured,
                      model=file_hash(folder/'scene.blend'), sha=hashlib.sha256(binary).hexdigest(),
                      reopen=file_hash(folder/'reopen.json'), applied=file_hash(folder/'apply.json'))
        c2, c3 = trial_receipt(self.tasks[key], slot, donor, result)
        record_data = dict(version=1, base=self.original, binding=self.base, slot=slot, source=donor,
                           reuse=self.bindings.get(donor['asset']), revision=revision, host=slot['host'],
                           model=result['model'], exchange=result['sha'], placement=measured['placement'],
                           tint=colour, adoption='pending')
        for path, data, name in [('provenance',record_data,'provenance'),('task',c2,'task_hash'),('assembly',c3,'record')]:
            publish(folder/(path+'.json'), encoded(data))
            result[name] = digest(data)
        self.verify(stack)
        self.verify([result], inputs=False)
        return result

"""Explicit, reversible combinations of independently verified single-slot trials."""
import hashlib
from pathlib import Path
import re
import secrets
import shutil

from project_changes import ProjectChanges, run_native
from project_furniture import NEUTRAL, check_space, exchange, linear, texture_source
from project_quality import Quality
from project_review import require
from project_swap import SwapTrials, footprint
from route_plan import publish
from scene_edit import writer_lock
from workbench import digest, encoded, file_hash, local, read_json


def compatible(rows, manual=None):
    targets = {r['slot']['id'] for r in rows}
    require(rows and len(targets) == len(rows), '同一实例的不同版本不能叠加，请只选一版')
    if manual:
        require(manual['id'] not in targets, '手改与所选方案修改同一件，请保留现场并改选')
        targets.add(manual['id'])
    for row in rows:
        require(row['source']['id'] == row['slot']['id'] or row['source']['id'] not in targets,
                '取用模型也在变更范围内，请先拆开核对')


def check_layout(data, rows, manual):
    compatible(rows, manual)
    changes = {r['slot']['id']: r['item'] for r in rows}
    if manual:
        slot, values = manual['slot'], dict(NEUTRAL, x=manual['x'], y=manual['y'])
        matrix = check_space(data, slot, values, changes)
        bounds = [[x+values['x']/1000, y+values['y']/1000, z] for x,y,z in slot['bounds']]
        changes[slot['id']] = dict(bounds=bounds)
        manual.update(target=matrix, bounds=bounds)
    for row in rows:
        slot, item = row['slot'], row['item']
        proxy = dict(slot, bounds=footprint(slot, row['source']))
        row['target'] = check_space(data, proxy, {k:item['values'][k] for k in NEUTRAL}, changes)


def decision(current, adopted, command, mode):
    require(current and command['revision'] == current['revision'], '请重新核对当前副本')
    action = command['action']
    if action == 'undo':
        require(not adopted, '请先撤回采用决定')
        return False
    require(action in ('adopt','withdraw') and adopted == (action == 'withdraw'), '采用状态已变化')
    word = '采用' if action == 'adopt' else '撤回采用'
    prefix = '演练' if mode == 'rehearsal' else '正式'
    require(command['confirm'] == prefix+word+' '+current['revision'], '请明确确认所选版本及决定')
    return not adopted


class Merge(ProjectChanges):
    """Only the dedicated store is writable. Candidate stores and the project index stay read-only."""

    def __init__(self, resume, store, blender):
        self.resume, self.review = resume, resume.review
        self.directory = Path(store).absolute()
        require(self.directory.resolve() == self.directory, '请使用独立本机目录')
        self.config = config = read_json(local(self.directory, 'binding.json'))
        self.base = digest(config)
        self.original = resume.base
        self.blender = Path(blender).resolve() if blender is not None else None
        require(set(config) == {'version','index','mode','quality','trials','manual'} and config['version'] == 1
                and config['index'] == resume.signature and config['mode'] in ('rehearsal','project')
                and isinstance(config['trials'], list) and 1 <= len(config['trials']) <= 8, '合版与工程目录不符')
        self.quality = Quality(self.review, local(self.review.root, config['quality'])) if config['quality'] else None
        self.trials, self.slots, self.verified = {}, {}, {}
        if self.blender is None:
            self.verified = getattr(self.review, 'handoff_checks', {})
        for pin in config['trials']:
            folder = local(self.review.root, pin['store'])
            require(set(pin) == {'store','binding','head','revision'} and re.fullmatch('i[a-f0-9]{16}', pin['revision'])
                    and pin['revision'] not in self.trials and digest(read_json(folder/'binding.json')) == pin['binding']
                    and (folder/pin['binding']).is_dir(), '请指定已重开的单件试摆')
            trial = SwapTrials(self.review, folder, self.blender)
            if self.blender is None:
                trial.verified = self.verified
            require(trial.original == self.original and trial.base == pin['binding'], '试摆底版不同')
            self.model = trial.model
            self.trials[pin['revision']] = trial
            self.slots.update(trial.rows)
        manual = config['manual']
        if manual is not None:
            require(set(manual) == {'file','sha','id','x','y'} and manual['id'] in self.slots
                    and (manual['x'] or manual['y']) and manual['sha'] != self.original
                    and local(self.review.root,manual['file']).suffix.lower() == '.blend', '请指定另存的独立平移副本')
        self.folder = self.directory/self.base
        if self.blender is None:
            require(self.folder.is_dir(), '只读合版记录缺失')
        else:
            self.folder.mkdir(exist_ok=True)
        require(self.folder.resolve() == self.folder, '合版目录异常')
        resume.catalog['merge'] = True

    def inputs(self, *, cached=True):
        self.resume.check_config()
        require(digest(read_json(self.directory/'binding.json')) == self.base, '合版绑定变化，请重开')
        require(self.review.wait_ready(90), '底版来源异常或仍在核对')
        refs = set()
        records = {}
        for pin in self.config['trials']:
            rev = pin['revision']
            trial = self.trials[rev]
            head, events, stack, draft = trial.history()
            require(head == pin['head'] and stack and not draft and not trial.busy() and
                    stack[-1]['revision'] == rev and trial.directory == local(self.review.root,pin['store']) and
                    digest(read_json(trial.directory/'binding.json')) == pin['binding'], '试摆已有变化，请重选版本')
            refs.update(trial.inputs)
            path = trial.verify(stack, inputs=False, cached=cached).parent
            item = stack[-1]
            key, values = item['id'], item['values']
            applied, = [i for i,e in enumerate(events) if e['command']['action']=='apply'
                        and e['result']['revision']==rev]
            proposal = events[applied-1]['command']
            require(applied > 0 and proposal['action']=='draft' and proposal['id']==key
                    and proposal['values']==values, '试摆与草稿依据不符')
            slot = trial.rows[key]
            source = trial.options[key][values['asset']]
            info = read_json(path/'provenance.json')
            native = read_json(path/'reopen.json')
            require(info['base'] == self.original and info['binding'] == trial.base and info['slot'] == slot
                    and info['source'] == source and info['revision'] == rev and info['model'] == item['model']
                    and info['exchange'] == item['sha'] and info['placement'] == item['placement']
                    and info['tint'] == linear(values['tint']) and info['host'] == slot['host']
                    and info['adoption'] == 'pending' and native['operation'] == rev and native['instance'] == key
                    and native['measured'] == {k:item[k] for k in native['measured']}
                    and read_json(path/'apply.json') == native, '原生试摆与来源记录不符')
            records[rev] = dict(item=item, slot=slot, source=source, path=path)
        for ref in refs:
            path = local(self.review.root, ref)
            stat = path.stat()
            if cached and self.review.stamps.get(ref) == (stat.st_size, stat.st_mtime_ns, stat.st_ino):
                continue
            require(self.matches(path, self.review.snapshot['watch'][ref], cached), '底版或依据已变化')
        return records

    def prepare(self, records, command):
        ids, use = command['selected'], command['manual']
        require(isinstance(ids, list) and ids and len(ids) == len(set(ids)) and all(i in records for i in ids)
                and type(use) is bool, '请选择互异的单件试摆版本')
        rows = [records[i] for i in sorted(ids)]
        manual = None
        if use:
            spec = self.config['manual']
            require(spec, '未指定手改副本')
            path = local(self.review.root, spec['file'])
            require(self.matches(path,spec['sha'],command['action']=='check'), '手改版本变化，请重新核对')
            manual = dict(spec, slot=self.slots[spec['id']], file=str(path))
        check_layout(self.resume.data, rows, manual)
        signature = digest(dict(binding=self.base, head=command['head'], selected=ids, manual=use))
        return rows, manual, signature

    def native_row(self, row):
        raw = local(self.review.root, row['file'])
        data = raw.read_bytes()
        require(hashlib.sha256(data).hexdigest() == row['sha'], '模型文件变化')
        return dict(row, glb=str(raw), **texture_source(data))

    def build(self, rows, manual):
        require(self.blender is not None, '交接时仅可查看合版')
        require(shutil.disk_usage(self.folder).free > self.model.stat().st_size*1.4, '副本空间不足')
        trials = []
        for row in rows:
            item, source, slot = row['item'], row['source'], row['slot']
            colour = linear(item['values']['tint'])
            request = dict(slot=self.native_row(slot), candidate=self.native_row(source), target=row['target'],
                           bounds=item['bounds'], colour=colour, revision=item['revision'], asset_revision=item['asset_revision'])
            data = exchange(Path(request['candidate']['glb']).read_bytes(), colour, dict(source,id=slot['id']),
                            item['revision'], item['placement'])
            require(hashlib.sha256(data).hexdigest() == item['sha'], '交换内容与目标不符')
            trials.append(request)
        if manual:
            manual = dict(manual, slot=self.native_row(manual['slot']))
        revision = 'm'+secrets.token_hex(8)
        folder = self.folder/revision
        folder.mkdir()
        request = dict(revision=revision, source=str(self.model), trials=trials, manual=manual)
        measured = run_native(self.blender, folder, request, 'blender_merge.py')
        model = file_hash(folder/'scene.blend')
        objects = []
        for row in rows:
            item, src, key = row['item'], row['source'], row['slot']['id']
            require(measured[key] == read_json(row['path']/'reopen.json')['measured'], '合版后测量与独立版不符')
            objects.append(dict(id=key, source=src['id'], revision=item['revision'], sha=item['sha']))
        if manual:
            key = manual['id']
            objects.append(dict(id=key, source=key, revision=revision, sha=manual['slot']['sha']))
        receipt = dict(version=1, revision=revision, base=self.original, binding=self.base, model=model,
                       manual=self.config['manual'] if manual else None, objects=objects, measured=measured,
                       adoption='pending', downstream='recheck', reopen=file_hash(folder/'reopen.json'),
                       origins=[dict(revision=r['item']['revision'], model=r['item']['model'],
                                     provenance=r['item']['provenance'], task=r['item']['task_hash'],
                                     assembly=r['item']['record']) for r in rows])
        publish(folder/'merge.json', encoded(receipt))
        return dict(revision=revision, model=model, receipt=digest(receipt))

    def timeline(self):
        head, events, _, _ = self.history()
        current, adopted = None, False
        history = []
        for event in events:
            cmd = event['command']
            action = cmd['action']
            if action == 'apply':
                require(not current, '请先回退当前副本')
                current = event['result']
                require(re.fullmatch('m[a-f0-9]{16}', current['revision']), '版本号异常')
            else:
                adopted = decision(current,adopted,cmd,self.config['mode'])
            history.append(dict(action=action, revision=current['revision'], operation=cmd['operation']))
            if action == 'undo':
                current = None
        return head, events, history, current, adopted

    def receipt(self, current, cached=True):
        folder = local(self.folder, current['revision'])
        receipt = read_json(folder/'merge.json')
        require(digest(receipt) == current['receipt'] and receipt['model'] == current['model']
                and receipt['revision'] == current['revision'] and receipt['binding'] == self.base
                and receipt['base'] == self.original and self.matches(local(folder,'scene.blend'), current['model'], cached)
                and self.matches(local(folder,'reopen.json'),receipt['reopen'],cached)
                and self.matches(local(folder,'apply.json'),receipt['reopen'],cached), '合版文件缺失或被修改，请先保护现场')
        native = read_json(local(folder,'reopen.json'))
        require(native['operation'] == receipt['revision'] and native['measured'] == receipt['measured']
                and {r['id'] for r in receipt['objects']} == set(native['measured']), '重开记录与合版清单不符')
        if receipt['manual']:
            manual = receipt['manual']
            require(manual == self.config['manual'] and self.matches(local(self.review.root,manual['file']),
                    manual['sha'],cached), '手改来源变化，请保留现场')
        return receipt

    def state(self):
        from project_visual import merge_choice
        records = self.inputs()
        head, _, history, current, adopted = self.timeline()
        choices = [dict(id=r['slot']['id'], source=r['source']['id'], revision=rev, values=r['item']['values'],
                        model=r['item']['model'], host=r['slot']['host']) for rev,r in records.items()]
        manual = self.config['manual']
        quality = self.quality.report() if self.quality else None
        issues = [dict(id=i['instance'], label=i['detail'], stage=i['stage']) for i in quality['items']
                  if i['instance'] in self.slots] if quality and quality['state']=='current' else None
        return dict(head=head, mode=self.config['mode'], busy=self.busy(), base=self.original, choices=choices,
                    selection=merge_choice(self.review, self.base, head, current) if current else None,
                    current=self.receipt(current) if current else None, history=history, issues=issues,
                    manual={k:manual[k] for k in ('id','x','y','sha')} if manual else None,
                    adopted=adopted, adoption='adopted' if adopted and self.config['mode']=='project' else 'pending')

    def media(self, sha):
        _, _, _, current, _ = self.timeline()
        require(current and not self.review.failed, '没有可回载的副本')
        objects = self.receipt(current)['objects']
        require(any(item['sha']==sha for item in objects), '未知合版资源')
        self.inputs()
        for item in objects:
            if item['sha'] == sha:
                if item['revision'] in self.trials:
                    return self.trials[item['revision']].media(sha)
                return next(t for t in self.trials.values() if item['id'] in t.rows).media(sha)
        raise ValueError('未知合版资源')

    def save(self, command):
        require(self.blender is not None, '交接时仅可查看合版')
        fields = {'check':{'selected','manual'}, 'apply':{'selected','manual','check'},
                  'adopt':{'revision','confirm'}, 'withdraw':{'revision','confirm'}, 'undo':{'revision'}}
        require(isinstance(command,dict) and command.get('action') in fields
                and set(command) == {'head','operation','action'} | fields[command['action']]
                and re.fullmatch('[a-f0-9]{32}',command['operation']), '无效合版请求')
        with writer_lock(self.folder, recover=True):
            checked = self._write(command)
        # Read after releasing our own lock, including idempotent replays.
        return checked if checked is not None else self.state()

    def _write(self, command):
        action = command['action']
        head, events, _, current, adopted = self.timeline()
        self.review.scan()
        for event in events:
            if event['command']['operation'] == command['operation']:
                require(event['command'] == command, '操作号已使用')
                if event['command']['action'] == 'apply':
                    self.receipt(event['result'])
                return None
        require(command['head'] == head, '版本已变化，请刷新')
        records = self.inputs(cached=action not in ('apply','adopt'))
        result = None
        if action in ('check','apply'):
            require(not current, '请先回退当前副本')
            rows, manual, token = self.prepare(records,command)
            if action == 'check':
                return dict(head=head, check=token)
            require(command['check'] == token, '选择已变化，请重新预检')
            result = self.build(rows, manual)
            self.receipt(result)
            if manual:
                require(self.matches(Path(manual['file']),manual['sha'],False), '写入时手改副本变化')
        else:
            decision(current,adopted,command,self.config['mode'])
            self.receipt(current,cached=False)
        self.review.scan()
        self.inputs()
        require(self.history()[0] == head, '写入时版本变化')
        event = dict(command=command,result=result)
        publish(self.folder/f'event-{len(events)+1:07d}.json', encoded(dict(event,digest=digest(event))))

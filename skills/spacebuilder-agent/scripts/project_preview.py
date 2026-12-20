"""Project-side single-object previews and explicitly selected colour feedback."""
import math
from pathlib import Path
import re
import shutil

import portable_preview
from preview_delivery import staged
from preview_object import display_glb, members, sha
from project_comparison import Comparison, check_pose
from project_furniture import Furniture, exchange, linear
from project_review import Review, load_review, require
from route_plan import parse
from scene_edit import writer_lock
from workbench import digest, encoded, file_hash, local, read_json


def prepare_preview(snapshot, root, comparison, identity, label, test, output, blender):
    """Fork the explicitly selected first furniture operation, never the latest directory."""
    review = Review(load_review(snapshot), Path(root).resolve())
    selected = Comparison(review, comparison)
    case = next((c for c in selected.cases if c['kind'] == 'furniture' and c['id'] == identity), None)
    require(case is not None, '请选择比较清单内已重开的家具试摆')
    source = local(review.root, case['store'])
    require(not Path(output).resolve().is_relative_to(source), '请在原调整目录外新建预览副本')
    spec = dict(version=1, id=identity, head=case['head'], proof=case['proof'], label=label, test=test)
    with staged(output) as stage:
        item, _ = selected.version(case)
        binding = local(source, 'binding.json')
        base = digest(read_json(binding))
        origin = local(source, base)
        dest = stage/base
        revision = item['revision']
        require(shutil.disk_usage(stage).free > local(origin, revision+'/scene.blend').stat().st_size*1.3,
                '预览副本空间不足')
        (dest/revision).mkdir(parents=True)
        shutil.copyfile(binding, stage/'binding.json')
        (stage/'source.json').write_bytes(encoded(spec))
        for ref in ('event-0000001.json','event-0000002.json'):
            shutil.copyfile(local(origin, ref), dest/ref)
        for ref in ('scene.blend','scene.glb','assembly.json','apply.json','reopen.json'):
            shutil.copyfile(local(origin, revision+'/'+ref), dest/revision/ref)
        store = ObjectPreview(review, stage, blender)
        _, events, stack, _ = store.history()
        manifest, _ = store.materialize(events, stack[-1])
        require(digest(read_json(comparison)) == selected.signature and review.wait_ready(),
                '复制时清单或整屋来源有变')
        return manifest


def decode_feedback(envelope, manifest):
    require(isinstance(envelope, dict) and envelope.keys() == {'payload', 'sha256'}
            and isinstance(envelope['payload'], str) and len(envelope['payload']) <= 4096
            and sha(envelope['payload'].encode()) == envelope['sha256'], '反馈不完整或文件已变化')
    return validate_feedback(parse(envelope['payload']), manifest)


def validate_feedback(data, manifest):
    expected = {k: manifest[k] for k in ('version', 'test', 'object', 'revision', 'delivery', 'tint')}
    require(isinstance(data, dict) and data.keys() == expected.keys() | {'operation', 'view', 'proposed'}
            and encoded({k: data[k] for k in expected}) == encoded(expected),
            '反馈与此交付、实例、原色调或当前版本不匹配')
    require(isinstance(data['operation'], str) and re.fullmatch('[0-9a-f]{32}', data['operation']),
            '反馈操作号无效')
    view = data['view']
    require(isinstance(view, dict) and view.keys() == {'projection','eye','target','fov','aspect'}
            and view['projection'] == 'perspective' and view['fov'] == 36 and view['aspect'] == '4:3'
            and view['target'] == [0,0,0] and isinstance(view['eye'], list) and len(view['eye']) == 3
            and all(type(x) in (float, int) and abs(x) <= 6.001 for x in view['eye']+view['target'])
            and .699 <= math.hypot(*view['eye']) <= 6.001, '观察机位超出预览范围')
    linear(data['proposed'])
    require(data['tint'] != data['proposed'], '色调没有变化')
    return data


class ObjectPreview(Furniture):
    """The starting apply event is immutable, even on undo. No general furniture endpoint."""

    def __init__(self, review, store, blender, *, readonly=False):
        super().__init__(review, store, blender, readonly=readonly)
        self.spec = read_json(self.directory/'source.json')
        self.identity = self.spec['id']
        require(self.spec['version'] == 1 and self.identity in self.rows
                and type(self.spec['test']) is bool and re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9 ·（）-]{1,40}',
                self.spec['label']) and self.spec['label'].strip(), '请核对所选单件、展示名和测试标记')
        self.packages = self.directory/'packages'
        self.history()

    def history(self):
        head, events, stack, draft = super().history()
        require(digest(read_json(self.directory/'source.json')) == digest(self.spec)
                and digest(read_json(self.directory/'binding.json')) == self.base
                and len(events) >= 2 and events[1]['digest'] == self.spec['head']
                and events[1]['command']['action'] == 'apply' and stack, '请使用明确绑定的独立单次试摆副本')
        active, operations = [], set()
        for i, e in enumerate(events):
            command = e['command']
            action = command['action']
            require(command['operation'] not in operations, '操作号重复')
            operations.add(command['operation'])
            if action == 'draft':
                require(command['id'] == self.identity and (i != 0 or 'feedback' not in e), '草稿来源不符')
                if i:
                    require(active and events[i-1]['command']['action'] != 'draft', '请核对原试摆与草稿')
                    feedback = validate_feedback(e.get('feedback'), self.manifest(events, active[-1]))
                    require(command['operation'] == feedback['operation'] and
                            command['values'] == dict(active[-1]['values'], tint=feedback['proposed']),
                            '草稿超出所选反馈范围')
            elif action == 'apply':
                prev, result = events[i-1]['command'], e['result']
                require(i > 0 and prev['action'] == 'draft' and result['id'] == self.identity
                        and result['values'] == prev['values'] and re.fullmatch('i[a-f0-9]{16}', result['revision']),
                        '应用与所选单件不一致')
                active.append(result)
            elif action == 'undo':
                require(len(active) > 1, '不能撤销起始试摆')
                active.pop()
            else:
                require(action == 'discard' and i and events[i-1]['command']['action'] == 'draft',
                        '未知的版本操作')
        return head, events, stack, draft

    def manifest(self, events, item):
        index, = [i for i, e in enumerate(events) if e.get('result') == item]
        feedback = events[index-1].get('feedback')
        public = dict(version=1, label=self.spec['label'], test=self.spec['test'],
                      object=digest([self.base, self.identity]), revision=item['revision'],
                      tint=item['values']['tint'], previous=None, view=None)
        if feedback:
            public.update(previous=dict(revision=feedback['revision'], tint=feedback['tint']), view=feedback['view'])
        public['delivery'] = digest([events[index]['digest'], self.spec, public])
        return public

    def folder_for(self, item):
        require(not self.packages.is_symlink() and self.packages.resolve() == self.packages, '交付目录异常')
        folder = self.packages/('preview-'+item['revision'])
        require(folder.resolve() == folder and not folder.is_symlink(), '交付路径异常')
        return folder

    def snapshot_state(self):
        head, events, stack, draft = self.history()
        rows = []
        for event in reversed(events):
            item = event.get('result')
            if item:
                path = self.folder_for(item)
                rows.append(dict(**self.manifest(events, item), folder=path.name, exists=path.is_dir(),
                                 current=item == stack[-1]))
        return dict(head=head, id=self.identity, versions=rows, draft=events[-1].get('feedback') if draft else None,
                    busy=self.busy(), undo=len(stack) > 1,
                    pending=self.review.pending, failed=bool(self.review.failed))

    def verify_item(self, events, item):
        require(self.review.wait_ready(180), '请先在整屋核对来源并恢复缺件')
        self.verify([item], inputs=False, cached=True)
        path = local(self.folder, item['revision'])
        proof_file = local(path, 'reopen.json')
        proof = read_json(proof_file)
        expected = self.spec['proof'] if item == events[1]['result'] else item['proof']
        require(file_hash(proof_file) == expected and proof['operation'] == item['revision']
                and proof == read_json(local(path, 'apply.json')), '原生重开凭据变化')
        row = self.rows[self.identity]
        check_pose(row, item, proof['measured'], read_json(local(path, 'assembly.json')))
        return row, path

    def materialize(self, events, item):
        row, path = self.verify_item(events, item)
        raw = self.media(row['sha'])
        require(exchange(raw, item['tint'], row, item['revision'], item['placement']) ==
                local(path, 'scene.glb').read_bytes(), '实际交换件的几何、贴图或放置依据变化')
        manifest = self.manifest(events, item)
        model = display_glb(raw, manifest['tint'])
        manifest['model'] = sha(model)
        return manifest, model

    def checked(self, events, item, create=False):
        manifest, model = self.materialize(events, item)
        folder = self.folder_for(item)
        files = members(manifest, model)
        expected = {key: sha(v) for key, v in files.items()}
        if create and not folder.exists():
            with staged(folder) as stage:
                for name, data in files.items():
                    dest = stage/name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                portable_preview.verify(stage, expected)
                require(self.history()[0] == events[-1]['digest'] and self.review.wait_ready(),
                        '制作期间版本或来源变化')
        if create or folder.exists():
            portable_preview.verify(folder, expected)
        return manifest, model

    def get(self, route, send):
        try:
            if route == 'preview':
                return send(200, encoded(self.snapshot_state()), 'application/json')
            match = re.fullmatch(r'preview/(i[0-9a-f]{16})/model.glb', route)
            if not match:
                return send(404)
            _, events, stack, _ = self.history()
            item = next((e['result'] for e in events if e.get('result') and e['result']['revision'] == match[1]), None)
            if item is None or (item != stack[-1] and not self.folder_for(item).exists()):
                return send(404)
            _, model = self.checked(events, item)
            return send(200, model, 'model/gltf-binary')
        except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
            return send(409)

    def preflight(self, events, stack, envelope):
        current = stack[-1]
        require(self.folder_for(current).is_dir(), '请先生成或恢复当前版独立包')
        manifest, _ = self.checked(events, current)
        require(isinstance(envelope, str), '请选择预览导出的 JSON 文件')
        feedback = decode_feedback(parse(envelope), manifest)
        require(all(e['command']['operation'] != feedback['operation'] for e in events), '这条反馈已经处理过')
        values = dict(current['values'], tint=feedback['proposed'])
        self.check_draft(self.identity, values, {self.identity: current})
        return feedback, values

    def apply(self, stack, draft):
        _, events, _, _ = self.history()
        current = stack[-1]
        require(self.folder_for(current).is_dir() and events[-1]['command'] == draft, '请核对原包与草稿')
        self.checked(events, current)
        result = super().apply(stack, draft)
        result['proof'] = file_hash(local(self.folder, result['revision']+'/reopen.json'))
        self.history()
        return result

    def save(self, command):
        require(isinstance(command, dict), '请提交一条预览操作')
        action = command.get('action')
        keys = {'action','head'}
        if action in ('draft', 'check'):
            keys.add('feedback')
        elif action in ('apply', 'undo', 'discard'):
            keys.add('operation')
        require(command.keys() == keys and action in ('build','check','draft','apply','discard','undo'),
                '预览操作无效')
        head, events, stack, draft = self.history()
        require(command['head'] == head, '版本已变化，请重开核对最新记录')
        if action == 'build':
            with writer_lock(self.folder, recover=True):
                require(not draft and self.history()[0] == head, '请先处理草稿并核对当前版')
                self.checked(events, stack[-1], create=True)
        else:
            if action in ('check', 'draft'):
                require(not draft, '请先处理已保存的反馈')
                feedback, values = self.preflight(events, stack, command['feedback'])
                if action == 'check':
                    return dict(feedback=feedback, id=self.identity)
                super().save(dict(action='draft', operation=feedback['operation'], id=self.identity,
                                  values=values, head=head), feedback=feedback)
            else:
                require(action != 'undo' or len(stack) > 1, '不能回退起始试摆')
                super().save(command)
        return self.snapshot_state()

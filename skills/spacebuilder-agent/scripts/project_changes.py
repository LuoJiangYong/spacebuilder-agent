"""Versioned draft, verified out-of-place publication and undo for whole-project views."""
import os
from pathlib import Path
import re
import subprocess

from project_review import require
from route_plan import publish
from scene_edit import process_alive, writer_lock
from workbench import digest, encoded, file_hash, local, read_json


def run_native(blender, folder, request, worker):
    env = os.environ.copy()
    scratch = folder/'tmp'
    scratch.mkdir()
    env.update(TEMP=str(scratch), TMP=str(scratch), BLENDER_USER_RESOURCES=str(scratch))
    script = Path(__file__).with_name(worker)
    for phase in ('apply', 'reopen'):
        params = folder/(phase+'-request.json')
        publish(params, encoded(dict(request, phase=phase)))
        command = [str(blender), '--background', '--factory-startup', '--disable-autoexec',
                   '--disable-depsgraph-on-file-load', '--threads', '2', '--python-exit-code', '20',
                   '--python', str(script), '--', str(params)]
        with (folder/(phase+'.log')).open('xb') as log:
            try:
                proc = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=900)
            except subprocess.TimeoutExpired as error:
                raise ValueError('后台处理超时，保留上版和草稿') from error
        require(proc.returncode == 0, '后台保存或重开失败，请检查本次 '+phase+'.log')
    result = read_json(folder/'reopen.json')
    require(result == read_json(folder/'apply.json') and result['operation'] == request['revision'],
            '重开后几何、材质、接触或保护区有变化')
    return result['measured']


def read_history(folder, base, until=None):
    head, events, stack, draft = base, [], [], None
    for path in sorted(folder.glob('event-*.json')):
        event = read_json(path)
        command = event['command']
        require(path.name == f'event-{len(events)+1:07d}.json' and command['head'] == head and
                digest({k: v for k, v in event.items() if k != 'digest'}) == event['digest'],
                '版本记录损坏，已停止写入')
        head = event['digest']
        events.append(event)
        draft = command if command['action'] == 'draft' else None
        if command['action'] == 'apply':
            stack.append(event['result'])
        elif command['action'] == 'undo':
            require(stack, '历史版本链不完整')
            stack.pop()
        if until is not None and head == until:
            break
    require(until is None or events and head == until, '指定的版本记录不存在')
    return head, events, stack, draft


class VerifiedFiles:
    def matches(self, path, expected, cached):
        def stamp():
            stat = path.stat()
            return stat.st_size, stat.st_mtime_ns, stat.st_ino, expected
        try:
            before = stamp()
        except FileNotFoundError:
            if path.suffix != '.blend' or not hasattr(self, 'review'):
                raise
            from project_archive import replay
            matched = replay(self.review.root, path, expected, cache=self.verified if cached else None)
            require(not path.exists(), '核对归档期间原生文件已恢复，请重新读取')
            return matched
        if cached and self.verified.get(path) == before:
            return True
        if file_hash(path) != expected or stamp() != before:
            return False
        self.verified[path] = before
        return True


class ProjectChanges(VerifiedFiles):
    """A project store supplies check_draft, apply and the artifacts to verify."""

    def history(self):
        return read_history(self.folder, self.base)

    def busy(self):
        lock = self.folder/'writer.lock'
        try:
            owner = lock.read_text(encoding='utf-8')
        except FileNotFoundError:
            owner = None
        return owner is not None and (not owner.isdigit() or process_alive(int(owner)))

    def state(self):
        head, events, stack, draft = self.history()
        current = stack[-1] if stack else None
        if current:
            self.verify(stack, inputs=False, cached=True)
        return dict(head=head, ids=list(self.rows), draft=draft, current=current,
                    busy=self.busy(), base=self.original,
                    changes={item['id']: item for item in stack},
                    history=[dict(action=e['command']['action'], operation=e['command']['operation'],
                                  result=e.get('result')) for e in events if e['command']['action'] in ('apply','undo')])

    def verify(self, stack, inputs=True, cached=False):
        if inputs:
            require(digest(read_json(local(self.directory, 'binding.json'))) == self.base, '工程绑定已变化')
            for ref in self.inputs:
                require(file_hash(local(self.review.root, ref)) == self.review.snapshot['watch'][ref],
                        '依据或原件副本有变，请先核对版本')
        for item in {r['id']: r for r in stack}.values():
            for name, key in self.artifacts:
                require(self.matches(local(self.folder, item['revision']+'/'+name), item[key], cached), '已应用文件变化')
        if not stack:
            return self.model
        current = stack[-1]
        path = local(self.folder, current['revision']+'/scene.blend')
        require(self.matches(path, current['model'], cached), '当前工程已被修改，请保留现场并重新核对')
        return path

    def save(self, command, *, feedback=None):
        require(isinstance(command, dict), '需要单个调整请求')
        action = command.get('action')
        keys = {'operation', 'action', 'head'} | ({'id', 'values'} if action == 'draft' else set())
        require(command.keys() == keys and action in ('draft', 'discard', 'apply', 'undo')
                and isinstance(command['operation'], str) and re.fullmatch('[0-9a-f]{32}', command['operation']),
                '无效的调整请求')
        with writer_lock(self.folder, recover=True):
            head, events, stack, draft = self.history()
            for event in events:
                if event['command']['operation'] == command['operation']:
                    require(encoded(event['command']) == encoded(command)
                            and encoded(event.get('feedback')) == encoded(feedback), '操作号已用于其他调整')
                    break
            else:
                require(command['head'] == head, '版本已变化，请重开后核对')
                require(not self.review.pending and not self.review.failed, '来源核对中或发现变化，暂停写入')
                result = None
                if action == 'draft':
                    self.verify(stack, inputs=False, cached=True)
                    identity, values = command['id'], command['values']
                    require(identity in self.rows and (not draft or draft['id'] == identity),
                            '请先撤销原草稿，或选取允许调整的单件')
                    self.check_draft(identity, values, {r['id']: r for r in stack})
                elif action == 'undo':
                    require(stack and not draft, '请先撤销草稿或检查版本')
                    self.verify(stack)
                    self.verify(stack[:-1], inputs=False)
                else:
                    require(draft, '需要已保存的单件草稿')
                    if action == 'apply':
                        result = self.apply(stack, draft)
                event = dict(command=command, result=result)
                if feedback is not None:
                    require(action == 'draft', '反馈只能附在单件草稿')
                    event['feedback'] = feedback
                require(not self.review.failed and digest(read_json(local(self.directory, 'binding.json'))) == self.base,
                        '写入期间来源或绑定有变化')
                require(self.history()[0] == head, '写入期间版本已变化')
                publish(self.folder/f'event-{len(events)+1:07d}.json', encoded(dict(event, digest=digest(event))))
        return self.state()

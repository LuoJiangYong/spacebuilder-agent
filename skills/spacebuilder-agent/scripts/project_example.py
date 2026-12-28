"""A local single-scene derivative of a verified handoff, never a substitute for its history."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
import webbrowser

from project_review import Review, require, verify_media
from workbench import ASSETS, digest, encoded, file_hash, local, make_server, read_json

HERE = Path(__file__).resolve().parent
SCENE = 'project/scene.blend'
SHA = re.compile('[0-9a-f]{64}')


def existing(root, ref):
    root = root.resolve()
    path = local(root, ref)
    require(root/ref == path and path.is_file() and not path.is_symlink(), '文件缺失或路径异常 · '+ref)
    return path


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)


def gather(session, dest):
    """Export only the selected geometry, receiver media and historical observations."""
    result = session.inspect()
    require(result['state'] == 'current' and 'delivery' in result['facts'], '需先完成含图影的交接核对')
    facts = result['facts']
    snap = session.review.snapshot
    merge = session.merge.state()
    ticket = facts['merge']['selection']
    require(ticket == merge['selection'] and ticket['review'] == snap['snapshot_sha256']
            and not merge['busy'], '所选版本变化')
    current = merge['current']
    quality = session.quality.report()
    require(quality['head'] == facts['quality']['head'] and quality['state'] == 'current', '质量记录变化')
    versions = session.resume.settled()
    require(session.resume.complete(versions), '版本来源有变化')
    source = existing(session.root, '/'.join((session.links['merge'], ticket['binding'], ticket['revision'], 'scene.blend')))
    require(file_hash(source) == ticket['model'], '原生版本有变化')
    dest.mkdir(parents=True, exist_ok=False)
    media, watch, models = {}, {}, {}
    for key, ref in snap['media'].items():
        raw = existing(session.root, ref).read_bytes()
        ext = Path(ref).suffix.lower()
        require(sha(raw) == key == snap['watch'][ref], '展示附件发生变化')
        verify_media(raw, ext)
        name = 'media/'+key+ext
        write(dest/name, raw)
        media[key], watch[name] = name, key
    for item in current['objects']:
        key = item['sha']
        if key in models:
            continue
        raw = session.merge.media(key)
        require(sha(raw) == key, '变更实例交换件不符')
        verify_media(raw, '.glb')
        name = 'models/'+key+'.glb'
        write(dest/name, raw)
        models[key], watch[name] = name, key
    delivery = local(session.root, session.links['show'])
    member_hashes = {}
    for path in delivery.iterdir():
        raw = existing(delivery, path.name).read_bytes()
        member_hashes[path.name] = sha(raw)
        if path.suffix.lower() not in ('.html','.js','.css','.json','.png','.mp4'):
            continue
        name = 'show/'+path.name
        write(dest/name, raw)
        watch[name] = member_hashes[path.name]
    require(digest(member_hashes) == facts['delivery']['show'], '图影接收文件发生变化')
    view = dict(selection=ticket, adoption=merge['adoption'], objects=current['objects'],
                measured=current['measured'], choices=merge['choices'], manual=merge['manual'],
                cases=[{k: row.get(k) for k in ('a','b','id','revision','values')} for row in versions['cases']],
                quality=dict(quality, readonly=True), delivery=facts['delivery'], models=models)
    record = dict(version=1, watch=watch, media=media, data=snap['data'], example=view)
    write(dest/'source.json', encoded(record))
    return source, record


def sha(data):
    return hashlib.sha256(data).hexdigest()


def environment(folder):
    env = os.environ.copy()
    env.update(TEMP=str(folder), TMP=str(folder), BLENDER_USER_RESOURCES=str(folder),
               PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
    for key in ('BLENDER_USER_SCRIPTS','BLENDER_USER_CONFIG','BLENDER_USER_DATAFILES','PYTHONPATH'):
        env.pop(key, None)
    return env


def native(blender, origin, scene, output=None):
    with tempfile.TemporaryDirectory(prefix='sb-native-') as tmp:
        cmd = [str(blender), '-b', '--factory-startup', '--disable-autoexec', '--offline-mode',
               '--disable-depsgraph-on-file-load', '--threads', '2', '--python-exit-code', '20',
               '--python', str(HERE/'blender_example.py'), '--', 'derive' if output else 'inspect',
               str(scene), str(output or '-'), origin]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900,
                              env=environment(tmp))
        lines = proc.stdout.decode('utf8', 'replace').splitlines()
        require(proc.returncode == 0, '原生检查失败 · '+' '.join(lines[-8:])[:550])
        state, = [json.loads(line.split(' ', 1)[1]) for line in lines if line.startswith('EXAMPLE_STATE ')]
        return state


def seal(folder, record, before, after):
    require(before == after, '重开副本的网格、材质、贴图、相机或控制记录不一致')
    require(read_json(folder/'source.json') == record, '打包期间记录有变化')
    for ref, key in bindings(record).items():
        require(file_hash(existing(folder, ref)) == key, '打包期间附件有变化 · '+ref)
    write(folder/'project/controls.json', encoded(after))
    manifest = dict(version=1, origin=record['example']['selection']['model'],
                    panel=file_hash(HERE/'control_panel.py'), lock=file_hash(ASSETS/'blender-lock.json'),
                    files={k:file_hash(existing(folder,k)) for k in (SCENE,'project/controls.json','source.json')})
    write(folder/'manifest.json', encoded(manifest))
    return file_hash(folder/'manifest.json')


def build(root, entry, folder, blender):
    from project_handoff import Handoff
    require(not folder.exists() and not folder.is_symlink(), '输出目录已存在')
    folder = folder.resolve()
    source, record = gather(Handoff.open(root, entry), folder)
    target = folder/SCENE
    target.parent.mkdir()
    origin = record['example']['selection']['model']
    require(shutil.disk_usage(folder).free > source.stat().st_size*1.3, '可用空间不足')
    before = native(blender, origin, source, target)
    after = native(blender, origin, target)
    require(file_hash(source) == origin, '原件已变，保留现场')
    return seal(folder, record, before, after)


DRAFT = re.compile(r'[0-9a-f]{12}')
SHOW = re.compile(r'show/(index\.html|manifest\.json|common\.js|style\.css|stills\.js|view-\d+\.png|walkthrough\.mp4)')


def checked(root, ref, key):
    raw = existing(root, ref).read_bytes()
    require(sha(raw) == key, '文件核验失败 · '+ref)
    return json.loads(raw)


def bindings(record):
    watch = {}
    for key, ref in record['media'].items():
        require(SHA.fullmatch(key) and re.fullmatch('media/'+key+r'\.(png|jpg|jpeg|glb)', ref), '展示附件路径异常')
        watch[ref] = key
    view = record['example']
    for key, ref in view['models'].items():
        require(SHA.fullmatch(key) and ref == 'models/'+key+'.glb', '独立模型路径异常')
        watch[ref] = key
    require({item['sha'] for item in view['objects']} == set(view['models']), '实例模型不齐')
    for ref, key in record['watch'].items():
        if SHOW.fullmatch(ref) and SHA.fullmatch(key):
            watch[ref] = key
    require(watch == record['watch'] and 'show/index.html' in watch and 'show/walkthrough.mp4' in watch,
            '附件清单不符')
    return watch


def differences(before, after):
    require({k:v for k,v in before.items() if k!='controls'} ==
            {k:v for k,v in after.items() if k!='controls'}, '原生结构或保护项已变化，请保留独立工程另查')
    a, b = before['controls'], after['controls']
    require(a.keys() == b.keys() and all(row.keys() == b[k].keys() for k,row in a.items()), '参数集合变化')
    return [dict(target=k, field=f, before=v, after=b[k][f]) for k,row in a.items()
            for f,v in row.items() if v != b[k][f]]


class Example:
    def __init__(self, root, pin):
        self.root, self.pin = root.resolve(), pin
        self.manifest = manifest = checked(self.root, 'manifest.json', pin)
        files = manifest['files']
        require(manifest['version'] == 1 and set(files) == {SCENE,'source.json','project/controls.json'}
                and manifest['panel'] == file_hash(HERE/'control_panel.py')
                and manifest['lock'] == file_hash(ASSETS/'blender-lock.json'), '示例或面板版本不匹配')
        self.baseline = checked(self.root, 'project/controls.json', files['project/controls.json'])
        record = checked(self.root, 'source.json', files['source.json'])
        self.view = record['example']
        require(record['version'] == 1 and manifest['origin'] == self.view['selection']['model']
                and SHA.fullmatch(manifest['origin']), '示例来源不匹配')
        self.watch = bindings(record)
        self.watch.update(files)
        self.watch['manifest.json'] = pin
        for ref in self.watch:
            require(self.root/ref == local(self.root, ref), '无法使用重定向路径')
        summary = {k:v for k,v in self.view.items() if k!='quality'}
        snapshot = dict(watch=self.watch, media=record['media'], snapshot_sha256=pin,
                        data=dict(record['data'], example=summary))
        self.review = Review(snapshot, self.root)

    def ready(self):
        self.review.scan(True)
        require(self.review.wait_ready(300), '原生工程或附件异常，保留现场并核查来源')
        require(all(existing(self.root,k) for k in self.watch), '附件丢失')

    def folder(self, name):
        require(DRAFT.fullmatch(name), '无效工作编号')
        dest = self.root/'edits'/name
        require(dest == local(self.root, 'edits/'+name) and not dest.is_symlink(), '工作路径异常')
        return dest

    def scene(self, name):
        folder = self.folder(name)
        draft = read_json(existing(folder,'draft.json'))
        require(draft['base'] == self.pin and draft['name'] == name and SHA.fullmatch(draft['parent']),
                '副本不属于此示例')
        previous = draft['previous']
        if previous is None:
            require(draft['parent'] == self.manifest['files'][SCENE], '副本底版不符')
        else:
            prior = self.folder(previous)
            parent = read_json(existing(prior, 'receipt.json'))
            require(previous != name and parent['draft']['base'] == self.pin and parent['draft']['name'] == previous
                    and digest(parent) == existing(prior,'receipt.sha256').read_text('ascii')
                    and draft['parent'] == parent['sha'], '副本前版记录不符')
        path = existing(folder, 'scene.blend')
        require(path.stat().st_nlink == 1, '不允许使用原生文件链接')
        return path, draft

    def branch(self, previous=None):
        self.ready()
        source, key = existing(self.root, SCENE), self.manifest['files'][SCENE]
        if previous:
            source, _ = self.scene(previous)
            key = self.receipt(previous)['sha']
        name = uuid.uuid4().hex[:12]
        dest = self.folder(name)
        require(shutil.disk_usage(self.root).free > source.stat().st_size*2.5, '请留出编辑和保存空间')
        dest.mkdir(parents=True)
        path = dest/'scene.blend'
        with source.open('rb') as src, path.open('xb') as out:
            shutil.copyfileobj(src, out)
        require(file_hash(path) == key, '另存期间来源变化')
        write(dest/'draft.json', encoded(dict(name=name, base=self.pin, parent=key, previous=previous)))
        return name

    def receipt(self, name):
        path, draft = self.scene(name)
        data = read_json(existing(path.parent,'receipt.json'))
        require(data['draft'] == draft and data['sha'] == file_hash(path)
                and digest(data) == existing(path.parent,'receipt.sha256').read_text('ascii'), '记录或工程已变化')
        return data

    def record(self, name, blender):
        self.ready()
        path, draft = self.scene(name)
        require(not (path.parent/'receipt.json').exists() and not (path.parent/'receipt.sha256').exists(),
                '该工作副本已有记录，请从已核对版本另开')
        key = file_hash(path)
        result = native(blender, self.manifest['origin'], path)
        changes = differences(self.baseline, result)
        require(file_hash(path) == key and self.scene(name) == (path, draft), '重开检查期间内容变化')
        data = dict(draft=draft, sha=key, changes=changes)
        write(path.parent/'receipt.json', encoded(data))
        write(path.parent/'receipt.sha256', digest(data).encode('ascii'))
        return data

    def edits(self):
        folder = self.root/'edits'
        if not folder.exists():
            return []
        require(folder == local(self.root,'edits'), '工作目录异常')
        results = []
        for entry in sorted(folder.iterdir()):
            if not DRAFT.fullmatch(entry.name):
                continue
            try:
                path, _ = self.scene(entry.name)
                if not (path.parent/'receipt.json').exists():
                    results.append(dict(name=entry.name, state='draft'))
                else:
                    results.append(dict(name=entry.name, state='checked', **self.receipt(entry.name)))
            except (ValueError, TypeError, OSError, KeyError):
                results.append(dict(name=entry.name, state='changed'))
        return results

    def get(self, route, handler):
        send = handler.respond
        try:
            if route == 'example.js':
                return send(200, (ASSETS/'workbench/example.js').read_bytes(), 'text/javascript; charset=utf-8')
            if route == 'example-edits':
                return send(200, encoded(self.edits()), 'application/json')
            if route == 'quality':
                with self.review.lock:
                    state = 'history' if self.review.failed else 'checking' if self.review.pending else 'current'
                return send(200, encoded(dict(self.view['quality'], readonly=True, state=state)), 'application/json')
            if route.startswith(('show/','models/')):
                from preview_delivery import serve_member
                ref = 'show/index.html' if route == 'show/' else route
                if ref not in self.watch:
                    return send(404)
                existing(self.root, ref)
                return serve_member(handler, self.root, dict(files=self.watch), ref)
            if route in ('comparison','opening','furniture','preview','library/choices','stills','walkthrough'):
                return send(200, encoded(None), 'application/json')
            return self.review.get(route, send)
        except (ValueError, OSError, TypeError, KeyError):
            return send(409)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('build')
    create.add_argument('entry', type=Path)
    create.add_argument('--output', type=Path, required=True)
    for action in ['build','serve','check','branch','edit','record','list']:
        cmd = create if action == 'build' else commands.add_parser(action)
        cmd.add_argument('--root', type=Path, required=True)
        if action != 'build':
            cmd.add_argument('--pin', required=True)
        if action in ('edit','record','build'):
            cmd.add_argument('--blender', type=Path, required=True)
        if action in ('branch','edit'):
            cmd.add_argument('--from-edit')
        if action == 'serve':
            cmd.add_argument('--quiet', action='store_true')
        if action == 'record':
            cmd.add_argument('name')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    action = args.command
    try:
        if action == 'build':
            print(build(root, args.entry.resolve(), args.output, args.blender.resolve()))
            return
        sample = Example(root, args.pin)
        if action == 'serve':
            with make_server(root, root, example=sample) as server:
                print(server.workbench_url, flush=True)
                if not args.quiet:
                    webbrowser.open(server.workbench_url)
                server.serve_forever()
        elif action == 'record':
            print(encoded(sample.record(args.name, args.blender.resolve())).decode())
        elif action == 'list':
            print(encoded(sample.edits()).decode())
        elif action == 'check':
            sample.ready()
            print('来源一致', len(sample.watch), sample.pin)
        else:
            name = sample.branch(args.from_edit)
            print(name, flush=True)
            if action == 'edit':
                path, _ = sample.scene(name)
                with tempfile.TemporaryDirectory(prefix='sb-edit-') as tmp:
                    subprocess.run([str(args.blender.resolve()), '--factory-startup','--disable-autoexec',
                                    '--offline-mode', str(path), '--python-exit-code','20',
                                    '--python', str(HERE/'blender_example.py')], env=environment(tmp), check=True)
    except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError) as exc:
        raise SystemExit('本地示例检查中止 · '+str(exc)) from exc
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()

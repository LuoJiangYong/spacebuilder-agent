"""Read archived project stills by image digest. Never expose a native folder."""
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from threading import Lock

import portable_preview
from preview_delivery import staged
from preview_object import packed_png, sha, with_launcher
from production_run import sealed
from project_preview import ObjectPreview
from project_review import load_review, require
from project_stills import active, bind
from project_visual import approved, review_state, visual
from render_stills import Stills
from workbench import ASSETS, digest, encoded, local

UI = {'index.html': 'stills.html', 'common.js': 'common.js', 'style.css': 'style.css', 'stills.js': 'stills.js'}


def image_bytes(run, record):
    path = local(run.folder, record['ref'])
    require(path.suffix == '.png' and path.stat().st_size <= 48*1024**2, '图像路径或大小异常')
    raw = path.read_bytes()
    require(sha(raw) == record['sha256'] and packed_png(raw) == raw, '静帧文件变化')
    return raw


def release(run, data, choices=None):
    """Only release independently reproduced finals, under neutral file names."""
    require(run.project and data['settings'], '尚无已核对的原生静帧')
    binding = run.definition['binding']
    final, repeat = run.receipt('final'), run.receipt('repeat')
    require(final and repeat and final['selected'] == repeat['selected'], '先完成正式出图和独立复渲')
    run.check_repeat(repeat)
    chosen = final['selected'] if choices is None else choices
    require(chosen and len(set(chosen)) == len(chosen) and set(chosen) <= set(final['selected']),
            '请选择不重复的已复渲正式机位')
    identity = [run.definition['run_sha256'], final['receipt_sha256'], repeat['receipt_sha256'], sorted(chosen)]
    if visual(run):
        identity.append(approved(run, chosen))
    token = digest(identity)
    views, files = [], {}
    for view in data['views']:
        if view['id'] not in chosen:
            continue
        require(view['status'] == 'reproduced' and re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9 ·（）—-]{1,60}',
                view['label']), '请使用不含路径的展示名称，并先完成复渲')
        key = 'view-'+str(len(views)+1).zfill(2)
        image = view['files']['final']
        if visual(run):
            require(image == final['views'][view['id']]['image'] and view['label'] == run.known[view['id']]['label']
                    and view['lens_mm'] == run.known[view['id']]['lens_mm'], '交付图或机位与审稿记录不符')
        name = key+'.png'
        files[name] = image_bytes(run, image)
        detail = {k: image[k] for k in ('width', 'height', 'samples', 'sha256')}
        views.append(dict(id=key, label=view['label'], lens_mm=view['lens_mm'], status='reproduced',
                          files=dict(final=dict(ref=name, **detail))))
    require(views and len(views) == len(chosen), '已选机位不完整')
    from project_capture import LABELS
    kind = binding.get('selection', {}).get('kind')
    document = dict(kind='stills', presentation='receiver', label='空间静帧', version=token[:16],
                    test=binding['test'], adoption='pending', views=views,
                    origin=LABELS[kind] if kind else '单件预览版')
    return document, files


def pair_movie(run, walk, choices):
    doc = walk.definition
    require(walk.project and Path(doc['stills']) == run.folder
            and doc['anchor']['run'] == run.definition['run_sha256']
            and doc['binding'] == run.definition['binding'] and doc['source'] == run.definition['source'],
            '短片与图库必须属于同一原生版本和拍摄任务')
    selected = [k for k in run.known if k in choices]
    require(doc['anchor']['view'] in selected, '图影组合必须包含短片的对应正式图')
    if 'tour' in doc['anchor']:
        require(set(doc['anchor']['tour']['views']) <= set(selected), '图影组合须含全部导览机位成图')
    return selected.index(doc['anchor']['view'])


def attach_movie(run, document, files, folder, choices, executable):
    from render_walkthrough import Walkthrough
    walk = Walkthrough(folder)
    index = pair_movie(run, walk, choices)
    walk.stills = run
    walk.active(executable)
    include_clip(run, document, files, walk, choices, index)
    return walk


def include_clip(run, document, files, walk, choices, index):
    """Build the receiver mapping after either production or read-only lineage checks."""
    from project_walkthrough import movie
    proof, assets = movie(walk, receiver=True)
    member = assets['walkthrough.mp4']
    path = local(walk.folder, member['ref'])
    require(0 < path.stat().st_size == member['bytes'] <= 256*1024**2, '短片大小异常')
    raw = path.read_bytes()
    require(sha(raw) == member['sha256'], '短片字节变化')
    files['walkthrough.mp4'] = raw
    media = {k:member[k] for k in ('sha256','fps','frames','duration_s','width','height','full_decode')}
    media.update(ref='walkthrough.mp4', view=document['views'][index]['id'], rechecked=proof['rechecked_frames'])
    if 'chapters' in proof:
        keys = [k for k in run.known if k in choices]
        ids = [document['views'][keys.index(k)]['id'] for k in walk.definition['anchor']['tour']['views']]
        media['chapters'] = [proof['chapters'][0]] + [
            dict(chapter, view=key) for chapter,key in zip(proof['chapters'][1:],ids)]
    document.update(label='空间图集与漫游', clip=media, version=digest([document['version'], proof['version'], media])[:16])


def finish_files(document, files, video):
    files['manifest.json'] = encoded(document)
    for name, asset in UI.items():
        files[name] = (ASSETS/'delivery'/asset).read_bytes()
    with_launcher(files, images=not video, movie=video)


def package(run, output, *, choices=None, walkthrough=None):
    executable = Path(run.definition['paths']['blender'])
    active(run, executable)
    document, files = release(run, run.public(), choices)
    still_version = document['version']
    if run.definition['still_run_version'] == 'project-1' and hasattr(run, 'preview'):
        _, events, stack, _ = run.preview.history()
        manifest = run.preview.manifest(events, stack[-1])
        require(manifest['delivery'] == run.definition['binding']['delivery'], '单件来源有变化')
        document['origin'] = '反馈试色' if manifest['previous'] else '家具试摆'
    walk = None
    if walkthrough is not None:
        walk = attach_movie(run, document, files, walkthrough,
                            choices if choices is not None else run.receipt('final')['selected'], executable)
    finish_files(document, files, walk is not None)
    with staged(output) as folder:
        for name, content in files.items():
            (folder/name).write_bytes(content)
        expected = {k: sha(v) for k, v in files.items()}
        if walk:
            import portable_movie
            portable_movie.inventory(folder, expected)
            for name in expected:
                portable_movie.checked(folder.resolve(), expected, name)
            walk.active(executable)
        else:
            portable_preview.verify(folder.resolve(), expected)
            active(run, executable)
        if visual(run):
            latest, _ = release(run, run.public(), choices)
            require(latest['version'] == still_version, '打包期间制作审稿变化，请重新核对')
    return document


def catalogue(run, data):
    doc = run.public(index_only=True)
    require(doc['settings'], '请先完成构图诊断')
    resources = {}
    rows = {r['id']: r for r in data['rows']}
    for view in doc['views']:
        for role, record in view['files'].items():
            ref = view['id']+'-'+role+'.png'
            resources[ref] = dict(record)
            record['ref'] = ref
        frame = view['framing']
        frame['excluded_count'] = len(frame.pop('excluded'))
        visibility = frame['visibility']
        view['visible'] = [dict(id=k, label=rows[k]['label'], pixels=value,
                              support=data['calibration']['contacts'][k]['state'])
                           for k, value in visibility['hits'].items()]
    doc.update(presentation='project', version=doc['source']['version'], adoption='pending',
               test=run.definition['binding']['test'])
    if run.definition['still_run_version'] == 'project-2':
        from project_capture import LABELS
        choice = run.definition['binding']['selection']
        doc.update(origin=LABELS[choice['kind']], selected=choice)
        if visual(run):
            for key, material in doc['settings']['materials'].items():
                src = rows[material['source']]
                material['label'] = src['label']
                instances = [i for i, r in rows.items() if r.get('room') == rows[key].get('room')
                             and r['label'] == rows[key]['label']]
                suffix = f' {instances.index(key)+1:02d}' if len(instances) > 1 else ''
                material['slot'] = rows[key]['label']+suffix
                material['display'] = (material['slot'] if key == material['source']
                                       else src['label']+'（原位 '+material['slot']+'）')
            if run.receipt('repeat', index_only=True):
                state = review_state(run, index_only=True)
                doc['review'] = state
                for view in doc['views']:
                    if view['id'] in state['proof']['images']:
                        view['decision'] = state['notes'].get(view['id'], {}).get('decision', 'pending')
    return doc, resources


def relocated(root, original, recorded):
    """Interpret the sealed absolute name lexically. Never probe the old machine."""
    require(isinstance(original, str) and isinstance(recorded, str), '缺少原工程定位')
    kind = PureWindowsPath if PureWindowsPath(original).drive else PurePosixPath
    base, item = kind(original), kind(recorded)
    require(base.is_absolute() and item.is_absolute() and '..' not in base.parts + item.parts
            and item.is_relative_to(base), '原任务引用越出共同根目录')
    return local(root, item.relative_to(base).as_posix())


def reading_paths(paths, root):
    # Production still uses the exact sealed paths and runtime. A reader never executes them.
    lookup = {k: relocated(root, paths['root'], paths[k]) for k in ('store','snapshot','merge','index')
              if paths.get(k) is not None}
    return dict(lookup, root=root, blender=None, index=lookup.get('index'))


class Gallery:
    def __init__(self, folder, review, snapshot, store, blender, *, portable=False):
        self.run = Stills(folder)
        self.review = review
        self.store, self.blender = store, blender
        self.lock = Lock()
        self.preview = None
        doc = self.run.definition
        self.portable = portable
        self.paths = paths = reading_paths(doc['paths'], review.root) if portable else doc['paths']
        require(self.run.project and doc['binding']['review'] == review.snapshot['snapshot_sha256']
                and review.root == Path(paths['root']) and Path(snapshot).resolve() == Path(paths['snapshot'])
                and (store is None if doc['still_run_version'] == 'project-2' else
                     store is not None and Path(store).resolve() == Path(paths['store'])),
                '静帧与所选整屋来源不符')
        self.manifest, self.images = catalogue(self.run, review.snapshot['data'])

    def state(self):
        with self.lock:
            doc = self.run.definition
            if self.review.pending:
                if not self.portable:
                    return 'checking'
                # The workbench polls file stamps during long read-only checks.
                self.review.wait_ready(600)
                if self.review.pending:
                    return 'checking'
            if self.portable and self.review.failed:
                return 'history'
            try:
                require(sealed(self.run.folder/'render-run.json', 'run_sha256') == doc, '拍摄来源记录变化')
                if doc['still_run_version'] == 'project-2':
                    from project_capture import active_selection
                    active_selection(self.run, None, review=self.review, reading=self.paths)
                    if 'review' in self.manifest:
                        require(review_state(self.run) == self.manifest['review'], '制作审稿变化，请重开')
                    return 'current'
                if self.preview is None:
                    self.preview = ObjectPreview(self.review, self.store, self.blender, readonly=True)
                current = load_review(Path(self.paths['snapshot']))
                require(current['snapshot_sha256'] == doc['binding']['review'], '整屋记录变化')
                binding, source, _, _ = bind(self.preview, doc['source']['revision'], self.run.plan, cached=True)
                if binding == doc['binding'] and source == doc['source']:
                    return 'current'
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                self.preview = None
            return 'history'

    def get(self, name, send):
        if name in ('', *UI):
            path = ASSETS/'delivery'/UI[name or 'index.html']
            return send(200, path.read_bytes(), portable_preview.MIME[path.suffix])
        if name == 'manifest.json':
            return send(200, encoded(self.manifest), 'application/json')
        if name == 'state':
            return send(200, encoded(self.state()), 'application/json')
        if name not in self.images:
            return send(404)
        try:
            raw = image_bytes(self.run, self.images[name])
        except (ValueError, OSError):
            return send(409)
        return send(200, raw, 'image/png')

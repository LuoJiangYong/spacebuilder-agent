"""Read archived project stills by image digest. Never expose a native folder."""
from pathlib import Path
import re
from threading import Lock

import portable_preview
from preview_delivery import staged
from preview_object import packed_png, sha, with_launcher
from production_run import sealed
from project_preview import ObjectPreview
from project_review import load_review, require
from project_stills import active, bind
from render_stills import Stills
from workbench import ASSETS, digest, encoded, local

UI = {'index.html': 'stills.html', 'common.js': 'common.js', 'style.css': 'style.css', 'stills.js': 'stills.js'}


def image_bytes(run, record):
    path = local(run.folder, record['ref'])
    require(path.suffix == '.png' and path.stat().st_size <= 48*1024**2, '图像路径或大小异常')
    raw = path.read_bytes()
    require(sha(raw) == record['sha256'] and packed_png(raw) == raw, '静帧文件变化')
    return raw


def release(run, data):
    """Only release independently reproduced finals, under neutral file names."""
    require(run.project and data['settings'], '尚无已核对的原生静帧')
    binding = run.definition['binding']
    final, repeat = run.receipt('final'), run.receipt('repeat')
    require(final and repeat and final['selected'] == repeat['selected'], '先完成正式出图和独立复渲')
    run.check_repeat(repeat)
    token = digest([run.definition['run_sha256'], final['receipt_sha256'], repeat['receipt_sha256']])
    views, files = [], {}
    for view in data['views']:
        if view['id'] not in final['selected']:
            continue
        require(view['status'] == 'reproduced' and re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9 ·（）—-]{1,60}',
                view['label']), '请使用不含路径的展示名称，并先完成复渲')
        key = 'view-'+str(len(views)+1).zfill(2)
        image = view['files']['final']
        name = key+'.png'
        files[name] = image_bytes(run, image)
        detail = {k: image[k] for k in ('width', 'height', 'samples', 'sha256')}
        views.append(dict(id=key, label=view['label'], lens_mm=view['lens_mm'], status='reproduced',
                          files=dict(final=dict(ref=name, **detail))))
    require(views and len(views) == len(final['selected']), '已选机位不完整')
    document = dict(kind='stills', presentation='receiver', label='空间静帧', version=token[:16],
                    test=binding['test'], adoption='pending', views=views)
    return document, files


def package(run, output):
    executable = Path(run.definition['paths']['blender'])
    active(run, executable)
    document, files = release(run, run.public())
    files['manifest.json'] = encoded(document)
    for name, asset in UI.items():
        files[name] = (ASSETS/'delivery'/asset).read_bytes()
    with_launcher(files, images=True)
    with staged(output) as folder:
        for name, content in files.items():
            (folder/name).write_bytes(content)
        portable_preview.verify(folder.resolve(), {k: sha(v) for k, v in files.items()})
        active(run, executable)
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
    return doc, resources


class Gallery:
    def __init__(self, folder, review, snapshot, store, blender):
        self.run = Stills(folder)
        self.review = review
        self.store, self.blender = store, blender
        self.lock = Lock()
        self.preview = None
        doc = self.run.definition
        require(self.run.project and doc['binding']['review'] == review.snapshot['snapshot_sha256']
                and review.root == Path(doc['paths']['root']) and Path(snapshot).resolve() == Path(doc['paths']['snapshot'])
                and Path(store).resolve() == Path(doc['paths']['store']), '静帧与所选整屋来源不符')
        self.manifest, self.images = catalogue(self.run, review.snapshot['data'])

    def state(self):
        with self.lock:
            doc = self.run.definition
            if self.review.pending:
                return 'checking'
            try:
                require(sealed(self.run.folder/'render-run.json', 'run_sha256') == doc, '拍摄来源记录变化')
                if self.preview is None:
                    self.preview = ObjectPreview(self.review, self.store, self.blender, readonly=True)
                current = load_review(Path(doc['paths']['snapshot']))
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

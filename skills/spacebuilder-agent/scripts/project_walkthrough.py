"""Bind a whole-project camera move to the actual reproduced photograph."""
from pathlib import Path
import re

from portable_movie import MIME
from preview_delivery import serve_member, staged
from preview_object import packed_png, sha, with_launcher
from production_run import seal, sealed
from project_furniture import inside
from render_stills import Stills
from scene_edit import require
from walkthrough_path import pose
from workbench import ASSETS, digest, encoded, local, read_json


def anchor(stills, view, plan, *, snapshot=None):
    """Only a selected and twice-rendered scene view can identify this shot."""
    require(stills.project and view in stills.known, '请选择整屋静帧机位')
    sample, final, repeat = (stills.receipt(k) for k in ('sample', 'final', 'repeat'))
    require(sample and final and repeat and view in final['selected'] == repeat['selected']
            and sample['views'][view]['framing']['status'] == 'passed', '请先完成该机位的正式出图及复渲')
    stills.check_repeat(repeat)
    photo = stills.known[view]
    require(photo['room'] == plan['room'] and photo['subjects'] == plan['subjects'],
            '请沿用所选静帧房间和主体')
    for key in ('seed', 'lights', 'world_strength'):
        require(plan['recipe'][key] == stills.plan['recipe'][key], '光照或种子与所选静帧不符')
    result = dict(view=view, run=stills.definition['run_sha256'], frame=final['settings']['frame'],
                  receipts=[p['receipt_sha256'] for p in (sample, final, repeat)])
    if 'tour' in plan:
        from project_tour import bind_views, passage
        from project_review import load_review
        info = bind_views(stills, view, plan)
        data = load_review(Path(snapshot or stills.definition['paths']['snapshot']))['data']
        info['passage'] = passage(plan, data, plan['subjects']+info['subjects'])
        info['labels'] = [stills.known[k]['label'] for k in info['views']]
        result['tour'] = info
    return result


def check_floor(plan, layout):
    """A concave perimeter can be crossed between two valid camera positions."""
    floor = layout['floor']
    eyes = [p['eye'] for p in plan['stops']]
    for x, y, z in eyes:
        require(inside((x, y), floor) and .8 <= z <= 2.1 and z < layout['height'], '眼点超出楼板或眼高范围')
    def side(a, b, p):
        return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])
    for a, b in zip(eyes, eyes[1:]):
        for u, v in zip(floor, floor[1:]+floor[:1]):
            if any(max(a[i], b[i]) < min(u[i], v[i]) or min(a[i], b[i]) > max(u[i], v[i]) for i in (0, 1)):
                continue
            require(side(a,b,u)*side(a,b,v) > 0 or side(u,v,a)*side(u,v,b) > 0, '相机路径越过楼板边缘')
    return [
        [fn(p[0] for p in floor), fn(p[1] for p in floor), 0] for fn in (min, max)]


def initialise(args):
    from render_walkthrough import check_motion
    stills = Stills(args.stills)
    plan = read_json(args.spec)
    check_motion(plan)
    photo = anchor(stills, args.view, plan)
    stills.active(args.blender)
    bounds = check_floor(plan, stills.preview.data['layout'])
    lock = read_json(ASSETS/'blender-lock.json')
    doc = dict(walkthrough_run_version='project-1', stills=str(stills.folder), anchor=photo,
               binding=stills.definition['binding'], source=stills.definition['source'], plan=plan,
               bounds=bounds, blender={k: lock[k] for k in ('version', 'build')})
    args.run.mkdir(parents=True, exist_ok=False)
    return seal(args.run/'walkthrough-run.json', doc, 'run_sha256')


def active(run, blender):
    doc = run.definition
    require(sealed(run.folder/'walkthrough-run.json', 'run_sha256') == doc, '漫游任务记录变化')
    if not hasattr(run, 'stills'):
        run.stills = Stills(doc['stills'])
    stills = run.stills
    require(stills.definition['source'] == doc['source'] and stills.definition['binding'] == doc['binding']
            and anchor(stills, doc['anchor']['view'], run.plan) == doc['anchor'], '漫游与静帧来源不符')
    state, path = stills.active(blender)
    require(check_floor(run.plan, stills.preview.data['layout']) == doc['bounds'], '楼板依据变化')
    require(sealed(run.folder/'walkthrough-run.json', 'run_sha256') == doc, '核对期间漫游任务变化')
    state['config']['frame'] = doc['anchor']['frame']
    if 'tour' in run.plan:
        from project_tour import passage
        info = doc['anchor']['tour']
        require(passage(run.plan, stills.preview.data, run.plan['subjects']+info['subjects']) == info['passage'],
                '当前合版的开口或空间依据已变化')
        state['config']['tour'] = info
    return state, path


def check_capture(run, result, state, reference):
    require(result['source_capture'] == state['native'] and result['scene_frame'] == run.definition['anchor']['frame']
            and result['build'] == run.definition['blender']['build']
            and result['blender'] == run.definition['blender']['version'], '请核对原生来源和场景时刻')
    require(result['contacts'] == run.stills.receipt('final')['contacts'], '主体落地测点与静帧不一致')
    route = result['route']
    require(len(route['segments']) == len(run.plan['stops'])-1 and route['clearance_m'] == run.plan['clearance_m']
            and all(s['status'] == 'passed' and s['clearance_m'] >= route['clearance_m']
                    for s in route['segments']), '漫游有未通过的路线段')
    tour = run.definition['anchor'].get('tour')
    if tour:
        from project_tour import check_native
        check_native(run.plan, tour, result)
    if reference:
        require(result['excluded'] == reference['excluded'], '整段渲染范围有变化')
        for row in result['frames']:
            require(reference['projections'][str(row['pose']['frame'])] == row['framing'],
                    '主体构图与样张阶段的逐帧记录不符')
    else:
        require(len(result['projections']) == run.plan['frames'], '缺少逐帧主体投影')
        if not result['framing_audit']['cropped_frames']:
            for n in run.samples:
                mask = result['visibility'][str(n)]
                keys = tour['subjects'] if tour and n == run.samples[-1] else run.plan['subjects']
                visible = [mask['hits'].get(k, 0) >= .001*mask['pixels'] for k in keys]
                require(mask['pixels'] > 0 and (any(visible) if tour and n == 1 else all(visible)),
                        '样张中主体被遮挡或过小')


UI = {'index.html': 'walkthrough.html', 'style.css': 'style.css',
      'common.js': 'common.js', 'walkthrough.js': 'walkthrough.js'}


def movie(run, *, receiver=False):
    """Check lineage across the sample, segments, encode and independent recheck."""
    require(run.project, '需要整屋漫游任务')
    def read(stage):
        receipt = run.receipt(stage, index_only=not receiver)
        require(receipt, '请先完成漫游样张、正式渲染和独立复渲')
        return receipt
    sample, rendered, proof = (read(k) for k in ('sample', 'render', 'recheck'))
    native, spec = sample['native'], run.plan
    route = native['route']
    media = rendered['media']
    require(media == dict(proof['media'], ref=media['ref']) and media['full_decode'] == 'passed'
            and (media['frames'], media['fps']) == (spec['frames'], spec['fps'])
            and media['sha256'] == rendered['files'].get(media['ref']) and route['status'] == 'passed'
            and native['framing_audit']['checked'] == spec['frames'] and not native['framing_audit']['cropped_frames'],
            '漫游媒体、复核或净空证据不符')
    for name, numbers in run.chunks():
        chunk = read(name)
        rows = chunk['native']['frames']
        require(len(rows) == len(numbers) and all(row == rendered['frames'][i-1]
                and row['pose'] == pose(spec['stops'], i) and row['sha256'] == chunk['files'].get(row['ref'])
                for i, row in zip(numbers, rows)), '正式帧与封存段不符')
    repeats = proof['native']['frames']
    require(len(rendered['frames']) == media['frames'] and len(repeats) == len(native['frames']) == 3
            and proof['native']['route'] == route, '独立复渲缺少关键帧或原生路线不一致')
    assets = {'walkthrough.mp4': media}
    samples = []
    for n, row, other in zip(run.samples, native['frames'], repeats):
        prior = rendered['frames'][n-1]
        require(row['pose'] == other['pose'] == prior['pose'] and row['sha256'] == sample['files'].get(row['ref'])
                and other['sha256'] == proof['files'].get(other['ref'])
                and other['pixel_sha256'] == prior['pixel_sha256'] and other['framing'] == prior['framing'],
                '独立复渲机位或像素不符')
        name = f'frame-{n:04d}.png'
        assets[name] = row
        samples.append(dict(ref=name, frame=n))
    token = digest([run.definition['run_sha256'], rendered['receipt_sha256'], proof['receipt_sha256']])[:16]
    closest = min(route['segments'], key=lambda row: row['clearance_m'])
    contacts = {row['instance_id'] for row in native['contacts'] if row['status'] == 'passed'}
    subjects = set(spec['subjects'])
    require(contacts.issuperset(subjects), '镜头主体缺少落地依据')
    public = dict(kind='walkthrough', presentation='receiver' if receiver else 'project',
                  version=token, test=run.definition['binding']['test'], adoption='pending', label='空间漫游', samples=samples,
                  media=dict(media, ref='walkthrough.mp4'), blender=native['blender'],
                  clearance=closest['clearance_m'], minimum=route['clearance_m'],
                  lower_bound=closest['lower_bound'], rechecked_frames=run.samples)
    if 'tour' in spec:
        from project_tour import chapters, check_native
        tour = run.definition['anchor']['tour']
        subjects.update(tour['subjects'])
        check_native(spec, tour, native)
        require(contacts.issuperset(tour['subjects']) and
                all(row['framing'] == native['projections'][str(i)]
                    for i,row in enumerate(rendered['frames'],1)), '导览机位投影或主体接触记录不完整')
        public.update(chapters=chapters(run.definition), label='跨空间漫游')
        if not receiver:
            public.update(views=tour['views'], passage=tour['passage'], turn=spec['tour']['turn'])
    if not receiver:
        public.update(label=spec['label'], view=run.definition['anchor']['view'],
                      source=run.definition['source']['revision'], stops=spec['stops'],
                      nearest=closest['object'], contacts=len(subjects),
                      excluded=len(native['excluded']), failed=len(run.failures()),
                      reused=len(rendered['reused_chunks']))
    return public, assets


def receiver_files(run, stills):
    document, assets = movie(run, receiver=True)
    label = stills.known[run.definition['anchor']['view']]['label']
    require(re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9 ·（）—-]{1,60}', label), '请核对静帧展示名称')
    if 'chapters' not in document:
        document['label'] = label
    files = {name: (ASSETS/'delivery'/ref).read_bytes() for name, ref in UI.items()}
    files['manifest.json'] = encoded(document)
    for name, item in assets.items():
        path = local(run.folder, item['ref'])
        require(0 < path.stat().st_size <= 256*1024**2, '漫游交付文件大小异常')
        raw = path.read_bytes()
        require(sha(raw) == item['sha256'] and (not name.endswith('.png') or packed_png(raw) == raw),
                '漫游交付文件发生变化')
        files[name] = raw
    with_launcher(files, movie=True)
    return document, files


def package(run, output):
    blender = Path(Stills(run.definition['stills']).definition['paths']['blender'])
    run.active(blender)
    document, files = receiver_files(run, run.stills)
    with staged(output) as folder:
        for name, data in files.items():
            (folder/name).write_bytes(data)
            require((folder/name).read_bytes() == data, '交付文件回读失败')
        run.active(blender)
    return document


class ProjectMovie:
    """Keep historical playback available without trusting changed production inputs."""
    def __init__(self, folder, gallery):
        from render_walkthrough import Walkthrough
        self.run = Walkthrough(folder)
        self.gallery = gallery
        doc = self.run.definition
        photo = Path(doc['stills'])
        if gallery.portable:
            from project_gallery import relocated
            photo = relocated(gallery.review.root, gallery.run.definition['paths']['root'], doc['stills'])
        require(self.run.project and photo == gallery.run.folder
                and doc['source'] == gallery.run.definition['source']
                and doc['binding'] == gallery.run.definition['binding']
                and doc['anchor']['run'] == gallery.run.definition['run_sha256'], '漫游与指定图库来源不同')
        self.manifest, self.assets = movie(self.run)
        if 'chapters' in self.manifest:
            gallery.manifest['tour'] = self.manifest['views']
        else:
            gallery.manifest['walkthrough'] = doc['anchor']['view']

    def state(self):
        doc = self.run.definition
        try:
            if (sealed(self.run.folder/'walkthrough-run.json', 'run_sha256') != doc
                    or anchor(self.gallery.run, doc['anchor']['view'], self.run.plan,
                              snapshot=self.gallery.paths['snapshot']) != doc['anchor']):
                return 'history'
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return 'history'
        return self.gallery.state()

    def get(self, name, handler):
        send = handler.respond
        if name in ('', *UI):
            path = ASSETS/'delivery'/UI[name or 'index.html']
            return send(200, path.read_bytes(), MIME[path.suffix])
        if name == 'manifest.json':
            return send(200, encoded(self.manifest), 'application/json')
        if name == 'state':
            return send(200, encoded(self.state()), 'application/json')
        if name not in self.assets:
            return send(404)
        entry = self.assets[name]
        try:
            return serve_member(handler, self.run.folder, {'files': {entry['ref']: entry['sha256']}}, entry['ref'])
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            handler.close_connection = True
        except (OSError, ValueError):
            return send(409)

"""Bind local photography to one reopened applied revision of a whole-project preview."""
from pathlib import Path
import re
import struct
import zlib

from part_review import indexed
from preview_object import packed_png
from production_run import seal, sealed
from project_furniture import inside, texture_source
from project_preview import ObjectPreview
from project_review import load_review, require, Review
from scene_edit import schema
from workbench import digest, local, read_json


def clean_png(path):
    """Keep only the captured RGB stream. Blender can add path and timing metadata."""
    raw = path.read_bytes()
    at, image = 8, bytearray(raw[:8])
    while at < len(raw):
        require(at+12 <= len(raw), 'PNG 块不完整')
        size, kind = struct.unpack_from('>I4s', raw, at)
        end = at+8+size
        require(end+4 <= len(raw) and zlib.crc32(raw[at+4:end]) == struct.unpack_from('>I',raw,end)[0],
                'PNG 块校验失败')
        if kind in (b'IHDR', b'IDAT', b'IEND'):
            image.extend(raw[at:end+4])
        else:
            require(kind in (b'tEXt', b'zTXt', b'iTXt', b'pHYs', b'tIME', b'gAMA', b'cHRM', b'sRGB',
                             b'iCCP', b'cICP', b'eXIf', b'oFFs'),
                    '未知图像数据')
        at = end+4
    payload = packed_png(bytes(image))
    if raw != payload:
        path.write_bytes(payload)


def on_outline(x, y, ring):
    # Ray crossing alone treats opposite sides of the same boundary differently.
    for (a,b),(u,v) in zip(ring, ring[1:]+ring[:1]):
        if (min(a,u) <= x <= max(a,u) and min(b,v) <= y <= max(b,v)
                and abs((x-a)*(v-b) - (y-b)*(u-a)) <= 1e-10):
            return True
    return False


def check_views(plan, data, item, *, independent=False):
    schema('still-render.schema.json', plan)
    require(plan['label'].strip() and all(v['label'].strip() for v in plan['views']), '缺少拍摄或机位名称')
    require(len(set(v['id'] for v in plan['views'])) == len(plan['views']), '机位 ID 重复')
    require(all(light['eye'] != light['target'] for light in plan['recipe']['lights']), '灯光方向无效')
    rows = indexed(data['rows'], 'id')
    layout = data['layout']
    subjects = {}
    for view in plan['views']:
        eye, target = view['eye'], view['target']
        require(eye[:2] != target[:2], '需要有水平方向的机位')
        for x, y, z in (eye, target):
            if independent:
                require(not on_outline(x,y,layout['floor']) and not any(
                    on_outline(x,y,ring) for w in layout['walls'] for ring in [w['points'], *w['holes']]),
                    '眼点或目标正好位于墙线、洞口或楼板边界')
            require(inside((x, y), layout['floor']) and 0 < z < layout['height']
                    and not any(inside((x, y), w['points']) and not any(inside((x, y), hole)
                                for hole in w['holes']) for w in layout['walls']), '机位或目标超出整屋可用平面')
        for key, row in rows.items():
            lo, hi = (item if item and key == item['id'] else row)['bounds']
            require(not all(a <= x <= b for a, x, b in zip(lo, eye, hi)), '相机位于已登记物件外包内')
        for key in view['subjects']:
            row = rows.get(key)
            require(row and row.get('asset') and row['room'] == view['room'], '请核对整屋主体及房间')
            contact = data['calibration']['contacts'][key]
            require(contact['state'] == 'touch' and contact['axis'] == 2 and contact['sign'] == -1
                    and contact['mode'] in ('r8_floor', 'floor') and contact['hits'] == contact['total'] >= 3,
                    '仅支持已有落地测点的主体')
            pose = item if item and key == item['id'] else row
            subjects[key] = dict(asset=row['asset'], bounds=pose['bounds'], placement=pose['placement'],
                                 host=contact['host'])
    require(independent or item and item['id'] in subjects, '需要包含所选原生版的试摆主体')
    return subjects


def bind(preview, revision, plan, *, cached=False):
    head, events, stack, draft = preview.history()
    item = stack[-1]
    require(not draft and not preview.busy() and revision == item['revision'], '请指定无待处理草稿的当前已重开版本')
    preview.review.scan()
    require(preview.review.wait_ready(300), '整屋依据变化或未核完')
    model = preview.verify(stack, inputs=False, cached=cached)
    manifest, _ = preview.materialize(events, item)
    data = preview.data
    subjects = check_views(plan, data, item)
    key = preview.identity
    raw = preview.media(preview.rows[key]['sha'])
    subjects[key].update(images=texture_source(raw)['images'], tint=item['tint'], triangles=item['triangles'])
    proof = read_json(local(preview.folder, revision+'/reopen.json'))
    batch = data['batches'][-1]
    binding = dict(review=preview.review.snapshot['snapshot_sha256'], base=preview.original,
                   plan={k: batch[k] for k in ('scene_id', 'scene_revision')}, head=head,
                   delivery=manifest['delivery'], test=manifest['test'], edited=key, proof=digest(proof))
    source = dict(revision=revision, sha256=item['model'])
    require(preview.history()[0] == head and not preview.busy(), '拍摄核对期间版本变化')
    config = dict(subjects=subjects, edited=key, registered=[row['id'] for row in data['rows']])
    return binding, source, dict(config=config, native=proof['preserved']), model


def open_source(paths, blender):
    snapshot = load_review(Path(paths['snapshot']))
    review = Review(snapshot, Path(paths['root']))
    require(Path(blender).is_file(), '找不到所选 Blender')
    return ObjectPreview(review, paths['store'], blender, readonly=True)


def initialise(args):
    paths = dict(snapshot=str(args.snapshot.resolve()), root=str(args.project_root.resolve()),
                 store=str(args.preview_store.resolve()), blender=str(args.blender.resolve()))
    preview = open_source(paths, args.blender)
    plan = read_json(args.spec)
    binding, source, _, _ = bind(preview, args.revision, plan)
    definition = dict(still_run_version='project-1', paths=paths, binding=binding, source=source, plan=plan)
    args.run.mkdir(parents=True, exist_ok=False)
    return seal(args.run/'render-run.json', definition, 'run_sha256')


def active(run, blender):
    doc = run.definition
    if doc['still_run_version'] == 'project-2':
        from project_capture import active_selection
        return active_selection(run, blender)
    require(sealed(run.folder/'render-run.json', 'run_sha256') == doc, '拍摄期间机位或来源记录已变化')
    if not hasattr(run, 'preview'):
        run.preview = open_source(doc['paths'], blender)
    current = load_review(Path(doc['paths']['snapshot']))
    require(current['snapshot_sha256'] == doc['binding']['review'], '整屋记录已变化')
    binding, source, state, model = bind(run.preview, doc['source']['revision'], run.plan)
    require(binding == doc['binding'] and source == doc['source'], '原生版本或来源变化，请保留旧图并重新选版')
    require(sealed(run.folder/'render-run.json', 'run_sha256') == doc, '核对期间机位或来源记录已变化')
    return state, model


def check_result(run, phase, selected, result):
    visual = getattr(run, 'definition', {}).get('binding', {}).get('selection', {}).get('kind') == 'merge'
    if visual:
        rows = result['settings']['materials']
        require(set(rows) == {s for v in run.plan['views'] for s in v['subjects']}
                and all(len(r['images']) == 2 and r['triangles'] > 0 for r in rows.values()), '材质核验未完成')
    if getattr(run, 'definition', {}).get('still_run_version') == 'project-2':
        capture = result['settings']['capture']
        require(re.fullmatch('[a-f0-9]{64}', capture['sha']) and capture['objects'] >= capture['meshes'] > 0
                and capture['packed'] > 0, '缺少整屋拍摄保护凭据')
    expected = {s for v in run.plan['views'] for s in v['subjects']}
    contacts = indexed(result['contacts'], 'instance_id')
    require(set(contacts) == expected and all(c['status'] == 'passed' and c['samples'] >= 3
            and 0 <= c['offset'] <= .000502 for c in contacts.values()), '主体测点检查未通过')
    previous = run.receipt('sample') if phase != 'sample' else None
    if previous:
        require(previous['contacts'] == result['contacts'] and previous['settings'] == result['settings'],
                '正式图环境或接触与样张不符')
    for key in selected:
        spec = run.known[key]
        view = result['views'][key]
        frame = view['framing']
        subjects = frame['subjects']
        require(set(subjects) == set(spec['subjects']), '主体投影记录不符')
        if previous:
            frozen = dict(previous['views'][key]['framing'])
            frozen.pop('visibility')
            require(frame == frozen and frame['status'] == 'passed', '正式机位与样张不一致')
        else:
            mask = frame['visibility']
            require(mask['pixels'] > 0 and all(type(n) is int and n > 0 for n in mask['hits'].values())
                    and sum(mask['hits'].values()) <= mask['pixels'], '可见性检查异常')
            if not all(s['inside'] for s in subjects.values()):
                status = 'cropped'
            elif any(mask['hits'].get(k, 0) < .001*mask['pixels'] for k in subjects):
                status = 'obstructed'
            else:
                status = 'passed'
            require(frame['status'] == status, '画面检查结论不符')
        recipe = run.plan['recipe']
        for role, (suffix, scale, samples) in {
                'diagnostic': ('-diagnostic', 28, 4), 'sample': ('-sample', 40, 8),
                'image': ('', 100, recipe['samples'])}.items():
            if role in view:
                image = view[role]
                if visual and role != 'diagnostic':
                    from project_visual import check_exposure
                    check_exposure(image)
                require(image['ref'] == key+suffix+'.png' and image['samples'] == samples
                        and re.fullmatch('[a-f0-9]{64}', image['pixel_sha256'])
                        and all(image[k] == recipe[k]*scale//100 for k in ('width', 'height')),
                        '图像与配方或机位不一致')

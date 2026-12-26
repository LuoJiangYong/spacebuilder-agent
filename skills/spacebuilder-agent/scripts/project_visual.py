"""Read a pinned combination as one photographic source, retaining each slot's identity."""
from hashlib import sha256
from pathlib import Path

from production_run import seal
from project_changes import read_history
from project_furniture import texture_source
from project_review import require
from scene_edit import writer_lock
from workbench import digest, local, read_json


def merge_choice(review, binding, head, current):
    return dict(version=1, kind='merge', review=review.snapshot['snapshot_sha256'],
                revision=current['revision'], model=current['model'], binding=binding, head=head)


def open_merge(resume, directory, blender):
    from project_merge import Merge
    folder = Path(directory)
    binding = digest(read_json(local(folder, 'binding.json')))
    require(local(folder, binding).is_dir(), '合版记录缺失')
    return Merge(resume, folder, blender)


def resolve_merge(store, ticket, data):
    head, _, _, current, _ = store.timeline()
    require(current and not store.busy() and ticket == merge_choice(store.review, store.base, head, current),
            '所选合版已撤回、变化或正在写入')
    records = store.inputs()
    receipt = store.receipt(current)
    changes = {obj['id']:obj for obj in receipt['objects']}
    rows = {row['id']:row for row in data['rows']}
    require(len(changes) == len(receipt['objects']) and changes.keys() <= rows.keys(), '合版物件不唯一或缺失')
    for key, obj in changes.items():
        trial = records.get(obj['revision'])
        if trial:
            require(key == trial['slot']['id'] and obj['source'] == trial['source']['id']
                    and obj['sha'] == trial['item']['sha'], '合版来源与试摆不一致')
        else:
            require(receipt.get('manual') and key == receipt['manual']['id'] == obj['source']
                    and obj['revision'] == receipt['revision'] and obj['sha'] == rows[key]['sha'], '手改来源不符')
        measured = receipt['measured'][key]
        rows[key] = dict(rows[key], placement=measured['placement'], bounds=measured['bounds'])
    model = local(store.folder, current['revision']+'/scene.blend')
    return model, receipt, dict(data, rows=list(rows.values()))


def bind_materials(review, receipt, subjects):
    rows = {row['id']:row for row in review.snapshot['data']['rows']}
    changes = {obj['id']:obj for obj in receipt['objects']}
    for key, subject in subjects.items():
        change = changes.get(key)
        src = rows[change['source'] if change else key]
        raw = local(review.root, src['file']).read_bytes()
        require(sha256(raw).hexdigest() == src['sha'], '主体原始贴图来源变化')
        texture = texture_source(raw)
        measured = receipt['measured'].get(key)
        require(not measured or measured['triangles'] == texture['triangles'], '来源网格与合版测量不符')
        trial = change and change['revision'] != receipt['revision']
        subject.update(images=texture['images'], triangles=texture['triangles'],
                       tint=measured['tint'] if measured else [1]*4,
                       source=src['id'], shared=not trial)
        if trial:
            subject.update(trial=change['revision'], source_asset=src['asset'], source_sha=src['sha'])


def visual(run):
    return run.definition.get('binding', {}).get('selection', {}).get('kind') == 'merge'


def check_exposure(image):
    values = image['exposure']
    count = values['pixels']
    low, mid, high = values['levels']
    require(count == image['width']*image['height'] and count > 0
            and all(type(values[k]) is int and values[k] >= 0 for k in ('dark', 'bright', 'pixels'))
            and values['dark'] + values['bright'] <= count
            and 0 <= low <= mid <= high <= 1, '图像明暗数据无效')
    require(high-low >= .05 and values['dark']+values['bright'] < count/2, '明暗层次不足，请调整布光另拍')


NOTES = ('material', 'lighting', 'composition', 'limits')


def validate_notes(command, proof):
    require(isinstance(command, dict) and set(command) == {'action', 'head', 'proof', 'views'}
            and command['action'] == 'review' and command['proof'] == proof['id']
            and isinstance(command['views'], list) and command['views'], '请按本次复渲凭据填写制作审稿')
    seen = set()
    for row in command['views']:
        key = row['id']
        require(set(row) == {'id', 'sha256', 'decision', *NOTES} and key not in seen and key in proof['images']
                and row['sha256'] == proof['images'][key], '审稿机位重复或图像不符')
        require(row['decision'] in ('pass', 'revise')
                and all(isinstance(row[k], str) and 0 < len(row[k].strip()) <= len(row[k]) <= 400 for k in NOTES),
                '请逐图填写材质、光照、构图、局限和制作结论')
        seen.add(key)


def review_state(run, *, index_only=False):
    require(visual(run), '仅支持合版效果图制作审稿')
    sample, final, repeat = [run.receipt(p, index_only=index_only) for p in ('sample', 'final', 'repeat')]
    require(sample and final and repeat and final['selected'] == repeat['selected'], '请先完成样张、正式图与复渲')
    run.check_repeat(repeat)
    require(sample['settings'] == final['settings'] and sample['contacts'] == final['contacts'],
            '样张与成图的原生校验不一致')
    images = {}
    for key in final['selected']:
        early = sample['views'][key]
        rendered = final['views'][key]
        frame = dict(early['framing'])
        frame.pop('visibility')
        require(frame['status'] == 'passed' and frame == rendered['framing'], '请核对样张和正式图的取景')
        for subject in run.known[key]['subjects']:
            require(len(final['settings']['materials'][subject]['images']) == 2, '主体材质凭据不完整')
        check_exposure(early['sample'])
        check_exposure(rendered['image'])
        require(rendered['image']['exposure'] == repeat['views'][key]['image']['exposure'], '复渲明暗不同')
        images[key] = rendered['image']['sha256']
    proof = dict(id=digest([run.definition['run_sha256'], sample['receipt_sha256'],
                            final['receipt_sha256'], repeat['receipt_sha256']]), images=images)
    folder = run.folder/'reviews'
    require(not folder.is_symlink() and folder.resolve() == folder, '请核对制作审稿位置')
    head, events, _, _ = read_history(folder, proof['id'])
    notes = {}
    for event in events:
        validate_notes(event['command'], proof)
        for row in event['command']['views']:
            notes[row['id']] = row
    return dict(head=head, proof=proof, notes=notes, count=len(events))


def submit_review(run, command, recover=False):
    with writer_lock(run.folder, recover):
        state = review_state(run)
        validate_notes(command, state['proof'])
        folder = run.folder/'reviews'
        if command['head'] != state['head']:
            if state['count'] and read_json(folder/f"event-{state['count']:07d}.json")['command'] == command:
                return state
            raise ValueError('已有新的审稿，请重新读取后核对')
        run.active(Path(run.definition['paths']['blender']))
        require(review_state(run) == state, '来源或审稿已变化')
        seal(folder/f"event-{state['count']+1:07d}.json", dict(command=command), 'digest')
        return review_state(run, index_only=True)


def approved(run, chosen):
    state = review_state(run)
    require(all(state['notes'].get(view, {}).get('decision') == 'pass' for view in chosen),
            '所选机位含待审或退修图，请先完成制作审稿')
    return state['head']

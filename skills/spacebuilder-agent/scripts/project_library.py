"""Local, evidence-bound inventory and optional immutable reuse notes for a project review."""
from pathlib import Path
import math
import re
from urllib.parse import urlsplit

from batch_preparation import model_file
from inspect_asset import inventory_conflicts
from project_review import load_review, require, verify_media
from route_plan import publish
from workbench import changed, digest, encoded, file_hash, health, local, read_json, validate


def classify(shape, contacts, editable, inspected, allowed):
    reasons = []
    if not allowed:
        reasons.append('本项目使用依据待核')
    if not inspected:
        reasons.append('文件、贴图或版本依据不足')
    if shape == 'failed':
        reasons.append('原外形检查失败，仅保留占位')
    elif shape != 'passed':
        reasons.append('外形尚未通过复核')
    if not contacts:
        reasons.append('缺本版支撑面测量')
    elif any(v['state'] != 'touch' for v in contacts):
        reasons.append('至少一处留缝、越面或未命中')
    if not (allowed and inspected):
        state = 'blocked'
    elif shape == 'failed':
        state = 'repair'
    elif not reasons:
        state = 'reuse'
    elif editable:
        state = 'modify'
        reasons.append('原记录有可编辑性证据，仍需确认目标部件')
    else:
        state = 'check'
    return state, reasons or ['原外形通过且有局部接触，仅可准备项目内复用']


def dimensions(inspection):
    span = inspection['bounds']['extent_xyz']
    require(len(span) == 3 and all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in span),
            'Invalid model extents')
    return span


def external(item):
    for key in ('catalog_id', 'label', 'category', 'kind', 'provider', 'format', 'terms', 'upstream', 'date',
                'style', 'price', 'version'):
        require(isinstance(item[key], str) and item[key].strip(), 'Missing catalog metadata')
    for key in ('url', 'terms_url'):
        url = urlsplit(item[key])
        require(url.scheme == 'https' and url.hostname and not url.username and not url.password, 'Unsafe source URL')
    return dict(key='external/'+item['catalog_id'], state='external', reasons=['仅登记来源，未取件、未核取得许可和依赖'],
                **{k:item[k] for k in ('label','category','kind','provider','format','terms','terms_url',
                                     'upstream','date','url','price','version','style')},
                room=None, instances=[], editable=False, allowed=False)


def inspect_record(inspection, sha):
    require(inspection['sha256'] == sha and inspection['source_unchanged'] is True, 'Wrong inspection revision')
    checks = inspection['checks']
    require(checks['file_read'] == checks['geometry_measurement'] == 'passed', 'No geometry evidence')
    meshes = [v for v in inspection['objects'] if v['type'] == 'MESH']
    require(meshes and sum(v['triangles'] for v in meshes) > 0, 'Missing mesh')
    images = inspection['images']
    return dict(extent=dimensions(inspection), meshes=len(meshes), triangles=sum(v['triangles'] for v in meshes),
                materials=len({v['name'] for m in meshes for v in m['materials'] if v}),
                modifiers=sorted({v['type'] for m in meshes for v in m['modifiers']}),
                images=len(images), packed=checks['texture_files']=='passed' and
                all(i['available'] and i['packed'] for i in images))


def compile_inventory(snapshot, spec, read, thumb):
    data = snapshot['data']
    require(type(spec['library_version']) is int and spec['library_version'] == 1
            and spec['review'] == snapshot['snapshot_sha256']
            and spec['project'] == data['project'] and 'library' not in data, 'Stale or incompatible inventory')
    rights = read(spec['scope'])
    require(rights['project'] == data['project'] and rights['purpose'] == 'project_review'
            and rights['basis'].strip(), 'Wrong use or missing evidence')
    contacts = data['calibration']['contacts']
    project = read(snapshot['project_ref'])
    original, groups = {}, {}
    for idx, batch in enumerate(project['batches']):
        snap = read(batch['snapshot']+'/snapshot.json')
        require(snap['snapshot_sha256'] == data['batches'][idx]['digest'], 'Stale task snapshot')
        task, = [t for t in snap['tasks'] if t['workbench_task_id'] == batch['task']]
        receipt = read(batch['report'])
        for asset in task['assets']:
            c2, c3 = asset['task'], asset['assembly']
            key = c3['asset_id']
            production = c2['production']
            original[idx, key] = (c2, c3, receipt['assets'][key], production.get('service', {}).get('provider')
                                  or production['route'])
        for extra in batch.get('native', []):
            original[idx, extra['id']] = (None, None, receipt[extra['record']], '原生单件')
    for row in data['rows']:
        identity = (row['batch'], row.get('asset', row['id']))
        groups.setdefault(identity, []).append(row)
    require(set(groups) == set(original), 'Task coverage mismatch')
    catalog = []
    rooms = dict(data['rooms'])
    for code, label in spec['rooms'].items():
        require(rooms.setdefault(code, label) == label, 'Room identity conflict')

    def append(key, label, sha, ref, version, proof, provider, room, instances, checks, c2=None, c3=None,
               receipt=None, historic=False, source_sha=None, placement=None):
        meta = spec['tags'][key]
        model = inspect_record(read(proof), sha)
        allowed = rights['files'].get(key) == sha
        shape = next((q for q in checks if q.get('id', q.get('check_id')) in ('shape','appearance')), {})
        editable = any(q.get('check_id') == 'editable' and q['status'] == 'passed'
                       for q in (c3 or {}).get('checks', []))
        sampling = [contacts[x] for x in instances] if not historic else ([contacts[key]] if key in contacts else [])
        state, reasons = classify(shape.get('status'), sampling, editable, model['packed'], allowed)
        if key == data['calibration']['opening']['asset']:
            door = data['calibration']['opening']
            reasons.append('开口对中仍差 %.1f mm' % (door['deficit']*1000) if door['deficit']>0 else '门洞开启待核')
            state = 'check' if state == 'reuse' else state
        if key == data['calibration']['corner']['asset']:
            reasons.append('两翼对窗框最小间距 ' + ' / '.join('%.1f' % (min(w['gaps'])*1000)
                           for w in data['calibration']['corner']['wings']) + ' mm，墙面待核')
            state = 'check' if state == 'reuse' else state
        if shape.get('status') == 'failed':
            reasons.append(shape['reason'])
        frame = (c3 or {}).get('source_frame', {})
        entry = dict(key=key, label=label, version=version, sha=sha, file=ref, inspection=proof,
                     format=Path(ref).suffix[1:].upper(), provider=provider, room=room, instances=instances,
                     task=(c2 or {}).get('task_id'), receipt=(c3 or {}).get('receipt_id'), job=receipt,
                     origin=source_sha or sha, historic=historic, category=meta['category'], kind=meta['kind'],
                     style=meta['style'], allowed=allowed, editable=editable, state=state, reasons=reasons,
                     shape=shape.get('status','not_checked'), frame=frame, placement=placement,
                     evidence=[k for k in (spec['scope'], proof, ref) if k], image=thumb(key,sha),
                     observed=(c3 or {}).get('observed',{}).get('dimensions'), **model)
        require(entry['format'] in ('GLB','BLEND') and entry['label'] and entry['kind'], 'Unsupported local entry')
        catalog.append(entry)

    for (index, key), group in groups.items():
        row = group[0]
        require(all(r['sha']==row['sha'] and r['file']==row['file'] and r['version'].split('/')[0]
                    ==row['version'].split('/')[0] and r['room']==row['room'] for r in group),
                'A definition spans different versions or rooms')
        c2, c3, actual, provider = original[index, key]
        if c3:
            require(any(x['sha256']==row['sha'] for x in c3['source_files']), 'Wrong active file')
            proof = next(q['file'] for q in row['checks'] if q['id'] in ('glb','file_read') and q['status']=='passed')
        else:
            proof = spec['native'][key]
        append(key, row['label'], row['sha'], row['file'], c3['asset_revision'] if c3 else row['sha'],
               proof, provider, row['room'], [r['id'] for r in group], row['checks'], c2, c3,
               actual.get('task_id'), source_sha=actual.get('sha256'),
               placement=[abs(b-a) for a,b in zip(*row['bounds'], strict=True)])

    for key, item in spec['archives'].items():
        require(item['room'] in rooms, 'Unknown archive room')
        ref, sha = item['file'], item['sha']
        if item.get('register'):
            register = read(item['register'])
            asset, = [v for v in register['assets'] if v['asset_id']==key]
            require(register['project_id']==data['project'] and asset['sha256']==sha, 'Wrong historical register')
            append(key, asset['label'], sha, ref, asset['asset_revision'], item['inspection'], item['provider'],
                   item['room'], [], [], historic=True, placement=asset.get('scene_extent_xyz'))
        else:
            plan, c2, c3 = [read(item[k]) for k in ('plan','c2','c3')]
            require(not validate(plan,c2,c3) and c3['project_id']==data['project'] and c3['asset_id']==key
                    and any(x['sha256']==sha for x in c3['source_files']), 'Wrong archived C3')
            append(key, c2['label'], sha, ref, c3['asset_revision'], item['inspection'], item['provider'],
                   item['room'], [x['instance_id'] for x in c3['instances']], c3['checks'], c2, c3, historic=True)
    inventory_conflicts([dict(asset_id=x['key'],asset_revision=x['version'],sha256=x['sha']) for x in catalog])
    require(set(spec['tags']) == {v['key'] for v in catalog}, 'Unmatched metadata')
    catalog.extend(external(item) for item in spec['external'])
    require(len({x['key'] for x in catalog}) == len(catalog), 'Ambiguous catalog identity')
    return dict(version=1, purpose=rights['purpose'], basis=rights['basis'], scope=spec['scope'],
                rooms=rooms, items=catalog)


def build_inventory(base, root, config, output):
    root = root.resolve()
    snapshot = load_review(base)
    watch = dict(snapshot['watch'])

    def pin(path):
        ref = path.resolve().relative_to(root).as_posix()
        sha = file_hash(local(root,ref))
        require(watch.setdefault(ref,sha)==sha, 'Conflicting input')
        return ref

    def read(ref):
        require(ref in watch, 'Unpinned library data: '+ref)
        return read_json(local(root,ref))

    require(read(pin(base/'review.json'))==snapshot, 'Base changed')
    config_ref = pin(config)
    spec = read(config_ref)
    for ref, sha in spec['sources'].items():
        require(re.fullmatch('[0-9a-f]{64}',sha) and watch.setdefault(ref,sha)==sha, 'Inconsistent evidence')
    def thumb(key, sha):
        link = spec['previews'][key]
        require(link['source']==sha and watch.get(link['file'])==link['sha'], 'Wrong preview source')
        path = local(root,link['file'])
        require(path.suffix.lower() in ('.jpg','.png') and path.stat().st_size<=2*1024**2, 'Expected thumbnail')
        verify_media(path.read_bytes(), path.suffix.lower())
        snapshot['media'][link['sha']] = link['file']
        return link['sha']

    lib = compile_inventory(snapshot,spec,read,thumb)
    for item in lib['items']:
        if item['state'] != 'external':
            require(watch.get(item['file'])==item['sha'], 'Missing model binding')
            if item['state']=='reuse':
                model_file(root,item['file'],item['sha'])
    lib['config'] = config_ref
    snapshot['data']['library'] = lib
    snapshot['watch'] = watch
    snapshot.pop('snapshot_sha256')
    conflicts = changed(snapshot,health(snapshot,root))
    require(not conflicts,'Library source changed: '+str(conflicts))
    snapshot['snapshot_sha256'] = digest(snapshot)
    output.mkdir(parents=True,exist_ok=False)
    (output/'review.json').write_bytes(encoded(snapshot))
    return load_review(output)


def reuse_binding(review, item):
    """Translate the whole-project ref to the *original* task root before handing it to F2-B."""
    snap = review.snapshot
    project = read_json(local(review.root, snap['project_ref']))
    row = next(r for r in snap['data']['rows'] if r['id'] == item['instances'][0])
    batch = project['batches'][row['batch']]
    source = snap['data']['batches'][row['batch']]
    require(batch['task'] == source['task'] and row['sha'] == item['sha'] and item['task'], 'Wrong reuse task')
    root = local(review.root, batch['root'])
    ref = local(review.root, item['file']).relative_to(root).as_posix()
    bound = model_file(root, ref, item['sha'])
    return dict(production_route='existing_asset', workbench_task_id=batch['task'], snapshot=source['digest'],
                task=item['task'], reuse_file=bound['file_ref'], reuse_sha256=bound['sha256'],
                geometry=bound['geometry'], installation=bound['installation'])


class Choices:
    """Only write review notes outside the immutable sources. A new snapshot starts its own history."""

    def __init__(self, review, folder):
        self.review = review
        self.version = review.snapshot['snapshot_sha256']
        base = Path(folder).absolute()
        require(not any(p.is_symlink() for p in (base, *base.parents)), 'Invalid library notes directory')
        self.folder = base.resolve()/self.version
        require(not any((review.root/ref).resolve().is_relative_to(self.folder)
                        for ref in review.snapshot['watch']), 'Decision directory contains source evidence')
        self.items = {i['key']:i for i in review.snapshot['data']['library']['items']}

    def state(self):
        history, head = [], self.version
        require(not self.folder.is_symlink() and (not self.folder.exists() or self.folder.is_dir()),
                'Invalid decision directory')
        for index, path in enumerate(sorted(self.folder.glob('*.json')),1):
            require(path.name == f'{index:08}.json' and not path.is_symlink(), 'Incomplete decision history')
            event = read_json(path)
            sha = event.pop('digest')
            require(event['previous']==head and event['version']==self.version and sha==digest(event),
                    'Decision history changed')
            history.append(event)
            head = sha
        return dict(head=head, history=history)

    def current(self, item):
        review = self.review
        lib = review.snapshot['data']['library']
        with review.lock:
            require(not review.failed and not review.pending, '来源变化或核对中，请先复核')
            for ref in review.snapshot['watch']:
                stat = local(review.root,ref).stat()
                require(review.stamps.get(ref)==(stat.st_size,stat.st_mtime_ns,stat.st_ino), '来源已变化，请重新核对')
        for ref in {review.snapshot['project_ref'], lib['config'],lib['scope'],*item.get('evidence',[])}:
            require(file_hash(local(review.root,ref))==review.snapshot['watch'][ref], '素材或使用依据已变')

    def save(self, payload):
        require(isinstance(payload,dict) and set(payload)=={'version','head','key','action','note'}
                and all(isinstance(x,str) for x in payload.values()), 'Invalid decision')
        state = self.state()
        require(payload['head']==state['head'] and payload['version']==self.version, '决定已更新，请重新打开素材库')
        key, action = payload['key'],payload['action']
        item = self.items[key]
        self.current(item)
        require(action in ('hold','clear',item['state']) and len(payload['note'])<=400, 'Ineligible action')
        event = dict(version=self.version, previous=state['head'], key=key, action=action, note=payload['note'],
                     revision=item['version'], sha=item.get('sha'), reasons=item['reasons'])
        if action == 'reuse':
            require(item['allowed'] and item['state']=='reuse', 'Use not covered')
            event['reuse'] = reuse_binding(self.review, item)
        event['digest'] = digest(event)
        publish(self.folder/f"{len(state['history'])+1:08}.json",encoded(event))
        return self.state()

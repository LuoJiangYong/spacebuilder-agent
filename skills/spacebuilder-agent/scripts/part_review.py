"""Derive local, reversible instance comparisons from a pinned project inventory."""
import json
import math
import re
import struct
from decimal import Decimal, ROUND_HALF_UP
from pathlib import PurePosixPath

from project_review import load_review, require, verify_media
from workbench import changed, digest, encoded, file_hash, health, local, read_json


def indexed(records, key):
    result = {r[key]: r for r in records}
    require(result and len(records) == len(result) and all(result), 'Missing or duplicate identity')
    return result


def score(values, rule):
    names = ('reference', 'surface', 'readability')
    require(set(values) == set(names) and all(type(values[n]) in (int, float) and
            type(rule[n]) in (int, float) and 0 <= values[n] <= 10 and 0 < rule[n] <= 1 for n in names)
            and all(type(rule[k]) in (int, float) for k in ('floor_each', 'floor_weighted'))
            and sum(Decimal(str(rule[n])) for n in names) == 1
            and 0 <= rule['floor_each'] <= 10 and 0 <= rule['floor_weighted'] <= 10, 'Invalid rubric')
    total = sum(Decimal(str(values[n])) * Decimal(str(rule[n])) for n in names)
    meets = min(values.values()) >= rule['floor_each'] and total >= Decimal(str(rule['floor_weighted']))
    return float(total.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)), meets


def check_views(record, key, sha, previous=None):
    require((record['asset'], record['source']) == (key, sha), 'Images belong to a different source')
    views = indexed(record['views'], 'view')
    require(len(views) >= 2 and len({v['sha'] for v in views.values()}) == len(views), 'Missing distinct images')
    angles = set()
    for v in views.values():
        require(len(v['pose']) == len(v['aim']) == 3 and v['scale'] > 0 and
                all(math.isfinite(x) for x in v['pose'] + v['aim']), 'Invalid view')
        angles.add(tuple(v['pose']))
    require(len(angles) >= 2, 'Need multiple angles')
    if previous:
        first = indexed(previous['views'], 'view')
        require(views.keys() == first.keys() and record['engine'] == previous['engine']
                and record['samples'] == previous['samples'] and
                all(views[i][k] == first[i][k] for i in views for k in ('pose', 'aim', 'scale')),
                'Camera or render mismatch')
    return views


def mesh_count(payload):
    """Count indexed triangles in the supported static, single-mesh comparison format."""
    verify_media(payload, '.glb')
    size, = struct.unpack_from('<I', payload, 12)
    gltf = json.loads(payload[20:20+size])
    mesh, = gltf['meshes']
    require(not gltf.get('skins') and not gltf.get('animations')
            and [node['mesh'] for node in gltf['nodes'] if 'mesh' in node] == [0], 'Expected one static mesh')
    total = 0
    for primitive in mesh['primitives']:
        count = gltf['accessors'][primitive['indices']]['count']
        require(primitive.get('mode', 4) == 4 and 'POSITION' in primitive['attributes']
                and type(count) is int and count > 0 and count % 3 == 0, 'Expected indexed triangles')
        total += count // 3
    return total


def check_instance(asset, row, item, contact, before, after):
    require(asset['key'] == row['asset'] == item['key'] == before['key'] == after['key']
            and asset['instance'] == row['id'] == before['instance'] == after['instance']
            and item['instances'] == [row['id']] and not item['historic'] and item['allowed']
            and asset['task'] == item['task'] and asset['sha'] == item['sha']
            and asset['source'] == row['file'] == item['file'] and asset['source_job'] == item['job']
            and asset['source_frame'] == item['frame'] and asset['reference'] == row['references']
            and all(asset[k] == row[k] for k in ('sha', 'task', 'version', 'bounds', 'placement', 'fit', 'normalization'))
            and contact['state'] == 'touch', 'Instance, file, frame or placement changed')
    mount = asset['mount']
    require(all(mount[k] == contact[k] for k in ('host', 'mode', 'axis', 'sign'))
            and mount['axis'] == 2 and mount['sign'] == -1 and mount['mode'] == 'floor'
            and before['host'] == after['host'] == mount['host']
            and before['root'] == after['root'] and before['root']['name'] == mount['root']
            and before['root']['instance'] == row['id'] and before['root']['asset'] == asset['key']
            and before['root']['matrix'] == row['placement'], 'Native root or support changed')
    for mesh in (before, after):
        require(len(mesh['bounds']) == 2 and all(len(side) == 3 for side in mesh['bounds'])
                and all(abs(x-y) <= .0001 for s, t in zip(mesh['bounds'], row['bounds'], strict=True)
                        for x, y in zip(s, t, strict=True)), 'Bounds changed')
    pts = before['contacts']
    require(pts == after['contacts'] and len(pts) == contact['total'] == contact['hits'] > 0
            and all(z is not None and abs(v[2]-z) <= .000501 for v, z in pts)
            and before.get('wheel_gaps_mm') == after.get('wheel_gaps_mm'), 'Contacts changed or missing')


def check_parts(asset, entry, before, after, rule):
    parts = indexed(asset['parts'], 'id')
    fixed = {k for k, v in parts.items() if v['action'] == 'protect'}
    editable = {k for k, v in parts.items() if v['action'] in ('verify_surface', 'verify_finish')}
    require(all(v['action'] in ('protect', 'verify_surface', 'verify_finish', 'inspect')
                and v['material'].strip() and v['label'].strip() for v in parts.values()), 'Unknown part scope')
    repaired = entry['mode'] == 'repair'
    require(entry['mode'] in ('repair', 'evidence') and entry['parent'] == asset['sha']
            and bool(entry['version'].strip()) and (entry['version'] != asset['version']) == repaired
            and (entry['sha'] != asset['sha']) == repaired, 'Wrong revision or parent')
    modified = set(entry['modified'])
    require(bool(modified) == repaired and modified <= editable and not modified & fixed
            and set(entry['findings']) == set(parts) and all(t.strip() for t in entry['findings'].values())
            and entry['limit'].strip() and entry['reason'].strip(), 'Incomplete or out-of-scope findings')
    require(repaired or before == after, 'Evidence-only review changed the mesh')
    total, passed = score(entry['scores'], rule)
    return dict(mode=entry['mode'], version=entry['version'], sha=entry['sha'], reason=entry['reason'],
                limit=entry['limit'], scores=entry['scores'], total=total, meets=passed,
                parts=[dict(**part, changed=k in modified, note=entry['findings'][k]) for k, part in parts.items()])


def build_recheck(base, root, config, output):
    root = root.resolve()
    snapshot = load_review(base)
    data, watch = snapshot['data'], dict(snapshot['watch'])
    folder = config.resolve().parent.relative_to(root)
    spec = read_json(config)
    require('recheck' not in data and type(spec['version']) is int and spec['version'] == 1,
            'Wrong base or recheck version')

    def pin(path, sha):
        ref = path.relative_to(root).as_posix()
        require(re.fullmatch('[a-f0-9]{64}', sha) and watch.setdefault(ref, sha) == sha,
                'Conflicting source digest')
        return local(root, ref)

    require(read_json(pin(base.resolve()/'review.json', file_hash(base/'review.json'))) == snapshot
            and read_json(pin(config.resolve(), file_hash(config))) == spec, 'Source changed while reading')

    def path(ref, expected=None):
        key = PurePosixPath(ref.replace('\\', '/'))
        require(not key.is_absolute() and '..' not in key.parts, 'Non-local evidence')
        sha = spec['files'][key.as_posix()]
        require(expected is None or expected == sha, 'Evidence digest mismatch')
        return pin(root/folder/key, sha)

    def media(ref, sha, triangles=None):
        suffix = '.png' if triangles is None else '.glb'
        src = path(ref, sha)
        require(src.suffix.lower() == suffix and src.stat().st_size <= 32*1024**2, 'Invalid comparison media')
        if triangles is None:
            verify_media(src.read_bytes(), suffix)
        else:
            require(mesh_count(src.read_bytes()) == triangles, 'Exchange and native triangle counts differ')
        snapshot['media'][sha] = src.relative_to(root).as_posix()

    def read(key):
        return read_json(path(spec[key]))

    plan, before, saved, reopened = map(read, ('plan', 'before', 'saved', 'reopened'))
    require(plan['baseline'] == snapshot['snapshot_sha256'] and plan['mode'] == 'self'
            and plan['adoption'] == 'pending' and plan['id'] == reopened['operation'] == spec['operation']
            and reopened['reopened'] is True and reopened['build'] == data['calibration']['build']
            and plan['base_scene_sha256'] == reopened['base'] != reopened['scene']
            and all(saved[k] == reopened[k] for k in saved)
            and all(before[k] == saved[k] for k in ('protected', 'protected_meshes', 'objects'))
            and re.fullmatch('[a-f0-9]{64}', before['protected']), 'Stale, changed or unreopened native assembly')
    for kind in ('base', 'scene'):
        src = path(spec[kind], reopened[kind])
        with src.open('rb') as stream:
            require(src.suffix.lower() == '.blend' and stream.read(7) == b'BLENDER', 'Missing native file')

    inventory = indexed(data['library']['items'], 'key')
    rows = indexed(data['rows'], 'id')
    assets = indexed(plan['assets'], 'instance')
    old, new = (indexed(m['assets'], 'instance') for m in (before, reopened))
    require(old.keys() == new.keys() == assets.keys(), 'Incomplete native coverage')
    results, protected = [], []
    for identity, asset in assets.items():
        row, key = rows[identity], asset['key']
        batch = data['batches'][row['batch']]
        require(batch['digest'] == plan['batch'] and batch['sha'] == reopened['base']
                and asset['checks'] == row['checks'] and old[identity]['triangles'] == inventory[key]['triangles'],
                'Different original batch, inspection or instance')
        check_instance(asset, row, inventory[key], data['calibration']['contacts'][identity],
                       old[identity], new[identity])
        if all(x['action'] == 'protect' for x in asset['parts']):
            require(asset['parts'] and old[identity] == new[identity], 'Protected object changed')
            protected.append(identity)
            continue
        entry = spec['results'][identity]
        result = check_parts(asset, entry, old[identity], new[identity], plan['criteria']['scores'])
        require(inventory[key]['state'] == 'repair', 'No outstanding issue')
        media(entry['original'], row['sha'], old[identity]['triangles'])
        first = read_json(path(entry['views']))
        images = check_views(first, key, row['sha'])
        matched = {}
        if result['mode'] == 'repair':
            report = read_json(path(entry['patch']))
            tests = read_json(path(entry['tests']))
            require(reopened['glb'] == report['sha'] == tests['sha'] == entry['sha']
                    and report['parent'] == row['sha'] and report['original'] == old[identity]['triangles']
                    and report['total'] == tests['triangles'] == new[identity]['triangles']
                    and tests['intersections'] == {'patch': 0, 'seam': 0}, 'Patch identity or intersection failure')
            media(entry['model'], result['sha'], new[identity]['triangles'])
            matched = check_views(read_json(path(entry['comparison'])), key, result['sha'], first)
        pairs = []
        for angle, v in images.items():
            media(v['file'], v['sha'])
            if matched:
                media(matched[angle]['file'], matched[angle]['sha'])
            pairs.append(dict(label=entry['labels'][angle], original=v['sha'],
                              candidate=matched[angle]['sha'] if matched else None))
        results.append(dict(**result, id=identity, views=pairs, samples=len(new[identity]['contacts']),
                            triangles=new[identity]['triangles']))
    require(results and set(spec['results']) == {r['id'] for r in results}
            and sum(r['mode'] == 'repair' for r in results) == 1, 'Expected exactly one local patch')
    data['recheck'] = dict(operation=plan['id'], base=reopened['base'], scene=reopened['scene'],
                           protected=protected, items=results, rubric=plan['criteria']['scores'])
    snapshot['watch'] = watch
    snapshot.pop('snapshot_sha256')
    conflicts = changed(snapshot, health(snapshot, root))
    require(not conflicts, 'Recheck sources changed: '+str(conflicts))
    snapshot['snapshot_sha256'] = digest(snapshot)
    output.mkdir(parents=True, exist_ok=False)
    (output/'review.json').write_bytes(encoded(snapshot))
    return load_review(output)

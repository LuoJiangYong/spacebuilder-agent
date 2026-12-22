"""Read-only project review derived from pinned task snapshots and native placement reports."""
import hashlib
import json
import math
from itertools import product
from pathlib import Path
import struct
import threading
from jsonschema import Draft202012Validator

from workbench import (ASSETS, changed, digest, encoded, file_hash, health,
                       load_snapshot, local, read_json, validate)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def shape_state(row):
    if not row.get('asset'):
        return 'native'
    return next((c['status'] for c in row.get('checks', []) if c['id'] == 'shape'), 'not_checked')


def registration(controls, probes):
    """Two points fit an axis-aligned, Y-inverted CAD raster. Test unused points."""
    (x, y, u, v), (x2, y2, u2, v2) = controls
    if x2 == x or y2 == y or not probes or any(p[:2] in (controls[0][:2], controls[1][:2]) for p in probes):
        return None
    k = (u2 - u) / (x2 - x)
    if k <= 0 or abs(k * (y2 - y) + v2 - v) > 2:
        return None
    ox, oy = u - x * k, v + y * k
    error = max(math.hypot(ox + a*k - c, oy - b*k - d) for a, b, c, d in probes)
    if error <= 2:
        return dict(scale=k, origin=[ox, oy], error=error, probes=len(probes))
    return None


def verify_media(data, suffix):
    if suffix == '.glb':
        require(len(data) > 20 and data[:4] == b'glTF', 'Missing GLB header')
        version, size, length, kind = struct.unpack_from('<4I', data, 4)
        require(version == 2 and size == len(data) and kind == 0x4E4F534A, 'Invalid GLB')
        g = json.loads(data[20:20+length])
        require(g.get('meshes') and not g.get('extensionsUsed')
                and all('uri' not in item for item in g['buffers'] + g.get('images', [])),
                'Only embedded unextended GLB meshes are supported')
    elif suffix == '.png':
        require(data.startswith(b'\x89PNG\r\n\x1a\n'), 'Bad PNG')
    else:
        require(suffix in ('.jpg', '.jpeg') and data.startswith(b'\xff\xd8\xff'), 'Bad JPEG')


def verify_instance(row, ref, record, seen):
    key = row['instance_id']
    require(key and key not in seen, 'Duplicate instance: ' + key)
    require(row['plan_ref'] == ref and key == record['instance_id']
            and row['placement']['matrix'] == record['placement'],
            'Placement or scene mismatch: ' + key)
    seen.add(key)


def verify_derivation(record, source_sha, display_sha):
    require(record['dig'] == source_sha and record['sha'] == display_sha,
            'Preview belongs to another source or output')
    require(0 < record['count'] <= record['orig'] and 0 <= record['err'] <= .021,
            'Preview outside simplification budget')
    error = max(abs(record['before'][side][i] - record['after'][side][i])
                for side in ('min', 'max') for i in range(3))
    require(error == record['dev'] and math.isfinite(error), 'Preview bounds report conflict')


def world_deviation(row, bounds):
    """Check the transformed display envelope, in metres, against the native receipt."""
    corners = []
    for x, y, z in product(*zip(bounds['min'], bounds['max'])):
        v = [x, -z, y, 1]  # glTF Y-up to the importer's Z-up frame
        for key in ('normalization', 'fit', 'placement'):
            if key in row:
                v = [sum(a*b for a, b in zip(axis, v, strict=True)) for axis in row[key]]
        corners.append(v)
    error = max(abs(fn(v[i] for v in corners) - side[i])
                for fn, side in zip((min, max), row['bounds'], strict=True) for i in range(3))
    require(error <= .01, 'Display envelope deviates by over 1 cm: ' + row['id'])
    return error


def assemble(project, root):
    root = Path(root).resolve()
    project_ref = project.resolve().relative_to(root).as_posix()
    watch, media, rows, batches, seen = {}, {}, [], [], set()

    def bind(ref, wanted=None):
        path = local(root, ref)
        if ref not in watch:
            watch[ref] = wanted if wanted else file_hash(path)
        require(watch[ref] and (not wanted or watch[ref] == wanted), 'Conflicting source: ' + ref)
        return path

    def resource(ref, wanted=None):
        path = bind(ref, wanted)
        key = watch[ref]
        if key not in media:
            require(path.stat().st_size <= 32*1024**2, 'Review media too large')
            data = path.read_bytes()
            verify_media(data, path.suffix.lower())
            require(hashlib.sha256(data).hexdigest() == key, 'Media changed: ' + ref)
            media[key] = ref
        return key

    spec = read_json(bind(project_ref))
    schema = read_json(ASSETS/'schemas/project-review.schema.json')
    problems = [e.message for e in Draft202012Validator(schema).iter_errors(spec)]
    require(not problems, 'Invalid review input: ' + '; '.join(problems))
    cad = resource(spec['drawing'])
    graph = read_json(bind(spec['geometry']))
    require(graph['project']['id'] == spec['project'] and graph['coordinates']['unit'] == 'm'
            and graph['coordinates']['up'] == 'Z', 'Draft geometry belongs to another frame')
    basis = spec['basis']
    bind(basis['file'], basis['sha256'])
    previous = basis['sha256']
    layout = dict(walls=graph['walls'], floor=graph['floor_outline'], glass=graph['glazing_spans'],
                  height=graph['assumptions']['clear_height_m'], cad=cad,
                  registration=registration(spec['controls'], spec['probes']))

    envelopes = {}

    def mesh(sha, native=False):
        item = spec['previews'][sha]
        receipt = read_json(bind(item['file'] + '.json'))
        source = sha
        if native:
            conversion = read_json(bind(item['conversion']))
            require(conversion['native_sha256'] == sha, 'Native conversion conflict')
            source = conversion['glb_sha256']
            bind(conversion['glb'], source)
        verify_derivation(receipt, source, item['sha256'])
        envelopes[item['sha256']] = receipt['after']
        return resource(item['file'], item['sha256'])

    for idx, batch in enumerate(spec['batches']):
        prefix = batch['root'] + '/'
        require(local(root, batch['root']).is_dir(), 'Batch root not found')
        folder = batch['snapshot']
        snapshot_path = bind(folder + '/snapshot.json')
        snap = load_snapshot(snapshot_path.parent)
        require(snap['snapshot_sha256'] == batch['digest'], 'Wrong snapshot')
        for name, expected in snap['watch'].items():
            require(expected, 'Unresolved source: ' + name)
            bind(prefix + name, expected)
        task, = [t for t in snap['tasks'] if t['workbench_task_id'] == batch['task']]
        plan = task['plan']
        ref = {k: plan[k] for k in ('scene_id', 'scene_revision')}
        frame = plan['coordinate_frame']
        require(task['state'] == 'readable' and ref == batch['scene']
                and plan['project_id'] == spec['project'] and frame == spec['frame']
                and frame['unit'] == 'm' and frame['up'] == 'Z' and frame['right_handed']
                and frame['forward'] == '-Y', 'Task, scene version or axes mismatch')
        origins = {s.get('sha256') for s in plan['sources']}
        report = read_json(bind(batch['report']))
        require(previous in origins and cad in origins and report['reopened'] is True
                and report.get('base_sha256', previous) == previous
                and report['sha256'] in snap['watch'].values(), 'Broken native lineage')
        previous = report['sha256']
        bind(batch['model'], previous)
        batches.append(dict(**ref, label=batch['label'], task=batch['task'], digest=batch['digest'],
                            model=batch['model'], sha=previous, report=batch['report']))
        sources = {src['source_id']: src['file'].get('project_ref') for src in task['sources']}

        def room(code):
            require(code in task['space_ids'] and batch['rooms'][code] in spec['rooms'], 'Unmapped room')
            return batch['rooms'][code]

        require(len(task['assets']) == len(report['assets']) and
                {a['task']['asset_id'] for a in task['assets']} == set(report['assets']),
                'Batch does not cover the native asset definitions')
        for item in task['assets']:
            c2, c3 = item['task'], item['assembly']
            require(not validate(plan, c2, c3), 'Invalid task/assembly: ' + c2['task_id'])
            key = c3['asset_id']
            actual = report['assets'][key]
            sha = actual.get('adjusted_sha256') or actual['sha256']
            source = next((f['project_ref'] for f in item['files'] if f.get('sha256') == sha), None)
            require(source and any(f['sha256'] == sha for f in c3['source_files'])
                    and c3['normalization']['matrix'] == actual['normalization'],
                    'Wrong active model or normalization: ' + key)
            bind(prefix + source, sha)
            checks = []
            for check in c3['checks']:
                evidence, photo = check.get('evidence_ref'), None
                if evidence:
                    evidence = prefix + evidence
                    path = bind(evidence)
                    if path.suffix.lower() in ('.png', '.jpg', '.jpeg'):
                        photo = resource(evidence)
                checks.append(dict(id=check['check_id'], status=check['status'], reason=check['reason'],
                                   file=evidence, photo=photo))
            references = [resource(prefix + sources[r['source_ref']]) for r in c2['references']
                          if sources.get(r['source_ref'])]
            positions = {r['instance_id']: r for r in actual['instances']}
            require(len(positions) == len(actual['instances']) == len(c3['instances']), 'Instance count mismatch')
            for ins in c3['instances']:
                name = ins['instance_id']
                placed = positions[name]
                verify_instance(ins, ref, placed, seen)
                require(ins['room_ref'] == actual['room'], 'Placement room conflict')
                rows.append(dict(id=name, asset=key, label=c2['label'], batch=idx, task=c2['task_id'],
                                 room=room(ins['room_ref']), version=c3['asset_revision']+'/'+ins['instance_revision'],
                                 bounds=placed['bounds'], placement=placed['placement'], fit=ins['fit']['matrix'],
                                 normalization=actual['normalization'], checks=checks, references=references,
                                 adoption=c3['user_review']['status'], model=mesh(sha), file=prefix + source, sha=sha))
        for extra in batch.get('native', []):
            obj = report[extra['record']]
            name, sha = obj['instance_id'], obj['native_model_sha256']
            require(name not in seen and name == extra['id'], 'Native instance conflict')
            seen.add(name)
            bind(extra['file'], sha)
            rows.append(dict(id=name, label=obj['labelling'], batch=idx, room=room(extra['space']),
                             version='原生', placement=obj['placement'], bounds=obj['bounds'], checks=[],
                             references=[], model=mesh(sha, native=True), file=extra['file'], sha=sha, adoption='unknown'))
    require(rows and sorted(seen) == sorted(report['verified_instance_ids'])
            and len(rows) == report['combined_instances'], 'Review must match the reopened scene')
    require({row['room'] for row in rows} == set(spec['rooms']), 'Review rooms must cover the registered scope')
    for row in rows:
        row['display_error_m'] = world_deviation(row, envelopes[row['model']])
    result = dict(review_version=1, project_ref=project_ref, watch=watch, media=media,
                  data=dict(label=spec['label'], project=spec['project'], rooms=spec['rooms'], layout=layout,
                            rows=rows, batches=batches, assumed=spec['frame']['scale_status'] == 'assumed'))
    result['snapshot_sha256'] = digest(result)
    return result


def build_review(project, root, output):
    result = assemble(project, root)
    conflicts = changed(result, health(result, root.resolve()))
    require(not conflicts, 'Source changed: ' + str(conflicts))
    output.mkdir(parents=True, exist_ok=False)
    with (output/'review.json').open('xb') as f:
        f.write(encoded(result))
    return load_review(output)


def load_review(output):
    record = read_json(Path(output)/'review.json')
    sha = record.pop('snapshot_sha256')
    require(record['review_version'] == 1 and digest(record) == sha, 'Review snapshot changed')
    record['snapshot_sha256'] = sha
    return record


class Review:
    """Expose only checksummed display resources, never a directory or native source."""

    def __init__(self, snapshot, root):
        self.root, self.snapshot = root, snapshot
        self.lock = threading.Condition()
        self.stamps = {}
        self.failed = {}
        self.pending = False
        self.scan(True)
        self.public = encoded(dict(**snapshot['data'], revision=snapshot['snapshot_sha256'],
                                   files=len(snapshot['watch'])))

    def scan(self, full=False):
        with self.lock:
            if not self.pending:
                self.pending = True
                self.completed = 0
                worker = threading.Thread(target=self._scan, args=(full,), daemon=True)
                worker.start()
            else:
                return
        if not full:
            # Keep a quick unchanged stamp poll from disabling the open note form.
            worker.join(timeout=0.25)

    def _scan(self, full):
        try:
            for count, (ref, sha) in enumerate(self.snapshot['watch'].items()):
                self.completed = count
                try:
                    path = local(self.root, ref)
                    stat = path.stat()
                    stamp = stat.st_size, stat.st_mtime_ns, stat.st_ino
                    if not full and self.stamps.get(ref) == stamp:
                        continue
                    valid = file_hash(path) == sha
                    self.stamps[ref] = stamp
                    problem = None if valid else '内容变化'
                except (OSError, ValueError):
                    self.stamps.pop(ref, None)
                    problem = '文件缺失或不可读'
                with self.lock:
                    if problem:
                        self.failed[ref] = problem
                    else:
                        self.failed.pop(ref, None)
        finally:
            with self.lock:
                self.pending = False
                self.completed = len(self.snapshot['watch'])
                self.lock.notify_all()

    def wait_ready(self, timeout=30):
        """A request overlapping a stamp refresh waits for its decision."""
        with self.lock:
            return self.lock.wait_for(lambda: not self.pending, timeout) and not self.failed

    def get(self, route, send):
        if route == 'data':
            return send(200, self.public, 'application/json')
        if route in ('status', 'rescan', 'refresh'):
            if route != 'status':
                self.scan(route == 'rescan')
            with self.lock:
                body = encoded(dict(pending=self.pending, failed=self.failed))
            return send(200, body, 'application/json')
        ui = ASSETS/'workbench'
        if route in ('', 'review.js', 'review.css', 'quality.js', 'quality.css', 'space.js', 'library.js', 'library.css',
                     'recheck.js', 'recheck.css', 'furniture.js', 'furniture.css', 'opening.js', 'opening.css',
                     'compare.js', 'compare.css', 'preview.js', 'preview.css', 'versions.js', 'versions.css', 'merge.js'):
            path = ui/(route or 'review.html')
        elif route == 'object-view.js':
            path = ASSETS/'delivery'/route
        elif route in ('vendor/build/three.module.js', 'vendor/build/three.core.js',
                       'vendor/examples/jsm/controls/OrbitControls.js',
                       'vendor/examples/jsm/loaders/GLTFLoader.js',
                       'vendor/examples/jsm/utils/BufferGeometryUtils.js'):
            path = ASSETS/'instance-editor'/route
        elif route.startswith('media/') and route[6:] in self.snapshot['media']:
            key = route[6:]
            ref = self.snapshot['media'][key]
            try:
                path = local(self.root, ref)
                require(path.stat().st_size <= 32*1024**2, 'Too large')
                data = path.read_bytes()
                suffix = path.suffix.lower()
                require(hashlib.sha256(data).hexdigest() == key == self.snapshot['watch'][ref], ref)
                verify_media(data, suffix)
            except (OSError, ValueError, KeyError, TypeError):
                with self.lock:
                    self.failed[ref] = '浏览资源失效'
                return send(409)
            return send(200, data, {'.png':'image/png', '.glb':'model/gltf-binary'}.get(suffix, 'image/jpeg'))
        else:
            return send(404)
        mime = {'.js':'text/javascript', '.html':'text/html', '.css':'text/css'}
        return send(200, path.read_bytes(), mime[path.suffix] + '; charset=utf-8')

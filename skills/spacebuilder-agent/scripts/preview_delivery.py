"""Build and serve versioned, local-only native and Atlas preview packages."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import math
from pathlib import Path
import re
import secrets
import shutil
import struct
import sys
from urllib.parse import unquote, urlsplit

from build_spatial_context import file_hash as sha
from scene_edit import EditStore, require, write
from workbench import ASSETS, digest, load_snapshot, local, read_json


ID = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
HASH = re.compile(r'[0-9a-f]{64}')
LIMIT = 256 * 1024**2
MIME = {
    '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
    '.glb': 'model/gltf-binary', '.mp4': 'video/mp4', '.png': 'image/png',
    '.jpg': 'image/jpeg', '.exr': 'image/x-exr',
}


def label(value):
    require(isinstance(value, str) and 0 < len(value.strip()) <= 160
            and not any(ord(c) < 32 for c in value), '需要明确的名称或版本（最多 160 字符）')
    return value.strip()


def task_binding(snapshot, task_id):
    task = next((row for row in snapshot['tasks'] if row['workbench_task_id'] == task_id), None)
    require(task is not None, '交付任务未在该工作台登记')
    plan = task['plan']
    ref = {key: plan[key] for key in ('project_id', 'scene_id', 'scene_revision')} if plan else None
    return dict(task_id=task_id, snapshot_sha256=snapshot['snapshot_sha256'], plan=ref,
                plan_sha256=snapshot['watch'].get(task.get('plan_file')))


@contextmanager
def staged(output):
    output = Path(output)
    require(ID.fullmatch(output.name), '交付目录名使用小写英文、数字和连字符')
    output.parent.mkdir(parents=True, exist_ok=True)
    lock = output.with_name('.' + output.name + '.lock')
    with lock.open('x'):
        pass
    stage = output.with_name('.' + output.name + '-' + secrets.token_hex(5))
    try:
        require(not output.exists(), '交付目录已存在，请使用新的目录')
        stage.mkdir()
        yield stage
        require(not output.exists(), '交付目录已存在，请使用新的目录')
        stage.rename(output)
    finally:
        if stage.is_dir():
            shutil.rmtree(stage)
        lock.unlink()


def copy_checked(source, destination, expected=None):
    require(0 < source.stat().st_size <= LIMIT, '文件为空或超出本地单文件预算（256 MiB）')
    checksum = expected or sha(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    require(sha(destination) == checksum, '复制期间源文件变化')
    return checksum


def glb_document(path):
    with path.open('rb') as stream:
        header = stream.read(20)
        require(len(header) == 20, 'GLB 文件头不完整')
        magic, version, length, size, chunk = struct.unpack('<4sIII4s', header)
        require((magic, version, length, chunk) == (b'glTF', 2, path.stat().st_size, b'JSON')
                and 0 < size <= min(8 * 1024**2, length - 20), 'GLB 文件结构不受支持')
        from route_plan import parse
        doc = parse(stream.read(size).decode('utf-8'))
    require(isinstance(doc, dict) and doc.get('meshes'), 'GLB 缺少网格')
    for key in ('buffers', 'images'):
        require(all(isinstance(item, dict) and
                    ('uri' not in item or isinstance(item['uri'], str) and item['uri'].startswith('data:'))
                    for item in doc.get(key, [])), 'GLB 需要自包含资源')
    return doc


def asset_header(path, role):
    if role == 'spz':
        with gzip.open(path, 'rb') as stream:
            header = stream.read(16)
        require(len(header) == 16, 'SPZ 文件头不完整')
        magic, version, points, degree, *_ = struct.unpack('<4sIIBBBB', header)
        require(magic == b'NGSP' and version in (2, 3) and 0 < points <= 4_000_000 and degree <= 3,
                '需要 gzip SPZ v2/v3，最多 400 万点、球谐阶数不超过 3')
        return {'points': points, 'spz_version': version}
    if role == 'glb':
        return {'meshes': len(glb_document(path)['meshes'])}
    with path.open('rb') as stream:
        header = stream.read(12)
    signatures = dict(video=b'ftyp', rgb=b'\xff\xd8', depth=b'\x76\x2f\x31\x01', confidence=b'\x89PNG\r\n\x1a\n')
    require((header[4:8] if role == 'video' else header[:len(signatures[role])]) == signatures[role],
            '文件头与所选格式不一致')
    return {}


def vector(values, size):
    return (isinstance(values, list) and len(values) == size
            and all(type(v) in (int, float) and math.isfinite(v) and abs(v) < 1_000_000 for v in values))


def camera_rows(path, stage):
    frames = read_json(path)['frames']
    require(isinstance(frames, list) and 0 < len(frames) <= 128, '机位数量须在 1–128 之间')
    result = []
    for index, frame in enumerate(frames):
        try:
            camera = frame['camera']
            pose, lens = camera['extrinsics'], camera['intrinsics']
            coordinates = pose['coordinateSystem']
            position, quaternion = pose['position'], pose['quaternion']
            values = [lens[k] for k in ('fx', 'fy', 'cx', 'cy', 'width', 'height')]
            require(coordinates in ('rdf', 'rub') and vector(position, 3) and vector(quaternion, 4)
                    and abs(sum(v*v for v in quaternion)-1) < .01
                    and vector(values, 6) and min(values[0], values[1], values[4], values[5]) > 0
                    and all(type(v) is int for v in values[4:]), '机位坐标或内参无效')
        except (ValueError, KeyError, TypeError):
            result.append(dict(number=index+1, status='invalid', files={}))
            continue
        references = {
            'rgb': frame.get('imageAsset'), 'depth': frame.get('depth', {}).get('depthAsset'),
            'confidence': frame.get('depth', {}).get('confidenceAsset'),
        }
        files = {}
        for role, asset in references.items():
            if not isinstance(asset, dict) or not isinstance(asset.get('path'), str):
                continue
            ref = 'cameras/' + str(index+1) + {'rgb': '.jpg', 'depth': '.exr', 'confidence': '.png'}[role]
            destination = stage / ref
            try:
                source = local(path.parent, asset['path'])
                checksum = copy_checked(source, destination)
                asset_header(destination, role)
                files[role] = dict(ref=ref, sha256=checksum)
            except (OSError, ValueError):
                destination.unlink(missing_ok=True)
        status = 'checked' if len(files) == len(references) else 'partial'
        result.append(dict(number=index+1, status=status, files=files, axes=coordinates,
                           position=position, quaternion=quaternion, intrinsics=dict(zip(
                               ('fx', 'fy', 'cx', 'cy', 'width', 'height'), values))))
    return result


def copy_ui(stage, kind, with_spark=False):
    shared = ASSETS / 'instance-editor'
    shutil.copytree(shared / 'vendor', stage / 'vendor')
    names = ('style.css', kind + '.js', 'common.js')
    for name in names:
        shutil.copyfile(ASSETS / 'delivery' / name, stage / name)
    shutil.copyfile(ASSETS / 'delivery' / (kind + '.html'), stage / 'index.html')
    if kind == 'native':
        for name in ('viewer.js', 'view-common.js', 'viewer.css'):
            shutil.copyfile(shared / name, stage / name)
    if with_spark:
        shutil.copytree(ASSETS / 'delivery/spark', stage / 'spark')


def seal_package(stage, output, binding, public, *, quality=None):
    write(stage / 'manifest.json', public)
    files = {path.relative_to(stage).as_posix(): sha(path) for path in sorted(stage.rglob('*')) if path.is_file()}
    record = dict(delivery_version='1', id=Path(output).name, binding=binding, kind=public['kind'],
                  label=public['label'], source=public['source'], files=files, quality=quality,
                  created_at=datetime.now(timezone.utc).isoformat())
    record['digest'] = digest(record)
    write(stage / 'delivery.json', record)
    return record


def build_atlas(snapshot_path, task_id, output, title, version, sources):
    binding = task_binding(load_snapshot(snapshot_path), task_id)
    with staged(output) as stage:
        items = {}
        for role, extension in [('spz', '.spz'), ('glb', '.glb'), ('video', '.mp4')]:
            ref = 'world' + extension
            if sources.get(role) is None:
                items[role] = {'status': 'missing'}
                continue
            source = Path(sources[role])
            try:
                checksum = copy_checked(source, stage / ref)
                facts = asset_header(stage / ref, role)
            except (OSError, ValueError, EOFError, TypeError):
                (stage / ref).unlink(missing_ok=True)
                items[role] = {'status': 'invalid'}
            else:
                items[role] = dict(status='checked', ref=ref, bytes=(stage/ref).stat().st_size, sha256=checksum, **facts)
        cameras = []
        camera_status = 'missing'
        if sources.get('cameras') is not None:
            try:
                cameras = camera_rows(Path(sources['cameras']), stage)
                camera_status = 'checked' if all(row['status'] == 'checked' for row in cameras) else 'partial'
            except (ValueError, OSError, TypeError, KeyError, AttributeError):
                camera_status = 'invalid'
                if (stage / 'cameras').is_dir():
                    shutil.rmtree(stage / 'cameras')
        require(cameras or any(item['status'] == 'checked' for item in items.values()), '未读到可交付的 Atlas 本地成果')
        copy_ui(stage, 'atlas', items['spz']['status'] == 'checked')
        public = dict(kind='atlas', label=label(title), source=dict(provider='World Labs Atlas', version=label(version)),
                      artifacts=items, cameras=cameras, camera_status=camera_status)
        return seal_package(stage, output, binding, public)


def states(store, revisions):
    current = store.head()
    selected = [current]
    for revision in dict.fromkeys(revisions):
        require(isinstance(revision, str) and HASH.fullmatch(revision), '需要完整方案版本')
        if revision == current['revision']:
            continue
        found = next((row for path in sorted((store.folder/'versions').glob('v*.json'))
                      if (row := read_json(path))['revision'] == revision), None)
        require(found is not None, '找不到已成功保存的备选方案')
        store.verify(found)
        selected.append(found)
    require(len(selected) <= 4, '本地预览最多包含四个实际版本')
    return selected


def tour_stations(tour, rooms):
    require(isinstance(tour, list) and len(tour) <= 12, '导览允许最多十二个预设站点')
    result = []
    for stop in tour:
        require(isinstance(stop, dict) and set(stop) == {'label', 'room', 'eye', 'target'}, '导览站点需要名称、房间、机位和目标')
        room = next((room for room in rooms if room['space_id'] == stop['room']), None)
        eye, target = stop['eye'], stop['target']
        require(room and vector(eye, 3) and vector(target, 3) and math.dist(eye, target) > .1
                and math.dist(eye[:2], target[:2]) > .05, '预设机位或朝向无效')
        points = room['boundary']
        x, y, z = eye
        inside = False
        for a, b in zip(points, points[1:] + points[:1]):
            if (a[1] > y) != (b[1] > y) and x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:
                inside = not inside
        require(inside and .8 <= z - points[0][2] <= 2.1, '预设机位需位于所属房间及有效眼高内')
        result.append(dict(stop, label=label(stop['label'])))
    return result


def review_evidence(run_path, store, state):
    if not run_path:
        return None
    from batch_preparation import image_file
    from production_run import Run
    run = Run(run_path)
    facts = run.public()
    assembly = facts['assembly']
    require(not facts['source_error'] and assembly and facts['task_id'] == state['config']['task_id']
            and facts['plan_ref'] == state['plan_ref'], '审稿回执的任务或 C1 来源不匹配')
    model_sha = state['files'][state['model']]
    base = assembly['data'].get('source_assembly', assembly['operation_id'])
    reviewed_sha = facts['jobs'][base]['outcome']['files'].get('assembly.blend')
    original_match = False
    if state['number'] == 0 and 'initial/native.json' in state['files']:
        capture = read_json(local(store.folder,'initial/native.json'))
        original_match = (reviewed_sha == store.binding['config']['model_sha256']
                          and capture['before'] == capture['state'] == state['native'])
    require(reviewed_sha and (reviewed_sha == model_sha or original_match),
            '审稿回执与本版本原生文件不匹配')
    rounds = []
    for operation, reviews in facts['reviews'].items():
        outcome = facts['jobs'][operation]['outcome']
        if operation != base and outcome['data'].get('source_assembly') != base:
            continue
        for row in reviews:
            report = row['report']
            evidence = {ref: dict(sha256=checksum, preview=image_file(run.job(operation), ref, checksum)['preview'])
                        for ref, checksum in outcome['files'].items() if ref.endswith('.png')}
            rounds.append(dict(id=operation, reviewer=report['reviewer'], scope=report['scope'],
                               total=row['total'], accepted=row['accepted'], checks=outcome['data']['checks'],
                               scores=report['scores'], issues=report['issues'],
                               evidence=evidence))
    return dict(model_sha256=model_sha, reviewed_sha256=reviewed_sha,
                standard_sha256=facts['standard_sha256'], rounds=rounds)


def build_native(snapshot_path, store, output, revisions=(), tour=(), run_path=None):
    store.originals()
    versions = states(store, revisions)
    current = versions[0]
    binding = task_binding(load_snapshot(snapshot_path), current['config']['task_id'])
    require(binding['plan'] == current['plan_ref'] and
            binding['plan_sha256'] == store.binding['inputs'][current['config']['plan']],
            '交付版本不属于该工作台的 C1')
    plan = read_json(local(store.root, current['config']['plan']))
    rooms = [dict(space_id=row['space_id'], label=row['label'], boundary=row['boundary'])
             for row in plan['spaces'] if len(row.get('boundary') or []) >= 3
             and all(vector(p, 3) for p in row['boundary'])]
    elements = {row['element_id']: row['kind'] for row in plan['elements']}
    quality = review_evidence(run_path, store, current)
    public = dict(kind='native', label=current['config']['label'], source=dict(version=current['revision']),
                  rooms=rooms, tour=tour_stations(list(tour), rooms), variants=[])
    with staged(output) as stage:
        copy_ui(stage, 'native')
        for state in versions:
            source = local(store.folder, state['glb'])
            ref = 'scenes/' + state['revision'] + '.glb'
            doc = glb_document(source)
            verified = copy_checked(source, stage / ref, state['files'][state['glb']])
            manifest = read_json(source.parent / 'preview/manifest.json')
            require(manifest['revision'] == state['revision'] and verified == manifest['model_sha256'],
                    'GLB 监测摘要或预览清单与真实版本不符')
            layers = {node.get('extras',{}).get('spacebuilder_id'): elements[node['extras']['spacebuilder_id']]
                      for node in doc.get('nodes', []) if node.get('extras', {}).get('spacebuilder_id') in elements}
            public['variants'].append(dict(manifest, model=ref, layers=layers, number=state['number']))
        store.originals()
        require(store.head()['revision'] == current['revision'], '打包期间当前版本已变化')
        return seal_package(stage, output, binding, public, quality=quality)


def open_package(folder):
    folder = Path(folder)
    record = read_json(local(folder, 'delivery.json'))
    checksum = record.pop('digest', None)
    require(record.get('delivery_version') == '1' and record.get('id') == folder.name
            and record.get('kind') in ('native', 'atlas', 'stills', 'walkthrough', 'atlas-chisel-input',
                                       'atlas-chisel-result', 'atlas-walkthrough')
            and checksum == digest(record), '交付记录已改变')
    require(isinstance(record.get('files'), dict) and {'manifest.json', 'index.html'} <= record['files'].keys(),
            '交付记录缺少入口')
    record['digest'] = checksum
    return record


def inventory(root, snapshot):
    root = Path(root)
    for folder in sorted(root.iterdir()):
        if not ID.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        try:
            record = open_package(folder)
            if record['binding'] == task_binding(snapshot, record['binding']['task_id']):
                yield folder, record
        except (OSError, ValueError, TypeError, KeyError):
            continue


def serve_member(handler, folder, record, ref):
    """Serve only sealed members, including browser byte-range requests for MP4."""
    ref = unquote(ref) or 'index.html'
    if ref not in record['files']:
        handler.send_error(404)
        return
    with local(folder, ref).open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == record['files'][ref], '交付文件已改变')
        size = stream.tell()
        start, end = 0, size-1
        requested = handler.headers.get('Range')
        if requested:
            match = re.fullmatch(r'bytes=([0-9]{1,12})-([0-9]{0,12})', requested)
            if match:
                start = int(match[1])
                end = min(end, int(match[2])) if match[2] else end
            if not match or start > end:
                handler.send_response(416)
                handler.send_header('Content-Range', f'bytes */{size}')
                handler.send_header('Content-Length', '0')
                handler.end_headers()
                return
        left = end-start+1
        handler.send_response(206 if requested else 200)
        handler.send_header('Content-Type', MIME.get(Path(ref).suffix, 'application/octet-stream'))
        handler.send_header('Content-Length', str(left))
        handler.send_header('Accept-Ranges', 'bytes')
        if requested:
            handler.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        handler.send_header('Cache-Control', 'no-store')
        handler.send_header('X-Content-Type-Options', 'nosniff')
        handler.send_header('Referrer-Policy', 'no-referrer')
        handler.send_header('Content-Security-Policy', "frame-ancestors 'none'")
        handler.end_headers()
        stream.seek(start)
        while left and handler.command != 'HEAD':
            data = stream.read(min(left, 1 << 20))
            if not data:
                break
            handler.wfile.write(data)
            left -= len(data)


def standalone(folder, port):
    record = open_package(folder)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
                return self.send_error(403)
            try:
                serve_member(self, folder, record, urlsplit(self.path).path.lstrip('/'))
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (OSError, ValueError):
                self.send_error(409, 'Delivery member missing or changed')

        do_HEAD = do_GET

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('native', 'atlas'):
        child = commands.add_parser(name)
        child.add_argument('snapshot', type=Path)
        child.add_argument('output', type=Path)
    native = commands.choices['native']
    native.add_argument('--edit-store', type=Path, required=True)
    native.add_argument('--blender', type=Path, required=True)
    native.add_argument('--variant', action='append', default=[])
    native.add_argument('--tour', type=Path)
    native.add_argument('--production-run', type=Path)
    atlas = commands.choices['atlas']
    for name in ('task', 'label', 'version'):
        atlas.add_argument('--' + name, required=True)
    for name in ('spz', 'glb', 'cameras', 'video'):
        atlas.add_argument('--' + name, type=Path)
    serve = commands.add_parser('serve')
    serve.add_argument('output', type=Path)
    serve.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    try:
        if args.command == 'native':
            build_native(args.snapshot, EditStore(args.edit_store, args.blender), args.output, args.variant,
                         read_json(args.tour) if args.tour else (), args.production_run)
        elif args.command == 'atlas':
            build_atlas(args.snapshot, args.task, args.output, args.label, args.version, vars(args))
        else:
            with standalone(args.output, args.port) as server:
                print(f'http://127.0.0.1:{server.server_port}/', flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

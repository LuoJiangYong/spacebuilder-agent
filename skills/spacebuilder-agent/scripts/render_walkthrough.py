"""Freeze, sample, render, recheck and deliver one native indoor walkthrough."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from fractions import Fraction
import json
import math
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

from preview_delivery import copy_checked, label, seal_package, sha, staged, task_binding
from production_run import seal, sealed
from render_stills import image_record
from scene_edit import EditStore, native, require, schema, write, writer_lock
from walkthrough_path import minimum_aim, pose, sample_frames
from workbench import ASSETS, health, load_snapshot, local, read_json

CHUNK = 24


def source_of(state):
    return dict(revision=state['revision'], model=state['model'], sha256=state['files'][state['model']])


def current_task(snapshot, root, task_id):
    task = next(row for row in snapshot['tasks'] if row['workbench_task_id'] == task_id)
    input_health = health(snapshot, root)['files']
    require(all(input_health[ref]['status'] == 'unchanged' for ref in task['input_refs']), '工作台任务资料已变化')
    return task


def check_motion(plan):
    require(isinstance(plan, dict), '漫游说明必须为 JSON 对象')
    json.dumps(plan, allow_nan=False)
    schema('walkthrough-render.schema.json', plan)
    label(plan['label'])
    stops = plan['stops']
    recipe = plan['recipe']
    counts = [plan['fps'], plan['frames'], recipe['width'], recipe['height'], recipe['samples'], recipe['seed'],
              *(p['frame'] for p in stops)]
    require(all(type(value) is int for value in counts), '帧数、帧率、尺寸和采样计数须为整数')
    require(stops[0]['frame'] == 1 and stops[-1]['frame'] == plan['frames']
            and all(a['frame'] < b['frame'] for a, b in zip(stops, stops[1:])),
            '机位帧号必须从 1 严格递增至末帧')
    require(sum(math.dist(a['eye'], b['eye']) for a, b in zip(stops, stops[1:])) >= .1
            and all(minimum_aim(a, b) > .05 for a, b in zip(stops, stops[1:])),
            '需要实际移动及连续、非竖直的朝向')
    require(all(light['eye'] != light['target'] for light in recipe['lights']), '布光位置与目标不能相同')


def prepare(plan, state, task):
    check_motion(plan)
    require('tour' not in plan, '跨空间路线需使用整屋拍摄任务')
    require(plan['recipe']['width'] == 640, '单任务漫游使用 640 × 480')
    room = next((r for r in task['plan']['spaces'] if r['space_id'] == plan['room'] and
                 r['space_id'] in task['space_ids']), None)
    points = (room or {}).get('boundary') or []
    require(len(points) == 4 and all(len(p) == 3 for p in points), '只接受任务 C1 的单个水平矩形房间')
    xs, ys, zs = (sorted({p[i] for p in points}) for i in range(3))
    require(len({tuple(p) for p in points}) == 4 and len(xs) == len(ys) == 2 and len(zs) == 1 and
            all(sum(x != y for x, y in zip(a, b)) == 1 for a, b in zip(points, points[1:] + points[:1])),
            '只接受任务 C1 的单个水平矩形房间')
    by_id = {row['instance_id']: row['room_ref'] for row in state['native']['instances']}
    require(all(by_id.get(subject) == plan['room'] for subject in plan['subjects']), '漫游主体不属于对应房间')
    return [[xs[0], ys[0], zs[0]], [xs[1], ys[1], zs[0]]]


def initialise(snapshot_path, edit_store, blender, specification, folder):
    store = EditStore(edit_store, blender)
    store.originals()
    state = store.head()
    snapshot_path = Path(snapshot_path).resolve()
    snapshot = load_snapshot(snapshot_path)
    task_id = state['config']['task_id']
    binding = task_binding(snapshot, task_id)
    require(binding['plan'] == state['plan_ref']
            and binding['plan_sha256'] == store.binding['inputs'][state['config']['plan']],
            '漫游任务与当前 C1 来源不一致')
    task = current_task(snapshot, store.root, task_id)
    plan = read_json(Path(specification))
    bounds = prepare(plan, state, task)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    lock = read_json(ASSETS/'blender-lock.json')
    return seal(folder/'walkthrough-run.json', dict(walkthrough_run_version='1', edit_store=str(store.folder),
                snapshot=str(snapshot_path), binding=binding, plan=plan, bounds=bounds,
                source=source_of(state), blender={k: lock[k] for k in ('version', 'build')}), 'run_sha256')


def process(args, output, log, timeout=180):
    try:
        result = subprocess.run([str(a) for a in args], capture_output=True, timeout=timeout,
                                encoding='utf-8', errors='replace')
    except subprocess.TimeoutExpired as exc:
        (output/log).write_text(f'Process timed out ({timeout} s).\n', encoding='utf-8')
        raise ValueError('媒体处理超时，保留本次尝试') from exc
    (output/log).write_text(result.stdout + result.stderr, encoding='utf-8')
    require(result.returncode == 0, f'媒体处理失败：{log}。请查看同一次尝试的日志。')
    return result.stdout


def timeline(proof, plan):
    streams = proof['streams']
    require(len(streams) == 1 and streams[0]['codec_type'] == 'video', '只支持单视频轨道')
    stream = streams[0]
    rate, count = plan['fps'], plan['frames']
    duration = Fraction(count, rate)
    require(stream['codec_name'] == 'h264' and stream['pix_fmt'] == 'yuv420p'
            and stream['width'] == plan['recipe']['width'] and stream['height'] == plan['recipe']['height']
            and Fraction(stream['avg_frame_rate']) == rate and Fraction(stream['r_frame_rate']) == rate,
            'MP4 视频轨的编码、像素或帧率不匹配')
    unit = Fraction(stream['time_base'])
    require(unit * int(stream['duration_ts']) == duration and len(proof['frames']) == count
            and all(unit * int(row['best_effort_timestamp']) == Fraction(i, rate)
                    for i, row in enumerate(proof['frames'])), 'MP4 解出的帧数、连续时间戳或时长不匹配')
    return dict(codec='h264', pixel_format='yuv420p', width=stream['width'], height=stream['height'],
                frames=count, fps=rate, duration_s=float(duration), audio=False)


def verify_media(file, plan, output, ffmpeg, ffprobe):
    checksum = sha(file)
    raw = process([ffprobe, '-v', 'error', '-show_streams', '-show_frames',
                   '-show_entries', 'stream=codec_name,codec_type,pix_fmt,width,height,r_frame_rate,avg_frame_rate,time_base,duration_ts:frame=best_effort_timestamp',
                   '-of', 'json', file], output, 'probe.json')
    details = timeline(json.loads(raw), plan)
    process([ffmpeg, '-nostdin', '-v', 'error', '-xerror', '-err_detect', 'explode',
             '-i', file, '-map', '0:v:0', '-f', 'null', '-'], output, 'decode.log')
    require(sha(file) == checksum, '完整解码期间文件已变化')
    return dict(**details, sha256=checksum, bytes=file.stat().st_size, full_decode='passed')


class Walkthrough:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.definition = sealed(self.folder/'walkthrough-run.json', 'run_sha256')
        self.project = self.definition['walkthrough_run_version'] == 'project-1'
        require(self.project or self.definition['walkthrough_run_version'] == '1', '漫游记录版本不受支持')
        self.plan = self.definition['plan']
        self.samples = sample_frames(self.plan['frames'])

    def active(self, blender):
        if self.project:
            from project_walkthrough import active
            return active(self, blender)
        store = EditStore(self.definition['edit_store'], blender)
        store.originals()
        state = store.head()
        require(source_of(state) == self.definition['source'], '原生版本已变化，请从当前源另建漫游任务')
        snapshot = load_snapshot(self.definition['snapshot'])
        require(task_binding(snapshot, state['config']['task_id']) == self.definition['binding'], '工作台来源已变化')
        current_task(snapshot, store.root, state['config']['task_id'])
        return state, local(store.folder, state['model'])

    def rel(self, path):
        return path.relative_to(self.folder).as_posix()

    def receipt(self, name, *, index_only=False):
        path = self.folder/(name+'.json')
        if not path.is_file():
            return None
        record = sealed(path, 'receipt_sha256')
        require(record['run_sha256'] == self.definition['run_sha256'] and record['stage'] == name,
                '漫游成果来源不一致')
        if not index_only:
            for ref, checksum in record['files'].items():
                require(sha(local(self.folder, ref)) == checksum, '漫游已完成文件已变化: '+ref)
        return record

    def attempt(self, stage):
        path = self.folder/'attempts'/(stage+'-'+secrets.token_hex(6))
        path.parent.mkdir(exist_ok=True)
        return path

    def complete(self, stage, attempt, **data):
        files = {self.rel(f): sha(f) for f in sorted(attempt.glob('*')) if f.is_file()}
        return seal(self.folder/(stage+'.json'), dict(stage=stage, run_sha256=self.definition['run_sha256'],
                    files=files, **data), 'receipt_sha256')

    def failed(self, stage, attempt, exc):
        attempt.mkdir(exist_ok=True)
        native_report = attempt/'native.json'
        report = read_json(native_report) if native_report.is_file() else {}
        route = report.get('route')
        seal(attempt/'failure.json', dict(stage=stage, at=datetime.now(timezone.utc).isoformat(),
             run_sha256=self.definition['run_sha256'], reason=str(exc)[:2000],
             framing_audit=report.get('framing_audit'),
             route=route if route and route['status'] != 'passed' else None), 'failure_sha256')

    def failures(self):
        result = [sealed(path, 'failure_sha256') for path in sorted((self.folder/'attempts').glob('*/failure.json'))]
        require(all(row['run_sha256'] == self.definition['run_sha256'] for row in result), '失败记录来源不一致')
        return result

    def recover_stage(self, stage, recover):
        require(recover or not any(f['stage'] == stage for f in self.failures()),
                '已有失败尝试，核对原任务后用 --recover 接续')

    def raster(self, stage, attempt, blender, state, model, frames, timeout, *, percent, samples, reference=None):
        worker = 'blender_project_walkthrough.py' if self.project else 'blender_walkthrough.py'
        result = native(blender, model, state['config'], stage, attempt, worker=worker,
                        expected=state['native'], plan=self.plan, bounds=self.definition['bounds'],
                        lock=self.definition['blender'], frames=frames, percent=percent, samples=samples, timeout=timeout)
        route = result['route']
        require(route['status'] == 'passed', '路线净空未通过，请查看原生障碍记录并另建修正路线')
        if self.project:
            from project_walkthrough import check_capture
            check_capture(self, result, state, reference)
            from project_stills import clean_png
            for path in attempt.glob('*.png'):
                clean_png(path)
        for field in ('route', 'native_state_sha256', 'contacts', 'blender', 'build', 'scene_frame', 'source_capture'):
            require(reference is None or reference[field] == result[field], '独立重开时原生读数不一致：'+field)
        audit = result['framing_audit']
        require(audit['checked'] == (self.plan['frames'] if stage == 'sample' else len(frames)),
                '未完整核对请求范围的构图')
        require(not audit['cropped_frames'],
                '漫游主体超出画幅，另建修正路线。失败帧：'+ '、'.join(map(str,audit['cropped_frames'])))
        require([row['pose'] for row in result['frames']] == [pose(self.plan['stops'], n) for n in frames],
                'Blender 读出的机位帧与冻结路线不一致')
        require(all(row['framing']['status'] == 'passed' for row in result['frames']), '漫游主体超出画幅')
        for row in result['frames']:
            image = image_record(attempt, row)
            require((image['width'], image['height'], image['samples']) ==
                    (self.plan['recipe']['width']*percent//100, self.plan['recipe']['height']*percent//100, samples),
                    '帧尺寸或采样数与请求不一致')
            row.update(sha256=image['sha256'], ref=self.rel(local(attempt, image['ref'])))
        return result

    def sample(self, blender, timeout, recover):
        state, model = self.active(blender)
        previous = self.receipt('sample')
        if previous:
            return previous
        self.recover_stage('sample', recover)
        attempt = self.attempt('sample')
        try:
            result = self.raster('sample', attempt, blender, state, model, self.samples, timeout, percent=50, samples=8)
            self.active(blender)
            return self.complete('sample', attempt, native=result)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.failed('sample', attempt, exc)
            raise

    def chunks(self):
        for start in range(1, self.plan['frames']+1, CHUNK):
            yield f'chunk-{start:04d}', list(range(start, min(start+CHUNK, self.plan['frames']+1)))

    def render(self, blender, ffmpeg, ffprobe, timeout, recover, workers=1):
        require(not self.project or workers == 1, '整屋漫游按单进程顺序出片')
        state, model = self.active(blender)
        sampled = self.receipt('sample')
        require(sampled, '先完成首、中、尾样张及实际净空检查')
        previous = self.receipt('render')
        if previous:
            return previous
        self.recover_stage('encode', recover)
        found = [(name, frames, self.receipt(name)) for name, frames in self.chunks()]
        pending = [(name, frames) for name, frames, ready in found if not ready]
        for name, _ in pending:
            self.recover_stage(name, recover)

        def create_chunk(item):
            name, frames = item
            self.active(blender)
            attempt = self.attempt(name)
            try:
                result = self.raster(name, attempt, blender, state, model, frames, timeout, percent=100,
                                     samples=self.plan['recipe']['samples'], reference=sampled['native'])
                self.active(blender)
                return name, self.complete(name, attempt, native=result)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                self.failed(name, attempt, exc)
                raise
        if workers == 1:
            rendered = dict(map(create_chunk, pending))
        else:
            # Each process owns its attempt directory; the run lock still
            # excludes other writers. Only completed receipts enter the encoder.
            with ThreadPoolExecutor(max_workers=workers) as executor:
                rendered = dict(executor.map(create_chunk, pending))
        results = [row for name, _, ready in found for row in (ready or rendered[name])['native']['frames']]
        reused = [name for name, _, ready in found if ready]
        require([row['pose']['frame'] for row in results] == list(range(1, self.plan['frames']+1)), '正式帧有漏号或重复')
        attempt = self.attempt('encode')
        attempt.mkdir()
        try:
            media = attempt/'walkthrough.mp4'
            with staged_frames(attempt, self.folder, results) as inputs:
                process([ffmpeg, '-nostdin', '-v', 'error', '-n', '-framerate', self.plan['fps'],
                         '-start_number', 1, '-i', inputs/'frame-%04d.png', '-frames:v', self.plan['frames'],
                         '-an', '-c:v', 'libx264', '-crf', 18, '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                         media], attempt, 'encode.log')
            details = verify_media(media, self.plan, attempt, ffmpeg, ffprobe)
            self.active(blender)
            return self.complete('render', attempt, media=dict(ref=self.rel(media), **details),
                                 frames=results, reused_chunks=reused)
        except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError) as exc:
            self.failed('encode', attempt, exc)
            raise

    def recheck(self, blender, ffmpeg, ffprobe, timeout, recover):
        state, model = self.active(blender)
        sampled, rendered = self.receipt('sample'), self.receipt('render')
        require(sampled and rendered, '先完成正式渲染和编码')
        previous = self.receipt('recheck')
        if previous:
            return previous
        self.recover_stage('recheck', recover)
        attempt = self.attempt('recheck')
        try:
            result = self.raster('recheck', attempt, blender, state, model, self.samples, timeout, percent=100,
                                 samples=self.plan['recipe']['samples'], reference=sampled['native'])
            for row in result['frames']:
                prior = rendered['frames'][row['pose']['frame']-1]
                require(all(row[k] == prior[k] for k in ('pose', 'framing', 'pixel_sha256')), '独立重开导出的像素或构图不一致')
            media = local(self.folder, rendered['media']['ref'])
            details = verify_media(media, self.plan, attempt, ffmpeg, ffprobe)
            require(dict(ref=rendered['media']['ref'], **details) == rendered['media'], '独立全片解码读数不一致')
            self.active(blender)
            return self.complete('recheck', attempt, native=result, media=details)
        except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError) as exc:
            self.failed('recheck', attempt, exc)
            raise

    def status(self):
        receipts = [name for name, _ in self.chunks() if self.receipt(name)]
        return dict(source=self.definition['source'], sample=bool(self.receipt('sample')), chunks=receipts,
                    render=bool(self.receipt('render')), recheck=bool(self.receipt('recheck')), failures=self.failures())

    def package(self, output):
        if self.project:
            from project_walkthrough import package
            return package(self, output)
        sampled, rendered, checked = (self.receipt(name) for name in ('sample', 'render', 'recheck'))
        require(sampled and rendered and checked, '打包前需要独立原生重开和全片解码')
        self.active(Path('blender'))  # No executable is opened when checking source hashes.
        for name, _ in self.chunks():
            require(self.receipt(name), '缺少已封存的原生帧段')
        source, spec = self.definition['source'], self.plan
        with staged(output) as stage:
            media = dict(rendered['media'], ref='walkthrough.mp4')
            copy_checked(local(self.folder, rendered['media']['ref']), stage/media['ref'], media['sha256'])
            frames = []
            for image in sampled['native']['frames']:
                ref = f'samples/frame-{image["pose"]["frame"]:04d}.png'
                copy_checked(local(self.folder, image['ref']), stage/ref, image['sha256'])
                frames.append(dict(image, ref=ref))
            for name in ('walkthrough.js', 'style.css', 'common.js'):
                shutil.copyfile(ASSETS/'delivery'/name, stage/name)
            shutil.copyfile(ASSETS/'delivery/walkthrough.html', stage/'index.html')
            native_check = sampled['native']
            failures = self.failures()
            proof = dict(route=native_check['route'], blender=native_check['blender'], build=native_check['build'],
                         native_state_sha256=native_check['native_state_sha256'], source_capture=native_check['source_capture'],
                         contacts=native_check['contacts'], rechecked_frames=self.samples, framing_audit=native_check['framing_audit'],
                         frames=[{k: row[k] for k in ('pose', 'pixel_sha256', 'sha256')} for row in rendered['frames']],
                         failed_attempts=[{k: f[k] for k in ('stage', 'at', 'failure_sha256')} for f in failures],
                         reused_chunks=rendered['reused_chunks'])
            write(stage/'evidence.json', proof)
            document = dict(kind='walkthrough', label=spec['label'], source=dict(provider='Blender',
                            version=source['revision'], model_sha256=source['sha256']),
                            room=spec['room'], recipe=spec['recipe'], stops=spec['stops'], samples=frames,
                            media=media, route=native_check['route'], blender=proof['blender'], build=proof['build'],
                            evidence='evidence.json', rechecked_frames=self.samples, failed_attempts=proof['failed_attempts'],
                            reused_chunks=rendered['reused_chunks'])
            return seal_package(stage, output, self.definition['binding'], document)


@contextmanager
def staged_frames(attempt, root, rows):
    folder = attempt/'encode-input'
    folder.mkdir()
    try:
        for row in rows:
            name = f'frame-{row["pose"]["frame"]:04d}.png'
            copy_checked(local(root, row['ref']), folder/name, row['sha256'])
        yield folder
    finally:
        shutil.rmtree(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('snapshot', type=Path)
    init.add_argument('spec', type=Path)
    init.add_argument('run', type=Path)
    init.add_argument('--edit-store', type=Path, required=True)
    init.add_argument('--blender', type=Path, required=True)
    project = commands.add_parser('init-project')
    project.add_argument('stills', type=Path)
    project.add_argument('spec', type=Path)
    project.add_argument('run', type=Path)
    project.add_argument('--view', required=True)
    project.add_argument('--blender', type=Path, required=True)
    for phase in ('sample', 'render', 'recheck'):
        command = commands.add_parser(phase)
        command.add_argument('run', type=Path)
        command.add_argument('--blender', type=Path, required=True)
        command.add_argument('--timeout', type=int, choices=range(1, 1801), default=600, metavar='1–1800')
        command.add_argument('--recover', action='store_true')
        if phase != 'sample':
            command.add_argument('--ffmpeg', default='ffmpeg')
            command.add_argument('--ffprobe', default='ffprobe')
        if phase == 'render':
            command.add_argument('--workers', type=int, choices=(1, 2, 3), default=1,
                                 help='Independent frame chunks rendered at the same time; each uses six CPU threads')
    commands.add_parser('status').add_argument('run', type=Path)
    pack = commands.add_parser('pack')
    pack.add_argument('run', type=Path)
    pack.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'init-project':
            from project_walkthrough import initialise as from_stills
            result = from_stills(args)
        elif args.command == 'init':
            result = initialise(args.snapshot, args.edit_store, args.blender, args.spec, args.run)
        else:
            run = Walkthrough(args.run)
            if args.command == 'status':
                result = run.status()
            elif args.command == 'pack':
                result = run.package(args.output)
            else:
                with writer_lock(run.folder, args.recover):
                    if args.command == 'sample':
                        run.sample(args.blender, args.timeout, args.recover)
                    elif args.command == 'render':
                        run.render(args.blender, args.ffmpeg, args.ffprobe, args.timeout, args.recover, args.workers)
                    else:
                        run.recheck(args.blender, args.ffmpeg, args.ffprobe, args.timeout, args.recover)
                result = run.status()
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

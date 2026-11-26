"""Bind one Hi3D MCP job to a frozen C2, then recover its original GLB into C3."""
import argparse
from datetime import datetime
import hashlib
from pathlib import Path
import re
import secrets
import struct
import subprocess
import sys
from urllib.error import URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from batch_preparation import HI3D_SERVICE, PreparationStore, copy_evidence, image_file, validate_bundle
from build_spatial_context import digest as context_digest, file_hash, plan_ref, task_ref
from production_run import HERE, RunJournal, seal, utc, write
from receive_asset import receive
from route_plan import RouteStore, parse, require
from validate_contracts import validate
from workbench import digest, encoded, load_snapshot, local, read_json


MAX_GLB = 256 * 1024 * 1024
TERMINAL = {'success', 'failed', 'cancelled'}
REQUEST = dict(version='v3.0', model_type='high_quality', generation_type='model_with_texture',
               pbr=True, license='private')


def provider_id(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,200}', value), '服务回执标识不符')
    return value


def trace(data):
    return {name: provider_id(data[name]) for name in ('request_id', 'trace_id') if data.get(name)}


def expiry(data):
    raw = data.get('expires_at')
    if raw is None:
        return None
    require(isinstance(raw, str), '服务有效期格式不符')
    value = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    require(value.tzinfo is not None, '服务有效期缺时区')
    return value


def active_quote(quote, now):
    return quote is not None and (expiry(quote) is None or now < expiry(quote))


def tool(name, **arguments):
    return dict(tool='mcp__hi3d__' + name, arguments=arguments)


def provider_url(value, *, download=False):
    require(isinstance(value, str) and 0 < len(value) <= 8192
            and all(ord(c) > 32 for c in value) and '\\' not in value, '服务链接格式不符')
    url = urlsplit(value)
    host = url.hostname or ''
    sites = ('hi3d.ai', 'hi3d.cn', 'hitem3d.ai')
    allowed = any(host == domain or host.endswith('.' + domain) for domain in sites)
    if download:
        allowed |= host == 'hitem3dstatic.zaohaowu.net' or bool(
            re.fullmatch(r'mm-[a-z0-9-]+\.tos-[a-z0-9-]+\.volces\.com', host))
    require(url.scheme == 'https' and url.username is None and url.password is None
            and url.port in (None, 443) and allowed and not url.fragment, '服务链接域名或协议不在适配范围')
    if download:
        return value
    return urlunsplit(('https', host, url.path, '', ''))


class AssetRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        provider_url(newurl, download=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def glb_document(path):
    """Read the actual GLB container and accept embedded model/texture data only."""
    length = path.stat().st_size
    require(20 < length <= MAX_GLB, 'GLB 文件大小超出本地读取范围')
    with path.open('rb') as stream:
        magic, version, size = struct.unpack('<4sII', stream.read(12))
        require(magic == b'glTF' and version == 2 and size == length, 'GLB 文件头或长度不符')
        chunk, kind = struct.unpack('<I4s', stream.read(8))
        require(kind == b'JSON' and 0 < chunk <= min(length - 20, 16 * 1024 * 1024)
                and chunk % 4 == 0, 'GLB JSON 区块不符')
        doc = parse(stream.read(chunk).decode('utf-8'))
        require(isinstance(doc, dict) and isinstance(doc.get('asset'), dict)
                and doc['asset'].get('version') == '2.0', 'GLB 资产版本不符')
        while stream.tell() < length:
            head = stream.read(8)
            require(len(head) == 8, 'GLB 区块头不完整')
            count, _kind = struct.unpack('<I4s', head)
            require(count <= length - stream.tell() and count % 4 == 0, 'GLB 区块长度不符')
            stream.seek(count, 1)
    for section in ('buffers', 'images'):
        entries = doc.get(section, [])
        require(isinstance(entries, list) and all(isinstance(entry, dict) for entry in entries), 'GLB 依赖清单不符')
        for entry in entries:
            uri = entry.get('uri')
            require(uri is None or isinstance(uri, str) and uri.startswith('data:'), 'GLB 依赖外部文件')
    require(bool(doc.get('meshes')), 'GLB 无模型网格')
    return doc


def fetch_glb(url, path):
    provider_url(url, download=True)
    try:
        opener = build_opener(AssetRedirects())
        with opener.open(Request(url, headers={'User-Agent': 'spacebuilder-agent/Hi3D'}), timeout=30) as response:
            provider_url(response.geturl(), download=True)
            require(response.status == 200, 'GLB 下载响应不完整')
            size = response.headers.get('Content-Length')
            require(size is None or size.isdecimal() and 0 < int(size) <= MAX_GLB, '下载声明大小超限')
            count = 0
            with path.open('xb') as output:
                while data := response.read(1024 * 1024):
                    count += len(data)
                    require(count <= MAX_GLB, '下载模型超出本地读取范围')
                    output.write(data)
    except (OSError, URLError) as exc:
        raise ValueError('GLB 下载失败，可查询原任务刷新链接') from exc
    glb_document(path)


def frozen_source(snapshot_path, root, route_store, workbench_task, package_id):
    snapshot = load_snapshot(snapshot_path)
    preparation = PreparationStore(RouteStore(snapshot, root, route_store))
    prepared = preparation.readback(workbench_task, package_id)
    folder = Path(prepared['folder'])
    manifest, plan, tasks = validate_bundle(folder)
    return snapshot, prepared['current'], folder, manifest, plan, tasks


def input_image(folder, manifest, plan, task):
    item = next((e for e in manifest['tasks'] if e['task_digest'] == context_digest(task)), None)
    require(item is not None, '执行任务缺少冻结清单绑定')
    require(task['production'].get('service') == HI3D_SERVICE and task['production']['route'] == 'auto_service'
            and task['production']['status'] == 'planned', '请选择冻结的 Hi3D MCP 待生产任务')
    require(len(item['observations']) == len(task['references']) == 1, 'Hi3D MCP 单图执行需要一张已采用参考')
    observation, reference = item['observations'][0], task['references'][0]
    source = next(s for s in plan['sources'] if s['source_id'] == reference['source_ref'])
    ref = 'project/' + source['local_ref']
    sha = observation['sha256']
    require(reference['status'] == 'checked' and sha == source['sha256'] == manifest['files'][ref],
            '冻结参考的采用、文件与摘要不符')
    image_file(folder, ref, sha)
    return local(folder, ref), sha


def initialise(snapshot_path, root, route_store, workbench_task, package_id, asset_task, output, prompt=''):
    snapshot_path, root, route_store = [Path(p).resolve(strict=True) for p in (snapshot_path, root, route_store)]
    snapshot, current, folder, manifest, plan, tasks = frozen_source(snapshot_path, root, route_store, workbench_task, package_id)
    require(current, '请先冻结当前生产准备')
    task = next((t for t in tasks if t['task_id'] == asset_task), None)
    require(task is not None, '资产任务超出冻结范围')
    source, sha = input_image(folder, manifest, plan, task)
    require(isinstance(prompt, str) and len(prompt) <= 1000, '生成描述超出本地绑定范围')
    output = Path(output).resolve()
    require(not output.exists() and not output.is_relative_to(root) and not output.is_relative_to(route_store),
            '使用独立的新服务执行目录')
    output.mkdir(parents=True, exist_ok=False)
    ref = 'reference' + source.suffix.lower()
    copy_evidence(source, output / ref, sha)
    seal(output / 'run.json', dict(run_version='1', kind='hi3d_mcp', task_id=workbench_task,
         snapshot=str(snapshot_path), snapshot_sha256=snapshot['snapshot_sha256'], project_root=str(root),
         route_store=str(route_store), package_id=package_id, manifest_sha256=manifest['manifest_sha256'],
         plan_ref=plan_ref(plan), task_ref=task_ref(task), task_sha256=context_digest(task),
         asset_id=task['asset_id'], label=task['label'], reference=dict(file_ref=ref, sha256=sha),
         request=dict(REQUEST, prompt=prompt), created_at=utc().isoformat()), 'run_sha256')
    return Hi3DJob(output).public()


def observation(data):
    original = data.get('status')
    states = {'submitted': 'queued', 'pending': 'queued', 'queued': 'queued', 'waiting': 'queued',
              'running': 'running', 'processing': 'running',
              'success': 'success', 'succeeded': 'success', 'completed': 'success',
              'failed': 'failed', 'cancelled': 'cancelled', 'canceled': 'cancelled'}
    require(isinstance(original, str) and len(original) < 40, '服务任务状态缺失')
    require(data.get('task_type') in (None, 'model3d'), '服务回执不是原 3D 任务类型')
    result = dict(task_id=provider_id(data['task_id']), status=states.get(original, 'unknown'),
                  provider_status=original, **trace(data))
    if data.get('task_type'):
        result['task_type'] = data['task_type']
    if isinstance(data.get('stage'), str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', data['stage']):
        result['stage'] = data['stage']
    for key, upper in (('progress', 100), ('actual_points', 1000000), ('next_poll_after', 3600)):
        number = data.get(key)
        if type(number) in (int, float) and 0 <= number <= upper:
            result[key] = number
    if data.get('model_page_url'):
        try:
            result['model_page_url'] = provider_url(data['model_page_url'])
        except ValueError:
            pass
    return result


class Hi3DJob(RunJournal):
    def __init__(self, directory):
        super().__init__(directory)
        require(self.definition['run_version'] == '1' and self.definition['kind'] == 'hi3d_mcp', '不支持的 Hi3D 执行记录')
        self.project_root = Path(self.definition['project_root'])

    def sources(self):
        binding = self.definition
        snapshot, current, folder, manifest, plan, tasks = frozen_source(
            Path(binding['snapshot']), self.project_root, Path(binding['route_store']),
            binding['task_id'], binding['package_id'])
        require(snapshot['snapshot_sha256'] == binding['snapshot_sha256']
                and manifest['manifest_sha256'] == binding['manifest_sha256'], '冻结任务包或快照内容变化')
        task = next((t for t in tasks if task_ref(t) == binding['task_ref']), None)
        require(task and context_digest(task) == binding['task_sha256'], '执行记录与 C2 不符')
        _path, expected = input_image(folder, manifest, plan, task)
        own = binding['reference']
        require(expected == own['sha256'] == file_hash(local(self.directory, own['file_ref'])), '执行参考内容变化')
        return current, plan, task

    def current(self):
        require(self.sources()[0], '冻结任务源已变化，继续查看原任务结果')

    def state(self):
        result = dict(upload=None, quote=None, claim=None, task=None, download=None, receipt=None)
        history = self.history()
        for event in history:
            kind, data = event['kind'], event['payload']
            if kind == 'submit':
                require(result['claim'] and not result['task'], '提交回执缺原报价声明')
                result['task'] = data
            elif kind == 'observe':
                require(result['task'] and result['task']['task_id'] == data['task_id'], '查询未绑定原任务')
                result['task'] = dict(result['task'], **data)
            elif kind in ('upload', 'quote'):
                require(not result['claim'] and not active_quote(result['quote'], datetime.fromisoformat(event['recorded_at'])),
                        '原有效报价或提交期间不能更换上传/报价')
                result[kind] = data
            else:
                require(kind in ('claim', 'download', 'receipt') and result[kind] is None,
                        '服务执行历史重复或包含未知事件')
                result[kind] = data
        for kind in ('download', 'receipt'):
            evidence = result[kind]
            if evidence:
                for ref, expected in evidence['files'].items():
                    require(file_hash(local(self.directory, ref)) == expected, '回收文件内容变化：' + ref)
        return dict(result, history=history)

    def upload_request(self):
        state = self.state()
        require(not active_quote(state['quote'], utc()) and not state['claim'], '已有原报价或提交，沿用原任务')
        self.current()
        ref = self.definition['reference']
        preview = image_file(self.directory, ref['file_ref'], ref['sha256'])['preview']
        mime, data = preview.removeprefix('data:').split(';base64,')
        return tool('upload_input', image_base64=data, mime_type=mime)

    def quote_request(self, data):
        self.current()
        state = self.state()
        require(not active_quote(state['quote'], utc()) and not state['claim'], '此参考已有有效报价或提交')
        token = data.get('file_token')
        require(isinstance(token, str) and 0 < len(token) <= 4096, '需要实际参考上传回执')
        end = expiry(data)
        require(end is not None and end > utc(), 'Hi3D 上传令牌已到期，请重读同一冻结参考')
        event = dict(reference_sha256=self.definition['reference']['sha256'],
                     upload_sha256=hashlib.sha256(token.encode()).hexdigest(), expires_at=end.isoformat(), **trace(data))
        if state['upload'] != event:
            self.append(state['history'], 'upload', event)
        return tool('quote_generation', file_tokens=[token], **self.definition['request'])

    def record_quote(self, data):
        self.current()
        state = self.state()
        require(state['upload'] and not state['claim'], '报价需要已上传的冻结参考')
        points = data['estimated_points']
        require(type(points) is int and points >= 0 and type(data.get('can_submit')) is bool,
                'Hi3D 报价缺准确积分或可提交状态')
        params = data['parameters']
        require(isinstance(params, dict), 'Hi3D 报价缺结构化参数')
        expected = dict(self.definition['request'], model_type='standard', generation_type='both',
                        output_format='GLB', source_image_index=0)
        if 'backend_model_type' in params:
            expected['backend_model_type'] = 'standard'
            if params.get('model_type') == 'quality':
                # The current Hi3D display label maps to the standard backend.
                expected['model_type'] = 'quality'
        tokens = params.get('file_tokens')
        require(all(params.get(key) == value for key, value in expected.items())
                and isinstance(tokens, list) and len(tokens) == 1 and isinstance(tokens[0], str),
                '实际报价参数与冻结的 Hi3D 请求不符')
        upload_sha = state['upload'].get('upload_sha256')
        require(upload_sha is None or hashlib.sha256(tokens[0].encode()).hexdigest() == upload_sha,
                '实际报价引用了不同的上传素材')
        result = dict(quote_id=provider_id(data['quote_id']), points=points,
                      can_submit=data['can_submit'], provider_parameters=expected,
                      reference_sha256=self.definition['reference']['sha256'],
                      parameters_sha256=digest(self.definition['request']), **trace(data))
        end = expiry(data)
        require(end is not None, 'Hi3D 报价缺有效期')
        result['expires_at'] = end.isoformat()
        if state['quote'] == result:
            return result
        require(not active_quote(state['quote'], utc()), '原报价仍有效')
        self.append(state['history'], 'quote', result)
        return result

    def claim(self, quote_id, points, confirmation):
        state = self.state()
        quote = state['quote']
        require(quote and quote['quote_id'] == quote_id and quote['points'] == points
                and isinstance(confirmation, str) and 0 < len(confirmation.strip()) <= 500,
                '请登记用户确认的同一报价及积分')
        if state['claim']:
            return dict(submit_allowed=False, task=state['task'], quote_id=quote_id)
        self.current()
        require(quote['can_submit'], 'Hi3D 当前报价不可提交')
        require(active_quote(quote, utc()), 'Hi3D 报价已到期')
        self.append(state['history'], 'claim', dict(quote_id=quote_id, points=points, confirmation=confirmation,
                                                  quote_sha256=digest(quote)))
        return dict(submit_allowed=True, **tool('create_generation', quote_id=quote_id, confirmed=True))

    def submit_receipt(self, data):
        state = self.state()
        require(state['claim'], '须先写入原报价提交声明')
        if data.get('quote_id'):
            require(data['quote_id'] == state['claim']['quote_id'], '提交回执与原报价不符')
        result = observation(data)
        if state['task']:
            require(state['task']['task_id'] == result['task_id'], '回执属于另一服务任务')
            return state['task']
        self.append(state['history'], 'submit', result)
        return result

    def query_request(self, *, outputs=False):
        task = self.state()['task']
        require(task, '原提交响应未知，请核同一报价的原任务回执')
        require(not outputs or task['status'] == 'success', '原任务尚无完成产物')
        return tool('get_task_outputs' if outputs else 'get_task', task_id=task['task_id'])

    def observe(self, data):
        state = self.state()
        result = observation(data)
        prior = state['task']
        require(prior and prior['task_id'] == result['task_id'], '查询回执属于另一服务任务')
        require(prior['status'] not in TERMINAL or result['status'] == prior['status'], '原任务已有终态')
        self.append(state['history'], 'observe', result)
        return result

    def download(self, data):
        state = self.state()
        task = state['task']
        require(task and task['status'] == 'success' and data.get('task_id') == task['task_id']
                and observation(data)['status'] == 'success',
                '仅回收同一成功任务的实际输出')
        if state['download']:
            return state['download']
        assets = data['assets']
        require(isinstance(assets, list) and all(isinstance(item, dict) for item in assets), 'Hi3D 产物清单不符')
        primary = {}
        for asset in assets:
            if str(asset.get('format', '')).upper() != 'GLB' or not asset.get('url'):
                continue
            url = provider_url(asset['url'], download=True)
            if '/target/model/original/' in urlsplit(url).path:
                primary[url] = asset
        require(len(primary) == 1, '需实际返回一个主 GLB，保留预览输出范围')
        url, asset = next(iter(primary.items()))
        name = asset.get('name')
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,120}\.glb', name, re.I), 'Hi3D GLB 文件名不符')
        folder = local(self.directory, 'downloads/' + secrets.token_hex(8))
        folder.mkdir(parents=True, exist_ok=False)
        path = folder / 'asset.glb'
        fetch_glb(url, path)
        ref = path.relative_to(self.directory).as_posix()
        result = dict(task_id=task['task_id'], file_ref=ref, bytes=path.stat().st_size, files={ref: file_hash(path)},
                      provider_asset=name, provider_asset_role='primary_glb', download_host=urlsplit(url).hostname,
                      **trace(data))
        self.append(state['history'], 'download', result)
        return result

    def collect(self, blender):
        state = self.state()
        if state['receipt']:
            return state['receipt']
        downloaded = state['download']
        require(downloaded, '先取得原任务的实际 GLB')
        _current, plan, task = self.sources()
        attempt = local(self.directory, 'receipts/' + secrets.token_hex(8))
        attempt.mkdir(parents=True, exist_ok=False)
        source = local(self.directory, downloaded['file_ref'])
        report = attempt / 'inspection.json'
        command = [str(Path(blender).resolve(strict=True)), '--background', '--factory-startup', '--disable-autoexec',
                   '--python-exit-code', '1', '--python', str(HERE / 'inspect_asset.py'), '--', str(source), str(report)]
        try:
            with (attempt / 'inspection.log').open('xb') as log:
                process = subprocess.run(command, cwd=attempt, stdout=log, stderr=subprocess.STDOUT, timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('独立 Blender 读取超时，保留下载并从原文件接续') from exc
        require(process.returncode == 0, '独立 Blender 读取失败，保留下载及检查日志')
        report_ref = report.relative_to(self.directory).as_posix()
        inspection = read_json(report)
        c3 = receive(plan, task, inspection, root=self.directory, file_ref=downloaded['file_ref'],
                     report_ref=report_ref, receipt_id=task['asset_id'] + '-hi3d-a1', asset_revision='a1')
        require(not validate(plan, task, c3), 'C3 回读校验失败')
        for name, value in (('plan.json', plan), ('task.json', task), ('receipt.json', c3)):
            write(attempt / name, value)
        files = {p.relative_to(self.directory).as_posix(): file_hash(p) for p in attempt.iterdir()}
        result = dict(task_id=downloaded['task_id'], folder=attempt.relative_to(self.directory).as_posix(),
                      files=files, receipt=c3, bounds=inspection['bounds'],
                      texture_files=inspection['checks']['texture_files'])
        self.append(state['history'], 'receipt', result)
        return result

    def public(self):
        state = self.state()
        error = None
        try:
            if not self.sources()[0]:
                error = '冻结任务已失效，保留历史服务任务及回收'
        except (OSError, ValueError, KeyError) as exc:
            error = str(exc)
        return dict(state, definition=self.definition, source_error=error,
                    quote_current=active_quote(state['quote'], utc()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    for name in ('snapshot', 'project-root', 'route-store', 'output'):
        init.add_argument('--' + name, required=True, type=Path)
    for name in ('task', 'package-id', 'asset-task'):
        init.add_argument('--' + name, required=True)
    init.add_argument('--prompt', default='')
    for name in ('show', 'upload-request', 'quote-request', 'quote', 'claim', 'submit', 'query-request',
                 'observe', 'outputs-request', 'download', 'collect'):
        command = commands.add_parser(name)
        command.add_argument('run', type=Path)
        if name == 'claim':
            command.add_argument('--quote-id', required=True)
            command.add_argument('--points', required=True, type=int)
            command.add_argument('--confirmation', required=True)
        if name == 'collect':
            command.add_argument('--blender', required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'init':
            result = initialise(args.snapshot, args.project_root, args.route_store, args.task, args.package_id,
                                args.asset_task, args.output, args.prompt)
        else:
            job = Hi3DJob(args.run)
            input_actions = {'quote-request': job.quote_request, 'quote': job.record_quote, 'submit': job.submit_receipt,
                             'observe': job.observe, 'download': job.download}
            if args.command in input_actions:
                data = parse(sys.stdin.read(65537))
                require(isinstance(data, dict), '需要实际 MCP 结构化回执')
                result = input_actions[args.command](data)
            elif args.command == 'claim':
                result = job.claim(args.quote_id, args.points, args.confirmation)
            elif args.command == 'collect':
                result = job.collect(args.blender)
            elif args.command in ('query-request', 'outputs-request'):
                result = job.query_request(outputs=args.command == 'outputs-request')
            else:
                result = job.upload_request() if args.command == 'upload-request' else job.public()
        print(encoded(result).decode('utf-8'), end='')
        return 0
    except (ValueError, OSError, KeyError, TypeError, StopIteration) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

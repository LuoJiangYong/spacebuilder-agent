"""Build an immutable local C1/C2/C3 workbench; optionally serve read-only source checks."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sys
from urllib.parse import parse_qs, urlsplit

from jsonschema import Draft202012Validator

from build_spatial_context import file_hash
from receive_asset import package_file
from validate_contracts import validate

ASSETS = Path(__file__).resolve().parents[1] / 'assets'


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode('utf-8')


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def read_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate JSON key: ' + key)
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Non-finite JSON value: ' + value)
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=pairs, parse_constant=invalid)


def local(root, ref):
    if not isinstance(ref, str) or any(ord(c) < 32 for c in ref):
        raise ValueError('Invalid local file reference')
    return package_file(root, ref)


def health(snapshot, root):
    """Compare saved bytes with current inputs, without adopting or rewriting changes."""
    result = {}
    for ref, previous in snapshot['watch'].items():
        try:
            path = local(root, ref)
            current = file_hash(path) if path.is_file() else None
            state = 'unchanged' if current == previous else 'changed' if previous and current else 'missing' if previous else 'appeared'
            result[ref] = dict(status=state, sha256=current)
        except (ValueError, OSError):
            result[ref] = dict(status='unreadable', sha256=None)
    return dict(files=result, checked_at=datetime.now(timezone.utc).isoformat())


def changed(snapshot, current):
    return [ref for ref, item in current['files'].items() if item['status'] != 'unchanged']


def build_snapshot(project_file, root):
    root = Path(root).resolve()
    project_file = Path(project_file).resolve()
    if not project_file.is_relative_to(root):
        raise ValueError('Project record must be inside project root')
    project_ref = project_file.relative_to(root).as_posix()
    watch = {}

    def read(ref, used):
        path = local(root, ref)
        sha = file_hash(path) if path.is_file() else None
        if ref in watch and watch[ref] != sha:
            raise ValueError('Input changed during snapshot: ' + ref)
        watch[ref] = sha
        used.add(ref)
        return path

    global_refs = set()
    project = read_json(read(project_ref, global_refs))
    schema = read_json(ASSETS / 'schemas/workbench-project.schema.json')
    problems = sorted(str(e.message) for e in Draft202012Validator(schema).iter_errors(project))
    if problems:
        raise ValueError('Invalid workbench project: ' + '; '.join(problems))
    ids = [t['workbench_task_id'] for t in project['tasks']]
    if len(ids) != len(set(ids)) or project['default_task'] not in ids:
        raise ValueError('Unique task IDs and a valid default_task are required')
    tasks = []
    for spec in project['tasks']:
        used = set(global_refs)
        row = dict(workbench_task_id=spec['workbench_task_id'], label=spec['label'],
                   errors=[], plan=None, assets=[], instances=[], sources=[], base=None,
                   space_ids=spec['space_ids'], input_refs=[])
        errors = row['errors']
        prefix = spec.get('package_root', '')

        def evidence(ref, expected=None):
            item = dict(file_ref=ref, expected_sha256=expected, status='not_read')
            if ref.startswith('resource:'):
                item['reason'] = '不透明资源ID，未解析文件'
                return item
            ref = '/'.join(p for p in (prefix, ref) if p)
            item['project_ref'] = ref
            try:
                path = read(ref, used)
                item['sha256'] = watch[ref]
                if not path.is_file():
                    item.update(status='missing', reason='文件未提供，未选择替代文件')
                elif expected is not None and watch[ref] != expected:
                    item.update(status='hash_mismatch', reason='实际文件与记录hash冲突')
                else:
                    item['status'] = 'read'
                    # Only local raster bytes are previewed. No SVG/HTML scripts, CDN or raw model route.
                    if path.stat().st_size <= 2 * 1024 * 1024:
                        mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp'}.get(path.suffix.lower())
                        if mime:
                            data = path.read_bytes()
                            valid = (mime == 'image/png' and data.startswith(b'\x89PNG\r\n\x1a\n') or
                                     mime == 'image/jpeg' and data.startswith(b'\xff\xd8\xff') or
                                     mime == 'image/webp' and data.startswith(b'RIFF') and data[8:12] == b'WEBP')
                            if valid:
                                item['preview'] = 'data:' + mime + ';base64,' + base64.b64encode(data).decode('ascii')
            except (ValueError, OSError) as exc:
                item.update(status='unreadable', reason=str(exc))
            return item

        try:
            plan = read_json(read(spec['plan'], used))
            problems = validate(plan)
            if problems:
                raise ValueError('; '.join(problems))
            if not set(spec['space_ids']) <= {s['space_id'] for s in plan['spaces']}:
                raise ValueError('Requested space outside C1')
            row['plan'] = plan
            row['plan_file'] = spec['plan']
            for source in plan['sources']:
                item = dict(source)
                item['file'] = evidence(source['local_ref'], source.get('sha256')) if 'local_ref' in source else dict(status='statement', reason='仅有陈述，未附文件')
                row['sources'].append(item)
            task_ids = set()
            instance_ids = set()
            receipt_ids = set()
            for asset_spec in spec['assets']:
                asset = dict(input_ref=asset_spec['task'], task=None, assembly=None, files=[], errors=[])
                row['assets'].append(asset)
                try:
                    task = read_json(read(asset_spec['task'], used))
                    assembly = read_json(read(asset_spec['assembly'], used)) if 'assembly' in asset_spec else None
                    problems = validate(plan, task, assembly)
                    if problems:
                        raise ValueError('; '.join(problems))
                    if task['task_id'] in task_ids:
                        raise ValueError('Duplicate C2 task_id in workbench task')
                    if assembly and assembly['receipt_id'] in receipt_ids:
                        raise ValueError('Duplicate receipt_id in workbench task')
                    task_ids.add(task['task_id'])
                    if assembly:
                        receipt_ids.add(assembly['receipt_id'])
                    instances = [i for i in (assembly or {}).get('instances', []) if i['room_ref'] in spec['space_ids']]
                    if instance_ids.intersection(i['instance_id'] for i in instances):
                        raise ValueError('Duplicate instance_id across receipts')
                    instance_ids.update(i['instance_id'] for i in instances)
                    asset.update(task=task, assembly=assembly)
                    if assembly:
                        for item in assembly['source_files'] + assembly['outputs']:
                            asset['files'].append(evidence(item['file_ref'], item['sha256']))
                        for instance in instances:
                            row['instances'].append(dict(instance=instance, task_id=task['task_id'],
                                label=task['label'], receipt_id=assembly['receipt_id']))
                except (ValueError, OSError) as exc:
                    asset['errors'].append(str(exc))
                    errors.append('资产记录读取/版本冲突：' + asset_spec['task'] + ' · ' + str(exc))
            if 'base' in spec:
                try:
                    base = spec['base']
                    report_path = read(base['report'], used)
                    model_path = read(base['model'], used)
                    report = read_json(report_path)
                    pref = {k: plan[k] for k in ('project_id', 'scene_id', 'scene_revision')}
                    if (not isinstance(report, dict) or not isinstance(report.get('manifest'), dict) or
                        not isinstance(report.get('input_file_sha256'), dict) or
                        not isinstance(report.get('embedded_snapshot_sha256'), dict)):
                        raise ValueError('Malformed base report')
                    manifest = report['manifest']
                    if (report.get('build_report_version') != '1' or report.get('saved_and_reopened') is not True or
                        manifest.get('build_manifest_version') != '1' or manifest.get('plan_ref') != pref or
                        manifest.get('coordinate_frame') != plan['coordinate_frame'] or
                        report['embedded_snapshot_sha256'].get('Spacebuilder_Plan.json') != digest(plan) or
                        report['input_file_sha256'].get('plan') != watch[spec['plan']] or
                        not model_path.is_file() or report.get('output_sha256') != watch[base['model']]):
                        raise ValueError('Base report/model/C1 binding mismatch')
                    row['base'] = dict(model_ref=base['model'], report_ref=base['report'],
                        sha256=watch[base['model']], status='file_report_linked',
                        report_status=report.get('status'), saved_and_reopened=report.get('saved_and_reopened'),
                        unbuilt_elements=report['manifest'].get('unbuilt_elements', []))
                except (ValueError, OSError) as exc:
                    errors.append('基底证据冲突：' + str(exc))
        except (ValueError, OSError) as exc:
            errors.append('C1/任务读取失败：' + str(exc))
        row['input_refs'] = sorted(used)
        for source in row['sources']:
            if source['file']['status'] in ('hash_mismatch', 'unreadable'):
                errors.append('来源冲突：' + source['source_id'])
        for asset in row['assets']:
            for item in asset['files']:
                if item['status'] in ('hash_mismatch', 'unreadable'):
                    errors.append('模型文件冲突：' + item['file_ref'])
        row['state'] = 'blocked' if row['plan'] is None else 'needs_review' if errors else 'readable'
        tasks.append(row)
    result = dict(workbench_snapshot_version='1', label=project['label'], default_task=project['default_task'],
                  project_ref=project_ref, captured_at=datetime.now(timezone.utc).isoformat(), tasks=tasks, watch=watch)
    if changed(result, health(result, root)):
        raise ValueError('Inputs changed during snapshot; no successful output written')
    result['snapshot_sha256'] = digest(result)
    return result


def load_snapshot(output):
    snapshot = read_json(Path(output) / 'snapshot.json')
    stored = snapshot.pop('snapshot_sha256', None)
    if snapshot.get('workbench_snapshot_version') != '1' or stored != digest(snapshot):
        raise ValueError('Unsupported or modified snapshot; rebuild into a new directory')
    snapshot['snapshot_sha256'] = stored
    return snapshot


def html(snapshot, *, route_editing=False):
    ui = ASSETS / 'workbench'
    css = (ui / 'workbench.css').read_text(encoding='utf-8')
    js = (ui / 'workbench.js').read_text(encoding='utf-8')
    route_js = (ui / 'routes.js').read_text(encoding='utf-8')
    preparation_js = (ui / 'preparation.js').read_text(encoding='utf-8')
    def csp_hash(content):
        return base64.b64encode(hashlib.sha256(content.encode('utf-8')).digest()).decode('ascii')
    policy = ("default-src 'none'; script-src 'sha256-" + csp_hash(js) + "' 'sha256-" + csp_hash(route_js) + "' 'sha256-" + csp_hash(preparation_js) + "'; style-src 'sha256-" + csp_hash(css) +
              "'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'")
    data = encoded(snapshot).decode('utf-8').replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    template = (ui / 'index.html').read_text(encoding='utf-8')
    # Replace template tokens once; source text cannot introduce executable markup or tokens.
    parts = template.split('<!-- WORKBENCH_DATA -->')
    if len(parts) != 2:
        raise ValueError('Invalid page template')
    before = parts[0].replace('<!-- WORKBENCH_POLICY -->', policy).replace('/* WORKBENCH_CSS */', css).replace('<!-- WORKBENCH_ROUTE_MODE -->', 'enabled' if route_editing else 'disabled')
    after = parts[1].replace('/* WORKBENCH_PREPARATION_JS */', preparation_js).replace('/* WORKBENCH_ROUTES_JS */', route_js).replace('/* WORKBENCH_JS */', js)
    return before + data + after


def build(project_file, root, output):
    output = Path(output)
    if output.exists():
        raise ValueError('Output must be a new directory; preserve previous snapshot')
    snapshot = build_snapshot(project_file, root)
    page = html(snapshot)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'index.html').write_text(page, encoding='utf-8', newline='\n')
    (output / 'snapshot.json').write_bytes(encoded(snapshot))
    return snapshot


def make_server(output, root, port=0, *, route_store=None):
    snapshot = load_snapshot(output)
    root = Path(root).resolve()
    from route_plan import RouteConflict, RouteStore, parse
    routes = RouteStore(snapshot, root, route_store) if route_store is not None else None
    from batch_preparation import PreparationStore
    preparation = PreparationStore(routes) if routes is not None else None
    page = html(snapshot, route_editing=routes is not None).encode('utf-8')
    token = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass  # Do not copy private URL tokens or project names into HTTP access logs.

        def respond(self, code, data=b'', mime='text/plain; charset=utf-8'):
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            host = '127.0.0.1:' + str(self.server.server_port)
            return (self.headers.get('Host') == host and
                    self.headers.get('Origin', 'http://' + host) == 'http://' + host and
                    self.headers.get('Sec-Fetch-Site') != 'cross-site')

        def route_error(self, exc):
            self.respond(409 if isinstance(exc,RouteConflict) else 400,
                         encoded(dict(error=str(exc),mode='preparation_only')), 'application/json; charset=utf-8')

        def do_GET(self):
            if not self.allowed():
                return self.respond(403)
            if self.path == '/' + token + '/':
                return self.respond(200, page, 'text/html; charset=utf-8')
            if self.path == '/' + token + '/health':
                return self.respond(200, encoded(health(snapshot, root)), 'application/json; charset=utf-8')
            parsed = urlsplit(self.path)
            if routes is not None and parsed.path in ('/' + token + '/routes','/' + token + '/preparation'):
                try:
                    query = parse_qs(parsed.query,keep_blank_values=True,max_num_fields=2)
                    if set(query)!={'task'} or len(query['task'])!=1:
                        raise ValueError('Explicit task query required')
                    result = preparation.state(query['task'][0]) if parsed.path.endswith('/preparation') else routes.state(query['task'][0])
                    return self.respond(200,encoded(result),'application/json; charset=utf-8')
                except (ValueError,OSError) as exc:
                    return self.route_error(exc)
            self.respond(404)

        def do_POST(self):
            if routes is None:
                return self.respond(405)
            if not self.allowed():
                return self.respond(403)
            prep_action=self.path.removeprefix('/' + token + '/preparation/')
            if self.path=='/' + token + '/preparation/' + prep_action and prep_action in ('preview','save','inspect','adopt','reuse','instructions','freeze','readback'):
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=262144 or self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type','').split(';')[0]!='application/json':
                        raise ValueError('Bounded JSON request required')
                    self.connection.settimeout(5)
                    payload=parse(self.rfile.read(length).decode('utf-8'))
                    required={'task_id'} | dict(preview={'document'},save={'document','expected_revision','route_revision'},
                        inspect={'asset_task_id','file_ref','view','origin','design_revision'},adopt={'document','asset_task_id'},
                        reuse={'file_ref'},instructions={'expected_revision','route_revision'},freeze={'expected_revision','route_revision'},readback={'operation_id'})[prep_action]
                    if not isinstance(payload,dict) or set(payload)!=required:raise ValueError('Unsupported preparation request fields')
                    for key in ('task_id','asset_task_id','file_ref','view','origin','design_revision','operation_id'):
                        if key in payload and (not isinstance(payload[key],str) or not payload[key]):raise ValueError('Invalid preparation field: '+key)
                    for key in ('expected_revision','route_revision'):
                        if key in payload and payload[key] is not None and (not isinstance(payload[key],str) or not re.fullmatch('[a-f0-9]{64}',payload[key])):raise ValueError('Invalid preparation revision')
                    tid=payload['task_id'];preparation.live(tid)
                    if prep_action=='preview':result=preparation.state(tid,payload['document'])
                    elif prep_action=='save':result=preparation.save(tid,payload['document'],payload['expected_revision'],payload['route_revision'])
                    elif prep_action=='inspect':result=preparation.inspect(tid,*[payload[k] for k in ('asset_task_id','file_ref','view','origin','design_revision')])
                    elif prep_action=='adopt':result=preparation.adopt(tid,payload['document'],payload['asset_task_id'])
                    elif prep_action=='reuse':result=preparation.reuse(payload['file_ref'])
                    elif prep_action=='readback':result=preparation.readback(tid,payload['operation_id'])
                    else:result=getattr(preparation,prep_action)(tid,payload['expected_revision'],payload['route_revision'])
                    return self.respond(200,encoded(result),'application/json; charset=utf-8')
                except (ValueError,OSError) as exc:return self.route_error(exc)
            action = self.path.removeprefix('/' + token + '/routes/')
            if self.path != '/' + token + '/routes/' + action or action not in ('preview','save','export'):
                return self.respond(404)
            try:
                length = int(self.headers.get('Content-Length','0'))
                if not 0 < length <= 262144 or self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type','').split(';')[0]!='application/json':
                    raise ValueError('Bounded JSON request required')
                self.connection.settimeout(5)
                payload = parse(self.rfile.read(length).decode('utf-8'))
                required = {'task_id','expected_revision'} if action=='export' else {'task_id','draft'} | ({'expected_revision'} if action=='save' else set())
                if not isinstance(payload,dict) or set(payload)!=required:
                    raise ValueError('Unsupported route request fields')
                if 'expected_revision' in payload and payload['expected_revision'] is not None and not re.fullmatch('[a-f0-9]{64}',str(payload['expected_revision'])):
                    raise ValueError('Invalid expected revision')
                if action=='preview':
                    result = routes.preview(payload['task_id'],payload['draft'])
                elif action=='save':
                    result = routes.save(payload['task_id'],payload['draft'],payload['expected_revision'])
                else:
                    result = routes.export(payload['task_id'],payload['expected_revision'])
                self.respond(200,encoded(result),'application/json; charset=utf-8')
            except (ValueError,OSError) as exc:
                self.route_error(exc)

        def do_PUT(self):
            self.respond(405)

        do_DELETE = do_PATCH = do_PUT

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    server.workbench_url = 'http://127.0.0.1:' + str(server.server_port) + '/' + token + '/'
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('build')
    create.add_argument('project', type=Path)
    create.add_argument('--output', type=Path, required=True)
    for name in ('check', 'serve'):
        child = commands.add_parser(name)
        child.add_argument('output', type=Path)
        if name == 'serve':
            child.add_argument('--port', type=int, default=0)
            child.add_argument('--route-store',type=Path)
    for child in (create, *[commands.choices[n] for n in ('check', 'serve')]):
        child.add_argument('--project-root', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'build':
            snapshot = build(args.project, args.project_root, args.output)
            print(json.dumps(dict(output=str(args.output), tasks=len(snapshot['tasks']), snapshot_sha256=snapshot['snapshot_sha256'])))
        elif args.command == 'check':
            snapshot = load_snapshot(args.output)
            current = health(snapshot, args.project_root.resolve())
            print(encoded(current).decode('utf-8'), end='')
            return int(bool(changed(snapshot, current)))
        else:
            server = make_server(args.output, args.project_root, args.port, route_store=args.route_store)
            print(json.dumps(dict(url=server.workbench_url, mode='route_preparation' if args.route_store else 'read_only', stop='Ctrl+C')), flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

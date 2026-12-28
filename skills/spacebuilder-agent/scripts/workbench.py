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


def check_summary(snapshot, current):
    """Keep the actual script, snapshot identity and unverified inputs visible on reopen."""
    script = Path(__file__).resolve()
    issues = changed(snapshot, current)
    report = dict(script=str(script), script_sha256=file_hash(script),
                  entry_sha256=file_hash(script.parents[1]/'SKILL.md'),
                  snapshot_sha256=snapshot['snapshot_sha256'], checked_at=current['checked_at'],
                  files=len(current['files']), differences=len(issues),
                  without_baseline=sum(value is None for value in snapshot['watch'].values()),
                  first_differences=[dict(ref=k, status=current['files'][k]['status']) for k in issues[:5]])
    if 'review_version' in snapshot:
        data = snapshot['data']
        report.update(kind='whole', instances=len(data['rows']),
                      sections=[key for key in ('calibration', 'library', 'recheck') if key in data])
    else:
        report.update(kind='tasks', tasks=[dict(id=t['workbench_task_id'], state=t['state'])
                                           for t in snapshot['tasks']])
    return report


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


def html(snapshot, *, route_editing=False, instance_label=None, production_task=None, production_kind='local',
         wall_task=None, deliveries=False):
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
    page=before + data + after
    links = []
    if instance_label is not None:
        import html as html_escape
        links.append('<a id="instance-editor-entry" class="nav-button" href="./edit/" target="_blank" rel="noopener">实例调整 · '+html_escape.escape(instance_label)+'</a>')
    if production_task is not None:
        from html import escape
        links.append(f'<a id="production-entry" class="nav-button" href="./run/" data-task="{escape(production_task)}" data-kind="{escape(production_kind)}" hidden>执行与回收</a>')
    if wall_task is not None:
        from html import escape
        links.append(f'<a id="wall-editor-entry" class="nav-button" href="./walls/" data-task="{escape(wall_task)}" hidden>直墙联动</a>')
    if deliveries:
        links.append('<a id="deliveries-entry" class="nav-button" href="./deliveries/">质量与交付</a>')
    nav = '<nav class="workspace-nav" aria-label="当前工作区">'
    page = page.replace(nav, nav + ''.join(links), 1)
    return page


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


def make_server(output, root, port=0, *, route_store=None, edit_store=None, blender=None, production_run=None,
                wall_store=None, delivery_root=None, library_store=None, furniture_store=None, opening_store=None,
                comparison=None, preview_store=None, still_run=None, walkthrough_run=None, resume=None, quality_store=None,
                merge_store=None, handoff=None, example=None):
    root = Path(root).resolve()
    if example is not None and (root != example.root or Path(output).resolve() != root or
            any(arg is not None for arg in (route_store, edit_store, blender, production_run, wall_store,
                delivery_root, library_store, furniture_store, opening_store, comparison, preview_store,
                still_run, walkthrough_run, resume, quality_store, merge_store, handoff))):
        raise ValueError('本地示例不可混用其他来源或操作存储')
    if handoff is not None:
        if (any(arg is not None for arg in (route_store,edit_store,blender,production_run,wall_store,
                delivery_root,library_store,furniture_store,opening_store,comparison,preview_store,still_run,
                walkthrough_run,resume,quality_store,merge_store)) or not handoff.resume
                or handoff.root != root or handoff.snapshot != Path(output).resolve()):
            raise ValueError('交接只读入口不允许叠加其他工程或操作存储')
        resume = handoff.resume.index
    if merge_store is not None and (not resume or not blender or quality_store is not None):
        raise ValueError('合版需要工程目录、独立存储和后台 Blender')
    if resume is not None and (not (Path(output)/'review.json').exists() or any(x is not None for x in
            (comparison, library_store, furniture_store, opening_store, blender if merge_store is None else None, preview_store, still_run,
             walkthrough_run, route_store, edit_store, production_run, wall_store, delivery_root))):
        raise ValueError('工程接续需要独立的只读整屋入口')
    if walkthrough_run is not None and still_run is None:
        raise ValueError('整屋漫游需同时指定对应静帧任务')
    review = None
    if example is not None:
        review = example.review
        snapshot = review.snapshot
    elif (Path(output)/'review.json').exists():
        from project_review import Review, load_review
        if any((route_store, edit_store, blender and not (furniture_store or opening_store or preview_store or merge_store),
                production_run, wall_store, delivery_root)):
            raise ValueError('Unsupported project review mode')
        snapshot = load_review(output)
        if handoff is not None and snapshot != handoff.review.snapshot:
            raise ValueError('交接期间整屋记录发生变化')
        review = handoff.review if handoff is not None else Review(snapshot, root)
    else:
        snapshot = load_snapshot(output)
    quality = None
    if quality_store is not None:
        from project_quality import Quality
        if not review or any((comparison, library_store, furniture_store, opening_store, blender,
                              preview_store, still_run, walkthrough_run)):
            raise ValueError('工程质量跟进只支持独立整屋或工程接续')
        quality = Quality(review, quality_store)
    preview = gallery = None
    movie = None
    if still_run is not None:
        from project_gallery import Gallery
        if not review or bool(blender) != bool(preview_store) or any((comparison, furniture_store, opening_store, library_store)):
            raise ValueError('Project stills require a dedicated read-only preview source')
        gallery = Gallery(still_run, review, output, preview_store, blender)
        if walkthrough_run is not None:
            from project_walkthrough import ProjectMovie
            movie = ProjectMovie(walkthrough_run, gallery)
    elif preview_store is not None:
        from project_preview import ObjectPreview
        if not review or not blender or any((comparison, furniture_store, opening_store, library_store)):
            raise ValueError('Object preview requires a dedicated trial copy and Blender')
        preview = ObjectPreview(review, preview_store, blender)
    if comparison is not None:
        from project_comparison import Comparison
        if not review or any((library_store, furniture_store, opening_store, blender)):
            raise ValueError('Comparison requires a read-only project review')
        comparison = Comparison(review, comparison)
    if resume is not None:
        from project_resume import Resume
        comparison = handoff.resume if handoff is not None else Resume(review, output, resume)
    merge = None
    if handoff is not None:
        quality, merge = handoff.quality, handoff.merge
    if merge_store is not None:
        from project_merge import Merge
        merge = Merge(comparison.merge_source(), merge_store, blender)
        comparison.catalog['merge'] = True
        if 'merge_index' in comparison.plan:
            quality = merge.quality
    opening = None
    if opening_store is not None:
        from project_opening import Opening
        if not review or not blender or library_store or furniture_store or 'calibration' not in snapshot['data']:
            raise ValueError('Opening study requires a calibrated review and explicit Blender')
        opening = Opening(review, opening_store, blender)
    furniture = None
    if furniture_store is not None:
        from project_furniture import Furniture
        if not review or not blender or library_store or 'library' not in snapshot['data']:
            raise ValueError('Furniture requires a reviewed library and explicit Blender')
        if read_json(local(Path(furniture_store).resolve(), 'binding.json'))['version'] == 2:
            from project_swap import SwapTrials
            furniture = SwapTrials(review, furniture_store, blender)
        else:
            furniture = Furniture(review, furniture_store, blender)
    choices = None
    if library_store is not None:
        from project_library import Choices
        if not review or 'library' not in snapshot['data']:
            raise ValueError('Library snapshot required')
        choices = Choices(review, library_store)
    from route_plan import RouteConflict, RouteStore, parse
    routes = RouteStore(snapshot, root, route_store) if route_store is not None else None
    from batch_preparation import PreparationStore
    preparation = PreparationStore(routes) if routes is not None else None
    edits=None
    if edit_store is not None:
        from scene_edit import EditStore
        if blender is None:raise ValueError('Instance editing requires an explicit Blender executable')
        edits=EditStore(edit_store,blender)
        state=edits.head()
        if not any(t['workbench_task_id']==state['config']['task_id'] and t['plan'] and
                   all(t['plan'][k]==state['plan_ref'][k] for k in ('project_id','scene_id','scene_revision')) for t in snapshot['tasks']):
            raise ValueError('Instance store belongs to another task/source')
        if edits.root!=root:raise ValueError('Instance store project root mismatch')
    walls = None
    wall_task = None
    if wall_store is not None:
        from wall_edit import WallStore
        if blender is None:
            raise ValueError('直墙编辑需要明确指定 Blender 可执行文件')
        walls = WallStore(wall_store, blender)
        walls.head()
        spec = walls.binding['spec']
        wall_task = spec['task_id']
        task = next((task for task in snapshot['tasks'] if task['workbench_task_id'] == wall_task), None)
        base = (task or {}).get('base') or {}
        records = [dict(task=a['task'], assembly=a['assembly']) for a in (task or {}).get('assets', [])]
        if (walls.root != root or task is None or task.get('plan_file') != spec['plan']
                or task['plan'] != walls.binding['plan'] or spec['layout']['room'] not in task['space_ids']
                or base.get('model_ref') != spec['model'] or base.get('report_ref') != spec['report']
                or base.get('sha256') != walls.binding['inputs'][spec['model']]
                or records != walls.binding['records']):
            raise ValueError('直墙编辑存储与工作台工程、任务或 C1 不一致')
    production = None
    production_kind = 'local'
    if production_run is not None:
        from production_run import Run
        run_file = Path(production_run) / 'run.json'
        run_definition = read_json(run_file)
        if not isinstance(run_definition, dict):
            raise ValueError('执行记录需要版本化对象')
        if run_definition.get('kind') == 'hi3d_mcp':
            from hi3d_job import Hi3DJob
            production = Hi3DJob(production_run)
            production_kind = 'hi3d_mcp'
        else:
            production = Run(production_run)
        binding = production.definition
        if (production.project_root != root or binding['snapshot_sha256'] != snapshot['snapshot_sha256']
                or binding['task_id'] not in {t['workbench_task_id'] for t in snapshot['tasks']}):
            raise ValueError('执行记录属于另一工程任务或快照')
    deliveries = None
    if delivery_root is not None:
        from delivery_view import Deliveries
        deliveries = Deliveries(delivery_root, output, snapshot, root, edits)
    page = None if review else html(snapshot, route_editing=routes is not None, instance_label=edits.head()['config']['label'] if edits else None,
                production_task=production.definition['task_id'] if production else None,
                production_kind=production_kind, wall_task=wall_task, deliveries=deliveries is not None).encode('utf-8')
    token = secrets.token_urlsafe(24)
    delivery_prefix = '/' + token + '/deliveries/'
    room_reference_path = '/' + token + '/room-references/'

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass  # Do not copy private URL tokens or project names into HTTP access logs.

        def respond(self, code, data=b'', mime='text/plain; charset=utf-8', *, referrer='no-referrer'):
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', referrer)
            self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
            try:
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                # A gallery navigation can cancel pending image, model and status reads.
                self.close_connection = True

        def allowed(self):
            host = '127.0.0.1:' + str(self.server.server_port)
            return (self.headers.get('Host') == host and
                    self.headers.get('Origin', 'http://' + host) == 'http://' + host and
                    self.headers.get('Sec-Fetch-Site') != 'cross-site')

        def route_error(self, exc):
            self.respond(409 if isinstance(exc,RouteConflict) else 400,
                         encoded(dict(error=str(exc),mode='preparation_only')), 'application/json; charset=utf-8')

        def delivery_page(self, notice=None, code=200):
            if notice is not None:
                from production_view import frame, safe
                page = frame(f'<p class="notice error" role="status">{safe(notice)}</p>',
                             '请刷新已归档成果', title='质量与交付')
            else:
                page = deliveries.page(health(snapshot, root))
            # HTML form navigation otherwise sends a null Origin under no-referrer.
            # Same-origin still withholds the private route from external links.
            self.respond(code, page.encode('utf-8'), 'text/html; charset=utf-8', referrer='same-origin')

        def delivery_member(self, path):
            from preview_delivery import serve_member
            entry, _, ref = path.removeprefix(delivery_prefix + 'packages/').partition('/')
            package = deliveries.entries().get(entry)
            if package is None:
                return self.respond(404)
            try:
                serve_member(self, *package, ref)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (OSError, ValueError):
                self.send_error(409, 'Delivery member missing or changed')

        def delivery_action(self, action):
            try:
                length = int(self.headers.get('Content-Length','0'))
                if not (0 < length <= 8192 and not self.headers.get('Transfer-Encoding')
                        and self.headers.get('Content-Type','').split(';')[0]=='application/x-www-form-urlencoded'):
                    raise ValueError('需要有界的交付表单')
                self.connection.settimeout(5)
                raw = self.rfile.read(length).decode('utf-8')
                fields = {
                    'import': {'task','entry','title','version','spz','glb','cameras','video'},
                    'publish': {'entry','delivery'},
                    'decision': {'entry','delivery','status','note','expected'},
                    'room-reference': {'entry','delivery'},
                }[action]
                form = parse_qs(raw, keep_blank_values=True, strict_parsing=True, max_num_fields=len(fields))
                if form.keys() != fields or not all(len(v)==1 for v in form.values()):
                    raise ValueError('无效的交付操作字段')
                values = {key: value[0] for key,value in form.items()}
                location = delivery_prefix
                if action=='import':
                    deliveries.import_atlas(values)
                else:
                    match = deliveries.entries().get(values['entry'])
                    if match is None or match[1]['digest'] != values['delivery']:
                        raise ValueError('交付版本已变化，刷新后重试')
                    folder, record = match
                    if action=='publish':
                        task = next(row for row in snapshot['tasks'] if row['workbench_task_id']==record['binding']['task_id'])
                        files = health(snapshot, root)['files']
                        if any(files[ref]['status']!='unchanged' for ref in task['input_refs']):
                            raise ValueError('先重读已变化的任务来源')
                        deliveries.publish(folder, record)
                    elif action == 'room-reference':
                        from delivery_view import checked_manifest
                        manifest = checked_manifest(folder, record)
                        location = room_reference_path + deliveries.room_references.add(folder, record, manifest)
                    else:
                        deliveries.adopt(record, values['status'], values['note'], values['expected'])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                return self.delivery_page(str(exc), 409)
            self.send_response(303)
            self.send_header('Location', location)
            self.send_header('Content-Length', '0')
            self.end_headers()

        def room_reference(self, query_string):
            try:
                query = parse_qs(query_string, strict_parsing=True, max_num_fields=3)
                if query.keys() not in ({'task','room'}, {'task','room','image'}) or any(len(v) != 1 for v in query.values()):
                    return self.respond(400, '请选择任务和房间。'.encode('utf-8'))
                task, room = query['task'][0], query['room'][0]
                if 'image' in query:
                    from preview_delivery import serve_member
                    return serve_member(self, *deliveries.room_references.member(task, room, query['image'][0]))
                html_page = deliveries.room_reference_page(task, room, health(snapshot, root))
                return self.respond(200, html_page.encode('utf-8'), 'text/html; charset=utf-8')
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (OSError, ValueError, KeyError, TypeError):
                self.respond(409, '房间参考缺失、已变化或不属于当前任务。'.encode('utf-8'))

        def do_HEAD(self):
            if example is not None and self.path == '/' + token + '/show/walkthrough.mp4' and self.allowed():
                return example.get('show/walkthrough.mp4', self)
            movie_view = comparison.movie if resume is not None else movie
            if resume is not None and self.allowed():
                for route, tour in comparison.tours.items():
                    if self.path == '/' + token + '/' + route + '/tour/walkthrough.mp4':
                        return tour.get('walkthrough.mp4', self)
            if movie_view and self.path == '/' + token + '/walkthrough/walkthrough.mp4' and self.allowed():
                return movie_view.get('walkthrough.mp4', self)
            path = urlsplit(self.path).path
            if deliveries is not None and path.startswith(delivery_prefix + 'packages/') and self.allowed():
                return self.delivery_member(path)
            self.send_error(404)

        def do_GET(self):
            if not self.allowed():
                return self.respond(403)
            if review:
                prefix = '/' + token + '/'
                if not self.path.startswith(prefix):
                    return self.respond(404)
                if self.path == prefix+'runtime':
                    from skill_info import public_info
                    return self.respond(200, encoded(public_info()), 'application/json')
                if self.path == prefix+'status':
                    with review.lock:
                        result = encoded(dict(pending=review.pending, failed=review.failed, completed=review.completed))
                    return self.respond(200, result, 'application/json')
                if example is not None:
                    return example.get(self.path[len(prefix):], self)
                if handoff is not None and self.path == prefix+'handoff':
                    return self.respond(200, encoded(handoff.inspect()), 'application/json')
                if self.path == prefix+'quality':
                    try:
                        result = quality.report() if quality else None
                        if handoff is not None:
                            result['readonly'] = True
                        return self.respond(200, encoded(result), 'application/json')
                    except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError):
                        return self.respond(409)
                if resume is not None and self.path == prefix+'versions':
                    versions = comparison.settled() if handoff else comparison.report()
                    return self.respond(200, encoded(versions), 'application/json')
                if merge and (self.path == prefix+'merge' or self.path.startswith(prefix+'merge/model/')):
                    try:
                        if self.path == prefix+'merge':
                            result = merge.state()
                            if handoff is not None:
                                result['readonly'] = True
                            return self.respond(200, encoded(result), 'application/json')
                        sha = self.path.removeprefix(prefix+'merge/model/')
                        return self.respond(200, merge.media(sha), 'model/gltf-binary')
                    except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError):
                        return self.respond(409, encoded(dict(error='无法核对合版来源或副本，请保留现场并检查记录')), 'application/json')
                if resume is not None and self.path.startswith(prefix+'capture-'):
                    route, sep, name = self.path[len(prefix):].partition('/')
                    extra = comparison.captures.get(route)
                    if extra and name.startswith('tour/'):
                        film = comparison.tours.get(route)
                        return film.get(name[5:], self) if film else self.respond(404)
                    return extra.get(name, self.respond) if extra and sep else self.respond(404)
                film = comparison.movie if resume is not None else movie
                photos = comparison.gallery if resume is not None else gallery
                if self.path == prefix+'walkthrough':
                    return self.respond(200, encoded(bool(film)), 'application/json')
                if film and self.path.startswith(prefix+'walkthrough/'):
                    return film.get(self.path[len(prefix+'walkthrough/'):], self)
                if self.path == prefix+'stills':
                    return self.respond(200, encoded(bool(photos)), 'application/json')
                if photos and self.path.startswith(prefix+'stills/'):
                    return photos.get(self.path[len(prefix+'stills/'):], self.respond)
                if self.path == prefix+'preview' or self.path.startswith(prefix+'preview/'):
                    if resume is not None and comparison.feedback:
                        return comparison.preview(self.path[len(prefix):], self.respond)
                    if preview:
                        return preview.get(self.path[len(prefix):], self.respond)
                    return self.respond(200, encoded(None), 'application/json') if self.path == prefix+'preview' else self.respond(404)
                if self.path == prefix+'comparison' or self.path.startswith(prefix+'comparison/'):
                    if comparison:
                        return comparison.get(self.path[len(prefix):], self.respond)
                    return self.respond(200, encoded(None), 'application/json') if self.path == prefix+'comparison' else self.respond(404)
                if self.path == prefix+'opening':
                    try:
                        return self.respond(200, encoded(opening.state() if opening else None), 'application/json')
                    except (OSError, ValueError, KeyError, TypeError, AttributeError):
                        return self.respond(409)
                if self.path == prefix+'furniture' or self.path.startswith(prefix+'furniture/'):
                    try:
                        if self.path == prefix+'furniture':
                            return self.respond(200, encoded(furniture.state() if furniture else None), 'application/json')
                        if furniture and self.path.startswith(prefix+'furniture/model/'):
                            sha = self.path.removeprefix(prefix+'furniture/model/')
                            return self.respond(200, furniture.media(sha), 'model/gltf-binary')
                        return self.respond(404)
                    except (OSError, ValueError, KeyError, TypeError, AttributeError):
                        return self.respond(409)
                if self.path == prefix+'library/choices':
                    try:
                        return self.respond(200, encoded(choices.state() if choices else None),'application/json')
                    except (OSError, ValueError, KeyError, TypeError, AttributeError):
                        return self.respond(409)
                return review.get(self.path[len(prefix):], self.respond)
            if deliveries is not None:
                parsed = urlsplit(self.path)
                path = parsed.path
                if path == delivery_prefix:
                    return self.delivery_page()
                if path.startswith(delivery_prefix + 'packages/'):
                    return self.delivery_member(path)
                if path == room_reference_path:
                    return self.room_reference(parsed.query)
            if self.path == '/' + token + '/':
                return self.respond(200, page, 'text/html; charset=utf-8')
            if self.path == '/' + token + '/health':
                return self.respond(200, encoded(health(snapshot, root)), 'application/json; charset=utf-8')
            if walls is not None:
                wall_assets = {'': ('wall-editor/index.html', 'text/html; charset=utf-8'),
                               'editor.js': ('wall-editor/editor.js', 'text/javascript; charset=utf-8'),
                               'wall-editor.css': ('wall-editor/wall-editor.css', 'text/css; charset=utf-8'),
                               'workbench.css': ('workbench/workbench.css', 'text/css; charset=utf-8')}
                prefix = '/' + token + '/walls/'
                asset = wall_assets.get(self.path[len(prefix):]) if self.path.startswith(prefix) else None
                if asset:
                    ref, mime = asset
                    return self.respond(200, (ASSETS / ref).read_bytes(), mime)
            if production is not None and self.path == '/' + token + '/run/':
                from production_view import frame, hi3d_page, page as production_page
                try:
                    renderer = hi3d_page if production_kind == 'hi3d_mcp' else production_page
                    body, code = renderer(production), 200
                except (ValueError, OSError, KeyError) as exc:
                    from html import escape
                    body = frame(f'<p class="notice error" role="status">执行证据核对失败。{escape(str(exc))}</p>',
                                 production.definition['task_id'])
                    code = 409
                return self.respond(code, body.encode('utf-8'), 'text/html; charset=utf-8')
            edit_prefix='/'+token+'/edit/'
            if edits is not None and self.path.startswith(edit_prefix):
                try:
                    import mimetypes
                    ref=urlsplit(self.path).path[len(edit_prefix):] or 'index.html'
                    state=edits.head()
                    if ref=='manifest.json':
                        runtime=read_json(local(edits.folder,state['glb']).parent/'preview/manifest.json')
                        return self.respond(200,encoded(runtime),'application/json; charset=utf-8')
                    if ref=='scene.glb':return self.respond(200,local(edits.folder,state['glb']).read_bytes(),'model/gltf-binary')
                    if ref=='mode.js':return self.respond(200,b'window.SPACEBUILDER_EDITABLE=true;','text/javascript')
                    if ref.startswith('preview/'):
                        base=local(edits.folder,state['glb']).parent/'preview'
                        member=ref[len('preview/'):] or 'index.html'
                        path=local(base,member)
                        if not path.is_file() or path.relative_to(edits.folder).as_posix() not in state['files']:return self.respond(404)
                    else:
                        base=ASSETS/'instance-editor';path=local(base,ref)
                        if not path.is_file():return self.respond(404)
                    return self.respond(200,path.read_bytes(),mimetypes.guess_type(str(path))[0] or 'application/octet-stream')
                except (ValueError,OSError) as exc:return self.respond(409,encoded(dict(error=str(exc))),'application/json; charset=utf-8')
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
            if handoff is not None or example is not None:
                return self.respond(405)
            if review:
                editing = {'/'+token+'/quality': quality, '/'+token+'/furniture': furniture, '/'+token+'/opening': opening,
                           '/'+token+'/preview': preview, '/'+token+'/merge': merge}.get(self.path)
                if not editing and (not choices or self.path != '/' + token + '/library/choices'):
                    return self.respond(405)
                if editing and (not self.headers.get('Origin') or self.headers.get('Transfer-Encoding')):
                    return self.respond(403)
                if not self.allowed() or self.headers.get('Content-Type') != 'application/json':
                    return self.respond(403)
                try:
                    length = int(self.headers.get('Content-Length',0))
                    if not 0 < length <= 8192:
                        return self.respond(400)
                    payload = parse(self.rfile.read(length).decode('utf-8'))
                    if editing:
                        return self.respond(200, encoded(editing.save(payload)), 'application/json')
                    return self.respond(200,encoded(choices.save(payload)),'application/json')
                except ValueError as error:
                    return self.respond(409, encoded(dict(error=str(error))) if editing else b'', 'application/json')
                except (OSError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
                    return self.respond(409)
            if deliveries is not None and self.path.startswith(delivery_prefix) and self.path[len(delivery_prefix):] in (
                    'publish','decision','import','room-reference'):
                if not self.allowed():
                    return self.respond(403)
                return self.delivery_action(self.path.removeprefix(delivery_prefix))
            if self.path == '/' + token + '/run/':
                return self.respond(405 if self.allowed() else 403)
            instance_prefix = '/' + token + '/edit/api/'
            wall_prefix = '/' + token + '/walls/api/'
            editor, edit_prefix = ((walls, wall_prefix) if self.path.startswith(wall_prefix) else (edits, instance_prefix))
            if editor is not None and self.path.startswith(edit_prefix):
                if not self.allowed():return self.respond(403)
                try:
                    from scene_edit import EditConflict
                    action=self.path[len(edit_prefix):]
                    fields=dict(state=set(),draft={'operations','expected'},preview={'request'},apply={'request','preview_digest'},recover={'request','preview_digest'},undo=set())
                    if action not in fields or (action == 'undo' and editor is walls):return self.respond(404)
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=262144 or self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('Bounded edit JSON required')
                    self.connection.settimeout(5);payload=parse(self.rfile.read(length).decode('utf-8'))
                    if action=='draft' and (editor is walls or isinstance(payload,dict) and 'base_revision' in payload):
                        fields['draft'].add('base_revision')
                    if not isinstance(payload,dict) or set(payload)!=fields[action]:raise ValueError('Unsupported edit operation fields')
                    if action=='state':result=editor.public()
                    elif action=='draft':
                        expected_base = payload.get('base_revision')
                        if 'base_revision' in fields['draft'] and (not isinstance(expected_base, str) or not re.fullmatch('[a-f0-9]{64}', expected_base)):
                            raise ValueError('保存草稿需要当前源版本')
                        result=editor.save(payload['operations'],payload['expected'],expected_base=expected_base)
                    elif action=='preview':result=editor.preview(payload['request'])
                    elif action=='undo':result=editor.inverse_request()
                    else:result=editor.apply(payload['request'],payload['preview_digest'],action=='recover')
                    return self.respond(200,encoded(result),'application/json; charset=utf-8')
                except (ValueError,OSError) as exc:
                    return self.respond(409 if isinstance(exc,EditConflict) else 400,encoded(dict(error=str(exc))),'application/json; charset=utf-8')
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
    review = commands.add_parser('review', help='Bind multiple existing tasks for read-only spatial review')
    review.add_argument('project', type=Path)
    review.add_argument('--output', type=Path, required=True)
    review.add_argument('--project-root', type=Path, required=True)
    preview = commands.add_parser('prepare-preview', help='Fork one pinned furniture trial for local feedback')
    preview.add_argument('snapshot', type=Path)
    for option in ('project-root', 'comparison', 'output', 'blender'):
        preview.add_argument('--'+option, type=Path, required=True)
    preview.add_argument('--instance', required=True)
    preview.add_argument('--label', required=True)
    preview.add_argument('--purpose', choices=('test','review'), required=True)
    calibration = commands.add_parser('calibrate', help='Compare evaluated surfaces with a pinned review')
    calibration.add_argument('base', type=Path)
    library = commands.add_parser('inventory', help='Build an evidence-bound project library')
    recheck = commands.add_parser('recheck', help='Review a local patch against the original inventory')
    for command in (library, recheck):
        command.add_argument('base', type=Path)
        for option in ('config', 'project-root', 'output'):
            command.add_argument('--'+option, type=Path, required=True)
    for option in ('config', 'measured', 'project-root', 'output'):
        calibration.add_argument('--'+option, type=Path, required=True)
    for name in ('check', 'serve'):
        child = commands.add_parser(name)
        child.add_argument('output', type=Path)
        child.add_argument('--resume', type=Path, help='Read a pinned project version and delivery index')
        if name == 'check':
            child.add_argument('--summary', action='store_true',
                               help='Report the running installation, snapshot and source differences')
        if name == 'serve':
            child.add_argument('--port', type=int, default=0)
            child.add_argument('--route-store',type=Path)
            child.add_argument('--library-store',type=Path)
            child.add_argument('--quality-store',type=Path,help='Opt in to follow-up notes in an explicit project archive')
            child.add_argument('--merge-store',type=Path,help='Combine pinned trials in an independent store with --resume')
            child.add_argument('--furniture-store',type=Path)
            child.add_argument('--preview-store',type=Path)
            child.add_argument('--still-run',type=Path)
            child.add_argument('--walkthrough-run',type=Path)
            child.add_argument('--opening-store',type=Path)
            child.add_argument('--comparison',type=Path)
            child.add_argument('--edit-store',type=Path)
            child.add_argument('--wall-store',type=Path)
            child.add_argument('--blender',type=Path)
            child.add_argument('--production-run',type=Path)
            child.add_argument('--delivery-root',type=Path)
    for child in (create, *[commands.choices[n] for n in ('check', 'serve')]):
        child.add_argument('--project-root', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'prepare-preview':
            from project_preview import prepare_preview
            item = prepare_preview(args.snapshot, args.project_root, args.comparison, args.instance,
                                   args.label, args.purpose == 'test', args.output, args.blender)
            print(json.dumps(item, ensure_ascii=False))
        elif args.command == 'recheck':
            from part_review import build_recheck
            snapshot = build_recheck(args.base, args.project_root, args.config, args.output)
            print(json.dumps(dict(snapshot_sha256=snapshot['snapshot_sha256'], files=len(snapshot['watch']))))
        elif args.command == 'inventory':
            from project_library import build_inventory
            snapshot = build_inventory(args.base,args.project_root,args.config,args.output)
            print(json.dumps(dict(snapshot_sha256=snapshot['snapshot_sha256'],items=len(snapshot['data']['library']['items']))))
        elif args.command == 'calibrate':
            from space_calibration import build_calibration
            snapshot = build_calibration(args.base, args.project_root, args.config, args.measured, args.output)
            print(json.dumps(dict(snapshot_sha256=snapshot['snapshot_sha256'], files=len(snapshot['watch']))))
        elif args.command == 'review':
            from project_review import build_review
            snapshot = build_review(args.project, args.project_root, args.output)
            print(json.dumps(dict(snapshot_sha256=snapshot['snapshot_sha256'], instances=len(snapshot['data']['rows']))))
        elif args.command == 'build':
            snapshot = build(args.project, args.project_root, args.output)
            print(json.dumps(dict(output=str(args.output), tasks=len(snapshot['tasks']), snapshot_sha256=snapshot['snapshot_sha256'])))
        elif args.command == 'check':
            if args.resume is not None:
                from project_resume import Resume
                from project_review import Review, load_review
                review = Review(load_review(args.output), args.project_root.resolve())
                project = Resume(review, args.output, args.resume)
                report = project.settled()
                script = Path(__file__).resolve()
                report.update(script=str(script), script_sha256=file_hash(script), differences=len(review.failed))
                print(encoded(report).decode('utf-8'), end='')
                return int(not project.complete(report))
            if (args.output/'review.json').exists():
                from project_review import load_review
                snapshot = load_review(args.output)
            else:
                snapshot = load_snapshot(args.output)
            current = health(snapshot, args.project_root.resolve())
            print(encoded(check_summary(snapshot, current) if args.summary else current).decode('utf-8'), end='')
            return int(bool(changed(snapshot, current)))
        else:
            server = make_server(args.output, args.project_root, args.port, route_store=args.route_store, edit_store=args.edit_store,
                                 blender=args.blender, production_run=args.production_run, wall_store=args.wall_store,
                                 delivery_root=args.delivery_root,library_store=args.library_store,
                                 furniture_store=args.furniture_store, opening_store=args.opening_store,
                                 comparison=args.comparison, preview_store=args.preview_store, still_run=args.still_run,
                                 walkthrough_run=args.walkthrough_run, resume=args.resume, quality_store=args.quality_store,
                                 merge_store=args.merge_store)
            mode = ('project_walkthrough' if args.walkthrough_run else 'project_stills' if args.still_run else 'object_preview' if args.preview_store else 'comparison' if args.comparison else 'opening_study' if args.opening_store else 'furniture' if args.furniture_store else 'library_notes' if args.library_store else 'wall_edit' if args.wall_store else 'production_readback' if args.production_run else 'instance_edit' if args.edit_store
                    else 'route_preparation' if args.route_store else 'read_only')
            if args.resume is not None:
                mode = 'project_resume'
            if args.quality_store is not None:
                mode = 'project_quality'
            if args.merge_store is not None:
                mode = 'project_merge'
            print(json.dumps(dict(url=server.workbench_url, mode=mode, stop='Ctrl+C')), flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

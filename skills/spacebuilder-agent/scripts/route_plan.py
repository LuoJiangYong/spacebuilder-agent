"""Resolve and persist preparation-only route drafts; never write C1/C2/C3 or models."""
import argparse
import copy
from datetime import datetime, timezone
import html as html_module
import json
import os
from pathlib import Path
import re
import secrets
import sys

from jsonschema import Draft202012Validator
from build_spatial_context import digest, encoded

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
FIELDS = ('reference_modes', 'image_generation', 'production_route')
REFERENCE = dict(restore='依据已有参考还原', blueprint='线稿/规格蓝图', multiview='一致多视图', reuse_only='只沿用资料，不补图', undecided='待决定')
PRODUCTION = dict(direct_blender='AI驱动Blender', external_manual='人工交接', existing_asset='复用已有模型', hybrid='混合生产', auto_service='调用第三方3D服务', other_software='其他建模软件（待适配）', undecided='待决定')
GENERATION = dict(off='关闭', on='开启意向，未执行', undecided='待决定')
ORIGINS = dict(original='原C2', project='项目默认', batch='批次默认', asset='单项例外', protected='保留原记录')


class RouteConflict(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse(text):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'Duplicate JSON key: ' + key)
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Invalid JSON number: ' + value)
    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid)


def context(snapshot, task_id):
    selected = next((t for t in snapshot['tasks'] if t['workbench_task_id'] == task_id), None)
    require(selected is not None and selected['plan'] is not None, '任务没有可用C1，保留原读取失败记录')
    project_id = selected['plan']['project_id']
    batches = [t for t in snapshot['tasks'] if t['plan'] is not None and t['plan']['project_id'] == project_id]
    refs = {ref for batch in batches for ref in batch['input_refs']}
    identity = dict(project_ref=snapshot['project_ref'], project_id=project_id)
    binding = dict(**identity, inputs={ref:snapshot['watch'][ref] for ref in sorted(refs)},
                   scopes={b['workbench_task_id']:b['space_ids'] for b in batches})
    return dict(**identity, source_key=digest(binding), storage_key=digest(identity)[:32], batches=batches)


def initial(ctx):
    return dict(route_plan_version='1', project_id=ctx['project_id'], source_key=ctx['source_key'],
                project_defaults={}, batches={b['workbench_task_id']:dict(batch_defaults={},asset_overrides={},
                    included_tasks=[a['task']['task_id'] for a in b['assets'] if a['task']]) for b in ctx['batches']})


def locks(asset):
    task = asset['task']
    result = {}
    production = task['production']['status']
    receipt = (asset.get('assembly') or {}).get('lifecycle')
    if production in ('waiting_external','received','checked','assembled') or receipt in ('received','checked','assembled'):
        result['production_route'] = '已有外部等待/回收/检查/组装记录，本切片沿用原生产路线'
    if production in ('checked','assembled') or receipt in ('checked','assembled') or task['reference_generation']['status'] in ('generated','checked') or any(r['status']=='checked' for r in task['references']):
        for field in ('reference_modes','image_generation'):
            result[field] = '已有完成项/生成或已检查参考，本切片保留原记录；不推定其完整参考方案'
    return result


def validate_draft(ctx, draft):
    schema = parse((ASSETS/'schemas/route-plan.schema.json').read_text(encoding='utf-8'))
    errors = sorted(error.message for error in Draft202012Validator(schema).iter_errors(draft))
    require(not errors, 'Invalid route draft: ' + '; '.join(errors))
    if draft['project_id'] != ctx['project_id'] or draft['source_key'] != ctx['source_key']:
        raise RouteConflict('路线草稿与当前源绑定不符；保留旧草稿，先核对真实源')
    require(set(draft['batches']) == {b['workbench_task_id'] for b in ctx['batches']}, '草稿批次范围不符')
    choices = [draft['project_defaults']]
    for batch in ctx['batches']:
        value = draft['batches'][batch['workbench_task_id']]
        assets = {a['task']['task_id']:a for a in batch['assets'] if a['task']}
        require(set(value['asset_overrides']) <= set(assets) and set(value['included_tasks']) <= set(assets), '草稿引用未知资产任务')
        choices += [value['batch_defaults'], *value['asset_overrides'].values()]
        for key, overrides in value['asset_overrides'].items():
            require(not set(overrides).intersection(locks(assets[key])), '不得覆盖已有成果/等待项；可继续其他未锁定字段')
    for choice in choices:
        modes = choice.get('reference_modes', [])
        require(not (set(modes).intersection(('reuse_only','undecided')) and len(modes)>1), '仅沿用/待决定不能与其他参考方案混选')


def resolve(ctx, draft):
    validate_draft(ctx, draft)
    rows = []
    for batch in ctx['batches']:
        bid = batch['workbench_task_id']
        state = draft['batches'][bid]
        for asset in batch['assets']:
            task = asset['task']
            if task is None:
                continue
            locked = locks(asset)
            original = dict(reference_modes=[], image_generation=task['reference_generation']['effective_choice'], production_route=task['production']['route'])
            effective = copy.deepcopy(original)
            origins = {field:'original' for field in FIELDS}
            for layer, values in (('project',draft['project_defaults']),('batch',state['batch_defaults']),('asset',state['asset_overrides'].get(task['task_id'],{}))):
                for field, value in values.items():
                    if field not in locked:
                        effective[field] = copy.deepcopy(value)
                        origins[field] = layer
            for field in locked:
                origins[field] = 'protected'
            issues = []
            modes = effective['reference_modes']
            route = effective['production_route']
            if not modes or modes == ['undecided']:
                issues.append('完整参考方案未登记/待决定，未从生图开关反推')
            if modes == ['reuse_only'] and effective['image_generation'] == 'on':
                issues.append('只沿用资料与生图开启意向冲突，制作前需消解')
            if route == 'auto_service':
                issues.append('生产准备中选择实际服务，核对已采用参考和可交付格式')
            if route == 'other_software':
                issues.append('所选自动服务/软件尚未接通；只保留意向，不切成人工路线')
            if route == 'hybrid' and (not task['parts'] or any(p.get('route') in (None,'hybrid') for p in task['parts'])):
                issues.append('混合生产尚缺明确部件分工，不能冻结为可执行C2')
            if route == 'undecided':
                issues.append('3D生产方式待决定')
            if effective['image_generation'] == 'undecided':
                issues.append('生图选择未决定，不自动开启')
            if task['production'].get('tool_preference') and route != original['production_route']:
                issues.append('原工具偏好不随生产方式静默迁移；新工具待核')
            rows.append(dict(batch_id=bid,batch_label=batch['label'],task_id=task['task_id'],asset_id=task['asset_id'],label=task['label'],
                task_revision=task['task_revision'],design_revision=task['design_revision'],plan_ref=task['plan_ref'],
                original_batch_id=task['batch_id'],
                original=original,effective=effective,origins=origins,locked=locked,included=task['task_id'] in state['included_tasks'],
                capability=('待选服务或待接入；仅准备交接' if route == 'auto_service' else
                            '待接入；仅保留意向' if route == 'other_software' else '仅准备交接，未执行生产'),
                issues=issues,original_production_status=task['production']['status'],original_tool=task['production'].get('tool_preference'),
                protected_dimensions=task['protected_dimensions'],target_dimensions=task['target_dimensions']))
    identities = {}
    for row in rows:
        key=(row['task_id'],row['task_revision'],row['asset_id'],row['design_revision'])
        identities.setdefault(key,[]).append(row)
    for group in identities.values():
        if len({digest(r['effective']) for r in group})>1:
            for row in group:
                row['issues'].append('同一原C2在不同工作批存在不同准备意向，冻结生效任务前须消解')
    return rows


def differences(before, after):
    index = {(r['batch_id'],r['task_id']):r for r in before}
    result = []
    for row in after:
        old = index[(row['batch_id'],row['task_id'])]
        fields = {field:dict(before=old['effective'][field],after=row['effective'][field],origin=row['origins'][field])
                  for field in FIELDS if old['effective'][field]!=row['effective'][field] or old['origins'][field]!=row['origins'][field]}
        if old['included'] != row['included']:
            fields['included'] = dict(before=old['included'],after=row['included'])
        if fields:
            result.append(dict(batch_id=row['batch_id'],task_id=row['task_id'],asset_id=row['asset_id'],label=row['label'],fields=fields))
    return result


def display(field, value):
    if field == 'reference_modes':
        return '＋'.join(REFERENCE[v] for v in value) if value else '原C2未登记完整参考方案'
    if field == 'image_generation':
        return GENERATION[value]
    if field == 'production_route':
        return PRODUCTION[value]
    return '纳入交接' if value else '不纳入交接'


def brief(ctx, record, task_id):
    draft = record['draft']
    rows = [r for r in resolve(ctx,draft) if r['batch_id']==task_id and r['included']]
    require(bool(rows), '尚未勾选本批准备交接资产')
    def md(value):
        return html_module.escape(str(value)).replace('|','\\|').replace('\n',' ').replace('`','\\`')
    lines = ['|资产/任务|参考方案 / 生图意向|3D生产方式|来源与能力|','|---|---|---|---|']
    issues = []
    for row in rows:
        e = row['effective']
        lines.append('|'+ '|'.join(md(v) for v in (row['label']+' / '+row['asset_id']+' / '+row['task_id'],display('reference_modes',e['reference_modes'])+' / '+display('image_generation',e['image_generation']),display('production_route',e['production_route']),
            '；'.join(ORIGINS[row['origins'][f]] for f in FIELDS)+'；'+row['capability']))+'|')
        issues += [row['asset_id']+'：'+i for i in row['issues']]
        issues += [row['asset_id']+'：'+reason for reason in dict.fromkeys(row['locked'].values())]
    changes = ['- '+md(d['batch_id']+' / '+d['asset_id'])+'：'+md('；'.join(f+': '+display(f,v['before'])+' → '+display(f,v['after']) for f,v in d['fields'].items())) for d in record['differences']]
    source = dict(project_id=ctx['project_id'],workbench_task_id=task_id,source_key=ctx['source_key'],draft_revision=record['revision'],record_sha256=record['record_sha256'],
                  tasks=[{k:r[k] for k in ('task_id','task_revision','asset_id','design_revision','original_batch_id','plan_ref','target_dimensions','protected_dimensions')} for r in rows])
    payload = json.dumps(source,ensure_ascii=False,sort_keys=True,indent=2)
    fence = '`'*max(3,max((len(s) for s in re.findall(r'`+',payload)),default=0)+1)
    values = dict(title='本批路线与中文准备简报',scope=f'项目 {md(ctx["project_id"])}；批次 {md(task_id)}；草稿 r{record["revision"]}；本次勾选 {len(rows)} 项。',
                  rows='\n'.join(lines),changes='\n'.join(changes) or '本次有效选择无新增差异；沿用已保存记录。',
                  issues='\n'.join('- '+md(i) for i in issues) or '路线未新增未决项；不代表尺寸、参考图或制作条件均已验证。',
                  source='关联原任务/来源与未知，未改写：\n\n'+fence+'json\n'+payload+'\n'+fence)
    template = (ASSETS/'templates/batch-route-brief.md').read_text(encoding='utf-8')
    return re.sub(r'\{\{([a-z_]+)\}\}',lambda m:values[m[1]],template)


def publish(path, content):
    """Publish complete bytes without replacing an existing revision, including across processes."""
    path = Path(path)
    require(not path.parent.is_symlink() and not path.is_symlink(), '草稿目录/文件不能是符号链接')
    path.parent.mkdir(parents=True,exist_ok=True)
    temp = path.parent/('.tmp-'+secrets.token_hex(12))
    try:
        with temp.open('xb') as stream:
            stream.write(content);stream.flush();os.fsync(stream.fileno())
        os.link(temp,path)
    finally:
        temp.unlink(missing_ok=True)


class RouteStore:
    def __init__(self, snapshot, root, directory):
        self.snapshot = snapshot
        self.root = Path(root).resolve()
        directory = Path(directory).absolute()
        require(not any(p.is_symlink() for p in (directory,*directory.parents)), '草稿存放目录不能通过符号链接定位')
        self.directory = directory.resolve()
        require(self.directory != self.root, '请使用明确的项目草稿子目录，不直接使用输入根目录')
        for ref in snapshot['watch']:
            path = (self.root/ref).resolve()
            require(not path.is_relative_to(self.directory), '草稿目录不能包含已有输入/证据文件')

    def folder(self, ctx):
        path = self.directory/ctx['storage_key']
        # Windows may retain the extended prefix when another writer creates
        # a missing directory during resolve(). Normalize that spelling only;
        # keep the resolved containment and symlink checks.
        resolved = str(path.resolve())
        if resolved.startswith('\\\\?\\UNC\\'):
            resolved = '\\\\'+resolved[8:]
        elif resolved.startswith('\\\\?\\'):
            resolved = resolved[4:]
        require(not path.is_symlink() and Path(resolved).is_relative_to(self.directory), 'Unsafe draft directory')
        return path

    def latest(self, ctx):
        folder = self.folder(ctx)
        paths = sorted(folder.glob('r????????.json')) if folder.is_dir() else []
        previous = None
        for number,path in enumerate(paths,1):
            require(not path.is_symlink() and path.name==f'r{number:08d}.json', '草稿历史有缺失或非法文件')
            record = parse(path.read_text(encoding='utf-8'))
            require(isinstance(record,dict) and set(record)=={'storage_version','revision','previous_revision','created_at','draft','differences','record_sha256'}, '无效草稿记录')
            stored = record.pop('record_sha256',None)
            require(stored == digest(record), '草稿文件已被修改；保留原文件并停止写入')
            require(record.get('storage_version')=='1' and record['revision']==number and record['previous_revision']==(previous['record_sha256'] if previous else None), '草稿版本链不符')
            record['record_sha256'] = stored
            validate_draft(ctx,record['draft'])
            previous = record
        return previous

    def check_sources(self, ctx, task_ids):
        # Reuse workbench file checks; there is no write path to these inputs.
        from workbench import health
        live = health(self.snapshot,self.root)['files']
        for batch in ctx['batches']:
            if batch['workbench_task_id'] not in task_ids:
                continue
            require(not batch['errors'], '本批输入存在读取/版本冲突，先处理原记录')
            bad = [ref for ref in batch['input_refs'] if live[ref]['status']!='unchanged']
            if bad:
                raise RouteConflict('源已变化/不可读，保留草稿并停止相关保存/交接：'+'、'.join(bad))

    def state(self, task_id):
        ctx = context(self.snapshot,task_id)
        record = self.latest(ctx)
        return self.record_state(ctx,record)

    def record_state(self, ctx, record):
        draft = record['draft'] if record else initial(ctx)
        return dict(project_id=ctx['project_id'],draft=draft,revision=record['revision'] if record else 0,
                    revision_sha256=record['record_sha256'] if record else None,rows=resolve(ctx,draft),differences=[],
                    saved=record is not None,mode='preparation_only')

    def preview(self, task_id, draft):
        current = self.state(task_id)
        ctx = context(self.snapshot,task_id)
        rows = resolve(ctx,draft)
        return dict(**{k:current[k] for k in ('project_id','revision','revision_sha256','saved','mode')},
                    draft=draft,rows=rows,differences=differences(current['rows'],rows))

    def save(self, task_id, draft, expected_revision):
        ctx = context(self.snapshot,task_id)
        current = self.latest(ctx)
        rows = resolve(ctx,draft)
        before = current['draft'] if current else initial(ctx)
        affected = set(draft['batches']) if draft['project_defaults']!=before['project_defaults'] else {bid for bid in draft['batches'] if draft['batches'][bid]!=before['batches'][bid]}
        self.check_sources(ctx,affected|{task_id})
        if current and draft==current['draft']:
            return dict(**self.record_state(ctx,current),already_saved=True)
        if expected_revision != (current['record_sha256'] if current else None):
            raise RouteConflict('草稿已有新版本，保留当前未保存修改；重新读取后再比较')
        record = dict(storage_version='1',revision=current['revision']+1 if current else 1,
            previous_revision=expected_revision,created_at=datetime.now(timezone.utc).isoformat(),draft=copy.deepcopy(draft),
            differences=differences(resolve(ctx,before),rows))
        record['record_sha256'] = digest(record)
        self.check_sources(ctx,affected|{task_id})
        try:
            publish(self.folder(ctx)/f'r{record["revision"]:08d}.json',encoded(record))
        except FileExistsError:
            raise RouteConflict('另一请求已保存同一版本位置；保留当前修改并重新读取') from None
        return dict(**self.record_state(ctx,record),already_saved=False)

    def export(self, task_id, expected_revision):
        ctx = context(self.snapshot,task_id)
        record = self.latest(ctx)
        require(record is not None, '先保存项目路线草稿，再导出准备交接')
        if record['record_sha256'] != expected_revision:
            raise RouteConflict('导出版本已变化；未生成新的交接文件')
        self.check_sources(ctx,{task_id})
        text = brief(ctx,record,task_id)
        path = self.folder(ctx)/('brief-'+digest(task_id)[:16]+f'-r{record["revision"]:08d}.md')
        content = text.encode('utf-8')
        try:
            publish(path,content)
        except FileExistsError:
            require(not path.is_symlink() and path.read_bytes()==content, '已有交接文件被修改，拒绝覆盖')
        require(path.read_bytes()==content, '准备交接文件回读失败')
        import hashlib
        return dict(mode='preparation_only',revision=record['revision'],record_sha256=record['record_sha256'],file=str(path),sha256=hashlib.sha256(content).hexdigest(),text=text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('show','preview','save','export'))
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('--project-root',type=Path,required=True)
    parser.add_argument('--route-store',type=Path,required=True)
    parser.add_argument('--task',required=True)
    parser.add_argument('--draft',type=Path)
    parser.add_argument('--expected-revision')
    args = parser.parse_args()
    try:
        from workbench import load_snapshot
        store = RouteStore(load_snapshot(args.snapshot),args.project_root,args.route_store)
        if args.command=='show':
            result = store.state(args.task)
        elif args.command=='export':
            result = store.export(args.task,args.expected_revision)
        else:
            require(args.draft is not None,'--draft required')
            draft = parse(args.draft.read_text(encoding='utf-8'))
            result = store.preview(args.task,draft) if args.command=='preview' else store.save(args.task,draft,args.expected_revision)
        print(encoded(result).decode('utf-8'),end='')
    except (ValueError,OSError) as exc:
        print(str(exc),file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    sys.exit(main())

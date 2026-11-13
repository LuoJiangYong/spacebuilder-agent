"""Complete local production preparation: observed references, immutable C1/C2 and real handoff."""
import argparse
import base64
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import sys

from jsonschema import Draft202012Validator
from build_spatial_context import build_context, digest, encoded, file_hash, plan_ref, task_ref, validate_context
from route_plan import ASSETS, RouteConflict, RouteStore, context, parse, publish, require
from validate_contracts import validate
from workbench import local

CHECKS = ('coverage','direction','silhouette','parts','openings','materials','inference')
VIEWS = ('hero','front','side','top','back','material','parts')
ROUTES = ('direct_blender','external_manual','existing_asset','hybrid')
HI3D_SERVICE = {'provider': 'hi3d', 'transport': 'mcp'}
HI3D_LABEL = 'Hi3D MCP'


def copy_evidence(source,target,expected):
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.parent/('.copy-'+secrets.token_hex(12))
    try:
        with source.open('rb') as src,temp.open('xb') as dst:
            shutil.copyfileobj(src,dst);dst.flush();os.fsync(dst.fileno())
        require(file_hash(temp)==expected, '复制期间来源变化，未发布成果')
        try:os.link(temp,target)
        except FileExistsError:require(file_hash(target)==expected, '已有材料内容冲突')
    finally:temp.unlink(missing_ok=True)


def spec_digest(task):
    return digest({k:v for k,v in task.items() if k not in ('production','reference_generation','references','task_revision')})


def image_file(root, ref, expected=None):
    path = local(root,ref)
    require(path.is_file() and path.stat().st_size <= 2*1024*1024, '候选图片缺失或超过2MiB本地预览范围')
    data = path.read_bytes()
    mime = {'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp'}.get(path.suffix.lower())
    require((mime=='image/png' and data.startswith(b'\x89PNG\r\n\x1a\n') and b'IEND' in data[-12:]) or
            (mime=='image/jpeg' and data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9')) or
            (mime=='image/webp' and data.startswith(b'RIFF') and data[8:12]==b'WEBP' and int.from_bytes(data[4:8],'little')+8==len(data)),
            '只接收可预览的PNG/JPEG/WebP候选；不执行SVG/HTML')
    actual = file_hash(path)
    require(expected is None or actual==expected, '候选文件内容已变化，原观察/采用不再有效，请重新登记')
    return dict(sha256=actual,preview='data:'+mime+';base64,'+base64.b64encode(data).decode('ascii'))


def model_file(root, ref, expected=None):
    path = local(root,ref)
    require(path.is_file(), '复用模型文件未提供')
    with path.open('rb') as stream: header=stream.read(12)
    require((path.suffix.lower()=='.blend' and header.startswith(b'BLENDER')) or
            (path.suffix.lower()=='.glb' and header.startswith(b'glTF')), '复用文件限已有blend/GLB；文件识别不表示几何已验')
    actual=file_hash(path)
    require(expected is None or actual==expected, '复用模型已变化，停止冻结')
    return dict(file_ref=ref,sha256=actual,geometry='not_checked',installation='not_checked')


def adoption_binding(task, row, settings):
    selected=[c for c in settings['candidates'] if c['candidate_id'] in settings['adopted_ids']]
    return digest(dict(spec=spec_digest(task),reference_modes=row['effective']['reference_modes'],
        image_generation=row['effective']['image_generation'],views=settings['requested_views'],
        candidates=[{k:c[k] for k in ('candidate_id','sha256','view','design_revision','spec_sha256','checks','reviewer','notes')} for c in selected]))


def validate_bundle(folder):
    """Read completed bytes and run the existing C1/C2 and shared-context consumers."""
    folder=Path(folder).resolve()
    manifest=parse((folder/'manifest.json').read_text(encoding='utf-8'))
    schema=parse((ASSETS/'schemas/frozen-batch.schema.json').read_text(encoding='utf-8'))
    candidate_defs=parse((ASSETS/'schemas/batch-preparation.schema.json').read_text(encoding='utf-8'))['$defs']
    for key in ('candidate','view','check'):schema['$defs'][key]=candidate_defs[key]
    errors=sorted(e.message for e in Draft202012Validator(schema).iter_errors(manifest))
    require(not errors, '冻结清单结构不符：'+'；'.join(errors))
    require(isinstance(manifest,dict) and set(manifest)=={'batch_package_version','operation_id','binding','plan','tasks','retained','files','manifest_sha256'}, '无效冻结包清单')
    stored=manifest.pop('manifest_sha256')
    require(stored==digest(manifest) and manifest['batch_package_version']=='1', '冻结包清单被修改/不支持版本')
    manifest['manifest_sha256']=stored
    require(manifest['plan'] in manifest['files'] and all(t['file'] in manifest['files'] for t in manifest['tasks']) and
            (not manifest['tasks'] or 'spatial-context.json' in manifest['files']), '冻结清单遗漏必要文件')
    for ref,sha in manifest['files'].items():
        require(file_hash(local(folder,ref))==sha, '冻结文件被修改：'+ref)
    plan=parse(local(folder,manifest['plan']).read_text(encoding='utf-8'))
    tasks=[parse(local(folder,item['file']).read_text(encoding='utf-8')) for item in manifest['tasks']]
    require(not validate(plan), '冻结C1校验失败')
    for task,item in zip(tasks,manifest['tasks']):
        require(not validate(plan,task) and digest(task)==item['task_digest'], '冻结C2校验/摘要失败')
    if tasks:
        spatial=parse((folder/'spatial-context.json').read_text(encoding='utf-8'))
        validate_context(plan,tasks,spatial,package_root=folder/'project')
    return manifest,plan,tasks


class PreparationStore:
    def __init__(self, routes):
        self.routes=routes

    def live(self, task_id):
        ctx=context(self.routes.snapshot,task_id)
        route=self.routes.state(task_id)
        batch=next(b for b in ctx['batches'] if b['workbench_task_id']==task_id)
        assets={a['task']['task_id']:a for a in batch['assets'] if a['task']}
        rows={r['task_id']:r for r in route['rows'] if r['batch_id']==task_id}
        return ctx,route,batch,assets,rows

    def folder(self, ctx, task_id):
        path=self.routes.folder(ctx)/('prep-'+digest(task_id)[:12])
        require(not path.is_symlink(), '准备目录不能是符号链接')
        return path

    def initial(self, ctx, task_id, assets):
        return dict(preparation_version='1',source_key=ctx['source_key'],workbench_task_id=task_id,
            assets={tid:dict(tool_choice='inherit',tool_preference='',requested_views=list(a['task']['reference_generation']['requested_views']),
                part_routes={},reuse_file='',reuse_sha256='',candidates=[],adopted_ids=[],adopted_binding='') for tid,a in assets.items()})

    def validate(self, ctx, task_id, assets, document):
        schema=parse((ASSETS/'schemas/batch-preparation.schema.json').read_text(encoding='utf-8'))
        errors=sorted(e.message for e in Draft202012Validator(schema).iter_errors(document))
        require(not errors, '准备记录结构不符：'+'；'.join(errors))
        require(document['source_key']==ctx['source_key'] and document['workbench_task_id']==task_id and set(document['assets'])==set(assets), '准备记录与源/任务范围不符，保留原记录')
        for tid,s in document['assets'].items():
            task=assets[tid]['task']; ids=[c['candidate_id'] for c in s['candidates']]
            require(len(ids)==len(set(ids)) and set(s['adopted_ids'])<=set(ids), '重复或未知候选')
            require(set(s['part_routes'])<={p['part_id'] for p in task['parts']}, '未知部件分工')
            for candidate in s['candidates']:
                local(self.routes.root,candidate['file_ref'])
                require(candidate['design_revision']==task['design_revision'] and candidate['spec_sha256']==spec_digest(task), '候选不属于当前设计/规格')

    def latest(self, ctx, task_id, assets):
        folder=self.folder(ctx,task_id); previous=None
        for number,path in enumerate(sorted(folder.glob('p????????.json')) if folder.is_dir() else [],1):
            require(not path.is_symlink() and path.name==f'p{number:08d}.json', '准备历史版本有缺失/非法文件')
            record=parse(path.read_text(encoding='utf-8'))
            require(isinstance(record,dict) and set(record)=={'preparation_record_version','revision','previous_revision','route_revision','document','record_sha256'}, '无效准备版本')
            stored=record.pop('record_sha256')
            require(stored==digest(record) and record['preparation_record_version']=='1' and record['revision']==number and record['previous_revision']==(previous['record_sha256'] if previous else None), '准备版本链/内容不符')
            record['record_sha256']=stored;self.validate(ctx,task_id,assets,record['document']);previous=record
        return previous

    def assess(self, batch, assets, rows, document):
        result=[]
        for tid,asset in assets.items():
            task=asset['task'];row=rows[tid];s=document['assets'][tid];e=row['effective']; problems=[];warnings=[]; candidates=[]
            retained='production_route' in row['locked']
            selected=[c for c in s['candidates'] if c['candidate_id'] in s['adopted_ids']]
            valid_adoption=bool(selected) and s['adopted_binding']==adoption_binding(task,row,s)
            for c in s['candidates']:
                item=copy.deepcopy(c)
                try:item.update(image_file(self.routes.root,c['file_ref'],c['sha256']),file_status='read')
                except (ValueError,OSError) as exc:item.update(file_status='invalid',error=str(exc));valid_adoption &= c not in selected
                candidates.append(item)
            if selected and not valid_adoption:problems.append('参考采用已失效：候选内容/需求或观察记录改变，请重新核图并采用')
            if any(c['reviewer'].strip()=='' or c['notes'].strip()=='' or any(v!='passed' for v in c['checks'].values()) for c in selected):
                valid_adoption=False;problems.append('所选候选尚缺完整人工观察记录，或存在失败/未检查项')
            if not e['reference_modes'] or 'undecided' in e['reference_modes']:problems.append('先明确完整参考需求')
            if e['image_generation']=='undecided':problems.append('生图意向待决定，不自动开启/关闭')
            if e['reference_modes']==['reuse_only'] and e['image_generation']=='on':problems.append('只沿用资料与生图on冲突')
            needs_images=any(m in e['reference_modes'] for m in ('restore','blueprint','multiview')) or e['image_generation']=='on'
            if needs_images and not valid_adoption:problems.append('所选参考需求尚无有效采用的真实候选')
            if ('blueprint' in e['reference_modes'] or 'multiview' in e['reference_modes'] or e['image_generation']=='on') and not s['requested_views']:
                problems.append('先选择实际要求的视图，不能由图种静默推定')
            if 'multiview' in e['reference_modes'] and len(s['requested_views'])<2:problems.append('一致多视图须明确至少两个不同视图')
            checked_views={c['view'] for c in selected if e['image_generation']!='on' or c['origin']=='generated'}
            if needs_images and not set(s['requested_views'])<=checked_views:problems.append('采用候选未覆盖所需视图；生图on须对应实际返回的生成图')
            route_name = e['production_route']
            service = None
            if route_name == 'auto_service':
                selected_hi3d = s['tool_choice'] == 'set' and s['tool_preference'].strip().casefold() == HI3D_LABEL.casefold()
                inherited_hi3d = s['tool_choice'] == 'inherit' and task['production'].get('service') == HI3D_SERVICE
                if selected_hi3d or inherited_hi3d:
                    service = HI3D_SERVICE.copy()
                    if len(selected) != 1 or not valid_adoption:
                        problems.append('Hi3D MCP 单图路线需要一张当前已采用的参考')
                    if any(fmt.lower() not in ('glb', 'independent_glb') for fmt in task['deliverables']['required']):
                        problems.append('Hi3D MCP 的直接交付格式为 GLB，请核对必需交付项')
                else:
                    problems.append('请明确选择已接入的 Hi3D MCP 执行工具')
            elif route_name not in ROUTES:
                problems.append('所选生产服务/软件尚未接通，不能冻结为可执行C2')
            if s['tool_choice']=='set' and not s['tool_preference'].strip():problems.append('明确填写执行工具，或选择清除旧偏好')
            if s['tool_choice']=='inherit' and task['production'].get('tool_preference') and e['production_route']!=task['production']['route']:
                problems.append('生产路线改变，须明确保留/重设或清除原工具偏好')
            parts={p['part_id']:s['part_routes'].get(p['part_id'],p.get('route')) for p in task['parts']}
            if e['production_route']=='hybrid' and (not parts or any(v not in ROUTES or v=='hybrid' for v in parts.values())):problems.append('混合路线缺具体部件分工')
            reuse=None
            if e['production_route']=='existing_asset' or e['production_route']=='hybrid' and 'existing_asset' in parts.values():
                try:
                    require(bool(s['reuse_sha256']), '请核对并绑定实际复用文件')
                    reuse=model_file(self.routes.root,s['reuse_file'],s['reuse_sha256']);warnings.append('复用模型仅文件/hash已读；几何、安装及视觉未复验')
                except (ValueError,OSError) as exc:problems.append(str(exc))
            if any('不同准备意向' in issue for issue in row['issues']):problems.append('同一C2跨工作批意向冲突，先消解')
            if not selected and any(ref['status']=='needs_revision' for ref in task['references']):problems.append('旧参考有冲突，请明确采用替代候选或修订原任务')
            original_refs=[]
            source_map={item['source_id']:item for item in batch['sources']}
            for ref in task['references']:
                source=source_map[ref['source_ref']]
                original_refs.append(dict(reference=ref,file=source['file']))
                if not selected and source['file']['status']!='read':problems.append('旧参考文件未实际读取，请提供或明确采用替代集合')
            if task['unresolved']:warnings.append('原任务未决项原样保留，准备通过不表示生产硬项通过')
            result.append(dict(task_id=tid,asset_id=task['asset_id'],label=task['label'],included=row['included'],retained=retained,
                effective=e,adoption_valid=valid_adoption,candidates=candidates,reuse=reuse,original_references=original_refs,
                service=service,
                original_task_ref=task_ref(task),requested_views=s['requested_views'],part_routes=parts,
                tool_preference=None if s['tool_choice']=='clear' else s['tool_preference'].strip() if s['tool_choice']=='set' else task['production'].get('tool_preference'),
                blockers=[] if retained else list(dict.fromkeys(problems)),warnings=warnings,
                state='retained' if retained else 'blocked' if problems else 'ready'))
        return result

    def state(self, task_id, document=None):
        ctx,route,batch,assets,rows=self.live(task_id);record=self.latest(ctx,task_id,assets)
        document=copy.deepcopy(document if document is not None else record['document'] if record else self.initial(ctx,task_id,assets))
        self.validate(ctx,task_id,assets,document)
        previous=record['document'] if record else self.initial(ctx,task_id,assets)
        differences=[dict(task_id=tid,label=assets[tid]['task']['label'],fields=[key for key,value in settings.items() if value!=previous['assets'][tid][key]]) for tid,settings in document['assets'].items() if settings!=previous['assets'][tid]]
        return dict(mode='production_preparation',document=document,revision=record['revision'] if record else 0,
            revision_sha256=record['record_sha256'] if record else None,route_revision=route['revision_sha256'],
            rows=self.assess(batch,assets,rows,document),differences=differences,bundles=self.history(task_id),source_current=self.source_current(ctx,task_id))

    def source_current(self,ctx,task_id):
        try:self.routes.check_sources(ctx,{task_id});return True
        except (ValueError,OSError):return False

    def save(self, task_id, document, expected_revision, route_revision):
        ctx,route,batch,assets,rows=self.live(task_id)
        require(route['saved'], '先保存路线草稿')
        if route_revision!=route['revision_sha256']:raise RouteConflict('路线已有新版本；保留准备修改并重读')
        self.routes.check_sources(ctx,{task_id});self.validate(ctx,task_id,assets,document)
        current=self.latest(ctx,task_id,assets)
        if current and document==current['document'] and route_revision==current['route_revision']:
            result=self.state(task_id,document)
            result.update(revision=current['revision'],revision_sha256=current['record_sha256'],route_revision=route_revision)
            return result
        if expected_revision!=(current['record_sha256'] if current else None):raise RouteConflict('准备记录已有新版本；保留本页修改并重读')
        record=dict(preparation_record_version='1',revision=current['revision']+1 if current else 1,previous_revision=expected_revision,route_revision=route_revision,document=copy.deepcopy(document))
        record['record_sha256']=digest(record)
        # Recheck the route immediately before exclusive publication.
        if self.routes.state(task_id)['revision_sha256']!=route_revision:raise RouteConflict('路线在保存期间改变')
        self.routes.check_sources(ctx,{task_id})
        try:publish(self.folder(ctx,task_id)/f'p{record["revision"]:08d}.json',encoded(record))
        except FileExistsError:raise RouteConflict('另一页面已保存此准备版本；保留修改并重读') from None
        result=self.state(task_id,document)
        result.update(revision=record['revision'],revision_sha256=record['record_sha256'],route_revision=route_revision)
        return result

    def inspect(self, task_id, asset_task_id, file_ref, view, origin, design_revision):
        ctx,route,batch,assets,rows=self.live(task_id)
        require(asset_task_id in assets and view in VIEWS and origin in ('original','generated'), '未知资产/视图/来源类型')
        task=assets[asset_task_id]['task'];require(design_revision==task['design_revision'], '候选设计版本不同，不能静默换设计')
        image=image_file(self.routes.root,file_ref)
        return dict(candidate_id='candidate-'+digest([file_ref,image['sha256'],view])[:20],file_ref=file_ref,sha256=image['sha256'],
            view=view,origin=origin,design_revision=design_revision,spec_sha256=spec_digest(task),reviewer='',notes='',checks={k:'not_checked' for k in CHECKS})

    def adopt(self, task_id, document, asset_task_id):
        ctx,route,batch,assets,rows=self.live(task_id);self.validate(ctx,task_id,assets,document)
        require(asset_task_id in assets, '未知资产任务')
        result=copy.deepcopy(document);s=result['assets'][asset_task_id]
        require(bool(s['adopted_ids']), '先勾选实际查看过的候选')
        for c in s['candidates']:
            if c['candidate_id'] not in s['adopted_ids']:continue
            image_file(self.routes.root,c['file_ref'],c['sha256'])
            require(c['reviewer'].strip() and c['notes'].strip() and all(v=='passed' for v in c['checks'].values()), '采用前逐项填写真实观察；失败/未检查不能采用')
        s['adopted_binding']=adoption_binding(assets[asset_task_id]['task'],rows[asset_task_id],s)
        return self.state(task_id,result)

    def reuse(self,file_ref):return model_file(self.routes.root,file_ref)

    def saved(self,task_id,expected_revision,route_revision):
        ctx,route,batch,assets,rows=self.live(task_id);record=self.latest(ctx,task_id,assets)
        require(record is not None, '先保存准备记录')
        if expected_revision!=record['record_sha256'] or route_revision!=route['revision_sha256']:raise RouteConflict('路线/准备版本已变化，未生成新成果')
        self.routes.check_sources(ctx,{task_id})
        return ctx,route,batch,assets,rows,record

    def instructions(self,task_id,expected_revision,route_revision):
        from prepare_references import render
        ctx,route,batch,assets,rows,record=self.saved(task_id,expected_revision,route_revision)
        lines=['# 本批参考准备指令','', '仅准备；没有调用工具/发送资料/生成图片。蓝图文字不是已核实尺寸。','']
        for tid,a in assets.items():
            if not rows[tid]['included'] or 'production_route' in rows[tid]['locked']:continue
            task=copy.deepcopy(a['task']);s=record['document']['assets'][tid];e=rows[tid]['effective'];gen=task['reference_generation']
            require(e['image_generation']!='on' or s['requested_views'], '生图on先明确视图')
            gen.update(choice=e['image_generation'],effective_choice=e['image_generation'],specificity='asset',requested_views=s['requested_views'],status='planned' if e['image_generation']=='on' else 'not_requested')
            if e['image_generation']=='on':gen['execution']='user_handoff'
            lines += ['## '+task['label'],'参考需求：'+'、'.join(e['reference_modes']),render(batch['plan'],task,reference_modes=e['reference_modes'])]
        content='\n'.join(lines)
        op=digest([task_id,route_revision,expected_revision]);path=self.folder(ctx,task_id)/('reference-instructions-'+op+'.md')
        try:publish(path,content.encode('utf-8'))
        except FileExistsError:require(path.read_text(encoding='utf-8')==content, '已有准备指令被修改，拒绝覆盖')
        require(path.read_text(encoding='utf-8')==content, '指令回读失败')
        return dict(file=str(path),sha256=file_hash(path),text=content,generated_images=False)

    def history(self,task_id):
        ctx,route,batch,assets,rows=self.live(task_id)
        folder=self.folder(ctx,task_id);results=[]
        for path in sorted(folder.glob('frozen-*.json')) if folder.is_dir() else []:
            try:
                receipt=self.read_receipt(ctx,task_id,path.stem.removeprefix('frozen-'))
                results.append(dict(operation_id=receipt['operation_id'],state='read',route_revision=receipt['binding']['route_revision'],preparation_revision=receipt['binding']['preparation_revision']))
            except (ValueError,OSError,KeyError) as exc:results.append(dict(operation_id=path.stem.removeprefix('frozen-'),state='invalid',error=str(exc)))
        return results

    def read_receipt(self,ctx,task_id,operation_id):
        require(isinstance(operation_id,str) and len(operation_id)==64 and all(c in '0123456789abcdef' for c in operation_id), '无效操作ID')
        folder=self.folder(ctx,task_id);path=folder/('frozen-'+operation_id+'.json')
        require(not path.is_symlink(), '完成回执不能是符号链接')
        receipt=parse(path.read_text(encoding='utf-8'))
        require(set(receipt)=={'operation_id','attempt','manifest_sha256'} and receipt['operation_id']==operation_id, '无效完成回执')
        attempt=local(folder,receipt['attempt'])
        require(attempt.name=='manifest.json', '无效成果入口')
        manifest,plan,tasks=validate_bundle(attempt.parent)
        require(manifest['manifest_sha256']==receipt['manifest_sha256'] and manifest['operation_id']==operation_id, '完成回执与冻结包不符')
        return manifest

    def readback(self,task_id,operation_id):
        ctx,route,batch,assets,rows=self.live(task_id);manifest=self.read_receipt(ctx,task_id,operation_id)
        receipt=parse((self.folder(ctx,task_id)/('frozen-'+operation_id+'.json')).read_text(encoding='utf-8'))
        folder=local(self.folder(ctx,task_id),receipt['attempt']).parent
        latest=self.latest(ctx,task_id,assets)
        ready=latest is not None and not any(r['blockers'] for r in self.assess(batch,assets,rows,latest['document']) if r['included'])
        return dict(operation_id=operation_id,folder=str(folder),manifest=manifest,text=(folder/'handoff.md').read_text(encoding='utf-8'),
            current=manifest['binding']['route_revision']==route['revision_sha256'] and latest is not None and manifest['binding']['preparation_revision']==latest['record_sha256'] and self.source_current(ctx,task_id) and ready,
            production_executed=False)

    def freeze(self,task_id,expected_revision,route_revision):
        from build_handoff import render
        ctx,route,batch,assets,rows,record=self.saved(task_id,expected_revision,route_revision)
        document=record['document'];assessed=self.assess(batch,assets,rows,document)
        selected=[r for r in assessed if r['included']]
        require(bool(selected), '先选择本批资产')
        blockers=[r['label']+'：'+'；'.join(r['blockers']) for r in selected if r['blockers']]
        require(not blockers, '冻结未完成：'+' / '.join(blockers))
        operation_id=digest(dict(source_key=ctx['source_key'],task_id=task_id,route_revision=route_revision,preparation_revision=expected_revision))
        folder=self.folder(ctx,task_id);receipt_path=folder/('frozen-'+operation_id+'.json')
        if receipt_path.exists():return self.readback(task_id,operation_id)
        require(not (folder/'a').is_symlink(), '准备attempt目录不能是符号链接')
        attempt=folder/'a'/secrets.token_hex(6);attempt.mkdir(parents=True,exist_ok=False)
        project=attempt/'project';project.mkdir()
        def write(ref,data):
            path=local(attempt,ref);path.parent.mkdir(parents=True,exist_ok=True);publish(path,data)
        plan=copy.deepcopy(batch['plan']);original_plan=copy.deepcopy(plan);tasks=[];entries=[];retained=[]
        for source in batch['sources']:
            info=source['file']
            if 'local_ref' in source and info['status']=='read' and not source['local_ref'].startswith('resource:'):
                data=local(self.routes.root,info['project_ref']).read_bytes();target=local(project,source['local_ref'])
                target.parent.mkdir(parents=True,exist_ok=True)
                if target.exists():require(target.read_bytes()==data, '来源路径冲突')
                else:publish(target,data)
        for r in selected:
            tid=r['task_id'];old=assets[tid]['task'];s=document['assets'][tid];row=rows[tid]
            if r['retained']:
                retained.append(dict(task_ref=task_ref(old),status=old['production']['status'],reason='沿用原等待/回收/完成记录，不派新生产任务'));continue
            task=copy.deepcopy(old);task['task_revision']=old['task_revision']+'-prep-'+operation_id[:12]
            if s['adopted_ids']:task['references']=[]  # Explicitly adopted replacement set; original task/files remain intact.
            task['production'].update(route=row['effective']['production_route'],status='planned')
            task['production'].pop('service', None)
            if r['service']:
                task['production']['service'] = r['service']
            if s['tool_choice']=='clear':task['production'].pop('tool_preference',None)
            elif s['tool_choice']=='set':task['production']['tool_preference']=s['tool_preference'].strip()
            for part in task['parts']:
                if part['part_id'] in s['part_routes']:part['route']=s['part_routes'][part['part_id']]
            for c in s['candidates']:
                if c['candidate_id'] not in s['adopted_ids']:continue
                image_file(self.routes.root,c['file_ref'],c['sha256'])
                source_id='prepared-'+digest([tid,c['candidate_id']])[:24]
                ref='refs/'+c['sha256'][:20]+Path(c['file_ref']).suffix.lower()
                target=local(project,ref);data=local(self.routes.root,c['file_ref']).read_bytes()
                if not target.exists():target.parent.mkdir(parents=True,exist_ok=True);publish(target,data)
                require(file_hash(target)==c['sha256'], '候选复制回读不符')
                plan['sources'].append(dict(source_id=source_id,kind='generated_reference' if c['origin']=='generated' else 'image',local_ref=ref,sha256=c['sha256']))
                task['references'].append(dict(reference_id=source_id,source_ref=source_id,view=c['view'],design_revision=task['design_revision'],origin=c['origin'],status='checked'))
            gen=task['reference_generation'];choice=row['effective']['image_generation']
            gen.update(choice=choice,effective_choice=choice,specificity='asset',requested_views=s['requested_views'],status='checked' if choice=='on' else 'not_requested')
            if choice=='on':gen['execution']='user_handoff'
            entry=dict(file='tasks/'+digest(tid)[:24]+'.json',task_digest='',original_task_ref=task_ref(old),reference_modes=row['effective']['reference_modes'],
                adoption_binding=s['adopted_binding'],observations=[c for c in s['candidates'] if c['candidate_id'] in s['adopted_ids']],reuse=r['reuse'])
            if r['reuse'] is not None:
                reuse=copy.deepcopy(r['reuse']);ref='models/'+reuse['sha256'][:20]+Path(reuse['file_ref']).suffix.lower()
                copy_evidence(local(self.routes.root,reuse['file_ref']),local(project,ref),reuse['sha256'])
                reuse.update(source_file_ref=reuse['file_ref'],file_ref=ref);entry['reuse']=reuse
            tasks.append(task);entries.append(entry)
        if plan!=original_plan:plan['scene_revision']=original_plan['scene_revision']+'-prep-'+operation_id[:12]
        for task,entry in zip(tasks,entries):
            task['plan_ref']={key:plan[key] for key in task['plan_ref']}
            require(not validate(plan,task), '新C1/C2校验失败：'+'；'.join(validate(plan,task)))
            entry['task_digest']=digest(task);write(entry['file'],encoded(task))
        write('plan.json',encoded(plan))
        if tasks:
            request=dict(request_version='1',plan_ref=plan_ref(plan),base_evidence=None,
                spaces=[dict(space_id=sid,measure_refs=[]) for sid in batch['space_ids']],
                task_scopes=[dict(task_ref=task_ref(t),space_refs=batch['space_ids']) for t in tasks])
            spatial=build_context(plan,tasks,request,package_root=project);write('spatial-context.json',encoded(spatial))
        manifest=dict(batch_package_version='1',operation_id=operation_id,binding=dict(source_key=ctx['source_key'],route_revision=route_revision,preparation_revision=expected_revision,workbench_task_id=task_id,original_plan_digest=digest(original_plan)),
            plan='plan.json',tasks=entries,retained=retained,files={})
        handoff=render(plan,tasks,spatial_context=spatial,package_root=project,preparation=manifest) if tasks else '# 本批仅沿用已有记录\n\n没有创建新生产任务。\n'
        handoff+='\n## 本次冻结结果\n\n仅冻结准备规格；未执行模型/生图/收费/上传。旧C3仍关联旧任务，不自动重绑。未知尺寸、原标准/未决项保持；原基底只作旧证据，新上下文未进行几何复验。\n'
        if retained:handoff+='\n沿用记录：\n'+json.dumps(retained,ensure_ascii=False,indent=2)+'\n'
        write('handoff.md',handoff.encode('utf-8'))
        manifest['files']={p.relative_to(attempt).as_posix():file_hash(p) for p in attempt.rglob('*') if p.is_file()}
        manifest['manifest_sha256']=digest(manifest);write('manifest.json',encoded(manifest));validate_bundle(attempt)
        self.saved(task_id,expected_revision,route_revision)
        # Candidate files/reuse inputs are checked again after all consumers finish.
        require(not any(r['blockers'] for r in self.assess(batch,assets,rows,document) if r['included']), '准备期间候选/模型变化，未发布成功回执')
        receipt=dict(operation_id=operation_id,attempt=(attempt/'manifest.json').relative_to(folder).as_posix(),manifest_sha256=manifest['manifest_sha256'])
        try:publish(receipt_path,encoded(receipt))
        except FileExistsError:self.read_receipt(ctx,task_id,operation_id)
        return self.readback(task_id,operation_id)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('show','preview','save','adopt','inspect','reuse','instructions','freeze','readback'))
    parser.add_argument('snapshot',type=Path);parser.add_argument('--project-root',type=Path,required=True);parser.add_argument('--route-store',type=Path,required=True);parser.add_argument('--task',required=True)
    parser.add_argument('--document',type=Path);parser.add_argument('--expected-revision');parser.add_argument('--route-revision');parser.add_argument('--asset-task');parser.add_argument('--file');parser.add_argument('--view',choices=VIEWS);parser.add_argument('--origin',choices=('original','generated'));parser.add_argument('--design-revision');parser.add_argument('--operation-id')
    args=parser.parse_args()
    try:
        from workbench import load_snapshot
        store=PreparationStore(RouteStore(load_snapshot(args.snapshot),args.project_root,args.route_store))
        if args.command=='show':result=store.state(args.task)
        elif args.command in ('preview','save','adopt'):
            require(args.document is not None,'--document required');document=parse(args.document.read_text(encoding='utf-8'))
            result=store.state(args.task,document) if args.command=='preview' else store.save(args.task,document,args.expected_revision,args.route_revision) if args.command=='save' else store.adopt(args.task,document,args.asset_task)
        elif args.command=='inspect':result=store.inspect(args.task,args.asset_task,args.file,args.view,args.origin,args.design_revision)
        elif args.command=='reuse':result=store.reuse(args.file)
        elif args.command=='readback':result=store.readback(args.task,args.operation_id)
        else:result=getattr(store,args.command)(args.task,args.expected_revision,args.route_revision)
        print(encoded(result).decode('utf-8'),end='');return 0
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);return 1


if __name__=='__main__':sys.exit(main())

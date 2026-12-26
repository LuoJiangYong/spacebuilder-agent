"""Freeze, render, reproduce and deliver native stills from a completed edit version."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import shutil
import struct
import sys

from preview_delivery import copy_checked, label, seal_package, sha, staged, task_binding, tour_stations
from production_run import seal, sealed
from scene_edit import EditStore, native, require, schema, write, writer_lock
from workbench import ASSETS, load_snapshot, local, read_json


def check_plan(plan, state, task):
    schema('still-render.schema.json', plan)
    label(plan['label'])
    views = plan['views']
    ids = {view['id'] for view in views}
    require(len(views)==len(ids), '机位 ID 重复')
    rooms = [room for room in task['plan']['spaces']
             if room['space_id'] in task['space_ids'] and room.get('boundary')]
    tour_stations([{key: view[key] for key in ('label','room','eye','target')} for view in views], rooms)
    by_id = {row['instance_id']: row['room_ref'] for row in state['native']['instances']}
    for view in views:
        require(all(by_id.get(subject)==view['room'] for subject in view['subjects']),
                '构图主体需要匹配实际室内实例及房间')
    require(all(light['eye']!=light['target'] for light in plan['recipe']['lights']), '布光位置与目标不能相同')
    return plan


def initialise(snapshot_path, edit_store, blender, specification, folder):
    store = EditStore(edit_store,blender)
    store.originals()
    state = store.head()
    snapshot_path = Path(snapshot_path).resolve()
    snapshot = load_snapshot(snapshot_path)
    task_id = state['config']['task_id']
    binding = task_binding(snapshot,task_id)
    plan_ref = state['config']['plan']
    require(binding['plan']==state['plan_ref'] and binding['plan_sha256']==store.binding['inputs'][plan_ref],
            '静帧任务与当前 C1 来源不一致')
    task = next(row for row in snapshot['tasks'] if row['workbench_task_id']==task_id)
    plan = check_plan(read_json(Path(specification)),state,task)
    source = dict(revision=state['revision'], model=state['model'], sha256=state['files'][state['model']])
    definition = dict(still_run_version='1', edit_store=str(store.folder), snapshot=str(snapshot_path),
                      binding=binding, source=source, plan=plan)
    folder = Path(folder)
    folder.mkdir(parents=True,exist_ok=False)
    return seal(folder/'render-run.json',definition,'run_sha256')


def image_record(folder, image):
    path = local(folder,image['ref'])
    with path.open('rb') as stream:
        header = stream.read(24)
    require(len(header)==24 and header[:16]==b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR'
            and struct.unpack('>II',header[16:])==(image['width'],image['height']),
            'PNG 头或实际分辨率不吻合')
    return dict(image, sha256=sha(path))


class Stills:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.definition = sealed(self.folder/'render-run.json','run_sha256')
        self.project = self.definition['still_run_version'] in ('project-1', 'project-2')
        require(self.project or self.definition['still_run_version']=='1', '静帧任务记录版本不受支持')
        self.plan = self.definition['plan']
        self.known = {view['id']: view for view in self.plan['views']}

    def active(self, blender):
        if self.project:
            from project_stills import active
            return active(self, blender)
        store = EditStore(self.definition['edit_store'],blender)
        store.originals()
        state = store.head()
        source = self.definition['source']
        current = dict(revision=state['revision'],model=state['model'],sha256=state['files'][state['model']])
        require(current==source, '原生版本已变化，按当前源新建静帧任务')
        snapshot = load_snapshot(self.definition['snapshot'])
        require(task_binding(snapshot,state['config']['task_id'])==self.definition['binding'], '工作台来源已变化')
        return state, local(store.folder,source['model'])

    def receipt(self, phase, *, index_only=False):
        path = self.folder/(phase+'.json')
        if not path.is_file():
            return None
        record = sealed(path,'receipt_sha256')
        require(record['run_sha256']==self.definition['run_sha256'] and record['phase']==phase, '静帧结果来源不一致')
        if not index_only:
            for ref, expected in record['files'].items():
                require(sha(local(self.folder,ref))==expected, '静帧产物已变化: '+ref)
        return record

    def selection(self, phase, choices):
        if phase=='sample':
            require(not choices, '诊断与样张使用冻结的全部候选机位')
            return list(self.known)
        sampled = self.receipt('sample')
        require(sampled, '先完成实际诊断及样张')
        if phase=='repeat':
            require(not choices, '复渲沿用已交付选择')
            previous = self.receipt('final')
            require(previous, '先完成所选正式渲染')
            return previous['selected']
        allowed = {key for key,row in sampled['views'].items() if 'sample' in row and row['framing']['status']=='passed'}
        require(choices and len(choices)==len(set(choices)) and all(key in allowed for key in choices),
                '请选择已有合格样张的机位')
        return [key for key in self.known if key in choices]

    def execute(self, phase, blender, choices=(), timeout=600, recover=False):
        with writer_lock(self.folder,recover):
            selected = self.selection(phase,choices)
            state, model = self.active(blender)
            previous = self.receipt(phase)
            if previous:
                require(previous['selected']==selected, '本任务已封存所选机位，变更选择需新建记录')
                return previous
            attempt = self.folder/'attempts'/(phase+'-'+secrets.token_hex(6))
            attempt.parent.mkdir(exist_ok=True)
            try:
                worker = 'blender_project_stills.py' if self.project else 'blender_stills.py'
                result = native(blender,model,state['config'],phase,attempt,worker=worker,
                                expected=state['native'],recipe=self.plan['recipe'],
                                views=[self.known[key] for key in selected],timeout=timeout)
                if self.project:
                    from project_stills import check_result, clean_png
                    check_result(self, phase, selected, result)
                    for path in attempt.glob('*.png'):
                        clean_png(path)
                data = self.collect(phase,selected,result,attempt)
                if phase=='repeat':
                    self.check_repeat(data)
                self.active(blender)
                return seal(self.folder/(phase+'.json'),data,'receipt_sha256')
            except (OSError, ValueError, TypeError, KeyError) as exc:
                if attempt.is_dir():
                    write(attempt/'failure.json',dict(phase=phase, selected=selected,
                          status='failed', at=datetime.now(timezone.utc).isoformat(),
                          reason=str(exc)[:2300]))
                raise

    def collect(self, phase, selected, result, attempt):
        require(result['phase']==phase and result['geometry']=='matched' and set(result['views'])==set(selected),
                '后台渲染未完成来源或机位核对')
        role_set = {'diagnostic','sample'} if phase=='sample' else {'image'}
        views = {}
        for iid, result_view in result['views'].items():
            expected = ({'diagnostic','sample'} if result_view['framing']['status']=='passed' else {'diagnostic'}
                        ) if phase=='sample' else {'image'}
            require(role_set.intersection(result_view)==expected, '后台缺少实际机位成果')
            row = {'framing': result_view['framing']}
            for role in expected:
                photo = image_record(attempt,result_view[role])
                photo['ref'] = (attempt/photo['ref']).relative_to(self.folder).as_posix()
                row[role] = photo
            views[iid] = row
        files = {file.relative_to(self.folder).as_posix(): sha(file)
                 for file in sorted(attempt.iterdir()) if file.is_file()}
        return dict(run_sha256=self.definition['run_sha256'], phase=phase, selected=selected, files=files,
                    geometry=result['geometry'], contacts=result['contacts'], settings=result['settings'], views=views)

    def check_repeat(self, repeat):
        final = self.receipt('final')
        require(final['settings']==repeat['settings'] and final['contacts']==repeat['contacts'],
                '复渲环境、设备或接触读数不一致')
        for key in final['selected']:
            a, b = final['views'][key], repeat['views'][key]
            require(a['framing']==b['framing'] and a['image']['pixel_sha256']==b['image']['pixel_sha256'],
                    '复渲的机位或像素摘要不一致: '+key)

    def public(self, *, index_only=False):
        sample, final, repeat = (self.receipt(phase, index_only=index_only) for phase in ('sample','final','repeat'))
        views = []
        for iid, spec in self.known.items():
            captured = (sample or {}).get('views',{}).get(iid)
            produced = (final or {}).get('views',{}).get(iid)
            reproduced = (repeat or {}).get('views',{}).get(iid)
            row = dict(spec,status='pending',files={})
            if captured:
                row.update(framing=captured['framing'],status='sampled' if 'sample' in captured else captured['framing']['status'])
                row['files'].update({key: captured[key] for key in ('diagnostic','sample') if key in captured})
            if produced:
                row.update(status='rendered')
                row['files']['final'] = produced['image']
            if reproduced:
                row.update(status='reproduced',repeat_seconds=reproduced['image']['seconds'])
            views.append(row)
        failures = [read_json(path)['phase'] for path in sorted((self.folder/'attempts').glob('*/failure.json'))]
        return dict(kind='stills',label=self.plan['label'], source=dict(provider='Blender',
                    version=self.definition['source']['revision'],model_sha256=self.definition['source']['sha256']),
                    plan_ref=self.definition['binding']['plan'], recipe=self.plan['recipe'],
                    settings=(final or sample or {}).get('settings'), checks=dict(
                        geometry=(final or sample or {}).get('geometry'), contacts=(final or sample or {}).get('contacts',[])),
                    views=views, failures=failures)

    def package(self, output, *, choices=None, walkthrough=None):
        if self.project:
            from project_gallery import package
            return package(self, output, choices=choices, walkthrough=walkthrough)
        require(choices is None and walkthrough is None, '仅整屋任务支持选图与组合交付')
        document = self.public()
        require(document['settings'] is not None, '先完成实际诊断与样张')
        with staged(output) as stage:
            for view in document['views']:
                for role, image in view['files'].items():
                    ref = 'images/'+view['id']+'-'+role+'.png'
                    copy_checked(local(self.folder,image['ref']),stage/ref,image['sha256'])
                    image['ref'] = ref
            for name in ('stills.js','style.css','common.js'):
                shutil.copyfile(ASSETS/'delivery'/name, stage/name)
            shutil.copyfile(ASSETS/'delivery/stills.html',stage/'index.html')
            return seal_package(stage,output,self.definition['binding'],document)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command',required=True)
    init = commands.add_parser('init')
    init.add_argument('snapshot',type=Path)
    init.add_argument('spec',type=Path)
    init.add_argument('run',type=Path)
    init.add_argument('--edit-store',type=Path,required=True)
    init.add_argument('--blender',type=Path,required=True)
    project = commands.add_parser('init-project')
    for arg in ('snapshot', 'spec', 'run'):
        project.add_argument(arg, type=Path)
    for arg in ('preview-store', 'project-root', 'blender'):
        project.add_argument('--'+arg, type=Path, required=True)
    project.add_argument('--revision', required=True)
    capture = commands.add_parser('init-selected', help='Freeze one selected native version and independent views')
    capture.add_argument('--merge-store', type=Path)
    for arg in ('snapshot', 'spec', 'run'):
        capture.add_argument(arg, type=Path)
    for arg in ('selection', 'project-root', 'blender', 'resume'):
        capture.add_argument('--'+arg, type=Path, required=arg!='resume')
    for phase in ('sample','final','repeat'):
        step = commands.add_parser(phase)
        step.add_argument('run',type=Path)
        step.add_argument('--blender',type=Path,required=True)
        step.add_argument('--timeout',type=int,default=600,choices=range(30,1801),metavar='30–1800')
        step.add_argument('--recover',action='store_true')
        if phase=='final':
            step.add_argument('--view',action='append',required=True)
    commands.add_parser('status').add_argument('run',type=Path)
    review = commands.add_parser('review', help='Read the current proof or append a production review')
    review.add_argument('run', type=Path)
    review.add_argument('--submit', type=Path)
    review.add_argument('--recover', action='store_true')
    pack = commands.add_parser('pack')
    pack.add_argument('run',type=Path)
    pack.add_argument('output',type=Path)
    pack.add_argument('--view',action='append',help='Include only this reproduced view, repeatable')
    pack.add_argument('--walkthrough',type=Path,help='Include the verified movie anchored to a selected view')
    args = parser.parse_args()
    try:
        if args.command == 'init-selected':
            from project_capture import initialise_selection
            result = initialise_selection(args)
        elif args.command == 'init-project':
            from project_stills import initialise as project_initialise
            result = project_initialise(args)
        elif args.command=='init':
            result = initialise(args.snapshot,args.edit_store,args.blender,args.spec,args.run)
        else:
            run = Stills(args.run)
            if args.command=='status':
                result = run.public()
            elif args.command=='review':
                from project_visual import review_state, submit_review
                result = (submit_review(run, read_json(args.submit), args.recover) if args.submit
                          else review_state(run))
            elif args.command=='pack':
                result = run.package(args.output, choices=args.view, walkthrough=args.walkthrough)
            else:
                result = run.execute(args.command,args.blender,getattr(args,'view',()),args.timeout,args.recover)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(str(exc),file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    sys.exit(main())

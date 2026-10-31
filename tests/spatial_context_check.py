"""Read-only C2 context integration against an explicitly supplied existing F1-B fixture base."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

parser=argparse.ArgumentParser()
parser.add_argument('--skill-root',type=Path,default=Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent')
parser.add_argument('--base',type=Path,required=True);parser.add_argument('--base-report',type=Path,required=True)
parser.add_argument('--blender',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args(); skill=args.skill_root.resolve(); out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(skill/'scripts'))
from build_spatial_context import digest,encoded
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
model=args.base.resolve(); report=args.base_report.resolve()
original={str(p):sha(p) for p in [model,report,skill/'scripts/build_spatial_context.py',skill/'scripts/build_handoff.py',
    *[p for p in (skill/'assets/examples/space-base-demo').rglob('*') if p.is_file()],
    *[p for p in (skill/'assets/examples/spatial-context-demo').rglob('*') if p.is_file()]]}
root=out/'input-root';shutil.copytree(skill/'assets/examples/space-base-demo',root)
(root/'tasks').mkdir();(root/'base').mkdir()
for letter in ('a','b'):shutil.copy2(skill/('assets/examples/spatial-context-demo/consumer-'+letter+'.json'),root/('tasks/'+letter+'.json'))
shutil.copy2(model,root/'base/room.blend');shutil.copy2(report,root/'base/room.blend.report.json')
request=load(skill/'assets/examples/spatial-context-demo/request.json')
request['base_evidence']=dict(model_ref='base/room.blend',report_ref='base/room.blend.report.json')
save(root/'request-native.json',request)
plan=root/'plan.json';tasks=[root/'tasks/a.json',root/'tasks/b.json'];commands=[]
def run(case,command,expected=0,contains=None):
    p=subprocess.run(list(map(str,command)),capture_output=True,text=True,encoding='utf-8',errors='replace')
    (out/(case+'.log')).write_text(p.stdout+p.stderr,encoding='utf-8')
    commands.append(dict(case=case,command=list(map(str,command)),returncode=p.returncode,expected=expected))
    save(out/'commands.json',commands)
    assert p.returncode==expected,(case,p.stdout[-4500:],p.stderr[-1800:])
    if contains:assert contains in p.stdout+p.stderr,(case,p.stdout,p.stderr)
def create(case,req,dest,*,p=plan,ts=tasks,resource_root=root,blender=True,**kwargs):
    command=[sys.executable,'-X','utf8',skill/'scripts/build_spatial_context.py',p]
    for t in ts:command+=['--task',t]
    command+=['--request',req,'--package-root',resource_root,'--output',dest]
    if blender:command+=['--blender',args.blender]
    run(case,command,**kwargs)
def handoff(case,context,dest,*,p=plan,ts=tasks,blender=True,**kwargs):
    command=[sys.executable,'-X','utf8',skill/'scripts/build_handoff.py',p]
    for t in ts:command+=['--task',t]
    command+=['--context',context,'--context-root',root,'--output',dest]
    if blender:command+=['--blender',args.blender]
    run(case,command,**kwargs)

context=out/'context-native.json'
create('native-context',root/'request-native.json',context)
handoff('native-handoff',context,out/'handoff-native.md')
packet=load(context)
assert packet['base_evidence']['status']=='native_and_report_matched'
assert len(packet['base_evidence']['objects'])==7 and packet['base_evidence']['unbuilt_elements']==['ceiling']
text=(out/'handoff-native.md').read_text(encoding='utf-8')
blocks=[json.loads(x) for x in re.findall(r'```json\n(.*?)\n```',text,re.S)]
assert [b['task'] for b in blocks]==[load(t) for t in tasks]
shared=[b['spatial_context']['shared_space'] for b in blocks]
assert {s['context_digest'] for s in shared}=={packet['context_digest']}
assert shared[0]['spaces']==shared[1]['spaces'] and shared[0]['coordinate_frame']==shared[1]['coordinate_frame']
assert shared[0]['task_dimensions']['height']['value'] is None
assert all(s['base_evidence']['status']=='native_and_report_matched' for s in shared)

plan_only=copy.deepcopy(request);plan_only['base_evidence']=None;save(root/'request-plan-only.json',plan_only)
create('plan-only-context',root/'request-plan-only.json',out/'context-plan-only.json',blender=False)
handoff('plan-only-handoff',out/'context-plan-only.json',out/'handoff-plan-only.md',blender=False)
assert load(out/'context-plan-only.json')['base_evidence']['status']=='not_provided'
before=sha(context);create('overwrite-rejected',root/'request-native.json',context,expected=1,contains='already exists');assert sha(context)==before
wrong_task=load(tasks[1]);wrong_task['task_revision']='t2';save(root/'task-stale.json',wrong_task)
handoff('task-revision-rejected',context,out/'bad-task.md',ts=[tasks[0],root/'task-stale.json'],expected=1,contains='task version/identity')
wrong_plan=load(plan);wrong_plan['spaces'][0]['boundary'][0][0]+=.1;save(root/'plan-stale.json',wrong_plan)
handoff('same-version-c1-rejected',context,out/'bad-plan.md',p=root/'plan-stale.json',expected=1,contains='C1/frame/version changed')
wrong_frame=load(plan);wrong_frame['coordinate_frame']['frame_id']='other-frame'
for s in wrong_frame['spaces']:s['frame_id']='other-frame'
for a in wrong_frame['anchors']:a['frame_id']='other-frame'
save(root/'plan-other-frame.json',wrong_frame)
create('frame-rejected',root/'request-native.json',out/'bad-frame.json',p=root/'plan-other-frame.json',expected=1,contains='coordinate frame mismatch')
shutil.copy2(root/'base/room.blend',root/'base/changed.blend')
with (root/'base/changed.blend').open('ab') as stream:stream.write(b'\nchanged fixture bytes\n')
wrong=copy.deepcopy(request);wrong['base_evidence']['model_ref']='base/changed.blend';save(root/'request-changed.json',wrong)
create('changed-model-rejected',root/'request-changed.json',out/'bad-model.json',expected=1,contains='model hash differs')
wrong=copy.deepcopy(request);wrong['base_evidence']['report_ref']='base/missing.json';save(root/'request-missing.json',wrong)
create('missing-evidence-rejected',root/'request-missing.json',out/'bad-evidence.json',expected=1,contains='Missing context evidence')
wrong=copy.deepcopy(request);wrong['base_evidence']['model_ref']='../outside.blend';save(root/'request-escape.json',wrong)
create('unsafe-root-rejected',root/'request-escape.json',out/'bad-root.json',expected=1,contains='Unsafe context file reference')
create('missing-blender-rejected',root/'request-native.json',out/'bad-blender.json',blender=False,expected=1,contains='explicit Blender executable')
wrong=copy.deepcopy(packet);wrong['shared']['spaces'][0]['boundary'][0][0]=77
wrong['context_digest']=digest({k:v for k,v in wrong.items() if k!='context_digest'});save(out/'tampered-context.json',wrong)
handoff('tampered-context-rejected',out/'tampered-context.json',out/'bad-context.md',expected=1,contains='modified, stale')
old_report=load(root/'base/room.blend.report.json');old_report['build_report_version']='0';save(root/'base/old.report.json',old_report)
wrong=copy.deepcopy(request);wrong['base_evidence']['report_ref']='base/old.report.json';save(root/'request-old-report.json',wrong)
create('old-report-rejected',root/'request-old-report.json',out/'bad-report.json',expected=1,contains='Unsupported or incomplete')
wrong_report=load(root/'base/room.blend.report.json');wrong_report['objects'][0]['bounds_max'][0]+=.1
save(root/'base/false-bounds.report.json',wrong_report)
wrong=copy.deepcopy(request);wrong['base_evidence']['report_ref']='base/false-bounds.report.json';save(root/'request-false-bounds.json',wrong)
create('native-bounds-contradiction-rejected',root/'request-false-bounds.json',out/'bad-bounds.json',expected=1,contains='Native geometry differs')
false_plan=load(plan);false_plan['spaces'][0]['boundary'][0][0]+=.2;save(root/'plan-false-native.json',false_plan)
wrong_report=load(root/'base/room.blend.report.json')
wrong_report['embedded_snapshot_sha256']['Spacebuilder_Plan.json']=hashlib.sha256(encoded(false_plan)).hexdigest()
save(root/'base/false-c1.report.json',wrong_report)
wrong=copy.deepcopy(request);wrong['base_evidence']['report_ref']='base/false-c1.report.json';save(root/'request-false-c1.json',wrong)
create('native-c1-contradiction-rejected',root/'request-false-c1.json',out/'bad-native-c1.json',p=root/'plan-false-native.json',expected=1,contains='Native C1 differs')

missing=out/'missing-source-root';shutil.copytree(root,missing,ignore=shutil.ignore_patterns('design-spec.md'))
create('missing-source-kept-unknown',root/'request-plan-only.json',out/'context-missing-source.json',resource_root=missing,blender=False)
assert any(s['source_id']=='space-base-spec' and s['status']=='not_read' for s in load(out/'context-missing-source.json')['source_receipts'])
partial=load(plan);partial['scene_revision']='context-partial-r1';partial['coordinate_frame'].update(unit='relative',scale_status='unknown')
partial['spaces'][0]['boundary']=None;partial['anchors'][1]['geometry']=None;save(root/'plan-partial.json',partial)
partial_tasks=[load(t) for t in tasks]
for index,t in enumerate(partial_tasks):
    t['plan_ref']['scene_revision']=partial['scene_revision'];t['task_revision']='partial-t1';save(root/('task-partial-'+str(index)+'.json'),t)
partial_request=copy.deepcopy(plan_only);partial_request['plan_ref']['scene_revision']=partial['scene_revision']
for s in partial_request['task_scopes']:s['task_ref']['task_revision']='partial-t1'
save(root/'request-partial.json',partial_request)
create('partial-relative-kept-unknown',root/'request-partial.json',out/'context-partial.json',p=root/'plan-partial.json',
       ts=[root/'task-partial-0.json',root/'task-partial-1.json'],blender=False)
partial_packet=load(out/'context-partial.json')
assert partial_packet['coordinate_frame']['unit']=='relative' and partial_packet['shared']['spaces'][0]['boundary'] is None
assert next(a for a in partial_packet['shared']['anchors'] if a['anchor_id']=='floor-top')['geometry'] is None
local_plan=load(plan);local_plan['scene_revision']='context-local-r1'
local_plan['spaces'].append(dict(space_id='other-room',label='范围外房间',boundary=None,frame_id='scene',source_refs=[]))
local_plan['scope']['spaces'].append('other-room')
local_plan['unresolved']=[dict(issue_id='other-gap',object_id='other-room',reason='另房间缺图',blocks=['space_building'],resolution='另批补图'),
                          dict(issue_id='unlocated',object_id='unknown-object',reason='未定位问题',blocks=['installation'],resolution='先定位')]
save(root/'plan-local.json',local_plan)
local_tasks=[load(t) for t in tasks]
for index,t in enumerate(local_tasks):
    t['plan_ref']['scene_revision']=local_plan['scene_revision'];t['task_revision']='local-t1';save(root/('task-local-'+str(index)+'.json'),t)
local_request=copy.deepcopy(plan_only);local_request['plan_ref']['scene_revision']=local_plan['scene_revision']
for scope in local_request['task_scopes']:scope['task_ref']['task_revision']='local-t1'
save(root/'request-local.json',local_request)
local_paths=[root/'task-local-0.json',root/'task-local-1.json']
create('local-scope-context',root/'request-local.json',out/'context-local.json',p=root/'plan-local.json',ts=local_paths,blender=False)
handoff('local-scope-handoff',out/'context-local.json',out/'handoff-local.md',p=root/'plan-local.json',ts=local_paths,blender=False)
local_blocks=[json.loads(x) for x in re.findall(r'```json\n(.*?)\n```',(out/'handoff-local.md').read_text(encoding='utf-8'),re.S)]
for block in local_blocks:
    assert block['spatial_context']['scope']['spaces']==['room-a']
    assert block['spatial_context']['planning_issues']==[] and block['spatial_context']['outside_scope_issue_count']==1
    assert [i['issue_id'] for i in block['spatial_context']['unscoped_planning_issues']]==['unlocated']
for name in ('bad-task.md','bad-plan.md','bad-frame.json','bad-model.json','bad-evidence.json','bad-root.json','bad-blender.json','bad-context.md','bad-report.json','bad-bounds.json','bad-native-c1.json'):
    assert not (out/name).exists(),name
assert all(sha(Path(p))==h for p,h in original.items())
assert sha(root/'base/room.blend')==sha(model) and sha(root/'base/room.blend.report.json')==sha(report)
result=dict(skill_root=str(skill),commands=len(commands),context_digest=packet['context_digest'],two_consumers=True,
    fresh_native_read=True,base_model_sha256=sha(model),base_report_sha256=sha(report),originals_unchanged=True,
    partial_and_missing_source_preserved=True,stale_frame_task_model_context_and_missing_evidence_rejected=True,native_report_contradictions_rejected=True,local_handoff_summary_scoped=True,
    read_only=True,new_model_generated=False,installed_skill_changed=False,
    scope='Synthetic C2 context consumption only; no placement/clearance/site/visual/export/UI/production acceptance')
save(out/'result.json',result)
print(json.dumps(result,ensure_ascii=False))

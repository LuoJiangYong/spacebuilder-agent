"""Actual read-only inspection and proposal CLI against an explicitly supplied existing base."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

parser=argparse.ArgumentParser()
parser.add_argument('--skill-root',type=Path,default=Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent')
parser.add_argument('--base',type=Path,required=True);parser.add_argument('--base-report',type=Path,required=True)
parser.add_argument('--blender',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args();skill=args.skill_root.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(skill/'scripts'))
from build_spatial_context import digest,read_native
from inspect_parameters import catalog_from_native

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

model=args.base.resolve();report=args.base_report.resolve()
source_files=[model,report,*[p for p in skill.rglob('*') if p.is_file() and '__pycache__' not in p.parts]]
original={str(p):sha(p) for p in source_files}
root=out/'input-root';shutil.copytree(skill/'assets/examples/space-base-demo',root)
(root/'tasks').mkdir();(root/'base').mkdir()
for k in ('a','b'):shutil.copy2(skill/('assets/examples/spatial-context-demo/consumer-'+k+'.json'),root/('tasks/'+k+'.json'))
shutil.copy2(model,root/'base/room.blend');shutil.copy2(report,root/'base/room.blend.report.json')
request=load(skill/'assets/examples/spatial-context-demo/request.json')
request['base_evidence']=dict(model_ref='base/room.blend',report_ref='base/room.blend.report.json')
save(root/'request.json',request)
plan=root/'plan.json';tasks=[root/'tasks/a.json',root/'tasks/b.json'];context=out/'context.json';cap=out/'capabilities.json'
protected_inputs={str(p):sha(p) for p in root.rglob('*') if p.is_file()}
commands=[]

def run(case,command,expected=0,contains=None):
    result=subprocess.run(list(map(str,command)),capture_output=True,text=True,encoding='utf-8',errors='replace',cwd=out)
    (out/(case+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
    commands.append(dict(case=case,command=list(map(str,command)),returncode=result.returncode,expected=expected))
    save(out/'commands.json',commands)
    assert result.returncode==expected,(case,result.stdout[-3000:],result.stderr[-1500:])
    if contains:assert contains in result.stdout+result.stderr,(case,result.stdout,result.stderr)

def inspect(case,dest,*,proposal=None,cache=cap,ctx=context,extra=(),expected=0,contains=None):
    frozen={str(p):sha(p) for p in root.rglob('*') if p.is_file()}
    command=[sys.executable,'-X','utf8',skill/'scripts/inspect_parameters.py',plan]
    for t in tasks:command+=['--task',t]
    command+=['--context',ctx,'--package-root',root,'--blender',args.blender,'--output',dest,'--summary',dest.with_suffix('.md')]
    if proposal:command+=['--capabilities',cache,'--proposal',proposal]
    command+=list(extra);run(case,command,expected,contains)
    assert all(sha(path)==value for path,value in frozen.items()),case+' mutated input'
    if expected:assert not dest.exists(),case
    else:
        packet=load(dest);text=dest.with_suffix('.md').read_text(encoding='utf-8')
        block=re.search(r'(?m)^(`{3,})json\n(.*?)\n\1$',text,re.S)
        assert block and json.loads(block[2])==packet,case
        assert packet['read_only'] and packet['apply_available'] is False
        if proposal:assert packet['applied'] is False
        return packet

command=[sys.executable,'-X','utf8',skill/'scripts/build_spatial_context.py',plan]
for t in tasks:command+=['--task',t]
command+=['--request',root/'request.json','--package-root',root,'--blender',args.blender,'--output',context]
run('context',command)
c=inspect('inventory',cap)
assert len(c['elements'])==7 and sum(len(e['parameters']) for e in c['elements'])==43
assert all(e['profile_status']=='recognized' and not e['issues'] for e in c['elements'])
assert [e['element_id'] for e in c['unbuilt_elements']]==['ceiling']
assert all(e['behavior_test']=='not_run_this_batch' for e in c['elements'])
assert inspect('inventory-repeat',out/'capabilities-repeat.json')==c
proposal=load(skill/'assets/examples/parameter-preview-demo/proposal.json');save(root/'proposal.json',proposal)
p=inspect('height-preview',out/'preview.json',proposal=root/'proposal.json')
assert p['assessment']=='review_required' and p['recheck_elements']==['door','south-wall']
wall=next(e for e in p['predicted'] if e['element_id']=='south-wall')
assert abs(wall['before']['bounds_max'][2]-3.1)<1e-5 and abs(wall['predicted_after']['bounds_max'][2]-3.3)<1e-8
assert len(next(s for s in p['source_impacts'] if s['measure_id']=='wall-height')['consumers'])==4
assert all(g['baseline']==g['proposed'] for g in p['protected_controls'])
assert inspect('preview-repeat',out/'preview-repeat.json',proposal=root/'proposal.json')==p

def variant(case,change,assessment='review_required',**kwargs):
    v=copy.deepcopy(proposal);change(v);path=root/(case+'.json');save(path,v)
    packet=inspect(case,out/(case+'.result.json'),proposal=path,**kwargs)
    if not kwargs.get('expected'):assert packet['assessment']==assessment,case
    return packet

move=variant('host-move',lambda v:v.update(changes=[dict(element_id='south-wall',parameter='x',**{'from':-20,'to':80},unit='cm')]))
door=next(e for e in move['predicted'] if e['element_id']=='door')
assert abs(door['predicted_after']['bounds_min'][0]-door['before']['bounds_min'][0]-1)<1e-5
rotate=variant('host-rotate',lambda v:v.update(changes=[dict(element_id='south-wall',parameter='angle',**{'from':0,'to':90},unit='deg')]))
rotated_door=next(e for e in rotate['predicted'] if e['element_id']=='door')
assert abs(rotated_door['predicted_after']['bounds_min'][0]+.31)<1e-8
assert abs(rotated_door['predicted_after']['bounds_min'][1]-.6)<1e-8
variant('protected-blocked',lambda v:v['protected_controls'].append(dict(element_id='south-wall',parameter='height')),'blocked')
variant('opening-outside-blocked',lambda v:v['changes'][0].update(to=2000),'blocked')
variant('noop',lambda v:v['changes'][0].update(to=2800),'no_change')
variant('unbuilt-blocked',lambda v:v['changes'][0].update(element_id='ceiling'),'blocked')
variant('stale-baseline',lambda v:v['changes'][0].update(**{'from':2700}),expected=1,contains='Stale expected')
variant('wrong-frame',lambda v:v.update(frame_id='other-frame'),expected=1,contains='version/frame mismatch')
forged=copy.deepcopy(c);forged['elements'][0]['parameters'][0]['value']=99
forged['capability_digest']=digest({k:v for k,v in forged.items() if k!='capability_digest'});save(out/'forged-capabilities.json',forged)
inspect('forged-cache',out/'bad-cache.json',proposal=root/'proposal.json',cache=out/'forged-capabilities.json',expected=1,contains='changed or stale')
inspect('apply-rejected',out/'bad-apply.json',extra=('--apply',),expected=2,contains='unrecognized arguments')
run('overwrite-rejected',[sys.executable,'-X','utf8',skill/'scripts/inspect_parameters.py',plan,'--task',tasks[0],
    '--context',context,'--package-root',root,'--blender',args.blender,'--output',cap],1,'distinct new files')
assert load(cap)==c
request['base_evidence']=None;save(root/'request-plan-only.json',request)
command=[sys.executable,'-X','utf8',skill/'scripts/build_spatial_context.py',plan]
for t in tasks:command+=['--task',t]
command+=['--request',root/'request-plan-only.json','--package-root',root,'--output',out/'context-plan-only.json']
run('plan-only-context',command)
inspect('missing-native',out/'bad-native.json',ctx=out/'context-plan-only.json',expected=1,contains='verified native base')

# Inspect actual driver/node observations. These counterexamples mutate metadata in memory,
# not the .blend; they prove profile refusal, not changed-geometry evaluation.
native=read_native(root/'base/room.blend',args.blender,controls=True);save(out/'native-observed.json',native)
assert all(e['signature_matches'] for e in native['control_details'])
counterexamples=[]
for fault in ('driver-expression','driver-muted','node-offset','node-links','node-scale','fingerprint','mesh'):
    wrong=copy.deepcopy(native);detail=next(e for e in wrong['control_details'] if e['element_id']=='south-wall')
    node=next(m for m in detail['modifiers'] if m['type']=='NODES')
    if fault=='driver-expression':detail['drivers'][0]['expression']='99'
    elif fault=='driver-muted':detail['drivers'][0]['muted']=True
    elif fault=='node-offset':node['inputs']['offset']['value'][0]=.1
    elif fault=='node-links':node['links'].pop()
    elif fault=='node-scale':node['graph'][2]['defaults']['Scale']=[2,1,1]
    elif fault=='fingerprint':detail['signature_matches']=False
    else:detail['unit_cube']=False
    altered=catalog_from_native(load(plan),[load(t) for t in tasks],load(context),wrong)
    row=next(e for e in altered['elements'] if e['element_id']=='south-wall')
    assert row['profile_status']=='unsupported' and row['issues'],fault
    counterexamples.append(dict(fault=fault,issues=row['issues']))
assert all(sha(path)==value for path,value in original.items()),'Original source/base changed'
assert all(sha(path)==value for path,value in protected_inputs.items()),'Copied input changed'
save(out/'acceptance.json',dict(read_only=True,commands=len(commands),elements=7,controls=43,
    capability_digest=c['capability_digest'],preview_digest=p['preview_digest'],context_digest=c['context_digest'],
    protected_values=p['protected_controls'],shared_height_consumers=4,metadata_counterexamples=counterexamples,
    behavior_test='not_run_this_batch',original_hashes=original,input_hashes=protected_inputs,
    model_sha256=sha(model),report_sha256=sha(report),no_source_or_model_writes=True))
print(json.dumps(dict(ok=True,commands=len(commands),elements=7,controls=43,output=str(out))))

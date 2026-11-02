"""Read real native files, edit one wall copy and verify replay/conflict/recovery/context reload."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

REPO=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--skill-root',type=Path,default=REPO/'skills/spacebuilder-agent')
for name in ('base','base-report','blender','output'):p.add_argument('--'+name,type=Path,required=True)
a=p.parse_args();skill=a.skill_root.resolve();out=a.output.resolve();out.mkdir(exist_ok=False)
sys.path.insert(0,str(skill/'scripts'))
from build_spatial_context import digest,read_native

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
base=a.base.resolve();report=a.base_report.resolve()
original={str(f):sha(f) for f in [base,report,*[f for f in skill.rglob('*') if f.is_file() and '__pycache__' not in f.parts]]}
root=out/'input-root';shutil.copytree(skill/'assets/examples/space-base-demo',root);(root/'tasks').mkdir();(root/'base').mkdir()
for k in ('a','b'):shutil.copy2(skill/('assets/examples/spatial-context-demo/consumer-'+k+'.json'),root/('tasks/'+k+'.json'))
commands=[]
def run(case,command,expected=0,contains=None):
    result=subprocess.run(list(map(str,command)),cwd=out,capture_output=True,text=True,encoding='utf-8',errors='replace')
    (out/(case+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
    commands.append(dict(case=case,command=list(map(str,command)),returncode=result.returncode,expected=expected));save(out/'commands.json',commands)
    assert result.returncode==expected,(case,result.stdout[-2500:],result.stderr[-1000:])
    if contains:assert contains in result.stdout+result.stderr,(case,result.stdout,result.stderr)
    return result.stdout
probe=REPO/'tests/blender_wall_edit_probe.py'
def blender(case,mode,source,target):
    run(case,[a.blender,'--background','--factory-startup','--disable-autoexec','--python-exit-code','1','--python',probe,'--',mode,source,target])
blender('personalized-fixture','personalize',base,root/'base/room.blend')
r=load(report);r['output_sha256']=sha(root/'base/room.blend');save(root/'base/room.blend.report.json',r)
request=load(skill/'assets/examples/spatial-context-demo/request.json');request['base_evidence']=dict(model_ref='base/room.blend',report_ref='base/room.blend.report.json');save(root/'context-request.json',request)
protected_inputs={str(f):sha(f) for f in root.rglob('*') if f.is_file()}

def context_and_caps(prefix,resource_root,request_path,context_path,cap_path):
    common=[resource_root/'plan.json','--task',resource_root/'tasks/a.json','--task',resource_root/'tasks/b.json']
    run(prefix+'-context',[sys.executable,'-X','utf8',skill/'scripts/build_spatial_context.py',*common,'--request',request_path,'--package-root',resource_root,'--blender',a.blender,'--output',context_path])
    run(prefix+'-inventory',[sys.executable,'-X','utf8',skill/'scripts/inspect_parameters.py',*common,'--context',context_path,'--package-root',resource_root,'--blender',a.blender,'--output',cap_path])
context=out/'context.json';cap=out/'capabilities.json';context_and_caps('baseline',root,root/'context-request.json',context,cap)
proposal=load(skill/'assets/examples/parameter-preview-demo/proposal.json');save(root/'proposal.json',proposal)
edit=dict(edit_version='1',operation_id='synthetic-single-wall-r4',base_model_sha256=sha(root/'base/room.blend'),proposal_digest=digest(proposal),
    source_policy='element_specific',new_scene_revision='space-r4',new_measure_id='south-height-r4',new_source_id='south-intent-r4',reason='合成单墙设计调整；其他墙高保持，非189或实测确认。')
save(root/'edit-request.json',edit)

def apply(case,dest,*,resource_root=root,ctx=context,caps=cap,prop=None,req=None,recover=False,inject=False,expected=0,contains=None):
    command=[sys.executable,'-X','utf8']
    if inject:command+=[REPO/'tests/inject_wall_edit_failure.py']
    command+=[skill/'scripts/edit_wall_height.py',resource_root/'plan.json','--config',resource_root/'config.json',
        '--task',resource_root/'tasks/a.json','--task',resource_root/'tasks/b.json','--context',ctx,'--capabilities',caps,
        '--proposal',prop or resource_root/'proposal.json','--request',req or resource_root/'edit-request.json','--package-root',resource_root,
        '--blender',a.blender,'--output',dest]
    if recover:command+=['--recover']
    text=run(case,command,expected,contains)
    if not expected:return json.loads(text.splitlines()[-1])

dest=out/'edited';result=apply('apply',dest);assert not result['replayed']
receipt=load(dest/'receipt.json');bundle=(dest/receipt['plan_ref_file']).parent
assert receipt['updated_ids']==['door','south-wall'] and receipt['verification']['controls_and_bounds_matched']
plan=load(bundle/'plan.json');config=load(bundle/'config.json');measures={m['measure_id']:m for m in plan['measures']}
assert measures['wall-height']['value']==2.8 and measures['south-height-r4']['value']==3
assert measures['south-height-r4']['basis']=='design' and measures['south-height-r4']['confirmation']=='unconfirmed'
assert sum(b['dimensions'].get('height')=='wall-height' for b in config['bindings'] if b['type']=='wall')==3
blender('independent-reopen','verify',bundle/'room.blend',out/'independent-reopen.json')
tasks=[bundle/ref for ref in receipt['task_refs']]
command=[sys.executable,'-X','utf8',skill/'scripts/build_handoff.py',bundle/'plan.json']
for t in tasks:command+=['--task',t]
command+=['--context',bundle/'context.json','--context-root',bundle,'--blender',a.blender,'--output',out/'new-handoff.md']
run('new-context-consumption',command)
blocks=[json.loads(s) for s in re.findall(r'```json\n(.*?)\n```',(out/'new-handoff.md').read_text(encoding='utf-8'),re.S)]
assert len(blocks)==2 and {b['task']['plan_ref']['scene_revision'] for b in blocks}=={'space-r4'}
assert len({b['spatial_context']['shared_space']['context_digest'] for b in blocks})==1
before={str(f):sha(f) for f in dest.rglob('*') if f.is_file()};dirs={str(f) for f in dest.rglob('*') if f.is_dir()}
assert apply('replay',dest)['replayed'];assert all(sha(f)==h for f,h in before.items());assert dirs=={str(f) for f in dest.rglob('*') if f.is_dir()}
wrong=copy.deepcopy(edit);wrong['reason']='Different request under the same operation';save(root/'different-request.json',wrong)
apply('operation-conflict',dest,req=root/'different-request.json',expected=1,contains='Operation ID/input conflict')
wrong=copy.deepcopy(edit);wrong['base_model_sha256']='0'*64;save(root/'old-base-request.json',wrong)
apply('stale-base',out/'bad-base',req=root/'old-base-request.json',expected=1,contains='base model mismatch');assert not (out/'bad-base').exists()
guarded=copy.deepcopy(proposal);guarded['protected_controls'].append(dict(element_id='south-wall',parameter='height'));save(root/'guarded-proposal.json',guarded)
wrong=copy.deepcopy(edit);wrong['proposal_digest']=digest(guarded);save(root/'guarded-request.json',wrong)
apply('protected-height',out/'bad-guard',prop=root/'guarded-proposal.json',req=root/'guarded-request.json',expected=1,contains='unblocked');assert not (out/'bad-guard').exists()
owned=out/'user-owned';owned.mkdir();(owned/'keep.txt').write_text('keep',encoding='utf-8')
apply('unowned-output',owned,expected=1,contains='not an owned');assert (owned/'keep.txt').read_text(encoding='utf-8')=='keep'
pending=out/'recoverable';apply('injected-build-failure',pending,inject=True,expected=1,contains='INJECTED_BUILDER_FAILURE')
assert not (pending/'receipt.json').exists();failed={str(f):sha(f) for f in pending.rglob('*') if f.is_file()}
apply('incomplete-needs-explicit-recovery',pending,expected=1,contains='--recover required')
assert not (pending/'receipt.json').exists();assert not apply('recover',pending,recover=True)['replayed']
assert all(sha(f)==h for f,h in failed.items());assert len(list(pending.glob('attempt-*')))==2
damaged=out/'damaged-output';shutil.copytree(dest,damaged)
bad_model=damaged/Path(receipt['plan_ref_file']).parent/'room.blend'
with bad_model.open('ab') as stream:stream.write(b'changed test output')
apply('damaged-replay',damaged,expected=1,contains='artifact missing or changed')
assert len(list(damaged.glob('attempt-*')))==1

# A genuine hand-edited native parameter with a freshly measured report is still
# incompatible with its embedded C1/old construction signature. No old model is overwritten.
other=out/'manual-input';shutil.copytree(root,other)
blender('manual-fixture','manual-conflict',other/'base/room.blend',other/'base/manual.blend')
observed=read_native(other/'base/manual.blend',a.blender);save(out/'manual-observed.json',observed)
mr=load(other/'base/room.blend.report.json');mr['output_sha256']=sha(other/'base/manual.blend')
recorded={e['element_id']:e for e in mr['objects']};mr['objects']=[dict(recorded[e['element_id']],**e) for e in observed['objects']];save(other/'base/manual.report.json',mr)
rq=copy.deepcopy(request);rq['base_evidence']=dict(model_ref='base/manual.blend',report_ref='base/manual.report.json');save(other/'manual-request.json',rq)
mctx=out/'manual-context.json';mcap=out/'manual-capabilities.json';context_and_caps('manual',other,other/'manual-request.json',mctx,mcap)
assert next(e for e in load(mcap)['elements'] if e['element_id']=='south-wall')['profile_status']=='unsupported'
wrong=copy.deepcopy(edit);wrong['base_model_sha256']=sha(other/'base/manual.blend');save(other/'edit-request.json',wrong)
apply('manual-conflict-rejected',out/'bad-manual',resource_root=other,ctx=mctx,caps=mcap,expected=1,contains='unblocked');assert not (out/'bad-manual').exists()
assert all(sha(f)==h for f,h in original.items());assert all(sha(f)==h for f,h in protected_inputs.items())
save(out/'acceptance.json',dict(ok=True,commands=len(commands),original_hashes=original,protected_input_hashes=protected_inputs,
    source_model_sha256=sha(base),source_report_sha256=sha(report),receipt_digest=receipt['receipt_digest'],
    new_model_sha256=sha(bundle/'room.blend'),new_context_digest=load(bundle/'context.json')['context_digest'],
    independent_reopen=load(out/'independent-reopen.json'),replay_no_writes=True,manual_conflict_rejected=True,
    failure_and_explicit_recovery=True,failed_files_preserved=True,two_c2s_consumed=True,
    original_and_installed_scope='Original files frozen; installed-skill hashes audited separately; no current Blender access.'))
print(json.dumps(dict(ok=True,commands=len(commands),output=str(out))))

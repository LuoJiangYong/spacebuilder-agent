"""Executable F1-A -> bounded F1-B room, with independent Blender probes and negative cases."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

parser=argparse.ArgumentParser()
parser.add_argument('--blender',type=Path,required=True)
parser.add_argument('--skill-root',type=Path,default=Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent')
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--render',action='store_true')
args=parser.parse_args(); out=args.output.resolve(); out.mkdir(parents=True,exist_ok=False)
skill=args.skill_root.resolve(); demo=skill/'assets/examples/space-base-demo'
builder=skill/'scripts/build_space.py'; probe=Path(__file__).with_name('blender_space_base_probe.py')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def save(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
source_files={str(p):sha(p) for p in [builder,probe,*[p for p in demo.rglob('*') if p.is_file()]]}
commands=[]
def run(case,command,expected=0,contains=None):
    p=subprocess.run(list(map(str,command)),capture_output=True,text=True,encoding='utf-8',errors='replace')
    log=out/(case+'.log'); log.write_text(p.stdout+p.stderr,encoding='utf-8')
    commands.append(dict(case=case,command=list(map(str,command)),returncode=p.returncode,expected=expected,log=log.name))
    save(out/'commands.json',commands)
    assert p.returncode==expected,(case,p.stdout[-4500:],p.stderr[-2500:])
    if contains: assert contains in p.stdout+p.stderr,(case,p.stdout,p.stderr)
def build(case,plan,config,dest,extra=(),**kwargs):
    run(case,[sys.executable,'-X','utf8',builder,plan,'--config',config,'--blender',args.blender,'--output',dest,*extra],**kwargs)
def inspect(case,mode,source,target):
    run(case,[args.blender,'--background','--factory-startup','--disable-autoexec','--python-exit-code','1','--python',probe,'--',mode,source,target])

run('register',[sys.executable,'-X','utf8',skill/'scripts/register_plan.py',demo/'input-plan.json','--registration',demo/'registration.json',
                '--package-root',demo/'inputs','--output',out/'registered'])
assert (out/'registered/plan.json').read_bytes()==(demo/'registered-plan.json').read_bytes()
base=out/'room-base.blend'
build('build',demo/'plan.json',demo/'config.json',base)
original_hash=sha(base)
report=load(Path(str(base)+'.report.json'))
assert report['manifest']['unbuilt_elements']==['ceiling'] and report['output_sha256']==original_hash
inspect('geometry','verify',base,out/'geometry.json')
inspect('exercise','exercise',base,out/'exercise.json')
inspect('independent-reopen','reopen',out/'exercise.blend',out/'reopen.json')
assert load(out/'geometry.json')['snapshots']==load(out/'reopen.json')['snapshots']
build('overwrite-rejected',demo/'plan.json',demo/'config.json',base,expected=1,contains='already exists')
assert sha(base)==original_hash

plan=load(demo/'plan.json');config=load(demo/'config.json')
plan['scene_revision'] += '-update'; config['plan_ref']['scene_revision']=plan['scene_revision']
save(out/'plan-r3.json',plan); save(out/'config-r3.json',config)
inspect('legacy-copy','legacy',base,out/'legacy.blend')
build('legacy-rejected',out/'plan-r3.json',out/'config-r3.json',out/'legacy-update.blend',
      extra=('--base',out/'legacy.blend','--update','south-wall','--update','door'),expected=1,contains='legacy base lacks')
assert not (out/'legacy-update.blend').exists() and not (out/'legacy-update.blend.report.json').exists()
plan['coordinate_frame']['frame_id']='other-frame'
for s in plan['spaces']: s['frame_id']='other-frame'
for a in plan['anchors']: a['frame_id']='other-frame'
save(out/'plan-other-frame.json',plan)
build('frame-change-rejected',out/'plan-other-frame.json',out/'config-r3.json',out/'frame-update.blend',
      extra=('--base',base,'--update','south-wall','--update','door'),expected=1,contains='coordinate frame change')
assert not (out/'frame-update.blend').exists() and not (out/'frame-update.blend.report.json').exists()
if args.render: inspect('preview','render',base,out/'preview.png')
assert sha(base)==original_hash
assert all(sha(Path(p))==h for p,h in source_files.items())
exercise=load(out/'exercise.json')
result=dict(skill_root=str(skill),blender=str(args.blender),commands=len(commands),base_sha256=original_hash,
    registration_replayed=True,readback=load(out/'geometry.json'),parameter_edits=len(exercise['parameter_edits']),
    restored_and_independently_reopened=True,shader_controls=exercise['shader_controls'],panel_resolved=exercise['panel_resolved'],
    legacy_and_frame_rejected=True,no_overwrite=True,source_unchanged=True,rendered=args.render,
    scope='Synthetic 4x2m single room only; no 189/source interpretation/site/clearance/user visual/GLB/Web verification')
save(out/'result.json',result)
print(json.dumps({k:v for k,v in result.items() if k not in ('readback','shader_controls','panel_resolved')},ensure_ascii=False))

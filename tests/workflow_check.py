"""Reproducible synthetic walkthrough: task -> production -> receipt -> scene -> delivery.

This validates one concrete execution of the Skill, not a general assembly engine.
"""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=ROOT/'skills/spacebuilder-agent/scripts'
sys.path.insert(0,str(SCRIPTS))
from build_handoff import render
from inspect_asset import sha
from receive_asset import receive
from validate_contracts import validate

p=argparse.ArgumentParser();p.add_argument('--blender',required=True);p.add_argument('--output',type=Path,required=True)
args=p.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
def load(path):return json.loads(path.read_text(encoding='utf-8'))
def write(name,data):
    (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def blender(script,*params):
    result=subprocess.run([args.blender,'--background','--factory-startup','--disable-autoexec','--python-exit-code','1','--python',str(script),'--',*map(str,params)],capture_output=True)
    with (out/'blender.log').open('ab') as log:log.write(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError(result.stdout.decode('utf-8',errors='replace')[-3000:])
def stage(mode):blender(ROOT/'tests/blender_workflow_probe.py',mode,out,SCRIPTS)

example=ROOT/'skills/spacebuilder-agent/assets/examples'
plan=load(example/'space-plan.json');task=load(example/'asset-task.json')
plan['sources']=[dict(source_id='photo-a',kind='user_statement',description='隔离回归的设计单位块，不是客户事实或照片')]
plan['coordinate_frame'].update(unit='m',scale_status='known')
plan['measures'][0].update(value=1.0,basis='design',source_refs=['photo-a'],confirmation='unconfirmed')
task['production'].update(route='direct_blender',status='planned',tool_preference='Blender')
task['acceptance'] += [dict(check_id='geometry',description='单位块尺寸',required=True,method='geometry_bounds'),
                       dict(check_id='export',description='导出实例和摆放',required=True,method='export_readback'),
                       dict(check_id='visual',description='用户视觉确认',required=True,method='visual')]
assert not validate(plan,task)
write('plan.json',plan);write('task-planned.json',task)
(out/'handoff.md').write_text(render(plan,[task]),encoding='utf-8')
stage('produce')
blender(SCRIPTS/'inspect_asset.py',out/'asset.glb',out/'inspection.json')
report=load(out/'inspection.json');source_hash=sha(out/'asset.glb')
task['production']['status']='received';write('task.json',task)
receipt=receive(plan,task,report,root=out,file_ref='asset.glb',report_ref='inspection.json',receipt_id='fixture-receipt',asset_revision='a1')
assert receipt['checks'][1]['status']=='not_checked';write('receipt.json',receipt)
stage('assemble');stage('manual');stage('continue');stage('export')
blender(SCRIPTS/'inspect_asset.py',out/'delivery.glb',out/'delivery-inspection.json')
delivered=load(out/'delivery-inspection.json')
assert all(abs(a-1)<1e-5 for a in report['bounds']['extent_xyz'])
assert all(abs(a-b)<1e-5 for a,b in zip(delivered['bounds']['min'],[2,2.5,0]))
assert all(abs(a-1)<1e-5 for a in delivered['bounds']['extent_xyz'])
assert sha(out/'asset.glb')==source_hash
identity=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
c3=copy.deepcopy(receipt);frame=plan['coordinate_frame'];pref=task['plan_ref']
c3.update(source_frame=dict(frame,frame_id='gltf-source',up='Y',forward='Z'),
          normalized_frame=dict(frame,frame_id='asset-local'),
          normalization=dict(from_frame='gltf-source',to_frame='asset-local',matrix=[[1,0,0,0],[0,0,-1,0],[0,1,0,0],[0,0,0,1]],
            applied_by='importer',already_applied=True,target_origin=[0,0,0],evidence_ref='inspection.json'))
c3['observed'].update(dimensions=dict(width=1,depth=1,height=1),native_editability='mesh_only')
c3['instances']=[dict(instance_id='fixture-01',asset_ref=dict(asset_id=task['asset_id'],asset_revision='a1'),
    room_ref=plan['spaces'][0]['space_id'],plan_ref=pref,
    fit=dict(from_frame='asset-local',to_frame='instance-fit',matrix=identity),
    placement=dict(from_frame='instance-fit',to_frame=frame['frame_id'],matrix=load(out/'operation.json')['absolute_target']),instance_revision='i2')]
for check in c3['checks']:
    if check['check_id'] in ('geometry','export'):
        check.update(status='passed',method='geometry_bounds' if check['check_id']=='geometry' else 'export_readback',
            evidence_ref='delivery-inspection.json' if check['check_id']=='geometry' else 'export-proof.json',reason='隔离Blender实际执行证据')
c3['outputs']=[dict(artifact_id=name,format=fmt,file_ref=name,sha256=sha(out/name),purpose=purpose,
    derivation=dict(asset_revision='a1',plan_ref=pref)) for name,fmt,purpose in [('scene-r2.blend','blend','editable scene'),('delivery.glb','glb','exchange')]]
c3['lifecycle']='assembled';errors=validate(plan,task,c3);assert not errors,errors
assert c3['user_review']['status']=='pending' and c3['checks'][-1]['status']=='not_checked'
write('assembly.json',c3)
write('result.json',dict(contract_valid=True,source_unchanged=True,receipt_to_assembly=True,
    manual_material_preserved=True,absolute_target_reapplied_without_accumulation=True,export_geometry_and_ids=True,
    visual='not_checked',installation='not_checked',scope='synthetic worked execution; not general runtime or real-asset calibration'))
print('PASS: synthetic task -> node-based source -> GLB -> C3 receipt -> assembly -> manual edit continuation -> export/readback')

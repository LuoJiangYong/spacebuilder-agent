"""Optional Blender integration gate. Temporary primitives are regression fixtures, not a case study."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

parser=argparse.ArgumentParser(); parser.add_argument('--blender',required=True); parser.add_argument('--report',type=Path,required=True)
parser.add_argument('--walkthrough', action='store_true', help='Exercise a continuous route on the built native fixture')
args=parser.parse_args(); root=Path(__file__).resolve().parents[1]
builder=root/'skills/spacebuilder-agent/scripts/build_space.py'; probe=root/'tests/blender_build_probe.py'
example=root/'skills/spacebuilder-agent/assets/examples/build-demo'


def run(cmd,ok=True):
    result=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace')
    if (result.returncode==0)!=ok: raise AssertionError(result.stdout+'\n'+result.stderr)
    return result.stdout


with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    def build(p,c,out,extra=(),ok=True):
        return run([sys.executable,'-X','utf8',str(builder),str(p),'--config',str(c),'--blender',args.blender,'--output',str(out),*map(str,extra)],ok)
    def inspect(mode,source,out):
        return run([args.blender,'--background','--factory-startup','--python-exit-code','1','--python',str(probe),'--',mode,str(source),str(out)])
    initial=tmp/'first.blend'
    build(example/'plan.json',example/'config.json',initial)
    inspect('verify',initial,tmp/'geometry.json')
    inspect('user_object',initial,tmp/'user.blend')
    p=json.loads((example/'plan.json').read_text(encoding='utf-8')); c=json.loads((example/'config.json').read_text(encoding='utf-8'))
    p['scene_revision']='r2'; c['plan_ref']['scene_revision']='r2'
    height=copy.deepcopy(next(m for m in p['measures'] if m['measure_id']=='wall-height'))
    height.update(measure_id='south-height',value=3.4); p['measures'].append(height)
    p['elements'][0]['measure_refs']=['long','wall-thickness','south-height']; c['bindings'][0]['dimensions']['height']='south-height'
    for name,data in [('plan2.json',p),('config2.json',c)]: (tmp/name).write_text(json.dumps(data),encoding='utf-8')
    before=hashlib.sha256((tmp/'user.blend').read_bytes()).hexdigest()
    build(tmp/'plan2.json',tmp/'config2.json',tmp/'updated.blend',('--base',tmp/'user.blend','--update','south','--update','door'))
    inspect('preserved',tmp/'updated.blend',tmp/'preserved.json')
    assert hashlib.sha256((tmp/'user.blend').read_bytes()).hexdigest()==before
    inspect('conflict',initial,tmp/'conflict.blend')
    message=build(tmp/'plan2.json',tmp/'config2.json',tmp/'rejected.blend',('--base',tmp/'conflict.blend','--update','south','--update','door'),ok=False)
    assert 'conflicts with update' in message and not (tmp/'rejected.blend').exists()
    # The explicitly chosen fallback remains functional; it is not silently selected.
    c['geometry_route']='driver_mesh'; c['route_reason']='Regression test of explicit legacy route'; c['ui_language']='en'
    (tmp/'fallback.json').write_text(json.dumps(c),encoding='utf-8')
    build(tmp/'plan2.json',tmp/'fallback.json',tmp/'fallback.blend')
    report = dict(node_route_build=True,geometry=json.loads((tmp/'geometry.json').read_text()),
        local_update=json.loads((tmp/'preserved.json').read_text()),manual_conflict_rejected=True,source_hash_unchanged=before,
        english_explicit_driver_route=True)
    if args.walkthrough:
        inspect('walkthrough', initial, tmp/'walkthrough.json')
        report['walkthrough'] = json.loads((tmp/'walkthrough.json').read_text(encoding='utf-8'))
    args.report.write_text(json.dumps(report,indent=2),encoding='utf-8')
print('BLENDER_PIPELINE_PASS',args.report)

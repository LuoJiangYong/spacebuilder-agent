"""Apply one recognized wall-height absolute proposal to a new source/model bundle."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from build_space import compile_build
from build_spatial_context import build_context,digest,encoded,file_hash,local_file,plan_ref,require,task_ref,unique
from inspect_parameters import inspect_capabilities,preview_changes

SCHEMA=Path(__file__).resolve().parents[1]/'assets/schemas/wall-height-edit.schema.json'

def derive_edit(plan,config,tasks,context,capabilities,proposal,request):
    """Pure source derivation, not proof of files, native geometry or authorization."""
    from jsonschema import Draft202012Validator
    Draft202012Validator(json.loads(SCHEMA.read_text(encoding='utf-8'))).validate(request)
    require(request['proposal_digest']==digest(proposal),'Edit proposal digest mismatch')
    require(request['base_model_sha256']==capabilities['base_evidence']['model_sha256'],'Edit base model mismatch')
    require(request['new_scene_revision']!=plan['scene_revision'],'Edit requires a new scene revision')
    preview=preview_changes(capabilities,proposal)
    require(preview['assessment']=='review_required','Edit requires an unblocked, nonempty change preview')
    require(len(preview['changes'])==1,'Only one wall height change is supported')
    change=preview['changes'][0];eid=change['element_id']
    row=next(e for e in capabilities['elements'] if e['element_id']==eid)
    require(row['type']=='wall' and change['parameter']=='height','Only a structural wall height is supported')
    compile_build(plan,config)
    occupied={v for key,idkey in (('measures','measure_id'),('sources','source_id'),('elements','element_id')) for x in plan[key] for v in (x[idkey],)}
    require(request['new_measure_id'] not in occupied and request['new_source_id'] not in occupied and request['new_measure_id']!=request['new_source_id'],'New source/measure IDs must be unused')
    target,bindings,consumers,scope=copy.deepcopy((plan,config,tasks,context['request']))
    target['scene_revision']=request['new_scene_revision'];bindings['plan_ref']=plan_ref(target)
    intent=encoded(dict(operation_id=request['operation_id'],source_policy=request['source_policy'],reason=request['reason'],
                        proposal=proposal,base_model_sha256=request['base_model_sha256'],status='design_unconfirmed_not_measurement'))
    intent_ref='edits/'+request['new_source_id']+'.json'
    for source in target['sources']:
        if source.get('local_ref') and not source['local_ref'].startswith('resource:'):source['local_ref']='sources/'+source['local_ref']
    target['sources'].append(dict(source_id=request['new_source_id'],kind='user_statement',local_ref=intent_ref,
        sha256=hashlib.sha256(intent).hexdigest(),description='单墙高度设计变更；不是量测或自动用户确认'))
    target['measures'].append(dict(measure_id=request['new_measure_id'],value=change['to_value'],unit='m',quantity='length',
        basis='design',confirmation='unconfirmed',source_refs=[request['new_source_id']],reason=request['reason']))
    binding=next(b for b in bindings['bindings'] if b['element_id']==eid);old=binding['dimensions']['height']
    binding['dimensions']['height']=request['new_measure_id']
    element=next(e for e in target['elements'] if e['element_id']==eid)
    if old not in binding['dimensions'].values():element['measure_refs']=[m for m in element['measure_refs'] if m!=old]
    element['measure_refs'].append(request['new_measure_id'])
    for task in consumers:
        task['plan_ref']['scene_revision']=target['scene_revision'];task['task_revision']=task['task_revision']+'.'+target['scene_revision']
        from validate_contracts import validate
        errors=validate(target,task);require(not errors,'Derived C2 contract invalid: '+'; '.join(errors))
    by_id=unique(consumers,'task_id');scope['plan_ref']=plan_ref(target)
    for selection in scope['task_scopes']:selection['task_ref']=task_ref(by_id[selection['task_ref']['task_id']])
    scope['base_evidence']=dict(model_ref='room.blend',report_ref='room.blend.report.json')
    manifest=compile_build(target,bindings)
    selected=sorted({eid}|{e['element_id'] for e in manifest['elements'] if e.get('host_id')==eid})
    return dict(plan=target,config=bindings,tasks=consumers,context_request=scope,intent_ref=intent_ref,intent=intent,
                manifest=manifest,selected=selected,element_id=eid,preview=preview)

def write_new(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)
    require(path.read_bytes()==data,'Edit file read-back mismatch')

def load(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def probe(model,blender,eid):
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'probe.json'
        command=[str(blender),'--background','--factory-startup','--disable-autoexec','--python-exit-code','1',
            '--python',str(Path(__file__).resolve()),'--','--probe',str(model),str(dest),eid]
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
        require(result.returncode==0,'Edit geometry probe failed: '+result.stdout[-1600:]+result.stderr[-1600:])
        return load(dest)

def native_probe(model,dest,eid):
    import bpy
    from mathutils import Vector
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from blender_editability import construction_signature
    bpy.ops.wm.open_mainfile(filepath=str(Path(model).resolve()))
    scene=bpy.context.scene;dg=bpy.context.evaluated_depsgraph_get()
    manifest=json.loads(scene['spacebuilder_manifest']);objects={o['spacebuilder_id']:o for o in scene.objects if 'spacebuilder_id' in o}
    def value(v):
        if isinstance(v,(str,int,float,bool)) or v is None:return v
        try:return list(v)
        except TypeError:return str(v)
    def material_state(material):
        groups={}
        def visit(tree):
            if tree.name in groups:return
            groups[tree.name]=dict(nodes=[dict(name=n.name,type=n.bl_idname,inputs=[(s.identifier,value(s.default_value)) for s in n.inputs if hasattr(s,'default_value')]) for n in tree.nodes],
                links=[(l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier) for l in tree.links])
            for n in tree.nodes:
                if getattr(n,'node_tree',None):visit(n.node_tree)
        if material.use_nodes:visit(material.node_tree)
        return dict(name=material.name,color=list(material.diffuse_color),groups=groups)
    records={}
    for o in scene.objects:
        key='id:'+o['spacebuilder_id'] if 'spacebuilder_id' in o else 'name:'+o.name
        records[key]=dict(type=o.type,matrix=[list(r) for r in o.matrix_world],
            signature=construction_signature(o,manifest['geometry_route']) if o.type=='MESH' else None,
            materials=[material_state(s.material) if s.material else None for s in o.material_slots],
            user_properties={k:value(o[k]) for k in o.keys() if not k.startswith(('spacebuilder_','sb_'))})
    host=objects[eid];hp=lambda key:host['sb_'+key];c,s=math.cos(hp('angle')),math.sin(hp('angle'));normal=Vector((-s,c,0))
    def hit(u,z):
        point=Vector((hp('x')+c*u,hp('y')+s*u,hp('z')+z));origin=point+normal*(hp('thickness')+1)
        ev=host.evaluated_get(dg);inverse=ev.matrix_world.inverted()
        return bool(ev.ray_cast(inverse@origin,inverse.to_3x3()@(-normal))[0])
    checks=[]
    for e in manifest['elements']:
        if e.get('host_id')!=eid:continue
        p=e['params'];u0,u1=p['offset'],p['offset']+p['width'];z0,z1=p['sill'],p['sill']+p['height'];eps=min(p['width'],p['height'],hp('thickness'))*.001
        clear=[not hit(u,z) for u,z in [((u0+u1)/2,(z0+z1)/2),(u0+eps,(z0+z1)/2),(u1-eps,(z0+z1)/2),((u0+u1)/2,z0+eps),((u0+u1)/2,z1-eps)]]
        solid=[]
        for u,z,valid in [(u0-eps,(z0+z1)/2,u0>eps),(u1+eps,(z0+z1)/2,u1<hp('length')-eps),
                          ((u0+u1)/2,z0-eps,z0>eps),((u0+u1)/2,z1+eps,z1<hp('height')-eps)]:
            if valid:solid.append(hit(u,z))
        require(all(clear) and all(solid),'Evaluated opening boundary failed: '+e['element_id'])
        checks.append(dict(element_id=e['element_id'],clear_samples=len(clear),solid_boundary_samples=len(solid),passed=True))
    Path(dest).write_bytes(encoded(dict(objects=records,opening_checks=checks)))

def check_result(before,after,oldcap,newcap,preview,eid):
    require(set(before['objects'])==set(after['objects']),'Edit changed scene object identities')
    for key,old in before['objects'].items():
        new=after['objects'][key]
        if key=='id:'+eid:
            require(old['materials']==new['materials'] and old['user_properties']==new['user_properties'],'Edit changed wall material/user data')
        else:require(old==new,'Edit changed unselected object: '+key)
    expected={p['element_id']:p['predicted_after'] for p in preview['predicted']}
    oldrows=unique(oldcap['elements'],'element_id');newrows=unique(newcap['elements'],'element_id')
    require(set(oldrows)==set(newrows),'Edit changed context element scope')
    for key,row in newrows.items():
        require(row['profile_status']=='recognized','Output parameter profile not recognized: '+key)
        target=expected.get(key,oldrows[key]['bounds'])
        for role in ('bounds_min','bounds_max'):
            require(all(abs(a-b)<=1e-5 for a,b in zip(row['bounds'][role],target[role])),'Evaluated edit bounds differ: '+key)
        for p in row['parameters']:
            prior=next(x for x in oldrows[key]['parameters'] if x['parameter']==p['parameter'])
            wanted=preview['changes'][0]['to_value'] if key==eid and p['parameter']=='height' else prior['value']
            require(abs(p['value']-wanted)<=1e-8,'Output control/guard changed: '+key+'/'+p['parameter'])
    return dict(unselected_objects_preserved=True,tracked_wall_material_preserved=True,controls_and_bounds_matched=True,
                evaluated_openings=after['opening_checks'],limits='Sampled opening boundary only; no site/clearance/visual/export acceptance.')

def verify_receipt(output,fingerprint,blender,receipt=None):
    journal=load(output/'operation.json');require(journal['input_digest']==fingerprint,'Operation ID/input conflict')
    receipt=load(output/'receipt.json') if receipt is None else receipt
    require(receipt['input_digest']==fingerprint and receipt['receipt_version']=='1' and receipt['status']=='applied','Invalid edit receipt')
    require(receipt['receipt_digest']==digest({k:v for k,v in receipt.items() if k!='receipt_digest'}),'Edit receipt digest mismatch')
    for ref,sha in receipt['artifacts'].items():require(file_hash(local_file(output,ref))==sha,'Saved edit artifact missing or changed: '+ref)
    bundle=local_file(output,receipt['plan_ref_file']).parent
    plan=load(bundle/'plan.json');tasks=[load(bundle/ref) for ref in receipt['task_refs']]
    context=load(bundle/'context.json');catalog=inspect_capabilities(plan,tasks,context,package_root=bundle,blender=blender)
    require(catalog==load(bundle/'capabilities.json'),'Saved edit capability/evidence changed')
    return receipt

def execute(plan_path,config_path,task_paths,context_path,cap_path,proposal_path,request_path,root,blender,output,recover=False):
    paths=[plan_path,config_path,*task_paths,context_path,cap_path,proposal_path,request_path]
    frozen={str(p.resolve()):file_hash(p) for p in paths};plan,config=load(plan_path),load(config_path)
    tasks=[load(p) for p in task_paths];context,cap,proposal,request=map(load,(context_path,cap_path,proposal_path,request_path))
    actual=inspect_capabilities(plan,tasks,context,package_root=root,blender=blender)
    require(cap==actual,'Edit capability cache changed or stale')
    base=local_file(root,context['base_evidence']['model_ref']);report_path=local_file(root,context['base_evidence']['report_ref']);report=load(report_path)
    require(hashlib.sha256(encoded(config)).hexdigest()==report['embedded_snapshot_sha256']['Spacebuilder_BuildConfig.json'],'Edit config differs from native snapshot')
    derived=derive_edit(plan,config,tasks,context,cap,proposal,request)
    sources={}
    for source in plan['sources']:
        ref=source.get('local_ref')
        if ref and not ref.startswith('resource:'):
            path=local_file(root,ref);raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
            require(not source.get('sha256') or source['sha256']==sha,'Edit source hash mismatch')
            sources['sources/'+ref]=raw;frozen[str(path)]=sha
    frozen.update({str(base):file_hash(base),str(report_path):file_hash(report_path)})
    fingerprint=digest(dict(request=request,plan=plan,config=config,tasks=tasks,context=context,capabilities=cap,proposal=proposal,
                            source_hashes={ref:hashlib.sha256(raw).hexdigest() for ref,raw in sources.items()}))
    def unchanged():require(all(file_hash(Path(p))==sha for p,sha in frozen.items()),'Edit input/base changed during execution')
    if output.exists():
        require(output.is_dir() and (output/'operation.json').is_file(),'Output is not an owned edit bundle')
        require(load(output/'operation.json').get('input_digest')==fingerprint,'Operation ID/input conflict')
        if (output/'receipt.json').exists():
            receipt=verify_receipt(output,fingerprint,blender);unchanged();return dict(ok=True,replayed=True,receipt=str(output/'receipt.json'),receipt_digest=receipt['receipt_digest'])
        require(recover,'Incomplete edit bundle; explicit --recover required')
    else:
        require(not recover,'Recovery requires an existing incomplete operation bundle')
        output.mkdir(exist_ok=False)
        write_new(output/'operation.json',encoded(dict(operation_version='1',operation_id=request['operation_id'],input_digest=fingerprint)))
    attempt=Path(tempfile.mkdtemp(prefix='attempt-',dir=output))
    try:
        for ref,raw in sources.items():write_new(attempt/ref,raw)
        write_new(attempt/derived['intent_ref'],derived['intent'])
        for name in ('plan','config','context_request'):write_new(attempt/(name+'.json'),encoded(derived[name]))
        task_refs=[]
        for i,task in enumerate(derived['tasks']):
            ref='tasks/'+str(i+1)+'.json';write_new(attempt/ref,encoded(task));task_refs.append(ref)
        before=probe(base,blender,derived['element_id'])
        command=[sys.executable,'-X','utf8',str(Path(__file__).with_name('build_space.py')),str(attempt/'plan.json'),'--config',str(attempt/'config.json'),
                 '--blender',str(blender),'--base',str(base),'--output',str(attempt/'room.blend')]
        for eid in derived['selected']:command+=['--update',eid]
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
        write_new(attempt/'build.log',(result.stdout+result.stderr).encode('utf-8'))
        require(result.returncode==0,'Bounded edit build failed: '+result.stdout[-2200:]+result.stderr[-1000:])
        newcontext=build_context(derived['plan'],derived['tasks'],derived['context_request'],package_root=attempt,blender=blender)
        newcap=inspect_capabilities(derived['plan'],derived['tasks'],newcontext,package_root=attempt,blender=blender)
        after=probe(attempt/'room.blend',blender,derived['element_id'])
        validation=check_result(before,after,cap,newcap,derived['preview'],derived['element_id'])
        for name,value in [('context',newcontext),('capabilities',newcap),('preview',derived['preview']),('verification',validation)]:write_new(attempt/(name+'.json'),encoded(value))
        unchanged()
        receipt=dict(receipt_version='1',operation_id=request['operation_id'],input_digest=fingerprint,status='applied',
            source_plan_ref=plan_ref(plan),plan_ref=plan_ref(derived['plan']),source_policy=request['source_policy'],
            updated_ids=derived['selected'],plan_ref_file=(attempt/'plan.json').relative_to(output).as_posix(),task_refs=task_refs,
            artifacts={p.relative_to(output).as_posix():file_hash(p) for p in attempt.rglob('*') if p.is_file()},verification=validation,
            limits=['Single writer; no concurrent application protocol.','New design source, not measured/user-confirmed.','No C3 instance editing, visual, export, UI or downstream acceptance.'])
        receipt['receipt_digest']=digest(receipt)
        verify_receipt(output,fingerprint,blender,receipt=receipt);unchanged()
        write_new(output/'receipt.json',encoded(receipt))
        return dict(ok=True,replayed=False,receipt=str(output/'receipt.json'),receipt_digest=receipt['receipt_digest'])
    except Exception as exc:
        write_new(attempt/'failure.json',encoded(dict(status='incomplete_not_applied_verified',error=str(exc),input_digest=fingerprint)))
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('plan',type=Path)
    for name in ('config','context','capabilities','proposal','request','package-root','blender','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--task',action='append',type=Path,required=True);p.add_argument('--recover',action='store_true');a=p.parse_args()
    try:
        require(a.output.parent.is_dir(),'Edit output parent missing')
        result=execute(a.plan,a.config,a.task,a.context,a.capabilities,a.proposal,a.request,a.package_root.resolve(),a.blender,a.output.resolve(),a.recover)
    except Exception as exc:print(json.dumps(dict(ok=False,error=str(exc)),ensure_ascii=False));return 1
    print(json.dumps(result,ensure_ascii=False));return 0

if __name__=='__main__':
    if '--probe' in sys.argv:native_probe(*sys.argv[sys.argv.index('--probe')+1:])
    else:raise SystemExit(main())

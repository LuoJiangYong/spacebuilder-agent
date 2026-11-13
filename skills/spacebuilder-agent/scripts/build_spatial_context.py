"""Derive scoped, read-only C1 context for C2 tasks; optionally read an existing native base."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

SCHEMA=Path(__file__).resolve().parents[1]/'assets/schemas/spatial-context-request.schema.json'

def require(condition,message):
    if not condition: raise ValueError(message)

def serialized(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)

def digest(value): return hashlib.sha256(serialized(value).encode('utf-8')).hexdigest()

def encoded(value): return (serialized(value)+'\n').encode('utf-8')

def file_hash(path):
    result=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''): result.update(block)
    return result.hexdigest()

def local_file(root,ref,required=True):
    require(isinstance(ref,str) and bool(ref),'Local file reference required')
    require(not ref.startswith('/') and not any(c in ref for c in ':\\%?#') and not any(ord(c)<32 for c in ref),'Unsafe context file reference')
    require(all(p not in ('','.','..') for p in ref.split('/')),'Unsafe context file reference')
    path=(root/ref).resolve()
    require(path.is_relative_to(root),'Context file escapes package root')
    if not path.is_file():
        require(not required,'Missing context evidence file: '+ref)
        return None
    return path

def task_ref(task): return {k:task[k] for k in ('task_id','task_revision','asset_id','design_revision')}

def plan_ref(plan): return {k:plan[k] for k in ('project_id','scene_id','scene_revision')}

def unique(items,key):
    result={x[key]:x for x in items}
    require(len(result)==len(items),'Duplicate '+key)
    return result

def collect_refs(value,measure_ids,source_ids):
    if isinstance(value,dict):
        source_ids.update(value.get('source_refs',[]))
        if 'source_ref' in value: source_ids.add(value['source_ref'])
        measure_ids.update(value.get('measure_refs',[]))
        measure_ids.update(value[k] for k in ('measure_ref','width_ref','height_ref') if k in value)
        for item in value.values(): collect_refs(item,measure_ids,source_ids)
    elif isinstance(value,list):
        for item in value: collect_refs(item,measure_ids,source_ids)

def selection_for(plan,task,space_specs):
    selected_spaces=set(space_specs)
    elements=[e for e in plan['elements'] if selected_spaces.intersection(e['space_refs'])]
    element_ids={e['element_id'] for e in elements}
    owners=selected_spaces|element_ids
    anchors={a['anchor_id']:a for a in plan['anchors']}
    selected_anchors={aid for aid,a in anchors.items() if a['owner_id'] in owners}
    def anchor_closure(aid):
        a=anchors[aid]
        require(a['owner_id'] in owners,'Target anchor outside explicit task spaces: '+aid)
        selected_anchors.add(aid)
        for dependency in (a['geometry'] or {}).get('plane_refs',[]): anchor_closure(dependency)
    for relation in task['installation']: anchor_closure(relation['target_anchor'])
    for aid in list(selected_anchors): anchor_closure(aid)
    mids=set(); sids=set()
    collect_refs(task,mids,sids)
    collect_refs(elements,mids,sids)
    selected_rooms=[s for s in plan['spaces'] if s['space_id'] in selected_spaces]
    collect_refs(selected_rooms,mids,sids)
    collect_refs([anchors[aid] for aid in selected_anchors],mids,sids)
    for spec in space_specs.values(): mids.update(spec['measure_refs'])
    measures={m['measure_id']:m for m in plan['measures']}
    local_ids={d['measure_id'] for d in task['target_dimensions'].values() if 'measure_ref' not in d}
    require(mids<=set(measures)|local_ids,'Unresolved measure in spatial selection')
    mids.intersection_update(measures)
    collect_refs([measures[mid] for mid in mids],set(),sids)
    return dict(space_refs=sorted(selected_spaces),element_refs=sorted(element_ids),anchor_refs=sorted(selected_anchors),
                measure_refs=sorted(mids),source_refs=sorted(sids))

def source_receipts(plan,source_ids,root):
    receipts=[]
    for source in plan['sources']:
        if source['source_id'] not in source_ids: continue
        ref=source.get('local_ref')
        row=dict(source_id=source['source_id'],content_interpretation='not_checked')
        path=local_file(root,ref,required=False) if ref and not ref.startswith('resource:') else None
        if path is None:
            row.update(status='not_read',reason='Missing local file, statement or unresolved resource; no substitute selected')
        else:
            sha=file_hash(path)
            require('sha256' not in source or source['sha256']==sha,'Context source hash mismatch: '+source['source_id'])
            row.update(status='read',file_ref=ref,sha256=sha,hash_pinned='sha256' in source)
        receipts.append(row)
    return receipts

def read_native(model,blender,*,controls=False):
    require(blender is not None,'Base evidence requires an explicit Blender executable for fresh read-only verification')
    with tempfile.TemporaryDirectory() as tmp:
        result_file=Path(tmp)/'native-read.json'
        command=[str(blender),'--background','--factory-startup','--disable-autoexec','--python-exit-code','1',
                 '--python',str(Path(__file__).resolve()),'--','--native-read',str(model),str(result_file)]
        if controls: command.append('--control-details')
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
        require(result.returncode==0,'Native base read failed: '+result.stdout[-1800:]+result.stderr[-1800:])
        return json.loads(result_file.read_text(encoding='utf-8'))

def matched_base(plan,request,root,blender):
    evidence=request['base_evidence']
    if evidence is None: return dict(status='not_provided',objects=[],unbuilt_elements=None)
    model=local_file(root,evidence['model_ref']); report_file=local_file(root,evidence['report_ref'])
    require(model.suffix.lower()=='.blend','Context base must be an existing .blend')
    before=file_hash(model); report_sha=file_hash(report_file)
    report=json.loads(report_file.read_text(encoding='utf-8-sig'))
    require(report.get('build_report_version')=='1' and report.get('saved_and_reopened') is True,'Unsupported or incomplete base report')
    require(report.get('output_sha256')==before,'Base model hash differs from report')
    manifest=report['manifest']
    require(manifest.get('build_manifest_version')=='1','Unsupported base manifest version')
    require(manifest['plan_ref']==plan_ref(plan),'Base plan version mismatch')
    require(manifest['coordinate_frame']==plan['coordinate_frame'],'Base coordinate frame mismatch')
    expected_snapshot=hashlib.sha256(encoded(plan)).hexdigest()
    require(report['embedded_snapshot_sha256']['Spacebuilder_Plan.json']==expected_snapshot,'Base C1 snapshot mismatch')
    native=read_native(model,blender)
    require(native['plan']==plan,'Native C1 differs from supplied C1')
    require(native['snapshot_sha256']==report['embedded_snapshot_sha256'],'Native snapshot hash differs from report')
    from build_space import compile_build
    require(compile_build(plan,native['config'])==manifest==native['manifest'],'Native/config/report build evidence mismatch')
    actual=unique(native['objects'],'element_id'); recorded=unique(report['objects'],'element_id')
    require(set(actual)==set(recorded)=={e['element_id'] for e in manifest['elements']},'Native base identity mismatch')
    for eid,row in actual.items():
        expected=recorded[eid]
        element=next(e for e in manifest['elements'] if e['element_id']==eid)
        require(row['space_refs']==expected['space_refs']==element['space_refs'],'Native object space mismatch: '+eid)
        for key in ('bounds_min','bounds_max'):
            require(len(expected[key])==3 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in expected[key]),'Invalid base bounds')
            require(all(abs(a-b)<=1e-5 for a,b in zip(row[key],expected[key])),'Native geometry differs from report: '+eid)
    require(file_hash(model)==before and file_hash(report_file)==report_sha,'Base evidence changed during read')
    return dict(status='native_and_report_matched',model_ref=evidence['model_ref'],report_ref=evidence['report_ref'],
                model_sha256=before,report_sha256=report_sha,blender_version=native['blender_version'],
                snapshot_sha256=native['snapshot_sha256'],objects=native['objects'],unbuilt_elements=manifest['unbuilt_elements'],
                verification_scope='Fresh read-only native snapshot/identity/bounds coherence; no installation or visual acceptance')

def build_context(plan,tasks,request,*,package_root,blender=None):
    from jsonschema import Draft202012Validator
    from validate_contracts import validate
    require(bool(tasks),'At least one C2 task required')
    for task in tasks:
        errors=validate(plan,task); require(not errors,'\n'.join(errors))
    schema_errors=[e.message for e in Draft202012Validator(json.loads(SCHEMA.read_text(encoding='utf-8'))).iter_errors(request)]
    require(not schema_errors,'Context request schema: '+'; '.join(schema_errors))
    require(request['plan_ref']==plan_ref(plan),'Context request plan version mismatch')
    root=Path(package_root).resolve(); require(root.is_dir(),'Explicit context package root must exist')
    task_map=unique(tasks,'task_id'); unique(tasks,'asset_id')
    specs=unique(request['spaces'],'space_id')
    require(set(specs)<=set(plan['scope']['spaces']),'Requested space outside C1 scope')
    mids={m['measure_id'] for m in plan['measures']}
    require(all(set(s['measure_refs'])<=mids for s in specs.values()),'Unknown explicit room measure')
    scopes={s['task_ref']['task_id']:s for s in request['task_scopes']}
    require(len(scopes)==len(request['task_scopes']) and set(scopes)==set(task_map),'Context task set mismatch or duplicate')
    require(set(specs)=={sid for s in scopes.values() for sid in s['space_refs']},'Context contains unused or undeclared spaces')
    bindings=[]
    for tid in sorted(task_map):
        task=task_map[tid]; scope=scopes[tid]
        require(scope['task_ref']==task_ref(task),'Context task version/identity mismatch: '+tid)
        selection=selection_for(plan,task,{sid:specs[sid] for sid in scope['space_refs']})
        bindings.append(dict(task_ref=task_ref(task),task_digest=digest(task),**selection))
    def union(key):return {v for b in bindings for v in b[key]}
    space_ids=union('space_refs'); element_ids=union('element_refs'); anchor_ids=union('anchor_refs')
    measure_ids=union('measure_refs'); source_ids=union('source_refs')
    shared={key:[copy.deepcopy(x) for x in plan[key] if x[id_key] in ids] for key,id_key,ids in [
        ('spaces','space_id',space_ids),('elements','element_id',element_ids),('anchors','anchor_id',anchor_ids),
        ('measures','measure_id',measure_ids),('sources','source_id',source_ids)]}
    selected_ids=space_ids|element_ids|anchor_ids|measure_ids|source_ids|{plan['project_id'],plan['scene_id']}
    all_ids={plan['project_id'],plan['scene_id']}
    for key,id_key in [('spaces','space_id'),('elements','element_id'),('anchors','anchor_id'),('measures','measure_id'),('sources','source_id')]:
        all_ids.update(x[id_key] for x in plan[key])
    shared['planning_issues']=[copy.deepcopy(i) for i in plan['unresolved'] if i['object_id'] in selected_ids]
    shared['unscoped_planning_issues']=[copy.deepcopy(i) for i in plan['unresolved'] if i['object_id'] not in all_ids]
    shared['outside_scope_issue_count']=sum(i['object_id'] in all_ids-selected_ids for i in plan['unresolved'])
    shared['neighbors']=[]
    for space in plan['spaces']:
        sid=space['space_id']
        via=[e for e in shared['elements'] if sid in e['space_refs'] and space_ids.intersection(set(e['space_refs'])-{sid})]
        if via:
            shared['neighbors'].append(dict(space_id=sid,label=space['label'],via_elements=[e['element_id'] for e in via],
                for_spaces=sorted({owner for e in via for owner in e['space_refs'] if owner in space_ids and owner!=sid})))
    receipts=source_receipts(plan,source_ids,root)
    base=matched_base(plan,request,root,blender)
    base['objects']=[o for o in base['objects'] if o['element_id'] in element_ids]
    if base['unbuilt_elements'] is not None: base['unbuilt_elements']=[eid for eid in base['unbuilt_elements'] if eid in element_ids]
    for receipt in receipts:
        if receipt['status']=='read': require(file_hash(local_file(root,receipt['file_ref']))==receipt['sha256'],'Context source changed during read')
    result=dict(context_version='1',read_only=True,plan_ref=plan_ref(plan),plan_digest=digest(plan),
                coordinate_frame=copy.deepcopy(plan['coordinate_frame']),request=copy.deepcopy(request),shared=shared,
                task_bindings=bindings,source_receipts=receipts,base_evidence=base,
                limits=['Derived snapshot, not a second editable source of spatial truth; edit C1 then regenerate.',
                        'Only explicit spaces, anchor owners and shared-element neighbors; no geometric adjacency inference.',
                        'Null/assumed/unconfirmed data remain unchanged; context does not resolve or bypass C1/C2 issues.',
                        'No placement, clearance, installation, visual, production or edit acceptance follows from this context.'])
    result['context_digest']=digest(result)
    return result

def validate_context(plan,tasks,context,*,package_root,blender=None):
    require(isinstance(context,dict),'Unsupported spatial context')
    require(context.get('context_version')=='1' and context.get('read_only') is True,'Unsupported spatial context')
    require(context.get('plan_ref')==plan_ref(plan) and context.get('plan_digest')==digest(plan),'Spatial context C1/frame/version changed')
    expected=build_context(plan,tasks,context['request'],package_root=package_root,blender=blender)
    require(context==expected,'Spatial context modified, stale, or belongs to different tasks/evidence')

def task_context(context,task):
    require(isinstance(context,dict),'Unsupported spatial context')
    require(context.get('context_version')=='1' and context.get('read_only') is True,'Unsupported spatial context')
    unsigned={k:v for k,v in context.items() if k!='context_digest'}
    require(context.get('context_digest')==digest(unsigned),'Spatial context content digest mismatch')
    binding=next((b for b in context['task_bindings'] if b['task_ref']==task_ref(task)),None)
    require(binding is not None and binding['task_digest']==digest(task),'Task not bound to this exact context')
    shared=context['shared']; result=dict(context_version='1',read_only=True,context_digest=context['context_digest'],
        plan_ref=context['plan_ref'],plan_digest=context['plan_digest'],coordinate_frame=context['coordinate_frame'],binding=binding)
    for key,id_key,ref_key in [('spaces','space_id','space_refs'),('elements','element_id','element_refs'),('anchors','anchor_id','anchor_refs'),
                               ('measures','measure_id','measure_refs'),('sources','source_id','source_refs')]:
        result[key]=[x for x in shared[key] if x[id_key] in binding[ref_key]]
    selected={identifier for key,values in binding.items() if key.endswith('_refs') for identifier in values}|{context['plan_ref']['project_id'],context['plan_ref']['scene_id']}
    result['planning_issues']=[i for i in shared['planning_issues'] if i['object_id'] in selected]
    result['unscoped_planning_issues']=shared['unscoped_planning_issues']
    result['outside_scope_issue_count']=shared['outside_scope_issue_count']+len(shared['planning_issues'])-len(result['planning_issues'])
    result['neighbors']=[n for n in shared['neighbors'] if n['space_id'] not in binding['space_refs'] and set(n['for_spaces']).intersection(binding['space_refs'])]
    result['source_receipts']=[r for r in context['source_receipts'] if r['source_id'] in binding['source_refs']]
    result['base_evidence']=dict(context['base_evidence'])
    result['base_evidence']['objects']=[o for o in context['base_evidence']['objects'] if o['element_id'] in binding['element_refs']]
    if context['base_evidence']['unbuilt_elements'] is not None:
        result['base_evidence']['unbuilt_elements']=[e for e in context['base_evidence']['unbuilt_elements'] if e in binding['element_refs']]
    result['task_dimensions']=task['target_dimensions']; result['task_issues']=task['unresolved']; result['limits']=context['limits']
    return copy.deepcopy(result)

def native_snapshot(controls=False):
    import bpy
    texts={k:bpy.data.texts[k].as_string() for k in ('Spacebuilder_Plan.json','Spacebuilder_BuildConfig.json')}
    dg=bpy.context.evaluated_depsgraph_get(); objects=[]
    for obj in bpy.context.scene.objects:
        if 'spacebuilder_id' not in obj: continue
        require(obj.type=='MESH','Managed base object must be mesh')
        ev=obj.evaluated_get(dg); mesh=ev.to_mesh(); pts=[ev.matrix_world @ v.co for v in mesh.vertices]
        require(bool(pts) and all(math.isfinite(v) for p in pts for v in p),'Invalid native evaluated geometry')
        objects.append(dict(element_id=obj['spacebuilder_id'],space_refs=json.loads(obj['spacebuilder_space_refs']),
                            bounds_min=[min(p[i] for p in pts) for i in range(3)],bounds_max=[max(p[i] for p in pts) for i in range(3)]))
        ev.to_mesh_clear()
    objects.sort(key=lambda o:o['element_id'])
    result=dict(plan=json.loads(texts['Spacebuilder_Plan.json']),config=json.loads(texts['Spacebuilder_BuildConfig.json']),
                manifest=json.loads(bpy.context.scene['spacebuilder_manifest']),objects=objects,blender_version=bpy.app.version_string,
                snapshot_sha256={k:hashlib.sha256(v.encode('utf-8')).hexdigest() for k,v in texts.items()})
    if controls:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from blender_editability import parameter_details
        manifest=result['manifest']
        result['control_details']=sorted([parameter_details(o,manifest['geometry_route'],manifest['ui_language'])
            for o in bpy.context.scene.objects if 'spacebuilder_id' in o],key=lambda o:o['element_id'])
    return result

def native_worker(model,output,controls=False):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=str(Path(model).resolve()))
    Path(output).write_bytes(encoded(native_snapshot(controls)))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path); parser.add_argument('--task',type=Path,action='append',required=True)
    parser.add_argument('--request',type=Path,required=True); parser.add_argument('--package-root',type=Path,required=True)
    parser.add_argument('--blender',type=Path); parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        require(not args.output.exists(),'Context output already exists')
        require(args.output.parent.is_dir(),'Context output parent missing')
        paths=[args.plan,*args.task,args.request]; raw=[p.read_bytes() for p in paths]
        inputs=[json.loads(b.decode('utf-8-sig')) for b in raw]
        context=build_context(inputs[0],inputs[1:-1],inputs[-1],package_root=args.package_root,blender=args.blender)
        require(all(p.read_bytes()==b for p,b in zip(paths,raw)),'Context inputs changed during read')
        data=encoded(context)
        with args.output.open('xb') as stream: stream.write(data)
        require(args.output.read_bytes()==data,'Context output read-back mismatch')
    except Exception as exc:
        print(json.dumps(dict(ok=False,error=str(exc)),ensure_ascii=False)); return 1
    print(json.dumps(dict(ok=True,output=str(args.output),tasks=len(args.task),read_only=True,
                         context_digest=context['context_digest'],base=context['base_evidence']['status']),ensure_ascii=False))
    return 0

if __name__=='__main__':
    if '--native-read' in sys.argv:
        rest=sys.argv[sys.argv.index('--native-read')+1:]; native_worker(rest[0],rest[1],'--control-details' in rest[2:])
    else: sys.exit(main())

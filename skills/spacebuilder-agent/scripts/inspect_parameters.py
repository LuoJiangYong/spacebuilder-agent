"""Read verified structural controls and preview absolute changes. No apply command."""
import argparse
import copy
import json
import math
from pathlib import Path
import re

from build_spatial_context import (digest,encoded,file_hash,local_file,plan_ref,read_native,require,task_ref,unique,validate_context)

SCHEMA=Path(__file__).resolve().parents[1]/'assets/schemas/parameter-proposal.schema.json'
ROLES={'wall':('length','thickness','height','x','y','z','angle'),
       'slab':('length','width','thickness','x','y','z','angle'),'opening':('width','height','offset','sill')}

def state_for(element):
    state=dict(element['params'])
    if element['type']!='opening':state.update(zip(('x','y','z'),element['origin']));state['angle']=element['angle']
    return state

def bounds_for(element,states):
    p=states[element['element_id']]
    if element['type']=='opening':
        h=states[element['host_id']];x,y,z=[h[k] for k in ('x','y','z')];angle=h['angle']
        u0,u1=p['offset'],p['offset']+p['width'];v0,v1=-(h['thickness']+.02)/2,(h['thickness']+.02)/2
        z0,z1=z+p['sill'],z+p['sill']+p['height']
    else:
        x,y,z=[p[k] for k in ('x','y','z')];angle=p['angle'];u0,u1=0,p['length']
        if element['type']=='wall':v0,v1=-p['thickness']/2,p['thickness']/2;z0,z1=z,z+p['height']
        else:v0,v1=0,p['width'];z0,z1=z-p['thickness'],z
    c,s=math.cos(angle),math.sin(angle)
    pts=[(x+c*u-s*v,y+s*u+c*v,h) for u in (u0,u1) for v in (v0,v1) for h in (z0,z1)]
    require(all(math.isfinite(v) for p in pts for v in p),'Prediction overflow or non-finite envelope')
    return dict(bounds_min=[min(v[i] for v in pts) for i in range(3)],bounds_max=[max(v[i] for v in pts) for i in range(3)])

def driver_specs(element,size_path):
    eid=element['element_id'];host=element.get('host_id');kind=element['type'];specs=[]
    def add(path,index,expression,local=(),remote=()):
        specs.append(dict(data_path=path,index=index,expression=expression,
            variables={name:(owner,'["sb_'+name+'"]') for names,owner in ((local,eid),(remote,host)) for name in names}))
    if kind!='opening':
        depth='thickness' if kind=='wall' else 'width';height='height' if kind=='wall' else 'thickness'
        for i,key in enumerate(('length',depth,height)):add(size_path,i,key,(key,))
        add('rotation_euler',2,'angle',('angle',))
        add('location',0,'x+cos(angle)*length/2' if kind=='wall' else 'x+cos(angle)*length/2-sin(angle)*width/2',('x','angle','length') if kind=='wall' else ('x','angle','length','width'))
        add('location',1,'y+sin(angle)*length/2' if kind=='wall' else 'y+sin(angle)*length/2+cos(angle)*width/2',('y','angle','length') if kind=='wall' else ('y','angle','length','width'))
        add('location',2,'z+height/2' if kind=='wall' else 'z-thickness/2',('z','height') if kind=='wall' else ('z','thickness'))
    else:
        add(size_path,0,'width',('width',));add(size_path,1,'thickness+0.02',remote=('thickness',));add(size_path,2,'height',('height',))
        add('rotation_euler',2,'angle',remote=('angle',))
        add('location',0,'x+cos(angle)*(offset+width/2)',('offset','width'),('x','angle'))
        add('location',1,'y+sin(angle)*(offset+width/2)',('offset','width'),('y','angle'))
        add('location',2,'z+sill+height/2',('sill','height'),('z',))
    return specs

def profile_issues(element,detail,manifest,states):
    issues=[];kind=element['type'];eid=element['element_id']
    if manifest['geometry_route']!='geometry_nodes':issues.append('Only build-v1 geometry_nodes is previewed')
    if not detail['signature_matches']:issues.append('Saved construction fingerprint differs')
    if not detail['unit_cube'] or detail['parented'] or detail['constraints'] or detail['animated']:issues.append('Unsupported mesh/parent/constraint/animation')
    if any(abs(v-1)>1e-6 for v in detail['scale']) or any(abs(v)>1e-6 for v in detail['rotation'][:2]):issues.append('Unsupported object scale or non-planar rotation')
    for role,value in states[eid].items():
        observed=detail['parameters'].get(role,{}).get('value')
        if observed is None or not math.isfinite(observed) or abs(observed-value)>1e-8:issues.append('Control differs from C1 binding: '+role)
    nodes=[m for m in detail['modifiers'] if m['type']=='NODES']
    booleans=[m for m in detail['modifiers'] if m['type']=='BOOLEAN']
    expected_cutters={e['element_id'] for e in manifest['elements'] if e.get('host_id')==eid}
    if len(expected_cutters)>1:issues.append('Multiple openings on one wall need a separate preview profile')
    if len(nodes)!=1 or len(nodes)+len(booleans)!=len(detail['modifiers']) or any(not m['enabled'] for m in detail['modifiers']):
        return issues+['Unsupported modifier stack']
    if {m['object_id'] for m in booleans}!=expected_cutters or any(m['operation']!='DIFFERENCE' or m['solver']!='EXACT' for m in booleans):issues.append('Boolean host/cutter relationship differs')
    node=nodes[0];inputs=node.get('inputs',{})
    if set(inputs)!=set(('size','offset','rotation','pivot')):return issues+['Missing node inputs']
    if any(abs(v)>1e-7 for key in ('offset','rotation','pivot') for v in inputs[key]['value']):issues.append('Node-local transforms are not previewed')
    graph=node.get('graph',[])
    if [g['type'] for g in graph]!=['NodeGroupInput','ShaderNodeVectorMath','GeometryNodeTransform','GeometryNodeTransform','GeometryNodeTransform','NodeGroupOutput']:
        return issues+['Unsupported node graph']
    if graph[1]['operation']!='SCALE' or graph[1]['defaults'].get('Scale')!=-1:issues.append('Pivot transform differs')
    for i in (2,3,4):
        if graph[i]['mode'] not in (None,'COMPONENTS'):issues.append('Matrix-mode node transform is not previewed')
    for i in (2,4):
        if graph[i]['defaults'].get('Scale')!=[1,1,1] or graph[i]['defaults'].get('Rotation')!=[0,0,0]:issues.append('Extra node scale/rotation differs')
    language=manifest['ui_language'];labels=('几何','尺寸','局部偏移','局部旋转','缩放中心') if language=='zh-CN' else ('Geometry','Size','Local Offset','Local Rotation','Scale Pivot')
    geometry,size,offset,rotation,pivot=labels
    expected_links=[(0,pivot,1,'Vector'),(0,geometry,2,'Geometry'),(1,'Vector',2,'Translation'),(2,'Geometry',3,'Geometry'),
                    (0,size,3,'Scale'),(0,offset,3,'Translation'),(0,rotation,3,'Rotation'),(3,'Geometry',4,'Geometry'),
                    (0,pivot,4,'Translation'),(4,'Geometry',5,geometry)]
    if sorted(map(tuple,node.get('links',[])))!=sorted(expected_links):issues.append('Node graph links differ')
    specs=driver_specs(element,inputs['size']['path']);actual={(d['data_path'],d['index']):d for d in detail['drivers']}
    if len(actual)!=len(detail['drivers']) or set(actual)!={(d['data_path'],d['index']) for d in specs}:return issues+['Driver destinations differ']
    for spec in specs:
        observed=actual[(spec['data_path'],spec['index'])];variables={}
        for v in observed['variables']:
            if v['type']!='SINGLE_PROP' or len(v['targets'])!=1:issues.append('Unsupported driver variable');continue
            t=v['targets'][0];variables[v['name']]=(t['element_id'],t['data_path'])
        if not observed['valid'] or observed['muted'] or observed['type']!='SCRIPTED' or observed['expression']!=spec['expression'] or variables!=spec['variables']:
            issues.append('Driver binding differs: '+spec['data_path']+'/'+str(spec['index']))
    return sorted(set(issues))

def catalog_from_native(plan,tasks,context,native):
    """Pure derivation after file/native validation; does not by itself verify files."""
    manifest=native['manifest'];elements=unique(manifest['elements'],'element_id');details=unique(native['control_details'],'element_id')
    states={eid:state_for(e) for eid,e in elements.items()};bounds=unique(native['objects'],'element_id')
    selected={e['element_id'] for e in context['shared']['elements']};measures=unique(plan['measures'],'measure_id')
    rows=[];driver_edges=[];boolean_edges=[]
    for eid,e in elements.items():
        for d in details[eid]['drivers']:
            for var in d['variables']:
                for target in var['targets']:
                    match=re.fullmatch(r'\["sb_([a-z_]+)"\]',target['data_path'])
                    if match and target['element_id']:
                        driver_edges.append(dict(source_element_id=target['element_id'],parameter=match.group(1),target_element_id=eid))
        if e['type']=='opening':boolean_edges.append(dict(cutter_id=eid,host_id=e['host_id']))
        if eid not in selected:continue
        detail=details[eid];issues=profile_issues(e,detail,manifest,states)
        outer=bounds_for(e,states)
        if any(abs(a-b)>1e-5 for key in ('bounds_min','bounds_max') for a,b in zip(outer[key],bounds[eid][key])):issues.append('Evaluated bounds differ from supported outer envelope')
        parameters=[]
        for role in ROLES[e['type']]:
            observed=detail['parameters'].get(role);mid=e['source_binding']['dimensions'].get(role)
            source=dict(measure_ref=mid,measure=copy.deepcopy(measures[mid])) if mid else dict(c1_geometry=copy.deepcopy(next(x['geometry'] for x in plan['elements'] if x['element_id']==eid)),field='direction' if role=='angle' else 'origin/'+str(('x','y','z').index(role)))
            parameters.append(dict(parameter=role,label=observed['label'] if observed else role,value=observed['value'] if observed else None,
                unit='rad' if role=='angle' else 'm',support='preview_supported' if not issues else 'unsupported',source=source))
        rows.append(dict(element_id=eid,type=e['type'],label=detail['label'],space_refs=e['space_refs'],host_id=e.get('host_id'),
                         profile_status='recognized' if not issues else 'unsupported',issues=sorted(set(issues)),parameters=parameters,
                         bounds={k:bounds[eid][k] for k in ('bounds_min','bounds_max')},signature=detail['signature'],
                         observed_shader_inputs=detail['shader_inputs'],behavior_test='not_run_this_batch'))
    rows.sort(key=lambda e:e['element_id'])
    consumers=[]
    for mid in sorted({m for e in elements.values() for m in e['source_binding']['dimensions'].values()}):
        consumers.append(dict(measure_id=mid,controls=[dict(element_id=e['element_id'],parameter=role,space_refs=e['space_refs'])
            for e in elements.values() for role,measure in e['source_binding']['dimensions'].items() if measure==mid]))
    def dedup(values):return sorted({json.dumps(v,sort_keys=True):v for v in values}.values(),key=lambda v:json.dumps(v,sort_keys=True))
    result=dict(capability_version='1',read_only=True,apply_available=False,context_digest=context['context_digest'],plan_ref=plan_ref(plan),plan_digest=context['plan_digest'],
        coordinate_frame=copy.deepcopy(plan['coordinate_frame']),base_evidence=copy.deepcopy(context['base_evidence']),elements=rows,
        unbuilt_elements=[e for e in context['shared']['elements'] if e['element_id'] not in elements],
        driver_dependencies=dedup(driver_edges),boolean_dependencies=boolean_edges,shared_measure_consumers=consumers,
        task_protections=[dict(task_ref=task_ref(t),protected_dimensions=t['protected_dimensions'],target_dimensions=t['target_dimensions'],
            scope='Asset-local C2 declarations; not automatically mapped to structural controls') for t in tasks],
        unsupported_features=['arbitrary or modified node/mesh graphs','node-local transforms','materials/colors','topology or host changes','room/wall/slab automatic rearrangement'],
        limits=['Recognition checks saved fingerprint, actual graph/drivers and current bindings; no parameter perturbation performed.',
                'Numerical outer-envelope prediction only; openings, corners, contacts, clearance and materials require later evaluated checks.',
                'No source C1 edit, model edit, user adoption or application is performed.'])
    result['capability_digest']=digest(result)
    return copy.deepcopy(result)

def inspect_capabilities(plan,tasks,context,*,package_root,blender):
    validate_context(plan,tasks,context,package_root=package_root,blender=blender)
    require(context['base_evidence']['status']=='native_and_report_matched','Parameter inventory requires a verified native base')
    root=Path(package_root).resolve();model=local_file(root,context['base_evidence']['model_ref'])
    require(file_hash(model)==context['base_evidence']['model_sha256'],'Parameter base changed')
    native=read_native(model,blender,controls=True)
    require(native['plan']==plan and native['manifest']['plan_ref']==plan_ref(plan),'Parameter native plan mismatch')
    require(file_hash(model)==context['base_evidence']['model_sha256'],'Parameter base changed during read')
    return catalog_from_native(plan,tasks,context,native)

def canonical_value(value,unit,role):
    require(type(value) in (int,float) and math.isfinite(value),'Finite numeric control value required')
    factors={'rad':1,'deg':math.pi/180} if role=='angle' else {'m':1,'cm':.01,'mm':.001}
    require(unit in factors,'Unit does not match control: '+role)
    result=value*factors[unit];require(math.isfinite(result),'Control conversion overflow');return result

def preview_changes(capabilities,proposal):
    from jsonschema import Draft202012Validator
    require(capabilities.get('capability_version')=='1' and capabilities.get('read_only') is True,'Unsupported capability packet')
    require(capabilities.get('capability_digest')==digest({k:v for k,v in capabilities.items() if k!='capability_digest'}),'Capability digest mismatch')
    errors=[e.message for e in Draft202012Validator(json.loads(SCHEMA.read_text(encoding='utf-8'))).iter_errors(proposal)]
    require(not errors,'Parameter proposal schema: '+'; '.join(errors))
    require(proposal['plan_ref']==capabilities['plan_ref'] and proposal['frame_id']==capabilities['coordinate_frame']['frame_id'],'Proposal version/frame mismatch')
    rows=unique(capabilities['elements'],'element_id');controls={(e['element_id'],p['parameter']):p for e in rows.values() for p in e['parameters']}
    guards=[(p['element_id'],p['parameter']) for p in proposal['protected_controls']]
    require(len(guards)==len(set(guards)) and all(g in controls for g in guards),'Duplicate or unknown protected control')
    changes=[];seen=set();blocked=[];states={eid:{p['parameter']:p['value'] for p in row['parameters']} for eid,row in rows.items()}
    for change in proposal['changes']:
        key=(change['element_id'],change['parameter']);require(key not in seen,'Duplicate proposed control');seen.add(key)
        role=change['parameter'];require(role in {r for rs in ROLES.values() for r in rs},'Unsupported control role')
        old=canonical_value(change['from'],change['unit'],role);target=canonical_value(change['to'],change['unit'],role);control=controls.get(key)
        if control is None or control['support']!='preview_supported':blocked.append(dict(element_id=key[0],parameter=role,reason='Unbuilt, out-of-scope or unsupported control'))
        else:
            require(abs(old-control['value'])<=1e-8,'Stale expected control baseline')
            if key in guards and abs(target-old)>1e-8:blocked.append(dict(element_id=key[0],parameter=role,reason='Protected control would change'))
            if (role in ('length','width','height','thickness') and target<=0) or (role in ('offset','sill') and target<0):
                blocked.append(dict(element_id=key[0],parameter=role,reason='Control outside supported positive/nonnegative range'))
            states[key[0]][role]=target
        changes.append(dict(element_id=key[0],parameter=role,from_value=old,to_value=target,unit='rad' if role=='angle' else 'm',changed=abs(target-old)>1e-8))
    changed_keys={(c['element_id'],c['parameter']) for c in changes if c['changed']}
    affected={k[0] for k in changed_keys}
    affected.update(e['target_element_id'] for e in capabilities['driver_dependencies'] if (e['source_element_id'],e['parameter']) in changed_keys)
    for edge in capabilities['boolean_dependencies']:
        if edge['host_id'] in affected or edge['cutter_id'] in affected:affected.update((edge['host_id'],edge['cutter_id']))
    for edge in capabilities['boolean_dependencies']:
        if not affected.intersection((edge['cutter_id'],edge['host_id'])):continue
        if edge['cutter_id'] not in states or edge['host_id'] not in states:
            blocked.append(dict(element_id=edge['cutter_id'],reason='Opening dependency outside inspected scope'));continue
        p,h=states[edge['cutter_id']],states[edge['host_id']]
        if any(type(v) not in (int,float) for v in [*p.values(),*h.values()]):
            blocked.append(dict(element_id=edge['cutter_id'],reason='Opening dependency has unsupported control values'));continue
        if p['offset']+p['width']>h['length']+1e-8 or p['sill']+p['height']>h['height']+1e-8:
            blocked.append(dict(element_id=edge['cutter_id'],reason='Opening would exceed host wall'))
        full_width=p['width']>=h['length']-1e-8
        edge_height=p['sill']<=1e-8 or p['sill']+p['height']>=h['height']-1e-8
        full_height=p['height']>=h['height']-1e-8
        edge_width=p['offset']<=1e-8 or p['offset']+p['width']>=h['length']-1e-8
        if (full_width and edge_height) or (full_height and edge_width):blocked.append(dict(element_id=edge['cutter_id'],reason='Opening touches outer envelope; analytic prediction unsupported'))
    for eid in affected:
        if eid not in rows or rows[eid]['profile_status']!='recognized':blocked.append(dict(element_id=eid,reason='Dependent control outside inspected/supported scope'))
    predicted=[];source_impacts=[]
    if not blocked:
        for eid in sorted(affected):
            element=dict(element_id=eid,type=rows[eid]['type'],host_id=rows[eid]['host_id'])
            predicted.append(dict(element_id=eid,before=rows[eid]['bounds'],predicted_after=bounds_for(element,states),method='analytic_outer_envelope_not_evaluated_mesh'))
    for c in changes:
        control=controls.get((c['element_id'],c['parameter']));mid=(control or {}).get('source',{}).get('measure_ref')
        if c['changed'] and mid:
            consumers=next(x['controls'] for x in capabilities['shared_measure_consumers'] if x['measure_id']==mid)
            source_impacts.append(dict(measure_id=mid,consumers=consumers,decision='Choose shared C1 change or a separately versioned element-specific value before any future apply'))
    protected=[dict(element_id=eid,parameter=role,baseline=controls[(eid,role)]['value'],proposed=states[eid][role],unit=controls[(eid,role)]['unit']) for eid,role in guards]
    result=dict(preview_version='1',read_only=True,applied=False,apply_available=False,proposal_id=proposal['proposal_id'],
        capability_digest=capabilities['capability_digest'],context_digest=capabilities['context_digest'],plan_ref=capabilities['plan_ref'],
        coordinate_frame=capabilities['coordinate_frame'],assessment='blocked' if blocked else ('review_required' if changed_keys else 'no_change'),
        changes=changes,protected_controls=protected,blocked=blocked,recheck_elements=sorted(affected),predicted=predicted,source_impacts=source_impacts,
        required_followup=['Resolve C1 shared-source intent and issue a new source/model version before an authorized edit.',
                           'Recheck wall joints, floor/wall contact, opening geometry, protected dimensions and clearance after an actual edit.'],
        limits=capabilities['limits'])
    result['preview_digest']=digest(result);return copy.deepcopy(result)

def summary(packet):
    def cell(value):return str(value).replace('|','\\|').replace('\n',' ')
    if 'capability_version' in packet:
        lines=['# 参数能力清单（只读）','','未应用修改。支持项仅表示已识别结构可作数值预览，本轮未扰动参数。',
               '',f'构件：{len(packet["elements"])}；结构参数：{sum(len(e["parameters"]) for e in packet["elements"])}。','',
               '|构件ID|参数|当前值|单位|预览支持|','|---|---|---|---|---|']
        for e in packet['elements']:
            for p in e['parameters']:lines.append('|'+ '|'.join(map(cell,[e['element_id'],p['label'],p['value'],p['unit'],p['support']]))+'|')
        for e in packet['elements']:
            if e['issues']:lines+=['',cell(e['element_id'])+'：'+cell('; '.join(e['issues']))]
    else:
        lines=['# 参数变更预览（未应用）','',f'提案：{packet["proposal_id"]}；判断：{packet["assessment"]}。此报告不提供执行修改入口。','',
               '|构件ID|参数|原值|目标绝对值|单位|','|---|---|---|---|---|']
        for c in packet['changes']:lines.append('|'+ '|'.join(map(cell,[c['element_id'],c['parameter'],c['from_value'],c['to_value'],c['unit']]))+'|')
        lines+=['','需复核构件：'+cell(', '.join(packet['recheck_elements'])), '',
                '|保护构件/参数|原值|提案值|单位|','|---|---|---|---|']
        for g in packet['protected_controls']:lines.append('|'+ '|'.join(map(cell,[g['element_id']+'/'+g['parameter'],g['baseline'],g['proposed'],g['unit']]))+'|')
        for b in packet['blocked']:lines+=['','阻止：'+cell(b['element_id'])+'；'+cell(b['reason'])]
        for s in packet['source_impacts']:
            lines+=['','共享尺寸 '+cell(s['measure_id'])+' 的使用方：'+cell(', '.join(c['element_id']+'/'+c['parameter'] for c in s['consumers']))+'。需先决定共享修改或单构件新依据；本次没有传播修改。']
        lines+=['','预测仅为数值外包络，没有修改或求值变更后的网格。完整依据及未验项见下方数据。']
    text=json.dumps(packet,ensure_ascii=False,sort_keys=True,indent=2);fence='`'*max(3,max((len(s) for s in re.findall(r'`+',text)),default=0)+1)
    return '\n'.join([*lines,'',fence+'json',text,fence,''])+'\n'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path);parser.add_argument('--task',type=Path,action='append',required=True)
    parser.add_argument('--context',type=Path,required=True);parser.add_argument('--package-root',type=Path,required=True)
    parser.add_argument('--blender',type=Path,required=True);parser.add_argument('--capabilities',type=Path);parser.add_argument('--proposal',type=Path)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--summary',type=Path)
    args=parser.parse_args()
    try:
        require((args.capabilities is None)==(args.proposal is None),'Preview requires both --capabilities and --proposal')
        outputs=[args.output,*([args.summary] if args.summary else [])]
        require(len({p.resolve() for p in outputs})==len(outputs) and all(not p.exists() and p.parent.is_dir() for p in outputs),'Outputs must be distinct new files with existing parents')
        paths=[args.plan,*args.task,args.context,*([args.capabilities,args.proposal] if args.proposal else [])]
        raw=[p.read_bytes() for p in paths];data=[json.loads(b.decode('utf-8-sig')) for b in raw]
        context=data[1+len(args.task)];catalog=inspect_capabilities(data[0],data[1:1+len(args.task)],context,package_root=args.package_root,blender=args.blender)
        packet=catalog
        if args.proposal:
            require(data[-2]==catalog,'Capabilities changed or stale; inspect the current base again')
            packet=preview_changes(catalog,data[-1])
        require(all(p.read_bytes()==b for p,b in zip(paths,raw)),'Parameter inputs changed during read')
        output_bytes=encoded(packet)
        text=summary(packet) if args.summary else None
        with args.output.open('xb') as stream:stream.write(output_bytes)
        require(args.output.read_bytes()==output_bytes,'Parameter output read-back mismatch')
        if args.summary:
            with args.summary.open('x',encoding='utf-8',newline='\n') as stream:stream.write(text)
            require(args.summary.read_text(encoding='utf-8')==text,'Parameter summary read-back mismatch')
    except Exception as exc:
        print(json.dumps(dict(ok=False,error=str(exc)),ensure_ascii=False));return 1
    print(json.dumps(dict(ok=True,output=str(args.output),read_only=True,applied=False,assessment=packet.get('assessment','inventory_only')),ensure_ascii=False));return 0

if __name__=='__main__':raise SystemExit(main())

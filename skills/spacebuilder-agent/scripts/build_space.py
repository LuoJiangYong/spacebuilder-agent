"""Build a parameterized draft in a separate Blender process from C1 and role bindings."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile


def compile_build(plan, config):
    from validate_contracts import validate
    errors=validate(plan)
    if errors: raise ValueError('\n'.join(errors))
    from jsonschema import Draft202012Validator
    schema=json.loads((Path(__file__).resolve().parents[1]/'assets/schemas/build-config.schema.json').read_text(encoding='utf-8'))
    Draft202012Validator(schema).validate(config)
    if config['plan_ref'] != {k:plan[k] for k in ('project_id','scene_id','scene_revision')}:
        raise ValueError('build config plan version mismatch')
    route=config.get('geometry_route','geometry_nodes')
    language=config.get('ui_language','zh-CN')
    if route=='driver_mesh' and not config.get('route_reason','').strip():
        raise ValueError('driver_mesh route requires an explicit reason')
    f=plan['coordinate_frame']
    if f['unit']!='m' or f['up']!='Z' or f['forward']!='-Y' or f['scale_status']=='unknown':
        raise ValueError('builder requires meter, Z-up, -Y-forward and explicit scale')
    if plan['unresolved']:
        raise ValueError('resolve or isolate a planning snapshot without unresolved dependencies before building')
    measures={m['measure_id']:m for m in plan['measures']}
    elements={e['element_id']:e for e in plan['elements']}
    built={}; warnings=[]
    def dimension(mid, length=True):
        m=measures.get(mid)
        if not m or m['value'] is None or m['unit'] not in ('m','cm','mm'):
            raise ValueError('missing or unknown metric measure: '+mid)
        v=m['value']*{'m':1,'cm':.01,'mm':.001}[m['unit']]
        if not math.isfinite(v) or (length and (v<=0 or m['quantity']!='length')):
            raise ValueError('invalid dimension: '+mid)
        if m['basis'] in ('assumed','inferred'):
            warnings.append('draft dimension: '+mid+' / '+m['basis'])
        return v
    for b in config['bindings']:
        eid=b['element_id']
        if eid in built: raise ValueError('duplicate binding: '+eid)
        e=elements.get(eid)
        if e is None: raise ValueError('missing C1 element: '+eid)
        if not set(b['dimensions'].values()) <= set(e['measure_refs']):
            raise ValueError('all bound dimensions must belong to element measure_refs: '+eid)
        kind=b['type']; dims={k:dimension(v,k not in ('offset','sill')) for k,v in b['dimensions'].items()}
        required={'wall':{'length','thickness','height'},'slab':{'length','width','thickness'},'opening':{'width','height','offset','sill'}}[kind]
        if set(dims)!=required: raise ValueError('wrong dimension roles: '+eid)
        item=dict(element_id=eid,type=kind,params=dims,source_binding=b,
                  display_name=b.get('display_name'),space_label=b.get('space_label', '空间' if language=='zh-CN' else 'Space'))
        if kind!='opening':
            g=e['geometry']
            if not g or g['type']!='axis': raise ValueError('wall/slab needs C1 axis geometry: '+eid)
            d=g['direction']
            if abs(d[2])>1e-8 or abs(sum(x*x for x in d)-1)>1e-6: raise ValueError('axis must be horizontal unit direction')
            item['origin']=g['origin']; item['angle']=math.atan2(d[1],d[0])
        else:
            item['host_id']=b.get('host_id')
            if e['geometry'] is not None: raise ValueError('opening placement derives from host; geometry must be null')
        built[eid]=item
    for e in built.values():
        if e['type']=='opening':
            host=built.get(e['host_id']); p=e['params']
            if not host or host['type']!='wall': raise ValueError('opening requires bound wall host')
            h=host['params']
            if p['offset']<0 or p['sill']<0 or p['offset']+p['width']>h['length'] or p['sill']+p['height']>h['height']:
                raise ValueError('opening outside wall: '+e['element_id'])
    if not built: raise ValueError('no buildable elements')
    return dict(plan_ref=config['plan_ref'],elements=list(built.values()),warnings=warnings,
                geometry_route=route,route_reason=config.get('route_reason','规则构件优先几何节点'),ui_language=language,
                scale_status=f['scale_status'],unbuilt_elements=sorted(set(elements)-set(built)))


def worker(manifest_path, output, base=None, selected=None):
    import bpy
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from blender_editability import label, parameter_ui, component_collection, geometry_controls, make_surface, embed_panel
    manifest=json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    route=manifest['geometry_route']; language=manifest['ui_language']
    if base: bpy.ops.wm.open_mainfile(filepath=str(Path(base).resolve()))
    else: bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.unit_settings.system='METRIC'; scene.unit_settings.scale_length=1
    key='spacebuilder_id'
    existing={}
    for o in scene.objects:
        if key in o:
            if o[key] in existing: raise ValueError('duplicate scene identity')
            existing[o[key]]=o
    requested={x['element_id']:x for x in manifest['elements']}
    chosen=set(selected or requested)
    if not chosen <= set(requested): raise ValueError('unknown update identity')
    if base:
        prior=json.loads(scene.get('spacebuilder_manifest','{}'))
        if not prior or any(prior['plan_ref'][k]!=manifest['plan_ref'][k] for k in ('project_id','scene_id')):
            raise ValueError('base scene belongs to another project/scene')
        if prior['plan_ref']['scene_revision']==manifest['plan_ref']['scene_revision']:
            raise ValueError('update requires new scene_revision')
        if prior.get('geometry_route','driver_mesh')!=route:
            raise ValueError('geometry route change requires a fresh copy, not an implicit migration')
        if prior.get('ui_language',language)!=language:
            raise ValueError('language migration requires a separate copy')
        previous={x['element_id']:x for x in prior['elements']}
        if set(previous)!=set(requested): raise ValueError('topology changes require a fresh build')
        for eid in requested:
            old=dict(previous[eid]); old.setdefault('display_name',None); old.setdefault('space_label',requested[eid]['space_label'])
            if eid not in chosen and requested[eid]!=old: raise ValueError('changed element omitted from update: '+eid)
            if requested[eid]['type']!=previous[eid]['type'] or requested[eid].get('host_id')!=previous[eid].get('host_id'):
                raise ValueError('type/host changes require a fresh build')
        # Host edits affect the opening cutters and must be included explicitly.
        for e in requested.values():
            if e.get('host_id') in chosen and e['element_id'] not in chosen:
                raise ValueError('include dependent opening in update: '+e['element_id'])
    elif selected:
        raise ValueError('update identities require base scene')
    def signature(o):
        props={k:o[k] for k in o.keys() if k.startswith('sb_')}
        drivers=[]
        if o.animation_data:
            for fc in o.animation_data.drivers:
                drivers.append((fc.data_path,fc.array_index,fc.driver.expression,[(v.name,[(t.data_path,t.id.name if t.id else None) for t in v.targets]) for v in fc.driver.variables]))
        node_state=[]
        for m in o.modifiers:
            if m.type=='NODES' and m.node_group:
                node_state.append(dict(name=m.node_group.name,props={k:(v.to_list() if hasattr(v,'to_list') else int(v) if isinstance(v,bool) else v) for k,v in m.items() if k.startswith('Socket_')},
                    nodes=[(n.name,n.bl_idname,[(s.identifier,repr(s.default_value[:]) if hasattr(getattr(s,'default_value',None),'__len__') and not isinstance(s.default_value,str) else repr(getattr(s,'default_value',None))) for s in n.inputs]) for n in m.node_group.nodes],
                    links=[(l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier) for l in m.node_group.links]))
        data=dict(vertices=[list(v.co) for v in o.data.vertices],faces=[list(p.vertices) for p in o.data.polygons],
                  props=props,parent=o.parent.name if o.parent else None,drivers=drivers,
                  transforms=[[round(float(x),6) for x in v] for v in (o.location,o.rotation_euler,o.scale)],
                  modifiers=[(m.name,m.type,getattr(m,'operation',None),getattr(m,'object',None).name if getattr(m,'object',None) else None) for m in o.modifiers])
        if route=='geometry_nodes': data['geometry_nodes']=node_state
        return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
    if base:
        for eid in chosen:
            if eid not in existing: raise ValueError('missing managed object: '+eid)
            if signature(existing[eid])!=existing[eid].get('spacebuilder_signature'):
                raise ValueError('manual geometry/parameter/driver edit conflicts with update: '+eid)
    def driven(o,path,index,expression,variables):
        fc=o.driver_add(path,index); fc.driver.type='SCRIPTED'; fc.driver.expression=expression
        for name,owner,prop in variables:
            v=fc.driver.variables.new(); v.name=name; v.targets[0].id=owner; v.targets[0].data_path='["sb_'+prop+'"]'
    def cube(e):
        o=existing.get(e['element_id'])
        if o: return o
        bpy.ops.mesh.primitive_cube_add(size=1)
        o=bpy.context.object; o.name=label(e['type'],language)+' · '+e['space_label']+' · '+(e['display_name'] or str(list(requested).index(e['element_id'])+1).zfill(3)); o[key]=e['element_id']
        for c in list(o.users_collection): c.objects.unlink(o)
        collection=component_collection(e['type'],e['space_label'],language)
        collection.objects.link(o); existing[e['element_id']]=o
        return o
    for e in manifest['elements']:
        if e['element_id'] not in chosen: continue
        o=cube(e)
        for k,v in e['params'].items(): o['sb_'+k]=float(v)
        if e['type']!='opening':
            for k,v in zip(('x','y','z'),e['origin']): o['sb_'+k]=v
            o['sb_angle']=e['angle']
        o['spacebuilder_binding']=json.dumps(e['source_binding'],sort_keys=True)
        o['spacebuilder_geometry_route']=route
        parameter_ui(o,language)
    if not base:
        for e in manifest['elements']:
            o=existing[e['element_id']]; kind=e['type']
            size_path='scale'
            if route=='geometry_nodes':
                mod,sockets=geometry_controls(o,language)
                size_path=mod.path_from_id()+'["'+sockets['size']+'"]'
            def drive(path,index,expr,*names): driven(o,size_path if path=='scale' else path,index,expr,[(n,o,n) for n in names])
            if kind in ('wall','slab'):
                depth='thickness' if kind=='wall' else 'width'
                height='height' if kind=='wall' else 'thickness'
                drive('scale',0,'length','length'); drive('scale',1,depth,depth); drive('scale',2,height,height)
                drive('rotation_euler',2,'angle','angle')
                # Walls begin at centerline origin; slab begins at lower-left top corner.
                if kind=='wall':
                    drive('location',0,'x+cos(angle)*length/2','x','angle','length')
                    drive('location',1,'y+sin(angle)*length/2','y','angle','length')
                    drive('location',2,'z+height/2','z','height')
                else:
                    drive('location',0,'x+cos(angle)*length/2-sin(angle)*width/2','x','angle','length','width')
                    drive('location',1,'y+sin(angle)*length/2+cos(angle)*width/2','y','angle','length','width')
                    drive('location',2,'z-thickness/2','z','thickness')
            else:
                host=existing[e['host_id']]
                def odrive(path,index,expr,local,remote):
                    driven(o,size_path if path=='scale' else path,index,expr,[(n,o,n) for n in local]+[(n,host,n) for n in remote])
                odrive('scale',0,'width',['width'],[])
                odrive('scale',1,'thickness+0.02',[],['thickness'])
                odrive('scale',2,'height',['height'],[])
                odrive('rotation_euler',2,'angle',[],['angle'])
                odrive('location',0,'x+cos(angle)*(offset+width/2)',['offset','width'],['x','angle'])
                odrive('location',1,'y+sin(angle)*(offset+width/2)',['offset','width'],['y','angle'])
                odrive('location',2,'z+sill+height/2',['sill','height'],['z'])
                o.display_type='WIRE'; o.hide_render=True; o.hide_set(True)
                mod=host.modifiers.new(label('opening',language)+' · '+o.name,'BOOLEAN'); mod.operation='DIFFERENCE'; mod.solver='EXACT'; mod.object=o
        for e in manifest['elements']:
            if e['type']!='opening':
                o=existing[e['element_id']]
                o.data.materials.append(make_surface(o.name+' · '+label('material',language),language, (.55,.48,.36,1) if e['type']=='slab' else (.77,.75,.70,1)))
    embed_panel(language)
    for eid in chosen: existing[eid].update_tag()
    scene.frame_set(scene.frame_current)
    bpy.context.view_layer.update()
    for eid in chosen: existing[eid]['spacebuilder_signature']=signature(existing[eid])
    scene['spacebuilder_manifest']=json.dumps(manifest,ensure_ascii=False)
    scene['spacebuilder_status']='draft_not_installation_verified'
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(output).resolve()),check_existing=False)
    # Read back saved file before emitting evidence.
    bpy.ops.wm.open_mainfile(filepath=str(Path(output).resolve()))
    dg=bpy.context.evaluated_depsgraph_get(); objects=[]
    for o in bpy.context.scene.objects:
        if key in o:
            evaluated=o.evaluated_get(dg)
            mesh=evaluated.to_mesh()
            pts=[evaluated.matrix_world @ v.co for v in mesh.vertices]
            objects.append(dict(element_id=o[key],vertices=len(mesh.vertices),bounds_min=[min(p[i] for p in pts) for i in range(3)],bounds_max=[max(p[i] for p in pts) for i in range(3)],drivers=len(o.animation_data.drivers) if o.animation_data else 0))
            evaluated.to_mesh_clear()
    Path(str(output)+'.report.json').write_text(json.dumps(dict(saved_and_reopened=True,objects=objects,manifest=manifest),ensure_ascii=False,indent=2),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path); parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--blender',type=Path,required=True); parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--base',type=Path); parser.add_argument('--update',action='append')
    args=parser.parse_args()
    try:
        if args.output.suffix.lower()!='.blend': raise ValueError('output must be .blend')
        if args.output.exists() or Path(str(args.output)+'.report.json').exists(): raise ValueError('output already exists')
        if not args.output.parent.is_dir(): raise ValueError('output directory missing')
        if args.base and args.output.resolve()==args.base.resolve(): raise ValueError('cannot overwrite base')
        if args.base and not args.update: raise ValueError('base update requires explicit --update IDs')
        manifest=compile_build(json.loads(args.plan.read_text(encoding='utf-8-sig')),json.loads(args.config.read_text(encoding='utf-8-sig')))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'manifest.json'; path.write_text(json.dumps(manifest),encoding='utf-8')
            command=[str(args.blender),'--background','--factory-startup','--python-exit-code','1','--python',str(Path(__file__).resolve()),'--','--worker',str(path),str(args.output.resolve()),str(args.base.resolve()) if args.base else '',json.dumps(args.update)]
            result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
            if result.returncode: raise ValueError(result.stdout+'\n'+result.stderr)
        print(json.dumps({'ok':True,'output':str(args.output),'report':str(args.output)+'.report.json'}))
    except Exception as exc:
        print(json.dumps({'ok':False,'error':str(exc)},ensure_ascii=False)); return 1
    return 0


if __name__=='__main__':
    if '--worker' in sys.argv:
        rest=sys.argv[sys.argv.index('--worker')+1:]; worker(rest[0],rest[1],rest[2] or None,json.loads(rest[3]))
    else: sys.exit(main())

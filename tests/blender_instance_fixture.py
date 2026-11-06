"""Build a bounded test fixture on an existing F1-B native base; no production assets."""
import bpy
import copy
import hashlib
import json
from pathlib import Path
import sys
from mathutils import Matrix

root=Path(sys.argv[sys.argv.index('--')+1]).resolve()
load=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
save=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
plan=load(root/'plan.json');template=load(root/'task-template.json')
pref={k:plan[k] for k in ('scene_id','scene_revision')}
floor=next(o for o in bpy.context.scene.objects if o.get('spacebuilder_id')=='floor')
wall=next(o for o in bpy.context.scene.objects if o.get('spacebuilder_id')=='north-wall')
frame=dict(plan['coordinate_frame'],frame_id='asset-local')
identity=[list(r) for r in Matrix.Identity(4)]
material=bpy.data.materials.new('合成 · 共用暖灰');material.use_nodes=True
next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED').inputs['Base Color'].default_value=(.42,.3,.22,1)
material.diffuse_color=(.42,.3,.22,1)
instances=[];documents={};config_bindings=[]
parent=bpy.data.objects.new('合成 · 非均匀父层',None);bpy.context.collection.objects.link(parent);parent.location=(.4,.3,0);parent.rotation_euler.z=.2;parent.scale=(1.2,.8,1)

def box(asset,label,position,size, iid, parent_obj=None):
    obj=bpy.data.objects.new(label+' · 实例',None);bpy.context.collection.objects.link(obj)
    obj['instance_id']=iid;obj['asset_id']=asset;obj['asset_revision']='a1';obj['instance_revision']='i1'
    if parent_obj:obj.parent=parent_obj
    obj.location=position
    fit=bpy.data.objects.new(label+' · Fit',None);bpy.context.collection.objects.link(fit);fit.parent=obj
    mesh=bpy.data.meshes.new(label);mesh.from_pydata([(0,0,0)],[],[])
    geometry=bpy.data.objects.new(label+' · 几何节点',mesh);bpy.context.collection.objects.link(geometry);geometry.parent=fit
    tree=bpy.data.node_groups.new(label+' · 尺寸节点','GeometryNodeTree');tree.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    cube=tree.nodes.new('GeometryNodeMeshCube');cube.inputs['Size'].default_value=size
    transform=tree.nodes.new('GeometryNodeTransform');transform.inputs['Translation'].default_value=(0,0,size[2]/2)
    set_material=tree.nodes.new('GeometryNodeSetMaterial');set_material.inputs['Material'].default_value=material
    output=tree.nodes.new('NodeGroupOutput');tree.links.new(cube.outputs['Mesh'],transform.inputs['Geometry']);tree.links.new(transform.outputs['Geometry'],set_material.inputs['Geometry']);tree.links.new(set_material.outputs['Geometry'],output.inputs['Geometry'])
    modifier=geometry.modifiers.new('合成尺寸 · GN','NODES');modifier.node_group=tree
    bpy.context.view_layer.update()
    instance=dict(instance_id=iid,instance_revision='i1',asset_ref=dict(asset_id=asset,asset_revision='a1'),room_ref='room-a',plan_ref=pref,
        fit=dict(from_frame='asset-local',to_frame='instance-fit',matrix=identity),placement=dict(from_frame='instance-fit',to_frame=plan['coordinate_frame']['frame_id'],matrix=[list(r) for r in obj.matrix_world]))
    documents.setdefault(asset,[]).append(instance)
    config_bindings.append(dict(instance_id=iid,asset_id=asset,asset_revision='a1',instance_revision='i1',object_name=obj.name,mesh_name=geometry.name,room_ref='room-a',label=label,support=None,editable=True))
    return obj,geometry

table,table_mesh=box('test-table','合成支撑台',(2.7,1,.3),(1.1,.7,.6),'table-01')
chair_a,_=box('test-seat','重复方凳A',(.8,.5,.3),(.35,.35,.45),'seat-01')
chair_b,_=box('test-seat','重复方凳B',(.6,.9,.3),(.35,.35,.45),'seat-02',parent)
prop,prop_mesh=box('test-prop','台面附属物',(0,0,.6),(.15,.15,.18),'prop-01',table)
picture,_=box('test-panel','墙面试件',(3.4,1.9,1.4),(.5,.06,.35),'panel-01')
surfaces=[dict(surface_id='floor',object_name=floor.name,label='同源楼板完成面',kind='floor',normal=[0,0,1],basis='design'),
          dict(surface_id='table',object_name=table_mesh.name,label='合成支撑台面',kind='table',normal=[0,0,1],basis='design'),
          dict(surface_id='wall',object_name=wall.name,label='同源北墙内面',kind='wall',normal=[0,-1,0],basis='design')]
for binding in config_bindings:
    binding['support']='table' if binding['instance_id']=='prop-01' else 'floor' if binding['instance_id'] in ('table-01','seat-01','seat-02') else None
model=root/'fixture.blend';bpy.ops.wm.save_as_mainfile(filepath=str(model),check_existing=False)
h=hashlib.sha256(model.read_bytes()).hexdigest();records=[]
for asset,items in documents.items():
    task=copy.deepcopy(template);task.update(asset_id=asset,task_id=asset+'-task',label='合成测试 '+asset,project_id=plan['project_id'],plan_ref=pref)
    task['asset_anchors']=[];task['installation']=[];task['protected_dimensions']=[];task['target_dimensions']={}
    task['acceptance']=[dict(check_id='file_read',description='实际文件另由原生回读验证',method='file_read',required=True)]
    for name in ('width','depth','height'):
        task['target_dimensions'][name]=dict(measure_id=asset+'-'+name,value=None,quantity='length',unit='m',basis='unknown',confirmation='unconfirmed',source_refs=[],reason='测试规格未知保持；测试网格尺寸不是现场量测')
    task['exclusions']=['仅为编辑闭环合成试验，不是新家具产品'];task['production']['status']='received'
    c3=dict(contract_version='0.1',project_id=plan['project_id'],receipt_id=asset+'-receipt',task_ref={k:task[k] for k in ('task_id','task_revision','design_revision')},asset_id=asset,asset_revision='a1',source_files=[dict(file_ref='fixture.blend',sha256=h,format='blend')],source_frame=frame,normalized_frame=frame,
      normalization=dict(from_frame='asset-local',to_frame='asset-local',matrix=identity,applied_by='pipeline',already_applied=True,target_origin=[0,0,0],evidence_ref='synthetic-fixture'),instances=items,
      checks=[dict(check_id='file_read',status='not_checked',reason='由真实原生回读另验，不预填通过',plan_ref=pref,asset_revision='a1')],user_review=dict(status='pending'),outputs=[],issues=[],lifecycle='received')
    save(root/(asset+'-task.json'),task);save(root/(asset+'-assembly.json'),c3);records.append(dict(task=asset+'-task.json',assembly=asset+'-assembly.json'))
config=dict(instance_project_version='1',task_id='fixture-edit',label='合成房间 · 实例调整往返',plan='plan.json',model='fixture.blend',model_sha256=h,records=records,instances=config_bindings,surfaces=surfaces,
            display_objects=[o.name for o in bpy.context.scene.objects if o.get('spacebuilder_id') in ('south-wall','east-wall','north-wall','west-wall','floor') and o.type=='MESH'],material_groups={'方凳组':['seat-01','seat-02']})
save(root/'edit-project.json',config)
save(root/'project.json',dict(workbench_version='1',label=config['label'],default_task='fixture-edit',tasks=[dict(workbench_task_id='fixture-edit',label=config['label'],plan='plan.json',space_ids=['room-a'],assets=records)]))
print('INSTANCE_FIXTURE_CREATED')

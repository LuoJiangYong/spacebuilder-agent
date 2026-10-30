"""Independent evaluated-geometry/persistence probe for the bounded synthetic room."""
import hashlib
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector

mode,source,target=sys.argv[sys.argv.index('--')+1:]
target=Path(target)
bpy.ops.wm.open_mainfile(filepath=source)
scene=bpy.context.scene
objects={o['spacebuilder_id']:o for o in scene.objects if 'spacebuilder_id' in o}
assert set(objects)=={'south-wall','east-wall','north-wall','west-wall','floor','door','window'}
manifest=json.loads(scene['spacebuilder_manifest'])
assert manifest['build_manifest_version']=='1' and manifest['unbuilt_elements']==['ceiling']
assert manifest['coordinate_frame']['frame_id']=='scene'

def refresh():
    for obj in objects.values(): obj.update_tag()
    scene.frame_set(scene.frame_current+1)
    bpy.context.view_layer.update()

def bounds(obj):
    ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()); mesh=ev.to_mesh()
    points=[ev.matrix_world @ v.co for v in mesh.vertices]
    assert points
    result=[min(p[i] for p in points) for i in range(3)]+[max(p[i] for p in points) for i in range(3)]
    ev.to_mesh_clear()
    return result

def expected(eid):
    obj=objects[eid]
    def p(key): return obj['sb_'+key]
    if eid in ('door','window'):
        host=objects['south-wall' if eid=='door' else 'east-wall']
        angle=host['sb_angle']; x,y,z=[host['sb_'+k] for k in ('x','y','z')]
        lo,hi=p('offset'),p('offset')+p('width')
        v0,v1=-(host['sb_thickness']+.02)/2,(host['sb_thickness']+.02)/2
        z0,z1=z+p('sill'),z+p('sill')+p('height')
    else:
        angle=p('angle'); x,y,z=[p(k) for k in ('x','y','z')]
        lo,hi=0,p('length')
        if eid=='floor': v0,v1=0,p('width'); z0,z1=z-p('thickness'),z
        else: v0,v1=-p('thickness')/2,p('thickness')/2; z0,z1=z,z+p('height')
    c,s=math.cos(angle),math.sin(angle)
    points=[(x+c*u-s*v,y+s*u+c*v,h) for u in (lo,hi) for v in (v0,v1) for h in (z0,z1)]
    return [min(p[i] for p in points) for i in range(3)]+[max(p[i] for p in points) for i in range(3)]

def close(actual,wanted):
    delta=max(abs(a-b) for a,b in zip(actual,wanted)); assert delta<3e-5,(actual,wanted,delta)
    return delta

def check_bounds(): return max(close(bounds(obj),expected(eid)) for eid,obj in objects.items())

def ray(eid,origin,direction):
    ev=objects[eid].evaluated_get(bpy.context.evaluated_depsgraph_get()); inverse=ev.matrix_world.inverted()
    hit,point,_,_=ev.ray_cast(inverse @ Vector(origin),inverse.to_3x3() @ Vector(direction))
    return hit,(ev.matrix_world @ point) if hit else None

def geometry():
    drift=check_bounds()
    close(bounds(objects['floor']),[-.2,-.2,.15,4.2,2.2,.3])
    hit,point=ray('floor',(2,1,1),(0,0,-1)); assert hit; close([point.z],[.3])
    hits={}
    for eid,direction,axis,value in [('west-wall',(-1,0,0),0,0),('east-wall',(1,0,0),0,4),
                                    ('south-wall',(0,-1,0),1,0),('north-wall',(0,1,0),1,2)]:
        hit,point=ray(eid,(2,1,2.9),direction); assert hit; close([point[axis]],[value]); hits[eid]=list(point)
    assert not ray('south-wall',(.95,-1,1.35),(0,1,0))[0], 'door is blocked'
    assert ray('south-wall',(.3,-1,1.35),(0,1,0))[0], 'door jamb missing'
    assert ray('south-wall',(.95,-1,2.7),(0,1,0))[0], 'door lintel missing'
    assert not ray('east-wall',(5,1,1.75),(-1,0,0))[0], 'window is blocked'
    assert ray('east-wall',(5,1,.8),(-1,0,0))[0], 'window sill missing'
    assert ray('east-wall',(5,1,2.7),(-1,0,0))[0], 'window lintel missing'
    for eid,x,y in [('south-wall',-.15,-.15),('south-wall',4.15,-.15),('north-wall',4.15,2.15),('north-wall',-.15,2.15)]:
        hit,point=ray(eid,(x,y,4),(0,0,-1)); assert hit,(eid,x,y,'outer corner cap missing')
        close([point.z],[3.1])
    return dict(max_bounds_error_m=drift,net_room_m=[4,2],floor_top_m=.3,floor_bottom_m=.15,
                wall_bottom_m=.3,wall_top_m=3.1,door_clear=True,window_clear=True,jamb_lintel_sill=True,outer_corner_caps=True,net_face_hits=hits)

def snapshots():
    return {name:hashlib.sha256(bpy.data.texts[name].as_string().encode('utf-8')).hexdigest()
            for name in ('Spacebuilder_Plan.json','Spacebuilder_BuildConfig.json')}

if mode in ('verify','reopen'):
    result=geometry(); result['snapshots']=snapshots()
    plan=json.loads(bpy.data.texts['Spacebuilder_Plan.json'].as_string())
    assert plan['scene_revision']==manifest['plan_ref']['scene_revision'] and plan['coordinate_frame']==manifest['coordinate_frame']
    assert scene['spacebuilder_status']=='draft_not_installation_verified'
    for eid,obj in objects.items():
        assert json.loads(obj['spacebuilder_space_refs'])==['room-a']
        assert any(m.type=='NODES' for m in obj.modifiers)
        assert all(fc.is_valid for fc in obj.animation_data.drivers)
    result['independent_process_readback']=True
    target.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
elif mode=='exercise':
    original=geometry(); frozen=snapshots(); baseline={k:bounds(o) for k,o in objects.items()}; frame=scene.frame_current
    edits=[]
    roles={'south-wall':['length','thickness','height','x','y','z','angle'],
           'floor':['length','width','thickness','x','y','z','angle'],
           'door':['width','height','offset','sill'],'window':['width','height','offset','sill']}
    for eid,keys in roles.items():
        obj=objects[eid]
        for key in keys:
            old=obj['sb_'+key]; delta=.04 if key=='angle' else .03
            obj['sb_'+key]=old+delta; refresh()
            observed=check_bounds()
            assert max(abs(a-b) for a,b in zip(bounds(obj),baseline[eid]))>.01,(eid,key,'no actual geometry change')
            edits.append(dict(element_id=eid,parameter=key,delta=delta,max_bounds_error_m=observed))
            obj['sb_'+key]=old; refresh()
            for identity,other in objects.items(): close(bounds(other),baseline[identity])
    material=objects['south-wall'].active_material; node=material.node_tree.nodes['SB_Surface']
    shader=[]
    for name,value in [('基础颜色',(.3,.4,.5,1)),('粗糙度',.25),('纹理比例',7.),('纹理强度',.2),('平涂强度',.3)]:
        socket=node.inputs[name]; old=tuple(socket.default_value) if name=='基础颜色' else socket.default_value
        socket.default_value=value
        assert node.node_tree.nodes['Group Input'].outputs[name].is_linked
        actual=tuple(socket.default_value) if name=='基础颜色' else socket.default_value
        close(actual,value) if name=='基础颜色' else close([actual],[value])
        shader.append(name); socket.default_value=old
    namespace={'__name__':'__main__'}; exec(bpy.data.texts['Spacebuilder_Controls.py'].as_string(),namespace)
    class Layout:
        def __init__(self): self.count=0
        def box(self): return self
        def row(self): return self
        def label(self,**kwargs): pass
        def operator(self,*args,**kwargs): pass
        def prop(self,obj,path,**kwargs): obj.path_resolve(path); self.count+=1
    panel_counts={}
    for eid in roles:
        bpy.context.view_layer.objects.active=objects[eid]
        panel=type('PanelProbe',(),{})(); panel.layout=Layout()
        namespace['SPACEBUILDER_PT_controls'].draw(panel,bpy.context)
        assert panel.layout.count>=7
        panel_counts[eid]=panel.layout.count
    scene.frame_set(frame); bpy.context.view_layer.update()
    geometry(); assert snapshots()==frozen
    copy=target.with_suffix('.blend'); assert not copy.exists()
    bpy.ops.wm.save_as_mainfile(filepath=str(copy),check_existing=False)
    target.write_text(json.dumps(dict(geometry=original,parameter_edits=edits,restored=True,
        shader_controls=shader,panel_resolved=panel_counts,gui_visual=False,snapshots=frozen,
        restored_file=copy.name,restored_sha256=hashlib.sha256(copy.read_bytes()).hexdigest()),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
elif mode=='legacy':
    manifest.pop('build_manifest_version'); manifest.pop('coordinate_frame')
    scene['spacebuilder_manifest']=json.dumps(manifest)
    assert not target.exists(); bpy.ops.wm.save_as_mainfile(filepath=str(target),check_existing=False)
elif mode=='render':
    scene.render.engine='CYCLES'; scene.cycles.samples=16; scene.cycles.device='CPU'
    scene.render.resolution_x=1000; scene.render.resolution_y=800; scene.render.resolution_percentage=100
    scene.world=scene.world or bpy.data.worlds.new('预览环境')
    scene.world.use_nodes=True
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.35,.35,.35,1)
    bpy.ops.object.light_add(type='AREA',location=(2,-3,9)); bpy.context.object.data.energy=1800; bpy.context.object.data.shape='DISK'; bpy.context.object.data.size=7
    bpy.ops.object.camera_add(location=(7,-8,13)); camera=bpy.context.object
    camera.rotation_euler=(Vector((2,1,1.1))-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.type='ORTHO'; camera.data.ortho_scale=7.5; scene.camera=camera
    scene.render.image_settings.file_format='PNG'; scene.render.filepath=str(target)
    bpy.ops.render.render(write_still=True)
else: raise ValueError(mode)
print('SPACE_BASE_PROBE_PASS',mode,target)

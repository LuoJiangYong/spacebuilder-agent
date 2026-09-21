"""Compare a mapped scene copy to its source; run in a separate Blender process."""
import bpy
import hashlib
import json
from pathlib import Path
import sys
from mathutils import Vector

source,candidate,mapping_file,report_file=sys.argv[sys.argv.index('--')+1:]
mapping=json.loads(Path(mapping_file).read_text(encoding='utf-8'))


def bounds(obj):
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    points=[evaluated.matrix_world @ Vector(p) for p in evaluated.bound_box]
    return [min(p[i] for p in points) for i in range(3)]+[max(p[i] for p in points) for i in range(3)]


def state():
    rows={}
    for obj in bpy.context.scene.objects:
        original=obj.get('spacebuilder_source_name',obj.name)
        vertices=[tuple(v.co) for v in obj.data.vertices] if obj.type=='MESH' else []
        rows[original]=dict(bounds=bounds(obj) if obj.type=='MESH' else [],matrix=[v for row in obj.matrix_world for v in row],
                           mesh=hashlib.sha256(repr(vertices).encode()).hexdigest(),asset_id=obj.get('asset_id'),
                           materials=[m.material.get('spacebuilder_source_name',m.material.name) if m.material else None for m in obj.material_slots])
    images={im.name:hashlib.sha256(im.packed_file.data).hexdigest() for im in bpy.data.images if im.packed_file}
    return rows,images


bpy.ops.wm.open_mainfile(filepath=source); before,images_before=state()
bpy.ops.wm.open_mainfile(filepath=candidate); after,images_after=state()
assert set(before)==set(after)
assert images_before==images_after, 'packed images changed'
max_drift=0
for key,old in before.items():
    new=after[key]
    assert old['mesh']==new['mesh'] and old['asset_id']==new['asset_id'], key
    for kind in ('bounds','matrix'):
        delta=max((abs(a-b) for a,b in zip(old[kind],new[kind])),default=0)
        max_drift=max(max_drift,delta); assert delta<.00003,(key,kind,delta)
for entry in mapping['elements']:
    if entry['material_route']=='preserve': assert before[entry['object_name']]['materials']==after[entry['object_name']]['materials']
objects={o.get('spacebuilder_source_name',o.name):o for o in bpy.context.scene.objects}
wall=next(objects[e['object_name']] for e in mapping['elements'] if e['category']=='墙体')
height_mod=wall.modifiers[0]
height_socket=next(s for s in height_mod.node_group.interface.items_tree if s.item_type=='SOCKET' and s.name=='高度')


def refresh():
    wall.update_tag(); bpy.context.scene.frame_set(bpy.context.scene.frame_current+1); bpy.context.view_layer.update()


original=bounds(wall); h=height_mod[height_socket.identifier]
height_mod[height_socket.identifier]=h+.1; refresh(); raised=bounds(wall)
assert abs((raised[5]-raised[2])-(original[5]-original[2])-.1)<1e-5
height_mod[height_socket.identifier]=h; refresh()
mod=wall.modifiers[-1]; slots={s.name:s.identifier for s in mod.node_group.interface.items_tree if s.item_type=='SOCKET' and s.in_out=='INPUT'}
mod[slots['比例']]=(1.1,1.,1.); refresh(); scaled=bounds(wall)
assert abs((scaled[3]-scaled[0])/(original[3]-original[0])-1.1)<1e-4
assert abs((scaled[3]+scaled[0])-(original[3]+original[0]))<1e-5
mod[slots['比例']]=(1.,1.,1.); mod[slots['局部偏移']]=(.2,0.,0.); refresh(); shifted=bounds(wall)
assert abs(shifted[0]-original[0]-.2)<1e-5
mod[slots['局部偏移']]=(0.,0.,0.); refresh()
surface=wall.active_material.node_tree.nodes['SB_Surface']
for name,value in [('粗糙度',.24),('纹理比例',8.),('纹理强度',.3),('平涂强度',.5)]:
    socket=surface.inputs[name]; old=socket.default_value; socket.default_value=value
    assert abs(socket.default_value-value)<1e-5
    assert surface.node_tree.nodes['Group Input'].outputs[name].is_linked
    socket.default_value=old

# Test session registration and the panel draw path without claiming a GUI screenshot test.
namespace={'__name__':'__main__'}; exec(bpy.data.texts['Spacebuilder_Controls.py'].as_string(),namespace)
assert hasattr(bpy.types,'SPACEBUILDER_PT_controls')
class Layout:
    count=0
    def box(self): return self
    def row(self): return self
    def label(self,**kwargs): pass
    def operator(self,*args,**kwargs): pass
    def prop(self,obj,path,**kwargs):
        obj.path_resolve(path); self.count+=1
panel=type('PanelProbe',(),{})(); panel.layout=Layout()
bpy.context.view_layer.objects.active=wall
namespace['SPACEBUILDER_PT_controls'].draw(panel,bpy.context)
assert panel.layout.count>=5
Path(report_file).write_text(json.dumps(dict(source_objects=len(before),max_geometry_drift_m=max_drift,packed_images_preserved=len(images_before),
    stable_ids_preserved=True,mesh_data_preserved=True,height_delta_m=.1,ratio_x=1.1,offset_x_m=.2,shader_controls_checked=True,
    panel_registered=True,panel_controls_resolved=panel.layout.count,gui_visual_check=False),ensure_ascii=False,indent=2),encoding='utf-8')
print('EDITABILITY_PASS',report_file)

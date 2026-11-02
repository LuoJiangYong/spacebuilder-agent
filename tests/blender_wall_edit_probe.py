"""Independent synthetic fixture edits/read-back; never connects to a running Blender."""
import json
from pathlib import Path
import sys
import bpy

mode,source,target=sys.argv[sys.argv.index('--')+1:]
bpy.ops.wm.open_mainfile(filepath=source)
objects={o['spacebuilder_id']:o for o in bpy.context.scene.objects if 'spacebuilder_id' in o}
if mode=='personalize':
    material=objects['south-wall'].active_material
    group=material.node_tree.nodes['SB_Surface']
    socket=next(s for s in group.inputs if s.name=='粗糙度');socket.default_value=.27
    bpy.ops.mesh.primitive_cube_add(size=.2,location=(1,1,.6));o=bpy.context.object;o.name='人工保留物';o['user_note']='保留位置与自定义说明'
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(target).resolve()),check_existing=False)
elif mode=='manual-conflict':
    objects['south-wall']['sb_height']=2.9;objects['south-wall'].update_tag();bpy.context.scene.frame_set(bpy.context.scene.frame_current+1);bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(target).resolve()),check_existing=False)
elif mode=='verify':
    assert abs(objects['south-wall']['sb_height']-3)<1e-8
    assert all(abs(objects[e]['sb_height']-2.8)<1e-8 for e in ('east-wall','north-wall','west-wall'))
    floor=objects['floor'];assert floor['sb_z']==.3 and floor['sb_thickness']==.15
    assert objects['door']['sb_width']==.9
    group=objects['south-wall'].active_material.node_tree.nodes['SB_Surface']
    roughness=next(s for s in group.inputs if s.name=='粗糙度').default_value;assert abs(roughness-.27)<1e-6
    o=bpy.data.objects['人工保留物'];assert o['user_note']=='保留位置与自定义说明'
    assert max(abs(a-b) for a,b in zip(o.location,(1,1,.6)))<1e-6
    dg=bpy.context.evaluated_depsgraph_get();ev=objects['south-wall'].evaluated_get(dg);mesh=ev.to_mesh()
    top=max((ev.matrix_world@v.co).z for v in mesh.vertices);ev.to_mesh_clear();assert abs(top-3.3)<1e-5
    assert any(m.type=='NODES' for m in objects['south-wall'].modifiers)
    Path(target).write_text(json.dumps(dict(independent_reopen=True,south_height_m=3,other_wall_height_m=2.8,
        south_top_m=top,floor_top_m=.3,floor_thickness_m=.15,door_width_m=.9,roughness=roughness,
        manual_object_preserved=True,nodes_preserved=True),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
else:raise ValueError(mode)

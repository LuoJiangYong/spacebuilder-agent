"""Run only inside Blender for P2-A integration evidence."""
import bpy
import json
from pathlib import Path
import sys
from mathutils import Vector

args=sys.argv[sys.argv.index('--')+1:]
mode,source,out=args
bpy.ops.wm.open_mainfile(filepath=source)
objects={o['spacebuilder_id']:o for o in bpy.context.scene.objects if 'spacebuilder_id' in o}
wall=objects['south']
if mode=='verify':
    deps=bpy.context.evaluated_depsgraph_get(); evaluated=wall.evaluated_get(deps)
    inverse=evaluated.matrix_world.inverted()
    def hit(x,z):
        origin=inverse @ Vector((x,-1,z)); direction=inverse.to_3x3() @ Vector((0,1,0))
        return evaluated.ray_cast(origin,direction)[0]
    assert not hit(1.45,1), 'door is blocked'
    assert hit(.5,1), 'wall is missing'
    assert hit(1.45,2.5), 'lintel is missing'
    old=wall['sb_height']; wall['sb_height']=old+.4; wall.update_tag(); bpy.context.scene.frame_set(2); bpy.context.view_layer.update()
    assert abs(wall.dimensions.z-(old+.4))<1e-5, 'height driver did not update'
    Path(out).write_text(json.dumps(dict(door_open=True,wall_solid=True,lintel_solid=True,height_before=old,height_after=wall.dimensions.z)),encoding='utf-8')
elif mode in ('user_object','conflict'):
    if mode=='user_object':
        bpy.ops.mesh.primitive_cube_add(location=(10,10,10)); bpy.context.object.name='UserObject'; bpy.context.object['note']='keep me'
    else:
        wall.data.vertices[0].co.x += .03
    bpy.ops.wm.save_as_mainfile(filepath=out)
elif mode=='preserved':
    assert bpy.data.objects['UserObject']['note']=='keep me'
    assert abs(objects['south'].dimensions.z-3.4)<1e-5
    assert abs(objects['east'].dimensions.z-3)<1e-5
    Path(out).write_text(json.dumps(dict(user_object_preserved=True,selected_height=objects['south'].dimensions.z,unselected_height=objects['east'].dimensions.z)),encoding='utf-8')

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
elif mode=='walkthrough':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
    from blender_walkthrough import evaluated_obstacles, segment_triangle, sweep
    from blender_project_walkthrough import obstacles as project_sweep

    def stops(*eyes):
        return [dict(frame=i*24+1, eye=point) for i, point in enumerate(eyes)]
    obstacles = evaluated_obstacles()
    bounds = [[0,0,0],[4,3,0]]
    clear = sweep(obstacles, stops((.5,.45,1.5),(3.5,.45,1.5)), bounds, .2)
    assert clear['status'] == 'passed', clear
    near = sweep(obstacles, stops((.32,.15,1.5),(.62,.15,1.5)), bounds, .2)
    assert near['status'] == 'blocked' and 0 < near['segments'][0]['clearance_m'] < .2, near
    blocked = sweep(obstacles, stops((.45,.45,1.5),(.45,-.3,1.5),(3.5,.45,1.5)), bounds, .2)
    assert blocked['status'] == 'blocked' and blocked['segments'][0]['object'] == wall.name, blocked
    buried = sweep(obstacles, stops((.32,0,1.5),(.62,0,1.5)), bounds, .2)
    assert buried['status']=='blocked' and buried['segments'][0]['clearance_m']==0, buried
    triangle = tuple(map(Vector, ((-1, 0, 0), (1, 0, 0), (0, 1, 0))))
    # Closest point lies between endpoint frames and directly above the face.
    distance, t = segment_triangle(Vector((0,-2,.1)), Vector((0,2,.1)), triangle)
    assert abs(distance-.1) < 1e-6 and 0 < t < 1, (distance, t)
    scene = bpy.context.scene
    def inspect(eyes):
        graph = bpy.context.evaluated_depsgraph_get()
        return project_sweep(scene, graph, dict(stops=stops(*eyes), clearance_m=.2), bounds)
    path = ((.5,.45,1.5), (3.5,.45,1.5))
    before = inspect(path)
    assert before['status'] == 'passed' and before['segments'][0]['clearance_m'] == clear['segments'][0]['clearance_m']
    across = inspect(((.45,.45,1.5),(.45,-.3,1.5)))
    assert across['status'] == 'blocked' and across['segments'][0]['clearance_m'] == 0
    # A dense obstacle between stops cannot be dropped just because it is not a subject.
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=.1, location=(1.947,.45,1.5))
    dense = inspect(path)
    assert dense['status'] == 'blocked' and dense['segments'][0]['status'] == 'unresolved-envelope'
    bpy.context.object.location.y = .82
    near_dense = inspect(path)
    assert near_dense['status'] == 'passed' and near_dense['segments'][0]['lower_bound']
    assert .26 < near_dense['segments'][0]['clearance_m'] < .28
    Path(out).write_text(json.dumps(dict(route=clear, near_miss=near['segments'][0],
        project_crossing=across['segments'][0], dense_overlap=dense['segments'][0],
        dense_margin=near_dense['segments'][0],
        wall_crossing=blocked['segments'][0], inside_solid=buried['segments'][0], continuous_triangle_distance=distance)),
        encoding='utf-8')

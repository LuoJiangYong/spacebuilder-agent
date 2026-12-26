"""Background camera pass over a static, reopened whole project. Never save the scene."""
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_furniture import require
from blender_instances import digest
from blender_project_stills import capture_state, confirm_material, framing, offscreen, override_material, subjects, visibility
from blender_stills import aim, configure, render, rig
from blender_walkthrough import evaluated_obstacles, sweep
from walkthrough_path import pose


def envelope_distance(a, b, corners):
    """Lower bound on distance from the entire segment to an evaluated mesh."""
    axis_gaps = []
    for x, y, values in zip(a, b, zip(*corners)):
        axis_gaps.append(max(0., min(values)-max(x,y), min(x,y)-max(values)))
    return max(0., math.hypot(*axis_gaps)-1e-5)


def obstacles(scene, graph, plan, bounds):
    # Check before any camera culling, including glass behind the camera.
    def members(group):
        if not group.hide_render:
            yield from group.objects
            for child in group.children:
                yield from members(child)

    dense, small = [], []
    for obj in sorted(set(members(scene.collection)), key=lambda o: o.name):
        if obj.hide_render or obj.type in ('EMPTY', 'LIGHT', 'CAMERA'):
            continue
        require(obj.type == 'MESH' and obj.visible_get()
                and all(m.show_viewport == m.show_render for m in obj.modifiers),
                '障碍物可见性或求值不一致 '+obj.name)
        ev = obj.evaluated_get(graph)
        if len(ev.data.loop_triangles) < 20000:
            small.append(obj)
        else:
            corners = [ev.matrix_world @ Vector(p) for p in ev.bound_box]
            require(all(math.isfinite(x) for p in corners for x in p), '障碍外包异常')
            dense.append((obj.name, corners))
    stops = plan['stops']
    result = sweep(evaluated_obstacles(small), stops, bounds, plan['clearance_m'])
    result['dense_meshes'] = len(dense)
    for seg, a, b in zip(result['segments'], stops, stops[1:]):
        seg['lower_bound'] = False
        for name, corners in dense:
            lower = envelope_distance(a['eye'], b['eye'], corners)
            if lower < seg['clearance_m']:
                # Never claim triangle contact or a closest frame from a box.
                blocked = lower < plan['clearance_m'] + .000001
                seg.update(clearance_m=lower, object=name, lower_bound=True, closest_frame=None)
                if blocked:
                    seg['status'] = 'unresolved-envelope'
                    result['status'] = 'blocked'
    result['method'] = 'continuous-triangle-sweep-with-dense-envelope-bounds'
    return result


def shoot(request, report, scene, meshes, points):
    plan = request['plan']
    recipe = plan['recipe']
    layer = bpy.context.view_layer
    output = Path(request['output'])
    originals = [o for o in scene.objects if o.type == 'LIGHT' and not o.hide_render]
    for obj in originals:
        obj.hide_render = True
    configure(scene, recipe)
    scene.render.threads = 10
    scene.render.use_simplify = True
    tour = request['config'].get('tour')
    scene.cycles.texture_limit_render = '1024' if tour else '2048'
    scene.cycles.use_camera_cull = scene.cycles.use_distance_cull = False
    scene.render.use_stamp = False
    camera, lights = rig(scene, recipe)
    for name in lights:
        scene.objects[name].visible_glossy = False

    def aim_frame(n):
        view = pose(plan['stops'], n)
        aim(camera, view['eye'], view['target'])
        camera.data.lens = view['lens_mm']
        layer.update()
        return view

    # Retain the union of all visible meshes, even across different frame chunks.
    projections, excluded = {}, None
    frames = request['frames']
    sample = request['action'] == 'sample'
    area = dict(subjects=plan['subjects'], margin=.04)
    keep = set(plan['subjects'])
    if tour:
        keep.update(tour['subjects'])
        start, end = plan['tour']['turn']
    for n in range(1, plan['frames']+1):
        aim_frame(n)
        graph = bpy.context.evaluated_depsgraph_get()
        matrix = camera.calc_matrix_camera(graph, x=recipe['width'], y=recipe['height']) @ camera.matrix_world.inverted()
        omit = set(offscreen(scene, graph, matrix, {meshes[k] for k in keep}))
        excluded = omit if excluded is None else excluded & omit
        if sample or n in frames:
            if tour and start <= n <= end:
                # A pan may crop either group. Require actual vertices on screen, not
                # just the space between two off-screen bounding box corners.
                from blender_project_stills import project
                on_screen = []
                for key in sorted(keep):
                    clip = project(matrix, points[key])
                    depth = clip[:, 3]
                    hit = ((depth > .02) & (depth < 200) & (np.abs(clip[:,0]) < depth)
                           & (np.abs(clip[:,1]) < depth))
                    if np.count_nonzero(hit) >= .01 * len(hit):
                        on_screen.append(key)
                projections[n] = dict(status='passed' if on_screen else 'cropped',
                                      transition=True, in_frame=on_screen)
            else:
                selected = dict(area, subjects=tour['subjects']) if tour and n > end else area
                projections[n] = framing(selected, matrix, points)
    cropped = [k for k, v in projections.items() if v['status'] != 'passed']
    report.update(excluded=sorted(o.name for o in excluded), projections=projections,
                  framing_audit=dict(checked=len(projections), cropped_frames=cropped, margin=area['margin']))
    if not cropped:
        for obj in excluded:
            obj.hide_render = True
        if sample:
            mask = override_material(True)
            hits = {}
            for n in frames:
                aim_frame(n)
                hits[n] = visibility(scene, layer, mask, output/f'objects-{n:04d}.png',
                                     {k: [meshes[k]] for k in projections[n]['subjects']})
            report['visibility'] = hits
        scene.render.use_persistent_data = True
        for n in frames:
            current = aim_frame(n)
            image = render(scene, output/f'frame-{n:04d}.png', request['percent'], request['samples'])
            report['frames'].append(dict(pose=current, framing=projections[n], **image))
        scene.render.use_persistent_data = False
        for obj in excluded:
            obj.hide_render = False
    for obj in originals:
        obj.hide_render = False
    for name in [camera.name, *lights]:
        bpy.data.objects.remove(scene.objects[name], do_unlink=True)
    layer.update()


def main():
    request = json.loads(Path(sys.argv[-1]).read_text(encoding='utf8'))
    scene = bpy.context.scene
    config, lock = request['config'], request['lock']
    require(bpy.app.background and bpy.app.version_string == lock['version']
            and bpy.app.build_hash.decode() == lock['build'] and scene.unit_settings.scale_length == 1
            and scene.frame_current == config['frame'] and len(scene.view_layers) == 1
            and bpy.context.view_layer.use and bpy.context.view_layer.material_override is None
            and not bpy.data.libraries, '请核对后台版本、单位、场景时刻与渲染层')
    route = obstacles(scene, bpy.context.evaluated_depsgraph_get(), request['plan'], request['bounds'])
    report = dict(route=route, action=request['action'], frames=[], scene_frame=scene.frame_current,
                  blender=bpy.app.version_string, build=bpy.app.build_hash.decode())
    if route['status'] == 'passed':
        meshes, points, contacts = subjects(scene, config)
        before = capture_state(scene, config, meshes)
        require(before == request['expected'], '拍摄前保护摘要不符')
        report.update(contacts=contacts, source_capture=before, native_state_sha256=digest(before))
        shoot(request, report, scene, meshes, points)
        require(capture_state(scene, config, meshes) == before and scene.frame_current == config['frame'],
                '拍摄后保护摘要或场景时刻变化')
        confirm_material(config, meshes)
    (Path(request['output'])/'native.json').write_text(json.dumps(report, ensure_ascii=False, allow_nan=False),
                                                       encoding='utf8')


if __name__ == '__main__':
    main()

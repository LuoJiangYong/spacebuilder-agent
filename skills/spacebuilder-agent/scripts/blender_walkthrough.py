"""Evaluate a bounded camera sweep and render frames inside background Blender."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_instances import capture, digest, match_frozen_capture, require
from blender_stills import aim, configure, contact_evidence, diagnostics, render, rig
from walkthrough_path import pose


def on_segment(point, start, end):
    delta = end - start
    t = max(0, min(1, (point - start).dot(delta) / delta.length_squared)) if delta.length_squared else 0
    return start + delta * t, t


def segment_triangle(start, end, triangle):
    delta = end - start
    if delta.length_squared:
        hit = geometry.intersect_ray_tri(*triangle, delta.normalized(), start)
        if hit is not None:
            t = (hit - start).dot(delta) / delta.length_squared
            if 0 <= t <= 1:
                return 0., t
    candidates = [((p - geometry.closest_point_on_tri(p, *triangle)).length, t)
                  for t, p in enumerate((start, end))]
    for a, b in zip(triangle, triangle[1:] + triangle[:1]):
        # End/edge, vertex/sweep, and edge/sweep interior pairs cover
        # disjoint segments, including parallel and zero-length cases.
        for t, p in enumerate((start, end)):
            candidates.append(((on_segment(p, a, b)[0] - p).length, t))
        p, t = on_segment(a, start, end)
        candidates.append(((p - a).length, t))
        if delta.length_squared and (b - a).length_squared:
            pair = geometry.intersect_line_line(start, end, a, b)
            if pair is not None:
                p, q = pair
                t = (p - start).dot(delta) / delta.length_squared
                u = (q - a).dot(b - a) / (b - a).length_squared
                if 0 <= t <= 1 and 0 <= u <= 1:
                    candidates.append(((p - q).length, t))
    return min(candidates)


def solid_components(triangles):
    """Track connected, closed shells; open surfaces still obstruct the sweep."""
    owners = {}
    adjacent = [set() for _ in triangles]
    for i, face in enumerate(triangles):
        for a, b in zip(face, face[1:] + face[:1]):
            owners.setdefault(tuple(sorted((a, b))), []).append(i)
    not_closed = set()
    for shared in owners.values():
        if len(shared) != 2:
            not_closed.update(shared)
        for i in shared:
            adjacent[i].update(shared)
    unseen = set(range(len(triangles)))
    while unseen:
        seed = unseen.pop()
        group = [seed]
        for i in group:
            fresh = adjacent[i] & unseen
            unseen.difference_update(fresh)
            group.extend(fresh)
        if not not_closed.intersection(group):
            yield [triangles[i] for i in sorted(group)]


def within_solid(tree, point):
    direction = Vector((1., .379, .537)).normalized()
    origin = point
    hits = 0
    while True:
        intersection, _, _, _ = tree.ray_cast(origin, direction)
        if intersection is None:
            return hits % 2 != 0
        origin = intersection + direction * 2e-4
        hits += 1


def evaluated_obstacles(objects=None):
    context = bpy.context
    deps = context.evaluated_depsgraph_get()
    require(not any(item.is_instance and item.object.type == 'MESH' for item in deps.object_instances),
            '该路线验收尚不支持几何实例化')
    result = []
    for obj in sorted(context.scene.objects if objects is None else objects, key=lambda o: o.name):
        if obj.hide_render or obj.type in ('LIGHT', 'CAMERA', 'EMPTY'):
            continue
        require(obj.type == 'MESH' and obj.visible_get() and
                not any(mod.show_viewport != mod.show_render for mod in obj.modifiers),
                '该路线要求渲染与求值使用相同的已显示网格: '+obj.name)
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        try:
            mesh.calc_loop_triangles()
            vertices = [ev.matrix_world @ v.co for v in mesh.vertices]
            triangles = [tuple(tri.vertices) for tri in mesh.loop_triangles]
            require(triangles, '缺少用来检查净空的求值三角面: '+obj.name)
            result.append((obj.name, vertices, triangles, BVHTree.FromPolygons(vertices, triangles, all_triangles=True)))
        finally:
            ev.to_mesh_clear()
    require(result, '没有原生障碍几何')
    return result


def sweep(obstacles, stops, bounds, threshold):
    segments = []
    shells = [(name, BVHTree.FromPolygons(vs, faces, all_triangles=True))
              for name, vs, tris, _ in obstacles for faces in solid_components(tris)]
    for a, b in zip(stops, stops[1:]):
        start, end = Vector(a['eye']), Vector(b['eye'])
        mid = (start + end) * .5
        half = (end - start).length * .5
        best = (float('inf'), '', 0.)
        for name, vertices, triangles, tree in obstacles:
            _, _, _, distance = tree.find_nearest(mid)
            # A closer face anywhere on the segment must be within this
            # radius of its midpoint (triangle inequality).
            radius = min(distance, best[0]) + half + 1e-5
            for _, _, i, _ in tree.find_nearest_range(mid, radius):
                triangle = tuple(vertices[k] for k in triangles[i])
                clearance, t = segment_triangle(start, end, triangle)
                best = min(best, (clearance, name, t))
        for name, tree in shells:
            if within_solid(tree, start):
                best = min(best, (0., name, 0.))
        distance, nearest, fraction = best
        # Invert the same smoothstep used to render for the reported frame.
        lo, hi = 0., 1.
        for _ in range(24):
            t = (lo + hi) / 2
            if t*t*(3 - 2*t) < fraction:
                lo = t
            else:
                hi = t
        when = a['frame'] + (b['frame'] - a['frame']) * ((lo + hi) / 2)
        inside = all(bounds[0][axis] <= p['eye'][axis] <= bounds[1][axis]
                     for p in (a, b) for axis in (0, 1))
        enclosed = inside and all(.8 <= p['eye'][2] - bounds[0][2] <= 2.1 for p in (a, b))
        status = 'obstacle' if distance < threshold + 1e-6 else 'outside-room' if not enclosed else 'passed'
        segments.append(dict(frames=[a['frame'], b['frame']], clearance_m=distance,
                             object=nearest, closest_frame=round(when, 4), status=status))
    return dict(status='passed' if all(seg['status'] == 'passed' for seg in segments) else 'blocked',
                method='continuous-centre-segment-against-evaluated-triangles', clearance_m=threshold,
                surfaces=[dict(object=name, triangles=len(tris)) for name, _, tris, _ in obstacles],
                closed_shells=len(shells), segments=segments)


def main():
    request = json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_text(encoding='utf-8'))
    output = Path(request['output'])
    lock = request['lock']
    version = '.'.join(str(v) for v in bpy.app.version)
    build = bpy.app.build_hash.decode('ascii')
    require(version == lock['version'] and build == lock['build'], '后台 Blender 版本或构建摘要不匹配')
    config, plan = request['config'], request['plan']
    require(not bpy.data.libraries and not any(image.users and image.source in ('FILE', 'TILED', 'SEQUENCE', 'MOVIE')
                and not image.packed_files for image in bpy.data.images), '漫游需要自包含的原生文件及贴图')
    require(not any(obj.type == 'LIGHT' and not obj.hide_render for obj in bpy.context.scene.objects),
            '此漫游只接受明确布光配方的无原灯光底稿')
    before = capture(config)
    require(before['unit_system'] == 'METRIC' and before['scale_length'] == 1., '漫游采用原生米制单位')
    compat = match_frozen_capture(before, request['expected'])
    require(compat, '原生场景不匹配冻结来源')
    contacts = contact_evidence(config)
    route = sweep(evaluated_obstacles(), plan['stops'], request['bounds'], plan['clearance_m'])
    report = dict(action=request['action'], route=route, contacts=contacts,
                  blender=version, build=build, source_capture=compat, native_state_sha256=digest(before),
                  scene_frame=bpy.context.scene.frame_current, frames=[])
    if route['status'] == 'passed' and request['frames']:
        scene = bpy.context.scene
        recipe = plan['recipe']
        configure(scene, recipe)
        camera, lights = rig(scene, recipe)
        objects = {row['instance_id']: bpy.data.objects[row.get('mesh_name', row['object_name'])]
                   for row in config['instances']}
        def compose(frame):
            current = pose(plan['stops'], frame)
            aim(camera, current['eye'], current['target'])
            camera.data.lens = current['lens_mm']
            return current, diagnostics(camera, dict(subjects=plan['subjects'], margin=.02), objects)
        audit = range(1, plan['frames']+1) if request['action']=='sample' else request['frames']
        framing = {frame: compose(frame)[1] for frame in audit}
        cropped = [frame for frame, detail in framing.items() if detail['status'] != 'passed']
        report['framing_audit'] = dict(checked=len(framing), cropped_frames=cropped, margin=.02)
        if not cropped:
            for frame in request['frames']:
                current, frame_view = compose(frame)
                image = render(scene, output/f'frame-{frame:04d}.png', request['percent'], request['samples'])
                report['frames'].append(dict(pose=current, framing=frame_view, **image))
        after = capture(config)
        for name in [camera.name, *lights]:
            del after['objects'][name]
        require(before == after, '渲染过程中源的几何或材质发生变化')
    (output/'native.json').write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding='utf-8')


if __name__ == '__main__':
    main()

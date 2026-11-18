"""Read a frozen still camera and sample visible mesh depth in background Blender."""
from array import array
import json
from math import isfinite
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_instances import capture, match_frozen_capture, require
from blender_stills import aim, configure, contact_evidence, diagnostics, render, rig
from blender_walkthrough import evaluated_obstacles


# Keep the Blender camera's RUB axes and rotate its world from Z-up to Y-up.
ATLAS_FROM_BLENDER = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0)))


def camera_wire(matrix, data, width, height):
    fx = width * data.lens / data.sensor_width
    rotation = (ATLAS_FROM_BLENDER @ matrix.to_3x3()).to_quaternion()
    return dict(intrinsics=dict(width=width, height=height, fx=fx, fy=fx, cx=width/2, cy=height/2),
                extrinsics=dict(position=list(ATLAS_FROM_BLENDER @ matrix.translation),
                                quaternion=[rotation.x, rotation.y, rotation.z, rotation.w],
                                coordinateSystem='rub'))


def combined_mesh():
    points, triangles, owners = [], [], []
    for name, vertices, faces, _ in evaluated_obstacles():
        start = len(points)
        points.extend(vertices)
        triangles.extend(tuple(start + v for v in face) for face in faces)
        owners.extend([name] * len(faces))
    return BVHTree.FromPolygons(points, triangles, all_triangles=True), owners


def wire_project(wire, point):
    xyz = wire['extrinsics']['quaternion']
    rotation = Quaternion((xyz[3], xyz[0], xyz[1], xyz[2]))
    local = rotation.inverted() @ (ATLAS_FROM_BLENDER @ point - Vector(wire['extrinsics']['position']))
    i = wire['intrinsics']
    z = -local.z
    return i['cx'] + i['fx'] * local.x/z, i['cy'] - i['fy'] * local.y/z, z


def depth_grid(scene, camera, wire):
    tree, owners = combined_mesh()
    i = wire['intrinsics']
    width, height = i['width'], i['height']
    matrix = camera.matrix_world
    rotation = matrix.to_3x3()
    eye = matrix.translation
    right, up, forward = rotation.col[0], rotation.col[1], -rotation.col[2]
    near, far = camera.data.clip_start, camera.data.clip_end
    columns = [right * ((x + .5 - i['cx']) / i['fx']) for x in range(width)]
    probes = {(x, y) for x in (width//8, width//2, width*7//8)
              for y in (height//8, height//2, height*7//8)}
    samples = []
    values = array('f')
    for y in range(height):
        row = forward + up * ((i['cy'] - y - .5) / i['fy'])
        for x, column in enumerate(columns):
            ray = row + column
            hit, _, face, _ = tree.ray_cast(eye + ray*near, ray.normalized(), (far-near)*ray.length)
            if hit is None:
                values.append(0.)
                continue
            z = (hit-eye).dot(forward)
            require(isfinite(z) and z > 0, '求值深度超出相机正向范围')
            values.append(z)
            if (x, y) in probes:
                u, v, recovered = wire_project(wire, hit)
                blender = world_to_camera_view(scene, camera, hit)
                # Compare both the serialized wire camera and Blender's native projection.
                error = max(abs(u-x-.5), abs(v-y-.5),
                            abs(blender.x*width-x-.5), abs((1-blender.y)*height-y-.5))
                samples.append(dict(pixel=[x, y], object=owners[face], planar_m=z,
                                    ray_m=(hit-eye).length, pixel_error=error,
                                    depth_error_m=max(abs(z-recovered), abs(z-blender.z))))
    require(len(samples) >= 3, '机位缺少足够的可投影表面')
    require(max(p['pixel_error'] for p in samples) < .01 and
            max(p['depth_error_m'] for p in samples) < 1e-5, '公开相机与 Blender 投影不一致')
    return values, samples


def main():
    request_path = Path(sys.argv[sys.argv.index('--')+1])
    request = json.loads(request_path.read_text(encoding='utf-8'))
    config, view, recipe = request['config'], request['view'], request['recipe']
    output = Path(request['output'])
    scene = bpy.context.scene
    engine = dict(version=bpy.app.version_string, build=bpy.app.build_hash.decode('ascii'))
    require(engine == request['blender_lock'], '后台 Blender 版本与仓库锁定的版本不同')
    require(scene.unit_settings.system == 'METRIC' and scene.unit_settings.scale_length == 1.,
            '该入口要求场景单位为米')
    before = capture(config)
    compatibility = match_frozen_capture(before, request['expected'])
    require(compatibility, '原生网格、材质、实例或坐标与冻结来源不一致')
    contacts = contact_evidence(config)
    configure(scene, recipe)
    scene.render.resolution_percentage = 100
    camera, lights = rig(scene, recipe)
    # Wider wire raster keeps the original vertical field and expands the horizontal field.
    camera.data.sensor_width *= max(1., recipe['width']/recipe['height']/request['source_aspect'])
    aim(camera, view['eye'], view['target'])
    camera.data.lens = view['lens_mm']
    objects = {row['instance_id']: bpy.data.objects[row.get('mesh_name', row['object_name'])]
               for row in config['instances']}
    framing = diagnostics(camera, view, objects)
    require(framing['status'] == 'passed', 'Atlas 画幅内的主体不满足冻结机位留边')
    wire = camera_wire(camera.matrix_world, camera.data, recipe['width'], recipe['height'])
    values, probes = depth_grid(scene, camera, wire)
    if sys.byteorder == 'big':
        values.byteswap()
    (output/'depth.f32le').write_bytes(values.tobytes())
    preview = render(scene, output/'blender-reference.png', 100, 8)
    after = capture(config)
    after['objects'] = {key: value for key, value in after['objects'].items() if key not in [camera.name, *lights]}
    require(after == before, '机位取样改变了原生几何、材质或实例状态')
    report = dict(geometry='matched', source_capture=compatibility, blender=engine, camera=wire,
                  sensor_width_mm=camera.data.sensor_width, framing=framing, contacts=contacts,
                  probes=probes, preview=preview)
    (output/'native.json').write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()

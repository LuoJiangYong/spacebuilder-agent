"""Background Blender capture, joint/void sampling and bounded build-v1 updates."""
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_instances import object_state, matrix
from build_spatial_context import encoded, native_snapshot, unique
from build_space import worker as build_worker
from inspect_parameters import bounds_for, profile_issues, state_for


TOLERANCE = 3e-5


def require(condition, message):
    if not condition:
        raise ValueError(message)


def capture():
    bpy.context.view_layer.update()
    data = native_snapshot(controls=True)
    objects = unique(data['objects'], 'element_id')
    details = unique(data.pop('control_details'), 'element_id')
    manifest = data['manifest']
    states = {e['element_id']: state_for(e) for e in manifest['elements']}
    issues = []
    for element in manifest['elements']:
        eid = element['element_id']
        errors = profile_issues(element, details[eid], manifest, states)
        bounds = bounds_for(element, states)
        if any(abs(a - b) > TOLERANCE for key in bounds for a, b in zip(bounds[key], objects[eid][key])):
            errors.append('实际包围范围与 C1 不一致')
        issues.extend(eid + ' / ' + error for error in errors)
    scene = bpy.context.scene
    require(scene.unit_settings.system == 'METRIC' and scene.unit_settings.scale_length == 1,
            'Native scene unit settings differ from metre frame')
    tracked = {}
    instances = {}
    dependencies = []
    for obj in scene.objects:
        eid = obj.get('spacebuilder_id')
        state = object_state(obj)
        if eid:
            # Builders may update the managed transform and control metadata. Preserve material and user data.
            state = dict(materials=state['materials'],
                         properties={k: v for k, v in state['properties'].items() if not k.startswith(('sb_', 'spacebuilder_'))})
        else:
            # Wall-hosted asset objects may be kept in place for review. Native dependents may not move implicitly.
            parent = obj.parent
            while parent and not parent.get('spacebuilder_id'):
                parent = parent.parent
            if parent:
                dependencies.append(dict(object_name=obj.name, element_id=parent['spacebuilder_id']))
        tracked[obj.name] = hashlib.sha256(encoded(state)).hexdigest()
        iid = obj.get('instance_id')
        if iid:
            require(iid not in instances and not eid, 'Ambiguous native C3 instance ID: ' + str(iid))
            instances[iid] = dict(matrix=matrix(obj.matrix_world), asset_id=obj.get('asset_id'),
                                  asset_revision=obj.get('asset_revision'), object_name=obj.name)
    data.update(profile_issues=sorted(set(issues)), preserved=tracked, instances=instances,
                parented_assets=sorted(dependencies, key=lambda row: row['object_name']))
    return data


def installation(layout, design):
    """Measure contact using evaluated meshes, with design coordinates as independent targets."""
    objects = {o['spacebuilder_id']: o for o in bpy.context.scene.objects if 'spacebuilder_id' in o}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = {eid: (obj.evaluated_get(depsgraph), obj.evaluated_get(depsgraph).matrix_world.inverted())
                 for eid, obj in objects.items()}

    def ray(eid, position, direction, distance):
        obj, inverse = evaluated[eid]
        hit, location, _, _ = obj.ray_cast(inverse @ Vector(position), inverse.to_3x3() @ Vector(direction), distance=distance)
        return list(obj.matrix_world @ location) if hit else None

    walls = design['geometry']['walls']
    boundary = design['geometry']['boundary']
    ids = [w['id'] for w in layout['walls']]
    z0 = design['z']
    corner_checks = []
    for i, corner in enumerate(boundary):
        left, right = ids[i - 1], ids[i]
        horizontal, vertical = (left, right) if i % 2 else (right, left)
        into_room = 1 if i < 2 else -1
        side_width = walls[vertical]['thickness']
        reach = min(walls[horizontal]['thickness'], walls[vertical]['length']) * .2
        height = min(walls[horizontal]['height'], walls[vertical]['height'])
        errors = []
        for fraction in (.2, .5, .8):
            x = walls[vertical]['origin'][0] + (fraction - .5) * side_width
            for level in (.2, .5, .8):
                z = z0 + height * level
                for eid, sign in ((horizontal, into_room), (vertical, -into_room)):
                    hit = ray(eid, (x, corner[1] + sign * reach, z), (0, -sign, 0), 2 * reach)
                    require(hit is not None, '墙角实际求值射线缺少接合面 · ' + eid)
                    errors.append(abs(hit[1] - corner[1]))
        require(max(errors) <= TOLERANCE, '墙角实际接缝超差 · ' + horizontal + ' / ' + vertical)
        sx, sy = ((1, 1), (-1, 1), (-1, -1), (1, -1))[i]
        # Stay inside the solid margin beside a possible opening.
        reach = min(walls[horizontal]['thickness'], walls[vertical]['thickness'],
                    design['geometry']['clear']['x'], design['geometry']['clear']['y'], .0025) * .2
        z = z0 + height * .5
        inner_errors = []
        for eid, origin, vector, axis in (
                (vertical, (corner[0] + sx * reach, corner[1] + sy * reach, z), (-sx, 0, 0), 0),
                (horizontal, (corner[0] + sx * reach, corner[1] + sy * reach, z), (0, -sy, 0), 1)):
            hit = ray(eid, origin, vector, 2 * reach)
            require(hit is not None, '室内净边界缺少实际墙面 · ' + eid)
            inner_errors.append(abs(hit[axis] - corner[axis]))
        require(max(inner_errors) <= TOLERANCE, '室内净边界与实际内墙面不符')
        corner_checks.append(dict(walls=[horizontal, vertical], point=corner, face_samples=len(errors), max_error_m=max(errors),
                                  inner_face_samples=len(inner_errors), inner_face_error_m=max(inner_errors)))

    opening_checks = []
    for eid, row in design['openings'].items():
        host = row['host_id']
        along = Vector(row['direction'])
        normal = Vector((-along.y, along.x, 0))
        start = Vector(row['start'])
        width, height = row['width'], row['height']
        depth = walls[host]['thickness']
        epsilon = min(.0002, width / 10, height / 10)
        inside = [(width / 2, height / 2), (epsilon, height / 2), (width - epsilon, height / 2),
                  (width / 2, epsilon), (width / 2, height - epsilon)]
        edges = [(-epsilon, height / 2), (width + epsilon, height / 2), (width / 2, height + epsilon)]
        if row['sill'] > 0:
            edges.append((width / 2, -min(epsilon, row['sill'] / 2)))

        def hit(u, v):
            origin = start + u * along + Vector((0, 0, v)) + normal * depth
            return ray(host, origin, -normal, 2 * depth) is not None

        require(not any(hit(*sample) for sample in inside) and all(hit(*sample) for sample in edges),
                '洞口实际空腔／洞边位置不符 · ' + eid)
        opening_checks.append(dict(element_id=eid, host_id=host, along_m=row['along'], center=row['center'],
                                   clear_samples=len(inside), solid_samples=len(edges)))

    slab_checks = []
    slab_obj, _ = evaluated[layout['slab']]
    slab_depth = design['z'] - min((slab_obj.matrix_world @ Vector(corner)).z for corner in slab_obj.bound_box)
    reach_z = min(slab_depth, *(wall['height'] for wall in walls.values())) * .2
    require(math.isfinite(reach_z) and reach_z > 0, '楼板无有效求值厚度')
    for i, eid in enumerate(ids):
        wall = walls[eid]
        # Sample the first solid millimetre of the clear span, before any allowed opening.
        inward = Vector(wall['direction']) * .0005
        corner = boundary[i]
        if i % 2:
            xy = (wall['origin'][0], corner[1] + inward.y)
        else:
            xy = (corner[0] + inward.x, wall['origin'][1])
        wall_base = ray(eid, (*xy, z0 - reach_z), (0, 0, 1), 2 * reach_z)
        slab_top = ray(layout['slab'], (*xy, z0 + reach_z), (0, 0, -1), 2 * reach_z)
        require(wall_base is not None and slab_top is not None, '墙底与楼板接触未测到 · ' + eid)
        error = max(abs(wall_base[2] - z0), abs(slab_top[2] - z0), abs(wall_base[2] - slab_top[2]))
        require(error <= TOLERANCE, '墙底与楼板接触超差 · ' + eid)
        slab_checks.append(dict(wall_id=eid, slab_id=layout['slab'], max_error_m=error))
    return dict(corners=corner_checks, openings=opening_checks, wall_floor=slab_checks,
                tolerance_m=TOLERANCE, method='evaluated_mesh_rays_at_joint_void_and_floor')


def main():
    payload = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text(encoding='utf-8'))
    output = Path(payload['output'])
    action = payload['action']
    if action == 'apply':
        # Reuse the selected build-v1 update, including signatures, drivers, embedded C1 and save/readback.
        attempt = output.parent
        build_worker(output / 'request.json', attempt / 'room.blend', output / 'build-report.json',
                     payload['base'], payload['selected'])
    else:
        result = capture()
        if payload.get('design') is not None:
            result['installation'] = installation(payload['config'], payload['design'])
        (output / 'native.json').write_bytes(encoded(result))
        return
    (output / 'native.json').write_bytes(encoded({'saved': True}))


if __name__ == '__main__':
    main()

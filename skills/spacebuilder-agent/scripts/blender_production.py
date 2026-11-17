"""Background inspection, fixed views and assembly for the local production trial."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector, kdtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_instances import mesh, object_state, surface_snap
from inspect_asset import inspect, sha


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)


def points(obj):
    return [obj.matrix_world @ v for v in mesh(obj)[0]]


def bounds(vertices):
    require(vertices, 'Empty evaluated mesh')
    return [[min(v[i] for v in vertices) for i in range(3)],
            [max(v[i] for v in vertices) for i in range(3)]]


def extent(vertices):
    lo, hi = bounds(vertices)
    return [b - a for a, b in zip(lo, hi)]


def fixed_view(output, camera_position, target, size, samples, lens_mm=45):
    scene = bpy.context.scene
    camera_data = bpy.data.cameras.new('F3 evidence camera')
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location = camera_position
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera_data.lens = lens_mm
    scene.camera = camera
    scene.world = bpy.data.worlds.new('F3 evidence world')
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get('Background')
    background.inputs[0].default_value = (.74, .8, .9, 1)
    background.inputs[1].default_value = .55
    lights = []
    for offset, energy, diameter in (((-2, -3, 4), 135, 3), ((3, -1, 2), 75, 2), ((1, 3, 3), 95, 2)):
        data = bpy.data.lights.new('F3 evidence area', 'AREA')
        data.energy = energy * size * size
        data.shape = 'DISK'
        data.size = diameter * size
        light = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(light)
        light.location = Vector(target) + size * Vector(offset)
        light.rotation_euler = (Vector(target) - light.location).to_track_quat('-Z', 'Y').to_euler()
        lights.append(dict(position=list(light.location), energy=data.energy, size=data.size))
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 4
    scene.render.resolution_x, scene.render.resolution_y = 600, 450
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.render.filepath = str(output)
    bpy.ops.render.render(write_still=True)
    require(output.is_file(), 'Render did not write the fixed view')
    return dict(camera=list(camera_position), target=list(target), lens_mm=lens_mm, lights=lights,
                world_colour=[.74, .8, .9, 1], world_strength=.55, engine='CYCLES', device='CPU',
                samples=samples, denoise=True, width=600, height=450, transform='AgX',
                exposure=0, gamma=1, sha256=sha(output))


def editability(obj, baseline):
    """Exercise the actual Height modifier input and restore the evaluated mesh."""
    from blender_editability import modifier_value, set_modifier_value
    modifiers = [modifier for modifier in obj.modifiers if modifier.type == 'NODES' and modifier.node_group]
    controls = [(modifier, socket.identifier) for modifier in modifiers
                for socket in modifier.node_group.interface.items_tree
                if socket.item_type == 'SOCKET' and socket.in_out == 'INPUT' and socket.name == 'Height (m)']
    if len(controls) != 1:
        return dict(status='failed', reason='Expected one native Height (m) socket')
    modifier, key = controls[0]
    old = float(modifier_value(modifier,key))
    try:
        set_modifier_value(modifier,key,old + .01)
        obj.update_tag()
        bpy.context.view_layer.update()
        changed = extent(points(obj))
    finally:
        set_modifier_value(modifier,key,old)
        obj.update_tag()
        bpy.context.view_layer.update()
    restored = extent(points(obj))
    passed = (abs(changed[2] - baseline[2] - .01) < 1e-5
              and all(abs(a - b) < 1e-5 for a, b in zip(restored, baseline))
              and all(abs(changed[i] - baseline[i]) < 1e-5 for i in (0, 1)))
    return dict(status='passed' if passed else 'failed', parameter='Height (m)',
                before=baseline, exercised=changed, restored=restored)


def matches_points(before, after):
    def covers(source, target):
        tree = kdtree.KDTree(len(target))
        for index, vertex in enumerate(target):
            tree.insert(vertex, index)
        tree.balance()
        return all(tree.find(vertex)[2] < .0001 for vertex in source)
    return bool(before and after) and covers(before, after) and covers(after, before)


def inspect_candidate(request, output):
    source = output / 'asset.blend'
    before = sha(source)
    report = inspect(source)
    objects = list(bpy.context.scene.objects)
    require(len(objects) == 1 and objects[0].type == 'MESH', 'A single owned mesh is required')
    obj = objects[0]
    object_name = obj.name
    require(obj.get('asset_id') == request['asset_id'] and obj.get('asset_revision') == request['asset_revision'],
            'Asset identity or revision escaped the job scope')
    require(obj.parent is None and obj.matrix_world == Matrix.Identity(4), 'Asset needs an untransformed local root')
    units = bpy.context.scene.unit_settings
    require(units.system == 'METRIC' and units.scale_length == 1, 'Asset needs metres')
    original_points = points(obj)
    measured = extent(original_points)
    expected = request['dimensions']
    origin_ok = abs(bounds(original_points)[0][2]) < .0001
    correct_size = all(abs(a - b) <= request['tolerance_m'] for a, b in zip(measured, expected))
    editable = editability(obj, measured)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    exchange = output / 'asset.glb'
    bpy.ops.export_scene.gltf(filepath=str(exchange), export_format='GLB', use_selection=True,
                             export_apply=True, export_extras=True)
    target = Vector((0, 0, expected[2] / 2))
    size = max(expected)
    views = {}
    for name, offset in (('front', (1.8, -2.45, 1.45)), ('back', (-1.95, 2.4, 1.45))):
        views[name] = fixed_view(output / (name + '.png'), target + size * Vector(offset),
                                 target, size, request['samples'])
    inspect(exchange)
    imported = [vertex for item in bpy.context.scene.objects if item.type == 'MESH' for vertex in points(item)]
    exchange_ok = matches_points(original_points, imported)
    require(sha(source) == before, 'Inspection modified the producer source')
    report.update(sha256=before, source_unchanged=True)
    write(output / 'inspection.json', report)
    checks = dict(file_read='passed', local_origin='passed' if origin_ok else 'failed',
                  dimensions='passed' if correct_size else 'failed', editable_response=editable['status'],
                  exchange='passed' if exchange_ok else 'failed')
    return dict(object_name=object_name,
                checks=checks, dimensions_m=measured, editability=editable, views=views,
                native_sha256=before, exchange_sha256=sha(exchange), blender_version=bpy.app.version_string)


def unchanged_state(objects):
    return {obj.name: object_state(obj) for obj in objects}


def inside_room(vertices, room_bounds):
    lo, hi = bounds(vertices)
    return all(lo[i] >= room_bounds[0][i] and hi[i] <= room_bounds[1][i] for i in (0, 1))


def inspect_placement(items, room_bounds):
    contacts = {}
    extents = []
    for item in items:
        obj = bpy.data.objects[item['object_name']]
        require(obj.get('instance_id') == item['instance_id'] and obj.get('asset_id') == item['asset_id'],
                'Assembly identity mismatch')
        vertices = points(obj)
        require(inside_room(vertices, room_bounds), 'Asset left the frozen room boundary')
        contact = surface_snap(obj, item['surface'], apply=False)
        require(contact['status'] == 'passed', 'Support contact has a measurable gap')
        contacts[item['instance_id']] = contact
        extents.append(bounds(vertices))
    first, second = extents
    separated = any(min(first[1][i], second[1][i]) - max(first[0][i], second[0][i]) < .0001 for i in range(3))
    require(separated, 'Assembly envelopes overlap')
    return contacts


def assemble(request, output):
    bpy.ops.wm.open_mainfile(filepath=request['base'], load_ui=False, use_scripts=False)
    original = list(bpy.context.scene.objects)
    original_state = unchanged_state(original)
    floor = [obj for obj in original if obj.get('spacebuilder_id') == request['floor_id']]
    require(len(floor) == 1, 'Expected one explicit floor host')
    placed, items = {}, []
    for spec in request['assets']:
        with bpy.data.libraries.load(spec['blend'], link=False) as (source, target):
            require(spec['object_name'] in source.objects, 'Asset root missing from source')
            target.objects = [spec['object_name']]
        obj, = target.objects
        bpy.context.collection.objects.link(obj)
        require(obj.get('asset_id') == spec['asset_id'] and obj.get('asset_revision') == spec['asset_revision'],
                'Append returned the wrong asset revision')
        obj['instance_id'] = spec['instance_id']
        obj['instance_revision'] = 'i1'
        obj.location = (*spec['xy'], 0)
        support = floor[0] if spec['host_task'] is None else placed[spec['host_task']]
        surface = dict(surface_id='support-' + spec['task_id'], object_name=support.name,
                       kind='floor' if spec['host_task'] is None else 'table',
                       label=support.name, basis='design', normal=[0, 0, 1])
        bpy.context.view_layer.update()
        surface_snap(obj, surface)
        if spec['host_task'] is not None:
            world = obj.matrix_world.copy()
            obj.parent = support
            obj.matrix_world = world
        bpy.context.view_layer.update()
        placed[spec['task_id']] = obj
        items.append(dict(object_name=obj.name, task_id=spec['task_id'], instance_id=spec['instance_id'],
                          asset_id=spec['asset_id'], asset_revision=spec['asset_revision'], surface=surface,
                          matrix=[list(row) for row in obj.matrix_world]))
    contacts = inspect_placement(items, request['room_bounds'])
    require(unchanged_state(original) == original_state, 'Assembly changed a baseline object')
    bpy.ops.wm.save_as_mainfile(filepath=str(output / 'assembly.blend'), check_existing=False)
    return dict(instances=items, contacts=contacts, original_objects=sorted(original_state),
                display_objects=sorted(obj.name for obj in original if obj.type == 'MESH' and not obj.hide_render),
                baseline_preserved=True, model_sha256=sha(output / 'assembly.blend'))


def reopen_assembly(request, output):
    expected = read(output / 'assembly-native.json')
    bpy.ops.wm.open_mainfile(filepath=request['base'], load_ui=False, use_scripts=False)
    original = unchanged_state(bpy.context.scene.objects)
    saved = output / 'assembly.blend'
    require(sha(saved) == expected['model_sha256'], 'Assembly bytes changed before reopen')
    bpy.ops.wm.open_mainfile(filepath=str(saved), load_ui=False, use_scripts=False)
    require(unchanged_state(bpy.data.objects[name] for name in original) == original,
            'Baseline object differs after independent reopen')
    contacts = inspect_placement(expected['instances'], request['room_bounds'])
    for item in expected['instances']:
        actual = [list(row) for row in bpy.data.objects[item['object_name']].matrix_world]
        require(all(abs(a-b) < 1e-6 for row, expected_row in zip(actual, item['matrix'])
                    for a, b in zip(row, expected_row)), 'Placement differs after independent reopen')
    camera, target = request['assembly_view']
    view = fixed_view(output / 'assembly.png', camera, target, 1.4, request['samples'])
    bpy.ops.object.select_all(action='DESELECT')
    display_names = expected['display_objects'] + [item['object_name'] for item in expected['instances']]
    export_meshes = [bpy.context.scene.objects[name] for name in display_names]
    export_geometry = {obj.name: (obj.get('instance_id'), points(obj)) for obj in export_meshes}
    for obj in export_meshes:
        obj.select_set(True)
    exchange = output / 'assembly.glb'
    bpy.ops.export_scene.gltf(filepath=str(exchange), export_format='GLB', use_selection=True,
                             export_apply=True, export_extras=True)
    inspect(exchange)
    imported = {obj.name: obj for obj in bpy.context.scene.objects if obj.type == 'MESH'}
    require(imported.keys() == export_geometry.keys(), 'Integrated GLB changed the display mesh inventory')
    for name, (instance_id, geometry) in export_geometry.items():
        obj = imported[name]
        require(obj.get('instance_id') == instance_id and matches_points(geometry, points(obj)),
                f'Integrated GLB changed identity or evaluated geometry: {name}')
    require(sha(saved) == expected['model_sha256'], 'Reopen changed the saved assembly')
    return dict(reopened=True, baseline_preserved=True, contacts=contacts, view=view,
                model_sha256=sha(saved), exchange_sha256=sha(exchange), blender_version=bpy.app.version_string)


def reframe_assembly(request, output):
    saved = Path(request['model'])
    before = sha(saved)
    require(before == request['model_sha256'], 'Assembly bytes changed before the evidence retake')
    bpy.ops.wm.open_mainfile(filepath=str(saved), load_ui=False, use_scripts=False)
    camera, target = request['assembly_view']
    view = fixed_view(output / 'assembly.png', camera, target, 1.4, request['samples'], request['lens_mm'])
    require(sha(saved) == before, 'Evidence retake changed the saved assembly')
    return dict(view=view, model_sha256=before, blender_version=bpy.app.version_string)


def main():
    mode, request_file, result_file = sys.argv[sys.argv.index('--') + 1:]
    result = Path(result_file)
    request = read(request_file)
    functions = dict(candidate=inspect_candidate, assemble=assemble, reopen=reopen_assembly, reframe=reframe_assembly)
    write(result, functions[mode](request, result.parent))


if __name__ == '__main__':
    main()

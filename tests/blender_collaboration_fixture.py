"""Author two task-scoped synthetic assets for actual production conformance."""
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy


def material(name, colour, roughness):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*colour, 1)
    result.use_nodes = True
    bsdf = next(node for node in result.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = result.diffuse_color
    bsdf.inputs['Roughness'].default_value = roughness
    return result


class Parts:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.slots = []

    def add(self, vertices, faces, slot):
        start = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.extend(tuple(start + vertex for vertex in face) for face in faces)
        self.slots.extend([slot] * len(faces))

    def box(self, center, size, slot, radius):
        body = bmesh.new()
        bmesh.ops.create_cube(body, size=1)
        for vertex in body.verts:
            vertex.co = tuple(vertex.co[i] * size[i] + center[i] for i in range(3))
        bmesh.ops.bevel(body, geom=list(body.edges), offset=radius, segments=3, affect='EDGES')
        body.verts.index_update()
        self.add([tuple(v.co) for v in body.verts], [[v.index for v in f.verts] for f in body.faces], slot)
        body.free()

    def rings(self, profile, slot, *, hollow=False):
        count = 64
        vertices = [(r * math.cos(i * math.tau / count), r * math.sin(i * math.tau / count), z)
                    for r, z in profile for i in range(count)]
        pairs = [(i, i + 1) for i in range(len(profile) - 1)]
        if hollow:
            pairs.append((len(profile) - 1, 0))
        faces = [(a * count + i, a * count + (i + 1) % count, b * count + (i + 1) % count, b * count + i)
                 for a, b in pairs for i in range(count)]
        if not hollow:
            faces.append(tuple(reversed(range(count))))
            faces.append(tuple(range((len(profile) - 1) * count, len(profile) * count)))
        self.add(vertices, faces, slot)


def console(parts, width, depth, height):
    parts.box((0, 0, height - .02), (width, depth, .04), 0, .009)
    parts.box((0, 0, .175), (width - .10, depth - .10, .03), 0, .006)
    leg_height = height - .04
    for x in (-1, 1):
        for y in (-1, 1):
            parts.box((x * (width / 2 - .055), y * (depth / 2 - .048), leg_height / 2),
                      (.043, .043, leg_height), 1, .004)
    return [material('暖木层板', (.41, .20, .083), .45), material('石墨色支架', (.045, .055, .060), .57)]


def lamp(parts, width, depth, height, first_pass):
    radius = width / 2
    parts.rings([(.082, 0), (.09, .008), (.09, .022), (.081, .029)], 0)
    parts.rings([(.013, .026), (.013, height * .76)], 0)
    parts.rings([(radius, height * .60), (radius * .61, height),
                 (radius * .61 - .003, height), (radius - .003, height * .60)], 1, hollow=True)
    # Deliberate first-pass finish discrepancy for the independent repair trial.
    shade = (.025, .18, .26) if first_pass else (.76, .65, .48)
    return [material('石墨色灯座', (.04, .05, .055), .52), material('织物灯罩', shade, .78)]


def add_height_control(obj, height):
    tree = bpy.data.node_groups.new('可调高度 · ' + obj.name, 'GeometryNodeTree')
    tree.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    slider = tree.interface.new_socket(name='Height (m)', in_out='INPUT', socket_type='NodeSocketFloat')
    slider.default_value = height
    slider.min_value, slider.max_value = height * .8, height * 1.2
    tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    inputs = tree.nodes.new('NodeGroupInput')
    outputs = tree.nodes.new('NodeGroupOutput')
    ratio = tree.nodes.new('ShaderNodeMath')
    ratio.operation = 'DIVIDE'
    ratio.inputs[1].default_value = height
    scale = tree.nodes.new('ShaderNodeCombineXYZ')
    scale.inputs[0].default_value = scale.inputs[1].default_value = 1
    transform = tree.nodes.new('GeometryNodeTransform')
    tree.links.new(inputs.outputs['Height (m)'], ratio.inputs[0])
    tree.links.new(ratio.outputs[0], scale.inputs[2])
    tree.links.new(scale.outputs[0], transform.inputs['Scale'])
    tree.links.new(inputs.outputs['Geometry'], transform.inputs['Geometry'])
    tree.links.new(transform.outputs['Geometry'], outputs.inputs['Geometry'])
    modifier = obj.modifiers.new('尺寸控制', 'NODES')
    modifier.node_group = tree
    modifier[slider.identifier] = height


def main():
    spec_file, output_file = map(Path, sys.argv[sys.argv.index('--') + 1:])
    spec = json.loads(spec_file.read_text(encoding='utf-8'))
    task = json.loads((spec_file.parent / 'task.json').read_text(encoding='utf-8'))
    context = json.loads((spec_file.parent / 'spatial-context.json').read_text(encoding='utf-8'))
    standard = json.loads((spec_file.parent / 'standard.json').read_text(encoding='utf-8'))
    assert task['asset_id'] == spec['asset_id']
    assert any(item['task_id'] == task['task_id'] for item in standard['assets'])
    assert 'room-a' in json.dumps(context)
    assert not output_file.exists()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.scene.unit_settings.scale_length = 1
    width, depth, height = spec['dimensions']
    parts = Parts()
    if spec['asset_id'] == 'trial-console':
        materials = console(parts, width, depth, height)
    elif spec['asset_id'] == 'trial-lamp':
        materials = lamp(parts, width, depth, height, spec['asset_revision'] == 'a1')
    else:
        raise ValueError('Fixture task outside scope')
    mesh = bpy.data.meshes.new(task['label'])
    mesh.from_pydata(parts.vertices, [], parts.faces)
    for item in materials:
        mesh.materials.append(item)
    for polygon, slot in zip(mesh.polygons, parts.slots):
        polygon.material_index = slot
    mesh.update()
    obj = bpy.data.objects.new(task['label'], mesh)
    bpy.context.collection.objects.link(obj)
    obj['asset_id'] = spec['asset_id']
    obj['asset_revision'] = spec['asset_revision']
    add_height_control(obj, height)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_file), check_existing=False)


if __name__ == '__main__':
    main()

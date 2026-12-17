"""Reversible geometry-node design overlay on two measured X jambs. Background only."""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_furniture import fingerprint, require
from probe_installation import crossings, geometry, samples, section

TAG = 'sb_opening_revision'
CONTROL = '方案 · 洞口平移 X（米）'
EPS = 0.00001


def overlay(walls, ends, shift, revision):
    group = bpy.data.node_groups.new('方案 · 等宽开口联动', 'GeometryNodeTree')
    group.interface.new_socket(name='几何', in_out='INPUT', socket_type='NodeSocketGeometry')
    group.interface.new_socket(name='几何', in_out='OUTPUT', socket_type='NodeSocketGeometry')

    def node(kind, x, y):
        n = group.nodes.new(kind)
        n.location = x, y
        return n

    link = group.links.new
    origin = node('NodeGroupInput', -150, 400)
    pos = node('GeometryNodeInputPosition', -950, 160)
    xyz = node('ShaderNodeSeparateXYZ', -755, 160)
    link(pos.outputs[0], xyz.inputs[0])
    either = node('FunctionNodeBooleanMath', -300, 160)
    either.operation = 'OR'
    for i, x in enumerate(ends):
        match = node('ShaderNodeMath', -540, 210-i*220)
        match.operation = 'COMPARE'
        match.inputs[1].default_value = x
        match.inputs[2].default_value = EPS
        link(xyz.outputs[0], match.inputs[0])
        link(match.outputs[0], either.inputs[i])
    delta = node('ShaderNodeValue', -310, -200)
    delta.label = delta.name = CONTROL
    delta.outputs[0].default_value = shift
    direction = node('ShaderNodeCombineXYZ', -100, -140)
    link(delta.outputs[0], direction.inputs[0])
    move = node('GeometryNodeSetPosition', 100, 330)
    link(origin.outputs[0], move.inputs['Geometry'])
    link(either.outputs[0], move.inputs['Selection'])
    link(direction.outputs[0], move.inputs['Offset'])
    link(move.outputs[0], node('NodeGroupOutput', 350, 330).inputs[0])
    for obj in walls:
        modifier = obj.modifiers.new('方案 · 仅移动洞口端面', 'NODES')
        modifier.node_group = group
        obj[TAG] = revision


def check_walls(req, objects, shift):
    meshes = []
    for i, obj in enumerate(objects):
        pts, faces, _ = geometry(obj)
        record = req['walls'][i]
        expected = np.asarray(record['vertices']).copy()
        if i < 2:
            mask = abs(expected[:, 0]-req['ends'][i]) < EPS
            require(mask.sum() == 4, 'Ambiguous jamb')
            expected[mask, 0] += shift
        require(pts.shape == expected.shape and np.max(abs(pts-expected)) < EPS
                and np.array_equal(faces, record['faces']), 'Unexpected wall geometry')
        meshes.append(pts[faces])
    return meshes


def measure(req, objects):
    left, right, neighbor = objects
    group = left.modifiers[-1].node_group
    require(group == right.modifiers[-1].node_group and
            abs(group.nodes[CONTROL].outputs[0].default_value-req['shift']) < EPS and
            all(obj.get(TAG) == req['revision'] for obj in objects[:2]), 'Broken shared control')
    walls = check_walls(req, objects, req['shift'])
    x1, x2 = (x+req['shift'] for x in req['ends'])
    y1, y2 = req['sides']
    z1, z2 = req['levels']
    seam = req['seam']
    rays = []
    for k in (.1, .5, .9):
        z = z1+k*(z2-z1)
        for f in (.2, .5, .8):
            y = y1+f*(y2-y1)
            a, b, c = (crossings(mesh, 0, [y, z]) for mesh in walls)
            actual = [float(max(a)), float(min(b)), float(max(b)), float(min(c))]
            require(max(abs(n-p) for n, p in zip(actual, [x1, x2, seam, seam])) < EPS,
                    'Opening faces or neighbor joint changed')
            rays.append(actual)
        for x in (x1-.005, x1+.005, (x1+x2)/2, x2-.005, x2+.005, seam-.005):
            cuts = [float(t) for mesh in walls for t in crossings(mesh, 1, [x, z]) if y1-EPS <= t <= y2+EPS]
            if x1 < x < x2:
                require(not cuts, 'Opening obstructed')
            else:
                require(cuts and abs(min(cuts)-y1) < EPS and abs(max(cuts)-y2) < EPS, 'Lost wall thickness')
    floor, tri, _ = geometry(bpy.data.objects[req['floor']])
    floor_heights = [float(max(crossings(floor[tri], 2, [x, (y1+y2)/2]))) for x in (x1-.005, x2+.005, seam-.005)]
    require(max(abs(z-z1) for z in floor_heights) <= EPS, 'Lost floor')
    contacts = {}
    for key, info in req['mounts'].items():
        root = bpy.data.objects[info['root']]
        v, t, meta = geometry(root)
        require(meta['matrix'] == info['matrix'] and meta['parts'] == info['parts']
                and np.max(abs(np.array([v.min(0),v.max(0)])-info['bounds'])) < EPS,
                'Protected object changed')
        if key == req['cabinet']:
            slices = [section(v[t], 2, z, 0) for z in req['heights']]
            require(slices == info['sections'], 'Cabinet profile changed')
            contacts[key] = dict(sections=len(slices))
        else:
            hits = samples(v, walls[info['host_index']], info['axis'], info['sign'])
            require(hits == info['samples'] and all(h is not None for _, h in hits), 'Mount coverage changed')
            contacts[key] = dict(points=hits)
    return dict(rays=rays, sections=18, floor=floor_heights, contacts=contacts,
                ends=rays[0][:2], seam=rays[0][2:], shift=group.nodes[CONTROL].outputs[0].default_value)


def main():
    path = Path(sys.argv[-1])
    req = json.loads(path.read_text(encoding='utf8'))
    lock = json.loads((Path(__file__).resolve().parents[1]/'assets/blender-lock.json').read_text(encoding='utf8'))
    require(bpy.app.background and bpy.app.version_string == lock['version'] and
            bpy.app.build_hash.decode() == lock['build'], 'Wrong Blender build')
    write = req['phase'] == 'apply'
    dest = path.parent/'scene.blend'
    require(not write or not dest.exists(), 'Existing scene')
    bpy.ops.wm.open_mainfile(filepath=req['source'] if write else str(dest), load_ui=False, use_scripts=False)
    objects = []
    for wall in req['walls']:
        obj, = [o for o in bpy.context.scene.objects if o.get('spacebuilder_id') == wall['id']]
        require(obj.name == wall['name'] and obj.type == 'MESH' and not obj.parent and not obj.library
                and not obj.animation_data and not obj.constraints and not obj.data.shape_keys
                and np.array_equal(np.asarray(obj.matrix_basis), np.eye(4))
                and all(m.type == 'NODES' for m in obj.modifiers), 'Unsupported wall')
        objects.append(obj)
    protected = fingerprint(None, objects[1])
    if write:
        require(not any(TAG in o for o in objects), 'Select the original version')
        check_walls(req, objects, 0)
        overlay(objects[:2], req['ends'], req['shift'], req['revision'])
    result = dict(measured=measure(req, objects), preserved=protected,
                  operation=req['revision'], build=lock['build'])
    if write:
        bpy.context.preferences.filepaths.save_version = 0
        require('FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=False, relative_remap=False),
                'Save failed')
    with (path.parent/(req['phase']+'.json')).open('x', encoding='utf8') as f:
        json.dump(result, f, allow_nan=False, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()

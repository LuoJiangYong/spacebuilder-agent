"""Selected, background-only evaluated geometry. No file save or source-scene edit."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def geometry(root):
    import bpy
    scene = bpy.data.scenes.new('Installation probe')
    try:
        group = [root, *root.children_recursive]
        for item in group:
            scene.collection.objects.link(item)
        with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
            graph = bpy.context.evaluated_depsgraph_get()
            points, faces, count = [], [], 0
            for obj in group:
                if obj.type != 'MESH':
                    continue
                ev = obj.evaluated_get(graph)
                mesh = ev.data
                matrix = np.asarray(ev.matrix_world)
                v = np.empty((len(mesh.vertices), 3), np.float32)
                mesh.vertices.foreach_get('co', v.ravel())
                t = np.empty((len(mesh.loop_triangles), 3), np.int32)
                mesh.loop_triangles.foreach_get('vertices', t.ravel())
                points.append(v @ matrix[:3, :3].T + matrix[:3, 3])
                faces.append(t + count)
                count += len(v)
            matrix = [list(row) for row in root.evaluated_get(graph).matrix_world]
            return np.vstack(points), np.vstack(faces), dict(
                name=root.name, matrix=matrix, asset=root.get('asset_id'), instance=root.get('instance_id'),
                parts=len(points))
    finally:
        bpy.data.scenes.remove(scene)


def crossings(triangles, axis, uv):
    """Intersect an axis-parallel line with actual triangles, skipping edge-on faces."""
    u, v = [i for i in range(3) if i != axis]
    for i, value in zip((u, v), uv, strict=True):
        coords = triangles[:, :, i]
        triangles = triangles[(coords.min(1) <= value+1e-7) & (coords.max(1) >= value-1e-7)]
    a, b, c = triangles.transpose(1, 0, 2)
    p, q = b-a, c-a
    x, y = uv[0]-a[:, u], uv[1]-a[:, v]
    det = p[:, u]*q[:, v] - p[:, v]*q[:, u]
    valid = np.abs(det) > 1e-14
    det[~valid] = 1
    s, t = (x*q[:, v]-y*q[:, u])/det, (y*p[:, u]-x*p[:, v])/det
    valid &= (s >= -1e-6) & (t >= -1e-6) & (s+t <= 1.000001)
    return (a[:, axis]+s*p[:, axis]+t*q[:, axis])[valid]


def samples(vertices, host, axis, sign):
    # Four extrema on the outermost 0.5 mm and the most protruding vertex.
    indices = np.argmax(vertices[:, axis]*sign)
    band = vertices[(vertices[indices, axis]-vertices[:, axis])*sign <= .0005]
    selected = [vertices[indices]]
    for i in range(3):
        if axis != i:
            selected.extend([band[band[:, i].argmin()], band[band[:, i].argmax()]])
    result = []
    for point in np.unique(selected, axis=0):
        hits = crossings(host, axis, np.delete(point, axis))
        result.append([point.tolist(), float(min(hits*sign)*sign) if hits.size else None])
    return result


def rim_samples(tris, hosts, patches):
    """Sample underside of lip over each specified piece of the counter."""
    result = []
    for name, x, y in patches:
        part = crossings(tris, 2, [x, y])
        surface = crossings(hosts[name], 2, [x, y])
        result.append([[x, y, float(min(part)) if part.size else None],
                       float(max(surface)) if surface.size and part.size else None])
    return result


def section(tris, axis, level, along):
    # Project the entire horizontal slice through the depth. Include coplanar edges.
    slice_ = tris[(tris[:, :, axis].min(1) <= level) & (tris[:, :, axis].max(1) >= level)]
    intervals = []
    for face in slice_:
        hits = []
        for a, b in zip(face, np.roll(face, 1, axis=0)):
            if a[axis] == level:
                hits.append(a[along])
            if (a[axis]-level)*(b[axis]-level) < 0:
                hits.append(a[along]+(b[along]-a[along])*(level-a[axis])/(b[axis]-a[axis]))
        intervals.append([float(min(hits)), float(max(hits))])
    merged = []
    for lo, hi in sorted(intervals):
        if merged and lo <= merged[-1][1]+1e-7:
            merged[-1][1] = max(hi, merged[-1][1])
        else:
            merged.append([lo, hi])
    return merged


def probe(config, output):
    import bpy
    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError('Open a copy in background Blender first')
    model = Path(bpy.data.filepath)
    before = sha(config)
    spec = json.loads(config.read_text(encoding='utf8'))
    model_sha = sha(model)
    if model_sha != spec['model_sha256']:
        raise ValueError('Wrong native model')
    objects = {obj.name: obj for obj in bpy.context.scene.objects}
    hosts = {}
    structure = {}
    for name in spec['structure']:
        v, t, info = geometry(objects[name])
        if len(t) > 20000:
            raise ValueError('Expected a simple structural profile')
        structure[name] = dict(vertices=v.tolist(), faces=t.tolist())
        hosts[name] = v[t]
    measurements = {}
    # Keep the support meshes only. Heavy furniture is evaluated one root at a time.
    for name in {item['host'] for item in spec['mounts'].values()} - hosts.keys():
        v, t, _ = geometry(objects[name])
        hosts[name] = v[t]
    for key, item in spec['mounts'].items():
        print('Measuring', key, flush=True)
        v, t, info = geometry(objects[item['root']])
        info['bounds'] = [v.min(0).tolist(), v.max(0).tolist()]
        if 'patches' in item:
            info['samples'] = rim_samples(v[t], hosts, item['patches'])
        else:
            info['samples'] = samples(v, hosts[item['host']], item['axis'], item['sign'])
        measurements[key] = info
        if key == spec['opening']['asset']:
            op = spec['opening']
            tris = v[t]
            info['sections'] = [section(tris, 2, z, 0) for z in op['levels']]
            info['lintels'] = [section(tris, 0, x, 2) for x in op['stations']]
        if key == spec['corner']['asset']:
            info['wings'] = []
            for wing in spec['corner']['sides']:
                axis, z = wing['axis'], wing['z']
                pairs = []
                for station in wing['stations']:
                    uv = [station, z]
                    part = crossings(v[t], axis, uv)
                    target = crossings(hosts[wing['host']], axis, uv)
                    pairs.append([float(min(part)) if part.size else None,
                                  float(max(target)) if target.size else None])
                info['wings'].append(pairs)
    if sha(config) != before or sha(model) != model_sha:
        raise ValueError('Source changed during evaluation')
    result = dict(probe_version=1, config_sha256=before, model_sha256=model_sha, structure=structure,
                  measurements=measurements, blender=bpy.app.version_string, build=bpy.app.build_hash.decode())
    with output.open('x', encoding='utf8') as f:
        json.dump(result, f, ensure_ascii=False, allow_nan=False)


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--')+1:]
    probe(*map(Path, args))

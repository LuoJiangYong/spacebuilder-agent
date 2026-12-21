"""Local single-instance furniture round trips on a pinned whole-project review."""
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import shutil
import struct

from part_review import indexed, mesh_count
from project_review import require
from route_plan import publish
from project_changes import ProjectChanges, run_native
from validate_contracts import validate
from workbench import digest, encoded, file_hash, load_snapshot, local, read_json

NEUTRAL = dict(x=0, y=0, angle=0, tint='#ffffff')


def texture_source(payload):
    """Accept only a losslessly reusable static mesh with two packed image textures."""
    triangles = mesh_count(payload)
    length, = struct.unpack_from('<I', payload, 12)
    doc = json.loads(payload[20:20+length])
    require(all(not set(n).intersection({'matrix', 'translation', 'rotation', 'scale', 'skin'})
                for n in doc['nodes']), '需要无额外变换的局部模型')
    mat, = doc['materials']
    prim, = doc['meshes'][0]['primitives']
    pbr = mat['pbrMetallicRoughness']
    require(pbr.get('baseColorFactor', [1]*4) == [1]*4 and mat.get('alphaMode', 'OPAQUE') == 'OPAQUE'
            and set(prim['attributes']) == {'POSITION', 'TEXCOORD_0'} and prim['material'] == 0,
            '只支持已核对的不透明单材质贴图')
    start = 28+length

    def locate(i, component, shape):
        acc = doc['accessors'][i]
        view = doc['bufferViews'][acc['bufferView']]
        require(acc['componentType'] == component and acc['type'] == shape and not acc.get('sparse')
                and 'byteStride' not in view and view['buffer'] == 0, '不支持的网格布局')
        size = acc['count'] * {'SCALAR': 4, 'VEC3': 12, 'VEC2': 8}[shape]
        begin = start+view.get('byteOffset', 0)+acc.get('byteOffset', 0)
        require(0 < size <= view['byteLength'] and start <= begin <= len(payload)-size, '网格范围异常')
        return acc['count'], begin

    count, offset = locate(prim['attributes']['POSITION'], 5126, 'VEC3')
    uv_count, uv = locate(prim['attributes']['TEXCOORD_0'], 5126, 'VEC2')
    _, indices = locate(prim['indices'], 5125, 'SCALAR')
    require(count == uv_count, '贴图坐标不匹配')
    images = []
    for name in ('baseColorTexture', 'metallicRoughnessTexture'):
        texture = pbr[name]
        require(texture.get('texCoord', 0) == 0, '贴图坐标组不匹配')
        img = doc['images'][doc['textures'][texture['index']]['source']]
        view = doc['bufferViews'][img['bufferView']]
        a = start+view.get('byteOffset', 0)
        images.append(hashlib.sha256(payload[a:a+view['byteLength']]).hexdigest())
    return dict(triangles=triangles, count=count, offset=offset, uv_offset=uv, index_offset=indices, images=images)


def exchange(source, factor, row, revision, placement):
    """Keep original binary geometry, UVs and images. Placement is recorded separately in C3."""
    n, = struct.unpack_from('<I', source, 12)
    doc = json.loads(source[20:20+n])
    doc['materials'][0]['pbrMetallicRoughness']['baseColorFactor'] = factor
    doc.setdefault('extras', {})['spacebuilder'] = dict(instance_id=row['id'], instance_revision=revision,
        placement=placement, fit=row['fit'], normalization=row['normalization'], frame='gltf-y-up')
    chunk = json.dumps(doc, separators=(',', ':'), allow_nan=False).encode()
    chunk += b' '*(-len(chunk) % 4)
    tail = source[20+n:]
    return struct.pack('<4sIIII', b'glTF', 2, 20+len(chunk)+len(tail), len(chunk), 0x4e4f534a)+chunk+tail


def linear(tint):
    require(isinstance(tint, str) and re.fullmatch('#[a-f0-9]{6}', tint), '无效色调')
    rgb = [int(tint[i:i+2], 16)/255 for i in (1, 3, 5)]
    return [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in rgb] + [1]


def target(row, values):
    require(isinstance(values, dict) and values.keys() == NEUTRAL.keys(), '调整字段不完整')
    for k in ('x', 'y', 'angle'):
        require(type(values[k]) is int and abs(values[k]) <= (180 if k == 'angle' else 1000),
                '请输入整数，水平每轴最多 1000 毫米，旋转最多 180 度')
    linear(values['tint'])
    matrix = copy.deepcopy(row['placement'])
    r = math.radians(values['angle'])
    c, s = math.cos(r), math.sin(r)
    for i in range(3):
        a, b = matrix[0][i], matrix[1][i]
        matrix[0][i], matrix[1][i] = c*a-s*b, s*a+c*b
    matrix[0][3] += values['x']/1000
    matrix[1][3] += values['y']/1000
    return matrix


def rectangle(bounds):
    (x, y, _), (u, v, _) = bounds
    return [(x, y), (u, y), (u, v), (x, v)]


def intersects(a, b):
    # A conservative horizontal envelope test. Touching edges are allowed.
    for poly in (a, b):
        for (x, y), (u, v) in zip(poly, poly[1:]+poly[:1]):
            length = math.hypot(x-u, y-v)
            if length < 1e-8:
                continue
            aa, bb = [[(i*(v-y)-j*(u-x))/length for i, j in p] for p in (a, b)]
            if max(aa) <= min(bb)+.00001 or max(bb) <= min(aa)+.00001:
                return False
    return True


def inside(center, polygon):
    x, y = center
    hit = False
    for (a, b), (u, v) in zip(polygon, polygon[1:] + polygon[:1]):
        if (b > y) != (v > y) and x < a + (y-b)*(u-a)/(v-b):
            hit = not hit
    return hit


def crosses(footprint, polygon):
    # Walls and floors can be concave. Test the actual boundary instead of its convex hull.
    return any(intersects(footprint, [a, b]) for a, b in zip(polygon, polygon[1:] + polygon[:1]) if a != b)


def check_space(data, row, values, changes):
    matrix = target(row, values)
    x, y = [line[3] for line in row['placement'][:2]]
    r = math.radians(values['angle'])
    c, s = math.cos(r), math.sin(r)
    footprint = [(matrix[0][3]+c*(a-x)-s*(b-y), matrix[1][3]+s*(a-x)+c*(b-y))
                 for a, b in rectangle(row['bounds'])]
    layout = data['layout']
    center = tuple(sum(axis)/4 for axis in zip(*footprint))
    require(inside(center, layout['floor']) and not crosses(footprint, layout['floor']), '目标范围超出楼板')
    for wall in layout['walls']:
        boundaries = [wall['points'], *wall.get('holes', [])]
        require(not any(crosses(footprint, p) for p in boundaries)
                and (not inside(center, wall['points']) or any(inside(center, p) for p in boundaries[1:])),
                '目标范围与草稿墙线重叠，请调整位置')
    for a, b in layout['glass']:
        require(not intersects(footprint, [a, b]), '目标范围跨过玻璃线')
    for item in data['rows']:
        if item['id'] == row['id']:
            continue
        other = changes.get(item['id'], item)['bounds']
        if other[0][2] >= row['bounds'][1][2] or other[1][2] <= row['bounds'][0][2]:
            continue
        require(not intersects(footprint, rectangle(other)), '目标范围与「'+item['label']+'」重叠')
    return matrix


def derive_receipt(task, row, result, model_hash):
    asset, = [pair for pair in task['assets'] if pair['assembly']['asset_id'] == row['asset']]
    c2, c3 = asset['task'], copy.deepcopy(asset['assembly'])
    instance, = c3['instances']
    require(instance['instance_id'] == row['id'] and instance['placement']['matrix'] == row['placement']
            and c3['normalization']['matrix'] == row['normalization']
            and instance['fit']['matrix'] == row['fit'] and c2['task_id'] == row['task']
            and any(src['sha256'] == row['sha'] for src in c3['source_files']), '实例依据已变化')
    revision = result['revision']
    instance['placement']['matrix'] = result['placement']
    instance['instance_revision'] = revision
    c3['receipt_id'] += '.edit-'+revision
    c3['user_review'] = dict(status='pending')
    for check in c3['checks']:
        if check['status'] in ('passed', 'failed'):
            check.update(status='not_checked', reason='实例位置或表面已调整，原检查保留在历史版本')
            for k in ('evidence_ref', 'method', 'measured', 'threshold', 'unit'):
                check.pop(k, None)
    c3['source_files'] = [dict(file_ref='scene.blend', sha256=model_hash, format='blend')]
    c3['outputs'] = []
    for fmt, purpose, sha in [('blend', 'editable_scene', model_hash), ('glb', 'runtime_exchange', result['sha'])]:
        c3['outputs'].append(dict(artifact_id='edit-'+fmt+'-'+revision, format=fmt, purpose=purpose,
                                  file_ref='scene.'+fmt, sha256=sha,
                                  derivation=dict(asset_revision=c3['asset_revision'], plan_ref=instance['plan_ref'])))
    errors = validate(task['plan'], c2, c3)
    require(not errors, '新实例记录未通过契约校验 '+str(errors[:2]))
    return c3


class Furniture(ProjectChanges):
    """One writer, append-only draft and publication events, independent immutable native attempts."""

    artifacts = [('scene.glb', 'sha'), ('assembly.json', 'record')]

    def check_draft(self, identity, values, changes):
        check_space(self.data, self.rows[identity], values, changes)
        require(values != changes.get(identity, {}).get('values', NEUTRAL), '调整与当前版相同')

    def __init__(self, review, store, blender, *, readonly=False):
        self.review = review
        self.directory = Path(store).resolve()
        self.blender = None if readonly else Path(blender).resolve()
        config = read_json(local(self.directory, 'binding.json'))
        snapshot = review.snapshot
        self.data = data = snapshot['data']
        require(config['version'] == 1 and config['review'] == snapshot['snapshot_sha256']
                and (readonly or self.blender.is_file()), '家具工程或 Blender 不匹配')
        self.base = digest(config)
        self.model = local(review.root, config['model'])
        self.original = snapshot['watch'][config['model']]
        require(self.model.suffix.lower() == '.blend', '需要原生副本')
        self.inputs = {config['model']}
        self.rows = {}
        by_id = indexed(data['rows'], 'id')
        items = indexed(data['library']['items'], 'key')
        bindings = indexed(config['instances'], 'id')
        batch_id, = {by_id[i]['batch'] for i in bindings}
        batch = data['batches'][batch_id]
        require(batch['sha'] == self.original and batch_id == len(data['batches'])-1
                and self.model != local(review.root, batch['model']), '仅可基于整屋原件同摘要副本')
        project = read_json(local(review.root, snapshot['project_ref']))
        task_ref = project['batches'][batch_id]['snapshot']+'/snapshot.json'
        self.inputs.update((task_ref, batch['model'], snapshot['project_ref']))
        source = load_snapshot(local(review.root, task_ref).parent)
        require(source['snapshot_sha256'] == batch['digest'], '整屋来源不符')
        self.task, = [t for t in source['tasks'] if t['workbench_task_id'] == batch['task']]
        require(self.task['plan']['coordinate_frame']['unit'] == 'm' and
                self.task['plan']['coordinate_frame']['up'] == 'Z', '仅支持米制 Z 向上工程')
        for identity, bind in bindings.items():
            row = by_id[identity]
            item, support = items[row['asset']], data['calibration']['contacts'][identity]
            require(item['state'] == 'reuse' and not item['historic'] and item['allowed'] and item['instances'] == [identity]
                    and item['sha'] == row['sha'] == snapshot['watch'][row['file']]
                    and support['mode'] == 'floor' and support['state'] == 'touch'
                    and support['hits'] == support['total'] >= 3, '需要已核对的单实例落地件')
            self.inputs.add(row['file'])
            self.rows[identity] = dict(row, host=support['host'], root=bind['root'], mesh=bind['mesh'])
        self.folder = self.directory/self.base
        if readonly:
            require(self.folder.is_dir(), '缺少版本目录')
        else:
            self.folder.mkdir(exist_ok=True)
        require(not self.folder.is_symlink(), '版本目录异常')
        self.verified = {}

    def model_rows(self):
        return self.rows.values()

    def media(self, sha):
        require(re.fullmatch('[a-f0-9]{64}', sha), '未知显示资源')
        for row in self.model_rows():
            if row['sha'] == sha:
                src = local(self.review.root, row['file'])
                break
        else:
            match = next((entry for entry in self.history()[2] if entry['sha'] == sha), None)
            require(match, '不属于当前版')
            src = local(self.folder, match['revision']+'/scene.glb')
        require(src.stat().st_size <= 48*1024**2, '模型超出单件上限')
        raw = src.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == sha and mesh_count(raw) > 0, '单件文件变化')
        return raw

    def apply(self, stack, draft):
        identity, values = draft['id'], draft['values']
        row = self.rows[identity]
        changes = {r['id']: r for r in stack}
        old = changes.get(identity, row)
        matrix = check_space(self.data, row, values, changes)
        source = self.verify(stack)
        require(shutil.disk_usage(self.folder).free > source.stat().st_size*1.3, '副本空间不足')
        revision = 'i'+secrets.token_hex(8)
        folder = self.folder/revision
        folder.mkdir()
        raw = self.media(row['sha'])
        record = dict(row, glb=str(local(self.review.root, row['file'])), **texture_source(raw))
        colour = linear(values['tint'])
        request = dict(revision=revision, source=str(source), row=record, target=matrix,
                       old=old['placement'], bounds=old['bounds'], colour=colour,
                       old_colour=linear(old.get('values', NEUTRAL)['tint']))
        measured = run_native(self.blender, folder, request, 'blender_furniture.py')
        binary = exchange(raw, colour, row, revision, measured['placement'])
        publish(folder/'scene.glb', binary)
        result = dict(id=identity, revision=revision, values=values, **measured,
                      sha=hashlib.sha256(binary).hexdigest(), model=file_hash(folder/'scene.blend'))
        receipt = derive_receipt(self.task, row, result, result['model'])
        publish(folder/'assembly.json', encoded(receipt))
        result['record'] = digest(receipt)
        self.verify(stack)
        self.verify([result], inputs=False)
        return result

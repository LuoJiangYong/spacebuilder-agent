"""Save a sealed W5 image as a room design reference in the local catalog."""
from datetime import datetime, timezone
import json
from urllib.parse import urlencode

from preview_delivery import HASH, copy_checked, sha, staged, task_binding, vector
from production_view import frame, rows, safe
from scene_edit import require, write
from workbench import digest, local, read_json


def room_query(task, room):
    return '?' + urlencode(dict(task=task, room=room))


def room_identity(binding, room):
    plan = binding['plan']
    return [plan['project_id'], plan['scene_id'], binding['task_id'], room]


class RoomReferences:
    def __init__(self, root, snapshot):
        self.root = root
        self.snapshot = snapshot

    def scope(self, task_id, room_id):
        task = next((item for item in self.snapshot['tasks'] if item['workbench_task_id'] == task_id), None)
        require(task and task['plan'] and room_id in task.get('space_ids', []), '房间不在所选任务范围内')
        room = next((item for item in task['plan']['spaces'] if item['space_id'] == room_id), None)
        require(room, '此工作台缺少对应房间')
        binding = task_binding(self.snapshot, task_id)
        # Keep Windows archive paths short. Readback checks the complete room identity.
        key = digest(room_identity(binding, room_id))[:24]
        return task, room, binding, local(self.root, '.room-references/' + key)

    def add(self, folder, delivery, manifest):
        require(delivery['kind'] == manifest['kind'] == 'atlas-chisel-result'
                and manifest['source'] == delivery['source'] and manifest['status'] == 'completed',
                '请选择已完成的 AtlasChisel 效果图')
        room_id = manifest['view']['room']
        task_id = delivery['binding']['task_id']
        _, _, binding, archive = self.scope(task_id, room_id)
        require(delivery['binding'] == binding, '交付与此房间的工作台来源不一致')
        receipt_ref = manifest['artifacts']['receipt']
        receipt_path = local(folder, receipt_ref)
        require(sha(receipt_path) == delivery['files'][receipt_ref], 'Atlas 回执摘要已变化')
        receipt = read_json(receipt_path)
        image = receipt['image']
        image_ref = manifest['artifacts']['image']
        require(receipt['task'] == 'atlasChisel' and receipt['completed'] is True
                and isinstance(receipt['operation_id'], str) and bool(receipt['operation_id'])
                and image['decode'] == 'passed' and image['ref'] == image_ref
                and image['sha256'] == delivery['files'][image_ref], '回执与原效果图不一致')
        source_image = local(folder, image_ref)
        suffix = source_image.suffix.lower()
        require(suffix in ('.jpg', '.png'), '房间参考需要 JPEG 或 PNG')
        camera = receipt['returned_camera']
        intrinsics, extrinsics = camera['intrinsics'], camera['extrinsics']
        require((intrinsics['width'], intrinsics['height']) == (image['width'], image['height'])
                and extrinsics['coordinateSystem'] == 'rub'
                and vector(extrinsics['position'], 3) and vector(extrinsics['quaternion'], 4)
                and vector([intrinsics[key] for key in ('fx', 'fy', 'cx', 'cy')], 4),
                'Atlas 返回相机与图像画幅不一致')
        record = dict(
            room_reference_version='1', binding=binding, room=room_id,
            delivery=dict(id=delivery['id'], digest=delivery['digest']),
            source={key: delivery['source'][key] for key in ('version', 'model_sha256')},
            view={key: manifest['view'][key] for key in ('id', 'label')},
            operation=dict(id=receipt['operation_id'], version=receipt.get('task_version')),
            camera=dict(intrinsics={key: intrinsics[key] for key in ('width', 'height', 'fx', 'fy', 'cx', 'cy')},
                        extrinsics={key: extrinsics[key] for key in ('coordinateSystem', 'position', 'quaternion')}),
            image=dict(ref='reference' + suffix, sha256=image['sha256'], width=image['width'], height=image['height']),
        )
        reference_id = delivery['digest']
        destination = local(archive, reference_id)
        if destination.exists():
            require(self.read(archive, reference_id, binding, room_id) == record and self.intact(destination, record),
                    '已登记的参考需要恢复经核对的原图')
        else:
            with staged(destination) as stage:
                copy_checked(source_image, stage/record['image']['ref'], expected=image['sha256'])
                write(stage/'reference.json', dict(record, digest=digest(record)))
        return room_query(task_id, room_id)

    def read(self, archive, reference_id, binding, room_id):
        require(HASH.fullmatch(reference_id), '房间参考编号无效')
        folder = local(archive, reference_id)
        record = read_json(local(folder, 'reference.json'))
        require(isinstance(record, dict), '房间参考记录格式无效')
        checksum = record.pop('digest', None)
        require(checksum == digest(record) and record['room_reference_version'] == '1'
                and record['delivery']['digest'] == reference_id
                and room_identity(record['binding'], record['room']) == room_identity(binding, room_id)
                and record['image']['ref'] in ('reference.jpg', 'reference.png'), '房间参考记录已变化')
        return record

    @staticmethod
    def intact(folder, record):
        image = record['image']
        try:
            return sha(local(folder, image['ref'])) == image['sha256']
        except (OSError, ValueError):
            return False

    def member(self, task_id, room_id, reference_id):
        _, _, binding, archive = self.scope(task_id, room_id)
        record = self.read(archive, reference_id, binding, room_id)
        image = record['image']
        return local(archive, reference_id), dict(files={image['ref']: image['sha256']}), image['ref']

    def page(self, task_id, room_id, input_health, native_state, native_source_changed):
        task, room, binding, archive = self.scope(task_id, room_id)
        changed_inputs = any(input_health['files'][ref]['status'] != 'unchanged' for ref in task['input_refs'])
        query = room_query(task_id, room_id)
        sections = []
        entries = sorted(archive.iterdir()) if archive.is_dir() else []
        for entry in entries:
            if not HASH.fullmatch(entry.name):
                continue
            try:
                record = self.read(archive, entry.name, binding, room_id)
                source = record['source']
                historical = (changed_inputs or native_source_changed or record['binding'] != binding
                              or native_state is not None and source['version'] != native_state['revision'])
                status = '历史来源' if historical else '当前来源' if native_state else '原生版本待核对'
                sections.append(reference_card(entry, record, status, query))
            except (OSError, ValueError, TypeError, KeyError):
                sections.append('<section class="panel"><p class="notice error">房间参考记录已变化或缺失。</p></section>')
        content = ''.join(sections) or '<section class="panel"><p>这个房间还没有方案参考。</p></section>'
        navigation = '<p><a href="../deliveries/">质量与交付</a></p>'
        return frame(navigation + content, room['label'], title='房间方案参考', image_files=True, refresh=query)


def reference_card(folder, record, status, query):
    view, image, operation = record['view'], record['image'], record['operation']
    details = rows([
        ('来源状态', status), ('原生版本', record['source']['version']),
        ('Atlas 操作', operation['id']), ('任务版本', operation['version'] or '未记录'),
        ('图像画幅', f'{image["width"]} × {image["height"]}'), ('图像 SHA-256', image['sha256']),
    ])
    if RoomReferences.intact(folder, record):
        image_url = safe(query + '&' + urlencode(dict(image=record['delivery']['digest'])))
        preview = f'<figure><a href="{image_url}"><img src="{image_url}" alt="{safe(view["label"])}"></a></figure>'
    else:
        preview = '<p class="notice error" role="status">参考图缺失或摘要不符。恢复原图后刷新。</p>'
    camera = safe(json.dumps(record['camera'], ensure_ascii=False, indent=2))
    return (f'<section class="panel"><h2>{safe(view["label"])}</h2>{preview}{details}'
            f'<details><summary>查看 Atlas 返回机位</summary><pre>{camera}</pre></details></section>')

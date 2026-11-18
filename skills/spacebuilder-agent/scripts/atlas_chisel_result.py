"""Verify one downloaded AtlasChisel result and seal it for local W5 review."""
import argparse
from copy import deepcopy
import json
from math import acos, degrees, dist, sqrt
from pathlib import Path
import shutil
import subprocess
import sys

from atlas_chisel_input import DEPTH_ASSET, HEIGHT, WIDTH, ffmpeg_bytes
from preview_delivery import LIMIT, copy_checked, open_package, seal_package, sha, staged, vector
from scene_edit import require, write
from workbench import ASSETS, local, read_json


def camera_delta(target, returned):
    first, second = target['intrinsics'], returned['intrinsics']
    require((first['width'], first['height']) == (WIDTH, HEIGHT)
            and (second['width'], second['height']) == (WIDTH, HEIGHT), '相机画幅与目标不一致')
    names = ('fx', 'fy', 'cx', 'cy')
    for intrinsics in (first, second):
        require(vector([intrinsics[k] for k in names], 4)
                and min(intrinsics['fx'], intrinsics['fy']) > 0, '无效相机内参')
    a, b = target['extrinsics'], returned['extrinsics']
    for pose in (a, b):
        require(pose['coordinateSystem'] == 'rub' and vector(pose['position'], 3)
                and vector(pose['quaternion'], 4), '缺少有效的 RUB 相机位姿')
    qa, qb = a['quaternion'], b['quaternion']
    norm_a, norm_b = (sqrt(sum(value*value for value in q)) for q in (qa, qb))
    require(abs(norm_a-1) < 1e-4 and abs(norm_b-1) < 1e-4, '相机四元数须为单位长度')
    dot = abs(sum(x*y for x, y in zip(qa, qb)) / (norm_a*norm_b))
    rotation = degrees(2*acos(min(1., dot)))  # Both signs describe the same rotation.
    position = dist(a['position'], b['position'])
    pixels = max(abs(first[k]-second[k]) for k in names)
    status = 'matched' if pixels <= .01 and position <= 1e-5 and rotation <= .001 else 'different'
    return dict(status=status, max_intrinsic_delta_px=pixels, position_delta_m=position, rotation_delta_deg=rotation)


def prepared_bundle(folder):
    record = open_package(folder)
    require(record['kind'] == 'atlas-chisel-input', '请选择已封存的 AtlasChisel 准备包')
    manifest = local(folder, 'manifest.json')
    require(sha(manifest) == record['files']['manifest.json'], '准备包的清单摘要已变化')
    public = read_json(manifest)
    require(public['kind'] == record['kind'] and public['source'] == record['source']
            and public['status'] == 'prepared', '准备包的状态或来源发生变化')
    for ref in public['artifacts'].values():
        require(sha(local(folder, ref)) == record['files'][ref], '准备包的文件摘要已变化: '+ref)
    return record, public


def result_frame(operation, expected_id):
    require(operation.get('id') == expected_id and operation['metadata']['task'] == 'atlasChisel'
            and operation.get('done') is True and operation.get('error') is None,
            '缺少原 AtlasChisel 操作的成功终态')
    frames = operation['response']['frames']
    require(len(frames) == 1 and frames[0].get('depth') is None
            and frames[0].get('maskAsset') is None, '实际结果与单张 RGB 范围不一致')
    frame = frames[0]
    require(isinstance(frame['imageAsset']['assetId'], str) and frame['imageAsset']['assetId'],
            '实际结果缺少生成图的资产 ID')
    return frame


def operation_evidence(prepared, run, download, record, public):
    refs = public['artifacts']
    intent = read_json(run/'intent.json')
    binding = read_json(run/'request-binding.json')
    request_path = run/'request.json'
    exr_sha = record['files'][refs['depth']]
    template_sha = record['files'][refs['request']]
    require(intent['task'] == 'atlasChisel' and intent['output_images'] == 1
            and intent['preparation_digest'] == record['digest'] and intent['template_sha256'] == template_sha
            and intent['exr_sha256'] == binding['exr_sha256'] == exr_sha
            and intent['idem'] == binding['idem'] and sha(request_path) == binding['request_sha256'],
            '实际请求未绑定已批准的准备包')
    request = read_json(request_path)
    frozen = deepcopy(request)
    depth = frozen['targetFrames'][0]['depth']['depthAsset']
    require(depth['assetId'] == binding['depth_asset'] == read_json(run/'upload.stdout.json')['id']
            and depth['assetId'], '深度上传回执与实际请求不一致')
    depth['assetId'] = DEPTH_ASSET
    require(frozen == read_json(local(prepared, refs['request'])), '实际请求的相机或生成参数与准备包不同')

    op = read_json(run/'operation-final.json')
    op_id = read_json(run/'operation-id.json')['id']
    require(read_json(run/'submit.stdout.json')['id'] == op_id, '终态未绑定原提交')
    frame = result_frame(op, op_id)
    returned = result_frame(read_json(download/'operation.json'), op_id)
    image_asset = frame['imageAsset']['assetId']
    require(returned['imageAsset']['assetId'] == image_asset and returned['camera'] == frame['camera'],
            '下载记录与终态的图像或相机不一致')
    ref = Path(returned['imageAsset']['path'])
    if ref.is_absolute():
        require(ref.is_relative_to(download.resolve()), '下载记录指向结果目录外')
        ref = ref.relative_to(download.resolve())
    image = local(download, ref.as_posix())
    require(image.is_file(), '缺少下载的生成图')
    receipt = dict(task='atlasChisel', operation_id=op_id, task_version=op['metadata'].get('taskVersion'),
                   input_asset_id=binding['depth_asset'], output_asset_id=image_asset,
                   source_preparation_digest=record['digest'], request_sha256=binding['request_sha256'],
                   depth_sha256=exr_sha, camera=camera_delta(request['targetFrames'][0]['camera'], frame['camera']),
                   returned_camera=frame['camera'], completed=True)
    return image, receipt


def decode_image(image, ffmpeg, ffprobe):
    require(0 < image.stat().st_size <= LIMIT, '成图为空或超出交付包的单文件上限')
    version = sha(image)
    probe = subprocess.run([str(ffprobe), '-v', 'error', '-select_streams', 'v',
                            '-show_entries', 'stream=codec_name,width,height', '-of', 'json', str(image)],
                           capture_output=True, timeout=45)
    require(probe.returncode == 0, '成图格式无法读取')
    streams = json.loads(probe.stdout)['streams']
    require(len(streams) == 1 and (streams[0]['width'], streams[0]['height']) == (WIDTH, HEIGHT),
            '实际成图画幅与目标不一致')
    codec = streams[0]['codec_name']
    require(codec in ('png', 'mjpeg'), '成图应为 PNG 或 JPEG')
    decoded = ffmpeg_bytes(ffmpeg, ['-xerror', '-i', str(image), '-frames:v', '2', '-pix_fmt', 'rgb24',
                                    '-threads:v', '1', '-f', 'rawvideo', 'pipe:1'])
    require(len(decoded) == WIDTH*HEIGHT*3 and sha(image) == version, '成图单帧解码或摘要检查失败')
    name = 'atlas-image.' + ('png' if codec == 'png' else 'jpg')
    return dict(ref=name, width=WIDTH, height=HEIGHT, sha256=version, decode='passed'), decoded


def image_evidence(image, ffmpeg, ffprobe):
    return decode_image(image, ffmpeg, ffprobe)[0]


def observations(path):
    if path is None:
        return []
    rows = read_json(path)
    require(isinstance(rows, list) and 0 < len(rows) <= 12, '请提供 1 至 12 项画面对照观察')
    for row in rows:
        require(set(row) == {'label', 'status', 'note'} and row['status'] in ('passed', 'review', 'not_visible')
                and isinstance(row['label'], str) and 0 < len(row['label']) <= 40
                and isinstance(row['note'], str) and 0 < len(row['note']) <= 500, '画面对照观察无效')
    return rows


def package_result(prepared, run, download, output, review, ffmpeg='ffmpeg', ffprobe='ffprobe'):
    record, public = prepared_bundle(prepared)
    image, receipt = operation_evidence(prepared, run, download, record, public)
    photo, visual = image_evidence(image, ffmpeg, ffprobe), observations(review)
    refs = dict(public['artifacts'], image=photo['ref'], receipt='atlas-receipt.json')
    source = dict(record['source'], provider='AtlasChisel')
    result = dict(public, kind='atlas-chisel-result', label='AtlasChisel 单图 · '+public['view']['label'],
                  source=source, status='completed', artifacts=refs, camera=receipt['camera'],
                  preparation_digest=record['digest'], visual=visual)
    with staged(output) as stage:
        for ref in public['artifacts'].values():
            copy_checked(local(prepared, ref), stage/ref, expected=record['files'][ref])
        copy_checked(image, stage/photo['ref'], expected=photo['sha256'])
        write(stage/refs['receipt'], dict(receipt, image=photo, visual=visual))
        ui = ASSETS/'delivery'
        shutil.copyfile(ui/'atlas-chisel-input.html', stage/'index.html')
        for member in ('atlas-chisel-input.js', 'common.js', 'style.css'):
            shutil.copyfile(ui/member, stage/member)
        return seal_package(stage, output, record['binding'], result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('prepared', 'run', 'download', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--review', type=Path)
    parser.add_argument('--ffmpeg', default='ffmpeg')
    parser.add_argument('--ffprobe', default='ffprobe')
    args = parser.parse_args()
    try:
        result = package_result(args.prepared.resolve(), args.run.resolve(), args.download.resolve(),
                                args.output.resolve(), args.review, args.ffmpeg, args.ffprobe)
        print(f'{result["id"]} {result["digest"]}')
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.TimeoutExpired) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

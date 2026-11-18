"""Verify and encode one approved Atlas RGBD short shot for W6."""
import argparse
from copy import deepcopy
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from atlas_chisel_input import HEIGHT, WIDTH
from atlas_chisel_result import camera_delta, decode_image, observations, prepared_bundle
from preview_delivery import copy_checked, seal_package, sha, staged
from render_walkthrough import process, verify_media
from scene_edit import require, write
from workbench import ASSETS, local, read_json


PLAN = dict(frames=48, fps=24, recipe=dict(width=WIDTH, height=HEIGHT))


def shot_request(prepared, run):
    record, public = prepared_bundle(prepared)
    intent = read_json(run/'intent.json')
    report_path, template_path, cameras_path = (run/name for name in
        ('preflight-report.json', 'request-template.json', 'target-cameras.json'))
    report, template, cameras = (read_json(path) for path in (report_path, template_path, cameras_path))
    source = dict(revision=report['source_version'], model_sha256=report['source_model_sha256'])
    require(intent['task'] == 'atlasGenerate' and intent['frames'] == report['frames'] == PLAN['frames']
            and intent['fps'] == report['fps'] == PLAN['fps'] and report['seconds'] == 2
            and intent['binding'] == record['binding'] and intent['source'] == source
            and intent['preparation_digest'] == report['first_preparation'] == record['digest']
            and source['revision'] == record['source']['version']
            and source['model_sha256'] == record['source']['model_sha256'], '短镜头未绑定原生来源与已验准备包')
    require(sha(report_path) == intent['preflight_sha256'] and sha(template_path) == intent['template_sha256']
            and sha(cameras_path) == intent['cameras_sha256'] == report['target_cameras_sha256']
            and report['minimum_clearance_m'] >= report['clearance_required_m'] >= .2
            and report['wall_crossing'] == 'blocked', '短镜头的冻结轨迹或净空依据变化')
    require(set(template) == {'contextFrames', 'targetCameras', 'prompt', 'enhancePrompt', 'returnDepth'}
            and len(template['contextFrames']) == 2 and len(cameras) == PLAN['frames']
            and template['targetCameras'] == cameras and template['enhancePrompt'] is False
            and template['returnDepth'] is False and template['contextFrames'][0]['camera'] == cameras[0]
            and template['contextFrames'][1]['camera'] == cameras[-1]
            and read_json(local(prepared, public['artifacts']['camera'])) == cameras[0],
            '实际范围为两组 RGBD 和按序的 48 个目标机位')

    request_path = run/'request.json'
    binding = read_json(run/'request-binding.json')
    require(intent['idem'] == binding['idem'] and sha(request_path) == binding['request_sha256'],
            '实际请求未绑定原提交')
    uploads = read_json(run/'input-assets.json')
    expected = dict(context1_rgb=record['files'][public['artifacts']['rgb']],
                    context1_depth=record['files'][public['artifacts']['depth']],
                    context2_rgb=report['context2']['rgb']['sha256'],
                    context2_depth=report['context2']['depth']['sha256'])
    require(set(uploads) == set(expected) and expected == intent['approved_inputs'], '输入资产没有绑定获准的字节')
    wire = deepcopy(template)
    for i, context in enumerate(wire['contextFrames'], 1):
        for asset, role, mime, reused in (
            (context['imageAsset'], f'context{i}_rgb', 'image/png', False),
            (context['depth']['depthAsset'], f'context{i}_depth', 'image/x-exr', i == 1),
        ):
            asset_id = uploads[role]['id']
            require(isinstance(asset_id, str) and asset_id and uploads[role]['state'] == 'READY'
                    and uploads[role]['mime'] == mime and uploads[role]['reused'] is reused
                    and uploads[role]['sha256'] == expected[role], '素材回执与冻结 RGBD 不一致')
            asset['assetId'] = asset_id
    require(wire == read_json(request_path), '实际请求更改了相机、提示词或其他冻结参数')
    return record, public, report, cameras, uploads, binding['request_sha256']


def successful_frames(operation, op_id):
    metadata = operation['metadata']
    require(operation['id'] == op_id and operation['done'] is True and operation.get('error') is None
            and metadata['task'] == 'atlasGenerate' and metadata['state'] == 'SUCCEEDED',
            '缺少原 atlasGenerate 操作的成功终态')
    frames = operation['response']['frames']
    require(len(frames) == PLAN['frames'] and all(row.get('depth') is None and row.get('maskAsset') is None
            for row in frames), '操作没有返回完整的 48 张 RGB 帧')
    return frames


def ordered_download(operation, downloaded, inventory, folder, cameras):
    op_id = operation['id']
    require(inventory['operation_id'] == op_id and len(inventory['files']) == PLAN['frames'],
            '原下载目录缺少完整的帧摘要')
    terminal = successful_frames(operation, op_id)
    actual = successful_frames(downloaded, op_id)
    for index, (target, remote, saved) in enumerate(zip(cameras, terminal, actual, strict=True)):
        asset_id = remote['imageAsset']['assetId']
        require(isinstance(asset_id, str) and asset_id and saved['imageAsset']['assetId'] == asset_id
                and saved['camera'] == remote['camera'], '下载帧的资产 ID 或机位与原操作不一致')
        delta = camera_delta(target, saved['camera'])
        require(delta['status'] == 'matched', f'第 {index+1} 帧的返回机位超出公差')
        ref = saved['imageAsset']['path']
        match = re.fullmatch(r'frames_(\d+)_image\.(?:jpg|jpeg|png)', ref, re.I)
        require(match and int(match[1]) == index and ref in inventory['files'], '下载帧名与响应顺序不一致')
        yield local(folder, ref), dict(frame=index+1, asset_id=asset_id, camera=saved['camera'],
                                     delta=delta, sha256=inventory['files'][ref])


def media_from_frames(frames, stage, scratch, ffmpeg, ffprobe):
    raw = scratch/'ordered.rgb'
    samples, sequence = [], []
    with raw.open('wb') as stream:
        for path, row in frames:
            image, pixels = decode_image(path, ffmpeg, ffprobe)
            require(image['sha256'] == row['sha256'], f'第 {row["frame"]} 帧的下载字节已改变')
            stream.write(pixels)
            sequence.append(row)
            if row['frame'] in (1, 24, 48):
                ref = f'samples/frame-{row["frame"]:04d}' + Path(image['ref']).suffix
                copy_checked(path, stage/ref, row['sha256'])
                samples.append(dict(ref=ref, pose=dict(frame=row['frame'])))
    movie = stage/'walkthrough.mp4'
    process([ffmpeg, '-nostdin', '-v', 'error', '-n', '-f', 'rawvideo', '-pixel_format', 'rgb24',
             '-video_size', f'{WIDTH}x{HEIGHT}', '-framerate', PLAN['fps'], '-i', raw,
             '-frames:v', PLAN['frames'], '-an', '-c:v', 'libx264', '-threads:v', 2, '-crf', 18,
             '-pix_fmt', 'yuv420p', '-movflags', '+faststart', movie], scratch, 'encode.log')
    return dict(ref=movie.name, **verify_media(movie, PLAN, scratch, ffmpeg, ffprobe)), samples, sequence


def package_result(prepared, run, download, output, review=None, ffmpeg='ffmpeg', ffprobe='ffprobe'):
    record, public, report, cameras, uploads, request_sha = shot_request(prepared, run)
    op_id = read_json(run/'operation-id.json')['id']
    operation = read_json(run/'operation-final.json')
    inventory = read_json(download/'download-inventory.json')
    require(op_id == operation['id'] == read_json(run/'submit.stdout.json')['id']
            and inventory['operation_sha256'] == sha(download/'operation.json'), '下载回执未绑定原提交')
    downloaded = read_json(download/'operation.json')
    frames = ordered_download(operation, downloaded, inventory, download, cameras)
    visual = observations(review)
    with staged(output) as stage, TemporaryDirectory(dir=stage.parent) as temp:
        media, samples, sequence = media_from_frames(frames, stage, Path(temp), ffmpeg, ffprobe)
        op = dict(id=op_id, task='atlasGenerate', version=operation['metadata']['taskVersion'],
                  state='SUCCEEDED', request_sha256=request_sha)
        source = dict(provider='World Labs Atlas · atlasGenerate', version=record['source']['version'],
                      model_sha256=record['source']['model_sha256'])
        route = {key: report[key] for key in ('path_m', 'minimum_clearance_m', 'clearance_required_m',
                                             'wall_crossing', 'minimum_context_support', 'eye_from', 'eye_to')}
        keys = ('max_intrinsic_delta_px', 'position_delta_m', 'rotation_delta_deg')
        camera = {key: max(row['delta'][key] for row in sequence) for key in keys}
        proof = dict(operation=op, source=source, preparation_digest=record['digest'], media=media,
                     input_assets=uploads, route=route, target_cameras=cameras, frames=sequence,
                     camera_delta=camera, visual=visual)
        write(stage/'evidence.json', proof)
        ui = ASSETS/'delivery'
        shutil.copyfile(ui/'walkthrough.html', stage/'index.html')
        for name in ('walkthrough.js', 'style.css', 'common.js'):
            shutil.copyfile(ui/name, stage/name)
        manifest = dict(kind='atlas-walkthrough', label='Atlas 短镜头 · '+public['view']['label'], source=source,
                        room=public['view']['room'], operation=op, media=media, route=route, samples=samples,
                        matched_cameras=len(sequence), visual=visual, evidence='evidence.json')
        return seal_package(stage, output, record['binding'], manifest)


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

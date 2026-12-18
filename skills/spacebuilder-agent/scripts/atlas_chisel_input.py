"""Prepare one reviewed Blender view for AtlasChisel and publish a local review package."""
import argparse
from array import array
from math import isfinite
from pathlib import Path
import shutil
import subprocess
import sys

from preview_delivery import copy_checked, seal_package, sha, staged
from render_stills import Stills, image_record
from scene_edit import native, require, write
from workbench import ASSETS, local, read_json


WIDTH, HEIGHT = 1280, 720
DEPTH_ASSET = 'REPLACE_WITH_UPLOADED_DEPTH_ASSET_ID'


def ffmpeg_bytes(ffmpeg, args, data=None):
    result = subprocess.run([str(ffmpeg), '-hide_banner', '-loglevel', 'error', '-nostdin', *args],
                            input=data, capture_output=True, timeout=90)
    require(result.returncode == 0, 'FFmpeg: ' + result.stderr.decode('utf-8', 'replace')[-900:])
    return result.stdout


def depth_assets(attempt, ffmpeg):
    raw = (attempt/'depth.f32le').read_bytes()
    require(len(raw) == WIDTH*HEIGHT*4, '深度帧字节数与相机尺寸不一致')
    values = array('f')
    values.frombytes(raw)
    if sys.byteorder == 'big':
        values.byteswap()
    require(all(isfinite(value) and value >= 0 for value in values), '深度含无效读数')
    surfaces = [z for z in values if z > 0]
    require(surfaces, '深度图没有可见几何')
    near, far = min(surfaces), max(surfaces)
    dims = f'{WIDTH}x{HEIGHT}'
    exr, preview = attempt/'depth.exr', attempt/'depth-preview.png'
    ffmpeg_bytes(ffmpeg, ['-n', '-f', 'rawvideo', '-pixel_format', 'grayf32le', '-video_size', dims,
                        '-i', 'pipe:0', '-frames:v', '1', '-c:v', 'exr', '-format', 'float',
                        '-compression', 'zip16', '-threads:v', '1', '-update', '1', str(exr)], raw)
    exr_sha = sha(exr)
    decoded = ffmpeg_bytes(ffmpeg, ['-i', str(exr), '-frames:v', '1', '-pix_fmt', 'grayf32le',
                                  '-threads:v', '1', '-f', 'rawvideo', 'pipe:1'])
    require(decoded == raw and sha(exr) == exr_sha, 'EXR 全量解码与源深度像素不一致')
    span = far-near or 1
    shades = bytes(0 if z == 0 else max(1, min(255, round(255-254*(z-near)/span))) for z in values)
    ffmpeg_bytes(ffmpeg, ['-n', '-f', 'rawvideo', '-pixel_format', 'gray', '-video_size', dims,
                        '-i', 'pipe:0', '-frames:v', '1', '-threads:v', '1', '-update', '1', str(preview)], shades)
    picture = image_record(attempt, dict(ref=preview.name, width=WIDTH, height=HEIGHT))
    return (dict(width=WIDTH, height=HEIGHT, near_m=near, far_m=far, surface_pixels=len(surfaces),
                 no_surface_pixels=WIDTH*HEIGHT-len(surfaces), encoding='float32 single-channel EXR',
                 values='planar_m', origin='top_left', round_trip='pixel_exact'),
            {exr.name: exr_sha, preview.name: picture['sha256']})


def request_template(camera, prompt):
    return dict(targetFrames=[dict(camera=camera, depth=dict(depthAsset=dict(assetId=DEPTH_ASSET)))],
                contextFrames=[], prompt=prompt, enhancePrompt=False, returnDepth=False)


def prepare(stills_folder, view_id, attempt, output, blender, ffmpeg, prompt):
    run = Stills(stills_folder)
    require(not run.project, '当前深度交接仅支持单任务静帧')
    finished = run.receipt('final')
    require(finished and view_id in finished['selected'], '请使用已有正式静帧的机位')
    require(0 < len(prompt.strip()) <= 5000, '请提供 1 至 5000 字符的成图描述')
    require(not Path(output).exists(), '交付目录已存在，请使用新目录')
    state, model = run.active(blender)
    old_recipe = run.plan['recipe']
    lock = read_json(ASSETS/'blender-lock.json')
    version = dict(version=lock['version'], build=lock['build'])
    result = native(blender, model, state['config'], 'chisel-input', attempt, worker='blender_chisel_input.py',
                    timeout=240, expected=state['native'], view=run.known[view_id], blender_lock=version,
                    recipe=dict(old_recipe, width=WIDTH, height=HEIGHT),
                    source_aspect=old_recipe['width']/old_recipe['height'])
    intrinsics = result['camera']['intrinsics']
    require(result['geometry'] == 'matched' and result['blender'] == version
            and intrinsics['width'] == WIDTH and intrinsics['height'] == HEIGHT
            and result['framing']['status'] == 'passed', '后台输出缺少锁定来源或投影检查')
    records, depth_files = depth_assets(attempt, ffmpeg)
    photo = image_record(attempt, result['preview'])
    require(photo['width'] == WIDTH and photo['height'] == HEIGHT, '同机位参考图与深度画幅不同')
    run.active(blender)
    view = run.known[view_id]
    frozen = run.definition['source']
    source = dict(provider='Blender', version=frozen['revision'], model_sha256=frozen['sha256'],
                  still_sha256=finished['views'][view_id]['image']['sha256'])
    artifacts = dict(depth='depth.exr', preview='depth-preview.png', rgb='blender-reference.png',
                     camera='camera.json', request='request-template.json', evidence='checks.json')
    public = dict(kind='atlas-chisel-input', label='AtlasChisel 单机位准备 · '+view['label'],
                  source=source, view=dict(id=view_id, room=view['room'], label=view['label']),
                  depth=records, status='prepared', artifacts=artifacts)
    with staged(output) as stage:
        for member, checksum in depth_files.items():
            copy_checked(local(attempt, member), stage/member, expected=checksum)
        copy_checked(local(attempt, photo['ref']), stage/artifacts['rgb'], expected=photo['sha256'])
        write(stage/artifacts['camera'], result['camera'])
        write(stage/artifacts['request'], request_template(result['camera'], prompt.strip()))
        write(stage/artifacts['evidence'], dict(projection=result['probes'], framing=result['framing'],
                                              blender=result['blender'], contacts=result['contacts'],
                                              sensor_width_mm=result['sensor_width_mm'], depth=records))
        ui = ASSETS/'delivery'
        shutil.copyfile(ui/'atlas-chisel-input.html', stage/'index.html')
        for member in ('atlas-chisel-input.js', 'common.js', 'style.css'):
            shutil.copyfile(ui/member, stage/member)
        return seal_package(stage, output, run.definition['binding'], public)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stills_folder', type=Path)
    parser.add_argument('view')
    parser.add_argument('attempt', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--ffmpeg', default='ffmpeg')
    parser.add_argument('--prompt-file', required=True, type=Path)
    args = parser.parse_args()
    try:
        record = prepare(args.stills_folder, args.view, args.attempt.resolve(), args.output.resolve(),
                         args.blender.resolve(), args.ffmpeg, args.prompt_file.read_text(encoding='utf-8'))
        print(f'{record["id"]} {record["digest"]}')
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

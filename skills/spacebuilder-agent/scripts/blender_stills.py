"""Render and recheck a frozen native composition in background Blender."""
from array import array
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_instances import capture, match_frozen_capture, mesh, require, surface_snap


def diagnostics(camera, view, objects):
    scene = bpy.context.scene
    result = {}
    bpy.context.view_layer.update()
    for iid in view['subjects']:
        obj = objects[iid]
        require(not obj.hide_render, '指定主体在源中隐藏: ' + iid)
        vertices, _, _ = mesh(obj)
        require(vertices, '指定主体缺少几何: ' + iid)
        px = [world_to_camera_view(scene, camera, obj.matrix_world @ point) for point in vertices]
        lo = [min(point[axis] for point in px) for axis in range(3)]
        hi = [max(point[axis] for point in px) for axis in range(3)]
        margin = view['margin']
        inside = (lo[2] > camera.data.clip_start and hi[2] < camera.data.clip_end and
                  min(lo[:2]) >= margin and max(hi[:2]) <= 1-margin)
        result[iid] = dict(bounds=[lo, hi], vertices=len(vertices), inside=inside)
    return dict(status='passed' if all(row['inside'] for row in result.values()) else 'cropped', subjects=result)


def aim(obj, eye, target):
    obj.location = eye
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z', 'Y').to_euler()


def rig(scene, recipe):
    camera_data = bpy.data.cameras.new('Spacebuilder still camera')
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_data.sensor_width = 36
    camera_data.sensor_fit = 'HORIZONTAL'
    camera_data.clip_start, camera_data.clip_end = .02, 200
    camera_data.dof.use_dof = False
    scene.world = bpy.data.worlds.new('Spacebuilder still world')
    scene.world.use_nodes = True
    node = scene.world.node_tree.nodes.get('Background')
    node.inputs['Color'].default_value = (.82, .89, 1.0, 1.0)
    node.inputs['Strength'].default_value = recipe['world_strength']
    lights = []
    for spec in recipe['lights']:
        data = bpy.data.lights.new('Spacebuilder soft area', 'AREA')
        data.shape = 'DISK'
        data.energy, data.size, data.color = spec['power_w'], spec['size_m'], spec['colour']
        obj = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(obj)
        aim(obj, spec['eye'], spec['target'])
        lights.append(obj.name)
    return camera, lights


def configure(scene, recipe):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.seed = recipe['seed']
    scene.cycles.use_animated_seed = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 6
    scene.render.resolution_x, scene.render.resolution_y = recipe['width'], recipe['height']
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.use_border = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1


def render(scene, path, percent, samples):
    scene.render.resolution_percentage = percent
    scene.cycles.samples = samples
    scene.render.filepath = str(path)
    begin = time.monotonic()
    require(bpy.ops.render.render(write_still=True) == {'FINISHED'} and path.is_file(), '渲染未产出图像')
    elapsed = round(time.monotonic() - begin, 3)
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        require((width,height)==(scene.render.resolution_x*percent//100,scene.render.resolution_y*percent//100),
                '离线图像分辨率不匹配')
        pixels = array('f', [0]) * len(image.pixels)
        image.pixels.foreach_get(pixels)
        require(len(pixels)==width*height*4, '离线图像像素不完整')
        sampled = [sum(pixels[index:index+3])/3 for index in range(0,len(pixels),508)]
        require(max(sampled)-min(sampled) > .015, '离线图像没有有效亮度变化')
        return dict(ref=path.name, width=width, height=height, samples=samples,
                    pixel_sha256=sha256(pixels.tobytes()).hexdigest(), seconds=elapsed,
                    mean_luminance=round(sum(sampled)/len(sampled), 6))
    finally:
        bpy.data.images.remove(image)


def contact_evidence(config):
    surfaces = {row['surface_id']: row for row in config['surfaces']}
    result = []
    for row in config['instances']:
        obj = bpy.data.objects[row['object_name']]
        geometry = bpy.data.objects[row.get('mesh_name',row['object_name'])]
        support = row.get('support')
        if support is None:
            result.append(dict(instance_id=row['instance_id'], status='not_checked'))
            continue
        contact = surface_snap(obj,surfaces[support],apply=False,geometry=geometry)
        require(contact['status']=='passed', '原生接触复核失败: '+row['instance_id'])
        result.append(dict(instance_id=row['instance_id'], **contact))
    return result


def main():
    path = Path(sys.argv[sys.argv.index('--')+1])
    request = json.loads(path.read_text(encoding='utf-8'))
    config, recipe = request['config'], request['recipe']
    output = Path(request['output'])
    phase = request['action']
    before = capture(config)
    compatibility = match_frozen_capture(before, request['expected'])
    require(compatibility, '渲染读取的原生几何、材质、实例或坐标不匹配')
    contacts = contact_evidence(config)
    objects = {row['instance_id']: bpy.data.objects[row.get('mesh_name',row['object_name'])] for row in config['instances']}
    scene = bpy.context.scene
    configure(scene, recipe)
    camera, placed_lights = rig(scene, recipe)
    layer = bpy.context.view_layer
    neutral = bpy.data.materials.new('Spacebuilder framing material')
    neutral.diffuse_color = (.55,.55,.55,1)
    neutral.use_nodes = True
    shader = neutral.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (.55,.55,.55,1)
    shader.inputs['Roughness'].default_value = .8
    rows = {}
    scene.render.resolution_percentage = 100
    for view in request['views']:
        aim(camera, view['eye'], view['target'])
        camera.data.lens = view['lens_mm']
        frame = diagnostics(camera, view, objects)
        entry = dict(framing=frame)
        stem = view['id']
        if phase == 'sample':
            layer.material_override = neutral
            try:
                entry['diagnostic'] = render(scene, output/(stem+'-diagnostic.png'), 28, 4)
            finally:
                layer.material_override = None
            if frame['status']=='passed':
                entry['sample'] = render(scene, output/(stem+'-sample.png'), 35, 8)
        else:
            require(frame['status']=='passed', '正式出图构图复核失败: '+stem)
            entry['image'] = render(scene, output/(stem+'.png'), 100, recipe['samples'])
        rows[stem] = entry
    after = capture(config)
    after['objects'] = {key: value for key,value in after['objects'].items() if key not in [camera.name,*placed_lights]}
    require(after==before, '临时布光或渲染改变了原生几何、材质或实例状态')
    version = bpy.app.build_hash.decode('ascii', errors='replace')
    settings = dict(engine='Cycles', device='CPU', transform='AgX', look='None', bounces=6,
                    denoise=True, threads=6, blender=bpy.app.version_string, build=version,
                    frame=scene.frame_current, source_capture=compatibility, existing_lights=sum(
                        obj.type=='LIGHT' and obj.name not in placed_lights for obj in scene.objects))
    report = dict(phase=phase, geometry='matched', contacts=contacts, settings=settings, views=rows)
    (output/'native.json').write_text(json.dumps(report,allow_nan=False,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()

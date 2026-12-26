"""Background-only whole-project stills. The source is never saved."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_furniture import fingerprint, material_input, require
from blender_stills import aim, configure, render, rig
from probe_installation import geometry, samples


def subjects(scene, config):
    """Check saved identities, evaluated geometry, floor samples and the edited texture."""
    meshes, points, contacts = {}, {}, []
    supports = {}
    for key, row in config['subjects'].items():
        root, = [o for o in scene.objects if o.get('instance_id') == key]
        obj, = [o for o in root.children_recursive if o.type == 'MESH']
        require(root.get('asset_id') == row['asset'] and not obj.hide_render and obj.visible_camera
                and not obj.modifiers and not obj.data.shape_keys and obj.data.uv_layers.active
                and not any(o.animation_data or o.constraints or o.library for o in [root, *root.children_recursive]),
                '需要可见、静态、带贴图的单网格实例 '+key)
        textures = [node.image for mat in obj.data.materials if mat and mat.node_tree
                    for node in mat.node_tree.nodes if node.type == 'TEX_IMAGE']
        require(textures and all(img and img.packed_file for img in textures), '贴图未随原生版本保存')
        vertices, faces, meta = geometry(root)
        require(np.allclose(meta['matrix'], row['placement'], rtol=0, atol=1e-5)
                and np.allclose([vertices.min(0), vertices.max(0)], row['bounds'], rtol=0, atol=.0001),
                '原生位置或外包变化 '+key)
        if config.get('visual') or key == config['edited']:
            require(len(faces) == row['triangles'], '拍摄主体网格已改变 '+key)
            if row.get('trial'):
                require(root.get('instance_revision') == row['trial']
                        and root.get('source_asset_id') == row['source_asset']
                        and root.get('source_sha256') == row['source_sha'], '试摆来源有变化 '+key)
            material_input(obj, row['images'], row['tint'], shared=row.get('shared', False))
        host = row['host']
        if host not in supports:
            v, t, _ = geometry(scene.objects[host])
            supports[host] = v[t]
        hits = samples(vertices, supports[host], 2, -1)
        require(len(hits) >= 3 and all(z is not None and abs(p[2]-z) <= .000502 for p, z in hits),
                '所选主体的楼板接触待核 '+key)
        contacts.append(dict(instance_id=key, status='passed', samples=len(hits),
                             offset=max(abs(p[2]-z) for p, z in hits), points=hits))
        meshes[key] = obj
        points[key] = vertices
    return meshes, points, contacts


def capture_state(scene, config, meshes):
    if config.get('independent'):
        # No edit is in progress. Protect every root transform, including off-camera instances.
        return fingerprint(None, meshes[sorted(meshes)[0]])
    key = config['edited']
    root, = [o for o in scene.objects if o.get('instance_id') == key]
    return fingerprint(root, meshes[key])


def confirm_material(config, meshes):
    if config.get('visual'):
        for key, row in config['subjects'].items():
            material_input(meshes[key], row['images'], row['tint'], shared=row['shared'])
        return
    key = config['edited']
    if key is not None:
        row = config['subjects'][key]
        material_input(meshes[key], row['images'], row['tint'])


def exposure(path):
    """Display-referred luma of the delivered RGB, not physical illuminance."""
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = 'Non-Color'
        rgba = np.empty(len(image.pixels), dtype=np.float32)
        image.pixels.foreach_get(rgba)
        y = rgba.reshape(-1, 4)[:, :3] @ np.array([.2126, .7152, .0722], dtype=np.float32)
        return dict(levels=np.round(np.percentile(y, [5, 50, 95]), 5).tolist(),
                    dark=int((y <= .02).sum()), bright=int((y >= .98).sum()), pixels=len(y))
    finally:
        bpy.data.images.remove(image)


def project(matrix, points):
    p = np.asarray(matrix)
    return points @ p[:, :3].T + p[:, 3]


def framing(view, projection, points):
    result = {}
    for key in view['subjects']:
        vertices = points[key]
        clip = project(projection, vertices)
        z = clip[:, 3]
        require(np.isfinite(clip).all(), '投影数据异常')
        xy = .5 + .5 * clip[:, :2] / np.maximum(1e-9, z[:, None])
        margin = view['margin']
        inside = z.min() > .02 and z.max() < 200 and xy.min() >= margin and xy.max() <= 1-margin
        result[key] = dict(vertices=len(vertices), inside=bool(inside),
                           bounds=[[*xy.min(0).tolist(), float(z.min())], [*xy.max(0).tolist(), float(z.max())]])
    return dict(status='passed' if all(r['inside'] for r in result.values()) else 'cropped', subjects=result)


def offscreen(scene, graph, projection, keep):
    """Only drop dense static meshes entirely beyond one enlarged frustum plane."""
    for obj in scene.objects:
        if (obj in keep or obj.type != 'MESH' or obj.hide_render or obj.modifiers
                or obj.data.shape_keys or len(obj.data.polygons) < 2000):
            continue
        ev = obj.evaluated_get(graph)
        clip = project(projection @ ev.matrix_world, np.asarray(ev.bound_box))
        if (np.all(clip[:, 3] < .02) or any(np.all(sign*clip[:, axis] > 1.12*clip[:, 3])
                                            for axis in (0, 1) for sign in (-1, 1))):
            yield obj


def override_material(identity=False):
    material = bpy.data.materials.new('Temporary still audit')
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    if identity:
        # Object IDs are visible to the camera only. Millions of emissive faces
        # must not be inserted into the Cycles light sampling tree.
        material.cycles.emission_sampling = 'NONE'
        colour = tree.nodes.new('ShaderNodeObjectInfo').outputs['Color']
        emission = tree.nodes.new('ShaderNodeEmission')
        tree.links.new(colour, emission.inputs['Color'])
        tree.links.new(emission.outputs[0], tree.nodes.get('Material Output').inputs['Surface'])
    else:
        shader = tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = (.54, .54, .54, 1)
        shader.inputs['Roughness'].default_value = .8
    return material


def visibility(scene, layer, material, path, instances):
    """First opaque hit per pixel. Transparent surfaces are conservatively treated as opaque."""
    previous = {o: tuple(o.color) for o in scene.objects if o.type == 'MESH'}
    ids = sorted(instances)
    require(len(ids) <= 511, '本检查最多区分 511 个实例')
    background = scene.world.node_tree.nodes.get('Background').inputs['Strength']
    energy, dither = background.default_value, scene.render.dither_intensity
    try:
        for obj in previous:
            obj.color = (0, 0, 0, 1)
        for index, key in enumerate(ids, 1):
            colour = [((index >> shift) & 7)/7 for shift in (0, 3, 6)]
            for obj in instances[key]:
                obj.color = (*colour, 1)
        background.default_value = 0
        scene.view_settings.view_transform = 'Raw'
        scene.render.dither_intensity = 0
        scene.cycles.use_denoising = False
        scene.cycles.samples = 1
        scene.render.resolution_percentage = 25
        layer.material_override = material
        scene.render.filepath = str(path)
        require(bpy.ops.render.render(write_still=True) == {'FINISHED'} and path.is_file(), '缺少主体遮挡检查')
        mask = bpy.data.images.load(str(path), check_existing=False)
        try:
            mask.colorspace_settings.name = 'Non-Color'
            flat = np.empty(len(mask.pixels), dtype=np.float32)
            mask.pixels.foreach_get(flat)
            rgb = np.rint(flat.reshape(-1, 4)[:, :3]*7).astype(int)
            counts = np.bincount(rgb @ [1, 8, 64], minlength=len(ids)+1)
            return dict(pixels=len(rgb), hits={k: int(counts[i]) for i, k in enumerate(ids, 1) if counts[i]})
        finally:
            bpy.data.images.remove(mask)
    finally:
        for obj, colour in previous.items():
            obj.color = colour
        layer.material_override = None
        scene.cycles.use_denoising = True
        scene.render.dither_intensity = dither
        scene.view_settings.view_transform = 'AgX'
        background.default_value = energy


def main():
    request = json.loads(Path(sys.argv[-1]).read_text(encoding='utf8'))
    lock = json.loads((Path(__file__).resolve().parents[1]/'assets/blender-lock.json').read_text(encoding='utf8'))
    scene, layer = bpy.context.scene, bpy.context.view_layer
    require(bpy.app.background and bpy.app.version_string == lock['version']
            and bpy.app.build_hash.decode() == lock['build'] and scene.unit_settings.scale_length == 1
            and len(scene.view_layers) == 1 and layer.use and layer.material_override is None,
            '请核对后台 Blender 构建、米制单位和单视图层')
    config, recipe, phase = request['config'], request['recipe'], request['action']
    output = Path(request['output'])
    meshes, points, contacts = subjects(scene, config)
    before = capture_state(scene, config, meshes)
    if not (config.get('independent') and phase == 'sample'):
        require(before == request['expected'], '整屋几何、材质或内嵌文件变化')
    instances = {}
    for obj in scene.objects:
        key = obj.get('instance_id')
        if key in config['registered']:
            require(key not in instances, '实例不唯一')
            instances[key] = [m for m in [obj, *obj.children_recursive] if m.type == 'MESH']
    originals = [obj for obj in scene.objects if obj.type == 'LIGHT' and not obj.hide_render]
    for obj in originals:
        obj.hide_render = True
    configure(scene, recipe)
    scene.render.threads = 10
    scene.render.use_simplify = True
    scene.cycles.texture_limit_render = '2048'
    scene.cycles.use_camera_cull = scene.cycles.use_distance_cull = False
    scene.render.use_stamp = False
    scene.render.use_persistent_data = False
    camera, lights = rig(scene, recipe)
    for name in lights:
        scene.objects[name].visible_glossy = False
    white, mask = override_material(), override_material(True)
    rows = {}
    for view in request['views']:
        aim(camera, view['eye'], view['target'])
        camera.data.lens = view['lens_mm']
        scene.render.resolution_percentage = 100
        layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        projection = camera.calc_matrix_camera(graph, x=recipe['width'], y=recipe['height']) @ camera.matrix_world.inverted()
        frame = framing(view, projection, points)
        culled = list(offscreen(scene, graph, projection, {meshes[k] for k in view['subjects']}))
        frame['excluded'] = sorted(o.name for o in culled)
        for obj in culled:
            obj.hide_render = True
        key = view['id']
        print('STILL', phase, key, 'excluded', len(culled), flush=True)
        row = rows[key] = dict(framing=frame)
        try:
            if phase == 'sample':
                frame['visibility'] = visibility(scene, layer, mask, output/(key+'-objects.png'), instances)
                if frame['status'] == 'passed' and any(
                        frame['visibility']['hits'].get(k, 0) < .001*frame['visibility']['pixels'] for k in view['subjects']):
                    frame['status'] = 'obstructed'
                layer.material_override = white
                row['diagnostic'] = render(scene, output/(key+'-diagnostic.png'), 28, 4)
                layer.material_override = None
                if frame['status'] == 'passed':
                    row['sample'] = render(scene, output/(key+'-sample.png'), 40, 8)
            else:
                require(frame['status'] == 'passed', '主体构图复核未通过')
                row['image'] = render(scene, output/(key+'.png'), 100, recipe['samples'])
            if config.get('visual'):
                for role in ('sample', 'image'):
                    if role in row:
                        row[role]['exposure'] = exposure(output/row[role]['ref'])
        finally:
            layer.material_override = None
            for obj in culled:
                obj.hide_render = False
    for obj in originals:
        obj.hide_render = False
    for name in [camera.name, *lights]:
        bpy.data.objects.remove(scene.objects[name], do_unlink=True)
    layer.update()
    require(capture_state(scene, config, meshes) == before, '渲染后保护摘要不一致')
    confirm_material(config, meshes)
    settings = dict(engine='Cycles', device='CPU', transform='AgX', look='None', bounces=6, denoise=True,
                    threads=10, blender=lock['version'], build=lock['build'], frame=scene.frame_current,
                    existing_lights=len(originals), source_lights=False, glossy_lights=False,
                    texture_limit=2048, frustum_padding=.12)
    if config.get('independent'):
        settings['capture'] = before
    if config.get('visual'):
        settings['materials'] = {key: {k: row[k] for k in ('source', 'images', 'tint', 'triangles')}
                                 for key, row in config['subjects'].items()}
    report = dict(phase=phase, geometry='matched', settings=settings, contacts=contacts, views=rows)
    (output/'native.json').write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding='utf8')


if __name__ == '__main__':
    main()

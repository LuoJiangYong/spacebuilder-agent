"""Derive a portable, single-object display without copying authoring metadata."""
import hashlib
import json
import math
from pathlib import Path
import struct
import zlib

import portable_preview
from project_furniture import linear, texture_source
from project_review import require
from workbench import ASSETS, encoded

VENDOR = ('LICENSE', 'build/three.core.js', 'build/three.module.js', 'examples/jsm/controls/OrbitControls.js',
          'examples/jsm/loaders/GLTFLoader.js', 'examples/jsm/utils/BufferGeometryUtils.js')
UI = ('object.html', 'object.css', 'object.js', 'object-view.js')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed_png(data):
    """Only accept the known static RGB(A) layout. No comments, profiles, EXIF or trailer."""
    require(data.startswith(b'\x89PNG\r\n\x1a\n'), '需要内嵌 PNG')
    pos = 8
    chunks = []
    image = bytearray()
    while pos + 12 <= len(data):
        n, kind = struct.unpack_from('>I4s', data, pos)
        end = pos + 8 + n
        require(end + 4 <= len(data) and zlib.crc32(data[pos+4:end]) == struct.unpack_from('>I', data, end)[0],
                '贴图长度或校验不符')
        if kind == b'IDAT':
            image.extend(data[pos+8:end])
        chunks.append(kind)
        pos = end + 4
    # Some exporters include 4-byte alignment padding in the image view itself.
    require(data[pos:] in (b'', b' ' * (-pos % 4), bytes(-pos % 4)), '贴图尾部含有附加数据')
    data = data[:pos]
    require(len(chunks) >= 3 and chunks[0] == b'IHDR' and chunks[-1] == b'IEND'
            and all(c == b'IDAT' for c in chunks[1:-1]) and data[8:12] == b'\0\0\0\r'
            and data[-12:-8] == bytes(4), '贴图含有附加数据或缺件')
    w, h, depth, mode, comp, filt, interlace = struct.unpack_from('>IIBBBBB', data, 16)
    require(0 < w <= 4096 and 0 < h <= 4096 and depth == 8 and mode in (2, 6)
            and comp == filt == interlace == 0, '不支持的内嵌贴图')
    size = h * (1 + w * (3 if mode == 2 else 4))
    decoder = zlib.decompressobj()
    try:
        require(len(decoder.decompress(image, size+1)) == size and decoder.eof and not decoder.unused_data,
                '贴图像素数据不符')
    except zlib.error as exc:
        raise ValueError('贴图损坏') from exc
    return data


def display_glb(raw, tint):
    """Rebuild only indexed positions, UVs, two checked images and a single PBR material."""
    info = texture_source(raw)
    n, = struct.unpack_from('<I', raw, 12)
    doc = json.loads(raw[20:20+n])
    material = doc['materials'][0]
    pbr = material['pbrMetallicRoughness']
    require(not material.get('doubleSided') and set(pbr) <= {
        'baseColorTexture', 'metallicRoughnessTexture', 'baseColorFactor'
    } and not doc.get('samplers'), '需要已核对的标准贴图材质')
    size, kind = struct.unpack_from('<I4s', raw, 20+n)
    require(kind == b'BIN\0' and size == len(raw)-28-n and len(doc['buffers']) == 1
            and 0 <= size-doc['buffers'][0]['byteLength'] <= 3, '模型二进制区不符')
    body = bytearray()
    views, accessors = [], []

    def append(data):
        views.append(dict(buffer=0, byteOffset=len(body), byteLength=len(data)))
        body.extend(data)
        body.extend(bytes(-len(data) % 4))
        return len(views)-1

    prim, = doc['meshes'][0]['primitives']
    for key, count, length, shape, component in (
            (prim['indices'], info['triangles']*3, 4, 'SCALAR', 5125),
            (prim['attributes']['POSITION'], info['count'], 12, 'VEC3', 5126),
            (prim['attributes']['TEXCOORD_0'], info['count'], 8, 'VEC2', 5126)):
        acc = doc['accessors'][key]
        view = doc['bufferViews'][acc['bufferView']]
        offset = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
        require(count == acc['count'] and not acc.get('normalized') and acc.get('byteOffset', 0) >= 0
                and acc.get('byteOffset', 0)+count*length <= view['byteLength']
                and 0 <= offset <= size-count*length, '网格数据范围不符')
        chunk = raw[28+n+offset:28+n+offset+count*length]
        entry = dict(bufferView=append(chunk), componentType=component, count=count, type=shape)
        if shape == 'VEC3':
            for name in ('min', 'max'):
                v = acc[name]
                require(len(v) == 3 and all(type(x) in (float, int) and math.isfinite(x) for x in v),
                        '模型极值不符')
                entry[name] = v
        accessors.append(entry)

    images = []
    for slot in ('baseColorTexture', 'metallicRoughnessTexture'):
        idx = doc['textures'][pbr[slot]['index']]['source']
        img = doc['images'][idx]
        view = doc['bufferViews'][img['bufferView']]
        start, length = view.get('byteOffset', 0), view['byteLength']
        require(img['mimeType'] == 'image/png' and view['buffer'] == 0 and 0 < length <= size
                and 0 <= start <= size-length, '贴图范围不符')
        data = packed_png(raw[28+n+start:28+n+start+length])
        images.append(dict(bufferView=append(data), mimeType='image/png'))
    surface = dict(baseColorFactor=linear(tint), baseColorTexture=dict(index=0), metallicRoughnessTexture=dict(index=1))
    primitive = dict(attributes={'POSITION': 1, 'TEXCOORD_0': 2}, indices=0, material=0)
    public = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)],
                  meshes=[dict(primitives=[primitive])], materials=[dict(pbrMetallicRoughness=surface)],
                  textures=[dict(source=0), dict(source=1)], images=images, accessors=accessors,
                  bufferViews=views, buffers=[dict(byteLength=len(body))])
    head = encoded(public)
    head += b' ' * (-len(head) % 4)
    return (struct.pack('<4sIII4s', b'glTF', 2, 28+len(head)+len(body), len(head), b'JSON') +
            head + struct.pack('<I4s', len(body), b'BIN\0') + body)


def members(manifest, model):
    files = {'manifest.json': encoded(manifest), 'model.glb': model}
    for name in UI:
        files['index.html' if name == 'object.html' else name] = (ASSETS/'delivery'/name).read_bytes()
    for name in VENDOR:
        files['vendor/'+name] = (ASSETS/'instance-editor/vendor'/name).read_bytes()
    return with_launcher(files)


def with_launcher(files, *, images=False, movie=False):
    """Specialize the same standalone reader without changing existing model packages."""
    files['open.cmd'] = b'@echo off\r\npython -I -B -X utf8 "%~dp0start.py"\r\nif errorlevel 1 pause\r\n'
    checks = {k: sha(v) for k, v in files.items()}
    if movie:
        import portable_movie
        script = Path(portable_movie.__file__).read_bytes()
    else:
        script = Path(portable_preview.__file__).read_bytes()
    if images:
        model_type = b"'.glb': 'model/gltf-binary'"
        require(script.count(model_type) == 1, '请核对预览启动器的文件类型')
        script = script.replace(model_type, b"'.png': 'image/png'")
    files['start.py'] = script.replace(b'MEMBERS = {}', b'MEMBERS = ' + encoded(checks), 1)
    return files

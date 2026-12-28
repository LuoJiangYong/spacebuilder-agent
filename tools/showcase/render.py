"""Verify the actual sidebar bindings on synthetic copies and render only those copies."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

scripts = Path(__file__).resolve().parents[2]/'skills/spacebuilder-agent/scripts'
sys.path.insert(0, str(scripts))
import control_panel

parser = argparse.ArgumentParser()
parser.add_argument('folder', type=Path)
parser.add_argument('mode', choices=['verify','render','icons','tour'])
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
out = args.folder.resolve()
source = out / 'studio.blend'
assert bpy.app.background and not bpy.data.filepath
assert bpy.app.version == (5,3,0) and bpy.app.build_hash == b'02f0899d78e3'
bpy.context.preferences.filepaths.file_preview_type = 'NONE'
bpy.context.preferences.filepaths.save_version = 0
items = {
    'chair': ('CH-01','绒布', ['陶土橙','深海青','琥珀黄'], ['a84b26','165758','c18827']),
    'sofa': ('SF-01','亚麻', ['燕麦白','松针绿','雾蓝灰'], ['e5d7be','526342','586e82']),
    'rug': ('RG-01','羊毛', ['米砂色','赤陶棕','石板蓝'], ['ebdcca','aa654c','667890'])
}
views = ['iso','plan','room']


def sha(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def open_scene(file):
    bpy.ops.wm.open_mainfile(filepath=str(file),load_ui=False,use_scripts=False)
    assert bpy.app.background
    return bpy.context.scene


def binding(key):
    mesh = bpy.data.objects[items[key][0]+' · 面料']
    obj, selected = control_panel.controls_for(mesh)
    assert selected == mesh and obj['asset_id'] == items[key][0]
    assert not control_panel.shared_slot(mesh.material_slots[0], mesh)
    node = mesh.active_material.node_tree.nodes.get('Principled BSDF')
    return obj, mesh, node.inputs['Base Color']


def read_color(socket):
    return ''.join(
        f'{round(255*(12.92*c if c<=.0031308 else 1.055*c**(1/2.4)-.055)):02x}' for c in socket.default_value[:3])


class Capture:
    """Run the actual draw method against Blender data with a recording layout."""
    def __init__(self):
        self.fields = {}
        self.labels = []

    def box(self):
        return self

    def label(self,text):
        self.labels.append(text)

    def prop(self,owner,attribute,text):
        self.fields[text] = (owner, attribute)


def record(key):
    obj, mesh, socket = binding(key)
    ui = Capture()
    ctx = SimpleNamespace(object=mesh, scene=bpy.context.scene)
    assert control_panel.SPACEBUILDER_PT_controls.poll(ctx)
    control_panel.SPACEBUILDER_PT_controls.draw(SimpleNamespace(layout=ui),ctx)
    assert ui.fields['颜色'] == (socket,'default_value')
    assert ui.fields['位置'] == (obj,'location')
    assert ui.fields['粗糙度'][0].default_value > 0
    deps = bpy.context.evaluated_depsgraph_get()
    # Local extents of the full instance, including its feet and textile trim.
    pts = []
    for child in obj.children_recursive:
        part = child.evaluated_get(deps)
        transform = obj.matrix_world.inverted() @ part.matrix_world
        pts.extend(transform @ v.co for v in part.data.vertices)
    dims = [round(1000*(max(v[i] for v in pts)-min(v[i] for v in pts))) for i in range(3)]
    return dict(name=obj.name, code=obj['asset_id'], size=dims, fabric=items[key][1],
                position=[round(x,3) for x in obj.location], angle=round(obj.rotation_euler.z*180/3.14159265,1),
                scale=list(obj.scale), editable=mesh.name, fields=list(ui.fields), color=read_color(socket),
                roughness=round(ui.fields['粗糙度'][0].default_value,2),
                metallic=round(ui.fields['金属度'][0].default_value,2))


def transforms():
    return {o.name: tuple(round(x,5) for row in o.matrix_world for x in row)
            for o in bpy.data.objects if o.type in {'EMPTY','MESH','CAMERA'}}


def verify():
    base = sha(source)
    scene = open_scene(source)
    control_panel.register()
    initial = {key:record(key) for key in items}
    before = transforms()
    assert all(r['color']==items[k][3][0] for k,r in initial.items())
    # Project explicit points on the three fabrics to the actual views.
    points = [(-.631,-.965,.514),(.219,1.104,.453),(.82,-1.075,.029)]
    result = {}
    evidence = {'base':base, 'panel':sha(scripts/'control_panel.py'), 'transforms':len(before), 'copies':{}}
    scene.render.resolution_x, scene.render.resolution_y = 1440,1200
    for (key,item),point in zip(items.items(),points):
        pos = {}
        for view in views:
            vec = world_to_camera_view(scene,scene.objects[view],Vector(point))
            pos[view] = [round(vec.x*100,2),round((1-vec.y)*100,2)]
            assert all(0<v<100 for v in pos[view])
        result[key] = dict(**initial[key],pos=pos,names=item[2],colors=item[3])
    for key, spec in items.items():
        for idx in (1,2):
            scene = open_scene(source)
            _,_,socket = binding(key)
            socket.default_value = [((v/255+.055)/1.055)**2.4 for v in bytes.fromhex(spec[3][idx])] + [1.0]
            filename = out/f'{key}-{idx}.blend'
            assert not filename.exists()
            bpy.ops.wm.save_as_mainfile(filepath=str(filename), compress=True)
            open_scene(filename)
            reread = {k:record(k) for k in items}
            assert reread == {**initial,key:dict(initial[key],color=spec[3][idx])}
            assert transforms()==before and sha(source)==base
            evidence['copies'][filename.stem] = dict(sha=sha(filename),readback=reread)
    (out/'measured.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (out/'audit.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('SIDEBAR_REOPEN_PASS',len(evidence['copies']),len(before))


def photo(scene, name, width, height, samples):
    scene.render.resolution_x, scene.render.resolution_y = width,height
    scene.cycles.samples = samples
    scene.cycles.seed = 620
    scene.render.filepath = str(out/(name+'.png'))
    bpy.ops.render.render(write_still=True)


def render():
    for version, file in [('base',source)]+[(f'{k}-{i}',out/f'{k}-{i}.blend') for k in items for i in (1,2)]:
        scene = open_scene(file)
        for view in views:
            scene.camera = scene.objects[view]
            scene.objects['室内顶面'].hide_render = view != 'room'
            photo(scene,view+'-'+version,1440,1200,22)



def icons():
    for key in items:
        scene = open_scene(source)
        root,_,_ = binding(key)
        for obj in scene.objects:
            if obj.type=='MESH' and obj not in root.children_recursive and obj.name!='影棚':
                obj.hide_render = True
        scene.objects['影棚'].location.z = root.location.z-.04
        cam = scene.camera = scene.objects['iso']
        center = root.location + Vector((0,0,{'chair':.42,'sofa':.45,'rug':.02}[key]))
        cam.location = center + Vector({'chair':(4,7,3),'sofa':(1,-7,2.5),'rug':(2,-3,5)}[key])
        cam.rotation_euler = (center-cam.location).to_track_quat('-Z','Y').to_euler()
        cam.data.ortho_scale = {'chair':1.46,'sofa':2.89,'rug':4.06}[key]
        photo(scene, key, 336,336,24)


def tour():
    # A new camera path, recorded only for the original colour scheme.
    scene = open_scene(source)
    scene.objects['室内顶面'].hide_render = False
    cam = scene.camera = scene.objects['room']
    scene.render.use_persistent_data = True
    cam.data.lens = 35
    for f in range(96):
        phase = (f+.5)/96
        u = phase*phase*(3-2*phase)
        cam.location = Vector((2.645-1.395*u,-3.52+.69*u,1.475-.277*u))
        target = Vector((-.23+.09*u,.23+.28*u,.882+.165*u))
        cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
        photo(scene, f'tour-{f:03}', 960,540,10)


if args.mode=='verify':
    verify()
elif args.mode=='render':
    render()
elif args.mode=='icons':
    icons()
else:
    tour()

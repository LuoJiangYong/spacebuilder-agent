"""Capture only the synthetic scene's 3D editor in a dedicated, disposable Blender process.
Load studio.blend on the command line. Never open a file inside a UI timer.
"""
from pathlib import Path
import sys,bpy,traceback,json
from mathutils import Vector
path = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(path/'skills/spacebuilder-agent/scripts'))
import control_panel
data = Path(sys.argv[sys.argv.index('--')+1]).resolve()
assert not bpy.app.background and '--factory-startup' in sys.argv and '--disable-autoexec' in sys.argv
assert not list(data.glob('full-*.png'))
doc=json.loads((data/'measured.json').read_bytes())
assert Path(bpy.data.filepath).resolve() == data/'studio.blend'
bpy.context.preferences.view.language='zh_HANS'
bpy.context.preferences.view.ui_scale=.58
bpy.context.preferences.view.show_splash=False
bpy.context.preferences.view.use_translate_interface=True
bpy.context.preferences.view.use_translate_tooltips=True
bpy.context.preferences.filepaths.file_preview_type='NONE'
bpy.context.preferences.filepaths.temporary_directory=str(data)
tasks=iter([(item,code,i) for item,code in [('chair','CH-01'),('sofa','SF-01'),('rug','RG-01')] for i in [0,1,2]])


def stop():
    bpy.ops.wm.quit_blender()


def read():
    try:
        name,code,i = next(tasks)
        assert bpy.context.window and bpy.context.window.workspace
        if name=='chair' and i==0:
            control_panel.register()
        for target,row in doc.items():
            mat=bpy.data.objects[row['editable']].active_material
            rgb=row['colors'][i if target==name else 0]
            mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=[((v/255+.055)/1.055)**2.4 for v in bytes.fromhex(rgb)]+[1]
            mat.diffuse_color=mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value
        mesh=bpy.data.objects[code+' · 面料']
        layer = bpy.context.view_layer
        for o in layer.objects:
            if o.select_get():o.select_set(False)
        mesh.select_set(True)
        layer.objects.active=mesh
        area=next(a for a in bpy.context.window.screen.areas if a.type=='VIEW_3D')
        space=area.spaces.active
        bpy.data.objects['室内顶面'].hide_set(True)
        bpy.data.objects['影棚'].hide_set(True)
        space.shading.type='SOLID'
        space.shading.color_type='MATERIAL'
        space.shading.light='STUDIO'
        space.shading.show_cavity=True
        space.shading.cavity_type='BOTH'
        space.overlay.show_floor=False
        space.overlay.show_axis_x=False
        space.overlay.show_axis_y=False
        space.overlay.show_extras=False
        space.overlay.show_cursor=False
        space.show_gizmo_navigate=False
        space.overlay.show_relationship_lines=False
        space.overlay.show_object_origins=False
        space.show_region_ui=True
        space.region_3d.view_rotation=Vector((-7.1,7.9,-5.3)).to_track_quat('-Z','Y')
        space.region_3d.view_perspective='ORTHO'
        space.region_3d.view_distance=7.14
        space.region_3d.view_location=(.68,.62,.95)

        def shot():
            try:
                assert bpy.context.window.scene.name and bpy.context.view_layer.objects.active==mesh
                ui=next(r for r in area.regions if r.type=='UI')
                print('VIEW',area.width,area.height,'panel',ui.width,ui.active_panel_category,flush=True)
                assert ui.active_panel_category=='空间构建'
                with bpy.context.temp_override(area=area, region=next(r for r in area.regions if r.type=='WINDOW')):
                    res=bpy.ops.screen.screenshot_area(filepath=str(data/f'full-{name}-{i}.png'),hide_props_region=False,check_existing=False)
                    assert res=={'FINISHED'}
                bpy.app.timers.register(read,first_interval=.35)
            except Exception:
                traceback.print_exc()
                stop()
        def choose():
            try:
                ui=next(r for r in area.regions if r.type=='UI')
                with bpy.context.temp_override(window=bpy.context.window, area=area,region=ui):
                    ui.active_panel_category='空间构建'
                    area.tag_redraw()
                bpy.app.timers.register(shot, first_interval=.72)
            except Exception:
                traceback.print_exc()
                stop()
        bpy.app.timers.register(choose, first_interval=.9)
    except StopIteration:
        print('NATIVE_VIEWPORT_PASS',flush=True)
        stop()
    except Exception:
        traceback.print_exc()
        stop()
bpy.app.timers.register(read,first_interval=1.45)

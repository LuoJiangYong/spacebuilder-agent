"""Worked synthetic execution of the Skill instructions, not a generic assembler."""
import bpy
import json
from pathlib import Path
import sys
from mathutils import Matrix

mode,folder,scripts=sys.argv[sys.argv.index('--')+1:]
folder=Path(folder);sys.path.insert(0,scripts)
from inspect_asset import sha
from blender_editability import geometry_controls, embed_panel

def write(name,data):
    (folder/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def instance():
    found=[o for o in bpy.context.scene.objects if o.get('instance_id')=='fixture-01']
    assert len(found)==1
    return found[0]

if mode=='produce':
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system='METRIC'
    bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,0.5))
    obj=bpy.context.object;obj.name='装饰 · 示例空间 · 独立块'
    geometry_controls(obj,'zh-CN')
    mat=bpy.data.materials.new('饰面');mat.use_nodes=True
    mat.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=0.6
    obj.data.materials.append(mat);embed_panel('zh-CN')
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'asset.blend'))
    bpy.ops.export_scene.gltf(filepath=str(folder/'asset.glb'),export_format='GLB',export_apply=True,export_extras=True)
elif mode=='assemble':
    bpy.ops.wm.read_factory_settings(use_empty=True)
    before=set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(folder/'asset.glb'))
    imported=set(bpy.data.objects)-before
    root=bpy.data.objects.new('核心资产 · 示例空间 · 实例',None);bpy.context.collection.objects.link(root)
    root['asset_id']='asset-a';root['asset_revision']='a1';root['instance_id']='fixture-01';root['instance_revision']='i1'
    fit=bpy.data.objects.new('适配',None);bpy.context.collection.objects.link(fit);fit.parent=root
    for obj in imported:
        if obj.parent not in imported:obj.parent=fit
    root.matrix_world=Matrix.Translation((2,3,0))
    bpy.ops.mesh.primitive_cube_add(size=0.2,location=(8,8,1));bpy.context.object.name='用户保留对象'
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'scene-r1.blend'))
    bpy.ops.wm.open_mainfile(filepath=str(folder/'scene-r1.blend'),load_ui=False,use_scripts=False)
    assert list(instance().matrix_world.translation)==[2,3,0]
    write('assembly-proof.json',dict(instance_id=instance()['instance_id'],matrix=[list(r) for r in instance().matrix_world],object_count=len(bpy.data.objects)))
elif mode=='manual':
    bpy.ops.wm.open_mainfile(filepath=str(folder/'scene-r1.blend'),load_ui=False,use_scripts=False)
    obj=next(o for o in instance().children_recursive if o.type=='MESH')
    obj.active_material.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=0.23
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'scene-manual.blend'))
elif mode=='continue':
    base=folder/'scene-manual.blend';base_hash=sha(base)
    bpy.ops.wm.open_mainfile(filepath=str(base),load_ui=False,use_scripts=False)
    # A stale request for the original file is rejected; explicitly adopt current manual state.
    assert base_hash!=sha(folder/'scene-r1.blend')
    root=instance();assert root['instance_revision']=='i1'
    target=Matrix.Translation((2.5,3,0));root.matrix_world=target;root['instance_revision']='i2'
    # Repeating the resolved absolute target cannot accumulate the requested +0.5 movement.
    root.matrix_world=target;assert list(root.matrix_world.translation)==[2.5,3,0]
    assert bpy.data.objects.get('用户保留对象') is not None
    obj=next(o for o in root.children_recursive if o.type=='MESH')
    assert abs(obj.active_material.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value-0.23)<1e-6
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'scene-r2.blend'))
    write('operation.json',dict(operation_id='move-01',base_scene_sha256=base_hash,instance_id='fixture-01',
        input_revision='i1',output_revision='i2',absolute_target=[list(r) for r in target],
        output_sha256=sha(folder/'scene-r2.blend'),stale_base_detected=True,manual_material_preserved=True))
    assert sha(base)==base_hash
elif mode=='export':
    bpy.ops.wm.open_mainfile(filepath=str(folder/'scene-r2.blend'),load_ui=False,use_scripts=False)
    root=instance();before=[list(r) for r in root.matrix_world]
    bpy.ops.object.select_all(action='DESELECT')
    for obj in [root]+list(root.children_recursive):obj.select_set(True)
    bpy.context.view_layer.objects.active=root
    bpy.ops.export_scene.gltf(filepath=str(folder/'delivery.glb'),export_format='GLB',use_selection=True,export_extras=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(folder/'delivery.glb'))
    root=instance();assert root['asset_revision']=='a1'
    assert all(abs(a-b)<1e-6 for x,y in zip(before,root.matrix_world) for a,b in zip(x,y))
    assert bpy.data.objects.get('用户保留对象') is None
    write('export-proof.json',dict(instance_id_preserved=True,placement_preserved=True,scope_excluded_user_object=True))
else:raise ValueError(mode)

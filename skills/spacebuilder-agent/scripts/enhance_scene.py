"""Add explicitly mapped edit controls to a copy of an existing Blender scene."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def validate_mapping(mapping):
    if set(mapping)!={'ui_language','root_label','elements'} or mapping['ui_language'] not in ('zh-CN','en'):
        raise ValueError('mapping requires supported language, root_label and elements')
    if not isinstance(mapping['root_label'],str) or not mapping['root_label'].strip(): raise ValueError('root_label required')
    if not isinstance(mapping['elements'],list) or not mapping['elements']: raise ValueError('explicit object mappings required')
    names=set(); ids=set()
    for entry in mapping['elements']:
        if set(entry)!={'object_name','stable_id','category','space','display_name','geometry_route','material_route','reason'}:
            raise ValueError('mapping fields incomplete or unknown')
        if any(not isinstance(v,str) or not v.strip() for v in entry.values()): raise ValueError('mapping values must be nonempty strings')
        if entry['geometry_route'] not in ('preserve','transform_controls') or entry['material_route'] not in ('preserve','parametric_surface'):
            raise ValueError('unknown route')
        if entry['object_name'] in names or entry['stable_id'] in ids: raise ValueError('duplicate mapped identity')
        names.add(entry['object_name']); ids.add(entry['stable_id'])


def worker(source,mapping_path,output):
    import bpy
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from blender_editability import geometry_controls,make_surface,embed_panel
    mapping=json.loads(Path(mapping_path).read_text(encoding='utf-8-sig')); validate_mapping(mapping)
    language=mapping['ui_language']; bpy.ops.wm.open_mainfile(filepath=source)
    if bpy.context.scene.get('spacebuilder_enhancement'):
        raise ValueError('scene already enhanced; select an unmodified baseline or explicit future migration')
    objects={entry['object_name']:bpy.data.objects.get(entry['object_name']) for entry in mapping['elements']}
    for entry in mapping['elements']:
        obj=objects[entry['object_name']]
        if obj is None: raise ValueError('mapped object missing: '+entry['object_name'])
        if obj.library or (obj.type=='MESH' and obj.data.library): raise ValueError('linked library objects require an explicit local-copy route')
        if entry['geometry_route']=='transform_controls' and obj.type!='MESH': raise ValueError('geometry controls require a mesh')
        if entry['material_route']=='parametric_surface':
            if obj.type!='MESH' or len(obj.material_slots)!=1: raise ValueError('surface conversion requires exactly one simple material')
            mat=obj.material_slots[0].material
            bsdf=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None) if mat and mat.use_nodes else None
            if not bsdf or bsdf.inputs['Base Color'].is_linked or bsdf.inputs['Roughness'].is_linked or any(n.type=='TEX_IMAGE' for n in mat.node_tree.nodes):
                raise ValueError('textured/complex material must use preserve route')
    def child(parent,name):
        c=parent.children.get(name)
        if c is None: c=bpy.data.collections.new(name); parent.children.link(c)
        return c
    root=child(bpy.context.scene.collection,mapping['root_label'])
    group_copies={}; materials={}; report=[]; emptied_collections=set()
    for entry in mapping['elements']:
        obj=objects[entry['object_name']]; oldcols=list(obj.users_collection)
        collection=child(child(root,entry['category']),entry['category']+' · '+entry['space'])
        if any(c.hide_render for c in oldcols): collection.hide_render=True
        if any(c.hide_viewport for c in oldcols): collection.hide_viewport=True
        if obj.name not in collection.objects: collection.objects.link(obj)
        for c in oldcols: c.objects.unlink(obj); emptied_collections.add(c)
        obj['spacebuilder_source_name']=entry['object_name']; obj['spacebuilder_id']=entry['stable_id']
        obj['spacebuilder_route_reason']=entry['reason']
        obj.name=entry['category']+' · '+entry['space']+' · '+entry['display_name']
        if obj.data and not obj.data.get('spacebuilder_source_name'):
            obj.data['spacebuilder_source_name']=obj.data.name
            obj.data.name=obj.name+' · '+('数据' if language=='zh-CN' else 'Data')
        if obj.type=='MESH':
            # Geometry data stays intact; object identity, not display names, binds later operations.
            for modifier in obj.modifiers:
                if modifier.type=='NODES' and modifier.node_group:
                    old=modifier.node_group
                    if old.name not in group_copies:
                        group=old.copy(); group.name=('几何 · 保留轮廓挤出' if language=='zh-CN' else 'Geometry · Preserved extrusion')
                        for s in group.interface.items_tree:
                            if s.item_type=='SOCKET':
                                if s.name=='Height': s.name='高度' if language=='zh-CN' else 'Height'
                                if s.name=='Geometry': s.name='几何' if language=='zh-CN' else 'Geometry'
                        group_copies[old.name]=group
                    modifier.node_group=group_copies[old.name]
                    modifier.name='几何 · 原轮廓高度' if language=='zh-CN' else 'Geometry · Original contour height'
            if entry['geometry_route']=='transform_controls':
                bpy.context.view_layer.update()
                evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
                pivot=tuple((min(v[i] for v in evaluated.bound_box)+max(v[i] for v in evaluated.bound_box))/2 for i in range(3))
                geometry_controls(obj,language,pivot=pivot,relative=True)
                obj['spacebuilder_geometry_route']='geometry_nodes'
            else: obj['spacebuilder_geometry_route']='preserved_mesh_or_modifiers'
        else: obj['spacebuilder_geometry_route']='imported_asset' if obj.get('asset_id') else 'preserved_mesh_or_modifiers'
        if entry['material_route']=='parametric_surface':
            old=obj.material_slots[0].material
            if old.name not in materials:
                bsdf=next(n for n in old.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
                materials[old.name]=make_surface(entry['category']+' · '+entry['space']+' · '+('参数材质' if language=='zh-CN' else 'Surface'),language,tuple(bsdf.inputs['Base Color'].default_value),bsdf.inputs['Roughness'].default_value)
            obj.material_slots[0].link='OBJECT'; obj.material_slots[0].material=materials[old.name]
        elif obj.type=='MESH':
            for slot in obj.material_slots:
                mat=slot.material
                if mat and not mat.get('spacebuilder_source_name'):
                    mat['spacebuilder_source_name']=mat.name
                    mat.name=entry['category']+' · '+entry['space']+' · '+('原材质' if language=='zh-CN' else 'Original Material')
        report.append(dict(source_name=entry['object_name'],stable_id=entry['stable_id'],name=obj.name,geometry_route=entry['geometry_route'],material_route=entry['material_route'],reason=entry['reason']))
    for collection in emptied_collections:
        if not collection.objects and not collection.children: bpy.data.collections.remove(collection)
    embed_panel(language)
    bpy.context.scene['spacebuilder_enhancement']='editable-controls-v1'
    bpy.context.scene['spacebuilder_case_status']='work_in_progress_not_success_case'
    bpy.context.scene.frame_set(bpy.context.scene.frame_current); bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=output,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=output)
    Path(output+'.report.json').write_text(json.dumps(dict(saved_and_reopened=True,objects=report,ui_language=language),ensure_ascii=False,indent=2),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path); parser.add_argument('--mapping',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True); parser.add_argument('--blender',type=Path,required=True)
    args=parser.parse_args()
    try:
        validate_mapping(json.loads(args.mapping.read_text(encoding='utf-8-sig')))
        if args.output.suffix.lower()!='.blend' or args.output.exists() or Path(str(args.output)+'.report.json').exists(): raise ValueError('choose an unused .blend output path')
        if args.output.resolve()==args.source.resolve(): raise ValueError('cannot overwrite original')
        before=hashlib.sha256(args.source.read_bytes()).hexdigest()
        command=[str(args.blender),'--background','--factory-startup','--python-exit-code','1','--python',str(Path(__file__).resolve()),'--','--worker',str(args.source.resolve()),str(args.mapping.resolve()),str(args.output.resolve())]
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
        if hashlib.sha256(args.source.read_bytes()).hexdigest()!=before: raise ValueError('source changed during operation')
        if result.returncode: raise ValueError(result.stdout+'\n'+result.stderr)
        print(json.dumps(dict(ok=True,source_unchanged_sha256=before,output=str(args.output)),ensure_ascii=False))
    except Exception as exc:
        print(json.dumps(dict(ok=False,error=str(exc)),ensure_ascii=False)); return 1
    return 0


if __name__=='__main__':
    if '--worker' in sys.argv: worker(*sys.argv[sys.argv.index('--worker')+1:])
    else: sys.exit(main())

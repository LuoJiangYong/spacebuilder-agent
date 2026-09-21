"""Read-only Blender asset evidence. Run with Blender --background --factory-startup.

blender --background --factory-startup --disable-autoexec --python-exit-code 1
  --python inspect_asset.py -- source.glb report.json [--root OBJECT_NAME]
Output measurements are Blender world-axis extents, not semantic width/depth.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def bounds(points):
    if not points:
        return None
    if not all(math.isfinite(c) for p in points for c in p):
        raise ValueError('Non-finite geometry')
    low = [min(p[i] for p in points) for i in range(3)]
    high = [max(p[i] for p in points) for i in range(3)]
    return dict(min=low, max=high, extent_xyz=[high[i]-low[i] for i in range(3)])


def inventory_conflicts(entries):
    """Explicit identity/version entries; never infer identity from filenames."""
    identities, hashes, duplicates = {}, {}, []
    for entry in entries:
        key = (entry['asset_id'], entry['asset_revision'])
        digest = entry['sha256']
        if not all(isinstance(x, str) and x.strip() for x in (*key, digest)):
            raise ValueError('Identity, version and hash must be nonempty strings')
        if key in identities and identities[key] != digest:
            raise ValueError('Conflicting source for immutable version: '+str(key))
        if digest in hashes:
            duplicates.append(dict(first=list(hashes[digest]),duplicate=list(key),sha256=digest))
        identities[key] = digest
        hashes.setdefault(digest, key)
    return duplicates


def inspect(source, root_name=None):
    import bpy
    if source.suffix.lower() == '.blend':
        bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    elif source.suffix.lower() == '.glb':
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(source))
    else:
        raise ValueError('Only GLB and blend are supported')
    objects = list(bpy.context.scene.objects)
    if root_name:
        root = bpy.context.scene.objects.get(root_name)
        if root is None:
            raise ValueError('Missing root: '+root_name)
        objects = [root] + list(root.children_recursive)
    deps = bpy.context.evaluated_depsgraph_get()
    rows, all_points, images = [], [], {}
    for obj in objects:
        row = dict(name=obj.name, type=obj.type, parent=obj.parent.name if obj.parent else None,
                   asset_id=obj.get('asset_id'), instance_id=obj.get('instance_id'),
                   source_name=obj.get('spacebuilder_source_name'),
                   matrix_world=[list(r) for r in obj.matrix_world],
                   scale=list(obj.scale), modifiers=[dict(name=m.name,type=m.type) for m in obj.modifiers],
                   custom_parameters=[k for k in obj.keys() if k.startswith('sb_')],
                   shape_keys=list(obj.data.shape_keys.key_blocks.keys()) if obj.type=='MESH' and obj.data.shape_keys else [])
        if obj.type == 'MESH':
            evaluated = obj.evaluated_get(deps)
            mesh = evaluated.to_mesh()
            try:
                pts = [tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices]
                mesh.calc_loop_triangles()
                row.update(bounds=bounds(pts),vertices=len(mesh.vertices),triangles=len(mesh.loop_triangles))
                all_points.extend(pts)
            finally:
                evaluated.to_mesh_clear()
            row['materials'] = []
            for slot in obj.material_slots:
                mat = slot.material
                if not mat:
                    continue
                nodes = list(mat.node_tree.nodes) if mat.node_tree else []
                row['materials'].append(dict(name=mat.name, node_types=[n.bl_idname for n in nodes]))
                def collect(tree, seen):
                    if tree is None or tree.as_pointer() in seen:
                        return
                    seen.add(tree.as_pointer())
                    for n in tree.nodes:
                        if n.type == 'GROUP':
                            collect(n.node_tree, seen)
                        im = getattr(n, 'image', None)
                        if im:
                            packed = bool(im.packed_file or im.packed_files)
                            external = Path(bpy.path.abspath(im.filepath, library=im.library)) if im.filepath else None
                            images[im.name] = dict(name=im.name,size=list(im.size),packed=packed,
                                available=packed or im.source=='GENERATED' or bool(external and external.is_file()),
                                filepath=im.filepath)
                collect(mat.node_tree, set())
        rows.append(row)
    if not all_points:
        raise ValueError('No mesh vertices in selected scope')
    return dict(report_version='1', source=str(source), blender_version=bpy.app.version_string,
                measurement_frame=dict(up='Z', axes='Blender world XYZ',unit_system=bpy.context.scene.unit_settings.system,
                    scale_length=bpy.context.scene.unit_settings.scale_length,
                    note='Numeric extents are Blender units; semantic front and real-world dimensions require evidence. GLB axis conversion performed once by importer.'),
                selected_root=root_name,bounds=bounds(all_points),objects=rows,images=list(images.values()),
                checks=dict(file_read='passed',geometry_measurement='passed',
                    texture_files='passed' if all(i['available'] for i in images.values()) else 'failed',
                    semantic_parts='not_checked',installation='not_checked',visual='not_checked'))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--root')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    source=args.source.resolve(); output=args.output.resolve()
    if output.exists() or output==source:
        raise ValueError('Output must be a new file')
    before=sha(source)
    report=inspect(source,args.root)
    after=sha(source)
    if before!=after:
        raise RuntimeError('Source changed during inspection')
    report.update(sha256=after,source_unchanged=True)
    with output.open('x',encoding='utf-8') as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2,allow_nan=False)
    # Read-back proves evidence was written successfully.
    assert json.loads(output.read_text(encoding='utf-8'))['sha256']==before


if __name__=='__main__':
    main()

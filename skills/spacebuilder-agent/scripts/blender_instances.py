"""Private background-Blender worker for the finite instance-edit consumer.

Input is produced by scene_edit.py, never arbitrary browser code. Coordinates are
Blender world metres, row-major matrices. Only rigid placement and plain linked
Principled colour controls are supported; geometry and protected data stay native.
"""
import hashlib
import copy
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def matrix(value):
    return [[float(v) for v in row] for row in value]


def plain(value):
    if isinstance(value, (str, bool, int, float)) or value is None:
        return value
    if isinstance(value, bpy.types.ID):
        return {'datablock': value.name_full, 'type': value.bl_rna.identifier}
    try:
        return [plain(v) for v in value]
    except TypeError:
        return str(value)


def graph(tree, seen=None):
    seen = set() if seen is None else seen
    if tree is None or tree.as_pointer() in seen:
        return None
    seen.add(tree.as_pointer())
    return dict(nodes=[dict(type=n.bl_idname, name=n.name,
        inputs=[(s.name, plain(s.default_value)) for s in n.inputs if hasattr(s, 'default_value')],
        group=graph(n.node_tree, seen) if n.type == 'GROUP' else None) for n in tree.nodes],
        links=[(l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in tree.links])


def mesh(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = evaluated.to_mesh()
    try:
        return ([v.co.copy() for v in data.vertices], [list(p.vertices) for p in data.polygons], [m.original if m else None for m in data.materials])
    finally:
        evaluated.to_mesh_clear()


def materials(obj):
    if obj.type != 'MESH':
        return []
    return [m for m in mesh(obj)[2] if m is not None]


def colour_socket(mat):
    group=mat.node_tree.nodes.get('SB_Surface') if mat.use_nodes else None
    if group and group.type=='GROUP' and mat.get('spacebuilder_shader_route')=='principled_procedural_flat_blend':
        candidates=[s for s in group.inputs if s.name in ('基础颜色','Base Color') and not s.is_linked]
        if len(candidates)==1:return candidates[0]
    nodes = [n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'] if mat.use_nodes else []
    if len(nodes) != 1 or nodes[0].inputs['Base Color'].is_linked:
        return None
    return nodes[0].inputs['Base Color']


def colour(mat):
    socket=colour_socket(mat)
    return list(socket.default_value) if socket is not None else None


def controls(obj,binding=None):
    roles=(binding or {}).get('colour_roles',{})
    return [dict(key=m.get('spacebuilder_colour_key',next((key for key,name in roles.items() if name==m.name),m.name)), label=m.name, rgba=colour(m),
                 supported=colour(m) is not None) for m in dict.fromkeys(materials(obj))]


def object_state(obj, include_points=False):
    vertices, faces, mats = mesh(obj) if obj.type == 'MESH' else ([], [], [])
    return dict(matrix=matrix(obj.matrix_world), parent=obj.parent.name if obj.parent else None,
        geometry=digest([[list(v) for v in vertices], faces]),
        world_points=sorted({tuple(round(float(x),6) for x in (obj.matrix_world @ v)) for v in vertices}) if include_points else None,
        materials=[dict(key=m.get('spacebuilder_colour_key', m.name), graph=graph(m.node_tree),
                        diffuse=list(m.diffuse_color)) for m in mats if m],
        properties={k:plain(obj[k]) for k in obj.keys() if k != '_RNA_UI'},
        drivers=[(d.data_path, d.array_index, d.driver.expression,
            [(v.name, [(t.id.name if t.id else None, t.data_path) for t in v.targets]) for v in d.driver.variables])
            for d in (obj.animation_data.drivers if obj.animation_data else [])],
        modifiers=[dict(type=m.type, name=m.name,
            graph=graph(m.node_group) if m.type == 'NODES' else None) for m in obj.modifiers])


def capture(config):
    bpy.context.view_layer.update()
    instances = []
    all_ids = {}
    for obj in bpy.context.scene.objects:
        if obj.get('instance_id'):
            all_ids.setdefault(obj['instance_id'], []).append(obj.name)
    for binding in config['instances']:
        obj = bpy.data.objects.get(binding['object_name'])
        require(obj is not None and obj.type in ('MESH','EMPTY'), 'Missing instance root: ' + binding['instance_id'])
        geometry=bpy.data.objects.get(binding.get('mesh_name',binding['object_name']))
        require(geometry is not None and geometry.type=='MESH' and (geometry==obj or geometry in obj.children_recursive),'Invalid instance mesh mapping')
        iid = binding['instance_id']
        require(obj.get('instance_id') or binding.get('identity_evidence'),'Missing native identity requires explicit mapping evidence: '+iid)
        require(not obj.get('instance_id') or obj['instance_id'] == iid, 'Native instance identity conflict: ' + iid)
        require(not all_ids.get(iid) or set(all_ids[iid])<=set((obj.name,geometry.name)), 'Duplicate native instance identity: ' + iid)
        for field in ('asset_id', 'asset_revision'):
            require(not obj.get(field) or obj[field] == binding[field], 'Native asset binding conflict: ' + iid)
        instances.append(dict(instance_id=iid, asset_id=binding['asset_id'], asset_revision=binding['asset_revision'],
            instance_revision=binding['instance_revision'], room_ref=binding['room_ref'], label=binding['label'],
            matrix=matrix(obj.matrix_world), parent=obj.parent.name if obj.parent else None,
            colours=controls(geometry,binding), geometry=object_state(geometry)['geometry'],
            support=binding.get('support'), driven=bool(obj.animation_data and obj.animation_data.drivers)))
    mapped={b.get('mesh_name',b['object_name']) for b in config['instances']}
    return json.loads(json.dumps(dict(instances=instances, objects={o.name:object_state(o,o.name in mapped) for o in bpy.context.scene.objects},
                unit_system=bpy.context.scene.unit_settings.system, scale_length=bpy.context.scene.unit_settings.scale_length),allow_nan=False))


def match_frozen_capture(actual, expected):
    """Only account for the known load-time RNA/default differences of older scenes."""
    if actual == expected:
        return 'exact'
    if bpy.app.version < (5, 3, 0):
        return None
    from blender_editability import legacy_modifier_path
    normal = copy.deepcopy(actual)
    added = {'Thin Wall': False, 'Transmission Dispersion Scale': 0.0,
             'Transmission Dispersion Abbe Number': 20.0}

    def remove_defaults(graph, old):
        if not graph or not old:
            return
        for node, prior in zip(graph['nodes'], old['nodes']):
            if node['type'] == prior['type'] == 'ShaderNodeBsdfPrincipled':
                known = {item[0] for item in prior['inputs']}
                linked = {link[3] for link in graph['links'] if link[2] == node['name']}
                node['inputs'] = [[key, value] for key, value in node['inputs']
                                  if not (key in added and key not in known and key not in linked
                                          and value == added[key])]
            remove_defaults(node['group'], prior['group'])

    for name, row in normal['objects'].items():
        old = expected['objects'].get(name)
        if old is None:
            return None
        for driver, prior in zip(row['drivers'], old['drivers']):
            if legacy_modifier_path(driver[0]) == prior[0]:
                driver[0] = prior[0]
        for item, prior in zip(row['materials'], old['materials']):
            remove_defaults(item['graph'], prior['graph'])
    return 'compatible-rna-and-principled-defaults' if normal == expected else None


def clone_colour(obj, key, rgba, binding=None):
    from blender_editability import modifier_inputs, modifier_value, set_modifier_value
    name=(binding or {}).get('colour_roles',{}).get(key,key)
    candidates = [m for m in materials(obj) if m.get('spacebuilder_colour_key', m.name) == key or m.name==name]
    require(len(set(candidates)) == 1, 'Missing or ambiguous colour control: ' + key)
    original = candidates[0]
    require(colour(original) is not None, 'Linked/procedural colour is unsupported: ' + key)
    if max(abs(a-b) for a,b in zip(colour(original),rgba))<1e-6:return
    replacement = original.copy()
    replacement['spacebuilder_colour_key'] = key
    colour_socket(replacement).default_value = rgba
    replacement.diffuse_color = rgba
    obj.data = obj.data.copy()
    for slot in obj.material_slots:
        if slot.material == original:
            slot.material = replacement
    copied = {}
    def copy_tree(tree):
        if tree.as_pointer() in copied:
            return copied[tree.as_pointer()]
        result = tree.copy(); copied[tree.as_pointer()] = result
        for node in result.nodes:
            if node.type == 'GROUP' and node.node_tree:
                node.node_tree = copy_tree(node.node_tree)
            for socket in node.inputs:
                if getattr(socket, 'type', None) == 'MATERIAL' and socket.default_value == original:
                    socket.default_value = replacement
        return result
    for modifier in obj.modifiers:
        if modifier.type == 'NODES' and modifier.node_group:
            modifier.node_group = copy_tree(modifier.node_group)
            for socket_key in modifier_inputs(modifier):
                if modifier_value(modifier,socket_key) == original:
                    set_modifier_value(modifier,socket_key,replacement)
    obj.update_tag(refresh={'OBJECT','DATA','TIME'})
    bpy.context.scene.frame_set(bpy.context.scene.frame_current)
    bpy.context.view_layer.update()
    require(any(c['key'] == key and max(abs(a-b) for a,b in zip(c['rgba'],rgba)) < 1e-5
                for c in controls(obj,binding) if c['supported']), 'Native colour did not reach evaluated geometry: '+repr(controls(obj,binding)))


def surface_snap(obj, surface, apply=True, geometry=None):
    host = bpy.data.objects.get(surface['object_name'])
    require(host is not None and host != obj and host.type == 'MESH', 'Missing/invalid support mesh')
    normal = Vector(surface['normal']).normalized()
    verts, faces, _ = mesh(host)
    bvh = BVHTree.FromPolygons([host.matrix_world @ v for v in verts], faces, all_triangles=False)
    geometry=obj if geometry is None else geometry
    points = [geometry.matrix_world @ v for v in mesh(geometry)[0]]
    require(points, 'Empty target geometry')
    low = min(v.dot(normal) for v in points)
    contact = [v for v in points if v.dot(normal)-low <= 0.0001]
    require(len(contact) >= 3, 'Support requires a real planar contact footprint')
    offsets = []
    # Rays hit the explicit host only, not another nearby object.
    for point in contact:
        hit, hit_normal, _, _ = bvh.ray_cast(point + normal*100, -normal, 200)
        require(hit is not None and hit_normal.dot(normal) > .9, 'Contact footprint outside selected support face')
        offsets.append((hit-point).dot(normal))
    require(max(offsets)-min(offsets) < .0001, 'Nonplanar support contact is unsupported')
    offset = sum(offsets)/len(offsets)
    if apply:
        target = obj.matrix_world.copy();target.translation += normal*offset;obj.matrix_world = target
        bpy.context.view_layer.update()
    return dict(surface_id=surface['surface_id'], kind=surface['kind'], samples=len(contact), offset=offset,
                status='passed' if apply or abs(offset) < .0001 else 'failed', precision='draft_numeric_contact')


def rigid(before, target):
    a=Matrix(before);b=Matrix(target)
    require(all(abs(b[3][i]-[0,0,0,1][i]) < 1e-8 for i in range(4)), 'Non-affine target')
    rotation=b.to_3x3() @ a.to_3x3().inverted()
    require(abs(rotation.determinant()-1)<.0001 and
        max(abs((rotation.transposed() @ rotation)[i][j]-(i==j)) for i in range(3) for j in range(3)) < .0001,
        'Scaling/shear edits are unsupported; preserve native fit')
    require(abs(rotation[2][2]-1)<.0001, 'Only world-Z rotation is supported')


def apply_ops(config, operations):
    by_id={b['instance_id']:b for b in config['instances']}
    surfaces={s['surface_id']:s for s in config['surfaces']}
    contacts=[]; touched=set()
    for op in operations:
        if op['type'] == 'transform':
            binding=by_id[op['instance_id']];obj=bpy.data.objects[binding['object_name']]
            geometry=bpy.data.objects[binding.get('mesh_name',binding['object_name'])]
            require(binding.get('editable',True), 'Instance is protected')
            rigid(matrix(obj.matrix_world),op['matrix'])
            if op.get('support') != binding.get('support'):
                require(not (obj.animation_data and obj.animation_data.drivers) and not obj.constraints,
                        'Driven/constraint support reassignment unsupported; original relation retained')
                target=Matrix(op['matrix']);obj.parent=None;obj.matrix_world=target
                if op.get('support'):
                    surface=surfaces[op['support']]
                    require(surface['object_name'] not in {o.name for o in obj.children_recursive}, 'Cyclic support')
                    if surface['kind']=='table':
                        host_binding=next((b for b in config['instances'] if b.get('mesh_name',b['object_name'])==surface['object_name']),None)
                        obj.parent=bpy.data.objects[host_binding['object_name'] if host_binding else surface['object_name']]
                        obj.matrix_parent_inverse=obj.parent.matrix_world.inverted()
                    obj.matrix_world=target
                binding['support']=op.get('support')
            else:
                target=Matrix(op['matrix'])
                if obj.parent and not (obj.animation_data and obj.animation_data.drivers) and not obj.constraints:
                    obj.matrix_parent_inverse=obj.parent.matrix_world.inverted() @ target @ obj.matrix_basis.inverted()
                else:obj.matrix_world=target
            bpy.context.view_layer.update()
            require(max(abs(obj.matrix_world[i][j]-op['matrix'][i][j]) for i in range(4) for j in range(4))<.0001,
                    'Native driver/constraint cannot satisfy requested world target')
            if binding.get('support'):
                contacts.append(surface_snap(obj,surfaces[binding['support']],geometry=geometry))
            touched.add(obj.name)
        else:
            ids=[op['instance_id']] if op['scope']=='instance' else config['material_groups'][op['group_id']]
            for iid in ids:
                binding=by_id[iid];require(binding.get('editable',True),'Protected colour target')
                target=bpy.data.objects[binding.get('mesh_name',binding['object_name'])]
                clone_colour(target,op['material_key'],op['rgba'],binding);touched.update((binding['object_name'],target.name))
    bpy.context.view_layer.update()
    # Existing support relations must still hold after hosts move.
    for b in config['instances']:
        if b.get('support'):
            check=surface_snap(bpy.data.objects[b['object_name']],surfaces[b['support']],False,
                               bpy.data.objects[b.get('mesh_name',b['object_name'])])
            require(check['status']=='passed','Support lost: '+b['instance_id'])
            contacts.append(check)
    return contacts,touched


def export(config, output):
    original=bpy.context.window.scene
    runtime=bpy.data.scenes.new('Spacebuilder_Runtime_Export')
    created=[];derived_materials={}
    def runtime_material(material):
        if material is None:return None
        if material.get('spacebuilder_shader_route')!='principled_procedural_flat_blend':return material
        if material.as_pointer() in derived_materials:return derived_materials[material.as_pointer()]
        # Explicit runtime PBR derivative; original procedural/native graph is untouched.
        result=bpy.data.materials.new('Web_PBR_'+material.name);result.use_nodes=True
        shader=next(n for n in result.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        rgba=colour(material);require(rgba is not None,'Unsupported native surface colour')
        shader.inputs['Base Color'].default_value=rgba;result.diffuse_color=rgba
        surface=material.node_tree.nodes['SB_Surface']
        rough=next((s for s in surface.inputs if s.name in ('粗糙度','Roughness')),None)
        if rough is not None:shader.inputs['Roughness'].default_value=rough.default_value
        derived_materials[material.as_pointer()]=result;return result
    def evaluated_copy(source,name):
        verts,faces,mats=mesh(source);data=bpy.data.meshes.new(name)
        data.from_pydata(verts,[],faces);data.update()
        # Preserve evaluated material assignments, including GN Set Material output.
        evaluated=source.evaluated_get(bpy.context.evaluated_depsgraph_get());evaluated_mesh=evaluated.to_mesh()
        try:indices=[p.material_index for p in evaluated_mesh.polygons]
        finally:evaluated.to_mesh_clear()
        for mat in mats:data.materials.append(runtime_material(mat))
        for polygon,index in zip(data.polygons,indices):polygon.material_index=index
        obj=bpy.data.objects.new(name,data);runtime.collection.objects.link(obj);obj.matrix_world=source.matrix_world.copy();created.append(obj)
        return obj
    try:
        for binding in config['instances']:
            source=bpy.data.objects[binding['object_name']]
            root=bpy.data.objects.new(binding['instance_id'],None);runtime.collection.objects.link(root);created.append(root)
            root.matrix_world=source.matrix_world.copy()
            for key in ('instance_id','instance_revision','asset_id','asset_revision','room_ref'):root[key]=binding[key]
            child=evaluated_copy(bpy.data.objects[binding.get('mesh_name',binding['object_name'])],binding['instance_id']+'-mesh')
            world=child.matrix_world.copy();child.parent=root;child.matrix_world=world
        mapped={b.get('mesh_name',b['object_name']) for b in config['instances']}
        for name in config['display_objects']:
            source=bpy.data.objects.get(name);require(source is not None and source.type=='MESH','Missing display mesh: '+name)
            if name not in mapped:
                display=evaluated_copy(source,'display-'+name)
                if source.get('spacebuilder_id'):
                    display['spacebuilder_id']=source['spacebuilder_id']
        bpy.context.window.scene=runtime
        bpy.ops.export_scene.gltf(filepath=str(output),export_format='GLB',use_active_scene=True,export_extras=True,
            export_animations=False,export_yup=True,export_apply=True,export_materials='EXPORT',export_cameras=False,export_lights=False)
    finally:
        bpy.context.window.scene=original
        for obj in created:
            data=obj.data;bpy.data.objects.remove(obj,do_unlink=True)
            if data is not None and data.users==0:bpy.data.meshes.remove(data)
        bpy.data.scenes.remove(runtime)
        for material in derived_materials.values():bpy.data.materials.remove(material)


def main():
    args=sys.argv[sys.argv.index('--')+1:];payload=json.loads(Path(args[0]).read_text(encoding='utf-8'))
    config=payload['config'];output=Path(payload['output']);action=payload['action']
    if action=='verify_glb':
        expected=payload['expected'];bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=payload['glb'])
        roots={}
        for obj in bpy.context.scene.objects:
            if obj.get('instance_id'):
                require(obj['instance_id'] not in roots,'Repeated imported instance ID');roots[obj['instance_id']]=obj
        require(set(roots)=={b['instance_id'] for b in config['instances']},'GLB readback identity mismatch')
        errors=[]
        for binding in config['instances']:
            obj=roots[binding['instance_id']]
            meshes=[child for child in obj.children_recursive if child.type=='MESH']
            require(len(meshes)==1,'Unexpected runtime instance mesh structure')
            actual=[meshes[0].matrix_world @ v for v in mesh(meshes[0])[0]]
            wanted=[Vector(p) for p in expected['objects'][binding.get('mesh_name',binding['object_name'])]['world_points']]
            require(actual and wanted,'Empty geometry readback')
            def distance(points,targets):
                tree=KDTree(len(targets))
                for index,point in enumerate(targets):tree.insert(point,index)
                tree.balance();return max(tree.find(point)[2] for point in points)
            error=max(distance(actual,wanted),distance(wanted,actual))
            require(error<.00003,'GLB world geometry differs: '+binding['instance_id'])
            errors.append(error)
        (output/'native.json').write_text(json.dumps(dict(ok=True,instances=len(roots),maximum_world_error=max(errors),empty_process_import=True)),encoding='utf-8');return
    before=capture(config)
    if action=='verify':
        expected=payload['expected']
        if before!=expected:
            (output/'reopen-actual.json').write_text(json.dumps(before,ensure_ascii=False,indent=2),encoding='utf-8')
        require(before==expected,'Saved/reopened native state differs from verified state')
        result=dict(ok=True,state=before,saved_and_reopened=True)
    else:
        contacts=[];touched=set()
        if action in ('preview','apply'):
            contacts,touched=apply_ops(config,payload['operations'])
        after=capture(config)
        changed=[]
        for old,new in zip(before['instances'],after['instances']):
            if old!=new:changed.append(old['instance_id'])
            require(old['geometry']==new['geometry'],'Evaluated local geometry changed unexpectedly')
        # Parent motion can move descendants. Everything else must stay byte-semantically identical.
        allowed=set(touched)
        for name in list(allowed):allowed.update(o.name for o in bpy.data.objects[name].children_recursive)
        for name,state in before['objects'].items():
            if name not in allowed:require(after['objects'][name]==state,'Unselected object/material changed: '+name)
        if action=='apply':
            for b in config['instances']:
                if b['instance_id'] in changed:
                    b['instance_revision']=b['instance_revision']+'.'+payload['revision']
                    bpy.data.objects[b['object_name']]['instance_revision']=b['instance_revision']
                    geometry=bpy.data.objects[b.get('mesh_name',b['object_name'])]
                    if geometry.get('instance_id')==b['instance_id']:geometry['instance_revision']=b['instance_revision']
            # Export tagging and native revisions are included before final capture/save.
        if action in ('capture','apply'):
            export(config,output/'scene.glb')
            bpy.ops.wm.save_as_mainfile(filepath=str(output/'scene.blend'),check_existing=False)
            after=capture(config)
        result=dict(ok=True,before=before,state=after,config=config,changed=changed,contacts=contacts)
    (output/'native.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


if __name__=='__main__':
    main()

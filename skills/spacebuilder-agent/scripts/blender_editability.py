"""Blender-only helpers shared by construction and explicitly mapped scene upgrades."""
import hashlib
import json
from pathlib import Path
import re
import bpy

LABELS = {
    'wall': ('墙体', 'Walls'), 'slab': ('楼板', 'Slabs'), 'opening': ('门窗洞', 'Openings'),
    'root': ('空间构件', 'Space Components'), 'geometry': ('几何', 'Geometry'),
    'size': ('尺寸', 'Size'), 'offset': ('局部偏移', 'Local Offset'),
    'rotation': ('局部旋转', 'Local Rotation'), 'ratio': ('比例', 'Scale Ratio'),
    'pivot': ('缩放中心', 'Scale Pivot'),
    'length': ('长度', 'Length'), 'width': ('宽度', 'Width'), 'thickness': ('厚度', 'Thickness'),
    'height': ('高度', 'Height'), 'sill': ('窗台高度', 'Sill Height'),
    'x': ('位置 X', 'Position X'), 'y': ('位置 Y', 'Position Y'), 'z': ('标高 Z', 'Elevation Z'),
    'angle': ('平面旋转', 'Plan Rotation'), 'offset_along': ('沿墙偏移', 'Along-wall Offset'),
    'color': ('基础颜色', 'Base Color'), 'roughness': ('粗糙度', 'Roughness'),
    'texture_scale': ('纹理比例', 'Texture Scale'), 'texture_amount': ('纹理强度', 'Texture Amount'),
    'stylization': ('平涂强度', 'Flat Style Amount'), 'surface': ('表面', 'Surface'),
    'material': ('参数材质', 'Parametric Material'),
}


def label(key, language):
    return LABELS[key][0 if language == 'zh-CN' else 1]


def typed_inputs(modifier):
    # Blender 5.2 moved geometry-node inputs from ID properties to typed RNA.
    return getattr(getattr(modifier, 'properties', None), 'inputs', None)


def modifier_inputs(modifier):
    inputs = typed_inputs(modifier)
    if inputs is None:
        return tuple(key for key in modifier.keys() if re.fullmatch(r'Socket_\d+', key))
    return tuple(s.identifier for s in modifier.node_group.interface.items_tree
                 if s.item_type == 'SOCKET' and s.in_out == 'INPUT'
                 and hasattr(getattr(inputs, s.identifier, None), 'value'))


def modifier_value(modifier, identifier):
    inputs = typed_inputs(modifier)
    return modifier[identifier] if inputs is None else getattr(inputs, identifier).value


def set_modifier_value(modifier, identifier, value):
    inputs = typed_inputs(modifier)
    if inputs is None:
        modifier[identifier] = value
    else:
        getattr(inputs, identifier).value = value


def modifier_path(modifier, identifier):
    inputs = typed_inputs(modifier)
    if inputs is None:
        return modifier.path_from_id()+'["'+identifier+'"]'
    return getattr(inputs, identifier).path_from_id('value')


def legacy_modifier_path(path):
    return re.sub(r'^(modifiers\["(?:[^"\\]|\\.)*"\])\.properties\.inputs\.(Socket_\d+)\.value$',
                  r'\1["\2"]', path)


def fingerprint_value(value):
    if hasattr(value, 'to_list'):
        return value.to_list()
    if isinstance(value, bpy.types.bpy_prop_array):
        return list(value)
    if isinstance(value, bool):
        return int(value)
    return value


def fingerprint_inputs(modifier):
    inputs = typed_inputs(modifier)
    if inputs is None:
        # Preserve build-v1 fingerprints, including field attribute switches.
        return {key: fingerprint_value(value) for key, value in modifier.items() if key.startswith('Socket_')}
    result = {}
    for key in modifier_inputs(modifier):
        item = getattr(inputs, key)
        result[key] = fingerprint_value(item.value)
        for prop in ('use_attribute', 'attribute_name'):
            if hasattr(item, prop):
                result[key+'_'+prop] = fingerprint_value(getattr(item, prop))
    return result


def construction_signature(o,route):
    """The original build-v1 geometry fingerprint, shared with read-only inspection."""
    props={k:o[k] for k in o.keys() if k.startswith('sb_')}
    drivers=[]
    if o.animation_data:
        for fc in o.animation_data.drivers:
            drivers.append((legacy_modifier_path(fc.data_path),fc.array_index,fc.driver.expression,[(v.name,[(t.data_path,t.id.name if t.id else None) for t in v.targets]) for v in fc.driver.variables]))
    node_state=[]
    for m in o.modifiers:
        if m.type=='NODES' and m.node_group:
            node_state.append(dict(name=m.node_group.name,props=fingerprint_inputs(m),
                nodes=[(n.name,n.bl_idname,[(s.identifier,repr(s.default_value[:]) if hasattr(getattr(s,'default_value',None),'__len__') and not isinstance(s.default_value,str) else repr(getattr(s,'default_value',None))) for s in n.inputs]) for n in m.node_group.nodes],
                links=[(l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier) for l in m.node_group.links]))
    data=dict(vertices=[list(v.co) for v in o.data.vertices],faces=[list(p.vertices) for p in o.data.polygons],
              props=props,parent=o.parent.name if o.parent else None,drivers=drivers,
              transforms=[[round(float(x),6) for x in v] for v in (o.location,o.rotation_euler,o.scale)],
              modifiers=[(m.name,m.type,getattr(m,'operation',None),getattr(m,'object',None).name if getattr(m,'object',None) else None) for m in o.modifiers])
    if route=='geometry_nodes': data['geometry_nodes']=node_state
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def parameter_details(obj,route,language):
    """Read control paths/relationships; never assign a property or evaluate driver text."""
    labels={p['key']:p['label'] for p in json.loads(obj.get('spacebuilder_ui_parameters','[]'))}
    parameters={k[3:]:dict(value=float(obj[k]),label=labels.get(k,k)) for k in obj.keys()
                if k.startswith('sb_') and type(obj[k]) in (int,float)}
    drivers=[]
    if obj.animation_data:
        for fc in obj.animation_data.drivers:
            drivers.append(dict(data_path=fc.data_path,index=fc.array_index,expression=fc.driver.expression,
                type=fc.driver.type,valid=bool(fc.is_valid),muted=bool(fc.mute),
                variables=[dict(name=v.name,type=v.type,targets=[dict(element_id=t.id.get('spacebuilder_id') if t.id else None,data_path=t.data_path) for t in v.targets]) for v in fc.driver.variables]))
    modifiers=[]
    for mod in obj.modifiers:
        row=dict(type=mod.type,enabled=bool(mod.show_viewport))
        if mod.type=='NODES' and mod.node_group:
            row['inputs']={}
            for key in ('size','offset','rotation','pivot'):
                socket=next((s for s in mod.node_group.interface.items_tree if s.item_type=='SOCKET' and s.in_out=='INPUT' and s.name==label(key,language)),None)
                if socket and socket.identifier in modifier_inputs(mod):
                    row['inputs'][key]=dict(identifier=socket.identifier,value=list(modifier_value(mod,socket.identifier)),
                        path=modifier_path(mod,socket.identifier))
            row['node_types']=[n.bl_idname for n in mod.node_group.nodes]
            nodes=list(mod.node_group.nodes)
            row['graph']=[dict(type=n.bl_idname,mode=getattr(n,'mode',None),operation=getattr(n,'operation',None),
                defaults={s.name:float(s.default_value) if isinstance(s.default_value,(int,float)) else list(s.default_value)
                          for s in n.inputs if not s.is_linked and s.name in ('Translation','Rotation','Scale') and hasattr(s,'default_value')}) for n in nodes]
            row['links']=[(nodes.index(l.from_node),l.from_socket.name,nodes.index(l.to_node),l.to_socket.name) for l in mod.node_group.links]
        if mod.type=='BOOLEAN':
            row.update(operation=mod.operation,solver=mod.solver,object_id=mod.object.get('spacebuilder_id') if mod.object else None)
        modifiers.append(row)
    unit_vertices={tuple(v.co) for v in obj.data.vertices}
    unit_cube=unit_vertices=={(x,y,z) for x in (-.5,.5) for y in (-.5,.5) for z in (-.5,.5)} and len(obj.data.polygons)==6 and all(len(p.vertices)==4 for p in obj.data.polygons)
    fingerprint=construction_signature(obj,route)
    return dict(element_id=obj['spacebuilder_id'],label=obj.name,parameters=parameters,drivers=drivers,modifiers=modifiers,
                signature=fingerprint,saved_signature=obj.get('spacebuilder_signature'),signature_matches=fingerprint==obj.get('spacebuilder_signature'),
                unit_cube=unit_cube,parented=obj.parent is not None,constraints=len(obj.constraints),
                animated=bool(obj.animation_data and (obj.animation_data.action or len(obj.animation_data.nla_tracks))),
                scale=list(obj.scale),rotation=list(obj.rotation_euler),
                shader_inputs=[s.name for s in obj.active_material.node_tree.nodes['SB_Surface'].inputs]
                    if obj.active_material and obj.active_material.use_nodes and obj.active_material.node_tree.nodes.get('SB_Surface') else [])


def parameter_ui(obj, language):
    records=[]
    for key in list(obj.keys()):
        if not key.startswith('sb_') or not isinstance(obj[key], (int, float)):
            continue
        role=key[3:]
        if role not in LABELS: continue
        obj[key]=float(obj[key])
        positive=role in ('length','width','height','thickness')
        name=label('offset_along' if role=='offset' else role,language)
        ui=obj.id_properties_ui(key)
        options=dict(description=name, soft_min=0 if positive else -10, soft_max=20)
        if positive: options['min']=0.0001
        if role=='sill': options['min']=0.0
        options['subtype']='ANGLE' if role=='angle' else 'DISTANCE'
        ui.update(**options)
        records.append({'key':key,'label':name})
    obj['spacebuilder_ui_parameters']=json.dumps(records,ensure_ascii=False)


def component_collection(kind, space, language):
    def child(parent,name):
        found=parent.children.get(name)
        if found: return found
        c=bpy.data.collections.new(name); parent.children.link(c); return c
    root=child(bpy.context.scene.collection,label('root',language))
    category=child(root,label(kind,language))
    return child(category,space)


def geometry_controls(obj, language, name=None, pivot=(0.,0.,0.), relative=False):
    """Transform input geometry, preserving editable source and existing modifiers."""
    group=bpy.data.node_groups.new(name or label('geometry',language)+' · '+obj.name,'GeometryNodeTree')
    group.interface.new_socket(name=label('geometry',language),in_out='INPUT',socket_type='NodeSocketGeometry')
    sockets={}
    for key,default in [('size',(1,1,1)),('offset',(0,0,0)),('rotation',(0,0,0)),('pivot',pivot)]:
        socket=group.interface.new_socket(name=label('ratio' if key=='size' and relative else key,language),in_out='INPUT',socket_type='NodeSocketVector')
        socket.default_value=default
        if key=='size': socket.min_value=.0001; socket.max_value=10000
        sockets[key]=socket.identifier
    group.interface.new_socket(name=label('geometry',language),in_out='OUTPUT',socket_type='NodeSocketGeometry')
    inp=group.nodes.new('NodeGroupInput'); inp.location=(-300,0); inp.label=label('geometry',language)
    negative=group.nodes.new('ShaderNodeVectorMath'); negative.operation='SCALE'; negative.inputs['Scale'].default_value=-1; negative.location=(-300,-260)
    group.links.new(inp.outputs[label('pivot',language)],negative.inputs[0])
    pre=group.nodes.new('GeometryNodeTransform'); pre.location=(-60,-220)
    group.links.new(inp.outputs[0],pre.inputs['Geometry']); group.links.new(negative.outputs[0],pre.inputs['Translation'])
    transform=group.nodes.new('GeometryNodeTransform'); transform.location=(180,0)
    group.links.new(pre.outputs['Geometry'],transform.inputs['Geometry'])
    for key,target in [('size','Scale'),('offset','Translation'),('rotation','Rotation')]:
        group.links.new(inp.outputs[label('ratio' if key=='size' and relative else key,language)],transform.inputs[target])
    post=group.nodes.new('GeometryNodeTransform'); post.location=(400,0)
    group.links.new(transform.outputs['Geometry'],post.inputs['Geometry']); group.links.new(inp.outputs[label('pivot',language)],post.inputs['Translation'])
    out=group.nodes.new('NodeGroupOutput'); out.location=(620,0); group.links.new(post.outputs['Geometry'],out.inputs[0])
    modifier=obj.modifiers.new(label('geometry',language)+' · '+label('size',language),'NODES'); modifier.node_group=group
    for key,value in [('size',(1.,1.,1.)),('offset',(0.,0.,0.)),('rotation',(0.,0.,0.)),('pivot',pivot)]:
        set_modifier_value(modifier,sockets[key],value)
    obj['spacebuilder_geometry_route']='geometry_nodes'
    return modifier,sockets


def make_surface(name, language, color=(.72,.70,.66,1), roughness=.65):
    """A node group exposes color, texture frequency/amount and a flat-style blend."""
    material=bpy.data.materials.new(name); material.use_nodes=True; material.diffuse_color=color
    tree=material.node_tree; tree.nodes.clear()
    group=bpy.data.node_groups.new(name+' · '+label('surface',language),'ShaderNodeTree')
    for key,typ,default,lo,hi in [
        ('color','NodeSocketColor',color,None,None),('roughness','NodeSocketFloat',roughness,0,1),
        ('texture_scale','NodeSocketFloat',4.,.01,1000),('texture_amount','NodeSocketFloat',0.,0,1),
        ('stylization','NodeSocketFloat',0.,0,1)]:
        socket=group.interface.new_socket(name=label(key,language),in_out='INPUT',socket_type=typ)
        socket.default_value=default
        if lo is not None: socket.min_value=lo; socket.max_value=hi
    group.interface.new_socket(name=label('surface',language),in_out='OUTPUT',socket_type='NodeSocketShader')
    n=group.nodes; l=group.links
    inp=n.new('NodeGroupInput'); inp.location=(-700,0)
    coord=n.new('ShaderNodeTexCoord'); coord.location=(-700,-220)
    noise=n.new('ShaderNodeTexNoise'); noise.location=(-450,-180)
    l.new(coord.outputs['Object'],noise.inputs['Vector']); l.new(inp.outputs[label('texture_scale',language)],noise.inputs['Scale'])
    mix=n.new('ShaderNodeMixRGB'); mix.blend_type='MULTIPLY'; mix.location=(-220,100)
    l.new(inp.outputs[label('texture_amount',language)],mix.inputs[0]); l.new(inp.outputs[label('color',language)],mix.inputs[1]); l.new(noise.outputs['Fac'],mix.inputs[2])
    bsdf=n.new('ShaderNodeBsdfPrincipled'); bsdf.location=(20,120)
    l.new(mix.outputs[0],bsdf.inputs['Base Color']); l.new(inp.outputs[label('roughness',language)],bsdf.inputs['Roughness'])
    emission=n.new('ShaderNodeEmission'); emission.location=(20,-160); l.new(mix.outputs[0],emission.inputs['Color'])
    blend=n.new('ShaderNodeMixShader'); blend.location=(320,100)
    l.new(inp.outputs[label('stylization',language)],blend.inputs[0]); l.new(bsdf.outputs[0],blend.inputs[1]); l.new(emission.outputs[0],blend.inputs[2])
    out=n.new('NodeGroupOutput'); out.location=(540,100); l.new(blend.outputs[0],out.inputs[0])
    node=tree.nodes.new('ShaderNodeGroup'); node.node_tree=group; node.name='SB_Surface'; node.label=label('material',language)
    output=tree.nodes.new('ShaderNodeOutputMaterial'); output.location=(350,0); tree.links.new(node.outputs[0],output.inputs['Surface'])
    material['spacebuilder_shader_route']='principled_procedural_flat_blend'
    return material


def embed_panel(language):
    scene=bpy.context.scene; scene['spacebuilder_ui_language']=language
    if 'spacebuilder_auto_panel' not in scene: scene['spacebuilder_auto_panel']=True
    text=bpy.data.texts.get('Spacebuilder_Controls.py') or bpy.data.texts.new('Spacebuilder_Controls.py')
    text.clear(); text.write(Path(__file__).with_name('control_panel.py').read_text(encoding='utf-8'))
    text.use_module=False
    note=bpy.data.texts.get('使用说明' if language=='zh-CN' else 'Controls Help') or bpy.data.texts.new('使用说明' if language=='zh-CN' else 'Controls Help')
    note.clear()
    note.write('统一面板：本机安装Spacebuilder本地启动模块后，打开标记工程会自动显示N侧栏“空间构建”。面板中可关闭自动显示。新机器未安装模块时，在文本编辑器运行内嵌 Spacebuilder_Controls.py 即可用于当前会话。\n不需要开启所有blend文件自动运行脚本。参数和节点已保存在工程中，未加载面板仍可通过修改器/节点/自定义属性调整。\n' if language=='zh-CN' else 'With the local Spacebuilder startup module installed, marked projects automatically show the sidebar. Disable auto-show in the panel if desired. On another machine run the embedded Spacebuilder_Controls.py once per session. No global blend-file auto-execution is needed.\n')

"""Blender-only helpers shared by construction and explicitly mapped scene upgrades."""
import json
from pathlib import Path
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
    for key,value in [('size',(1.,1.,1.)),('offset',(0.,0.,0.)),('rotation',(0.,0.,0.)),('pivot',pivot)]: modifier[sockets[key]]=value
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

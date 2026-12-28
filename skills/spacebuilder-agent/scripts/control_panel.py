"""Blender sidebar. Can run manually or be explicitly installed as a local startup module."""
import json
import bpy
from bpy.app.handlers import persistent

_sidebar_attempts=0

def open_control_sidebar():
    global _sidebar_attempts
    retry=False
    manager=getattr(bpy.context,'window_manager',None)
    if manager is None: return None  # Startup registration runs with a restricted context.
    for window in manager.windows:
        scene=window.scene
        if 'spacebuilder_ui_language' not in scene or not scene.get('spacebuilder_auto_panel',True): continue
        category='空间构建' if scene.get('spacebuilder_ui_language')=='zh-CN' else 'Spacebuilder'
        for area in window.screen.areas:
            if area.type!='VIEW_3D': continue
            area.spaces.active.show_region_ui=True
            for region in area.regions:
                if region.type=='UI':
                    if not bpy.app.background:
                        try: region.active_panel_category=category
                        except (RuntimeError,ValueError,AttributeError): retry=True
            area.tag_redraw()
    _sidebar_attempts+=1
    return .25 if retry and _sidebar_attempts<12 else None


@persistent
def spacebuilder_load_post(_):
    global _sidebar_attempts
    _sidebar_attempts=0
    if 'spacebuilder_ui_language' not in bpy.context.scene: return
    _register_panel()
    open_control_sidebar()
    if not bpy.app.background and not bpy.app.timers.is_registered(open_control_sidebar):
        bpy.app.timers.register(open_control_sidebar,first_interval=.25)


def shared_slot(slot, mesh):
    # A material may have just one DATA user, shared by several chairs.
    return slot.material.users > 1 or (slot.link == 'DATA' and mesh.data.users > 1)


def controls_for(selected):
    root = selected
    parent = selected
    while parent is not None:
        if parent.type == 'EMPTY' and parent.get('asset_id'):
            root = parent
            break
        parent = parent.parent
    mesh = selected if selected.type == 'MESH' else None
    if mesh is None and root.type == 'EMPTY':
        children = [c for c in root.children_recursive if c.type == 'MESH']
        if len(children) == 1:
            mesh = children[0]
    return root, mesh


class SPACEBUILDER_OT_unique_material(bpy.types.Operator):
    bl_idname='spacebuilder.unique_material'
    bl_label='独立当前材质 / Make Material Unique'
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        if not context.object or context.mode != 'OBJECT': return False
        _, obj = controls_for(context.object)
        return bool(obj and not obj.library and obj.active_material
                    and shared_slot(obj.material_slots[obj.active_material_index], obj))

    def execute(self,context):
        _, obj = controls_for(context.object)
        index = obj.active_material_index
        # Keep DATA slots compatible with subsequent native inspection.
        if obj.material_slots[index].link == 'DATA' and (obj.data.users > 1 or obj.data.library):
            obj.data = obj.data.copy()
        obj.material_slots[index].material = obj.material_slots[index].material.copy()
        return {'FINISHED'}


class SPACEBUILDER_PT_controls(bpy.types.Panel):
    bl_idname='SPACEBUILDER_PT_controls'
    bl_label='空间构建 / Spacebuilder'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='空间构建'

    @classmethod
    def poll(cls,context): return 'spacebuilder_ui_language' in context.scene

    def draw(self,context):
        zh=context.scene.get('spacebuilder_ui_language','zh-CN')=='zh-CN'
        def tr(c,e): return c if zh else e
        layout=self.layout; selected=context.object
        if 'spacebuilder_auto_panel' in context.scene:
            layout.prop(context.scene,'["spacebuilder_auto_panel"]',text=tr('打开工程时显示面板','Show panel when opening project'))
        if selected is None:
            layout.label(text=tr('选择一个构件或资产','Select a component or asset')); return
        obj, mesh = controls_for(selected)
        layout.label(text=obj.name)
        route=obj.get('spacebuilder_geometry_route','preserved_mesh_or_modifiers')
        names={'geometry_nodes':tr('几何节点','Geometry Nodes'),'driver_mesh':tr('驱动器与修改器','Drivers and modifiers'),
               'preserved_mesh_or_modifiers':tr('保留原网格／修改器','Preserved mesh/modifiers'),'imported_asset':tr('导入资产：整体变换','Imported asset: root transform')}
        layout.label(text=names.get(route,route))
        self_draw = SPACEBUILDER_PT_controls.draw_geometry
        self_draw(layout, obj, tr, True)
        if mesh and mesh != obj and (mesh.get('spacebuilder_ui_parameters') or mesh.modifiers):
            layout.label(text=mesh.name)
            self_draw(layout, mesh, tr, False)
        if mesh:
            SPACEBUILDER_PT_controls.draw_materials(layout, mesh, tr)

    @staticmethod
    def draw_geometry(layout, obj, tr, root):
        params = json.loads(obj.get('spacebuilder_ui_parameters','[]'))
        for param in params:
            if param['key'] in obj: layout.prop(obj,'["'+param['key']+'"]',text=param['label'])
        for mod in obj.modifiers:
            if mod.type!='NODES' or not mod.node_group: continue
            box=layout.box(); box.label(text=mod.name)
            for socket in mod.node_group.interface.items_tree:
                if socket.item_type!='SOCKET' or socket.in_out!='INPUT' or socket.socket_type=='NodeSocketGeometry': continue
                inputs=getattr(getattr(mod,'properties',None),'inputs',None)
                value=getattr(inputs,socket.identifier,None) if inputs is not None else None
                if inputs is None:
                    if socket.identifier not in mod: continue
                    owner, prop = mod, '["'+socket.identifier+'"]'
                    path=mod.path_from_id()+prop
                else:
                    if not hasattr(value,'value'): continue
                    owner, prop = value, 'value'
                    path=value.path_from_id(prop)
                driven=bool(obj.animation_data and any(fc.data_path==path for fc in obj.animation_data.drivers))
                if driven: continue  # The authoritative controls are the object parameters above.
                row=box.row(); row.prop(owner,prop,text=socket.name)
        if root and not params:
            box=layout.box(); box.label(text=tr('整体位置／旋转／比例','Object transform'))
            box.prop(obj,'location',text=tr('位置','Location')); box.prop(obj,'rotation_euler',text=tr('旋转','Rotation')); box.prop(obj,'scale',text=tr('比例','Scale'))
    @staticmethod
    def draw_materials(layout, mesh, tr):
        for index, slot in enumerate(mesh.material_slots):
            material = slot.material
            if not material: continue
            box=layout.box(); box.label(text=material.name)
            if shared_slot(slot, mesh):
                box.label(text=tr('共享材质，修改影响其他构件','Shared material affects other objects'))
                if index == mesh.active_material_index:
                    box.operator('spacebuilder.unique_material',text=tr('独立当前材质','Make Material Unique'))
                else:
                    box.label(text=tr('请先选中该材质槽','Select this material slot first'))
                continue
            node=material.node_tree.nodes.get('SB_Surface') if material.use_nodes else None
            if node:
                for socket in node.inputs:
                    if not socket.is_linked: box.prop(socket,'default_value',text=socket.name)
            elif material.use_nodes:
                bsdf=next((n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
                if bsdf:
                    tint = material.node_tree.nodes.get('SpaceBuilder · 单件色调')
                    colour = bsdf.inputs['Base Color']
                    if (tint and tint.type == 'MIX_RGB' and tint.blend_type == 'MULTIPLY'
                            and not tint.mute and colour.is_linked and colour.links[0].from_node == tint
                            and not tint.inputs[0].is_linked and tint.inputs[0].default_value == 1
                            and tint.inputs[1].is_linked and not tint.inputs[2].is_linked):
                        box.prop(tint.inputs[2], 'default_value', text=tr('单件贴图色调','Texture tint'))
                    for key,title in [('Base Color',tr('颜色','Color')),('Roughness',tr('粗糙度','Roughness')),('Metallic',tr('金属度','Metallic'))]:
                        if not bsdf.inputs[key].is_linked: box.prop(bsdf.inputs[key],'default_value',text=title)
                box.label(text=tr('原贴图节点保留；更多参数见着色器编辑器','Original textures retained; see Shader Editor'))


def _register_panel():
    previous=getattr(bpy.types,'SPACEBUILDER_PT_controls',None)
    if previous: bpy.utils.unregister_class(previous)
    scene=getattr(bpy.context,'scene',None)
    zh=scene is None or scene.get('spacebuilder_ui_language','zh-CN')=='zh-CN'
    SPACEBUILDER_PT_controls.bl_label='空间构建' if zh else 'Spacebuilder'
    SPACEBUILDER_PT_controls.bl_category='空间构建' if zh else 'Spacebuilder'
    bpy.utils.register_class(SPACEBUILDER_PT_controls)


def register():
    old_operator=getattr(bpy.types,'SPACEBUILDER_OT_unique_material',None)
    if old_operator: bpy.utils.unregister_class(old_operator)
    bpy.utils.register_class(SPACEBUILDER_OT_unique_material)
    _register_panel()
    for handler in list(bpy.app.handlers.load_post):
        if getattr(handler,'__name__','')=='spacebuilder_load_post': bpy.app.handlers.load_post.remove(handler)
    bpy.app.handlers.load_post.append(spacebuilder_load_post)
    open_control_sidebar()


def unregister():
    for handler in list(bpy.app.handlers.load_post):
        if getattr(handler,'__name__','')=='spacebuilder_load_post': bpy.app.handlers.load_post.remove(handler)
    if bpy.app.timers.is_registered(open_control_sidebar): bpy.app.timers.unregister(open_control_sidebar)
    for name in ('SPACEBUILDER_PT_controls','SPACEBUILDER_OT_unique_material'):
        cls=getattr(bpy.types,name,None)
        if cls: bpy.utils.unregister_class(cls)


if __name__=='__main__': register()

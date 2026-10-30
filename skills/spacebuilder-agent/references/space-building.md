# 参数化建筑草稿

当前支持水平直墙、矩形楼板和矩形墙洞，使用独立Blender后台进程生成新.blend。默认使用几何节点控制尺寸及局部变换，自定义属性与驱动器连接尺寸和世界位置；洞口保留Boolean修改器与独立切割体。材质采用着色器节点组，统一面板连接原生参数。详见[可编辑性路由](blender-editability.md)，不执行任意生成代码。

输入仍在图上坐标时，可先用[平面资料配准](plan-registration.md)得到新C1。配准不生成build-config或实际基底，不补高度/厚度/门洞等未知；本构建器的显式绑定、单位和unresolved限制继续有效。

配置geometry_route默认为geometry_nodes；选择driver_mesh必须提供非空route_reason。ui_language支持zh-CN/en；绑定可提供display_name和space_label，稳定element_id不变。局部更新不支持切换路由或语言，应创建新草稿版本。

## 构建绑定

C1仍是尺寸与位置的来源。[build-config.schema.json](../assets/schemas/build-config.schema.json)绑定project_id/scene_id/scene_revision和element_id，把Measure明确映射为建模参数；这是执行侧配置，不复制另一套尺寸值，不改变C1/C2/C3版本。

|类型|C1 geometry|dimensions参数|
|---|---|---|
|wall|axis：墙中心线起点origin、水平单位direction|length、thickness、height|
|slab|axis：矩形楼板顶面左下角origin、长度方向direction|length、width、thickness；板向下生长|
|opening|必须null，位置由host派生|width、height、offset（沿墙起点到洞口左侧）、sill（相对墙底）；host_id绑定wall|

所有角色引用必须出现在该C1 element.measure_refs中。长度严格为正，offset/sill可为0；洞口不得超出墙长或墙高。图纸层高不能直接默认为墙高，应先明确净高、楼板与标高关系。C1空间轮廓是规划参考，本构建器不自动将boundary变成任意多边形楼板。

仅接受米制Z向上/-Y前向场景；Measure可以m/mm/cm，会显式换算。未知尺度或参数拒绝构建。暂估尺度可形成草稿但不代表精确；当前有unresolved的C1先解决相关依赖，或独立派生范围明确的新规划，不删除真实问题骗过检查。配置未绑定的C1元素在报告unbuilt_elements列出，不声称全屋完成。

## 生成与调整

在Skill目录运行（命令中所有路径替换为实际文件，包含空格时加引号）：

```text
python scripts/build_space.py plan.json --config build-config.json --blender "/path/to/blender" --output draft-r1.blend
```

父目录需存在，输出.blend及同名.report.json须不存在。生成在空白后台场景中执行，不操作当前打开的Blender窗口。成功后保存并重新打开，再写几何包围盒、驱动器数、规划版本和未构建项报告。异常时不把残留文件称为成功，原文件保持不变。

Blender对象自定义属性sb_length/sb_thickness/sb_height等控制几何；sb_x/y/z/angle控制位置/方向，angle为弧度。opening的sb_width/height/offset/sill控制洞口，位置跟随host。切割体隐藏，修改时可通过对象列表找到；不要删除或应用Boolean后仍期待同样的参数行为。单位均为米。

本机模型状态与目标规划分开；手工调整不会自动回写C1。参数可调整不意味着任意拓扑编辑都能同步。

## 局部更新及保护

```text
python scripts/build_space.py plan-r2.json --config build-r2.json --blender "/path/to/blender" --base draft-r1.blend --update south --update door --output draft-r2.blend
```

更新使用新scene_revision、相同项目与场景，明确--update元素列表；host更新必须带上其洞口。未选元素的构建数据变化会被拒绝。当前只更新同一组元素的参数/位置，不支持新增、删除、换类型或换host；这些操作需要新建隔离草稿。

选中对象的参数、网格、变换、驱动器或主要修改器关系被人工改变时，指纹冲突会拒绝更新，保留原工程。未选对象和用户新增对象保持；材质等不被重建。该指纹不是所有Blender属性的完整审计，也不具备自动冲突合并。不能以保存成功声称所有人工编辑都经过验证。

## 范围和交付

合成输入见[plan](../assets/examples/build-demo/plan.json)及[config](../assets/examples/build-demo/config.json)，不使用客户户型。生成后检查墙厚/高度、楼板上下标高、门洞贯通与门楣、房间尺寸与来源，再决定是否可用于资产任务。
当前不自动消除墙角重叠、不布置门窗框/玻璃或家具、不处理曲墙/斜墙/异形板，不是施工模型；重叠洞口及复杂布尔需另行验证。下游GLB导出、资产安装及完整往返仍由后续批次负责。

# 参数化建筑草稿

已有有效基底仅需查看结构可调项/改动影响时，用[参数能力与只读预览](parameter-preview.md)，不调用构建或更新来代替只读检查。预览没有应用入口，实际编辑另按任务范围和版本验证。

当前支持水平直墙、矩形楼板和矩形墙洞，使用独立Blender后台进程生成新.blend。默认使用几何节点控制尺寸及局部变换，自定义属性与驱动器连接尺寸和世界位置；洞口保留Boolean修改器与独立切割体。材质采用着色器节点组，统一面板连接原生参数。详见[可编辑性路由](blender-editability.md)，不执行任意生成代码。

输入仍在图上坐标时，可先用[平面资料配准](plan-registration.md)得到新C1。配准不生成build-config或实际基底，不补高度/厚度/门洞等未知；本构建器的显式绑定、单位和unresolved限制继续有效。

配置geometry_route默认为geometry_nodes；选择driver_mesh必须提供非空route_reason。ui_language支持zh-CN/en；绑定可提供display_name和space_label，稳定element_id不变。局部更新不支持切换路由或语言，应创建新草稿版本。

## 从共同空间接续一个房间

配准C1中的高度、墙厚、板厚、洞口或完成面仍未知时，先按实际资料补足依据；设计草稿使用design/assumed等原性质，不升级为实测或用户确认。明确boundary表示内侧、中心线还是外侧，并确定墙端对接、板顶/底及墙底/顶基准；再将轴线/标高写入同身份的新C1版本和显式绑定，不从图上线宽补墙厚。旧C1及其问题保留，相关问题只有取得明确依据/限定后才能解决。当前没有自动将轮廓布墙、封角或回写编辑的引擎。

可回放例见[父C1](../assets/examples/space-base-demo/registered-plan.json)、[设计补充](../assets/examples/space-base-demo/design-spec.md)、[新C1](../assets/examples/space-base-demo/plan.json)及[绑定](../assets/examples/space-base-demo/config.json)。该合成例沿F1-A同一4×2m平面，明确墙/板/门窗与标高后构建7个构件；顶棚候选保留unbuilt，不代表全屋完成。它不提供189的尺寸事实。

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

父目录需存在，输出.blend及同名.report.json须不存在。生成在禁止blend脚本自动执行的独立后台场景中进行，不操作当前Blender窗口。成功后保存并重新打开、核对输入/基底未变及输出hash，再最后写回读报告；Blender退出0而文件/证据缺失不会算成功。异常可能留.blend，缺完整报告不算交付，换新路径处理，不覆盖原件。

工程内嵌Spacebuilder_Plan.json、Spacebuilder_BuildConfig.json，作为这次构建的规范化快照；报告含原输入文件hash、内嵌快照hash、输出hash、Blender版本、坐标框架、尺寸来源声明、空间ID、求值包围盒和未构建项。原文档内容不由构建器独立核实；包围盒不证明门窗贯通或安装合格。build_manifest_version/build_report_version=1为执行追溯版本，C1/C2/C3与build-config仍0.1。

快照中local_ref沿用输入C1的解释根，引用原图仍须提供该输入资料包根；不相对.blend位置猜文件。交付时保留实际C1/配置与来源包，内嵌快照不能取代原资料。通用来源包重定位/只读上下文接续依当前真实能力处理。

Blender对象自定义属性sb_length/sb_thickness/sb_height等控制几何；sb_x/y/z/angle控制位置/方向，angle为弧度。opening的sb_width/height/offset/sill控制洞口，位置跟随host。切割体隐藏，修改时可通过对象列表找到；不要删除或应用Boolean后仍期待同样的参数行为。单位均为米。

本机模型状态与目标规划分开；手工调整不会自动回写C1或内嵌快照。宿主洞口联动以sb位置/角度/尺寸为准；GN局部偏移/旋转不是完整安装约束，修改后重验。四墙/板不会因单个构件尺寸变化自动重排，参数可调整不意味着任意拓扑编辑或房间尺寸链都能同步。

## 局部更新及保护

```text
python scripts/build_space.py plan-r2.json --config build-r2.json --blender "/path/to/blender" --base draft-r1.blend --update south --update door --output draft-r2.blend
```

更新使用新scene_revision、相同项目与场景，明确--update元素列表；host更新必须带上其洞口。未选元素的构建数据变化会被拒绝。当前只更新同一组元素的参数/位置，不支持新增、删除、换类型或换host；这些操作需要新建隔离草稿。

基底须带build_manifest_version=1及相同coordinate_frame。旧工程缺少该证据、或frame变化时明确拒绝局部更新，保留旧文件并新建草稿；不猜旧原点/坐标或静默迁移。绑定type也必须与C1 element.kind相符。

选中对象的参数、网格、变换、驱动器或主要修改器关系被人工改变时，指纹冲突会拒绝更新，保留原工程。未选对象和用户新增对象保持；材质等不被重建。该指纹不是所有Blender属性的完整审计，也不具备自动冲突合并。不能以保存成功声称所有人工编辑都经过验证。

## 范围和交付

早期基础合成输入见[plan](../assets/examples/build-demo/plan.json)及[config](../assets/examples/build-demo/config.json)，完整平面接续例见本页上方，不使用客户户型。生成后独立重开，在求值几何检查墙厚/高度、板顶/底与墙底、门窗贯通/门楣/窗台、室内净空及墙角覆盖；扰动关键参数、恢复并再重开。另看实际预览，不能只凭包围盒漏掉角部缺口，再决定是否用于资产任务。
当前不自动消除墙角重叠、不布置门窗框/玻璃或家具、不处理曲墙/斜墙/异形板，不是施工模型；重叠洞口及复杂布尔需另行验证。下游GLB导出、资产安装及完整往返仍由后续批次负责。

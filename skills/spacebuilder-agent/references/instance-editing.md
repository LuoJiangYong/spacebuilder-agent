# 有限实例调整与真实Web回载

用于已获准修改既有原生场景的任务。提供世界坐标移动、绕Z旋转、明确地/墙/台面支撑、单实例或明确材质组改色，以及真实预检、部分应用、副本保存重开、GLB空白回读和V0/V1浏览。不是任意模型参数化、墙体联动、完整网站方案或渲染器。

## 采用真实输入

先读取C1/C2/C3和实际blend。用[实例工程说明](../assets/schemas/instance-project.schema.json)描述一项工作台任务及明确的原生实例根/实际网格映射，模型hash须匹配真实C3文件证据。`object_name`只作定位；稳定instance_id、asset_id/revision、instance_revision和room_ref须与C3匹配。缺原生ID时先给显式identity_evidence，不按显示名猜身份；重名/重复ID、旧版本或C3矩阵冲突拒绝。

根的世界矩阵对应C3 placement；独立Fit保留在原生子层和C3 fit，不二次归一化。支持有父层及非均匀适配的有界实例，不承诺任意约束可解。原生驱动无法满足目标、曲面/非平面接触、任意缩放/形变均拒绝。

支撑面列surface_id、实际object_name、语义kind、明确单位法向和依据性质。对选定宿主求值网格的真实接触足迹发射射线，不找最近物体替代宿主。台面附属物按明确父关系跟随；变更宿主需显式support目标，驱动/约束不支持解除时保留原关系并说明。数值接触是草稿检查，不代表现场尺寸、软垫压缩、承重、开启或通行通过。

材质组列明确实例成员；不同原生材质通过逐实例colour_roles把同一逻辑角色绑定到实际材质名，不去掉名称后缀猜组。仅支持未连线Principled Base Color及本工具已识别的SB_Surface颜色输入。单实例/组修改会复制相应材质和GN材质引用，其他使用者保持。原生节点保留；SB_Surface的实时派生用显式PBR近似，程序纹理/风格和玻璃外观需单独核验，不承诺无损。

## 初始化与打开

以下路径均替换为本任务实际目录；通过脚本绝对路径运行，无需重装Skill：

```text
python scene_edit.py init edit-project.json --project-root project --store edit-records --blender /path/to/blender
python workbench.py build project.json --project-root project --output task-view
python workbench.py serve task-view --project-root project --edit-store edit-records --blender /path/to/blender
```

初始化只写新目录，原C1/C2/C3/model保持。原生副本及GLB初次回读通过后才发布版本0。工作台链接进入绑定任务的实例页；原二维快照仍是原记录，实际新源/变更/C3以实例页和完成版本为准。关闭浏览器/服务后用同一store继续，不重新初始化，不换临时任务ID。

## 预览、所选应用与恢复

1. 选择实际实例，拖动或输入绝对位置/旋转；步进与语义支撑分开。拖动时相机互斥，键盘W/R仅在画布焦点生效。已锁标高不当可用参数。
2. 保存草稿仅追加项目记录。勾选本次操作后预检，后台打开真实原生副本计算，展示前后值、真实支撑检查和关联实例；没有写源。
3. “应用已预检的所选变更”即当前范围决定。使用[变更说明](../assets/schemas/instance-edit.schema.json)绑定operation_id、实际base_revision、逐实例预期版本和所选摘要；草稿/选择变化须重新预检。网页不传Python、shell或任意输出路径。
4. 重新核全部冻结输入与当前成功产物，在新attempt应用；原生保存/独立重开、GLB空白回读和C3校验完成后，才发布新成功版本。实例移旋/材质覆盖不虚构C1尺寸修订；新C3文件/hash与实例版本对应实际输出，受影响旧检查标未验，用户接受仍pending。
5. 未选项留在磁盘草稿。相同操作/内容返回已核实原结果，不再移动或复制；同ID异内容、旧源/人工修改、损坏完成产物均拒绝。
6. 响应丢失先重读原操作，勿新建请求代替。失败或中断的原操作可显式恢复到新attempt；保留失败文件。原写入者仍活跃则拒绝另一写入；只有明确恢复且能证实原进程已结束，才归档旧锁。不能确定者保留冲突，不按超时猜已结束。

CLI同样可用`scene_edit.py state/preview/apply/undo`，共同使用store和显式Blender路径。apply要求实际preview_digest；失败恢复需`--recover`。撤销草稿只影响草稿；撤销已应用操作先生成逆向预览，再应用为新版本，不删除历史。

## 浏览与交付

每个完成版本包含相对资源的preview目录：实际GLB、[运行清单](../assets/schemas/preview-manifest.schema.json)、本地Three.js和许可。网页验证模型内容hash与实例映射，支持全局/房间/单件、拾取、环绕/缩放和镜头复位；退出单件不改placement。资源释放、加载失败与上下文丢失明确提示，不用占位模型冒充成功。

预览目录不含原始资料、工作台桥、生产日志或凭据；需HTTP本地打开，例如在该目录运行`python -m http.server 8000 --bind 127.0.0.1`。不能用file页面的读取限制冒充模型损坏。发布与共享仍按实际授权。

对照原中文制作简报回读新 blend、C3、实际操作、GLB 和浏览入口。文件、契约、几何、数值支撑、视觉、导出和运行端分别取证。需多视图、图层、真实方案和预设导览时，按[质量与交付](preview-delivery.md)生成独立包。可将只读包里的改色草稿导入此页，核源版本后走同一所选预检和应用。照片级静帧、新动画和用户视觉接受分别验收。

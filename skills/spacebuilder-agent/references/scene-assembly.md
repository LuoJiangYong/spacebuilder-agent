# 回收、组装与安装校准

本页是AI结合可用Blender工具执行的流程，不是万能自动组装器。先读取[资产检查](asset-inspection.md)及[节点与控制](blender-editability.md)。每个批次沿同一C1/C2接续；原件及当前用户工程保留，操作落在新副本。

## 1. 回收关联

逐资产关联C2 task_id/task_revision/design_revision、asset_id与收到的文件；核实版本和来源，不按近似文件名覆盖资产。模型和参考图来自不同设计版本时先记录差异。外部等待只暂停该任务，其他独立资产继续。

运行inspect_asset.py后可执行：

```text
python scripts/receive_asset.py plan.json --task task.json --package-root project-package --file-ref models/asset.glb --report-ref evidence/asset-inspection.json --receipt-id receipt-01 --asset-revision a1 --output receipt.json
```

路径相对项目包，文件和报告需真实存在；内容hash须对应，输出拒绝覆盖。复制到包后的文件允许位置变化，身份依靠hash。工具将读取证据关联到C3，保留其他验收not_checked；不从世界XYZ自动填宽深高，不从网格名字推断语义parts，不自动称parametric。查明单位、语义轴和部件后，再补observed并校验。

替换版本先对照既有登记：同asset_id/asset_revision不同hash是冲突，改为新资产版本并记录原因；同hash重复回收关联已有定义，不重复导入。同一模型不同摆放使用不同instance_id。旧项目缺C2依赖时先建立可追溯映射；无法确认的版本保持待补登记，不伪造C3。

## 2. 导入到隔离副本

前置：明确基础blend的hash、C1场景版本、此次选择的资产/实例、房间、目标单位及输出路径。对无尺度项目可做相对布局，但不通过精确安装。资源:ID需通过真实资源工具解析后核对hash；本地接收脚本只支持文件路径。

AI为本批写小型Blender执行脚本或使用已授权工具，先检查源文件及基准hash。可用后台`--factory-startup --disable-autoexec`，以`load_ui=False,use_scripts=False`打开副本来源；不要调用脚本覆盖源文件，不操作用户当前窗口。

GLB用导入器加载一次，使用导入前后对象集合差集获取新对象，保留其父子结构。仅把导入树顶层对象接到新增实例根；不能将所有子对象逐一重设父级。给根写asset_id、asset_revision、instance_id及场景版本；节点/对象显示名按用户语言与构件层级组织。

原生blend需先检查所需Collection/对象及驱动依赖，再append明确范围；不要把整场灯光、相机等当一个资产导入。复杂跨库依赖未核实时保留独立工程，不能宣称通用append已验证。

## 3. 坐标和摆放

采用列向量，源顶点到场景：`p_scene = Placement × Fit × Normalization × p_source`。GLB导入器已执行的轴转换在Normalization记录，不要在Blender再次应用。额外单位换算/原点偏移若由管线执行，记录实际复合矩阵及applied_by；target_origin也记录真实结果。

一种易检查的层级是：实例根承载Placement，其下适配根承载Fit，导入树保留已经完成Normalization的几何。Fit可包含已决定的资产局部适配；不应用到原始网格。禁止将Placement和Fit同时写在父根及子网格，造成两次缩放。

C3 normalization只记录确实执行后的状态；source_frame来自文件约定及证据，normalized_frame与C1单位、轴约定一致并用asset-local身份。语义前向仍需观察确认，不把“Y向上”当资产面朝某方向。C3矩阵链不代替图像和真实几何核验。

相同instance_id存在时进入[修改接续](editing-delivery.md)，不重复创建。未知目标位置保持占位/待定，不用默认零坐标冒充布局。新增实例及保存后需读回ID、矩阵和可见几何范围。

## 4. 校准路线

|资产关系|先取得的证据|执行与保护|验收|
|---|---|---|---|
|独立物件落地|底面或最低接触点、目标地面及标高|优先平移/旋转；尺度变化先明确目标及保护尺寸|接触高度误差、穿插、使用净距分别检查|
|柜体开口对应门|资产与空间开口两边/底边、净宽净高、方向、目标锚点及容差|先刚性对齐，再判断开口需改哪些部件；固定顶高/柜深，不用整柜拉伸代替局部改造|开口边界和方向误差、门开启空间、柜内保护尺寸|
|两侧贴墙|两完成面、交线/墙角、资产两靠墙面、座高座深及两翼长度|刚性对齐后分别适配两翼；必要时拆件或几何节点重建基座|各墙面间隙和穿透、角度误差、座高座深保持|

平面对齐需同时考虑法向和沿面位置；一张平面不能唯一确定完整姿态。开口对齐需比较四角或边界，不只中心点。角点对齐需两平面而非包围盒左下角。各容差来自任务/用户要求，不能为让测试通过临时放宽。

每次适配后重新测量被保护尺寸和相关安装锚点。单网格无法独立编辑时明确选择拆件、结构重建、外部返工或经同意保留近似；不要通过图片好看掩盖结构限制。修订任务和资产版本，其他独立任务继续。

精确安装passed需要已知尺度、实际观察锚点、阈值和测量证据。缺任何一项保持not_checked/needs_revision。C3 lifecycle=assembled只说明实例已落场景；可交付程度由checks和用户确认另外判断。

## 5. 本批交接

输出新blend、更新的C3、安装检查证据与剩余项，进入[修改接续与交付](editing-delivery.md)。模型已回收不等于组装成功，组装成功不等于用户认可。当前脚本没有自动锚点识别、门扇扫掠或通行分析，这些由AI针对已知构件执行并记录方法，未测就写未测。

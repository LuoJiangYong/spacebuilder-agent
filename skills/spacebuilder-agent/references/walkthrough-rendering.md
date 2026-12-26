# 单房间原生漫游与 W6

用于同一 C1 房间、成功原生版本与已选主体的短视频。在普通 Python 启动独立后台 Blender，采用[版本锁](../assets/blender-lock.json)及本地 FFmpeg（含 libx264）和 ffprobe。制作对话可用[下游简报](../assets/templates/downstream-brief.md)先回读源、机位、净空、时长和输出。需要手工挑选场景版本或修改路线时，另建任务，不改旧成果。

由[漫游说明](../assets/schemas/walkthrough-render.schema.json)声明房间、主体、2–8 个机位及逐机位的帧号、眼点、目标点及毫米焦距。帧号从 1 到末帧，采用 24 fps、640×480。区间以连续缓动沿直线走过，不过冲。当前只接受米制、矩形水平房间和固定场景时刻，镜头眼高为相对地面 0.8–2.1 米。净空用球形半径与求值后的可渲染三角面核对整段，支持封闭障碍起点检查；门窗洞口取实际求值结果。半径至少 0.20 米。相机净空不能替代建筑通行、消防、现场安装或真实天花/管线。需要任意三维空间、角色运动、路网规划、动态障碍、云端视频或 Atlas 时，另行选路。

```text
python scripts/render_walkthrough.py init SNAPSHOT SPEC.json RUN --edit-store EDITS --blender BLENDER
python scripts/render_walkthrough.py sample RUN --blender BLENDER
python scripts/render_walkthrough.py render RUN --blender BLENDER
python scripts/render_walkthrough.py recheck RUN --blender BLENDER
python scripts/render_walkthrough.py pack RUN DELIVERIES/PACKAGE-ID
python scripts/workbench.py serve SNAPSHOT --project-root PROJECT --edit-store EDITS --blender BLENDER --delivery-root DELIVERIES
python scripts/preview_delivery.py serve DELIVERIES/PACKAGE-ID
```

先核所有帧的主体构图、连续路线和首、中、尾样张，再正式渲染。产物按最多 24 帧的区段校验封存；编码器核实际轨道、解码帧数、连续时间戳及完整解码。独立后台重开同源并复渲首、中、尾正式帧，核像素摘要和媒体。使用 `status RUN` 查询实际阶段。失败记录、日志和部分帧留在原任务；诊断后才用 `--recover` 接续，只复用已封存且摘要一致的完整帧段。源、C1 或任务资料变化时，从有效源另建任务。已封存文件变化时，从可信备份恢复原文件或另建任务。

保持整个本地交付目录及目录名可移动；其中含 MP4、样张、播放入口及核验清单。工作台「质量与交付」读当前/历史来源、实际文件、路线、解码及同任务恢复证据。离线播放可暂停、拖动和下载；完整观看及用户是否采用分别记录。源工程、渲染日志及失败尝试仍在制作目录，不随可移动媒体包导出。

## 整屋原生漫游

从[整屋静帧](still-rendering.md#整屋原生静帧)的一个已正式出图、复渲一致的机位接续。先核原生操作版本、实例和测点。整屋场景按米、Z 向上读入，相机在固定原生时刻运动。单件查看器视角、只出过样张的机位和未选方案不能直接入片。静帧机位可能紧贴玻璃，重新设计拍摄路线。

短片与图片一起交接时使用[选图和图影组合](still-rendering.md#选图和图影组合)。必须选入这条短片实际使用的静帧机位，按静帧原任务与成片记录核对，不能借用其他任务的同名机位。

1. 依[漫游说明](../assets/schemas/walkthrough-render.schema.json)写项目侧 SPEC。沿用所选机位的房间和主体顺序，复制静帧配方的种子、世界强度及区域灯。另定 640 × 480 或 960 × 660、8–32 采样、24 fps、24–192 帧及 2–8 个机位。首末帧号、眼点、瞄点和焦距都须明确。水平楼板以地面 Z 为零，眼高 0.8–2.1 米，净空半径 0.20–0.50 米。
2. 用下列命令创建新任务并出样。STILLS 指向整屋静帧任务，VIEW 为所选机位 ID。核对沿途最近障碍、全部帧的主体投影和三张实拍样张。首中尾另核首层可见像素，实际遮挡、玻璃、高光和画面稳定性仍需看图和全片。拒绝出片时保留失败档，调整路线新建任务。

```text
python scripts/render_walkthrough.py init-project STILLS SPEC.json RUN --view VIEW --blender BLENDER
python scripts/render_walkthrough.py sample RUN --blender BLENDER --timeout 1200
python scripts/render_walkthrough.py render RUN --blender BLENDER --timeout 1500
python scripts/render_walkthrough.py recheck RUN --blender BLENDER --timeout 1200
python scripts/render_walkthrough.py status RUN
python scripts/render_walkthrough.py pack RUN DELIVERIES/PACKAGE-ID
python scripts/workbench.py serve WHOLE --project-root PROJECT --preview-store PREVIEW --still-run STILLS --walkthrough-run RUN --blender BLENDER
```

3. 仅在样张符合目标后执行正式渲染。净空检查先于画外省略，玻璃和画外家具均参与。沿每段连续检测求值三角面，密集物件以整段到外包的保守下限筛查。下限不足即拒绝，不能据此断言穿模。画面四边各留至少 4% 主体边距，整个镜头使用同一组画外省略项。保留原生节点与贴图，沿用静帧的临时布光、2048 贴图上限和隐藏集合。画外反射、间接光与真实用色另核。
4. 整屋按单进程、每段最多 24 帧执行。超时按单次后台进程计。失败先查原任务的日志和状态，确认无在途写入，原命令增加 `--recover`。只复用摘要相符的完整段。源版本、机位、配方或静帧凭据变化须新建任务。损坏记录从可信备份恢复。独立重开复渲首中尾后，再核完整解码、实际全片观看和交付。
5. 整屋工作台「漫游短片」可切回对应静帧、回看路径与恢复情况。来源失效时保留历史片，停用依赖旧源的制作。接收目录仅含所选 MP4、三个导航样张、查看与核验文件。完整移动或解压该目录，双击 `open.cmd` 或在目录内运行 `python -I -B -X utf8 start.py`。需要 Python 3.11 以上标准库和支持 H.264 的浏览器。下载到目录外。也可直接使用本机播放器打开 MP4。浏览或下载不改变采用状态。

## 跨空间导览

先确认起点、实际开口、抵达后依次看哪两处、所选版本和接收人。沿用 `init-project`、`sample`、`render`、`recheck` 与 `pack`。从同一合版静帧任务选两张已复渲且制作通过的成图，分别展示抵达房间内两组不同的主体。第一组用 `--view` 指定，房间和主体列表沿用它。光照、种子和原生时刻与静帧一致，最多 8 盏区域灯。路线另选，单进程顺序拍摄。

在漫游说明增加可选对象 `tour`，限本地整屋任务。

|字段|依据|
|---|---|
|`from_instance`|起点附近 2 米内的登记实例，按其房间确认出发空间。起点和全部展示主体分居开口两侧。|
|`opening`|两个平面米制点，分别落在已校准的不同墙段边缘，连线平行 X 或 Y 轴。开口内不得跨过墙或玻璃。|
|`second_view`|第二张成图机位 ID。审稿有新版本时重新核选，不能直接沿用旧片交付。|
|`turn`|转场起止帧，放在中景之后，最多占全片四分之一，之后至少保留三帧完整展示。|

眼点轨迹须在中景前通过开口一次，机位别停在分界线上。按相邻帧检查位移、水平转向、焦距变化。先核整段扫掠，再统一省略全程在扩展画面外的密集网格。导览限制纹理至 1024 像素。开场允许门边遮挡部分主体，中段和末帧须看得见各自展示组的每一件。转场允许出画，仍需至少一件相关主体有足够顶点在视锥内。投影不表示实际无遮挡，另看首中尾识别图、样片和整条成片。相机净空不能作为现场通行或安装依据。

在原接续索引的副本上给对应 `captures` 条目增加 `tour`，其中 `ref` 指向漫游任务相对目录，`run` 填其完整任务摘要。合版回查可在索引顶层指定 `merge_index`，填入原合版接续索引的 `ref` 和规范化 JSON 摘要 `sha256`。用对应的 `--resume`、`--merge-store` 和 `--blender` 重开。新增图影不能改变原版选取依据。制作端从「跨空间漫游」跳至对应图，原版短片仍独立。接收端可单独打开短片或用静帧 `pack` 配合 `--walkthrough` 交付，组合包必须包含两个展示机位。按导览按钮定位，点「回到对应成图」放大检查。

### 读取已归档的历史副本

仅在历史原生副本缺失时，按已记录的相对路径从工程根下 `.spacebuilder-history` 读取独立索引和共用数据。重组后的内容须匹配原版本 SHA-256。原路径已有文件时优先核它，内容变化即停，不以归档掩盖修改。保留整个归档目录和恢复清单。使用旧入口或直接在 Blender 打开旧版本时，先按清单还原缺失副本，复核完整摘要。运行端不会自动解包、删除或覆盖历史文件。

## Atlas 短镜头与 W6

这条路线读取同一原生版本的首末两组 1280×720 RGBD 和 48 个按时间预检的 RUB 相机。锁定版 Blender 校验原生轨迹、图像构图和深度投影。已有的 [AtlasChisel 准备包](atlas-chisel-preparation.md)可提供起点原生彩色图、线性深度和相机。用同一坐标、单位和像素网格生成终点对照。`atlasGenerate` 的上下文需要与彩色图对应的深度，包括只请求彩色输出的情况。 [Atlas 输入和轨迹](https://docs.atlas.worldlabs.ai/atlas-generate)

用户确认输入、项目和任务范围后，官方 CLI 提交完整机位列表。冻结请求和幂等键，保存原操作 ID、终态、素材 `READY` 回执及下载 `operation.json`。本地等待中止时继续查原 ID。下载中断或链接过期时，从同一原操作续读并在新目录重新保存。 [Atlas 操作恢复](https://docs.atlas.worldlabs.ai/operations) · [CLI 下载](https://docs.atlas.worldlabs.ai/cli)

```text
python scripts/atlas_generate_result.py PREPARED RUN DOWNLOAD DELIVERIES/PACKAGE-ID --review OBSERVATIONS.json
python scripts/preview_delivery.py serve DELIVERIES/PACKAGE-ID
```

`RUN` 保存 `intent.json`、`preflight-report.json`、`target-cameras.json`、`request-template.json`、`request-binding.json`、`request.json`、`input-assets.json`、`submit.stdout.json`、`operation-id.json` 和 `operation-final.json`。`DOWNLOAD/download-inventory.json` 记录 `operation_id`、下载回执的 `operation_sha256` 和按文件名登记的 `files` 摘要。回收入口读本地资料，核对应原提交、实际参数、48 张图与相机顺序，并使用 FFmpeg 生成 24 fps、2 秒的 MP4。全过程校验解码，发现在途帧丢失、替换或画幅不符时保留原任务资料，纠正下载后从同一操作重开。

`OBSERVATIONS.json` 使用与 AtlasChisel 对照相同的观察格式，记录完整观看、主体及开口、局部生成变化与未入画内容。W6 回读结果、原操作、原生路线证据和用户采用。移动交付目录时保留目录名，可离线播放、拖动和下载。在工作台移出该短镜头目录可撤回其本地展示。

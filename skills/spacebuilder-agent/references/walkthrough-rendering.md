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

## Atlas 短镜头与 W6

这条路线读取同一原生版本的首末两组 1280×720 RGBD 和 48 个按时间预检的 RUB 相机。锁定版 Blender 校验原生轨迹、图像构图和深度投影。已有的 [AtlasChisel 准备包](atlas-chisel-preparation.md)可提供起点原生彩色图、线性深度和相机。用同一坐标、单位和像素网格生成终点对照。`atlasGenerate` 的上下文需要与彩色图对应的深度，包括只请求彩色输出的情况。 [Atlas 输入和轨迹](https://docs.atlas.worldlabs.ai/atlas-generate)

用户确认输入、项目和任务范围后，官方 CLI 提交完整机位列表。冻结请求和幂等键，保存原操作 ID、终态、素材 `READY` 回执及下载 `operation.json`。本地等待中止时继续查原 ID。下载中断或链接过期时，从同一原操作续读并在新目录重新保存。 [Atlas 操作恢复](https://docs.atlas.worldlabs.ai/operations) · [CLI 下载](https://docs.atlas.worldlabs.ai/cli)

```text
python scripts/atlas_generate_result.py PREPARED RUN DOWNLOAD DELIVERIES/PACKAGE-ID --review OBSERVATIONS.json
python scripts/preview_delivery.py serve DELIVERIES/PACKAGE-ID
```

`RUN` 保存 `intent.json`、`preflight-report.json`、`target-cameras.json`、`request-template.json`、`request-binding.json`、`request.json`、`input-assets.json`、`submit.stdout.json`、`operation-id.json` 和 `operation-final.json`。`DOWNLOAD/download-inventory.json` 记录 `operation_id`、下载回执的 `operation_sha256` 和按文件名登记的 `files` 摘要。回收入口读本地资料，核对应原提交、实际参数、48 张图与相机顺序，并使用 FFmpeg 生成 24 fps、2 秒的 MP4。全过程校验解码，发现在途帧丢失、替换或画幅不符时保留原任务资料，纠正下载后从同一操作重开。

`OBSERVATIONS.json` 使用与 AtlasChisel 对照相同的观察格式，记录完整观看、主体及开口、局部生成变化与未入画内容。W6 回读结果、原操作、原生路线证据和用户采用。移动交付目录时保留目录名，可离线播放、拖动和下载。在工作台移出该短镜头目录可撤回其本地展示。

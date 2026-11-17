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

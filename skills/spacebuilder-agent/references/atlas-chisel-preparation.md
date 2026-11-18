# AtlasChisel 单机位准备

从已经完成正式静帧的机位准备一份深度引导请求。在 Blender 5.3.0 隔离流程中读取同一空间版本，保留原眼点、朝向和主体关系，按 Atlas 目标比例校准画幅。用实际可见面的求值网格计算沿光轴的米制深度，栅格与相机均为 1280×720，左上原点，空像素写零。FFmpeg 将标量 float32 编成单通道 EXR，再解码逐像素对比。同机位原生参考图和深度预览用于本地审阅。

需要已完成的静帧任务目录、版本锁对应的 Blender、支持 `exr` 与 `grayf32le` 的 FFmpeg 和一份 UTF-8 成图描述。选择正式渲染机位 ID，给新取证目录和新交付目录。将交付目录放进 W5 的 `--delivery-root`，或用现有预览入口独立重开。

```text
python scripts/atlas_chisel_input.py STILL_RUN VIEW NEW_ATTEMPT DELIVERY_ROOT/VIEW_ID --blender BLENDER_EXE --prompt-file PROMPT.txt
python scripts/preview_delivery.py serve DELIVERY_ROOT/VIEW_ID
```

交付显示「已准备 · 云端待提交」。可以查看同机位参考图和深度预览，下载 EXR、相机、请求模板与投影检查。准备包没有生成成果的采用动作。按原原生来源和工作台任务核对版本及哈希。来源或已完成静帧变化后，从当前源另建输入。

单视角模板使用 `targetFrames[0].depth.depthAsset`，`contextFrames` 为空，`returnDepth` 关闭。正式提交时用该 EXR 上传成功的实际 Atlas 资产 ID 替换模板占位符。确认当次项目、费率和允许上传的资料后再调用。这里的 Blender 参考图用于本地对照。生成物进入回读时应查同机位、开口、结构和关键物件，作为表现参考登记。公开任务接收的深度、方向和像素要求见[深度引导](https://docs.atlas.worldlabs.ai/depth-guided-generation)与[相机](https://docs.atlas.worldlabs.ai/cameras-and-posed-images)。

## 回读已完成的云端单图

把已提交的请求和真实 CLI 结果留在本次运行目录。以原操作 ID 查询到 `done: true` 后，用 `worldlabs operations download` 下载。链路超时按同一请求的幂等键或原操作 ID 恢复。 [操作与恢复](https://docs.atlas.worldlabs.ai/operations)

|运行目录文件|所含依据|
|---|---|
|`intent.json`|任务 `task` 为 `atlasChisel`、`output_images` 为 1，准备包的 `preparation_digest`、模板的 `template_sha256`、深度的 `exr_sha256` 及本次幂等键 `idem`|
|`upload.stdout.json`、`request.json`、`request-binding.json`|实际上传回执、只替换深度 ID 的请求，以及 `depth_asset`、`exr_sha256`、`request_sha256` 和 `idem`|
|`submit.stdout.json`、`operation-id.json`、`operation-final.json`|实际提交回执、原操作的 `id` 和服务端成功终态|
|CLI 下载目录|同一操作的 `operation.json` 和本地图像|

```text
python scripts/atlas_chisel_result.py PREPARED RUN DOWNLOAD DELIVERIES/RESULT_ID --review OBSERVATIONS.json
```

观察文件可选，为 `label`、`status`、`note` 的数组。状态可用 `passed`、`review`、`not_visible`。回读会核对原请求、操作 ID、结果资产、相机差异以及图片完整解码。W5 显示关联的准备包、生成图、原生参考图、回执和画面观察。用户采用单独记录。

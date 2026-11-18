# AtlasChisel 单机位准备

从已经完成正式静帧的机位准备一份深度引导请求。在 Blender 5.3.0 隔离流程中读取同一空间版本，保留原眼点、朝向和主体关系，按 Atlas 目标比例校准画幅。用实际可见面的求值网格计算沿光轴的米制深度，栅格与相机均为 1280×720，左上原点，空像素写零。FFmpeg 将标量 float32 编成单通道 EXR，再解码逐像素对比。同机位原生参考图和深度预览用于本地审阅。

需要已完成的静帧任务目录、版本锁对应的 Blender、支持 `exr` 与 `grayf32le` 的 FFmpeg 和一份 UTF-8 成图描述。选择正式渲染机位 ID，给新取证目录和新交付目录。将交付目录放进 W5 的 `--delivery-root`，或用现有预览入口独立重开。

```text
python scripts/atlas_chisel_input.py STILL_RUN VIEW NEW_ATTEMPT DELIVERY_ROOT/VIEW_ID --blender BLENDER_EXE --prompt-file PROMPT.txt
python scripts/preview_delivery.py serve DELIVERY_ROOT/VIEW_ID
```

交付显示「已准备 · 云端待提交」。可以查看同机位参考图和深度预览，下载 EXR、相机、请求模板与投影检查。准备包没有生成成果的采用动作。按原原生来源和工作台任务核对版本及哈希。来源或已完成静帧变化后，从当前源另建输入。

单视角模板使用 `targetFrames[0].depth.depthAsset`，`contextFrames` 为空，`returnDepth` 关闭。正式提交时用该 EXR 上传成功的实际 Atlas 资产 ID 替换模板占位符。确认当次项目、费率和允许上传的资料后再调用。这里的 Blender 参考图用于本地对照。生成物进入回读时应查同机位、开口、结构和关键物件，作为表现参考登记。公开任务接收的深度、方向和像素要求见[深度引导](https://docs.atlas.worldlabs.ai/depth-guided-generation)与[相机](https://docs.atlas.worldlabs.ai/cameras-and-posed-images)。

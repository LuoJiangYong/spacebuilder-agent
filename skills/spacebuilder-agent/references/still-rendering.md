# 同源多机位静帧

使用已有 C1、工作台快照和 F4 已完成版本。渲染简报记录选用源、构图主体、机位、画幅、照明配方、质量目标和资源范围。室内坐标用 C1 的米制坐标。需要新设计时先生成相应原生版本，再启动静帧任务。

## 冻结机位和配方

按[静帧输入](../assets/schemas/still-render.schema.json)准备 JSON。每个机位指定房间、眼点、目标、焦距、主体实例 ID 和画面留边。首版支持有 C1 边界的室内机位，照片级渲染使用 Cycles CPU、AgX、降噪及配方中的定值采样、种子、像素尺寸和区域灯。原文件、已有照明及实际原生材质均可查。浏览器截图和 Atlas 环境可选择各自的交付项。

```text
python scripts/render_stills.py init task-view stills.json render-run --edit-store edit-records --blender /path/to/blender
python scripts/render_stills.py sample render-run --blender /path/to/blender
python scripts/render_stills.py final render-run --blender /path/to/blender --view overview --view close-view
python scripts/render_stills.py repeat render-run --blender /path/to/blender
python scripts/render_stills.py status render-run
```

先读白模诊断图和低成本样张。诊断使用实际网格和相机投影核主体留边与裁切，原生几何、材质和接触另验。按样张审看入画、遮挡、材质、阴影和光照，再选择正式机位。`final` 可重复提供 `--view` 指定所选集合。构图越界或缺少成功样张的机位留在诊断。需调整机位、配方或换源时新建记录。

每阶段在独立后台 Blender 完成。正式结果后独立复渲，以相同设备、版本、相机、配方和像素摘要比对。展示页把诊断、样张、正式图和复渲状态逐项读回。源变动使原成果成为历史。相同完成请求返回原封存结果。失败尝试保留日志和图像，操作被中断时用原阶段与原选择恢复，并在原写入进程确已退出时显式加 `--recover`。

## 交付和恢复

```text
python scripts/render_stills.py pack render-run deliveries/still-views
python scripts/workbench.py serve task-view --project-root project --edit-store edit-records --blender /path/to/blender --delivery-root deliveries
python scripts/preview_delivery.py serve deliveries/still-views
```

可先打包诊断与样张供审看，完成正式图或复渲后用新的交付目录。工作台“质量与交付”回读来源、图像摘要、渲染环境、失败、复渲和数值支撑证据，用户采用另行保存。独立交付包包含图像和必要的机位及配方，原生工程和运行日志由原任务保存。

交付说明明确每张图的实测像素尺寸、相机、配方、用途和证据。模型技检、渲染外观和现场状态各自判断。画面投影与数值接触分别记录，主观效果由实际观看和用户决定。

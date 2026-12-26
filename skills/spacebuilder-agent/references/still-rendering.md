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

## 整屋原生静帧

### 从工程版本独立拍摄

在[工程版本与成果](workbench-readonly.md#工程版本与成果)核对来源。按用户指定，点击「导出底版选择」或独立候选旁的选版按钮。保存的 JSON 只标识一次选择。底版必须有唯一已登记的同摘要原生副本。家具试摆、局部修复、开口试改或反馈试色还需指定原接续索引。遇撤回、来源不符、草稿或缺件先回原任务核对。不要拼接选择文件。

```text
python scripts/render_stills.py init-selected whole views.json shots --project-root project --selection choice.json --resume project.json --blender /path/to/blender
python scripts/render_stills.py sample shots --blender /path/to/blender --timeout 1800
python scripts/workbench.py serve whole --project-root project --still-run shots
```

底版可省略 `--resume project.json`。按下方规格只列真正入镜的主体，允许单独拍其他房间。按实际墙段核对机位与目标，独立保留整屋原生状态和主体证据。样张通过后按下方命令正式出图和复渲。结果为试验，拍摄不会采用或合并版本。

### 沿用单件预览任务

从[整屋单件独立预览](preview-delivery.md#整屋单件独立预览与反馈)的制作目录选择已应用、另存、重开且无草稿的当前版本。把版本号写进命令。保留旧场景和独立候选，使用新任务目录。改变机位、配方或源版本时另建任务。单件预览里的归一化视角不能直接当作场景机位。

复用[静帧规格](../assets/schemas/still-render.schema.json)。场景单位为米，Z 向上，水平传感器 36 毫米。每组主体取同一登记房间内、具有已核楼板测点和静态独立网格的带贴图物件。仅旧命令 init-project 要求至少一个机位包含所选试摆物。眼点和目标在整屋平面范围内，实际隔断和视线仍需看图。机位名将交给接收人，请仅用简短展示名，不写私有标识。

```text
python scripts/render_stills.py init-project whole views.json shots --project-root project --preview-store preview-copy --revision APPLIED_ID --blender /path/to/blender
python scripts/render_stills.py sample shots --blender /path/to/blender --timeout 1800
python scripts/render_stills.py status shots
python scripts/workbench.py serve whole --project-root project --preview-store preview-copy --still-run shots --blender /path/to/blender
```

在「静帧图库」查看白模、彩色样张及实际可见件。点物件名回到整屋底版登记查看证据。每个主体核求值网格投影、画面留边和局部落地。识别图按首层不透明面抽样，低于画幅千分之一的主体暂不出样张。此检查可能保守地排除透过玻璃可见的主体。请直接检查遮挡、边缘裁切、空间位置、纹理和高光，保留可见的未决问题。再把所选机位 ID 传给正式渲染。

```text
python scripts/render_stills.py final shots --view main --view detail --blender /path/to/blender --timeout 1800
python scripts/render_stills.py repeat shots --blender /path/to/blender --timeout 1800
python scripts/render_stills.py pack shots deliveries/pictures
```

整屋配方使用锁定构建的 Cycles CPU、AgX、降噪、固定 10 线程。仅在后台关闭原灯，使用配方区域灯和世界光，灯面不直接出现在光泽反射中。延用原材质和结构显示状态。为控制大场景资源，贴图上限为 2048 像素，画幅外按各边扩大 6% 后排除完全越出同一平面的高面数静态网格。这会影响画外反射和间接照明。封存机位、排除清单及原生检查，独立进程复渲要求机位、环境、接触和解码像素摘要一致。不写回源工程。

阶段结束后重开工作台读最新封存结果。首次核对耗时取决于整屋文件规模，来源改变时原图仅供回看。缺件或写入失败先恢复可信副本或运行环境，确认原进程已退出后按上文续做。

### 合版选拍与逐图审稿

两张同版成图可作为[跨空间导览](walkthrough-rendering.md#跨空间导览)的中景和终点。组合交付需同时选入两张，其他同版图可独立浏览。

先在「工程版本」核对合版的源实例、手改和待确认状态，点击「导出合版拍摄选择」。若已有该版效果图，可在来源一致的拍摄记录上再次导出。用建立合版时的原接续索引和对应存储。选择文件只含身份，不授予修改、采用或分发权限。

```text
python scripts/render_stills.py init-selected whole views.json shots --project-root project --selection choice.json --resume original-index.json --merge-store project/merge --blender /path/to/blender
python scripts/render_stills.py sample shots --blender /path/to/blender --timeout 1800
python scripts/workbench.py serve whole --project-root project --still-run shots
python scripts/render_stills.py final shots --view main --view detail --blender /path/to/blender --timeout 1800
python scripts/render_stills.py repeat shots --blender /path/to/blender --timeout 1800
python scripts/render_stills.py review shots
python scripts/render_stills.py review shots --submit review-main.json
```

多空间共用一组 1 至 8 盏区域灯，先用灰模确认轮廓和留边，用彩样检查灯位、暗部、材质与前景遮挡，再选正式机位。主体须有可对应的单网格、底色及金属粗糙度两张内嵌贴图。替换后仍按原实例定位，取实际供体贴图和合版测量。亮度按显示 RGB 加权，列出 5%、中位和 95% 分位及近黑、近白像素占比。两端各取 2%，合计达到一半或 95% 与 5% 之差不足 5 个百分点时请另建配方试拍。这些数值不能代替审图或现场照度测量。

复渲后重开「静帧图库」。按机位查看正式图和样张，点「填写审稿意见」，写明材质、光照、构图及局限，选择通过或退修。「导出本图审稿单」只下载草稿，须用上方 `review --submit` 登记。每次登记后重开读取最新记录，再填下一张。也可一次登记多张。将同一审稿起点导出的各单中 `views` 合成一个数组，保持 `head` 和 `proof` 相同，每个 `id` 与 `sha256` 对应 `review` 返回的 `proof.images`。审稿历史逐次保留。登记中断时先核对现有记录和进程，确定原进程已结束才在提交命令后加 `--recover`。

待审和退修均不能交付。仅更正意见可追加审稿，改图、改灯、换版本或手改有变化须另建任务。制作判断与用户采用分开。把拍摄结果按[工程版本与成果](workbench-readonly.md#工程版本与成果)登记在接续索引副本的 `captures`，不要覆盖合版绑定的原索引。旧图影保留原有版本，历史来源无法核对时只供回看。

### 选图和图影组合

每次指定新目录。重复 `--view` 可选多张，省略时包含本次全部复渲正式图。组合包还须指定[已核短片](walkthrough-rendering.md#整屋原生漫游)的制作任务目录，且选图包含短片对应机位。先核对每个展示名，勿写工程号、路径和个人信息。

```text
python scripts/render_stills.py pack shots deliveries/one --view main
python scripts/render_stills.py pack shots deliveries/set --view main --view detail
python scripts/render_stills.py pack shots deliveries/tour --view main --view detail --walkthrough walk
```

完整移位或解压后双击 `open.cmd`，也可执行 `python -I -B -X utf8 start.py`。切到短片后可回对应成图。保留目录原样，将下载保存到包外。用可信交接摘要核对来源。原生工程、具体版本和复渲记录留在制作端。图片使用权限、实际安装与用户采用另核。

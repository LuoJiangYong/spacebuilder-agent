# 本地空间预览与 Atlas 成果交付

先确认任务、已选成果、实际源版本和交付范围。原生预览、Atlas 环境、静帧和视频可以分别选。可编辑原生场景继续由 C1/C2/C3 和 Blender 管理。本地交付包可以独立开，工作台另显示证据、历史和用户采用。

## 重开已有工作台与房间成果

从项目入口核对工作台快照、项目根和交付根。用实际选中的 Skill 安装目录内的 `scripts/workbench.py` 启动。短镜头和房间参考可沿用已有交付，用户采用在「质量与交付」中按各个成果读取。

```text
python -B /path/to/spacebuilder-agent/scripts/workbench.py serve task-view --project-root project --delivery-root deliveries
```

要核对当前原生版本，使用同一任务的版本存储，追加 `--edit-store edit-records --blender /path/to/blender`。把项目和版本存储一起复制到新目录时，在**副本**的 `edit-records/binding.json` 将 `project_root` 指到复制后的项目根，再按原 `inputs` 摘要校验副本。保留原生版本、原文件和成果记录。仅查看时按页面入口读图或播放，无需保存决定或应用编辑。

## 整屋方案比较

使用已含校准或修复记录的整屋快照和明确选择的本地比较清单。底版必须与重开的候选同源。保留项目根下的原相对路径。只读入口不启用编辑存储、写入、合版或采用。

```text
python scripts/workbench.py serve whole --project-root project --comparison compare.json
```

比较清单为私有 JSON。填 version 数字 1、review 为 review.json 的 snapshot_sha256、base 为末批原生 SHA-256、cases 为非空数组。每项 id 唯一，取下面一种来源。使用现有工程中真实版本的值。缺少匹配凭据时先说明原因。

|kind|选择依据|
|---|---|
|repair|id 取整屋 recheck.items 中 mode 为 repair 的实例。复用已核的原件、修复件及整屋原生版本。仅补证的物件不作为新方案。|
|furniture|id 取所选应用事件的 result.id。另填 store 为版本目录相对项目根的路径，head 为该 apply 事件的 digest，proof 为对应 reopen.json 原始文件字节的 SHA-256。限从底版单次应用的贴图单件。|
|opening|与家具相同的三个附加字段。id 取应用结果中的墙段身份。核对 study.json 与重开实测的墙端和接缝，展示关联墙段的剖切与已登记挂件。|

在页面点「方案比较」，也可在启动网址末尾加 `#compare`。先等来源核对完成。滑动分界线或切单版，轴测、俯视、透视的相机由两侧共用。同一浏览器、同一服务地址及清单下记住各组最近视角，换组独立。切换到周边时重新取景，同室登记物件按平面外包各轴 1.25 米邻域筛选。邻近关系不代表净空。墙体分界线两侧不可拼读成一个洞口。

「只看改色」固定原版摆位，使用候选交换件的贴图乘色。「只看光照」两侧均用候选，比较实时日光和暖光。白模只用于观察形状。三者都是查看方式，不生成新的原生方案。灯光为浏览器预设，未经照度或原生渲染校准。读回失败保留上次画面，核对清单、来源和重开凭据后重试。原生文件有变时保留现场，另选已复验的版本。不要改摘要绕过检查。比较不改变任何版本的采用或安装结论。

## 原生预览和反馈

已有工作台快照、匹配任务的 F4 实例编辑存储和实际 Blender 可执行文件时，从成功版本构建交付。需要对照版本时加 `--variant`，填同一编辑存储中实际已完成的 SHA。可选 `--production-run` 读取原任务、标准和匹配来源的完整审稿、图证与复测。

```text
python scripts/preview_delivery.py native task-view deliveries/model-reference --edit-store edit-records --blender /path/to/blender --tour tour.json
python scripts/workbench.py serve task-view --project-root project --edit-store edit-records --blender /path/to/blender --delivery-root deliveries
```

`--tour` 是可选 JSON 数组。每站使用 `label`、C1 的 `room` ID、`eye` 和 `target` 三维坐标，单位米，坐标轴与 C1 一致。程序核站点在室内平面及眼高范围。对照实际模型复核机位和取景。站点之间通过按键切换，现场净空、门扇运动和自由漫游需单独实证。

打开质量与交付中的对应预览。可使用透视、正交轴测、俯视、C1 平面和已登记的预设导览。图层来自实际导出的构件 ID，缺少映射时停用对应控件。剖切、白模、灯光与截图属于浏览显示。切换方案读取实际对应的 GLB，保留镜头和显示设置，加载失败保留刚才可用的模型。

在预览中选实例及可调材质，下载改色反馈草稿。回到工作台实例调整，导入 JSON 后预检并勾选所需内容。F4 应用保留原件，在后台保存和独立重开新副本。旧反馈按源与实例版本拒绝。应用成功后回质量与交付，在上一份原生预览旁选择“构建当前版预览”，打开新链接核对实际 GLB 与原反馈。原档作为历史，受影响的旧审稿保留为历史证据。采用或复核决定在对应成果下明确保存。

## 导入已有 Atlas 文件

工作台质量与交付提供“导入已有 Atlas 文件”，填写项目根内的相对路径。其他目录的文件可用下面的 CLI 按需登记。交付目录使用新建的小写英文、数字和连字符名称。仅登记已有 SPZ 也可打开，其余格式按实际缺件显示。

```text
python scripts/preview_delivery.py atlas task-view deliveries/world-example --task review-task --label "Atlas 环境" --version "本地版本 1" --spz world.spz --glb world.glb --cameras cameras.json --video world.mp4
python scripts/workbench.py serve task-view --project-root project --delivery-root deliveries
```

SPZ 先核文件头，支持 gzip v2/v3，最多 400 万点，实际解码由 Spark 执行。浏览对大场景显示最多 12 万点的均匀采样，页面显示源和采样点数，下载保留完整 SPZ。GLB 使用自包含的二进制 glTF 2.0。机位从 Atlas `cameras.json` 读取，相机和指向本地的 RGB、EXR、置信图按机位归档。浏览对应机位可下载配套文件。MP4 用浏览器实际播放，可从包下载。模型保留各自坐标及尺度待校准的状态，项目安装与语义几何分别核验。

浏览只使用包内固定的 Three.js 和 Spark。选中云端配置才核本机 Node.js、CLI 和项目登录，依页面官方指引安装并私下配置密钥。此入口负责本地已有成果，申请云端生成时需按用户所选服务核实际输入和预算。 [Atlas CLI](https://docs.atlas.worldlabs.ai/cli) · [Spark](https://sparkjs.dev/docs/)

需要从已有原生静帧准备深度和相机时，使用 [AtlasChisel 单机位准备与成图回读](atlas-chisel-preparation.md)。W5 可打开当前及历史准备包，读取实际 EXR、相机及投影检查。云端完成后按来源关联成图、原操作和同机位对照，另记用户采用。

[Atlas 短镜头与 W6](walkthrough-rendering.md#atlas-短镜头与-w6)回读从同一原操作下载的按序帧、返回相机、完整解码的 MP4 和观看记录。浏览按绑定读取当前或历史原生来源，采用决定按交付摘要单独保存。

## 房间方案参考

在工作台「质量与交付」打开对应的 AtlasChisel 成图对照，核对画面后在该成果卡选择「加入房间方案参考」。工作台从所选交付读取任务和房间，核对图像及原操作回执，将真实图片和来源记录保存在 `--delivery-root` 下的 `.room-references`。同一交付重复选择会重开同一条参考。

再次打开工作台，从「空间概览」选房间，再从右栏进入「房间方案参考」。页面显示机位、原生版本、Atlas 操作号、原图和图像 SHA-256。可以展开查看返回相机的完整内外参，也可以点击图片打开原尺寸。该图片用于房间布局和饰面对照。现有交付采用决定仍可在对应成果卡查看。

随工作台保留包含 `.room-references` 的交付根，重启后可读取本地记录。打开不同的原生版本或 C1 快照时，同一房间的旧参考会标为「历史来源」。未绑定原生存储时页面会提示原生版本待核对。文件缺失或摘要冲突时，从可信原图恢复原字节后刷新。

## 单独重开和交付检查

```text
python scripts/preview_delivery.py serve deliveries/model-reference --port 8091
```

打开脚本打印的回环地址。复用同一浏览器和端口可恢复该版本的浏览偏好。移动整个包时保留交付目录名，再从新位置独立打开。工作台的原生存储和 C1/C2/C3 用于继续编辑。交付入口按清单校验各文件，MP4 支持范围读取。反馈 JSON 需要另在绑定的工作台导入。公开发布依项目授权。

交付时核实版本、实际文件和浏览器读取。依制作简报分别报告包、原生/几何/安装、实时外观、媒体播放和用户采用。截图登记为实时预览。原生照片级渲染走[同源多机位静帧](still-rendering.md)，短原生视频走[单房间原生漫游](walkthrough-rendering.md)。

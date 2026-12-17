# 直墙联动

## 整屋等宽开口试改

对已批准的独立设计研究，整屋工作台支持一个由两段 CAD 派生墙端围成的 X 向开口。仅在同摘要原生副本上叠加可停用的几何节点。原始图纸、房间规划、校准结果、实墙属性和其他候选保持原状。未知结构仍禁止作为可改建隔墙。下文单房间构建器的结构门槛不变。

```text
python -B scripts/workbench.py serve <已校准的整屋目录> --project-root <共同根> --opening-store <试改目录> --blender <锁定的可执行文件>
```

试改目录内 binding.json 采用 version 数字 1、mode 字符串 opening_study、review 为整屋 snapshot_sha256、model 为受监测的末版同摘要独立副本相对路径。neighbor 填右侧固定邻墙原生名。wall_ids 用校准记录中两侧墙名和邻墙名映射各自原生 spacebuilder_id。按实体核对，勿从序号拼接。先确认三段原生墙均为无父级、无约束、单位变换的静态轮廓挤出，两端垂直端面、同厚直段、右侧完整对接。缺少端面、邻接、柜体多层切片和挂件依据时不要绑定。

1. 等来源核对完成，进入「开口联动」。输入左端绝对 X 整数毫米或使用滑块，保持原洞宽。左界避让墙段折返，右界避让挂件最小 X 投影。数值范围仅用于几何试算。查看原位置与新位置、柜体共同净区、右墙长度、挂件边缘余量及待核项。平面是切面投影，三维是草稿墙剖切和已有登记物件，未登记的柜体仅在平面表示。
2. 保存单个草稿，再选择「另存试改版」。大工程保持服务运行并预留至少一份整屋副本空间。重开核对 scene.blend、study.json 和 reopen.json，查看原生洞口、墙端、接缝、楼板及安装取样。原尺寸来源和检查不自动沿用为新方案确认。现场承重、门框、开启和通行另核。
3. 已应用方案可对照原件。选择「回退原版」后再试另一位置，保留全部版本。原生两墙共用一组等宽开口节点，手工试调须另存并复验。连接中断先重开查看已完成记录。来源变化、手改或回读失败保留原件与最后成功版，禁止覆盖修复。

## 单房间直墙

用于已完成 [空间基底](space-building.md) 的单个正交矩形房间。以 C1 的墙轴线、净边界和尺寸来源，加上明确墙段顺序、结构身份与楼板调整依据决定能否应用。项目记录只给出连接、保护和定位关系，源尺寸由同一 C1 读取。

## 绑定输入

- 按 [wall-project 1](../assets/schemas/wall-project.schema.json) 提供工作台任务 ID、原 C1、build-config、实际原生模型、报告和相关 C2/C3。工作台任务需对应同一项目根、房间、C1、模型、报告及 C2/C3 顺序。C3 实例用唯一原生 `instance_id`、`asset_id`、`asset_revision` 与实际世界位置对齐。
- `rectangular_butt_joint` 依次列南、东、北、西墙，轴向为 +X、+Y、−X、−Y。南北墙通长至外缘，东西墙在内侧端面对接。楼板顶与墙底同标高，外缘对应四墙外面。C1 净边界从西南内角逆时针列四点，`clear_measures` 指向现有 X/Y 净尺寸。现有 [合成基底](../assets/examples/space-base-demo/config.json) 展示该几何关系。
- 参与变化的墙须登记 `partition` 及实际文件可读取、摘要一致的 C1 结构来源。承重、外墙、未知结构锁定。涉及楼板外缘变化时，`slab_source_ref` 指向允许随墙改版的实际设计依据。已知尺度、米制、标高、墙/板/洞口尺寸和室内边界均须具备可读取依据。
- 每面墙支持一个现有矩形洞口，保留宿主、宽、高、窗台标高及相对墙段语义起点的沿墙距离。几何需要闭合并留出可验证的接缝余量。共享墙、分支、曲墙、非正交、多个洞口同宿主和手改的原生控制会锁定或拒绝。
- 需要更新墙上 C1 平面锚点时，按 anchor ID 显式绑定 `inner_wall_plane`、从原生墙起点量的 `offset_m` 和从墙底量的 `height_m`。面锚点必须与原 C1 几何吻合。可解释的楼板面和洞口锚点随联动更新。受影响而缺映射的锚点清为未知并列出复核项。

## 工作台与命令

从 Skill 目录执行。示例文件名和路径替换为实际项目位置，含空格时加引号。

```text
python -X utf8 scripts/wall_edit.py init project/wall-project.json --project-root project --store project/wall-store --blender "/path/to/blender"
python -X utf8 scripts/workbench.py build project/workbench.json --project-root project --output project/workbench-snapshot
python -X utf8 scripts/workbench.py serve project/workbench-snapshot --project-root project --wall-store project/wall-store --blender "/path/to/blender"
```

打开服务打印的本机地址，选择绑定任务，进入“直墙联动”。墙段起点或终点输入沿该墙的 **绝对轴坐标**，带动相连垂直墙线到该坐标。墙线平移输入法向的 **绝对轴坐标**，两端与相邻边重接。厚度围绕墙轴更新，高度从固定底标高量起。所选组内若两项写同一墙线，应保留一项目标。

将目标加入草稿，保存后勾选本次范围。预检展示原值、目标值、米制单位、受影响构件、净尺寸、锚点、C2/C3 以及旧检查复核项。应用所选在后台保存新副本，并在新 Blender 进程读取嵌入 C1、实际控制、求值外包络及墙角/墙底/洞口射线。核对完毕才发布新版本。新数值为 `design / unconfirmed`，原尺寸依据和确认记录保留。

关掉页面和服务后，用同一快照、项目根和存储重启，以新打印地址打开。未选草稿保留原版本，可按当前原值重新加入或移除。遇到原件变化或人工修改，先复核现有源并建立新基线。若写入失败，保留失败目录和上一完成版本，纠正故障后从页面恢复原操作。相同操作和内容的重放返回原回执。完成目录含 `wall-project.json` 与 `workbench-project.json`，可按需要直接读取新 C1/C2/C3 或建立新的独立接续存储。

脚本接续可用 [wall-edit 1](../assets/schemas/wall-edit.schema.json) 准备请求。填写 `state` 返回的版本、唯一操作 ID、控制项、原值、目标值和单位 `m`。依次运行 `preview REQUEST` 与 `apply REQUEST --preview-digest DIGEST`，均带 `--store` 和 `--blender`。预检锁定没有可应用摘要。中断后可按同请求与摘要加 `--recover` 继续。新版本写入采用 [本地草稿存储](batch-routes.md) 的完整文件发布方式。

## 成果及复核

`room.blend` 和嵌入快照对应同目录 `plan.json`、`config.json` 与 `room.blend.report.json`。`wall-changes.json` 记录尺寸链、原检查与文件绑定，`verification.json` 记录独立重开的安装关系取样。新 C2 绑定新空间，保留原资产定义及保护目标，受影响的共享尺寸列出候选供复核。新 C3 保留实例位置与 Fit，既有评估回到待复核，实际新 blend 绑定为空间输出。资产受墙移动直接驱动时拒绝应用，避免隐式位移。

适用范围为合成设计与当前显式拓扑的数值、几何及安装关系取样。真实结构判断、资产重新校准、现场通行、门扇、视觉验收及交换导出仍需各自证据。

# F5 / W4 受控直墙联动验收

2026-11-13用户批准原步骤10，第5批。实时 Git 工作区干净，本地和远端 `main` 均为 `961d3cd8c5dab952df5cbf045916d7f1fb067bea`。步骤9的 [原运行](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/43341662549) 对应该 SHA 的 Windows/Linux 两个成功 job。F5 的通过证据来自本批测试。按单 Agent 实施。

## 机制与取舍

采用 C1 中有依据的四面正交直墙，以显式南、东、北、西的有向顺序表达语义墙段和相邻关系。端点用绝对轴坐标，改变相连垂直墙的轴线；墙线平移用绝对法向坐标。南北墙通长、东西墙对接。厚度绕墙轴变更，墙底标高固定。墙线、内外墙面、净边界、外沿楼板与洞口在同一次计算中得到。门窗保留宿主、宽高和沿墙起点的距离，实际切割器偏移按新墙体原点换算。连接墙缺结构证据时锁住相应命令。超出受控拓扑、墙角反转、洞口侵入接缝和重复写同一连接墙线的所选组拒绝发布。

定向参考核查了 IfcOpenShell 0.9 文档的墙路径连接与重生成、FreeCAD 上游墙体文档的 baseline 与厚度对齐，以及 Blender 官方 Depsgraph 的求值对象。借鉴显式路径和宿主定位，沿用本项目几何节点、布尔驱动和现有副本构建器。未引入上述项目代码或依赖。Blender 5.1 的 Object API 页面返回 402，实际射线行为由本机 5.1.1 独立进程验证。 [IfcOpenShell 墙表示重生成](https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/geometry/regenerate_wall_representation/index.html) · [FreeCAD Arch Wall](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Arch_Wall.md) · [Blender Depsgraph](https://docs.blender.org/api/5.2/bpy.types.Depsgraph.html)

沿用 F1-C 识别原生图、驱动及参数的预检，沿用 F4 的本地编辑存储、所选摘要、写入互斥、版本发布、原操作重放及显式恢复。后台写入继续走原构建器的选中更新，发布前另起 Blender 进程核嵌入 C1、绑定、控制、原生几何、保留对象与安装取样。工作台只在显式绑定同一工作任务和原件后提供编辑入口。

核心 C1/C2/C3 与构建配置契约未改。新增两个实际消费者使用的项目/编辑 Schema；运行入口、操作指引、包白名单同步。原始尺寸保留，改动数值建立独立 `design / unconfirmed` 依据；保留资产规格、保护项、Fit 和原位。受影响的锚点、共享尺寸及已有检查在变化记录中追溯。旧 C3 的评估结论回到 `not_checked`，源资产证据继续绑定；新场景输出绑定独立回读后的 blend。变化未映射到资产位置时，资产待复核；直接依附变更构件的原生资产会锁定整组。

## 验收证据

本批本地证据目录为 `test/outputs/f5-wall-linkage-20261113/`。发布条件及限制见[运行指引](../../skills/spacebuilder-agent/references/wall-linkage.md)。

|层次|实际验证|
|---|---|
|契约与文件|本机 Python 3.11.15 和 3.14.3 各运行 262 项，261 通过，1 项因本机符号链接权限跳过。新 C1/C2/C3 使用原校验器，实际 handoff 读取新 C2，原只读工作台消费新项目记录。|
|原生几何|分别应用端点、平移、厚度、高度，再验同组四项。实际报告与嵌入快照一致。四项合并将净尺寸从 4.00 × 2.00 m 改为 4.48 × 1.85 m。原生 GN/驱动、人工材质及资产放置经独立重开保留。|
|安装关系|每次分别核四角对接面的 72 点、内边界 8 点、门窗洞内 10 点与实墙洞边 7 点、墙底与板顶 4 处。阈值 0.00003 m。门洞仍属南墙，沿墙 0.60 m；窗洞仍属东墙，沿墙 0.50 m。贴墙资产保持原位，旧接触检查转待复核。|
|失败与恢复|未知、承重、错墙段顺序及洞口越界拒绝。对单独试验母版实际手改保存后拒绝应用；旧源和同操作 ID 异内容拒绝。注入已保存后的真实 Blender 重开失败，核成功源/草稿摘要及失败文件，显式恢复只发一版。|
|工作台|实际 Chromium 在源码和解包各通过 16 项。解包版另有 6 项服务进程重启回读及 15 项 HTTP 检查。覆盖原值与差异、保存重载、切换勾选、只应用所选、重开、失败恢复及重放。|
|视觉、交换与现场|浏览器截图用于检查工作台显示。结果为合成设计及取样，现场结构、真实资产安装、门扇开启、通行、视觉采用和交换导出未验。|

验收中的故障记录保留在本地。首个合成 C2 夹具缺容差依据字段，按原契约补全后复验。首次浏览器断言把原净尺寸浮点结果直接与整数比较，改用数值容差后重跑。故障注入没有接触用户原工程。

源码与 127 文件隔离包各通过 66 项实际 Blender 5.1.1／契约断言，包含生成原合成基底、四次独立编辑、失败恢复、只读工作台与交接读取。旧 F4 合成往返用同版共享存储另验 46 项。包 CRC 与成员源码逐字节核对。证据包括 `accepted-source/conformance.json`、`accepted-isolated/conformance.json`、`final-unit-tests.log`、`instance-regression.json`、`package-accepted/manifest.json`、`browser-accepted/`、`http-verification.json`。

浏览器验收交付版为 `wall-299069f607d493657236`，模型 SHA-256 为 `086dd7e760878e8c354f66b0dcd859932b6b92f887edad551972f919cb80c66a`。墙角与内面样点最大误差约 0.00000060 m。未选西墙高度草稿保留，重开后显示其原基准版本。

## 提交与 CI

功能提交 `80ee18105e5090a79dcbd4dc7ed22e97abe8ca6d` 的 [CI 运行 43392696677](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/43392696677) 首次执行通过。Windows job `131776166029` 和 Ubuntu job `131776166214` 各通过 262 项、0 跳过，各建出 127 文件包。两 job 原始日志、check-run 和原始 annotations 已核，annotations 均为 `[]`。

本地隔离包由 Python 3.14.3 的 zlib-ng 打包。127 份成员与实际 Git blob 和解压文件逐字节相同。另用 Python 3.11.15 的 zlib 及 Windows、Linux 各自的 ZIP 平台标志重建，分别精确复现两个 CI 摘要。结果见本地 `platform-archive-equivalence.json`。

证据归档在 `feature-ci-evidence/` 和 `feature-ci.json`。本文收口提交的精确 SHA CI 另核，留 `closure-ci-evidence/` 和 `closure-ci.json`。CI 覆盖普通测试和包，本地 Blender、安装关系及浏览器另取实测。

## 交付与停止点

以完成目录的 `room.blend`、`plan.json`、`wall-changes.json`、`verification.json` 为交付。另附 `workbench-project.json`，原工作台已实际从该记录打开新 C1/C2/C3；`wall-project.json` 也已成功初始化为独立基线并预检。继续原草稿则按本地 `交付与重开.md` 重启原快照与原存储组合，在新地址进入“直墙联动”。保留全部成功和失败版本。需要回到原基底时使用原项目。验收结论覆盖本批限定的单房间拓扑与操作。完成步骤10后停止。

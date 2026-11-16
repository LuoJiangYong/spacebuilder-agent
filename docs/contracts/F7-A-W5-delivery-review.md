# 原步骤 11 的空间预览、质量和 Atlas 本地交付

本批为第 6 批，沿 F7-A V2–V5 和 F2-D/W5 接续第 5 批，基线 `d6694c77c3e9ac16df0ea9a97354af39684f1a93`。证据在本地忽略目录 `test/outputs/f7-w5-20261115`。原生范围使用已验收的 F3 双资产合成空间和其审稿历史。Atlas 使用用户保存在本机的 Hermes 成果。 [F3 记录](F3-collaboration-review.md) · [Atlas 落位](../stepwise-implementation-plan-2026-10-29.md#17-world-labs-atlas-路线与验收)

## 运行方式与约束

新版运行入口为[本地空间预览与 Atlas 成果交付](../../skills/spacebuilder-agent/references/preview-delivery.md)。质量与交付区按工作台任务、C1 和封存版本核对成果。原生反馈使用已有 F4 草稿、所选预检、原生副本、独立重开、GLB 回读和 C3 发布。W5 的用户决定按交付摘要单独记录。项目运行与审稿记录留在本地工作台，预览服务只开放清单成员，媒体支持范围读取。

Atlas 采用 Spark 2.4.0 和原有 Three.js 0.180.0。按 npm tarball 的 SHA-512 校验后仅归入运行组件及许可，Spark 模块 SHA-256 为 `a2f01f68dbcd5e060d55348f803e509fc789b97904e01b98763fcf0314351aaf`。Spark 所需的 `Pass.js` 取同版 Three.js，SHA-256 为 `444b409c235ead986893c472e720da1b779a56985c7d10b279c7944b52bd61c5`。浏览器使用版本锁定的本地组件。 [Spark 上游示例](https://sparkjs.dev/docs/) · [OrbitControls](https://threejs.org/docs/pages/OrbitControls.html)

浏览复验时补足了 Spark 的本地模块、GLB 内嵌纹理的 Blob 能力和 W5 表单的同源来源策略。大 SPZ 在 Chromium 软件渲染上直接绘制或现场生成多级细节代价较高，采用完整源流解码后最多显示 12 万点的采样方式。页面标明源点数与显示点数，下载保留完整文件。

## 本地取证

|验收范围|实际记录|
|---|---|
|确定性行为|普通 Python 3.14.3 运行 270 项，269 通过。Windows 符号链接权限用例跳过 1 项。新增 8 项覆盖归档/失败、机位文件、旧来源/校验、范围读取、预设机位、采用重开、缺 CLI 与本地导入。表单同源修复后复跑交付、F4 和工作台共 59 项，58 通过，原权限用例跳过。|
|隔离包|最终候选 139 文件，ZIP SHA-256 为 `4048687533e6e0ada5d054cf3c3cf28a2e0319e2a7b37f9a4a521355c993bcd5`。隔离脚本完成真实 F3 来源的原生捕获、方案构建和最终浏览器回读。证据分别在 `pack-final-03`、`isolated-final-03` 和 `delivered`。|
|原生与交换|后台 Blender 5.1.1 读取 F3 原组装的副本，原始封存件保持。将边几沿 X 移动 0.12 m，台灯随台面支撑更新。再从实际只读预览提出一项台灯改色，经 F4 保存、独立重开和空白进程 GLB 回读生成第 2 版 `74de60d53f7018ef235147dd03c5be12abb8afee36af204ea87aaedc7db74fc6`。实际两个实例的最大交换几何偏差约 0.00083 mm。文件由 `delivered/edits/versions/v00000002.json` 定位。|
|审稿与接续|W5 回读 F3 完整审稿历史 6.750 → 8.175、机位图、对应问题和复评，记录原审稿及原生副本摘要。摆位/改色后标旧审稿为历史，新版本保留待复核和用户决定。|
|Atlas 文件|星月夜为 200 万点 SPZ、内嵌纹理 GLB、8 组机位/图像/深度/置信文件，以及 38.08 秒 H.264 MP4。广州马场验证 200 万点 SPZ 及缺 GLB 的分支。两环境保留自有坐标。|
|实际浏览器|Playwright 驱动本机 Chromium，以 SwiftShader 验收 1440×930 和 420×800。36 项检查通过，另有第一段浏览器反馈导入和原生预检证据。涵盖多视图、墙体剖切、保镜头换实际方案、读取失败回退、旧反馈拒绝、现版重新发布、Atlas 导入、播放和重开。最终报告仅有故意注入的 503，未发生页面异常或出站请求。示例一次方案读取 46 ms，渲染约 38.5 ms/帧，适用于该机和该样本。|

导览验证范围为合成房间内两个预设机位和键盘切换。顶面、门扇运动、现场通行和净空依实际构件和证据。照片级渲染、新动画及 Atlas 云端生成分别进入后续规划。本站实时取景与用户采用分别验收。源项目及安装版属于各自的记录。

## 重开方式

在 PowerShell 运行本地证据目录中的 `reopen-workbench.ps1`，打开脚本输出的回环地址。从“质量与交付”打开第 2 版和历史交付。原生副本和 C3 在 `delivered/edits` 的已完成版本中。原生与 Atlas 独立站点放在 `delivery-accepted-02`，也可按[运行指引](../../skills/spacebuilder-agent/references/preview-delivery.md)用 `preview_delivery.py serve` 单独打开指定包。

精确提交的双平台工作流、实际日志和原始 annotations 一并保存到本地 `ci-feature`。本批按步骤 11 收口。

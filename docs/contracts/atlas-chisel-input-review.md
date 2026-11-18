# AtlasChisel 单机位准备与 Blender 5.3 验收

2026-11-18 用户要求继续下一批次，按[分步计划 §17](../stepwise-implementation-plan-2026-10-29.md#17-world-labs-atlas-路线与验收)接续原步骤 12 的 Atlas 可选路线。本地实证使用 `dual-assets / plan-room / space-r3 / room-a` 和正式静帧「入口方向全景」。原生版本为 `74de60d53f7018ef235147dd03c5be12abb8afee36af204ea87aaedc7db74fc6`，原生 Blend 的 SHA-256 为 `87ba89aed38a0c415c7269e7dae0f0f7381352dae73d81cf796d1cefb5a9a7ca`。用户随后批准一次云端调用，实际结果见[单图实跑与 W5 回读](atlas-chisel-cloud-review.md)。

## 单机位实测

目标栅格采用 1280×720。保留已验眼点、朝向和垂直视场，按 16:9 扩展水平视场。相机采用 RUB，世界坐标以米计，将 Blender Z-up 转换到 Atlas Y-up。求值网格的射线交点投到相机光轴，左上行序，无表面的像素记零。按实际 Blender 投影与序列化 Atlas 相机核对 9 个采样点，最大误差 0.000253 px 和 0.00000046 m。源网格、材质和实例前后读回一致，两个主体仍满足原机位的留边。 [相机约定](https://docs.atlas.worldlabs.ai/cameras-and-posed-images) · [深度要求](https://docs.atlas.worldlabs.ai/depth-guided-generation)

单通道 float32 EXR 有 870,161 个表面像素、51,439 个无表面像素，正值约 0.987–3.358 m。FFmpeg 全帧回读与 Blender 导出的深度逐像素相同。源码和隔离候选包得到相同的 EXR、相机和请求模板摘要。EXR SHA-256 为 `cf40d9b4200c71f8775eb770cc30d18517e58900be9ecb9ce8cd039b64cdf4df`。请求只含一张目标深度及其相机和成图描述，回传仅 RGB。模板保留资产 ID 占位符，等待实际上传回执。 [Chisel 单机位示例](https://docs.atlas.worldlabs.ai/atlas-chisel-tutorial)

## 工具与能力边界

|工具|本次证据与适用范围|
|---|---|
|Blender 5.3.0，构建 `02f0899d78e3`|实际求值本批合成场景、渲染同机位参考并输出深度。原生 `wm.spz_import` 导入星月夜 200 万点的高斯点云，保存新 Blend 后在独立后台进程重开，点数和属性一致。SPZ 与 C1 的实际尺度及安装关系仍待独立校准。 [Atlas Blender 说明](https://docs.atlas.worldlabs.ai/blender) · [Blender SPZ](https://docs.blender.org/manual/en/5.3/modeling/geometry_nodes/input/import/spz.html)|
|World Labs Atlas 扩展 0.1.4|官方 ZIP 校验通过，SHA-256 为 `227aa6cce448d9aa86e3037cf1803c74ea5d240b7e690075ca789851564ae4da`。隔离后台以 `project.import` 和 `frames.list` 离线导入已有星月夜 RGBD 的一帧及本批单通道 EXR 配套机位，各自保存重开，分别得到 750,319 和 870,161 点。首次直接调用 `frames.import` 的公开相机记录形状被拒绝，通过 `project.import` 的相邻 `cameras.json` 入口接续。扩展的在线能力需独立在线权限和项目密钥，Blender MCP 是宿主控制桥。该发行包的内部 Chisel 捕获写三个相同颜色通道，公开 API 文档要求单通道。本地扩展导入验证了本批单通道文件，后续实际 API 调用也接受了同一文件。 [Atlas 扩展安装与检查](https://github.com/worldlabsai/skills/blob/main/skills/atlas-blender/references/setup.md)|
|World Labs CLI 0.6.0 与 HTTP API|Node v25.5.0 下真实列出六种任务，项目资产访问复核通过，公开健康检查 HTTP 200。一次资产访问读取失效后复查成功。已确认文件上传、任务提交、原操作读取及产物下载各有入口，资产可读与任务提交权限分别验证。实际限额用开发者平台费率。获得授权后保存单次请求及幂等键，超时续查原 operation，链接失效重取原资产。 [CLI 安装和鉴权](https://docs.atlas.worldlabs.ai/cli) · [API](https://docs.atlas.worldlabs.ai/api-reference) · [计费](https://docs.atlas.worldlabs.ai/billing) · [操作](https://docs.atlas.worldlabs.ai/operations)|
|Atlas MCP|官方文档给出 OAuth 项目选择和同名任务工具，图像上传限于 JPEG、PNG、WebP。当前宿主没有连接 Atlas 任务工具，本地 EXR 的拟提交路径为项目 CLI 或 HTTP API。 [Atlas MCP](https://docs.atlas.worldlabs.ai/mcp)|
|W5、Spark 和 FFmpeg|W5 读取本次米制深度、相机、投影证据和本地状态。进程开合与文件恢复均用回环浏览器验证。Spark 继续沿用已有环境浏览验收；帧序列编码沿用 F8 边界。 [既有本地世界成果](F7-A-W5-delivery-review.md) · [原生媒体](F8-W6-walkthrough-review.md)|

## 复验与重开

本机普通测试 285 项，284 项通过，1 项受原符号链接权限限制跳过。最终候选包 158 文件，ZIP SHA-256 为 `2adda552b798a2480f6b2b2e4c29ebb2bbdd8e893dcc4421e9e015a628a0be68`。隔离包另起后台 Blender 取得同机位深度，实际 Chromium 11 项通过，覆盖当前与历史来源、两幅图实际尺寸、EXR 下载摘要、无采用动作、移动后独立重开、损坏拒读、还原后重开、窄屏和出站阻断。

本地证据在忽略目录 `test/outputs/atlas-chisel-20261118`。正式准备包为 `final-deliveries/overview-chisel`，原生证明见 `attempt-source`、`attempt-isolated-final` 与工具复验记录。运行 `reopen-workbench.ps1` 并从 W5「质量与交付」打开准备包，或按[使用指引](../../skills/spacebuilder-agent/references/atlas-chisel-preparation.md)独立重开。精确提交的 Linux、Windows 日志与原始 annotations 保存在 `ci-feature`。

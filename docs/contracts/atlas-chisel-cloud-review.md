# AtlasChisel 单图实跑与 W5 回读

2026-11-18 用户批准在当前 CLI 连接的 Atlas 项目提交已核定的合成房间 EXR、相机和成图描述，执行一次单图任务。使用[单机位准备包](atlas-chisel-input-review.md)中的 `dual-assets / plan-room / space-r3 / room-a` 和「入口方向全景」。原生来源为 `74de60d53f7018ef235147dd03c5be12abb8afee36af204ea87aaedc7db74fc6`，Blender 锁为 5.3.0。

## 真实操作

World Labs CLI 0.6.0 上传 2,279,878 字节单通道 EXR，服务返回 `READY` 和匹配本地字节的 CRC32C。EXR 的服务器资产记录未填写宽高，准备包和返回相机均为 1280×720。提交只替换模板中的深度资产 ID，保留原视角和成图描述，请求一张 RGB，空上下文并关闭返回深度与提示词增强。请求摘要为 `d6bdf04ae19c5c65e5700b16418559c1ea90b318876026f8666d4bc0dd123577`。 [资产回执](https://docs.atlas.worldlabs.ai/api-reference/create-asset) · [Chisel 请求](https://docs.atlas.worldlabs.ai/api-reference/atlas-chisel)

北京时间 10:10:43 接受唯一一次提交。用原操作 ID 查询终态 `SUCCEEDED`，任务版为 `atlasChisel v1`。下载记录的资产 ID 和相机与终态相同，获得 252,716 字节的 1280×720 JPEG。JPEG SHA-256 为 `c016510fa96f40992f7753cc10a13d7d7b9c54cd2c060635368cdd4147fd874d`，全帧解码通过。回执未列扣费金额，实际用量见 Atlas 项目用量页。 [原操作恢复](https://docs.atlas.worldlabs.ai/operations) · [计费说明](https://docs.atlas.worldlabs.ai/billing)

## 对照与回读

|范围|实际结果|
|---|---|
|相机|RUB、1280×720，最大内参差约 0.0000204 px、位置差约 0.00000012 m，旋转在数值精度内一致。验收阈值分别为 0.01 px、0.00001 m、0.001°。|
|空间与主体|墙地关系、边桌及其台灯的画面位置总体保持，双层结构和支撑关系可见。桌腿与灯罩的材质和颜色有生成变化。|
|可见开口及饰面|右上窗洞位置保留，成图增加了窗框、中梃、木地板和踢脚线。门洞未入画，现场安装和视觉采用仍各自待验。|
|W5 成果|关联准备摘要、原生版本、原操作回执和实际图像。与 Blender 同机位参考并排查看，画面对照和用户采用分开记录。包内回执使用本地可核对的 ID 和摘要，原始服务记录保留在本地取证目录。|

本机 289 项普通测试，288 通过、1 项受现有符号链接权限限制跳过。159 文件候选包 SHA-256 为 `a8e941f87c2bdc00f9adbf7390675d3d20498c94f797226606f7a70773ec7741`。解包后从相同的原操作下载重新核验并封存，成图摘要相同。Chromium 13 项实测通过，覆盖准备与成图关联、当前及历史来源、图像下载摘要与回执、移动后重开、损坏拒读、还原恢复、窄屏与本地出站检查。

首个提交 `b1c0b8b` 的 Windows 测试把同一临时文件的长短路径当成不同，Ubuntu 通过行为测试和打包后遇到 Blender 主下载源 HTTP 403。修复改为按文件身份比较，加入仅在传输失败时启用的 Blender 官方列表备用镜像，两路下载均校验相同的归档摘要和构建号。首跑 CI 日志和原始 annotations 保存于 `ci-cloud`，修复提交另见 `ci-cloud-final`。 [Blender 官方镜像列表](https://projects.blender.org/infrastructure/mirror/wiki)

本地取证在 `test/outputs/atlas-chisel-20261118`。原操作在 `cloud-overview`，W5 交付在 `cloud-deliveries/overview-chisel-result`，可移动包为 `atlas-chisel-result-overview.zip`。运行同目录的 `reopen-chisel-result.ps1`，从 W5「质量与交付」打开成图对照。带 `-Standalone` 可独立重开。生成图采用待确认，本次范围止于该原生来源的一张表现图。

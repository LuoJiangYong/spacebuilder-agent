# 远端CI恢复与积压核验

2026-11-02用户要求先完成待补CI，再实施下一微批次；后续CI伴随功能演进。起点`7282132feac346e79a62c582c4bd28264af59964`，本地/远端main一致且工作区干净。

## 实际结果

原12条流水线均为计费限制导致两个job未启动，合计24个job的steps为空、原始annotations明确账户支付/额度问题，没有测试失败证据。先在最新SHA试跑，通过后重跑其余11条；均在原run的attempt=2完成，没有改账户费用、改旧提交或跳过测试。

|精确SHA前缀|原run/第二次尝试|两平台测试数|包文件数|结果|
|---|---|---|---|---|
|f576d9b|[40683009143](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40683009143/attempts/2)|34|36|2 jobs成功、annotations空|
|175d126|[40685673860](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40685673860/attempts/2)|34|36|同上|
|5f712ae|[40686880391](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40686880391/attempts/2)|34|36|同上|
|1d7ef40|[40800956170](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40800956170/attempts/2)|34|36|同上|
|87b67f8|[40804739120](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40804739120/attempts/2)|34|36|同上|
|2620c1e|[40829985839](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40829985839/attempts/2)|34|36|同上|
|61164cf|[40865832958](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40865832958/attempts/2)|34|36|同上|
|0aa6609 F0|[40869968228](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/40869968228/attempts/2)|34|40|同上|
|2d58010 F1-A|[41013976548](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41013976548/attempts/2)|51|46|同上|
|5e3f28f F1-B|[41018135249](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41018135249/attempts/2)|57|53|同上|
|8fe178c 只读上下文|[41171465141](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41171465141/attempts/2)|69|59|同上|
|7282132 参数预览|[41193109249](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41193109249/attempts/2)|89|63|同上|

已逐一核run/head_sha/attempt、两个实际jobs及check-run、原始annotations与日志中的测试数量/OK及打包结果，12条/24 jobs全部通过、annotations共0。不是把主分支最后一次绿灯回填历史提交。完整SHA、job/check ID、原始结果与日志保留在忽略目录`test/outputs/ci-recovery-20261102/recovery-report.json`及同目录run/job文件，不入远端。

日志下载遇到TLS握手超时，受限重试只读请求后完成；未重跑已成功jobs或将读取失败当成功。GitHub连接器只列PR触发的commit runs，故用现有gh认证读取push Actions和原始接口；未暴露凭据。

## 后续开发约束与覆盖

解除2026-10-29起的CI延期安排。每个获批功能微批次本地验证后提交/推送，再核精确SHA的run、jobs、必需步骤与annotations；失败先修，不能引用本记录代替新提交。现有workflow自动发现`test_*.py`并按实时白名单打包，无需为每批硬编码测试数；以上34→89与36→63来自实际远端日志。

CI依旧仅覆盖Windows/Linux、Python 3.11普通单测与包检查，不安装Blender；实际几何、现场安装、视觉、模型导出、运行Skill安装发现和工作台/网站须另验。本次CI补验先行完成，之后才开始单墙有界编辑；其新提交CI另存结果。原始DWG/照片/模型、安装版和当前Blender窗口未改。

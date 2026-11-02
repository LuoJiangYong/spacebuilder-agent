# CI范围与复核

2026-11-02用户确认CI恢复，已完成[12条积压提交/24 jobs核验](CI-recovery-20261102-review.md)，精确SHA、第二次尝试、实际日志及原始annotations均已读取。此后结束延期，恢复每批本地验证、提交/推送后核当前SHA的CI；下面2026-10-29安排仅是历史记录，不再作为新批次延期依据。

恢复后的首个功能提交`ffe5c8d7dd2c53ef02769e27316fd848980b47ef`，[运行41398954326](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41398954326)已两平台通过，实际106单测/66文件包及原始annotations为空；详见[单墙编辑验收](F1-C-bounded-edit-review.md)。这验证了新普通单测和白名单伴随功能进入既有CI，Blender实证仍另列；本文收口提交和以后提交须另核自己的SHA。

2026-09-30用户要求执行CI验证。新增 `.github/workflows/ci.yml`，main推送、PR和手动触发；Windows/Linux、Python 3.11分别运行现有unittest及白名单打包/引用检查。仅只读仓库权限，无发布、部署或客户资料上传步骤。

2026-10-29最新安排：用户要求先启动F0，并将远端CI后续集中核验；具体本地证据见[F0验收](F0-review.md)。本批及后续明确获批微批次可在本地检查通过后按持续授权提交/推送，逐批保留SHA，CI记延后而非通过；真实本地失败先修。既有工作流配置未改，推送可能自动触发平台任务，本批不手动重跑/轮询或改账户费用。集中核验时再查届时确切SHA、jobs及原始annotations，不引用历史成功替代。

本地34项测试通过；36文件打包及diff检查通过。远端结果须按具体提交SHA查询Actions运行、jobs和check-run annotations，不以本地通过代替远端通过。运行入口： https://github.com/LuoJiangYong/spacebuilder-agent/actions/workflows/ci.yml 。

CI不安装Blender，不覆盖真实模型几何、安装、视觉或Web运行端。Blender验证继续单独提供本地后台证据；Windows/Linux的普通Python通过也不代表Blender跨平台通过。

配置依据：[GitHub工作流语法](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)、[Python构建测试](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)。

首轮 `a80e7116ccd7e5c3ce3956d12d0ce5d4f7f9b1d0` [运行36658008666](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/36658008666) 两任务成功。读取原始annotations发现Node20弃用警告及Ubuntu镜像迁移通知；随后更新官方checkout/setup-python release并固定ubuntu-24.04/windows-2025，复跑结果另外按最终SHA查询。

# CI范围与复核

2026-09-30用户要求执行CI验证。新增 `.github/workflows/ci.yml`，main推送、PR和手动触发；Windows/Linux、Python 3.11分别运行现有unittest及白名单打包/引用检查。仅只读仓库权限，无发布、部署或客户资料上传步骤。

本地34项测试通过；36文件打包及diff检查通过。远端结果须按具体提交SHA查询Actions运行、jobs和check-run annotations，不以本地通过代替远端通过。运行入口： https://github.com/LuoJiangYong/spacebuilder-agent/actions/workflows/ci.yml 。

CI不安装Blender，不覆盖真实模型几何、安装、视觉或Web运行端。Blender验证继续单独提供本地后台证据；Windows/Linux的普通Python通过也不代表Blender跨平台通过。

配置依据：[GitHub工作流语法](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)、[Python构建测试](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)。

首轮 `a80e7116ccd7e5c3ce3956d12d0ce5d4f7f9b1d0` [运行36658008666](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/36658008666) 两任务成功。读取原始annotations发现Node20弃用警告及Ubuntu镜像迁移通知；随后更新官方checkout/setup-python release并固定ubuntu-24.04/windows-2025，复跑结果另外按最终SHA查询。

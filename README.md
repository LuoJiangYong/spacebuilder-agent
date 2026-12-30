**简体中文** · [English](README.en.md)

# SpaceBuilder Agent

**从户型图到能继续修改的 Blender 整屋工程。**

面向住宅设计与室内建模的 Agent Skill。用已知尺寸搭起房间，逐件试摆家具，比较不同方案。交付效果图和漫游短片后，仍能回到原生工程接着改。

**[在线体验整屋](https://luojiangyong.com/spacebuilder-agent/)** · [成果画廊](docs/GALLERY.md) · [安装指南](docs/INSTALL.md) · [MIT](LICENSE)

<a href="https://luojiangyong.com/spacebuilder-agent/">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/home-chair.webp">
    <img width="100%" src="docs/media/home-chair.gif" alt="打开合成整屋。动图从整屋定位第二把餐椅，沿 X 轴移动 110 毫米，旋转 15°，对照原位，应用后撤销并返回整屋。">
  </picture>
</a>

11 个空间 · 55 个可选对象 · 两个自建案例

无需安装 · [查看静态图](docs/media/home-chair.webp) · [轻量版](https://luojiangyong.com/spacebuilder-agent/studio/)

## 四把餐椅，只动第二把

1. 打开[整屋工作台](https://luojiangyong.com/spacebuilder-agent/)，点 **操作导览 → 试摆餐椅**。看绿色选框，确认选中「餐椅 · 实例 2」。
2. 将 **X** 填为 **110** 毫米，**Y** 保持 **0**，**旋转**填 **15** 度。点「对照当前版」，再点「回到预览」。留意旁边那把椅子。
3. 点 **保存草稿 → 应用到演示版 → 撤销上次应用**。数值回到零后，点「返回整屋」，再点房子图标「整屋复位」。

[![同机位前后对照。左图是原位，右图中只有绿色选框内的第二把椅子移动并转向，邻椅保持原位。](docs/media/chair-change.webp)](https://luojiangyong.com/spacebuilder-agent/#still-subject=chair-02)

[直接定位第二把餐椅](https://luojiangyong.com/spacebuilder-agent/#still-subject=chair-02) · [放大对照图](docs/media/chair-change.webp)

从定位链接进入后，选「在副本中调整这件家具」。手机上先点「检查」，向下滚动查看操作按钮。

整屋有 55 个对象可查，其中 46 个可以试摆。演示中的修改、反馈和选版只在当前页面生效，刷新或换案例会清空。浏览器可以记住查看位置。网页不会写入 Blender、登记正式采用或提供住宅工程下载。

## 改动之后，怎样核对

- **换一件家具。** 在「操作导览」里选「替换茶几」，比较同类模型。选「复验餐车」，回查问题和修复候选。
- **排除机位干扰。** 在[五组方案对比](https://luojiangyong.com/spacebuilder-agent/#compare)中拖动分隔线，查看位置、配色或开口变化。用[预览与反馈](https://luojiangyong.com/spacebuilder-agent/#preview)记录意见。这些预设独立于刚才的试摆。
- **保留手改。** 打开[工程版本](https://luojiangyong.com/spacebuilder-agent/#versions=open)，点「查看合版场景」。第二把椅子的调整与第一把椅子的手动修改分别列出，可回到底版。
- **选机位看动线。** 从「操作导览」打开「整屋机位」切换六个视角，或选「跨空间漫游」，从南阳台经客厅走到餐厅。

## 从 Blender 面板到成图

切到第二个案例[日光客厅](https://luojiangyong.com/spacebuilder-agent/?case=daylight)。在[休闲椅试色](https://luojiangyong.com/spacebuilder-agent/#work/chair/0/iso)里选「深海青」。同一个场景还有沙发和地毯可以单独试色。

[![Blender 的空间构建侧栏选中休闲椅 CH-01，面料色已调成深海青。](showcase/media/panel-chair-1.webp)](https://luojiangyong.com/spacebuilder-agent/#panel/chair/1/iso/0)

**01　面板实拍** · [回看三步操作](https://luojiangyong.com/spacebuilder-agent/#panel/chair/1/iso/0) · [看大图](showcase/media/panel-chair-1.webp)

在 Blender 原生面板选中面料、改色，另存后重开，核对 CH-01 的位置、旋转和比例。

[![日光客厅的室内实渲图。窗边的休闲椅换成深海青，沙发和地毯保留原来的颜色。](showcase/media/room-chair-1.webp)](https://luojiangyong.com/spacebuilder-agent/#compare/chair/1/room)

**02　同机位实渲** · [对比两版](https://luojiangyong.com/spacebuilder-agent/#compare/chair/1/room) · [看大图](showcase/media/room-chair-1.webp)

拖动分隔线或用左右方向键，对照陶土橙与深海青。两张图均由 Blender Cycles 预先渲染。

**03　交付成果** · [三个机位](https://luojiangyong.com/spacebuilder-agent/#results/chair/1/room) · [四秒原版短片](https://luojiangyong.com/spacebuilder-agent/#results/chair/1/room/tour)

切换轴测、俯视和室内图。短片沿用拍摄时的陶土橙配色。整屋的十秒漫游是另一段浏览器实时预览。

**[看完整画廊的 12 个画面与操作 →](docs/GALLERY.md)**

## 从自己的资料开始

[安装后](docs/INSTALL.md)，把资料放在独立项目目录。新开会话，用自然语言说明目标，或点名 `$spacebuilder-agent`。已有工程可以从中途接续。

**只有一张平面图**

> 按这张户型图整理客厅。窗边墙长是我量的 3.6 米。请区分实测、推断和未知，先列出要补的尺寸和要单独建模的物件。

**只想试一个变化**

> 从项目入口找到餐区第二把椅子。在独立副本中沿 X 轴移动 110 毫米，旋转 15 度。保持其他椅子不动，检查支撑与冲突，保存后重新打开对照。先不要合版。

**准备交给别人看**

> 沿用我选定的方案和客厅机位，先出样张并预览漫游路线。确认后再制作。接收包只放我选中的图和短片，原生工程、尺寸依据和未决事项留在制作端。

<details>
<summary>展开从资料到交付的六个环节与操作指引</summary>

1. **建档与配准**　[整理资料](skills/spacebuilder-agent/references/intake-routing.md)，[定位平面](skills/spacebuilder-agent/references/plan-registration.md)，记录尺度来源、控制点和缺口。
2. **搭建空间**　[建立墙、板和开口](skills/spacebuilder-agent/references/space-building.md)，[拆分可独立修改的物件](skills/spacebuilder-agent/references/asset-handoff.md)，记录支撑和安装面。
3. **制作与回收**　[逐件选择复用或制作路线](skills/spacebuilder-agent/references/production-preparation.md)，[核对资产和摆放实例](skills/spacebuilder-agent/references/scene-assembly.md)。同款餐椅可以共享模型，位置各自保留。
4. **审查与试改**　从[整屋工作台](skills/spacebuilder-agent/references/workbench-readonly.md)定位问题，在支持的范围内[单件修改](skills/spacebuilder-agent/references/instance-editing.md)，留下独立版本与回退路径。
5. **原生接续**　用 [Blender 层级、节点与材质](skills/spacebuilder-agent/references/blender-editability.md)继续编辑，先[核对手改和来源冲突](skills/spacebuilder-agent/references/editing-delivery.md)，再决定是否合版和采用。
6. **按版交付**　为同一版本选取机位、审样和复渲，分开整理[静帧](skills/spacebuilder-agent/references/still-rendering.md)、[漫游](skills/spacebuilder-agent/references/walkthrough-rendering.md)和制作记录。

</details>

## 在本机使用

- **仅浏览演示**　完整三维视图需要 WebGL 2。无法加载时可看平面和部分面板，或用[日光客厅轻量版](https://luojiangyong.com/spacebuilder-agent/studio/)。下载源码后可直接打开 [showcase/index.html](showcase/index.html)。短片需要 H.264。
- **使用 Skill 和工作台**　已验证支持 Skill 的 Codex 宿主、Python 3.11+ 与[项目依赖](skills/spacebuilder-agent/scripts/requirements.txt)。
- **制作原生工程**　使用[指定的 Blender 5.3.0 构建](skills/spacebuilder-agent/assets/blender-lock.json)（`02f0899d78e3`）。已验证 Windows 本机及 Windows、Ubuntu 后台流程。macOS 尚未实测。

当前为源码候选 `0.1.0-rc2`，尚未发布安装包。在独立 Python 环境中，从可信源码的仓库根目录执行以下命令。输出目录须尚不存在。

```sh
python -m pip install -r skills/spacebuilder-agent/scripts/requirements.txt
python -B skills/spacebuilder-agent/scripts/skill_info.py
python -B tests/package_skill.py --output dist/new-candidate
```

这一步只构建候选。按[安装、升级与回退指南](docs/INSTALL.md)核对 ZIP、维护工具摘要和同名入口，首次安装后新开会话确认实际加载路径。升级前保留旧版和回执，用 `restore` 回退或用 `uninstall` 撤出所选安装。

## 常见问题

**能从任意 DWG 自动还原精确尺寸吗？** 需要可读图纸、控制点和尺度依据。缺少尺寸时先保留相对关系。现场结构、安装净空和施工条件需要另外核实。

**重开后找不到面板怎么办？** 先核对项目入口、Skill 路径和 Blender 构建。工作台的「功能导航」只列当前工程支持的入口。加载匹配模块后，在 Blender 的 3D 视图按 N 查看「空间构建」。见[运行诊断](skills/spacebuilder-agent/references/runtime.md)。

**资料会发到外部吗？** 演示只请求同站静态文件。真实项目的宿主与可选外部服务各有数据边界。使用外部路线前需明确输入、用途、授权和费用。准备交接不会自动提交任务。

## 验证与许可

运行 `python -X utf8 -m unittest discover -s tests` 验证通用行为。[Skill 入口](skills/spacebuilder-agent/SKILL.md) · [候选验收](docs/contracts/release-candidate-review.md) · [演示复现与验收](docs/contracts/showcase-review.md) · [实施计划](docs/stepwise-implementation-plan-2026-10-29.md#18-整屋工作台与后续顺序)

本项目采用 [MIT 许可证](LICENSE)。分发本软件或其实质部分时请保留版权与许可声明。[Three.js](skills/spacebuilder-agent/assets/instance-editor/vendor/LICENSE) 和 [Spark](skills/spacebuilder-agent/assets/delivery/spark/LICENSE) 等第三方组件保留各自的许可和署名。仓库不包含客户工程、原始资料或本机测试归档。

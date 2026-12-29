# SpaceBuilder Agent

从一张户型图开始，逐件整理家具、检查摆放，把方案交成还能继续改的 Blender 工程。你可以只换一把椅子的颜色，也可以沿用同一版房间制作效果图和漫游短片。

**[打开整屋工作台](https://luojiangyong.com/spacebuilder-agent/)** · [日光客厅](https://luojiangyong.com/spacebuilder-agent/?case=daylight) · [轻量版](https://luojiangyong.com/spacebuilder-agent/studio/) · [MIT 许可证](LICENSE)

点击动图即可探索整屋的 11 个空间和 55 个可选对象，无需安装 Skill 或 Blender。想试试图中的换色操作，可以直接打开「日光客厅」。

<a href="https://luojiangyong.com/spacebuilder-agent/">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/daylight.webp">
    <img width="100%" src="docs/media/daylight.gif" alt="进入整屋工作台。动图展示第二个案例日光客厅，选中窗前的休闲椅，换成深海青，拖动分隔线对比原版与试色版，再看室内成图。">
  </picture>
</a>

[查看静态图](docs/media/daylight.webp) · [安装与回退](docs/INSTALL.md) · [Skill 入口](skills/spacebuilder-agent/SKILL.md) · [本地预演](docs/contracts/showcase-review.md#完整工作台预演)

## 动手试一下

工作台左边是空间目录，中央可以旋转看整屋、切平面或调剖切高度，右边的检查器跟着选择变化。点顶栏的**功能导航**找面板，或点**操作导览**按顺序试一遍。

1. 在整屋中定位餐车，查看待处理问题，打开「修复复验」切换原件和候选。
2. 在「家具调整与试摆」选择第二把餐椅，改位置和角度，保存草稿、应用到演示版，再撤销。切到茶几可以换模型。
3. 在「方案比较」拖动分界线，在「工程版本」查看手改和合版。在「跨空间漫游」切换路线位置。
4. 在左上角切换到**日光客厅**，试试首图里的操作，把休闲椅从陶土橙改成深海青。

| 进入演示 | 可以试的操作 |
| --- | --- |
| [休闲椅试色](https://luojiangyong.com/spacebuilder-agent/#work/chair/0/iso) | 点休闲椅的白色标记或缩略图，选深海青，切到俯视看看它与地毯的位置。沙发和地毯也能单独试色。 |
| [Blender 面板](https://luojiangyong.com/spacebuilder-agent/#panel/chair/1/iso/0) | 按「选中面料 → 调整颜色 → 重开核对」回看原生操作。放大「空间构建」侧栏，核对实例 CH-01、颜色和变换。 |
| [方案对比](https://luojiangyong.com/spacebuilder-agent/#compare/chair/1/room) | 拖动分隔线，或用左右方向键比较同一机位的两张实渲图。再试试琥珀黄。 |
| [成果](https://luojiangyong.com/spacebuilder-agent/#results/chair/1/room) | 查看选中版本的轴测、俯视和室内图。切到[四秒短片](https://luojiangyong.com/spacebuilder-agent/#results/chair/1/room/tour)时，会看到拍摄时的原版配色。 |

两个案例都使用自建场景。整屋可以试摆、换件、比较方案和漫游。日光客厅还提供 Blender 面板实拍和渲染成果。试改、跟进和选版只留在当前页面，刷新或换案例会重置，浏览器会记住查看位置。网页不写入 Blender、不登记正式采用，也不提供住宅工程下载。

## 用自己的资料做一个项目

把项目文件放在独立目录。用普通中文说明想完成的事情，也可以点名 `$spacebuilder-agent`。可以从中间环节接续。

**只有一张图。**

> 按这张户型图整理客厅。窗边墙长是我量的 3.6 米，其他尺寸先标出依据和缺口。先给我拆件清单。

**已有场景，想动一件家具。**

> 打开项目入口，找到餐区第二把椅子。在独立副本里向桌子平移 5 厘米，保留第一把椅子的位置。先核对支撑和冲突，保存后重新打开对比。

**要交给他人看。**

> 沿用我指定的方案和客厅机位，先出样张。把我选定的成图和短片放进接收包，原生工程、位置依据和未决事项留在制作端。

| 环节 | 留下的结果 | 操作指引 |
| --- | --- | --- |
| 资料和空间 | 区分实测、推断和未知，保留原图定位与尺度依据 | [资料路由](skills/spacebuilder-agent/references/intake-routing.md) · [平面配准](skills/spacebuilder-agent/references/plan-registration.md) |
| 构件和家具 | 将墙、板、开口和独立物件绑定到同一空间，记录安装面与需要补齐的资产 | [可编辑基底](skills/spacebuilder-agent/references/space-building.md) · [拆件交接](skills/spacebuilder-agent/references/asset-handoff.md) |
| 生产和回收 | 逐件决定复用、Blender 制作、人工交接或已接通的外部路线，检查资产与实例 | [生产准备](skills/spacebuilder-agent/references/production-preparation.md) · [回收组装](skills/spacebuilder-agent/references/scene-assembly.md) |
| 审查和修改 | 从整屋定位单件，在支持的范围内移动、旋转、改色或换件，保留版本差异与回退入口 | [整屋工作台](skills/spacebuilder-agent/references/workbench-readonly.md) · [实例编辑](skills/spacebuilder-agent/references/instance-editing.md) |
| 原生接续 | 继续修改节点、材质和位置。核对手改与来源冲突，再决定是否合版及采用 | [原生控制](skills/spacebuilder-agent/references/blender-editability.md) · [手改交接](skills/spacebuilder-agent/references/editing-delivery.md) |
| 成果交付 | 按版选机位、审样、复渲，分别交付制作记录与可浏览媒体 | [静帧](skills/spacebuilder-agent/references/still-rendering.md) · [漫游](skills/spacebuilder-agent/references/walkthrough-rendering.md) |

## 安装与维护

| 使用场景 | 环境 |
| --- | --- |
| 浏览此演示 | 完整三维视图需要 WebGL 2。无法加载三维时可查看平面和部分面板，或打开[日光客厅轻量版](https://luojiangyong.com/spacebuilder-agent/studio/)。下载源码后可直接打开 [showcase/index.html](showcase/index.html) 离线体验轻量版。短片使用 H.264。 |
| 本机 Skill 与工作台 | 支持 Skill 的 Codex 宿主、Python 3.11 或更新版、[Python 依赖](skills/spacebuilder-agent/scripts/requirements.txt)。完整三维工作台需要 WebGL 2。 |
| 原生制作与复验 | [Blender 5.3.0 指定构建](skills/spacebuilder-agent/assets/blender-lock.json)。已核 Windows 本机与 Windows、Ubuntu 后台测试。macOS 尚未实测。 |

当前安装候选为 `0.1.0-rc2`，尚未发布安装包。可从可信源码在独立环境构建。在仓库根目录执行，输出目录须尚不存在。

```sh
python -m pip install -r skills/spacebuilder-agent/scripts/requirements.txt
python -B skills/spacebuilder-agent/scripts/skill_info.py
python -B tests/package_skill.py --output dist/new-candidate
```

1. **首次安装**　核对 ZIP 和外置维护工具的摘要，按[安装指南](docs/INSTALL.md)检查主目录和同名入口，再安装。新开会话，确认实际选中路径。
2. **升级**　先保留当前包与修改，检查目录摘要，执行 `update`，记录返回的备份编号。重开原项目核实来源与版本。
3. **回退或卸载**　用已核对的回执和摘要执行 `restore`，或用 `uninstall` 撤出所选安装。旧工程指定的版本仍可独立保留。不要把客户工程放进 Skill 安装目录。

## 常见问题

**能从任意 DWG 自动得到精确户型吗？**

平面配准需要可识读的资料和控制点。尺寸不足时可以保留相对关系，现场结构、安装净空和施工条件需要分别核实。

**工作台和 Blender 怎么分工？**

工作台负责选物、回查、对比和支持范围内的修改。原生工程保留可继续编辑的层级、节点和材质。查看旧图、保存副本与正式采用是三个独立动作。

**重开后找不到某个面板怎么办？**

核对项目入口、实际加载的 Skill 路径和 Blender 构建。工作台的「功能导航」只列当前工程支持的入口。原生侧栏需加载匹配的模块，在 3D 视图按 N 查看「空间构建」。详见[运行诊断](skills/spacebuilder-agent/references/runtime.md)。

**资料会发到外部吗？**

此演示只请求同站静态文件。真实项目使用的宿主和可选外部生成服务有各自的数据边界。使用外部路线前需明确输入、用途、授权和费用，准备交接不会自动提交任务。

## 验证与许可

可运行 `python -X utf8 -m unittest discover -s tests` 验证通用行为。另见[候选验收](docs/contracts/release-candidate-review.md)、[演示复现与验收](docs/contracts/showcase-review.md)和[实施计划](docs/stepwise-implementation-plan-2026-10-29.md#18-整屋工作台与后续顺序)。

本项目采用 [MIT 许可证](LICENSE)。分发本软件或其实质部分时，请保留版权与许可声明。第三方组件保留各自的许可和署名，包括 [Three.js](skills/spacebuilder-agent/assets/instance-editor/vendor/LICENSE) 和 [Spark](skills/spacebuilder-agent/assets/delivery/spark/LICENSE)。仓库不包含住宅工程、客户模型、原始资料或本机测试归档。

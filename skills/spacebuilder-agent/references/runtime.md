# 首版候选的运行与范围

当前候选身份见[版本文件](../assets/release.json)，C1/C2/C3 仍为 0.1。完整目录包含 SKILL.md、agents、references、scripts 和 assets。历史同名版本以实际文件和所属工程的候选清单为准。

## 首次使用与切换版本

1. 先确定要核对资料、接续工程还是另存编辑。只读接续优先找项目入口、交接清单或本地示例说明。查看独立交付时先用接收目录的启动方式。
2. 从选中的 Skill 目录运行 `python -B scripts/skill_info.py`，查看真实路径、版本、Python 依赖和面板摘要。要核原生环境时追加 `--blender "<明确选定的 Blender 程序>"`。未指定时只列要求。遇到同名候选，优先按用户指定的项目与路径核实。不能确认版本时只列出差异，不执行写入。
3. 旧工程如要求固定版本，保留旧入口和配套面板。新候选维护用包外的 INSTALL.md 和 local_skill.py，安装前核压缩包及工具摘要，升级和卸载先核当前目录，保存回执。不要把压缩包、客户项目或备份放到技能发现目录。
4. 工作台点「功能导航」查找当前可用入口及版本。来源核对中可以浏览，等待状态完成再判断是否能接续。浏览器不会显示本机安装路径。关闭后用原项目入口重开。

历史 F0 指引涵盖双路由、批次例外、协作、评分与下游交接。按实际工具和授权确定执行范围。

## 运行环境

[整屋单件独立预览](preview-delivery.md#整屋单件独立预览与反馈)的接收端使用 Python 3.11 或更新版的标准库和支持 WebGL 2 的现代浏览器。仅制作端使用工作台依赖和[锁定的 Blender](../assets/blender-lock.json)。预览包与工作台候选包分开保存。

有限家具实例编辑和V0/V1浏览见[实例往返](instance-editing.md)：需要实际Blender、绑定C1/C2/C3的原生模型及WebGL浏览器。依赖Three.js 0.180.0和MIT许可已本地随包，无需CDN、云账户或运行Skill重装；只读快照默认不开放源应用。

进阶[本地预览与质量交付](preview-delivery.md)使用同一 Three.js 版本。Atlas SPZ 使用随包的 Spark 2.4.0（MIT），终端只需普通 Python 和现有契约依赖。原生派生和反馈应用使用显式 Blender 路径。可选 Atlas CLI 检测与首次使用指南见工作台质量与交付。

[同源多机位静帧](still-rendering.md)由普通 Python 启动独立 Blender 进程。单任务 F4 既有实测为 Blender 5.1.1 的 Cycles CPU，沿 W5 浏览。整屋试摆版本使用[锁定的 Blender](../assets/blender-lock.json)和整屋静帧图库。制作侧需留足大场景加载、光线追踪和保存检查记录的资源。移位接收包仅需 Python 3.11 及以上标准库及现代浏览器。

运行条件按任务核对。早期合成场景使用 Windows、Python 3.11 与 Blender 5.1。整屋只读检查用普通 Python 和脚本依赖。涉及原生制作时按[版本锁](../assets/blender-lock.json)核构建。独立图包和短片的运行条件见对应指引。

普通Python运行validate_contracts.py、build_handoff.py、prepare_references.py、receive_asset.py及build_space.py/enhance_scene.py的启动端。依赖见[requirements.txt](../scripts/requirements.txt)。在用户允许的隔离环境可安装：

```text
python -m pip install -r scripts/requirements.txt
```

不要将普通Python依赖装进Blender当作默认要求。inspect_asset.py、control_panel.py、blender_editability.py的场景操作在Blender Python执行；bpy不是需要另行pip安装的依赖。build_space和enhance_scene通过显式--blender路径启动后台子进程。带空格的路径加引号，Windows控制台可用python -X utf8。

register_plan.py也运行于普通Python，复用既有jsonschema依赖；[显式平面配准](plan-registration.md)可输出新C1/来源副本/诊断/回读报告，无需Blender/GDAL/QGIS，不承担OCR或DWG转换。原C1/C2/C3仍为0.1，配准说明另为1；后续空间基底/安装另验。

build_space.py在后台Blender保存C1/绑定快照及版本化框架证据，最后产出回读报告；详见[空间基底接续](space-building.md)。原 Blender 5.1.1 实证来自有界合成房间，不能推广为所有版本/图纸、现场安装或工作台运行通过；旧无框架基底须保留并另建，不静默更新。

仓库新增原生质量门以及[短漫游](walkthrough-rendering.md)，以[Blender 锁](../assets/blender-lock.json)为准。旧验收记录沿各自版本解释。历史场景只有通过原生读回才能继续。漫游制作另需本机 FFmpeg（支持 libx264）与 ffprobe。单任务媒体回放不需要 Blender 或编码器。

[整屋漫游](walkthrough-rendering.md#整屋原生漫游)制作和图库回查沿用对应整屋静帧的本机路径和版本条件。接收目录使用 Python 3.11 及以上标准库和支持 H.264 的浏览器，直接看 MP4 只需本机视频播放器。

build_spatial_context.py在普通Python生成[只读空间片段](spatial-context.md)，复用现有依赖；C1-only不需Blender。显式附原生基底时须提供Blender路径，在独立后台只读核模型/内嵌快照与报告，不保存、不替换当前场景。build_handoff.py的--context/--context-root可选消费该快照；未提供时沿原行为，不自动要求或创建全屋数据。

inspect_parameters.py依[参数预览](parameter-preview.md)重新读取同一有效原生基底，输出已识别的结构参数能力及绝对目标数值预览；需普通Python现有依赖和显式Blender路径，不需新库。当前只识别有限GN构件，未应用参数、不写C1/模型、未求值变更后的网格；不能当成通用编辑执行器。

edit_wall_height.py是另外的[有限写入入口](wall-height-edit.md)，普通Python启动后台Blender，只对明确要求的单墙height创建新尺寸来源、原生副本及同源上下文，使用现有jsonschema依赖；不连接当前Blender窗口。只有完整receipt及实际回读通过才交成功版本，预览、失败attempt与成功交付分开。

workbench.py提供[本地只读工作台](workbench-readonly.md)：显式工程记录→C1/C2/C3与来源/hash的冻结页面；可直接打开或用普通Python回环服务核当前输入。无需Node/前端安装或Blender；仅浏览任务/资料/二维边界和实例登记，不执行源编辑、模型渲染或下游制作。工程输入说明版本为1，不修改C1/C2/C3 0.1。浏览器实证与模型运行验证分开，具体已验证环境见该批记录。

需要DWG读取/转换、图片理解、生图或外部模型生产时，由当前环境的真实工具承担；本包没有附带DWG转换器、生图API或外部供应商密钥。工具不可用时交付可复制任务材料和明确缺口，不假装生产完成。

## 从任意位置启动

保存路线后可接[完整生产准备](production-preparation.md)，新增batch_preparation.py与create_preparation_demo.py仍仅用标准库/既有jsonschema。冻结包生成新C1/C2副本和真实交接，不写原件，不接供应商或Blender执行；旧安装版是否包含本能力须另查实际文件。

workbench.py显式--route-store开放[批次路线草稿](batch-routes.md)，由route_plan.py解析项目/工作批默认与单项例外，追加保存项目草稿并导出中文仅准备说明。route_plan_version=1独立于C1/C2/C3；不带参数仍只读，无新依赖，不生成生效C2或触发生图/模型服务。草稿文件完整发布依赖目标本地磁盘支持硬链接，失败保留旧版本，不覆盖原件。

先定位Skill实际目录，使用脚本绝对路径；项目输入与输出使用各自实际路径，不依赖开发仓库。仅做契约自检时可用包内合成示例：

```text
python scripts/validate_contracts.py assets/examples/space-plan.json --task assets/examples/asset-task.json --assembly assets/examples/asset-assembly.json
```

这些示例的未知值和零hash用于契约演示，不是已读真实文件。生产工作应换成用户项目事实；不要将合成尺寸或图片路径填入真实工程。

## 本机版本与历史任务

整套工程移位后，若有[只读交接清单](workbench-readonly.md#完整接续与目录迁移)，从当前候选的 `scripts/project_handoff.py` 核验。旧安装缺少此脚本时使用项目指明的隔离候选，保留原安装。仅接收图影的用户直接打开对应接收目录，无须搬迁整个工程。

项目入口指定隔离候选和接续目录时，以对应候选的脚本与[工程版本与成果](workbench-readonly.md#工程版本与成果)为准。检查 `workbench.py check --help` 是否包含 `--resume`。旧安装只支持原入口时保留它，明确说明本次脚本位置。

先确认本次打开的是哪个工程。普通请求如“继续这个住宅的空间建模，检查整屋工作台资料有没有变化”。点名可用“使用 $spacebuilder-agent，回看这个工程已交付的漫游和对应静帧”。只有用户指定的项目或可以唯一确定的入口才能作为依据。

- 同名安装可能同时存在。日常工作在不带同名候选的目录进行。需要原候选时按项目明确指定的路径重开。以实际选中的 `SKILL.md` 所在目录为基准，使用该目录内脚本的绝对路径。不要按目录时间、版本标签或列表顺序换版。若指定版本缺失，说明冲突，保留原有入口。
- 有整屋或单任务快照时，按项目入口找到包含 `review.json` 或 `snapshot.json` 的目录与共同根。需要核对来源时运行下方第一条。它读取实际文件，报告执行路径、入口及脚本摘要、快照摘要、文件差异和缺少基准的数量。非零退出时检查差异或错误，去掉 `--summary` 看逐文件结果。文件未变仅说明与快照一致。需要交互时按[整屋工作台](workbench-readonly.md)启动。
- 查看已交付图片或视频时可直接打开原文件。需要核验制作记录时按任务执行第二或第三条。再按[静帧](still-rendering.md#整屋原生静帧)或[漫游](walkthrough-rendering.md#整屋原生漫游)核对对应的存储、当前来源与采用。只读状态命令核验已封存内容，当前原生工程另查。缺件时保留历史，不混用其他任务的文件。

```text
python -B -X utf8 "<所选目录>/scripts/workbench.py" check "<快照目录>" --project-root "<共同根>" --summary
python -B -X utf8 "<所选目录>/scripts/render_stills.py" status "<静帧任务目录>"
python -B -X utf8 "<所选目录>/scripts/render_walkthrough.py" status "<漫游任务目录>"
```

## 初次使用与面板

先从用户的当前目标选择[路由](intake-routing.md)，未拆分资产走[分批交接](asset-handoff.md)，已回收资产走[组装](scene-assembly.md)。明确“先讨论”时不创建模型。新增资产保留独立任务和文件，回收后沿同一空间规划组装。

安装到目标环境前明确Skill目录和现有版本；不覆盖用户已修改安装。Codex自动发现及真实调用需要安装后验证，包格式通过不代表已发现。本候选的显示元数据提供名称和默认提示，不是运行权限。

Blender统一面板可手动执行工程内嵌脚本；自动启动模块是单独的本机安装，不随Skill复制自动启用，也不要求全局允许blend脚本自动执行。详见[Blender可编辑性](blender-editability.md)。

## 能力边界

已提供资料与任务路由、契约与交接、参考准备、有限规则基模、显式增强、资产检查及 C3 登记。有限实例移旋、支撑与改色可以保存至新副本并重开。下游可交有界方案、预设站点和 Atlas 本地产物。复杂组装、校准、照片级渲染、新动画和 Atlas 云端执行按当前适配及授权衔接。

全链路入口见[工作流](workflow-map.md)，协作依[交接职责](collaboration.md)，生产/审稿读[标准与有界修复](review-and-scoring.md)，只做工作台/下游读[当前交接边界](workbench-downstream.md)。使用第三方 3D 服务时按[Hi3D MCP 执行](hi3d-mcp-execution.md)核当前宿主连接、请求与费用，回收时用独立后台 Blender。

本地编辑示例见[副本与回读](workbench-readonly.md#本地示例与原生另存)。普通 Python 与 Blender 进程分开，后者核对 `assets/blender-lock.json` 的版本和构建。迁移时连同配套运行目录一起保留，不修改日常安装。

首版工作流和隔离案例通过不等于所有真实资产都已验证。后续按实践问题修订Skill，用户项目文件和原始模型留在项目输出目录，不放进Skill安装目录。

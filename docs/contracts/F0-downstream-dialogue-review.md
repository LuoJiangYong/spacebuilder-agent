# F0：下游对话、制作简报与成果回读验收

2026-11-02批准并开始，2026-11-03本地验收完成。起点6e5334b07703a0fb33a5636843d1a1ac1e9293ba，main/既定私有远端一致且工作区干净。**源码知识/模板/走读本地验收及功能提交CI均通过**：功能SHA为44fc6e1f295af9465a024775f9991fd2c829f0bb，[运行41558559750](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41558559750)，不由起点绿灯代替。本文收口提交仍核自身CI并另存结果。

## 用户结果与批准边界

用户在明确提出下游或已有阶段成果准备交付时，能从源码Skill取得适用选项、实际能力/缺口与理由，承接多选/沿用/改选/仅准备/暂缓；中文制作简报、局部差异及真实成果回读可直接复制到项目侧说明。有效决定承接，不新增固定确认；能力和执行范围分别说明，路线选择/简报保存不补成收费/上传/发布授权。

只交知识和准备交接：不改C1/C2/C3或其他Schema、执行脚本/测试、模型/渲染/UI/网站/服务、代理调度，不改189/当前Blender/旧安装版，不外部上传或发布。此次单Agent，自审不是独立评估；源码/包可读不等于新版已安装/自然语言发现已验。

## 第一性原理与失败侧

1. 用户需要看懂现有成果接下来能做什么、将交什么；选项不能只藏在开发方案里。
2. 已有事实是四份相关运行指引、有效源/契约及通用下游说明；没有下游启动器或通用执行器。
3. 最小机制是入口触发＋实际源/选择承接＋三段中文模板，不增加状态平台或另一套空间事实。
4. 只更新规划不能改变可读取Skill；先做UI/执行器又扩大范围。将现有规则落入源码和包，比新增机器协议更小。
5. 成功依据是实际入口/引用、模板与包读回、正反例决策和旧CLI保持；文件/契约通过不证明几何/照片级/运行端通过。
6. 失败侧重点：无模型借演示、旧源/旧passed混用、只改一项重审全流程、暂缓后重复菜单、准备假报完成、选路线扩成费用/上传/发布、技术通过代用户采用。走读逐项检查，缺项保留未决，不补造事实/预算或执行回执。

## 实际修改与消费者

|位置|本批结果|
|---|---|
|[源码入口](../../skills/spacebuilder-agent/SKILL.md)|阶段成果触发、实际能力/理由、多选沿用、暂缓/无关CI不重复与按需交接|
|[资料路由](../../skills/spacebuilder-agent/references/intake-routing.md)|模型包/蓝图/静帧/Web/动画及组合接续；有效源、已决定/未知与仅准备|
|[下游交接](../../skills/spacebuilder-agent/references/workbench-downstream.md)|具体七步链路、三类能力说明、逐路线规格/验收、局部改选/源变化与实际成果回读|
|[编辑交付](../../skills/spacebuilder-agent/references/editing-delivery.md)|成功源接续、受影响简报/检查与未选成果保留|
|[三段模板](../../skills/spacebuilder-agent/assets/templates/downstream-brief.md)|制作前中文摘要/参数、局部前后差异、制作后逐项文件及七层证据；按需使用，不强制JSON/文件/新确认|
|[白名单](../package-files.json)|66→67文件，仅新增运行模板，版本仍0.1.0-rc1；用源码SHA/包hash区分修订|
|AGENTS、实施索引、主方案§9.1、分步§13、用户旅程§5.1|同步批准/知识验收和后续消费者边界|

核心ID/字段/单位/坐标/状态/版本均未变，不迁移Schema/模板JSON、脚本、面板或agents元数据；不改既有106项测试来镜像文案。工作流总览/runtime和原协作/审稿指引仍准确且已指向下游；工作台/网站规划和DESIGN仍为未来页面/执行职责，不因新增知识改成完成。无新机器消费者，不建空模块或修改CI数量配置。

入口3610字符，按宪法3500字符审查提醒复核：本批只替换末尾按需路由段，具体选项和三段模板留在参考/资产中，不为压缩数字改写无关能力。

## 定向参考与采用

核查GOV.UK官方[Check answers](https://design-system.service.gov.uk/patterns/check-answers/)、[Confirmation pages](https://design-system.service.gov.uk/patterns/confirmation-pages/)及[Task list](https://design-system.service.gov.uk/components/task-list/)三候选；采用核对摘要、只改单项/保留已有内容、真实结果及接续的机制。动态页面于2026-11-02读取，无固定版本；页脚内容声明OGL v3.0。未复制第三方代码/样式/素材、下载依赖或采用固定提交页面，完整范围及不采用项见本批reference-research.md。

## 本地验证

证据目录为test/outputs/f0-downstream-dialogue-20261102/，沿开始日期保留；2026-11-03完成不搬移旧证据，不进Git/远端。

- baseline.json冻结起点143跟踪文件、36安装文件及三个代表性旧模型/报告hash；安装版和原件末次核验另记delivery-audit.json。
- unit-tests.log/result.json：Python3.11.15实际运行106项普通单测通过，日志hash与被测源码/测试hash固定；没有安装依赖或运行Blender。
- candidate-verification.json及source-checks.json/isolated-checks.json：源码和67文件隔离包从独立工作目录各7条实际CLI通过，包含Skill格式、旧C1/C2/C3、双资产交接及黄金内容、拒绝覆盖且字节保持、关闭补图只准备、拒绝external_auto及拒绝C2新增下游字段。预期拒绝退出1，没有产出可冒充成功的文件。
- package-accepted/manifest.json：67文件ZIP，SHA256为5985d4767d2eeaa5c51fb20dcaa542b5617c0ad4bf7bff300ba0e32cb533d821；CRC、逐文件hash与源码/解包字节一致，两根各131处包内链接有效。
- behavior-walkthrough.md：12个合成请求先源码、后隔离包复核，覆盖局部成果/组合参数、取消/只改机位、无模型/工具、旧源、外部动作、部分完成/缺文件、暂缓/CI及蓝图来源。由同一作者上下文走读，不是24个自动测试或独立模型评价。
- sample-brief.md、sample-difference.md、sample-result-readback.md实际写入回读，引用已有合成space-r4成功源及真实hash，只交准备说明；未创建模型、图像、网页或媒体。
- delivery-audit.json复核完整变更范围、未改脚本/Schema/测试、源码/包一致、36文件安装版和受保护旧源保持、治理链接/UTF-8及Git边界。后续Git/CI原始记录保存在同目录。

终端会话恢复后原测试会话句柄已过期，实际unit-tests-result/log已存在且通过，按文件/hash核实完成，没有据句柄失败重跑或把未读结果写成功。

## 七层结论、回退和停止点

|层次|本批结果与限度|
|---|---|
|文件|源码/模板/准备说明、引用/包读回及哈希；旧安装和指定原件保持|
|契约|旧0.1/交接/拒绝反例回归通过；无新下游机器协议|
|几何|未新验，未执行Blender；引用旧单墙回执仅支持原批范围|
|安装|未新验，真实尺寸/现场/开启/通行仍保留未验|
|视觉|仅知识行为自审；无新图/照片级评审、独立审稿或用户采用|
|导出|说明文件/Skill ZIP回读通过；无新GLB/模型或媒体导出|
|运行端|普通Python源码/隔离CLI通过；新版安装/宿主发现、Blender/浏览器/服务/媒体未新验|

功能提交已核run 41558559750/attempt 1：Ubuntu job/check 125663329446、Windows 125663330054均成功，实际日志各106 tests/OK与67文件包，原始annotations各为空；原始run/jobs/check/annotations及日志存feature-ci-evidence，摘要为feature-ci.json。CI只覆盖普通Python/包，不能证明语义走读或下游制作运行。

本次只补验收记录，源码和包hash保持，无需重复本地全量测试；已重核文档/范围/引用及原件/安装保持。本文收口提交仍按精确SHA查两平台jobs、必需步骤/实际日志及原始annotations，另记closure-ci.json/closure-ci-evidence；最终refs和干净状态见final-git-state.json，不把功能绿灯挪用为收口结果。

回退可用本批反向提交恢复源码/模板/白名单和状态说明，保留验收历史及旧包；原模型/安装版无需恢复。交付本批知识、模板、走读、候选与对应CI后停止，不自动进入F1-C实例/其他参数、F2-A或任何下游制作。

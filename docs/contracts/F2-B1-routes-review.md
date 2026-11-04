# F2-B.1：双路线、继承例外与项目草稿验收

2026-11-04用户明确批准上一轮具体建议后实施。起点main为afbb109493cabb50e34df031c78a7362531619ad，与私有远端一致且工作区干净，F2-A收口SHA的CI仍通过。当前实现/本地与新提交CI按下述分项取证，未以旧绿灯代替本批结果。

## 用户结果与范围

在现有工作台勾选资产，分别选择参考准备/生图意向和3D生产路线，预览项目/工作批默认、分组展开的单项例外与恢复继承。项目侧追加保存版本，关闭浏览器/服务后恢复磁盘选择，导出并读回中文仅准备交接。源旧或草稿并发冲突时保留原记录及未保存修改。

不写原C1/C2/C3，不生成生效新C2，不制作/采用参考候选，不调用Blender/模型/收费/上传/发布，不改189或当前Blender，不派子Agent，不重装运行Skill。此为F2-B/W2首切片；生效任务冻结、候选采用和执行尚未完成，不能把它标成全F2-B通过。

## 第一性原理与失败侧

1. 用户缺的是在实际页面选择本批怎么准备、怎么生产并可靠接续，不是再复制一份路线知识。
2. 现有C2只记录生图开关/有限生产路由，F2-A只读HTTP拒绝写入；它们不能直接承载完整参考计划。
3. 最小机制为共用解析器＋项目侧版本化草稿＋显式启用的受限保存/导出，页面与CLI读同一规则；C1/C2/C3事实不复制到第二套工程。
4. 仅存浏览器缓存无法跨重启接续；此时升级生效C2/服务/源编辑又越界。用既有Python/HTML/CSS/JS和jsonschema，无新框架、数据库或依赖。
5. 成功看逐项有效选择/来源、默认变更保护、磁盘版本/内容hash回读、关页重启和源/并发/失败反例；准备成功不等于模型或用户采用。
6. 失败侧重点为默认覆盖例外/完成项、off触发生图、auto_service偷偷变manual、同C2不同工作批意向混淆、旧源/并发覆盖、响应未知重复写入、下载冒充保存、局部改动清全项目与跨任务串状态。逐项保留/拒绝/说明未决，不以假进度化解。

## 源码与真实消费者

|位置|本批职责|
|---|---|
|[route_plan.py](../../skills/spacebuilder-agent/scripts/route_plan.py)|解析/来源/保护/差异，追加版本与同源/并发检查，中文准备文件与回读；供页面和CLI消费|
|[草稿说明](../../skills/spacebuilder-agent/assets/schemas/route-plan.schema.json)、[模板](../../skills/spacebuilder-agent/assets/templates/batch-route-brief.md)|route_plan_version=1项目选择与作用范围；中文选择/差异/未决/原任务引用，不是生效C2|
|[workbench.py](../../skills/spacebuilder-agent/scripts/workbench.py)、[routes.js](../../skills/spacebuilder-agent/assets/workbench/routes.js)及原页面/样式/导航|显式--route-store才开固定操作；默认F2-A仍只读，来源/模型不写，已有快照1兼容|
|[合成工程](../../skills/spacebuilder-agent/assets/examples/routes-demo/project.json)、[行为测试](../../tests/test_route_plan.py)|同项目两个工作批、保护项和独立无C2项目；继承/例外、勾选、旧源/重放/并发/失败与受限HTTP|
|[运行指引](../../skills/spacebuilder-agent/references/batch-routes.md)、原runtime/资料路由/工作台指引、[白名单](../package-files.json)|实入口、实际能力/停点与源包/安装版区别；76→84文件|
|AGENTS、实施/分步/主方案、工作台/页面与用户门禁|同步批准/切片状态，不把后续全W2或执行当成已完成|

原C1/C2/C3 Schema、已有生产/参考准备脚本、原合成例/测试、requirements、Blender面板及agents元数据保持。新侧文件只保存选择及源绑定，原C2.batch_id、asset_id/instance_id、单位/轴、任务版本和状态不变；工作批沿已有workbench_task_id范围，不新建永久分组继承。完整参考方案未登记保留未知，同一原C2跨工作批意向冲突列未决。已有下游中文模板参数/选项未变，新增批次准备模板按相同真实源/选择/差异/结果语义消费，不宣称下游制作接通。现有工作台工程输入/快照1无需改字段或迁移，显式启动能力独立于工程事实。

## 定向参考与取舍

2026-11-04读[VS Code作用域优先级](https://code.visualstudio.com/docs/configure/settings#settings-precedence)、[源码MIT许可](https://github.com/microsoft/vscode/blob/main/LICENSE.txt)、[GOV.UK修改/回读机制](https://design-system.service.gov.uk/patterns/check-answers/)及[Python3.11文件接口](https://docs.python.org/3.11/library/os.html#os.link)。只借鉴逐层覆盖、数组整体替换和局部回改保留输入；不导入源码/组件，不采用额外固定确认。VS Code源码MIT、GOV文档OGL、Python文档PSF；没有新增第三方代码/字体/包。文件发布采用同目录完整临时文件＋排他链接，本机已实测，Windows/Linux另核逐SHA CI；失败保留旧版，不退化为覆盖写。具体平台仍以本批实际结果为准。

## 本地证据与验证层次

证据目录`test/outputs/f2-b1-routes-20261104/`全部忽略、不进Git/远端。baseline.json固定起点156个跟踪文件、36个安装文件及指定保护模型/报告hash。

最终普通Python完整回归153项运行、152通过、本机符号链接权限用例1项跳过，见reviewed-unit-tests.log和reviewed-unit-tests-result.json；新增25项通过，128项原回归保持。首轮CLI测试发现Windows子进程编码差异，显式-X utf8及读取编码后通过，没有改全局环境。差异复核补正同内容重放与其他页面保存恰好交错时的回执：返回本请求匹配记录，不能借回读新状态把另一请求的内容当本次保存；故障交错用例及最终全回归已通过。

源码和84文件隔离包各25条CLI正反例、各148个内部链接通过；ZIP成员/CRC/逐文件字节与源码、隔离目录一致，见reviewed-candidate-verification.json、source-reviewed-checks.json和isolated-reviewed-checks.json。最终候选ZIP的SHA256为1f85ffbb10e64f36f68ba376f75ec75f4e88b1ee07604c839a3a2792cfcadce2。此前候选和验证原样保留，最终交付用package-reviewed与isolated-reviewed，不把旧候选测试当最终包。

实际Chromium149浏览器专项共56项检查：双路线/继承/勾选17、响应丢失与并发13、源漂移与其他工作批独立接续5、恢复继承/最终保存及显示17、最终包服务和全新浏览器重启4。原始日志分别为browser/isolated-flow.log、conflicts-flow.log、drift-flow.log、final-ui-flow.log、reviewed-restart-flow.log；检查过实际截图，包括1440×900、1280×800、390×844、200% CSS放大、深色/实色、高对比与花纹背景、键盘顺序/可见焦点。窄屏路线表在自身区域横滚，整页无横溢；响应丢失测试刻意中断一次请求，最终全新浏览器无应用控制台错误。最后追加的并发回执修复仅在解析器后端，页面字节未变；最终隔离包另实跑重启/原草稿/中文文件回读。

最终浏览器样例为磁盘r10，context-a保留Blender单项例外，context-b继承人工交接，两项蓝图＋多视图且生图off，合成保护项不纳入。源漂移只改实验资料副本并已按原字节恢复；原输入、指定模型/报告和36文件安装源码hash保持。安装目录另有3个9月遗留pyc缓存，单列证据、未清理或安装。实际中文准备文件在final-route-records内回读，不代表新图像、模型或生产授权；交付打开方式见忽略目录的交付说明.md。文件/允许差异、编码/212个变更文档链接和最终包核对见delivery-audit.json；26个允许变更文件以外的140个原跟踪文件保持。

|层次|本批验收边界|
|---|---|
|文件|原输入/输出/安装文件hash保持；新增草稿/中文说明完整落盘/回读，拒绝覆盖与非法路径|
|契约|草稿1、原0.1兼容、有效选择/来源、受保护字段/未知与作用范围；不计生效新C2或源编辑|
|几何/安装|未新建、未执行/复验；原记录只读，不因选择复用而记安装通过|
|视觉|实际页面布局、键盘/降级/窄屏/放大自审与浏览器行为；不是模型视觉或用户采用|
|导出|只导出准备说明及候选Skill包，无新图像/模型/媒体|
|运行端|实际CLI/受限本地HTTP/浏览器；旧安装版/自然语言发现和生产/下游运行器未更新未验|

## Git、回退与停止

本地→diff→既定私有main提交推送→精确SHA jobs/日志/原始annotations，失败同批修复，不跳下一阶段。CI仅普通Python/包，浏览器另计本地证据，Blender/安装/模型视觉/下游不计通过。收口提交核自身CI，原始结果留本批目录，不以循环改文档代替。

功能提交6d65799ccd6ffa18884b5125a0ffc892e8ed65c5已推送既定私有main；精确SHA的[Skill CI run 41790593750](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41790593750) attempt 1通过。逐job读取check-run head_sha、步骤结果、原始日志和annotations接口，结果如下：

|job / check-run ID|实际普通Python测试|实际包检查|原始annotations|
|---|---|---|---|
|windows-2025 / 126442808601|153通过，0跳过|84文件，通过|[]，count=0|
|ubuntu-24.04 / 126442808886|153通过，0跳过|84文件，通过|[]，count=0|

实际run/jobs/check-run/原始annotations/日志在feature-ci-evidence，汇总feature-ci.json。CI产包摘要各自留存，最终本机ZIP与源码/隔离目录的84文件字节核对另计，未混用归档摘要。此验收收口只修改本文件；其自身精确SHA CI完成后记入closure-ci.json和final-git-state.json，交付前必须核完，不借功能绿灯冒充。最终工作区/远端和保护文件hash再读回；临时服务/测试浏览器已停止，输出和草稿均保留。

回退可停止临时服务并回退本批源码/白名单/引用，或重开原快照及草稿版本。新记录追加留存，不删除旧成功文件；原C1/C2/C3/模型和安装版未写，无事实迁移要撤销。交付后停在F2-B.1，不自动进入生效C2冻结、参考采用、生产、F2-B剩余、F4或安装/189。

# F2-A：最小只读任务、资料与空间工作台

2026-11-03用户批准进入下一批次，2026-11-04本地收口。起点main为0aa95894a65cfc00eccf35d300fc66f28bfef980，与既定私有远端一致、工作区干净；上一F0的精确SHA CI已实时读回通过。本批源码/隔离包/浏览器本地验收及功能提交精确SHA CI均通过：59ae3df71654763bdace47bc6882a973e5f01cee，[运行41751887172](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41751887172)。本文收口仍另核自身SHA，不以起点或功能绿灯代替。

## 用户结果与批准范围

用户可以打开一个真实可运行的本地只读工作台，从磁盘任务记录恢复已有资料、空间版本和C3实例登记。无模型仍显示资料/未知；同一资产两个实例可以分别在目录/示意图选择并回显各自版本与变换。来源hash、旧记录检查和用户采用状态分开；源变化/坏文件局部提示，保留旧快照和其他任务。

只交F2-A最小W0/W1切片：任务/资料/二维C1边界和C3原点，不交3D模型浏览、原生对象选择、平面交互校准、任意DWG/OCR解析、F2-B路线编辑、生产/评分/代理调度、源编辑桥、几何/渲染/网站/服务、收费/上传/发布或189生产。不改当前Blender、运行Skill安装和原始素材/模型；本批单Agent。

## 第一性原理与失败侧

1. 用户需要把散落的已有任务、资料、空间/实例身份放到一个可重开的只读视图；不必先实现全部F1-C编辑协议。
2. 已有C1/C2/C3和通用验证器能提供真实记录，已有基底报告可按文件/hash关联；缺的是实际页面、接续与源漂移提示。
3. 最小机制为显式工程输入路由→版本/契约检查→持久冻结快照→只读页面；可选回环服务只核源hash，不建立第二套空间事实。
4. 仅截图没有行为闭环，直接平台化/数据库/React构建链和3D引擎又扩大本切片。选自包含HTML/CSS/JS与普通Python标准库，复用既有jsonschema，无新运行依赖。
5. 成功须有真实CLI/文件、列表/二维/检查器联动、关闭重开、无模型/缺文件/旧源反例、浏览器截图和源码/隔离包一致证据；几何/安装或用户视觉采用分别报告。
6. 失败侧重点是任务串状态、用asset_id选择全部实例、报告与同版本但异内容C1混用、旧passed冒充新源、复制原文件或开放任意路径/命令、演示图充模型、缺模型冒称完成及放大后内容不可读。逐项拒绝或明确降级。

## 源码、接口与同步边界

|位置|真实职责|
|---|---|
|[workbench.py](../../skills/spacebuilder-agent/scripts/workbench.py)|build新目录快照、check源hash、serve受限回环页面；坏任务局部保留，旧输出/原件不写|
|[工程输入说明](../../skills/spacebuilder-agent/assets/schemas/workbench-project.schema.json)|workbench_version=1，只路由任务/文件/显式空间，不复制生产事实或扩展C1/C2/C3|
|[页面](../../skills/spacebuilder-agent/assets/workbench/index.html)、[样式](../../skills/spacebuilder-agent/assets/workbench/workbench.css)、[交互](../../skills/spacebuilder-agent/assets/workbench/workbench.js)|中文/稳定ID、只读任务与资料/空间、局部错误、完整能力说明、键盘、浅/深/实色和窄屏|
|[合成工程](../../skills/spacebuilder-agent/assets/examples/workbench-demo/project.json)|既有C1/C2、只做登记的两实例C3、无模型/未知局部C1；占位resource/hash明确非实物|
|[行为测试](../../tests/test_workbench.py)|范围/未知/重复身份、版本/坏输入、文件变化、重开/防覆盖、HTML转义与受限HTTP行为|
|[运行指引](../../skills/spacebuilder-agent/references/workbench-readonly.md)、Skill/runtime/下游指引|真实入口/能力、源/输出与准备交接回读，源码包和旧安装版分开|
|[白名单](../package-files.json)、AGENTS、实施/分步/工作台与设计记录|67→76文件候选，版本仍0.1.0-rc1，以SHA/hash区分修订；批准/实测/未来边界同步|

C1/C2/C3 0.1、空间/资产/实例身份、单位/轴和原状态不变，不修改原Schema、现有脚本/面板或元数据。新工程说明有实际页面/CLI消费者，不是新领域协议或空模块；二维原点使用fit→placement，normalization不重放。原F0下游模板参数/选项未新增，仍只准备交接，已同步指引中“工作台可查看”与“下游网站未接”的能力区别，不把快照当制作成果。网站规划、外部服务、执行/评分标准及原路线解析无本批消费者，保持规划，不提前新增字段/适配器。CI工作流不变，自动执行普通Python与白名单；浏览器与Blender覆盖分别说清。

## 定向参考与实际取舍

2026-11-03核查[GOV.UK任务清单](https://design-system.service.gov.uk/components/task-list/)、[官方源码许可](https://github.com/alphagov/govuk-frontend/blob/main/LICENSE.txt)及[MDN脚本CSP](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/script-src)的当日页面。GOV源码MIT，设计文档OGL；只借鉴任务恢复/文字状态和内容/控制分层，不导入代码/组件/素材，也不采用“所有任务完成才继续”的规则。MDN采用hash允许既定脚本、数据转义及禁止任意执行的机制，实际浏览器验证。Apple页面正文受动态页面/读取器限制，本批视觉取舍沿已有DESIGN，不声称重新完整读到该页。无第三方包、字体、图标或服务引入。

## 验收证据与结果

证据目录：`test/outputs/f2-a-workbench-20261103/`保留开工日期，全部忽略、不进Git/远端。`baseline.json`记录起点145个跟踪文件、36个安装文件与指定保护模型/报告hash。实际结果：

- `unit-tests.log`及`unit-tests-result.json`：128项运行、127通过、1跳过，52.861秒；新增22项中21通过、1为本机不允许创建符号链接而跳过。Linux CI应实际执行该项，Windows结果按原日志报告，不能称128项均实际通过。
- `final-candidate-verification.json`、`source-final-checks.json`与`isolated-final-checks.json`：源码与任意隔离位置各14条实际CLI正反例，含旧C1/C2/C3、双资产交接/防覆盖、生图关闭/非法自动路线/封闭字段、新两实例C3、工作台构建/核源/防覆盖/源漂移/坏版本/快照篡改拒绝。各138条内部链接、76文件字节一致，原输入/旧输出保持；包CRC及逐文件hash回读。
- 最终包`package-final/spacebuilder-agent-0.1.0-rc1.zip`为76文件，SHA256 `c8360bd5cbff51a02ce7843b3752aba8dcfc4e93803176625ebb3d23cbd56b9e`；解压`isolated-final/spacebuilder-agent`。前一包与错误/通过快照保留定位，最终交付以此hash及`final-preview/`为准。
- `browser/`内正例、失败、漂移、表面/系统色、中断、重启原始CLI日志和截图：列表/二维/检查器单实例联动、键盘焦点、无模型/未知、跨任务隔离、来源字节与解释分离、恶意文本不执行、栅格图/解码失败、真实旧基底绑定、仅文件离线快照、源变化局部提示/恢复、服务断开与新浏览器/服务重开均实际走通。最终包系统色另复核，不把手工走读称独立评审。
- Browser插件未提供，复用已有Playwright CLI 0.1.22及显式已有Chromium 149.0.7827.55，无新安装。1440×900、1280×800、390×844及200% CSS放大实际检查/截图；浅/深、纹理背景、磨砂/实色、强制颜色、减少动效可用。文本编辑/输入法、原生浏览器菜单缩放、其他浏览器/操作系统和3D性能未验，不以CSS放大替代全部无障碍认证。
- 单测后只调整运行文案及最后一处强制颜色CSS；Python/测试/原契约实现未变，最终包CLI与该CSS实际浏览器已复核。指定保护模型/报告及旧36文件安装版按基线逐hash复核；Git/diff/链接/排除和逐SHA CI另存实际结果。

现已实际捕获的失败：错误选取同scene/revision的历史C1不能关联现有模型报告；追查原内容hash后，复用配套源C1与原报告/模型通过文件绑定，错误快照保留，不放宽检查。浏览器首轮发现实例长ID标签重叠、选择重绘丢焦点及200%放大主列被挤窄，已改为目录对应编号/稳定ID检查器、恢复键盘焦点和容器宽度降级，复测截图保留；高对比SVG另改用Canvas/CanvasText与Highlight/HighlightText并确认黑白/选中对比。没有重跑Blender或重建已有合格工程。

|层次|本批范围|
|---|---|
|文件|读取项目/C1/C2/C3/来源及既有模型/报告hash；PNG/JPEG/WebP只读小图预览；缺失/冲突/不支持格式明确|
|契约|既有0.1验证器、工作台路由1、快照完整性/显式空间与稳定实例身份；不声称模型参数或源写入契约完成|
|几何/安装|未新建、未在Blender复验；C1边界/C3原点仅示意，原报告单列|
|视觉|本地工作台可读性/布局截图自审；模型视觉及用户采用未验|
|导出|自包含页面/JSON快照与候选Skill包；未新导出模型/图片/媒体|
|运行端|本地Python CLI/受限HTTP/浏览器验收；旧36文件安装版、宿主自然语言调用、3D网站和下游制作未更新/未验|

## 精确SHA CI

功能提交59ae3df71654763bdace47bc6882a973e5f01cee的push运行41751887172已核两平台jobs、实际原始日志和原始annotations：Ubuntu job 126318678047、Windows job 126318678359各实际128项全部通过、76文件包通过，annotations接口均为`[]`。Windows runner实际通过符号链接用例，本机权限跳过不影响其真实CI执行。原始文件与日志hash见`feature-ci-evidence/`和`feature-ci.json`；没有手动重跑或dispatch。

本文收口提交仍核自己的SHA/jobs/日志/原始annotations，结果保留`closure-ci.json`、`closure-ci-evidence/`及`final-git-state.json`，不循环修改本文来代替该核验。CI只覆盖普通Python/受限HTTP行为与包，浏览器为上面的本地证据；Blender、运行安装、模型视觉和下游制作仍不在此CI覆盖。

## 回退与停止

可停止本批回环服务、重开原快照或按Git回退本批源码/白名单/引用；旧成功源、原模型和安装版未写入，无模型/生产状态迁移可回滚。新生成物留本批明确目录，保留失败及通过证据，不批量清理历史。功能提交CI已核，本文收口继续核自身精确SHA；交付后停止，不自动进入F2-B、F1-C下一参数、F4或安装/189批次。

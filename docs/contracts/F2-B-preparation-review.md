# F2-B：完整生产准备闭环验收

2026-11-05用户批准按2026-10-29原步骤6的完整结果实施。起点main为438716d26db89706ed6e58c172a8c470562a77e0，本地/远端一致、工作区干净。复用F2-B.1，不将候选采用、C2冻结或回读拆成独立审批批次。

## 目标与边界

从已登记资产与路线出发，参考需求→真实指令文件→实际候选查看/观察记录/采用→新规格/任务包→原有校验/空间上下文/交接消费者→真实文件回读与磁盘接续。未接服务显示待接；不以准备结果冒充执行。

不调用生图/3D服务、模型生产或源编辑，不收费/上传/发布，不改189或当前Blender，不派子Agent，不重装运行Skill。原C1/C2/C3/参考/模型只读，必要新来源仅进入新C1副本；未知尺寸和原验收状态不升级。

## 第一性原理与失败侧

1. 用户缺口是完整可交接准备结果，不是又一个草稿按钮。
2. 现有路线记录不含实际候选/采用和执行工具，旧C2消费者不能读取页面意向。
3. 在已有项目草稿旁增版本化准备记录及完成回执，由CLI/页面和既有消费者共同读取；不新增数据库、服务或第二套尺寸事实。
4. 候选绑定真实文件/hash、原规格/设计及参考需求；逐项观察记录由人提供，不以脚本读取或点击自动判视觉通过。
5. 验收同时覆盖四条原路由、参考on/off/undecided、换图/换需求/旧源/并发、完整包的真实消费者与恢复。
6. 冻结包先在独立attempt写完并校验，完整回执排他发布；失败留文件、无成功回执，同内容重放读原成果，不重写成功输出。

## 定向参考

2026-11-05重新读取[Python3.11文件发布接口](https://docs.python.org/3.11/library/os.html#os.link)、[GOV.UK局部回改/回读](https://design-system.service.gov.uk/patterns/check-answers/)及[JSON Schema封闭对象](https://json-schema.org/understanding-json-schema/reference/object#additionalproperties)。比较只保留浏览器草稿、直接改源C2与独立准备记录/完整包三种机制，选择最后一种：沿用完整临时文件＋排他发布，局部回改保留其他选择，封闭新记录并复用旧0.1消费者。不导入第三方代码/组件，无新依赖。

## 验收记录

本地验收完成，原始证据放test/outputs/f2-b-preparation-20261105，全部忽略、不进Git或远端；提交与精确SHA CI按后文收口。完成原步骤6的本地准备目标，不自动进入F4或实际生成。

|真实文件/消费者|本批作用|
|---|---|
|[batch_preparation.py](../../skills/spacebuilder-agent/scripts/batch_preparation.py)、[准备Schema](../../skills/spacebuilder-agent/assets/schemas/batch-preparation.schema.json)、[冻结包Schema](../../skills/spacebuilder-agent/assets/schemas/frozen-batch.schema.json)|候选/观察/采用、局部失效、工具/部件/复用、p版本及不可覆盖完成回执；CLI与HTTP共用|
|[preparation.js](../../skills/spacebuilder-agent/assets/workbench/preparation.js)、原workbench/routes/样式|整批简报/条件/变更、实际图片/观察、保存/指令/冻结/历史回读；原件只读，不增同义确认|
|[prepare_references.py](../../skills/spacebuilder-agent/scripts/prepare_references.py)、[build_handoff.py](../../skills/spacebuilder-agent/scripts/build_handoff.py)|真实消费同源参考模式/视图、新C1/C2/上下文和冻结关联，校验新任务摘要；旧调用兼容|
|[合成创建器](../../skills/spacebuilder-agent/scripts/create_preparation_demo.py)、[工程](../../skills/spacebuilder-agent/assets/examples/preparation-demo/project.json)、[行为测试](../../tests/test_batch_preparation.py)|四条原路线与保护项，单独输出诊断图/空场景GLB；不把它们充作真实模型/视觉证据|
|[运行指引](../../skills/spacebuilder-agent/references/production-preparation.md)、SKILL及相关references、[包白名单](../package-files.json)|真实入口/能力/参数/停点和旧安装版区别，84→92源码文件|

C1/C2/C3 Schema、原样例/既有测试、requirement、Blender面板、agents元数据与旧路线存储保持。新来源只进入新C1副本及新scene_revision；C2 task_revision按冻结操作生成，task_id/asset_id/design_revision/原batch_id、尺寸/来源/保护项不变。新上下文重新绑定新任务，不借旧基底报告宣称新C1几何复验。复用文件复制进包，但几何/安装仍not_checked；旧C3继续关联旧任务。原已等待/回收/完成项沿用，不重置planned。

新增preparation_version=1、batch_package_version=1由页面/CLI与既有交接消费者实际读取；原route_plan_version=1、workbench快照1和0.1契约兼容，不创建空适配器或公共注册平台。参考模式不塞入封闭C2，随冻结清单被交接实际消费。下游既有选项/模板未改参数；本批指引同步源/选择、实际准备结果和未验项，未新增制作能力。

完整普通Python回归184项运行、183通过、1项本机符号链接权限用例跳过，新增31项均通过，见final-unit-tests.log/result.json。此前183项回归与开发失败记录独立保留。首轮修复C2 plan_ref误加project_id；另发现深目录长路径限制，缩短本批目录/素材名后通过，不修改全局Windows设置或旧发布器。

源码及92文件隔离包各25条既有CLI和22条完整准备CLI（各47条）、各157个内部链接通过。完整准备CLI覆盖四路线/保留项、on/off实际指令、候选/观察/采用、新C1/C2/上下文及原build_handoff命令再消费、换图/旧版本拒绝和原输入字节保持，见preparation-cli-verification.json、source/isolated-preparation-cli.json与final-package-verification.json。

浏览器专项61项检查：主链23、响应丢失/并发10、候选变化5、原源变化4、最终交付界面与重启19，原始日志在browser，汇总browser-verification.json。实际Chromium149，Browser插件未提供，复用已有Playwright CLI，无安装。保存/冻结响应丢失后读真实完成记录、同请求重放不新增完成；旧页面拒绝覆盖并保留未保存输入。候选或同revision不同字节源改变均拒绝相关动作，成功包保留；故障只改演示副本，原字节已恢复。

实际检查1440×900、1280×800、390×844、200% CSS放大、深色/实色/高对比和花纹背景、键盘全文滚动/可见焦点。末轮发现候选hash撑宽窄屏，补换行并简化观察字段显示名称；其后只改CSS/观察字段标签，Python/Schema/夹具未变，未无故重复完整Python回归。交付包重新构建、CRC/成员/全文件字节与源码/隔离目录核对，最终界面重启复查通过，应用/控制台/CSP无错误。CI仍测试最后精确SHA。最终包package-delivery、isolated-delivery，SHA256为09a24838ed202029a87ef437ffff707c71eb713a2f4cac620cca5630a7986686，见delivery-package-verification.json；先前候选保留、不混作最终包。

最终示例为磁盘准备p6、五项选择，完整包15文件、四项新C2和一项原checked记录沿用；A使用已记录的两幅合成候选/B人工交接/一项复用文件/一项混合分工。PNG诊断图、空场景GLB及观察声明只验流程，不算真实资产视觉或几何通过。当前完成操作9e626a20dd56088091356328181ed601f6879a3f8faa8b4f53edcd7e8f8b996d，原始入口见final-demo-package.json及交付说明.md。

|验证层|结果和界限|
|---|---|
|文件|原输入/36安装源码/指定保护文件hash保持；准备版本、参考/复用复制、包清单及正文实际回读，失败/历史保留|
|契约|四路线、新C1/C2、同源上下文、候选/采用/影响、版本/CAS/重放及原消费者通过；不改原C3|
|几何/安装|未生产或复验；空场景/文件识别和旧报告不充本批几何/安装结果|
|视觉|实际产品界面和候选图片解码/观察协议通过；没有真实资产审美/一致性或用户采用验收|
|导出|实际新任务/参考指令/交接包及候选Skill包；无生产模型、照片级图或媒体输出|
|运行端|真实CLI、受限本地HTTP、浏览器与恢复；旧36文件安装版、自然语言发现/调用未更新未验|

## Git、回退与停止

本地验证→31个批准文件的diff/编码/引用与原输入核对→提交/既定私有main推送→精确SHA两平台jobs/日志/原始annotations。CI只普通Python与包，不替代本地浏览器、几何、安装或下游。功能与必要验收收口各核自身SHA，原始证据留本批忽略目录。

功能提交e69fd582c05f8c60022e8408e6849b75db116eea已推送main；[精确SHA CI 41979844325](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41979844325)第一次运行通过。按原始run/job/check-run、每个job日志和annotations接口核验，非仅看总绿灯：

|job / check-run ID|结果|实际测试|实际包|原始annotations|
|---|---|---|---|---|
|ubuntu-24.04 / 127087168352|success|184通过、0跳过|92文件|[]，计数0|
|windows-2025 / 127087168678|success|184通过、0跳过|92文件|[]，计数0|

原始响应/日志及各job独立包hash见本批feature-ci-evidence、feature-ci.json；不同平台ZIP元数据可不同，不将其hash与本地ZIP强行等同。最后diff核对仅31个批准文件，145个原跟踪文件、36安装源码及3个指定保护文件保持；247个变更文档内部链接有效，UTF-8/LF/无BOM、diff检查与源码/归档/隔离92文件字节一致。仅本记录的收口提交仍核自身精确SHA，实际提交与运行结果留交付说明.md、closure-ci.json及final-git-state.json，不为回写自身SHA无限产生新提交。

回退可停止本批临时服务并回退本批源码/指引/白名单，或沿用旧路线/准备记录与先前完整包；不删除已成功/失败attempt、原C1/C2/C3/模型/参考或用户手改。两个本批失败单测在系统Temp留下的深目录，后续清理被自动审批审查以blocked by policy拒绝，已保留，不以绕过审查继续清理。交付后停止本F2-B完整准备目标，不新增下一内部微批；原步骤7—13仍待用户明确批准。

# F1-A 平面资料接入统一空间验收

日期：2026-10-30。状态：**源码功能及本地隔离验证完成，远端CI按用户要求延后集中核验**。起点`0aa6609a42f2a6472e491bab1cdcf10fcadd8edf`；最终提交由本批Git记录定位，不把起点当交付SHA。

## 1. 授权、结果与停止点

用户批准在F0之后实施F1-A：图纸定位、尺度/方向、尺寸来源与未知接入统一空间数据。按[ADR-005](../decisions/ADR-005-plan-registration.md)交付可执行入口，而非仅更新方案：原始平面文件＋已识读标注的相对平面C1＋配准说明，生成同身份、新版本的新C1及可回放证据。多个资产继续共用这份C1，避免分别猜房间坐标。

首个受限输入profile要求上游AI/人工已实际识读和标注，不自动理解任意DWG、OCR或照片透视。原资料与输入C1不覆盖；没有新增真实189建模、生图、服务调用、UI或并行代理，没有修改当前Blender或重装运行Skill。完成后停在F1-A；F1-B/C未自动获批。

## 2. 实际实现与兼容

|位置|结果|
|---|---|
|[register_plan.py](../../skills/spacebuilder-agent/scripts/register_plan.py)|校验输入版本/frame、冻结图源hash与范围，计算统一缩放/旋转/平移及显式Y翻转；生成新C1、输入/来源副本、正逆矩阵/逐对象点位/尺寸链报告与诊断SVG，写后读回、报告最后写入、拒绝覆盖|
|[配准Schema](../../skills/spacebuilder-agent/assets/schemas/plan-registration.schema.json)|registration_version=1的执行侧说明；绑定plan_ref、图源、方向、标尺、检查点/容差、新revision/frame；核心C1/C2/C3仍0.1|
|[合成例](../../skills/spacebuilder-agent/assets/examples/registration-demo/plan.json)|真实可读SVG文件/hash＋相对草稿＋配置；4000mm标尺映射4×2m房间，门平面锚点为[0.5,0,0]；墙高/厚、门高仍未知|
|[配准指引](../../skills/spacebuilder-agent/references/plan-registration.md)、入口及既有参考|接入路由、执行/读回、来源/未知、C2更新plan_ref与受影响task_revision、后续构建条件；未将配准报告状态加入C3生命周期|
|tests/test_registration.py、包白名单|17项新增行为测试；可打包运行文件40→46，候选仍0.1.0-rc1，以Git/包hash区分；不发版或安装|

保持project/scene及空间/构件/锚点ID，改变scene_revision/frame；原Measure数值、单位、basis、confirmation与旧unresolved不被升级或删除。无可靠尺度输出relative_only，暂估/推断输出draft，尺寸链冲突输出needs_review并添加稳定问题。registered只表示本次配准计算完成，不表示图纸正确、三维/现场或用户采用通过。z=0只是平面投影基准。

核心Schema、旧脚本/示例、依赖和agents元数据未改；新代码使用标准库及既有jsonschema，不引入GIS/Blender依赖。现有CI配置会发现新增单测并检查包清单，因此未改工作流；本批未查询、重跑或轮询远端CI。

## 3. 实际验证与可回读证据

本地证据位于忽略目录[test/outputs/f1-a-plan-registration-20261030](../../test/outputs/f1-a-plan-registration-20261030/)，不随仓库推送：

- baseline.json固定起点的98份已跟踪文件及36份安装文件hash；交付时再对比，安装版保持。
- unit-tests.log及unit-tests-result.json：现有Python3.11.15环境运行完整unittest，**51项通过**；被测register_plan.py的SHA256为`3b5dc433d3dc027d3f578b0ffcd10b67975c7bc18b49520c2956093da69da192`，运行期间代码未变。早期47/49/50项日志保留为增补过程证据，不替代最终结果。
- cases-source-final/result.json与cases-isolated-final/result.json：源码和最终隔离包**各8项实际CLI**通过。覆盖已知尺度、无尺度、暂估、冲突、便携回放、拒绝覆盖、坏hash拒绝及双C2任务共用新C1；拒绝项预期退出1，未产生可冒充成功的结果。两资产交接包已写入读回，未执行资产生产。
- package-final/manifest.json：46文件ZIP写入/CRC/安全路径/解包逐文件hash核对通过。最终ZIP SHA256为`cef70e62158753da0ad6059df705f25ac4ce2b9f576ae5b9c064522939144a25`；对应isolated-final/spacebuilder-agent。早期候选目录保留，非交付包。
- cases-source-final/known/包含新C1、冻结原图/输入、配准配置、诊断SVG和报告；回放所得C1字节一致。已核4×2m轮廓、0.9m门宽尺寸链与正逆映射；原图纸来源性质及unconfirmed保持，不是现场尺寸确认。
- delivery-checks.json记录最终源码/隔离包/被测代码一致性、输入/安装保持、产物hash、UTF-8/引用及Git范围只读检查；提交推送后的精确SHA另存final-git-state.json。

本轮显式读取源码运行指引并实际执行源码和隔离包CLI。宿主清单列有spacebuilder-agent安装技能，但旧安装版未升级；**不将宿主发现旧版等同于新版入口的自然语言自动发现或已安装调用验证**。

## 4. 分层验证

|层次|本轮结论与边界|
|---|---|
|文件|通过：声明文件实际读取/hash、原输入保持、来源冻结、输出回读、可回放、拒绝覆盖及46文件包一致性；不等于读懂原图内容|
|契约|通过：新配准说明与既有0.1正反例、版本/frame/来源/未知、保持ID与双资产消费；未实现完整共享依赖/编辑协议|
|几何|仅二维数值通过：控制点、方向/Y翻转、统一比例、正逆映射、退化/自交拒绝及尺寸链算术；三维几何未验|
|安装关系|未验证：贴地/墙、标高、支撑、开启、通行、现场安装均无本批模型证据|
|视觉|诊断SVG生成及XML/转义验证通过；原图标注准确性、模型审美、独立审稿及用户视觉未验|
|导出|Skill ZIP和配准文件包写入/回读通过；3D模型导出、纹理/实例往返未验|
|运行端|普通Python源码/隔离CLI通过；Blender新构建、工作台/网站/调度/服务、新版安装及自动发现未验|

## 5. 发现、修正与下一建议

本批收紧三类实际风险：标注必须冻结主图hash，未读来源不能建立可靠绝对尺度；混合图纸坐标拒绝合算；锚点ID可与构件ID同名，逐点追溯增加object_kind，避免身份歧义。均加入行为反例。资料缺口仍是上游实际识读/标注、可靠尺度与墙/板/洞口依据；单一标尺不能证明全图无畸变。当前受限profile是明确实现边界，不宣传任意图纸自动还原。

下一建议**F1-B：一个有界房间的可编辑空间基底**。沿同一C1，补足墙厚/高度、板厚/标高、洞口及完成面依据，绑定现有有限构建器，后台另存副本并验节点扰动/恢复、独立重开与尺寸/开口；先通用合成例，再按批准的真实副本范围接续。不能从SVG线宽或189的历史单位/板厚/净高假设补参数，本轮不启动。

按持续授权在本地检查、diff复核后提交/推送既定私有远端；仅源码/文档/测试纳入Git，实验数据/模型/候选ZIP不纳入。**CI记延后，非通过**，集中核验时须对应精确SHA及实际作业/原始annotations。回退可恢复本批源码/包白名单并使用旧包，保留输入和新证据；因原核心契约未变，不需C1迁移或覆盖安装版。

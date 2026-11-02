# F1-C：单墙height有界编辑验收

2026-11-02。起点`7282132feac346e79a62c582c4bd28264af59964`。用户要求[待补CI先完成](CI-recovery-20261102-review.md)，之后实施上一轮建议批次；12原SHA/24 jobs/原始annotations先全部核验通过，再开始本实现。**本地验收及功能提交CI已通过**：`ffe5c8d7dd2c53ef02769e27316fd848980b47ef`，[运行41398954326](https://github.com/LuoJiangYong/spacebuilder-agent/actions/runs/41398954326)，不由积压绿灯代替。

## 结果与范围

沿F1-B合成房间和F1-C有效上下文，单墙height绝对目标2.8→3.0m，显式选element_specific：新建单墙design/unconfirmed尺寸及变更说明来源、C1/config/原生副本和重绑C2上下文；其余三墙仍2.8m。没有改原共享wall-height、框架/构件/asset身份或原资产规格，没有将用户批准实现升级为实测/逐尺寸确认。

本批仅一个可执行切片。189/新家具、任意参数/拓扑/墙角重排、C3实例编辑、精细依赖失效、UI/调度、运行Skill重装、外部上传/发布均未实施。不操作当前Blender窗口；原始模型与报告保持，候选和实验都在忽略目录。

## 第一性原理与最小机制

1. 用户需要预览能接到可验证的实际调整，保留现场/人工信息，并能重试而不累加或覆盖旧成功件。
2. 已有事实是有限GN/Boolean基底、C1/config快照、scope及参数清单；高度共用一个Measure，单墙意图必须先拆清依据。
3. 复用原构建器局部更新及指纹冲突门禁，新增单墙绝对提案的源派生、输出包/操作摘要、独立attempt与实际回读；不建通用编辑服务或数据库。
4. 只改sb_height会留下旧C1事实；改共享wall-height会影响其他墙；直接重建全场会丢人工信息。当前选择新单墙Measure、新版本副本并保持其他记录。
5. 成功要有真实新网格/原生保存、原件保持、其他墙/板/洞口/材质与人工对象证据、重放无写入、旧源/人工冲突拒绝、真实失败恢复及两个C2消费。
6. 失败侧先审：旧cap/配置或hash、单墙变共享、误继承确认、C2封闭字段漂移、半成品被当成功、输出篡改后重放，以及把抽样开口当全屋安装。失败停在不完整attempt，无完整receipt不交成功入口。

## 公共字段与执行闭环

新增edit_wall_height.py、wall-height-edit.schema.json与按需参考。edit_version/receipt_version=1，与proposal/capability/context=1及C1/C2/C3=0.1分开。原封闭Schema、只读脚本、旧样例、面板/构建器与依赖未改；无UI/下游编辑消费者，未建空桥。

请求绑定实际base_model_sha256、proposal_digest、operation_id、新scene_revision、未占用Measure/Source ID、reason与element_specific。只允许已识别单墙height、未受保护且不超宿主的单项有效预览；新值为独立design/unconfirmed，不继承旧measured/user_confirmed。来源字节复制到新根，source_id/sha保留，local_ref相对重定位；构件几何/ID不变。

C2只重绑plan_ref.scene_revision及task_revision，asset_id/design_revision、目标/保护尺寸与未知原样保留。C2的plan_ref没有project_id，仍保持原0.1字段；空间scope任务引用同步，再真实回读新context/capabilities，由原交接器消费两个C2。此处是上下文接续，不是重新生成家具或补齐其参考生产包。

同输出包同操作/输入语义摘要先核全部文件hash及新原生依据，再返回既有receipt，不新建attempt或再保存。不同输入拒绝。失败/中断无receipt时须显式recover，从未改的原基底重算到新attempt，保留失败文件；已存在但损坏的完成产物不允许recover绕过。当前单写者、同输出包内幂等，没有并发协议、跨目录全局登记或自动崩溃恢复承诺。

实际后台回读检查当前结构控制/求值包围盒、记录的未选对象/材质/自定义数据，洞口5内点及可用实墙边界抽样。全部验证和输入保持后才写完成receipt；既有scene状态仍draft_not_installation_verified。UI、完整外部依赖/任意材质审计、门扇/通行及现场安装另验。

## 定向参考

核查[Python 3.11 tempfile](https://docs.python.org/3.11/library/tempfile.html)和[exclusive open](https://docs.python.org/3.11/library/functions.html#open)，采用独立attempt和不覆盖新文件；保存方式复用本仓库已有构建器。Blender5.1官方文档本次获取失败，参考[官方5.2保存接口](https://docs.blender.org/api/5.2/bpy.ops.wm.html)只作机制定位，兼容结论仅来自实际5.1.1测试，不由其他版本网页推定。未复制外部代码、安装新库或更改用户环境。

## 本地验证与交付

证据在`test/outputs/f1-c-bounded-edit-20261102/`，CI积压另在`test/outputs/ci-recovery-20261102/`，均不进远端。

- `baseline.json`记录干净起点134跟踪文件/36安装文件及已通过的CI门禁摘要；`unit-tests-initial.log`与`unit-tests.json`为106项通过（新增17）及被测文件hash。
- 源码`source-accepted`和66文件包解压后的`isolated-accepted`各19条真实命令通过；包括个性化基底、新模型保存/独立重开、两个C2消费新上下文、重放无写入、同操作异内容/旧base/保护项/外来目录拒绝、真实构建启动故障、显式恢复、损坏产物拒绝和真实人工参数改动冲突。
- 两环境独立重开均实测南墙height=3.0m、墙顶约3.3m，其余墙height=2.8m，板顶=.3m、板厚=.15m、门宽=.9m；原人工roughness约.27和“人工保留物”位置/说明、节点均保持。新source/Measure为design/unconfirmed，原wall-height=2.8保留，两个C2资产规格/未知不变。
- 实际求值射线5个洞内点清空、3个实墙边界样点通过；未当作完整通行/现场验收。源码与包各注入一次真实builder启动失败，均无完成receipt；未加recover拒绝，加recover新建attempt成功，失败文件逐一hash保持。首次开发真实失败也留在first-edit的先前attempt，没有覆盖。
- `package-accepted/manifest.json`为66文件ZIP，CRC/字节与当前源码和解压目录一致，hash `e0de9edd1cd2f883579c34c6c67e21560c930d3c7ddd2b8535a38bab7b76c2af`；不含实验/模型/开发测试或治理。仍0.1.0-rc1，使用源码SHA/包hash区分修订，未重装36文件旧Skill。
- `delivery-audit.json`通过：21个必要变更文件，其他122个原跟踪文件保持（包括旧核心Schema/脚本、CI配置和旧夹具），原F1-B模型hash仍`b0a28f48a6d1efdb6af4b4b8755365cb0de18e5aca6c865156c4aa311a119153`，报告仍`d9049bf2b2be254b432f395d3c0ea5ce1588f83212c9e84f254369fdba9c89a2`，安装36文件保持，UTF-8/LF与链接/Schema/包检查通过。
- `feature-ci.json`已核功能SHA `ffe5c8d7dd2c53ef02769e27316fd848980b47ef` 的run 41398954326/attempt 1：Ubuntu job/check `125126336773`、Windows `125126337071`均成功，分别从实际日志读到106 tests/OK及66文件打包，原始annotations均为空。远端包hash按平台分别记录，不承诺跨OS ZIP字节相同。既有workflow已实际纳入新单测与白名单，不改workflow硬编码数量。
- 本文收口提交CI及最终refs另记`closure-ci.json`/`final-git-state.json`，同样须核精确SHA；不以功能提交绿灯挪用为新的提交成功。后续获批批次继续同一门禁，本批停在单墙height。

本轮单Agent自审；“独立重开”指新Blender进程，不是第二位审稿者或用户视觉确认。没有把旧安装文件存在当新版调用验证；本轮实际用源码入口/按需参考及源码/隔离CLI。

## 问题与修复

|分类|本批发现/处理|边界|
|---|---|---|
|资料缺口|合成设计值保持未确认，未知C2高度不补；新值单独design来源|不推广189/现场尺寸|
|资产限制|限有效GN墙height及现有洞口；其他参数/拓扑未接通|不声称通用编辑器完成|
|执行问题|首轮后台脚本目录未加入模块路径，补显式定位后恢复|失败attempt保持，不当成功|
|执行/契约问题|C1完整plan_ref误写入封闭C2；改为仅更新原scene_revision并把C2校验提前|同一操作恢复成功，未改核心Schema绕过|
|验证问题|首轮单测误以为两个C2高度均未知；按实际A未知/B为.45m校正并验证原样保留|不为测试删除已知值|
|Skill缺口|此前只有预览，现增加有限写入及真实重放/冲突/恢复/回载|其他参数、C3与精细失效仍未实现|

## 七层边界与停止点

|层次|结果范围|
|---|---|
|文件|原件/来源/输出及操作记录实际hash回读通过，66文件包/36安装文件保持核验；成功入口只取完成receipt，失败文件保留|
|契约|106单测、源码/隔离各19命令通过；核心0.1兼容、提案/基准/保护与请求闭合；无通用C3编辑协议|
|几何|实际保存新墙/洞口并独立重开，结构参数/求值包围盒与保护项匹配；无任意拓扑/全面几何求解|
|安装|洞口内点/边界抽样通过；板顶/板厚数值保持；墙角/板边/贴墙/开启/通行及现场未验|
|视觉|未新渲染或用户审美采用；人工材质输入保持不等于视觉验收|
|导出|原生/JSON/Markdown/Skill包回读分属文件和原生验证；GLB等交换导出未验|
|运行端|Windows/Python3.11/后台Blender5.1.1与独立包本地执行；功能SHA两平台普通Python/包CI已过、annotations空；安装发现/工作台/网站未验|

完成后停在单墙height切片；F1-C的完整参数能力、依赖失效、C3实例编辑及F2工作台均不因此获批或通过。后续若扩大编辑参数，先明确源变化/宿主联动和验收，不按本批结果外推。

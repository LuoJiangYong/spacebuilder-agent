# F1-B 有界可编辑空间基底验收

日期：2026-10-30。状态：**源码功能、实际后台Blender及隔离包本地验证完成；远端CI按用户明确要求继续延期**。起点`2d58010138036214112518c4d28c456468016bf9`，最终提交由Git定位，不把起点当交付SHA。

## 1. 本批用户结果与边界

用户批准沿同一C1构建一个有界房间的墙/板/洞口，验证节点调节、保存重开和尺寸关系。实际贯通[F1-A](F1-A-review.md)的原平面资料/配准C1→有来源的设计补充→同身份新C1→显式绑定→后台可编辑.blend→独立求值/扰动/恢复/重开→预览复核。本例是4×2m合成房间，包含四墙、楼板、门洞和窗洞共7个构件，顶棚候选列unbuilt；没有以它确认189的历史尺寸或现场关系。

先完成通用合成链，不修改189原件/成果、当前Blender窗口、CityBuilder或运行Skill安装版；不生图、调用外部3D服务、派子代理、开发UI/网站或进入F1-C。本批停止在空间基底交付。两个独立进程只证明保存/数值可复核，非独立Agent审稿或用户视觉采用。

## 2. 最小机制与兼容取舍

已有构建器具备GN、Boolean、着色器与统一面板，本批复用它们。主要缺口是空间框架/输入依据未完整冻结、只看进程退出/包围盒不足以证明交付有效；从零建设解析器/房间约束系统超出本批。选择补追溯、失败检查和一条真实几何链，保持原C1/C2/C3与build-config 0.1。

|位置|实际改变|
|---|---|
|[build_space.py](../../skills/spacebuilder-agent/scripts/build_space.py)|manifest/report执行版本1；冻结坐标框架、空间ID和尺寸来源声明，校验绑定type；内嵌C1/配置规范化快照并保存重开核对，记录原输入/快照/模型hash与Blender版本；核原输入/基底未变、文件/证据齐全后才最后写报告；后台禁用blend自动脚本|
|同脚本局部更新|旧无版本化框架证据、frame改变明确拒绝，保留旧文件另建；不猜坐标、不静默迁移。现有同frame局部更新、人工冲突拒绝与显式driver_mesh替代路线已回归|
|[space-base-demo](../../skills/spacebuilder-agent/assets/examples/space-base-demo/plan.json)|7份运行样例文件：父C1/原输入/配置/图源冻结、明确设计规格、新C1/构建绑定；保留项目/场景/空间/既有构件与锚点ID，最终scene_revision=space-r3|
|[空间构建指引](../../skills/spacebuilder-agent/references/space-building.md)、contracts/workflow-map/runtime|接入F1-A后的实际基底、版本/旧基底拒绝、快照/来源根、人工编辑边界及净空/洞口/角部/标高验收；包清单46→53文件|
|tests|新增6项普通Python行为测试；新增可从任意工作目录使用显式Skill根的真实Blender链和独立几何探针，测试含反例，不按文案标题编断言|

图纸层高、楼板厚、墙高与完成面不混为一谈；本例新增2.80m墙高、0.20m墙厚、0.15m板厚、Z=0.30m板顶/墙底等均来自[合成设计规格](../../skills/spacebuilder-agent/assets/examples/space-base-demo/design-spec.md)，basis=design、confirmation=unconfirmed。旧未知/问题保留在registered-plan.json；原图尺寸仍为drawing/unconfirmed。源文档内容不由构建器独立识读，内嵌local_ref沿原C1资料包根解释，不能相对.blend猜路径。

定向核对[Blender 5.1 Object.ray_cast官方API](https://docs.blender.org/api/5.1/bpy.types.Object.html)：射线在对象坐标系检测求值几何，据此在探针中显式用逆变换转换世界射线；没有引入外部框架/新依赖或复制供应商代码。直接页面抓取曾返回402，实际采用官方搜索索引读取的条目，再以本机Blender5.1.1运行验证；不冒充已通读整份手册。

## 3. 实际证据

本地证据在忽略目录[test/outputs/f1-b-space-base-20261030](../../test/outputs/f1-b-space-base-20261030/)，不纳入Git/远端：

- baseline.json固定起点107份跟踪文件、36份安装文件；交付检查比对旧核心Schema/其余旧脚本/既有样例与安装版保持。本批仅改构建脚本，不改register_plan或公共0.1 Schema，不新增依赖/运行安装/CI配置。
- unit-tests-delivery.log及unit-tests-result-delivery.json：Python3.11.15完整**57项单测通过**，6项为新增；被测构建脚本SHA256=`64e610e9e672babe00cc117ffda5a3fe7fa9c8bdab3fd8eac80043881dcb65d2`，运行期间未变，最终包匹配。
- source-delivery/result.json及cases-isolated-delivery/result.json：**源码与53文件隔离包各10项实际命令**，含F1-A回放、构建、几何、22项参数扰动/恢复、独立重开、拒绝覆盖、旧基底复制/拒绝、换frame拒绝及PNG渲染；3项预期拒绝退出1，不算未修失败。隔离链从新工作目录运行，运行脚本/样例均来自解包目录，测试探针为开发侧独立检查器。
- source-delivery/room-base.blend及同名.report.json：实际7构件、版本化C1/配置快照、空间关联、GN/驱动器和5份可调材质。楼板顶Z=0.30m、底Z=0.15m、墙底Z=0.30m、顶Z=3.10m；射线确认室内净空4×2m、门窗贯通、门楣/门边/窗台与四个外角覆盖。具体数值误差见geometry.json，不将公差内相符等同现场施工验收。
- source-delivery/exercise.json及exercise.blend、reopen.json：22项sb参数分别改变求值几何，包括墙/板尺寸与位置/角度、门窗宽高/偏移/窗台；每次恢复并比较全部构件，另存后由第二进程重开。5项着色器输入连接/值、墙/板/门/窗面板字段注册及RNA解析通过，未做真实GUI点击。
- p2-a-regression.json：旧构建链实际复跑，门洞/门楣、节点高度、局部更新、用户对象/未选墙保持、人工几何冲突拒绝及英语显式替代路线通过。未改变其案例输入或用新测试替代旧回归。
- package-delivery/manifest.json：**53文件**最终ZIP SHA256=`fe93069e8761c1a41070f6ef50a77bebdd7c317873ed3e215ad11f752b2a9970`；isolated-delivery/为该包逐文件hash/CRC回读结果。delivery-checks.json固定最终源码/隔离包/被测代码一致性、引用、产物hash、安装保持和Git范围，推送后final-git-state.json记录精确SHA。

本轮显式读取安装版/源码Skill及按需参考，实际执行源码和隔离包。宿主可发现旧安装技能，不证明F1-B新版已安装或自然语言自动发现；运行安装版36文件保持，不把开发源更新当重装完成。

## 4. 失败、实证改进与保留限制

|分类|本轮发现与处理|
|---|---|
|资料缺口|189的单位/净高/板厚/完成面等未由本例核实；本例用明确合成设计补充完成有界验证，不能外推真实工程|
|资产/构建限制|仅规则直墙/矩形板/洞口；不自动布墙/封角、四墙/板重排、装门窗实体或编辑回写。GN局部偏移/旋转不等于sb宿主安装联动；改后必须重验|
|执行问题|首次样例plane误写origin，被Schema拒绝后改point；首轮预览因空场景无World失败，显式创建预览环境后重跑。均未绕过检查，记录见execution-issues.md及首轮preview.log|
|Skill流程/证据缺口|仅包围盒/室内净空漏掉了space-r2墙角外端缺口，预览发现后用明确端面对接修正为新space-r3；新增四角射线检查，实际拒绝保留的旧scene，见corner-negative-result.json/log。源码指引补入角部与视觉交叉核对，通用自动墙角求解仍未实现；同时落实冻结框架/输入及退出0不冒充成功的检查|

旧source-first/source-final是批内space-r2过程证据，**交付以source-delivery的space-r3及cases-isolated-delivery为准**。视觉复核由同一Agent看实际PNG，已确认原角部缺口在修正版预览消除，非独立评分/用户采用；没有制造分数或宣称自动审美通过。

## 5. 分层结论与下一批

|层次|结论|
|---|---|
|文件|通过：声明输入及基底保持、嵌入快照、模型/报告/包写入回读/hash；来源文档语义识读未验|
|契约|通过：原0.1正反例、新执行追溯/类型/版本/框架拒绝与父子C1身份/来源保持；完整共享编辑协议未实现|
|几何|本合成房间通过：求值墙板尺寸/标高/净空、门窗洞口/角部及22参数行为/恢复/独立重开；不外推任意户型|
|安装关系|本例有限墙底=板顶、洞口宿主跟随与贯通检查通过；真实贴墙/支撑、门扇开启、家具通行/现场均未验|
|视觉|实际PNG同Agent几何预览复核；独立审稿/评分、照片还原、审美及用户视觉未验|
|导出|Skill ZIP、JSON与原生.blend写入/重开通过；GLB/材质烘焙/跨运行端往返未验|
|运行端|本机Blender5.1.1与普通Python源码/隔离链通过；面板注册/RNA通过，真实GUI、新版Skill安装/自动发现、工作台/网站/服务均未验|

按用户持续授权完成本地检查/diff后提交推送，仅源码/文档/测试进入既定私有远端，模型/预览/证据包不上传。**远端CI继续延后，未查询、重跑或轮询，不写通过**；后续集中核精确SHA/jobs/annotations。回退可恢复本批构建器/指引/白名单使用旧包；原件未覆盖，新生成副本与证据保留，旧基底不自动迁移。

下一建议F1-C先做**多个资产共用的只读空间上下文**：同一C1版本、房间边界/安装面、坐标、尺寸来源与未知交给至少两个C2消费者，检验错误版本/坐标与局部范围；参数能力/有界编辑及影响项后续再按微批次实施。不自动启动共享编辑协议、UI、多Agent或新家具生产。

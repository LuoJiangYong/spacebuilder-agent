# F1-C 首批：只读共享空间上下文验收

2026-10-30批准，2026-10-31完成本地收尾。状态：**只读微批次本地验收完成；F1-C其余参数能力/编辑/影响项未实施；远端CI按用户要求继续延期**。起点`5e3f28f9dbe82b7fca9ef310f8674a23e7979876`；交付SHA由本批Git记录定位。

## 1. 用户结果、最小机制与停止点

两个C2消费者可取得同一C1版本下的房间、构件、安装锚点/平面、尺寸来源与未知，并由真实交接脚本消费；可选对已有F1-B基底做独立后台只读核对。C1仍是真源，新的上下文是可重建派生快照。未生成/摆放资产、修改原C1/模型、当前Blender窗口或安装Skill；没有调用外部3D服务/生图、派子代理或开发UI/网站。

瓶颈：原context_for只提取目标锚点/尺寸/来源，C2又无独立房间字段；直接把全屋JSON附给每个资产会混范围，私加C2字段破坏0.1。选择执行侧明确房间/任务范围＋只读抽取＋原交接器可选消费，不建第二套空间数据库或编辑协议。成功依据是同源切片实际进入两个C2段落、错误范围/版本/证据拒绝、未知不升级，而不是产生新模型。

完成后停在此只读微批次。F1-C的参数能力、有界变更/冲突和影响项、C3实例依赖、精细失效、完整几何邻接/净空均不因此通过或获批。

## 2. 实际修改与版本/消费者

|位置|结果|
|---|---|
|[build_spatial_context.py](../../skills/spacebuilder-agent/scripts/build_spatial_context.py)|校验C1/C2及明确选择，按space_refs/anchor owner/plane_refs抽房间、构件、锚点、尺寸/直接来源；保留相关/未定位问题，其他已定位问题计数；读源文件/hash，生成只读JSON并回读|
|[范围Schema](../../skills/spacebuilder-agent/assets/schemas/spatial-context-request.schema.json)|request_version=1，绑定完整plan_ref、每个task/asset/design/revision与space_refs、显式房间measure_refs及可选基底。输出context_version=1，不改变C1/C2/C3 0.1|
|同脚本原生读取|可选已有.blend/报告version1；核hash、框架和内嵌快照，在禁用blend自动脚本的独立后台读取C1/配置、manifest、稳定ID/空间及求值包围盒，与报告核对；只读一致性公差1e-5m，不是安装容差|
|[build_handoff.py](../../skills/spacebuilder-agent/scripts/build_handoff.py)|默认旧行为/输出保留；--context/--context-root/可选--blender完整重算核对后逐任务附同一context_digest下的空间切片；可选路线的外层scope/问题摘要也按任务范围，C2完整保留且状态不改|
|[双消费者夹具](../../skills/spacebuilder-agent/assets/examples/spatial-context-demo/request.json)|两个未执行生产的合成C2共用F1-B房间及floor-top平面；A高度未知，其他内联值有独立设计理由，均非189或用户确认|
|入口/四份既有参考＋[新指引](../../skills/spacebuilder-agent/references/spatial-context.md)、包清单|按需路由、资料根、C1-only/原生路线、摘要与语义边界同步；运行文件53→59，候选仍0.1.0-rc1，具体修订用Git/包hash定位，不重装或发布|

不推断未声明的房间归属，不以任务名/尺寸ID猜安装位置；neighbors仅是共同构件的明确关联，非几何接壤/通行可达。缺来源记录not_read，已声明hash不符拒绝；base_evidence=null允许C1-only，显式提供后缺文件/Blender/版本则拒绝，不默默退回。源文字只是资料，JSON摘要不是签名或用户采用；消费时从真源/资料根/原生文件重核。

本批定向检索[Blender官方Text API](https://docs.blender.org/api/5.2/bpy.types.Text.html)的as_string文本读取方式，采用读取后解析JSON，不执行内嵌文本；检索返回5.2条目，实际能力只由本机5.1.1实证支持。5.1直链不可取、IFC页面403，未将它们写成已研读/已采用机制，也未引入新依赖或复制外部代码。C1关系与当前源码是本批字段依据。

## 3. 本地真实验证

证据位于忽略目录[test/outputs/f1-c-spatial-context-20261030](../../test/outputs/f1-c-spatial-context-20261030/)，沿开始日期保留目录，10-31收尾不搬移旧证据：

- baseline.json记录起点118份跟踪文件及36份安装文件。首次接手Git干净；采集前先自建新Schema导致“必须干净”断言拒绝，已明确记录当时仅该自建未跟踪文件，全部跟踪文件仍与HEAD一致，不伪造干净采集。
- unit-tests-accepted.log及unit-tests-result-accepted.json：现有Python3.11.15完整**69项单测通过**，12项新增。包含旧交接黄金输出/旧契约/配准/构建检查回归；新两脚本/Schema/探针被测hash固定、运行期间未变，最终包对应相同代码。
- source-accepted/result.json和cases-isolated-accepted/result.json：**源码、最终隔离包各20项实际CLI**，从明确资料根消费2份C2；隔离链在新工作目录执行，运行脚本/Schema/夹具来自解包目录，开发侧探针/显式F1-B基底作为外部测试输入。未依赖189路径/坐标。
- 20项覆盖原生上下文/交接、C1-only上下文/交接、拒绝覆盖、旧任务/同版本改C1/错误frame/改模型字节/缺证据/越根/缺Blender/重摘要篡改/旧报告拒绝、报告包围盒与原生不符拒绝、报告假称另一C1拒绝、缺来源/部分相对未知保留、局部范围上下文/交接。12项预期拒绝退出1，无可冒充成功的输出。
- source-accepted/context-native.json与handoff-native.md：两个段落共享context_digest=`45a3393ec4f13ac43a759ea985b95431e0c0c6f92602f5feaf74bd28a2411644`，共享同一房间边界/框架及floor-top，C2全文、planned状态与未知高度保留。上下文含8个声明构件、7个匹配原生对象，ceiling保持unbuilt。
- 既有F1-B原模型SHA256=`b0a28f48a6d1efdb6af4b4b8755365cb0de18e5aca6c865156c4aa311a119153`，原报告=`d9049bf2b2be254b432f395d3c0ea5ce1588f83212c9e84f254369fdba9c89a2`；两链执行前后不变。只复制隔离输入/错误反例，不生产新建模资产或保存原模型。
- package-accepted/manifest.json：最终**59文件ZIP** SHA256=`5960261f84a93223e75d2b358c75dc529014904c483abf1c5d24cc256ea7918d`；isolated-accepted为该包安全路径/CRC/逐文件hash回读。早期package-delivery/package-final及16/18项链是过程证据，非最终交付包。
- delivery-checks.json记录最终源码/包/被测代码、输入/模型/安装保持、引用/范围；final-git-state.json在提交推送后记录精确SHA。模型、上下文/交接实例、候选ZIP和实验日志不进Git/远端。

宿主存在旧安装Skill，本批显式读取源码指引、执行源码/隔离CLI，未重装36文件安装版；不声称F1-C新版自然语言自动发现或已安装调用已验。

## 4. 实证问题与修正

|分类|发现、处理与保留边界|
|---|---|
|资料缺口|真实189尺度/安装关系未新核；原生基底不是必须输入，但显式引用后必须可读并匹配；直接来源缺失保留not_read，不造替代文件|
|资产/数据限制|原生证据仅支持既有构建版本1；C1-only保留相对/未知。房间附加measure_refs归属为显式声明、共同构件关系非完整几何邻接；没有参数/编辑/通行求解|
|执行问题|夹具初稿漏已存在Schema要求的设计reason、问题resolution，均被拒绝后补真实合成理由/处理建议；基线采集顺序及一次文档patch定位失败已据真实状态修正。未改公共Schema迁就错误，记录见execution-issues.md|
|实现缺陷|多房间反例发现可选交接的shared_space已缩小而旧外层scope/问题摘要仍带整份规划；scope-before-fix.log/json实际复现失败。已让该可选路线统一为任务范围，保留范围外问题计数及未定位问题；新增单测与实际局部CLI回归。默认旧输出黄金测试仍通过|

69项最终验证和20项双链在修正之后执行。对内容改写/重算摘要也重建比较；原生矛盾由真实后台读回反例验证，未只做JSON自证。

## 5. 分层结论、回退与下一建议

|层次|本轮结论|
|---|---|
|文件|通过：选中来源字节/已声明hash、输入保持、上下文/交接读回、原模型/报告保持和59文件包；缺文件/未解析source仍为未读，语义识读未验|
|契约|通过：C1/C2原0.1、新只读范围/版本/内容/根/双任务消费与错误拒绝；未做编辑/实例依赖协议|
|几何|仅通过既有原生C1/配置/ID/框架/求值包围盒与报告的一致性；未新建几何、未重验完整拓扑/房间质量|
|安装关系|传递安装面/目标锚点及未知通过；没有执行贴地/墙、Fit、支撑、开启或通行，安装验收未验|
|视觉|未验；本批未生图、渲染或独立评分/用户采用|
|导出|只读JSON/Markdown及Skill ZIP写入回读通过；新模型/GLB/材质往返未验|
|运行端|Python源码/隔离CLI和Blender5.1.1后台只读通过；真实GUI、工作台/网站/服务/调度、新版安装/自动发现未验|

按持续授权本地验证/diff后提交推送，**CI继续延期，未查询、重跑或轮询，不写通过**；后续按精确SHA补jobs/annotations。核心0.1 Schema、构建/配准及其他旧脚本/样例/依赖/agents元数据保持；可回退本批源码/参考/白名单使用旧包，原资料与模型不需还原，早期证据不删除。

下一建议仍在F1-C内：先对有证据的基底生成参数能力清单及只读受影响项/变更预览，明确单位、保护值、宿主洞口联动与不支持项，再以单构件绝对目标验证有界编辑、重复应用/冲突/恢复。须另定微批次授权，不自动进入参数编辑、UI、多Agent或家具生产。

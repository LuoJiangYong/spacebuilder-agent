# 本地只读任务、资料与空间工作台

## 跨批整屋回查

整屋原记录持续只读。用户要求调整已绑定的落地家具时，从相同记录另开[家具副本](instance-editing.md#整屋家具副本)。返回整屋可复查原位，进入「调整家具」再核新版本。

需要比较校准后的墙端和柜体净区时，按[整屋等宽开口试改](wall-linkage.md#整屋等宽开口试改)绑定独立方案。与家具调整、素材判断分别启动，不从对照窗默认采用任何候选。

先读用户指定的工程入口和候选路径。已有整屋记录时，在实际命中的 Skill 目录运行以下命令。目录为含 review.json 的文件夹，根为记录声明的共同工程根。不要把项目内容搬入安装包。

```text
python -B scripts/workbench.py check <目录> --project-root <根>
python -B scripts/workbench.py serve <目录> --project-root <根>
```

从第二条输出的回环地址进入。首页先显示封存结果，后台核对期间不声称当前来源已通过。文件失效可从“版本与来源”定位，恢复原字节再复核或由新版本重新派生。不能升级原检查、覆盖工程或自动提交生产。目录、房间标签、平面轮廓和三维拾取指向同一实例。查看原审稿图判断细节，浏览模型只作定位。刷新保留位置，换端口可通过“接续位置”携带同版本位置码。

### 工程建档和质量跟进

先确定工程标识和共同根目录。资料不全也可开始。每个档案用新目录，保留之前的档案与跟进。以下命令从 Skill 根运行，示例名应换成实际项目。第一个位置参数是档案目录，`--source`、`--plan`、`--registration`、`--review`、`--previous` 各自使用相对共同根的路径。可重复指定不同的 `--source`。只登记实际存在、允许在本地工作台显示路径的文件。

```text
python -B -X utf8 scripts/project_intake.py init project/first --root project --project home --source inputs/plan.png
python -B -X utf8 scripts/project_intake.py check project/first --root project
python -B -X utf8 scripts/project_intake.py init project/current --root project --project home --source inputs/plan.png --review whole --previous first
python -B -X utf8 scripts/project_intake.py check project/current --root project
python -B -X utf8 scripts/workbench.py serve project/whole --project-root project --quality-store project/current
```

只给图纸时保留未知尺度、缺少的原生工程和现场依据。文件摘要只证明登记时的字节。已有[平面 C1 和明确标注](plan-registration.md)时可在初档用 `--plan plan.json --registration registration.json`，项目标识匹配 C1 的 project_id。回读坐标系、尺度状态、尺寸链及未决项。缺标尺保留相对坐标，冲突先核对来源。不会识读任意 DWG 或新建三维模型。

已有整屋可直接用 `--review`，无需补造初档。整屋与平面草稿分别建档。前一档案只为追溯，本次重新指定资料，不能沿用旧尺度或把旧的复测结论转给另一版。详细记录在 intake.json。原始资料、整屋快照和原操作保持只读。检查须等待来源核对完毕。

从「工程质量」按问题类别、房间、进度或实例 ID 查找。资产按批次和定义计数，重复物件逐个定位，独立原生登记和只有历史资产号的测点另列。留缝、越面及未命中反映指定方向与测点，不判定现场不合格。点「查看测量」「平面定位」或「三维定位」回查。若有[接续索引](#工程版本与成果)，可一并加 `--resume project/project.json` 查看独立版本与成果。不要加模型编辑参数。

1. 需要资料时写明具体位置和待核依据，点击「请求补证」。可选取建档时指定的资料并「登记资料」。这两步只记录跟进。新增资料请另建关联档案。不要在说明中写入凭据。
2. 对有[部件复验](#修复复验)的条目，先看原位对照，区分原件补证和独立修正。点「关联复验」后用「复测凭据」核对该项封存的模型、视图和原评分门槛。复测不代替新的视觉审稿、原生测量或现场确认。无同版正式凭据的条目保留待核，不允许用说明代替通过。
3. 可「重新打开」继续跟进。跟进按档案、问题和前次记录顺序保存在 events。来源异常时暂停沿用整档结论，检查直接依据与「版本与来源」。恢复原字节后重新核对。遇并发冲突先重开看最新记录。关闭此入口，去掉 `--quality-store` 即返回原入口，不会删除历史、替换模型或采用方案。

### 本地示例与原生另存

已有本地入口时用随附启动方式，优先打开工作台。等来源核对完成，在示例合版和底版间切换，按实例定位。素材、修复、质量及校准保留底版依据。图集和漫游来自所选合版，独立方案只提供原记录摘要。异常时先检查来源，完整跟进和回退仍从原交接入口接续。

仅在明确要求生成副本时，从已核对且含合版、图影及对应接收目录的交接清单派生。需单场景、已有空间标记、依赖已内置、版本锁相符。使用全新目录。保留输出的清单 SHA-256 和该次使用的候选、运行环境，单独复制场景文件不能恢复工作台。

```text
python -B scripts/project_example.py build site/transfer.json --root site --output sample --blender "<锁定程序>"
python -B scripts/project_example.py check --root sample --pin <清单摘要>
python -B scripts/project_example.py serve --root sample --pin <清单摘要>
python -B scripts/project_example.py edit --root sample --pin <清单摘要> --blender "<锁定程序>"
python -B scripts/project_example.py record <工作编号> --root sample --pin <清单摘要> --blender "<锁定程序>"
```

编辑前预留足够空间，`edit` 将原生副本放入 `edits/工作编号` 并启动独立窗口。按[原生面板](blender-editability.md#独立示例面板)修改，保存到这个副本，关闭窗口再核对。仅需另存时用 `branch` 代替 `edit`，省略 Blender 参数。核对成功后用 `list` 或工作台看相对初始示例的差异。需继续时加 `--from-edit 工作编号` 从已核副本另存，回到初始示例则省略。每次新建工作编号，不覆写已有记录。

回读限已记录的变换、原生参数与材质值。改动网格、拆分数据或改接节点等可能无法核对，保留独立工程另查。差异记录不能替代完整视觉检查、安装验证、重新拍摄或用户采用。工作目录及派生资料只在本地使用，示例不能替代完整历史或充当可公开素材。

### 完整接续与目录迁移

从实际工程目录运行，`--root` 指明包含原资料、快照、版本和交付目录的共同根。只在准备交接时创建新清单。下列示例从 Skill 根运行，`site` 是示意的本机工程目录，换成当前项目路径。所有来源参数均为共同根内保留原层级的相对路径，使用正斜杠。清单路径按命令当前目录解释。

```text
python -B scripts/project_handoff.py freeze site/transfer.json --root site --dossier records/current --index work/project.json
python -B scripts/project_handoff.py check site/transfer.json --root site
python -B scripts/project_handoff.py serve site/transfer.json --root site
```

- 仅有部分资料时先按上节建档，只指定 `--dossier`，用 `check` 确认资料和缺口。已关联整屋时回读同版快照和跟进事件。指定 `--index` 后可在浏览器查看「交接核对」「工程质量」「工程版本」。首次核对原件、归档和成果可能需要几分钟。等待核对完成，修改资料后重开并重新核对。
- 如需核对当前合版，加 `--merge store/selected`。要求所选合版绑定上述质量档案和同源接续目录，保留手改来源与采用状态。查看器不需要 Blender，不执行旧工程记录中的程序。质量和合版在该入口只读，需编辑时先核对原生工作路径和项目授权。
- 交付整套图影时在合版参数后同时给 `--capture <拍摄任务完整摘要> --show delivery/show --tour delivery/tour`。拍摄任务对应所选合版、已审且独立复渲的全部正式机位和关联的跨空间漫游。按制作凭据复算图影组合和独立短片两个接收目录的文件，包括启动器与查看器。请使用制作时的匹配版本。只移交部分图片、其他查看器版次或历史影片时走各自交付核验，不填入整套图影。接收目录内勿放额外文件。
- 迁移时保留清单对应的历次档案、来源资料、整屋和任务快照、监测文件、比较与接续索引、各版本存储、跟进和复验凭据、拍摄与漫游任务的完整目录、所选交付包，以及整个 `.spacebuilder-history`（如有）。保留相对层级。交接清单只记录关系和摘要，不会复制资料。移位后将上例路径改成新位置。不要改写封存回执中的旧绝对路径。此入口仅在内存中按原共同根的相对位置重定位。直接编辑、复渲仍须使用匹配原生副本和制作环境。
- 核对失败按提示先查原件与最早档案，再查整屋、版本、合版和接收目录。修复副本后重核，不用新任务覆盖旧清单。核对结果限所列范围，现场条件、视觉取舍、采用和应补证据仍分别处理。交接清单留在制作端，不能把私人项目目录当作接收包公开。

### 工程版本与成果

有显式接续目录时，普通中文和点名请求均用同一份索引。只查状态用第一条，交互再用第二条。入口只读，不传编辑参数或 Blender。旧安装与不同项目的同名候选须区分。

```text
python -B -X utf8 scripts/workbench.py check <整屋目录> --project-root <共同根> --resume <索引文件> --summary
python -B -X utf8 scripts/workbench.py serve <整屋目录> --project-root <共同根> --resume <索引文件>
```

索引是项目侧 JSON。必填 `version` 数字 1、`review` 整屋 snapshot_sha256 和 `comparison` 对象。其余按下表顺序可在任一行后停止。每个对象都有相对共同根的 `ref`。JSON 摘要按 workbench.digest 对解析后的对象计算。仅从明确选定且核过的原记录登记，不按修改时间或同名目录填补。

| 键 | ref 指向 | 同一对象内的绑定字段 |
|---|---|---|
| comparison | 已有比较清单文件 | sha256 为清单 JSON 摘要 |
| feedback | 独立预览存储 | id 为原试摆实例，source 为 source.json 的 JSON 摘要，head 和 revision 为从起始试摆首次应用试色的事件 digest 与 result.revision |
| stills | 原生静帧任务目录 | run 为 render-run.json 的 run_sha256 |
| walkthrough | 原生漫游任务目录 | run 为 walkthrough-run.json 的 run_sha256 |

另可独立增加 `captures` 数组，逐项填写 `{"ref":"photos/room","run":"完整的 run_sha256"}`，只接受同一整屋的独立选版任务。它不要求存在旧图库。回查时同时看 captures 内各任务和机位状态。从工程版本导出[拍摄选择](still-rendering.md#从工程版本独立拍摄)只会下载一个 JSON，需另建拍摄任务。单看该任务可用 `serve` 的 `--still-run` 替代 `--resume`。

报告的 state 仅指底版。逐项核对 cases、stills.views 和 walkthrough。current 表示所指来源核对一致，history 只供回顾，blocked 需恢复文件，checking 尚未完成。历史或异常会非零退出。整屋中从“工程版本”或物件“相关版本与成果”进入。选两版核对位姿、材质与机位，比较内可复制接续位置码，换端口在同工程粘贴。底版定位始终回原登记。制作端从漫游回到对应成图，再进拍摄版本、试摆与底版。区分机位主体、测试改色、独立修复及补证。外形检查、现场安装与用户采用分别报告。

在物件分支点击“独立预览与反馈视角”可回到原试摆包或试色包。打开时另核包内成员和原生凭据，缺包不补建。目录或基础清单损坏时恢复原记录并重开。底版来源变化先用底栏全查。独立分支缺件时保留其他分支，恢复相同字节后重新核对。拍摄任务仍按封存根路径检查，不重写搬迁后的记录。接收包没有制作端入口。修改、撤销、选择采用或另行拍摄需按原独立流程和用户指示进行。

### 从已有批次建立新记录

只在用户要求准备整屋视图时执行。按[只读汇总输入](../assets/schemas/project-review.schema.json)提供有序的批次根、原快照目录及其内部摘要、任务、场景版本、房间对照、原生模型与重开记录。引用使用共同工程根内的相对路径，批次快照中的原始文件引用相对该批根。当前支持同一项目、同一米制 Z 向上坐标、前一模型摘要逐批相连的完整任务。原生记录需有 reopened、sha256、assets 的 normalization 和 instances 的 placement/bounds，末版需提供 verified_instance_ids 及 combined_instances。独立原生物件按其原生记录键和空间显式登记。

底图沿用原 C1 来源。草稿 geometry 含 project.id、coordinates.unit/up、floor_outline、walls（points 与 holes）、glazing_spans 和 assumptions.clear_height_m。controls 是两组横纵均分开的 [空间 x, 空间 y, 像素 u, 像素 v]，probes 为另取的检验点。当前仅支持轴对齐、等比、图像 Y 反向。无检验点或偏差大于 2 像素时仅允许分开看图。

预览按实际模型 SHA-256 索引，分别给出轻量文件和摘要。原生件额外给出 conversion 记录，含 native_sha256、局部坐标 glb 及 glb_sha256。已准备好可核对的预览时无需派生工具。确需派生时在独立本地工具目录使用 Node 与 meshoptimizer 0.25.0、@gltf-transform/core 4.2.1、sharp 0.34.5。仅接受内嵌静态索引三角网格，保持原始 GLB 坐标。每份轻量文件生成同名附加 .json 的回执。完成后再汇总到全新目录。

```text
node scripts/review_mesh.cjs <源.glb> <原摘要> <新.glb> <工具目录>
python -B scripts/workbench.py review <输入.json> --project-root <根> --output <新目录>
```

汇总检查场景、归一化、Fit、摆放和派生包围范围，超过 1 厘米拒绝。此容差只用于浏览范围。原始模型、贴图、安装、用户采用及编辑能力分别取证。新目录不挂生产、编辑或交付写入服务，原单任务入口仍按下文接续。

### 空间校准

已有校准快照时直接重开，等待来源核对完成。通过「空间校准」查看控制点、结构截面与支撑面。柜体、卡座按历史资产单列，平面图层可开关校准标记。支撑面列表可回到原登记实例。来源失效后仅回看历史，先恢复匹配版本或另建记录。

新测量限显式的同版米制 Z 向上工程、轴对齐 X 向门洞和柜体、沿 X/Y 负向靠近两直角窗框的卡座。用经核对的静态根及其子网格，排除外部约束、未纳入的驱动依赖和实例化几何。逐组临时求值会包含指定的隐藏结构件，不能代表当前视口显示。只在受控后台进程打开与整屋末批摘要一致的副本，用 Blender 自带 NumPy。入口如下。

```text
blender --background --factory-startup --disable-autoexec --disable-depsgraph-on-file-load <副本.blend> --python-exit-code 20 --python scripts/probe_installation.py -- <配置.json> <新测量.json>
python -B scripts/workbench.py calibrate <原整屋目录> --project-root <共同根> --config <配置.json> --measured <新测量.json> --output <新整屋目录>
```

配置和测量都放在共同根内。配置由项目侧根据可核对的原件和实际命名显式整理，禁止按相似名字猜测安装关系。输入字段如下。

- `calibration_version` 为 1，`review_sha256` 为原快照摘要，`model_sha256` 为末版原生文件摘要。用 `sources` 把图纸、转换与选段依据的根内相对路径映射到 SHA-256。`segments` 指向其中的线段数组，每项有 layer 和世界坐标 points。记录二维 origin、units_per_m、floor_to_floor。当前支持同一图层组的 WALL、WINDOW 和 DOOR 线，结构草稿须有 cad_origin 与 snap_tolerance_m。分段尺寸和轮廓仅在该坐标假设下成立。
- `structure` 列出实际结构和简化支撑物名称。floor、finish、ceiling 分别引用楼板、饰面和顶板。wall_profiles 按原生名称映射墙草稿从零起的索引。glass 按草稿顺序列玻璃构件。比较平面轮廓点、墙顶三角形面积、标高、玻璃跨度；不自动修复内环或补底面。
- `mounts` 覆盖全部登记实例 ID 以及独立的两个历史资产 ID。每项有 root、host、mode、axis（0/1/2）与 sign（向目标为 ±1）。台面开孔用 patches，逐点列出 [支撑件名,x,y]，首件与 host 一致。各站测搭接下表面对台面。其余取外侧 0.5 mm 带内的极点对支撑三角形，水平吊装只认目标底标高的实际命中。正值为留缝，负值为越面，数值重合阈值 0.01 mm。逐点结果保留在测量文件。局部接触仍需检查底脚、设计余量、碰撞和承载。
- `opening` 给出 asset、门线 line 和两条侧墙 jambs 的线段索引，左右原生墙名 walls，柜内 X 探测值 seed，多个水平剖切 levels 和洞内 X 测站 stations。只计算采样截面的共同开口、过梁、与墙端的相对位置及保持原尺寸的对中预演。柜体、墙与饰面顶均按当前模型，现场门洞高度和启闭净空须另核。
- `corner` 给出 asset 和两项 sides。每项列出 axis、host、采样标高 z 和递增 stations，分别量两翼实面与对应框面，任一侧缺交点停止。设计公差、真实结构和用户采用独立确认。

本页快照仍是只读登记。需要真实实例调整时，按[有限编辑](instance-editing.md)用匹配任务/项目根的`--edit-store`及显式`--blender`启动；页面进入绑定任务的实例页，实际新源/变更/C3从完成版本回读。未给该入口时不打开Blender或开放写源，也不把原二维快照冒充新几何。

已有模型预览或 Atlas 本地成果时，选配[质量与交付入口](preview-delivery.md)。交付包、审稿和采用记录按本任务来源回读。

已有[双资产执行记录](production-execution.md)时，用匹配项目和快照的 `--production-run` 启动“执行与回收”只读入口。页面核对原执行、候选、独立评分、修复和集成证据。

需调整有结构依据的直墙时，按[直墙联动](wall-linkage.md)初始化编辑存储，用 `--wall-store` 和显式 `--blender` 打开绑定任务的墙体页。源快照仍可查看，墙体页从完成版本回读实际模型、净尺寸和资产复核项。

适用：打开/接续一个已有任务，查看资料、统一空间和C3实例登记。入口为包内[workbench.py](../scripts/workbench.py)，普通Python复用现有依赖，不需Blender、Node、数据库或外部账号。安装版是否包含该入口另核实际文件；不能由源码打包通过推定已安装。

### 项目素材库

有素材库快照时沿用上面的 check 和 serve。要保存复核判断，在 serve 后加 `--library-store <独立记录目录>`，重开时指定同一目录。未指定时只浏览。按原项目和版本先查「复用准备」，再查「可改候选」和「外部候选」。从空间选件可对照同类，同子类优先，再按状态及外包尺寸差排列。房间、风格和目录分类只是检索标签。「缺口清单」统计登记件的待修复、待复核和缺依据项，不判断房间是否配齐。

复用准备要求本项目用途覆盖文件摘要、检查与文件相符、纹理可用且内嵌、原外形通过、各实例有局部接触。原生编辑性证据只支持筛选可改候选。来源外包为 Blender 单位，试摆外包为场景轴向毫米值，二者均不能确认实物尺寸。局部接触不证明安装或净空。缩略图用于辨识，外形及安装另看原图与测点。外部链接只供按需查证，目录标注、售价及格式不证明已取得使用权或已具备可导入文件。

同版判断按序新增，支持暂缓、撤回和重开。核对期间或来源异常时仅回看，须恢复原字节或另建快照。记录损坏时保留原目录，先只读排查。复用记录可查看原批次的交接字段。先核当前判断、批次摘要 snapshot、workbench_task_id 和 C2 task，再以该批次根在「复用已有模型」核对 reuse_file 与 reuse_sha256。交接文本仅供核对，未连接自动应用。不得把已撤回或来源变更的旧文本作为有效判断。沿用原 C2/C3 时不为复用重复冻结。

需要建立素材库时使用已校准的整屋快照。在共同根内另建配置文件，实施命令如下。

```text
python -B scripts/workbench.py inventory <校准目录> --project-root <根> --config <配置.json> --output <新目录>
```

- library_version 为整数 1，project 和 review 绑定项目 ID 和校准快照 SHA-256。sources 将新增文件相对路径映射到小写 SHA-256，保留原来源。scope 引用含 project、purpose 取 project_review、basis 和 files 的依据文件，files 将已许可用于本项目复核的资产键映射到实际摘要。缺对应摘要时阻止复用。
- rooms 补登房间 ID 与名称。tags 按唯一资产键提供 category、kind、style，原生单件按实例 ID。previews 同键提供 source 模型摘要、file 缩略图路径和 sha 图片摘要，使用本地 PNG/JPEG，最多 2 MiB。native 按单件键给出检查报告路径。
- archives 按不同于活动件的唯一键登记历史 file、sha、room、provider、inspection 以及 register 登记路径或 plan、c2、c3 三份路径。使用同版本的 inspect_asset 报告。当前一次盘点按唯一资产键绑定一个版本和房间，多实例合并。换版另建记录。
- external 数组逐项给出 catalog_id、label、category、kind、style、provider、format、upstream、date、version、price、terms 和 HTTPS 的 url、terms_url。尚未取得的版本、价格和授权明确写待核。无需外部线索时使用空数组。

### 修复复验

从带复验记录的整屋快照点「修复复验」或在对应实例进入。先看原件和候选的同机位图，点图放大，切换角度核对。只补证的物件对照原件整体与局部。「原位对比」打开实际 GLB 对照，保留相机切换两版，可单件查看。未改件只有原位查看。切回平面、退出对照或重开后恢复轻量预览。保留原素材判断和采用状态。若来源异常先恢复原字节或另建快照。

已备齐本地副本和[部件复核](review-and-scoring.md#部件复核)证据时，可从同一素材库建立派生页。用共同根下的新目录，按上文 check 和 serve 重开。

```powershell
python -B scripts/workbench.py recheck <素材库目录> --project-root <共同根> --config <复验目录/config.json> --output <新目录>
```

- 当前支持一个同批落地实例的局部修复，可同批带只补证和保护件。仅限项目有权复核的静态单网格。配置 version 为整数 1，operation 对应核对表 id。files 用复验目录内的相对路径映射实际 SHA-256。指定 plan、base、scene、before、saved 和 reopened 六个路径，分别为部件表、原生同版副本、新原生、改前、保存及独立重开报告。
- 核对表保留 baseline 素材快照摘要、batch 原批次摘要、base_scene_sha256、mode 为 self、adoption 为 pending、criteria.scores 评分权重和门槛。assets 逐实例沿用原任务、来源、参考、检查、版本、归一化、适配、摆放、外包和支撑。parts 按 id、label、material、action 区分保护 protect、只看 inspect、表面 verify_surface 和材质 verify_finish。
- 原生报告含 objects、protected_meshes、protected 摘要与 assets 逐件根、外包、三角面数、楼板采样。重开报告沿用保存结果，追加 reopened、operation、build、base、scene 和 glb 绑定。results 按非整件保护的实例 ID 登记 mode 为 repair 或 evidence、parent、sha、version、original、modified、findings、scores、reason、limit、views 和 labels。修复另附 model、comparison、patch 和 tests，核对父件、面数与接缝检查。图证按 asset、source、engine、samples 和 views 数组绑定，逐张提供 view、pose、aim、scale、file 和 sha。具体字段约束见 [part_review.py](../scripts/part_review.py)。
- 只将明确指定的对照 GLB 副本和 PNG 加入本地浏览清单，单份上限 32 MiB，原生工程不开放下载。入口用于校验已有回执和比较，无法从报告推断现场状态或自动修复网格。

## 项目记录与来源

需选择批次参考/3D生产方式、继承例外并保存中文准备交接时，读[项目路线草稿](batch-routes.md)。只有显式--route-store模式开放项目侧草稿写入；本页不带参数的F2-A入口继续只读，不写C1/C2/C3或模型。

按[工程输入说明](../assets/schemas/workbench-project.schema.json)准备项目侧JSON，可从[合成任务记录](../assets/examples/workbench-demo/project.json)改起。`workbench_version=1`只描述输入路由；C1/C2/C3仍为0.1，不把工作台状态、路线或编辑字段塞进原契约。

- `workbench_task_id`是工作台接续任务ID，独立于C2生产任务ID；`label`为中文显示，`default_task`引用已有接续任务。
- 每任务显式提供`plan`、`space_ids`和`assets`。`space_ids=[]`表示不显示房间/实例，不猜全屋；每资产引用`task`及可选`assembly`。房间从C1读取，实例从C3稳定ID和版本读取，不按显示名或asset_id替代instance_id。
- 工程记录、C1、C2、C3及可选`base.model`/`base.report`路径相对显式`--project-root`。C1来源与C3文件路径相对该任务的可选`package_root`（仍在项目根内），缺省为项目根；它只定位原包，不增加另一套事实。
- 文件引用禁止绝对路径、上级穿越或逃出项目根的链接。`resource:`原样标未解析，不请求网络或猜文件。缺资料可继续已有独立记录；C1损坏阻止该任务空间加载，C2/C3版本错误保留原因并停止该项实例显示，其他任务保持。
- 可选基底只关联原构建报告/C1版本与文件hash。工作台不打开Blender，也不将报告声称的旧几何/安装/视觉结果当成本轮复验。需要新几何证据时另走实际检查器。

## 构建、打开与接续

从Skill实际根目录运行示例，输入来自包内合成例，不是189或真实工程：

```text
python -B scripts/workbench.py build assets/examples/workbench-demo/project.json --project-root assets/examples --output <新的项目输出目录>
python -B scripts/workbench.py serve <该输出目录> --project-root assets/examples
```

`build`写新目录中的`index.html`和带完整性hash的`snapshot.json`，不覆盖原输出、输入或模型。生成成功后读取输出；CLI返回目录、任务数和快照hash。使用`serve`打印的回环本地地址打开，Ctrl+C停止。地址每次启动改变；重新启动时仍从同一磁盘快照恢复任务/资料/版本，不新建生产任务。

无本地服务时可直接打开`index.html`查看冻结快照，页面明确未核当前源。可另做只读核对：

```text
python -B scripts/workbench.py check <该输出目录> --project-root <实际项目根>
```

输入字节与快照一致返回0，有变化、缺失、晚到文件或不可读返回1；缺失但自构建起未变化的资料仍显示“缺少文件”，不是文件验收通过。`check`不写文件，不采用新源。服务启动、任务切换、窗口回到前台及“核对源文件”会比对原输入hash；页面只反映最近一次核对，非文件系统实时监视。变化只提示受影响任务；保留旧快照和成功源，重新审计后另目录构建，不静默刷新成新版本或跨版本沿用检查。

## 页面与能力

页面支持任务切换、资料列表/小型本地栅格图预览、房间边界与实例原点二维示意、列表/示意图/检查器联动、原尺寸依据/确认、C2有效记录、原C3检查及用户采用状态。只显示显式范围。二维投影沿C1上轴外的两轴；实例原点按C3的fit→placement链求得，已经登记的normalization不再次应用。点与边界不是模型轮廓、实际安装或3D渲染。

资料仅核文件字节/hash，未自动识图或量测。PNG/JPEG/WebP满足文件头和2MiB限制时内嵌预览；SVG、DWG、JSON、大文件及未提供文件显示元数据与原因，不执行文件内容、外部链接或复制模型。原来源/未知/设计/暂估和未验状态保留。页面中的passed只标“原记录通过；本页未复验”，用户pending不改成采用。

磁盘任务记录与快照负责接续事实；URL片段保留具体选择，浏览器缓存只记界面选择/主题/透明度，清缓存仍能重开全部任务事实。无编辑草稿、路线选择写入或假进度。坏快照拒绝服务，坏源输入局部显错；服务不可用时保留旧快照并标未核。

界面沿用中文层级、稳定ID、浅/深色和有限磨砂，提供降低透明度与系统降级；控件可键盘选择。完整流程能力清单如实标只读/待接入。下游选项/中文制作简报继续读[下游交接](workbench-downstream.md)及其模板；本页面不制作网站、静帧、动画或模型包，也不把打开工作台解释为外部授权。

本地服务只绑定127.0.0.1，随机会话地址，仅提供页面与受限源hash核对；不开放任意路径、命令、写源API、凭据或文件目录。无生产调度、3D视窗、拖拽/吸附、参数应用、方案编辑、自动识读和历史差异引擎；这些需各自的实际消费者与验收，不因本页存在即算完成。

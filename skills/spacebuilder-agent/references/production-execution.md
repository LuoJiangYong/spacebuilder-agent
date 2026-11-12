# 双资产后台生产与回读

本地执行切片接收有效的[生产准备](production-preparation.md)冻结包和同源原生基底。适用范围为一个矩形房间内的两个 `direct_blender` 任务：一件在显式地面支撑，另一件在首件台面。每件有明确设计尺寸、独立原生根、以米为单位的 Height 几何节点输入及单独文件。形体由明确选用的本地生产脚本完成。

## 执行与审稿

用 [production_run.py](../scripts/production_run.py) 建独立输出目录。标准包含资产任务、XY 放置点与支撑关系、冻结视觉意图、集成机位、尺寸容差、评分权重/下限和总分、轮次/时间/复评预留。合成试验使用三个评分维度 `intent`、`proportions`、`legibility`，见[标准、评分与有界修复](review-and-scoring.md)。空间、任务包、源模型、实际执行者和标准随运行记录冻结。

```text
python -B scripts/production_run.py init --snapshot <工作台输出目录> --project-root <项目根> --route-store <路线和准备记录> --task <工作台任务ID> --package-id <冻结包操作ID> --standard <标准JSON> --operator <实际执行者ID> --output <新执行目录>
python -B scripts/production_run.py produce <执行目录> --task <C2任务ID> --operation-id <操作ID> --script <明确的本地生产脚本> --blender <Blender可执行文件>
python -B scripts/production_run.py show <执行目录>
```

生产脚本收到两个参数，即 `candidate-input.json` 和待保存的 `asset.blend` 路径，同目录有 `task.json`、`spatial-context.json`、`standard.json`，返修时有 `repair-context.json`。每次实际运行记后台 PID、开始/结束、退出和日志。后台检查实际读取、米制及原点、保护尺寸、Height 输入 +10 mm 扰动和恢复、GLB 导出和回读，按固定正背机位输出 PNG。回收登记保留实测范围和限制。

由真实独立上下文读取同一标准、当前候选及原生/交换/图证，提交单独报告。报告字段为 `review_version`（`"1"`）、`operation_id`、`outcome_sha256`（取候选内部封存摘要）、`standard_sha256`、`reviewer`、`scope`（`full` 或 `issues`）、`scores`、`issues`、`notes`。完整评分按维度给 `value`、固定图文件名 `evidence` 和 `observation`，缺值用 null。问题用稳定 `issue_id`、`state`、`blocking`、`observation`、`evidence` 和 `close_when`。专项复测的 `scores` 留空对象。返修引用原候选及审稿，关闭沿用原条件并复核固定机位。执行者和审稿者名称用于归属，实际独立性由宿主交接记录证明。

```text
python -B scripts/production_run.py review <执行目录> --report <独立审稿JSON>
python -B scripts/production_run.py integrate <执行目录> --operation-id <集成操作ID> --blender <Blender可执行文件>
python -B scripts/production_run.py recover <执行目录> --operation-id <原操作ID>
```

两件当前候选各自通过技术硬项和完整独立评审后，由唯一集成人合入新副本，分别检查地面和台面真实接触、房间边界、外包络、原空间对象、独立重开和 GLB。集成结果附场景固定机位图、C3、`instance-project.json`，再独立审一次空间效果。用户采用另行记录。

集成图有独立审稿记录的画幅阻断时，可用 `reframe <执行目录> --operation-id <补拍操作ID> --issue <原问题ID> --lens-mm <较宽镜头> --blender <Blender可执行文件>`。补拍沿用原模型、相机位置/目标及灯光设置，封存新图并再次完整审稿，原集成和失败图证留在历史。

同一操作 ID 重放时只恢复原回执。中断若已有完整封存产物，补回原完成事件。缺完整回执时显示原操作待核，查看 PID/退出记录与目录；保留已完成件及失败证据。预算与首次冻结时间绑定，生产停止边界预留复评时间。

原窗口到期后，如果用户明确接续待复评的集成，可用 `continue-evidence <执行目录> --seconds <接续时长> --instruction <实际用户指令记录>` 登记一次补拍复评窗口。原额度、生产状态和集成回执保留。工作台分别显示两段额度，刷新和重开沿用原登记。

## 在工作台查看

```text
python -B scripts/workbench.py serve <工作台输出目录> --project-root <项目根> --production-run <执行目录>
```

选择绑定任务并打开“执行与回收”。磁盘记录显示候选版本、责任、实际时间和余量、原操作待核/失败、固定图、问题/评分、采用版本与集成复评。刷新、重开服务后使用同一快照和记录。源漂移时提示历史证据，封存文件内容变化时报告核对失败。此入口只读。协作范围以本次任务的实际授权为准，第三方 3D 生成服务按实际已接通能力另走相应路线。

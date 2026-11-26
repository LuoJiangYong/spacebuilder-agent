# Hi3D MCP 单图生成与回收

本切片从已冻结的 C2 执行一件独立资产。工作台先选「调用第三方3D服务」，在生产准备选择 Hi3D MCP，采用一张已读参考并冻结。C2 的 `auto_service` 和 `service.provider/transport` 记录选择。当前适配生成私有 GLB，支持 v3.0 高质、模型与贴图及 PBR。参考图由当前任务实际提供。

## 冻结并取得当前报价

使用有 Hi3D MCP 连接的宿主。先查询 `get_capabilities`，核对当前支持图生 3D、版本、私有许可和 GLB。运行 [hi3d_job.py](../scripts/hi3d_job.py) 绑定实际工程任务、生产准备包、其中一项 C2 及图片摘要。

```text
python -B scripts/hi3d_job.py init --snapshot <工作台输出目录> --project-root <项目根> --route-store <准备记录> --task <工作台任务ID> --package-id <冻结包ID> --asset-task <C2任务ID> --output <新执行目录> --prompt <补充描述>
python -B scripts/hi3d_job.py show <执行目录>
```

下列动作由宿主执行。带 `request` 的命令返回实际 MCP 工具名和参数，将参数交该工具。处理命令从标准输入读取该次工具的结构化回执，若工具报错，保留状态和错误依据。

1. `upload-request` 只读已采用且哈希一致的图片，返回给 Hi3D `upload_input`。只上传当前已获授权的冻结参考。
2. `quote-request` 读取实际上传回执，交 `quote_generation` 获取整组输入的报价。有效的同一上传令牌供续价沿用。令牌不可写进执行历史或项目包。
3. `quote` 登记实际积分、有效期、参数和可提交状态。向用户出示图、服务、许可/参数、当前报价与一次提交范围。收费工具要求用户确认当前预估。原报价到期且尚未提交时，保留原报价并按实际授权核等额续价或取得新确认。

高质的报价回执可写为 `standard`，也可用 `quality` 显示并显式回传 `backend_model_type=standard`。执行记录保留实际回执中的模式名称；积分和其余生成参数仍逐项核对。

## 提交一次，按原任务恢复

```text
python -B scripts/hi3d_job.py claim <执行目录> --quote-id <当前报价ID> --points <用户确认的积分> --confirmation <实际用户确认>
```

执行声明先写入本地。只有返回 `submit_allowed=true` 时，由宿主调用返回的 `create_generation`，用 `submit` 封存实际返回的任务 ID。返回 `submit_allowed=false` 时读取原记录。提交超时或响应未知时查原报价的任务回执。只有真实关联到该次提交的回执能补录原 ID，最近任务列表用于核对线索。

用 `query-request` 取得原任务的 `get_task` 参数，使用 `observe` 记录实际状态、进度和已返回的积分。按服务的 `next_poll_after` 建议轮询。已有任务可在宿主重开后继续查询。失败及未知状态留在历史，成功后用 `outputs-request` 调用 `get_task_outputs` 刷新原任务的结果链接。

## 下载、独立读取与工作台

将原任务的实际输出回执交给 `download`。按本次宿主返回的产物路径选取主 GLB，服务的同名预览文件用于查看。下载后检查文件头、长度、网格和外部依赖，封存文件与摘要。临时下载链接保留在宿主当次调用里。下载失败可再次查询原任务刷新链接。

```text
python -B scripts/hi3d_job.py collect <执行目录> --blender <Blender可执行文件>
python -B scripts/workbench.py serve <工作台输出目录> --project-root <项目根> --production-run <执行目录>
```

独立后台 Blender 检查 GLB，再由既有回收脚本登记 C3。回收目录有冻结 C1/C2、检查报告和回执。C3 里的文件引用相对执行目录。实际网格、贴图和读回证据随回执保存。绝对尺寸、安装、可编辑参数和用户采用各自有待验状态。

打开绑定任务的「执行与回收」可读已采用参考、报价、原任务、状态、实际积分、GLB 与 C3。页面以磁盘执行记录重开，源变化显示为历史。真实服务调用走宿主工具。官方资料见 [Hi3D MCP](https://docs.hi3d.ai/en/mcp-tools) 和 [Hi3D API 产品说明](https://docs.hi3d.ai/zh/api/api-reference/overview)，本入口以当前宿主工具的实际参数和回执为准。

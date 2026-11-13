# 契约使用

当前C1/C2/C3机器版本0.1，未知版本拒绝；不自动迁移历史草稿。只在需要结构化规划/验证时加载对应资源。[平面配准](plan-registration.md)另用registration_version=1的执行侧说明，输出仍为0.1 C1，不给封闭契约新增字段。

[有限实例编辑](instance-editing.md)使用instance_project_version/edit_version/preview_version=1的真实项目、变更与运行消费者；源空间和C2规格不复制成第二套事实。C3 0.1继续记录实际新文件与实例版本，旧记录保持，受影响检查不跨源沿用。只读Web包无源桥或内部日志；原生、GLB和运行端分别验证。

[空间构建](space-building.md)的manifest/report版本为1，用于冻结框架/尺寸依据及输入/模型回读追溯；build-config仍0.1。旧.blend缺少版本化框架证据时拒绝局部更新，可保留原件另建副本，不自动迁移或视为C1/C3安装通过。

[只读空间上下文](spatial-context.md)使用request_version/context_version=1的派生协议，显式绑定房间/任务与C1内容、保持原0.1字段/ID/状态。C2不增加room字段；变更真源后重新生成，不把内容摘要当几何/安装或用户采用通过。

`dimension_measurement`与`protected_dimension_measurement`表示目标米制尺寸验收：passed要求场景尺度known、对应目标有数值且依据为measured/drawing/design，并有观察值。assumed/inferred/unknown或relative目标不能通过这两类验收；相对参数行为和暂估摆放的数值检查另记证据，不冒充实测或现场安装。此检查只判断声明前提，不自动核实证据真实性、换算单位或比较误差。旧0.1稿件若错误标passed会被拒绝，应更正状态，不自动提升尺寸依据。

|数据|资源|输入依赖|
|---|---|---|
|C1空间、来源、尺寸与目标锚点|[Schema](../assets/schemas/space-plan.schema.json)、[完整合成例](../assets/examples/space-plan.json)|可单独校验，允许部分资料|
|C2资产生产要求|[Schema](../assets/schemas/asset-task.schema.json)、[完整合成例](../assets/examples/asset-task.json)|必须绑定C1项目和规划版本|
|C3回收与实例记录|[Schema](../assets/schemas/asset-assembly.schema.json)、[完整合成例](../assets/examples/asset-assembly.json)|必须有对应C1及C2|

[共享字段](../assets/schemas/common.schema.json)定义Measure、frame、anchor、矩阵等。契约字段和枚举以Schema及校验器为准。

关键语义：quantity=length为正，offset可零或负，unknown只用null；basis与confirmation分开。生成图不能作为measured/drawing来源。未知尺度用relative/unknown，不用猜测尺寸通过精确安装。C2内联目标只表示独立design或unknown，其余引用C1 measure。生图字段记录胜出选择和层级，当前不执行设置合并或调用工具。

引用使用正斜杠的项目包相对路径或resource:ID；本机绝对路径只在运行侧定位文件。源文件hash不能编造；合成例的全零hash不是已读取的证据，真实数据未收到文件时不能使用received。实例身份与资产身份分开，normalization记录已执行的源→局部变换，不能仅为通过验证补写true。

## 运行校验

先定位此Skill实际目录。下面命令从Skill目录运行，plan.json等替换为用户实际数据路径（有空格时加引号）：

```text
python scripts/validate_contracts.py plan.json
python scripts/validate_contracts.py plan.json --task task.json
python scripts/validate_contracts.py plan.json --task task.json --assembly assembly.json
```

依赖见[requirements.txt](../scripts/requirements.txt)；环境缺库时报告依赖缺失并按当前环境授权处理，不自动声称校验成功。也可用脚本绝对路径从其他目录调用。

输出valid/errors/scope；成功退出0，数据或读取错误退出1。按错误位置修正用户授权范围内的数据；不能为了通过校验删除真实冲突、伪造来源或升级检查状态。

校验器只检查字段、跨文件引用、版本和部分声明一致性。不会打开被引用模型、核验hash、测量几何、识别多视图、计算变换或执行编辑请求。passed的证据引用存在不证明报告真实。返回valid时只说“契约校验通过”，另列安装、视觉、原生可编辑性、导出和运行端的实际验证状态。

## 回收和执行接续

[回收与组装](scene-assembly.md)的receive_asset.py核对实际文件哈希和测量报告，输出C3 received；它不计算Normalization，也不自动创建实例。完整组装后由AI记录实际矩阵和检查证据，再用本校验器验证。人工变更按[修改接续](editing-delivery.md)更新相关版本和失效证据，契约0.1保持不变。

[结构参数预览](parameter-preview.md)另用proposal_version/capability_version/preview_version=1，只描述绝对提案、识别结果和未应用预测；不是C1/C2/C3迁移，不加入通用契约校验器。inspect_parameters.py校验提案Schema、原生能力及缓存，绝不按此数据自动改写模型。

[单墙有界编辑](wall-height-edit.md)另用edit_version/receipt_version=1，显式绑定实际基底、提案摘要和单墙独立尺寸策略，保存新0.1 C1/配置及重绑C2；C2的plan_ref仍只含scene_id/scene_revision，project_id维持原字段。它不是C3实例编辑命令，不向核心封闭Schema追加字段。

[直墙联动](wall-linkage.md)使用 wall_project_version/edit_version=1 的专用输入。C1/C2/C3 与构建配置保留原契约，所选墙线、洞口和净尺寸通过新 C1、原生模型及对应回读记录交付。

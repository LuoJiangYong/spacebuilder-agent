# C3 资产回收、校准与组装契约（P0-A语义基线）

历史语义版本：0.1-draft｜P0-B已实现0.1机器契约，具体字段收敛及运行方式见[P0-B记录](P0-B-review.md)。以下保留原提案说明与非完整示例。

P0-A原状态：语义设计，未实现导入器、校准器或编辑器。
职责：记录实际产物、派生变换、校准和场景实例；遵循[C1](space-plan.md)目标和[C2](asset-task.md)要求。

## 最小字段与阶段要求

|字段|必需性|含义|
|---|---|---|
|contract_version / project_id|必需|契约与项目身份|
|receipt_id / task_ref|必需|回收事件及task_id/task_revision/design_revision|
|asset_id / asset_revision|必需|模型资产和不可变版本|
|source_files[]|收到文件时必需|file_ref、sha256、format；原件不改动|
|source_frame / normalized_frame|归一化前必需|文件声明、导入器行为和实际观察分开记录|
|normalization|归一化时必需|源→项目局部框架矩阵、applied_by、是否已由导入器应用、目标原点及证据|
|observed|检查后必需|包围盒、部件、实际锚点、面数、材质/贴图、原生编辑能力；结果未知不填假值|
|instances[]|组装时必需|instance_id、asset_ref、room_ref、plan_ref、placement变换、fit变换、更新版本|
|checks[]|必需，可空|对C2 check_id逐项状态、测量值/阈值、方法、证据和版本绑定|
|user_review|必需|pending/accepted/rejected，范围及引用；与机器检查分开|
|outputs[]|有产物时必需|artifact_id、format、file_ref、sha256、用途、derivation与源版本|
|issues[] / lifecycle|必需|问题及planned/waiting_external/received/checked/needs_revision/assembled阶段|

checked只表示检查已运行，不表示全部通过。assembled只表示已放入场景，允许草稿但必须暴露未通过项。
checks.status为passed/failed/not_checked/not_applicable；N/A需理由，passed需证据。根据当前目标检查必需项，禁止只依据生命周期汇总出“全部完成”。

## 坐标与变换唯一语义

语义采用列向量，4×4矩阵以行数组序列化：p_scene = M_placement × M_fit × M_normalize × p_source。
M_normalize定义源资产到项目局部框架的轴、单位和原点；M_fit定义声明过的尺寸适配；M_placement定义局部到场景的摆放。每个矩阵记录from_frame/to_frame。
导入器已完成Y-up→Z-up时，记录applied_by=importer。后续处理的是normalized坐标，只应用fit和placement，不再施加normalization。
未知单位不能仅看包围盒猜成已知；可通过证据补尺度或明确暂估，仅允许草稿适配。
源文件哈希相同的重复回收复用同一内容记录；不能单凭同名覆盖。哈希不同登记新asset_revision，重新检查。

## 校准与依赖失效

观察到的实际资产锚点在归一化局部坐标中测量，目标锚点来自指定C1规划。fit/placement后在同一场景坐标比较。
柜体开口正确但总宽不同不必直接失败；按任务必需尺寸/净距逐项判定。总宽合适但开口错位必须标failed。
卡座无相交但离墙超容差仍failed。只有总包围盒、缺少实际靠墙面时not_checked。
等比缩放会改变座高和柜高。protected_dimensions受影响则needs_revision；建议拆件/直接重建/外部重生成，不能伪造局部编辑成功。
C1目标revision、源文件版本或相关变换变化时，对受影响checks置not_checked并保留历史证据；不能沿用旧passed。无关贴图检查可保留，但须说明依赖未变。

## 人工编辑与编辑器预留

在当前阶段只冻结语义，不实现编辑器API。未来修改请求至少携带operation_id、scene_id、base_scene_revision、instance_id、mode、before/after或delta、frame_id。
absolute替换目标变换；delta相对匹配版本的基线只应用一次。成功记录operation_id与结果revision；相同请求重放返回原结果，不再次移动。相同operation_id但内容不同应拒绝。
版本不匹配先返回差异或冲突，不在旧场景上重算后覆盖。未知instance_id拒绝，不自动以相近名字匹配。
资产替换保留instance_id，更新asset_revision；必须重新检查锚点和适配，不假设新资产原点与旧资产相同。
原生Blender人工修改默认保留：未显式选择回写/覆盖层策略之前，不执行整场景重建覆盖。只在隔离副本中提出更新差异。
写入失败保留最后有效版本，记录未完成；只有保存及读回成功才提交结果revision。无需本阶段提前建设事务数据库。

## 合成回收片段：导入成功但开口错位

```json
{
  "receipt_id": "receipt-a",
  "asset_id": "wardrobe-a", "asset_revision": "a1",
  "task_ref": {"task_id": "wardrobe-task", "task_revision": "t1", "design_revision": "d1"},
  "lifecycle": "needs_revision",
  "checks": [
    {"check_id": "file_read", "status": "passed", "evidence_ref": "demo/import-report"},
    {"check_id": "opening_center", "status": "failed", "measured": 0.18, "threshold": 0.01, "unit": "m", "method": "anchor_distance", "evidence_ref": "demo/anchor-report"},
    {"check_id": "door_swing", "status": "not_checked", "reason": "缺少门扇数据"}
  ],
  "user_review": {"status": "pending"}
}
```

示例中的报告引用与数值是教学合成内容，不代表189检查结果，不能作为真实passed证据。

## 下游与交付

主工程.blend与实时GLB分别登记用途和派生来源；简化/降贴图不得改原始资产。发布包仅包含明确允许的资源，原始资料和本机路径不默认导出。
核心资产展示读取资产定义/版本，场景编辑读取实例与规划版本。Web/动画只消费公开交换契约；原生节点保留、浏览器运行、动画成片分别验证，互不代替。

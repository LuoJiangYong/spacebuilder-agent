# C2 资产任务包契约（P0-A语义基线）

历史语义版本：0.1-draft｜P0-B已实现0.1机器契约，具体字段收敛及运行方式见[P0-B记录](P0-B-review.md)。以下保留原提案说明与非完整示例。

P0-A原状态：语义设计，未实现生成器。
职责：让用户或模型根据同一规格生产资产；引用[C1](space-plan.md)，由[C3](asset-assembly.md)回收。

## 身份与目标

asset_id是独立核心建模资产的设计身份，不限家具。task_id＋task_revision是一轮生产要求，design_revision是参考图与模型共同对应的设计版本。
切换Blender直接生产或Hi3D人工交接不应改变asset_id。多个输出版本由C3的asset_revision区分；一个模型摆放多次由instance_id区分。

|字段|必需性|含义|
|---|---|---|
|contract_version / project_id|必需|与C1共同版本口径|
|task_id / task_revision / asset_id / design_revision|必需|生产要求与设计身份|
|plan_ref|必需|scene_id、scene_revision；未知全屋也可引用局部规划|
|label / category / priority / batch_id|必需|名称、类别、A/B/C优先级、分批身份；不固定每批5件|
|intent|必需|reconstruct/design及遮挡补全规则|
|target_dimensions|必需，可部分unknown|width/depth/height各引用C1 measure或内联同结构设计Measure；不无来源复制数值|
|parts[] / asset_anchors[]|条件必需|安装/局部调整需要时声明部件和局部点面/开口；未知geometry为null|
|installation[]|必需，可空|关系、源资产锚点、目标C1锚点、检查方法与容差|
|references[]|必需，可空|reference_id、source_ref、view、design_revision、original/generated、状态|
|reference_generation|必需|选择、来源层级、请求图类型、执行方式、状态|
|production|必需|direct_blender / external_manual / existing_asset / hybrid，工具偏好和本轮阶段|
|deliverables|必需|必要格式、独立对象/贴图/元数据/原生可编辑工程要求|
|acceptance[]|必需|check_id、检查内容、是否必需及方法；与C3逐项关联|
|exclusions[] / unresolved[]|必需，可空|不做的内容、依赖问题；不产生隐含外部操作授权|

## 用户可选参考图

choice取off/on/undecided；specificity取project/batch/asset。更具体的选择覆盖较宽范围，保存effective_choice与选择来源，不仅保存最终真假值。
未选择时undecided，不自动调用生图工具；可以先用已有资料规划并询问偏好。
execution取agent_tool/user_handoff；requested_views按需选择hero/front/side/top/back/material/parts。
status取not_requested/planned/waiting_user/generated/needs_revision/checked。
关闭生图可继续用现有图片。开启但工具不可用时可交接提示词，状态waiting_user；不得声称图片已生成。
同一组参考图必须对应同一design_revision。生成图不能升级为measured来源。多视图有形状冲突时标needs_revision，暂停依赖这组图的三维生产；明确弃用问题图并采用有效原图时更新任务版本。

## 两类安装关系

柜体：align_opening，比较资产开口和门洞中心、朝向、净宽与净高；不能只比较柜体总包围盒。门扇开启需求若存在应另列检查。
卡座：fit_corner，比较两条靠墙面、转角方向、两段长度及允许间隙；座高、座深为protected_dimensions，不能被未经声明的全局缩放改变。
容差必须记录unit、value和basis。没有项目/用户依据时可提出明确暂估容差，但不能将其写成行业标准。
geometry/tolerance缺失允许计划，相关精确校准记not_checked；不会自动用零容差或“看起来合适”通过。

## 合成任务片段：柜体人工交接

```json
{
  "task_id": "wardrobe-task", "task_revision": "t1",
  "asset_id": "wardrobe-a", "design_revision": "d1",
  "plan_ref": {"scene_id": "room-demo", "scene_revision": "r2"},
  "reference_generation": {"choice": "off", "specificity": "asset", "effective_choice": "off", "requested_views": [], "status": "not_requested"},
  "production": {"route": "external_manual", "tool_preference": "Hi3D", "status": "planned"},
  "installation": [{"relation": "align_opening", "source_anchor": "cabinet-opening", "target_anchor": "door-a-opening", "tolerance": {"value": 0.01, "unit": "m", "basis": "synthetic_example_only"}}],
  "deliverables": {"required": ["independent_glb", "embedded_textures"], "preferred": ["editable_blend"]}
}
```

此片段仅展示字段；door-a-opening必须在绑定C1存在，cabinet-opening必须在完整任务asset_anchors定义。10mm仅是合成示例，不是默认项目容差。
交给直接Blender建模时仅替换production.route及执行说明，其余规格/安装关系保持一致；混合生产列出各part采用的方式和依赖，不能把同一部件生成两次。

## 面向用户的交接包

任务标题与asset_id；本批范围；参考图清单及视图；已知与待估尺寸；部件与安装要求；模型前向/原点说明；允许估算与禁止项；输出文件要求；验收清单。
供复制的提示词必须与任务版本一致。交接完成后转waiting_external，用户返回文件才进入received；手工交接不是自动上传授权。
生产工具不能实现的原生节点要求应明确回报，不能用GLB替代并宣称等价。

# C1 空间规划契约（P0-A语义基线）

历史语义版本：0.1-draft｜P0-B已实现0.1机器契约，具体字段收敛及运行方式见[P0-B记录](P0-B-review.md)。以下保留原提案说明与非完整示例。

P0-A原状态：语义设计，未实现Schema/运行时。
职责：定义空间、证据、坐标及安装目标；下游由[C2任务包](asset-task.md)引用，由[C3回装](asset-assembly.md)报告偏差。

## 数据归属与引用

三份契约共享project_id；C1以scene_id＋scene_revision标识不可变快照。C2绑定规划快照和自身task_revision，C3绑定实际收到的任务/模型版本。
当前C1是目标空间事实来源；C2的目标尺寸必须引用其measure_id，或声明是资产独立设计值。C3只记录实测/派生结果，不直接回写覆盖目标。
修改规划形成新revision并检查相关任务是否过期；不把旧任务当新规划已校准。版本为不透明字符串，消费者只比较相等，不通过文件日期猜先后。
仅语义分成三份契约，尚不要求三个独立文件或引入数据库。

## 最小字段

|字段|必需性|含义与规则|
|---|---|---|
|contract_version|必需|当前0.1-draft；未知版本明确拒绝执行或仅只读|
|project_id / scene_id / scene_revision|必需|项目、场景、规划快照稳定身份|
|intent|必需|reconstruct / design；局部设计可在对应对象覆盖并说明|
|scope|必需|本轮目标空间/对象与目标结果；可只做局部资产|
|sources[]|必需，可空|source_id、kind、local_ref、说明；文件在可读取后记sha256；口述来源记会话说明|
|coordinate_frame|必需|frame_id、right_handed、up、forward、unit、scale_status|
|measures[]|必需，可空|带来源的尺寸事实或假设，见下表|
|spaces[]|必需，可空|space_id、label、boundary或null、边界坐标frame_id、证据引用|
|elements[]|必需，可空|element_id、kind、space_refs、几何描述或null、measure_refs；墙、开口、柱等|
|anchors[]|条件必需|安装任务引用时必须存在；定义点/面/轴/开口/转角目标|
|unresolved[]|必需，可空|issue_id、对象、缺失/冲突内容、影响范围、待解决条件|

sources.kind建议image/cad/dimension_document/user_statement/generated_reference。文件引用为项目包相对路径或不透明资源ID；本机绝对路径仅运行侧解析，不进入可分享包。
没有可读输入时允许先记录用户需求和unresolved，不允许宣称识别完成。

### 尺寸Measure

measure_id、value（数值或null）、unit、basis、source_refs、confirmation。
basis取measured/drawing/inferred/design/assumed/unknown；confirmation取unconfirmed/user_confirmed。
unknown要求value=null；其他数值要求来源或推断理由。确认信息独立于basis：用户确认估算不使它变成实测。
物理长度为正；坐标偏移/标高可为0或负；只有在字段语义允许时0才有效。未知尺寸不能填0。
冲突的两个来源保留为候选measure并列入unresolved，未裁定时不选择“最新文件”自动胜出。

### 坐标

项目物理空间建议米、右手系、Z向上、前向-Y。原始CAD/GLB保留自身frame，通过C3映射到项目空间，不修改原文件。
只照片/无标尺：unit=relative、scale_status=unknown，允许相对轮廓/资产规划；不能和米制资产直接计算安装距离。
暂估物理尺度：unit=m、scale_status=assumed，尺寸measure必须标assumed；可生成明确的草稿，但不能通过精确安装验收。
图纸有尺寸而其他尺寸未知时允许局部物理几何，未知几何保持null。数值坐标不自动意味着实测精度。

### 锚点Anchor

anchor_id、owner_id、kind、frame_id、geometry或null、measure_refs、source_refs。
plane包含点和单位法向；axis包含原点与单位方向；opening包含中心、左右/上方向、width/height尺寸引用；corner包含点和相邻两个面引用。
只有语义位置“靠窗”时geometry=null，允许任务规划，禁止据此报告数值对齐通过。
柜体对门引用opening；L型卡座引用corner和两面墙。锚点平面取实际接触/完成面，不能混用墙中心线。

## 手写合成示例：只有照片

以下为字段语义示例，不是189项目数据或完整Schema实例。

```json
{
  "contract_version": "0.1-draft",
  "project_id": "demo",
  "scene_id": "room-demo",
  "scene_revision": "r1",
  "intent": "reconstruct",
  "scope": {"spaces": ["room-a"], "result": "asset_plan"},
  "sources": [{"source_id": "photo-a", "kind": "image", "local_ref": "references/photo-a.jpg"}],
  "coordinate_frame": {"frame_id": "scene", "right_handed": true, "up": "Z", "forward": "-Y", "unit": "relative", "scale_status": "unknown"},
  "measures": [{"measure_id": "wall-width", "value": null, "unit": "m", "basis": "unknown", "source_refs": [], "confirmation": "unconfirmed"}],
  "spaces": [{"space_id": "room-a", "label": "可见房间", "boundary": null, "frame_id": "scene", "source_refs": ["photo-a"]}],
  "elements": [],
  "anchors": [],
  "unresolved": [{"issue_id": "scale-missing", "object_id": "room-a", "reason": "无可靠尺度", "blocks": ["metric_placement"], "resolution": "补一个可靠尺寸或明确采用暂估尺度"}]
}
```

预期：可以拆分可见资产和准备提示词；不能输出精确全屋尺寸，不应阻止与尺度无关的工作。

## 失效与变更边界

来源不存在/不可读：登记来源失败，只停依赖该来源的推断。无图纸不构成整个Skill不可启动。
删除正在被C2引用的锚点：新规划revision触发任务过期检查，不能静默绑定最近的墙。
暂不定义灯光、动画、爆炸等完整字段；保留稳定身份、层级与frame供后续真实消费者扩展。

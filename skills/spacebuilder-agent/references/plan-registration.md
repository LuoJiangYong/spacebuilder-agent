# 平面资料配准为统一C1

适用：AI/人工已经读过平面资料并明确标注房间/构件/锚点，需将图上坐标接入共同空间。当前是原始平面资料＋显式平面C1草稿＋配准说明的受限路线；不包含OCR、任意DWG解析、透视矫正或三维构建。一个物件可用局部范围，不要求补完整套户型。

## 准备输入，不猜事实

1. 核实际资料、页/区域和字节hash；看清图上标注还是用户设计值，区分已知/暂估/未知。截图/扫描经过裁切或缩放后必须用该版本重新标注，不能沿用另一张图的像素点。
2. 准备C1 0.1平面草稿：coordinate_frame为relative/unknown、Z-up/-Y前向，独立input frame_id；房间boundary、构件geometry和锚点的点位均在同一图上坐标中，z=0仅为投影基准，不代表现场地坪/安装高度。方向/法向是单位向量；不可判定几何留null。墙厚/净高/门高等未知Measure仍为null/unknown，不从图上线宽补数。
3. 使用[配准说明Schema](../assets/schemas/plan-registration.schema.json)，registration_version为1，与C1/C2/C3 0.1独立。plan_ref/input_frame_id精确绑定草稿；source_ref选真实原图source_id，须有可读包相对local_ref及已冻结sha256，生成参考图不能充当本路线的原图。含位置的房间/锚点、构件关联房间须引用这张图，不能将不同图纸像素混算。
4. 显式给origin、x_axis_point和source_y_axis（up/down），所有图上点用同一坐标约定（原始像素或SVG viewBox等），不能混入显示缩放后的屏幕点。origin映射新坐标原点，x_axis_point声明+X方向。calibration用图上from/to和C1 length measure_ref确定统一比例，m/mm/cm显式换算；不必与方向线同段。output_revision/output_frame_id均须新值，避免意外重复变换。
5. dimension_checks按稳定check_id给其他图上点对、对应measure_ref及本批tolerance_m；这检查尺寸链数值一致性，不证明全图无畸变、现场量测或安装通过。保留原尺寸，冲突不能自动拉伸另一方向凑数。

完整例见[原图](../assets/examples/registration-demo/drawing.svg)、[平面C1](../assets/examples/registration-demo/plan.json)、[配准说明](../assets/examples/registration-demo/registration.json)。它们是合成图和标注，不是用户房屋。位置从图上单位转到新C1；原Measure数值/单位/依据/confirmation、ID和未决项不被批量改写。

## 执行与读回

从实际Skill目录运行，项目路径替换成真实值：

```text
python scripts/register_plan.py plan-drawing.json --registration registration.json --package-root project-input --output new-registration
```

输出目录必须全新、父目录已存在；不覆盖原C1/原图，不启动Blender。脚本校验两份输入、读取声明的文件及hash、计算正逆2D变换，再写：

|文件|实际含义|
|---|---|
|plan.json|可被原0.1校验器/C2交接读取的新C1；原身份保留，新scene_revision/frame，源文件引用重定位|
|input-plan.json、registration.json、inputs/|上游C1规范化快照、配准配置、原文件的字节副本；来源hash与记录保持。回放此快照时将package-root设为该结果的inputs目录|
|registration.svg|图上标注与目标点/轮廓的诊断图，不是改写原图、三维基底、工作台或照片级渲染|
|registration-report.json|所有文件读回后最后写入；含源文件/输入hash、正逆矩阵、object_kind＋ID＋字段的前后点、尺度依据、尺寸链/未决与产物hash；区分同名锚点/构件|

成功退出0表示准备产物完成；status为registered也只表示配准已算出。冲突输出needs_review并将稳定问题加入C1 unresolved；未知尺度为relative_only，暂估为draft。输入版本/图源不符、hash变化、越界路径、退化/自交轮廓、零方向或非平面点会拒绝。写入中断可能留下未完成目录，原件不改；缺完整可读报告/产物hash就不算成功，换新目录再处理。

校验器只读声明，读取字节也不等于理解图内容。上游负责实际识读和标注；本脚本不核数值是否印在图上。可靠标尺的measured/drawing来源须可读并冻结，或是明确用户陈述，不能用未解析resource来源固定绝对尺度。

## 不完整与接续

- calibration为null，或其目标仍未知/relative时，输出仍为relative/unknown；不使用默认“1图上单位=1米”。未验尺寸链保留not_checked，加入精确摆放缺尺度问题。
- measured/drawing/design尺度与assumed/inferred尺度区分，后者输出assumed；confirmation原样保留，用户允许草稿不升级为实测。部分房间boundary为null可保留，其他明确范围正常配准。
- 报告planar_distance_consistency的passed仅为给定假设下算术相符，不写入C3充当dimension_measurement/安装通过。未读到的尺寸证据标not_checked；不覆盖原Measure或删除旧问题。
- 多资产继续引用同一新C1；旧C2按新scene_revision更新plan_ref及受影响task_revision再校验，任务/资产ID不重建。配准状态不是C3.lifecycle的新枚举。完整邻接/净空仍需实际模型检查，当前没有精细依赖引擎。
- [建筑构建](space-building.md)仍需显式绑定、可靠高度/厚度/洞口参数及未决处理；配准完成不代表空间基底已建。先交配准结果与差距，是否进入构建按本次范围，不自动进入下一批。

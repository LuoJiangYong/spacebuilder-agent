# ADR-005 显式平面草稿配准与统一C1

日期：2026-10-30。状态：用户已批准F1-A；实现与本地证据见[F1-A验收](../contracts/F1-A-review.md)。承接[ADR-001](ADR-001-spatialforge-skill.md)、[ADR-004](ADR-004-full-workflow-routes.md)和[分步计划](../stepwise-implementation-plan-2026-10-29.md)。本批只完成统一空间数据接入，不进入F1-B三维基底或F1-C新编辑协议。

## 1. 用户结果与最小机制

用户结果：同一份平面资料经实际识读/标注后，能按可核方向和尺度成为统一C1；不同资产直接引用，回头可定位图上位置、来源/未知和变换，不逐物件猜一套房间坐标。

不变量：原件不改、来源/尺寸性质不升级、ID保留、新场景版本、图上与空间坐标分开、冲突和未知不消失。C1已有boundary、axis/plane/point等几何、Measure和来源，缺的是显式配准入口；本批不需改变封闭C1/C2/C3 0.1或引入数据库。

最小机制：原始平面文件字节＋AI/人工已识读的相对平面C1＋配准说明 → 文件/版本/范围检查 → 平移/旋转/统一缩放及显式Y翻转 → 新C1、正逆变换/逐对象位置与尺寸链报告、冻结输入/来源副本和诊断SVG → 原C2交接消费者。

输入的z=0是投影基准，不表示实地地坪或安装标高。数值单位由Measure显式m/mm/cm换算；单一标尺只提供统一比例假设，不能证明全图无透视或非均匀畸变。墙厚/净高/门高未知继续null/unknown，图上边线粗细不当墙厚。

## 2. 定向研究及取舍

核查日期2026-10-30。对照[QGIS 3.40配准文档](https://docs.qgis.org/3.40/en/docs/user_manual/managing_data_source/georeferencer.html#available-transformation-algorithms)中统一缩放/旋转与一般仿射、投影的区别，以及[GDAL坐标变换教程](https://gdal.org/en/stable/tutorials/geotransforms_tut.html)的图上/目标坐标显式映射。QGIS页面提示该文档版本已旧，本批只研究机制，不依赖其当前API或安装。没有引入它们的代码/SDK或复制示例。

继续纯手填C1成本最低，但相同坐标换算和版本核对易重复出错；引入全套GIS/CAD或仿射/透视求解需要更多控制资料及新依赖，当前不能证明有这类需求。选择原始平面文件＋明确标注草稿作为首个支持profile，使用标准库和已有jsonschema；不做OCR、任意DWG读取、曲面/透视纠正，不为未来解析器建空适配器。

## 3. 可执行契约与消费者

新增`plan-registration.schema.json`，registration_version=1，供register_plan.py实际消费，属于执行侧说明；C1/C2/C3仍为0.1。绑定project/scene/revision及input_frame_id，明确原图source_ref/hash、origin/+X方向、Y轴约定、尺度measure_ref/点对、其他尺寸链/容差、新revision/frame。

有点位的房间/锚点及构件关联房间须属于同一所选图源；主图sha256必须在标注时冻结，计算时匹配实际文件。可靠尺度依赖的文件证据也须可读/冻结，或是明确用户陈述，未解析resource不能固定绝对尺度。source_ref/文件路径/旧版本/重复问题ID、非平面点、退化/自交轮廓和零控制线等错误拒绝，不删除事实绕过。

没有标尺或目标未知时仍输出relative/unknown；assumed/inferred尺度输出assumed；尺寸链失败输出needs_review并保留原Measure、旧问题及新增稳定问题，阻断相关摆放/构建。registered等状态只属于配准报告，不是C3生命周期或现场验收结论。

输出来源文件放inputs/并重定位当前C1引用，原上游C1保存规范化快照、配置另存；用结果inputs作为package-root可在新目录回放。报告最后写入，并列其他产物hash/读回；中断残留不算成功，旧输出目录拒绝覆盖。固定source_id、space/element/anchor ID及尺寸依据/confirmation保持，新scene_revision/frame防止意外重复变换。

真实消费者为：现有0.1 validate、build_handoff/context_for两资产共用新C1，以及配准诊断/可回放文件包。build_space未改，仍需显式绑定、已知高度/厚度和未决处理；不因为二维配准通了就声称三维已建。完整邻接/净空仍属于后续F1-C。

## 4. 验收、失败侧与回退

用有真实文件/hash的合成平面验证控制点、正逆映射、旋转/Y翻转、m/mm单位、未知/暂估、尺寸冲突、混图/旧版本/坏hash、保持输入、空洞几何与部分空间、拒绝覆盖、便携回放及双C2消费。科学数值检查只认证平面算术；不替代图纸识读正确性、3D/安装/审美或用户采用。

源码入口、路由、契约说明、基模/任务交接指引、运行说明及包白名单同步；核心Schema、旧脚本/示例和依赖无需变化。当前候选仍0.1.0-rc1，具体修订由Git与包hash定位，本批不发版/重装。相关单测/隔离包/CLI本地通过后按持续授权提交推送，CI集中后验，不标通过。

完成F1-A后停；下一建议F1-B从同一数据构建有界可编辑基底。可回退本批新增入口/文件/包清单使用旧包，原图/原C1和旧成果不覆盖；新来源/配准包仍留作可追溯数据，不由回退删除。189尺度/完成面等历史假设没有被本合成测试确认。

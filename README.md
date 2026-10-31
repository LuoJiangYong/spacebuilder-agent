# spacebuilder agent

基于统一空间规划组织核心建模资产：资料分析 → 拆分 → 可选参考图 → 独立生产 → 回收检查 → Blender组装与可编辑交付。

当前首版候选0.1.0-rc1。入口见[SKILL.md](skills/spacebuilder-agent/SKILL.md)，环境及能力边界见[运行说明](skills/spacebuilder-agent/references/runtime.md)，开发进度见[实施计划](docs/implementation-plan.md)。复杂校准由AI结合Blender具体执行；不宣称已有万能自动建模、Web或动画系统。

F1-A新增[显式平面配准](skills/spacebuilder-agent/references/plan-registration.md)：以原图hash、已识读平面C1和控制点/尺度说明生成统一C1、来源副本、正逆变换及尺寸链报告。未知保持未知，冲突保留问题；不包含OCR/任意DWG解析或三维基底构建。证据见[F1-A验收](docs/contracts/F1-A-review.md)。

F1-B已贯通同一C1到[有界可编辑空间基底](skills/spacebuilder-agent/references/space-building.md)：冻结框架/输入、实际后台构建和独立求值/参数扰动/重开；完成单房间合成例，见[F1-B验收](docs/contracts/F1-B-review.md)。尚无任意户型自动布墙/封角、真实现场验收或共享编辑协议。

F1-C首批已实现[只读共享空间上下文](skills/spacebuilder-agent/references/spatial-context.md)：明确每任务房间范围，可选只读核已有原生基底，实际进入两个C2交接段落；未知/问题保留，详见[F1-C只读验收](docs/contracts/F1-C-readonly-review.md)。参数能力/有界编辑、完整几何邻接/净空仍未实现。

工作台与下游预览的设计准备见[DESIGN.md](DESIGN.md)，其中统一苹果美学启发、瑞士式信息组织与有限磨砂层，链接各自页面设计。当前为设计初稿，尚未实现界面或完成视觉验收。

后续顺序、F0/F1与只读微批次状态见[分步计划](docs/stepwise-implementation-plan-2026-10-29.md)；各功能按实际缺口开展案例检索和小样验证，规划不等于授权。当前按用户要求逐批本地验收，远端CI继续延期后续集中核验，不能记作已通过。

## 本地验证

Python依赖位于skills/spacebuilder-agent/scripts/requirements.txt。已有兼容依赖时运行：

```text
python -X utf8 -m unittest discover -s tests
python -X utf8 tests/package_skill.py --output dist/new-candidate
```

Blender专项测试接受显式--blender路径，见tests/workflow_check.py和tests/blender_pipeline_check.py。测试环境与证据见docs/contracts/V1-B-review.md。

## 源码与私有输入

仓库不包含test/中的图纸、照片、模型和本地实验，dist/候选包由显式清单重建。文档中的本地测试链接在远端可能不可访问，是本地证据定位而非随仓库交付的附件。

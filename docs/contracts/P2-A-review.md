# P2-A 参数化建筑草稿验收

日期：2026-09-16。用户批准本批；有限建筑构建已完成，停止于P2-A。

## 交付

[构建器](../../skills/spacebuilder-agent/scripts/build_space.py)从C1及[构建配置Schema](../../skills/spacebuilder-agent/assets/schemas/build-config.schema.json)生成独立Blender工程。配置绑定尺寸角色与measure_id，不猜测measure_refs顺序，不复制第二套尺寸事实。
[使用指引](../../skills/spacebuilder-agent/references/space-building.md)说明支持范围、参数、后台执行与更新保护。C1/C2/C3契约未更改；增加执行侧config_version=0.1及合成plan/config。

支持水平直墙、矩形楼板、矩形门窗洞；自定义参数＋驱动器＋未应用Boolean保持可调整。单位转换支持Measure m/mm/cm，项目坐标要求m/Z-up/-Y-forward。配置未构建元素明确列出。
不处理曲墙、异形板、门窗细部、楼梯、家具或墙角自动清理；这是几何草稿，不是施工图模型。

## 实际验证

本机Blender 5.1.1，在独立后台进程与test/outputs/p2-a隔离目录执行，没有操作用户当前窗口或旧189场景。

- 合成4m×3m空间：4墙、楼板、1门洞共6个有稳定ID的对象，每对象7个驱动器，保存后重开成功。
- 射线验证门洞中部不碰墙，实体墙和门楣有碰撞；墙高属性从3增至3.4后实际几何同步。
- 局部更新南墙和关联洞口，新版本南墙高3.4，其余墙保持3；用户新增对象及自定义属性保留。
- 选中南墙网格经过人工修改时更新被拒绝，未产生目标工程。禁止输出覆盖base，拒绝后base SHA256不变。
- Python回归共25个测试方法通过：原22＋构建编译3项（含错误尺度、未知尺寸、过期版本、方向、角色、host、越界洞口子例）。Skill格式及包内引用检查通过。

本地模型：[初版](../../test/outputs/p2-a/verified-r1.blend)、[局部更新版](../../test/outputs/p2-a/updated-r2.blend)。
原始证据：[生成并重开报告](../../test/outputs/p2-a/verified-r1.blend.report.json)、[几何检查](../../test/outputs/p2-a/geometry-check.json)、[局部更新检查](../../test/outputs/p2-a/update-check.json)、[保护检查](../../test/outputs/p2-a/protection-check.json)。这些本地实验依用户要求不进入远端。
Blender验证脚本为tests/blender_build_probe.py，可在Blender中运行；普通unittest不冒充运行了Blender集成检查。

## 更新语义与限制

必须以新scene_revision写新文件；局部--update未包含的构件如构建数据变化则拒绝，host变更必须包含关联洞口。类型/host/对象集合变更需要新建隔离草稿。
选中对象通过参数/网格/变换/驱动器/主要修改器关系指纹检查冲突；未实现所有Blender属性审计或冲突合并，不能宣称任意人工编辑都自动兼容。
当前C1含unresolved时构建器保守拒绝；应先解决依赖或创建范围更小的真实规划快照，不能删问题绕过检查。运行失败可能留下本次不完整输出，应检查后选新版本重跑，不能冒充成功。
模型保存回读和射线检查不证明视觉质量、房间全尺寸链、复杂布尔或安装精度通过。尚未自动渲染视觉验收，也未将本构建器套用到客户189案例。

## 收口

同步Skill入口、治理状态及实施规划；源码和合成JSON放Skill，生成.blend/证据在test/outputs/p2-a。未改旧step01/step02、客户图纸或模型，没有初始化Git、安装或发布。Git/CI N/A。
下一建议P2-B资产回收检查，登记实际文件、版本、尺寸、贴图及可编辑性；安装校准仍是后续P2-C。

# 单墙高度有界编辑

适用：用户已确认把已识别的单面结构墙调到一个绝对高度，原生基底、C1/配置、C2范围及[只读参数预览](parameter-preview.md)均有效。本工具只支持GN墙体height及其现有洞口，不接受其他参数、多墙共享修改、拓扑/房间重排、C3家具实例编辑或任意旧网格。

## 明确本次源与目标

edit_wall_height.py消费原C1/配置、参与C2、上下文、能力缓存、单项提案和[编辑请求Schema](../assets/schemas/wall-height-edit.schema.json)。提案仍是parameter-proposal版本1的set_absolute，不修改只读预览的语义。

编辑请求edit_version=1包含operation_id、实际base_model_sha256、proposal_digest、新scene_revision、未占用的new_measure_id/new_source_id、reason，以及明确source_policy=element_specific。proposal_digest用build_spatial_context.digest对提案内容计算；hash不是授权凭证，用户的实际编辑要求仍需存在。不能用零hash当文件证据。

单墙调整创建独立design/unconfirmed Measure和真实变更说明来源，不改原共享尺寸或把旧measured/user_confirmed状态继承给新设计。C1/C2/C3仍为0.1，框架/几何/构件ID、其他尺寸与未知保持；所选C2仅更新plan_ref.scene_revision及task_revision（旧值加“.”与新scene_revision），asset_id/design_revision与生产内容不变。新上下文按同一房间/任务范围生成，不代表家具已重新生产或新的参考/生产包已齐备。

## 执行、保护与新版本

```text
python scripts/edit_wall_height.py plan.json --config config.json --task a.json --task b.json --context context.json --capabilities capabilities.json --proposal proposal.json --request edit-request.json --package-root project-root --blender "BLENDER_EXECUTABLE" --output new-edit-bundle
```

脚本绝对路径可从其他目录运行；output父目录须存在。先重新读取原生依据，核配置快照、能力缓存、提案/基准hash、保护值和范围；被保护或洞口超宿主的提案不会执行。只有单墙height符合本profile才生成新源，不自动采用共享Measure全体修改。

新输出根有operation.json；每次执行创建独立attempt目录，放新plan/config、来源字节副本、新设计说明、重绑C2、room.blend/报告、context/capabilities和求值验证。C1来源local_ref改到本次sources副本，原source_id/sha及字节保持；已有本地来源缺失/hash不符则拒绝，不搜索历史文件代替。resource引用仅保留，不能称已本地回收。

底层沿用build_space的显式局部更新，包含墙及其宿主洞口。保存后独立后台重读：检查全部已选上下文结构参数/求值包围盒、未选对象记录及所跟踪材质/自定义信息保持，实际射线抽样洞口内点与边界实墙。全部检查和输入hash保持后才写receipt.json；receipt_version=1、status=applied表示本次新副本通过有限技术检查，不是用户审美/现场采用。

墙角、板边不会自动跟随新墙顶。门扇开启/通行、现场安装、完整材质/外部依赖审计、照片级视觉、导出与工作台运行均需另验；抽样洞口边界不等于全屋安装验收。中文显示名和原生节点保留，机器ID独立。

## 重放、冲突与恢复

- 对同一output重放同一operation和输入内容，先核所有记录文件hash并重新读取新原生依据，再返回原receipt；不再次保存、叠加或创建attempt。幂等范围是该操作输出包，没有跨目录全局操作登记。
- 同一输出中operation/input_digest不同拒绝。原基底hash、C1/配置/范围变化、人工结构参数/图/驱动冲突会在执行前失败；保存后的文件丢失/变动也拒绝当作可重放成功。跟踪的材质修改可以保留，不覆盖原手工数据。
- 没有完整receipt的失败/中断包不自动重跑。核原输入仍有效后，显式加`--recover`为相同操作新建attempt，从未改的原基底重新计算绝对目标；旧失败文件和模型保持，不把半成品回装为新基底。
- 该恢复沿用同一输入摘要，不能改请求或覆盖他人的目录。已存在但损坏的完成receipt/产物不能用recover绕过；先审计差异，再明确新操作/副本。恢复标志也不授权其他模型修改。

当前按单写者使用，无并发合并/锁服务。完整receipt缺失/断写、输出被人工改动或原始输入变更均保留失败，不伪造applied；硬中断后仍须确认旧执行已结束，再使用恢复。没有全局崩溃恢复或自动回滚原件的承诺，原件本来就不改。

交付时读取receipt中的plan_ref_file和task_refs定位实际成功attempt，忽略其他未完成attempt作为主入口；再提供新原生、同源C1/C2/上下文、操作/验证记录和未验项。按[修改接续](editing-delivery.md)继续后续；此有限写入不代表通用编辑器或F1-C精细依赖引擎已完成。

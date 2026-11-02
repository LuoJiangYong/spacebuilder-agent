# 结构参数能力与只读变更预览

适用：已核过同一C1、明确任务/房间范围及原生基底，用户想知道哪些结构参数可预览、调整会涉及什么。先按[空间上下文](spatial-context.md)准备有效快照；独立资产不必为此补全屋。本工具不应用修改、不保存模型、不回写C1，也不替代用户采用或后续求值验收。

## 先核实际能力

inspect_parameters.py需要可读的build-v1基底、匹配的回读报告和显式Blender路径。它重新校验上下文，在禁用自动脚本的独立后台读取实际`sb_`值、中文/英文标签、网格、节点连接、驱动源/表达式及Boolean宿主关系，核保存指纹和当前C1绑定。读取前后核原模型hash，不连接当前Blender窗口。

当前预览profile限于未变形的geometry_nodes规则墙、矩形板及矩形洞口：

|构件|数值参数|语义|
|---|---|---|
|墙|length、thickness、height、x/y/z、angle|长度沿局部X，厚度居中，高度由底标高向上|
|板|length、width、thickness、x/y/z、angle|局部XY矩形，z为顶标高，厚度向下|
|洞口|width、height、offset、sill|沿宿主墙偏移，窗台高相对墙底；随墙位置/旋转和厚度读取实际驱动依赖|

输出capability_version=1；参数单位为m或rad，保留C1尺寸的basis/confirmation/来源或原点/方向依据。尺寸须有限且为正，offset/sill不得为负，位置/角度须有限。profile_status=recognized仅表示识别符合此数值预览规则，behavior_test仍为not_run_this_batch，不等于已逐参数扰动验证。

未建构件单列。driver_mesh、任意烘焙网格、修改过的节点/驱动、节点局部变换、材质配色、宿主/拓扑替换、一个宿主多个洞口及自动封角/重排不在此profile。部分构件不支持时列原因；涉及它或范围外依赖的提案会blocked，不假设能随意编辑。不支持项需另行核工程，不能删真实冲突或重写保存指纹使其“通过”。

## 只读提案与保护值

提案按[Schema](../assets/schemas/parameter-proposal.schema.json)填写proposal_version=1、稳定proposal_id、operation=set_absolute、同一plan_ref/frame_id、changes及protected_controls。[合成提案](../assets/examples/parameter-preview-demo/proposal.json)仅适配包内space-base-demo，不是189尺寸或用户决定。

- 每项写element_id、parameter、from当前值、to目标绝对值、unit。长度接受m/cm/mm，角度接受rad/deg，输出统一m/rad。旧from、错坐标/版本、重复变更/保护项或未知保护项拒绝。
- protected_controls由本次实际要求显式列出，可为空；不是自动发现全屋所有应保护尺寸。C2的保护项属于资产局部规格，清单照原样附上，不能将一个height名称自动映射成墙高。
- 保护值被改变、非正尺寸、洞口超宿主、解析外包络不能覆盖的切口及未支持依赖记blocked，保留原因，不产出变更后包围盒。受保护参数不变也不证明现场安装或净空。
- recheck_elements来自实际驱动和洞口Boolean关系；共享C1 measure的全部已建使用方另列source_impacts。局部提案不会静默更新其他墙。未来应用前须明确是共享C1修改，还是为单构件建立另一个版本化尺寸依据。
- predicted_after是数值外包络，不是修改后实际网格；不计算墙角/板边重排、接触/碰撞、门扇开启或通行。参考图片、材质与视觉也不在预览范围。

assessment分为review_required、blocked和no_change，均read_only=true、applied=false、apply_available=false。预览成功保存不代表提案可执行；blocked报告本身仍可正常退出0，调用方须读assessment。参数/读取错误退出1，CLI不接受--apply。

## 运行与读回

先定位Skill实际目录；下面从Skill目录运行，替换为已核项目文件，输出父目录须存在，输出必须是新文件：

```text
python scripts/inspect_parameters.py plan.json --task a.json --task b.json --context context.json --package-root project-root --blender "BLENDER_EXECUTABLE" --output capabilities.json --summary capabilities.md
python scripts/inspect_parameters.py plan.json --task a.json --task b.json --context context.json --package-root project-root --blender "BLENDER_EXECUTABLE" --capabilities capabilities.json --proposal proposal.json --output preview.json --summary preview.md
```

CLI每次预览重新读取基底并重建能力清单，必须与提供的缓存逐项相同；自改JSON并重算digest也不被当作原生证据。摘要绑定内容/版本，不是权限或数字签名系统；不要脱离新鲜文件核验直接调用纯数值函数来声称原生能力通过。

读回JSON及可选Markdown，核相同摘要、提案差异、保护值、阻止原因、共享尺寸使用方和未验项，再交用户审阅。此阶段没有建模、重装、导出或工作台操作。需要实际编辑时另明确范围、新源/模型版本、保护项、冲突/重放/恢复和求值验收，再按[修改接续](editing-delivery.md)处理；预览不是应用授权。

已有明确单墙height调整要求且本profile有效时，可接[单墙有界编辑](wall-height-edit.md)，生成独立设计尺寸和新副本；这不改变本脚本只读、无apply入口的约定。

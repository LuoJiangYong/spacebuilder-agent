# 资产回收检查

收到GLB或原生blend后，先查文件、身份、尺寸与实际编辑能力，保留原件。本步骤不做自动缩放、回装或安装校准。

## 只读测量

使用独立Blender后台进程，不操作当前窗口：

```text
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/inspect_asset.py -- source.glb report.json
```

可用`--root "对象名称"`检查指定对象及后代。输出必须是新文件，父目录须存在；输入支持GLB/blend。脚本检查前后SHA256、测量求值后网格的世界XYZ范围，记录对象层级、矩阵、网格数、三角面、修改器、形态键、材质节点和引用图像可用性；不保存模型。失败不会写成功报告。

GLB由Blender导入器处理轴转换，不再次翻转。数值是Blender单位，报告同时给出unit_system和scale_length；GLB标准单位约定、文件声明与现场真实尺度需分别核实。XYZ范围不是语义宽深高，旋转实例更不能直接比较轴向长度。

## 登记和分类

明确asset_id及不可变asset_revision，关联文件SHA256与检查报告；版本不能只从文件名猜测。inspect_asset.inventory_conflicts可检测同身份同版本的不同哈希冲突，并返回相同文件内容的重复登记。多格式源文件分别登记，不能把blend和GLB不同字节误判为同一文件版本冲突。

原生文件与GLB都存在时分别检查，不假设原生文件必然保留参数化。单网格、多个对象、存在节点分别只是结构证据；需要观察部件语义及试调，才能承诺独立可编辑。原始图集与场景降分辨率版本分开记录。

对现有场景按asset_id和明确根对象关联，记录父子关系、世界矩阵及源工程哈希。已有instance_id保留；缺失时先提出登记ID及映射，获准场景交付更新时再写入，不能声称已持久化。

完整C1/C2可核实时，按C3记录source_files、observed、checks，保持原契约版本。历史工程缺task/revision/design关系时，输出待补登记及证据，不编造C3必填事实，也不把检查报告称为C3。inspect_asset.py输出是测量证据；C1/C2齐备时可按[回收与组装](scene-assembly.md)运行receive_asset.py形成保守的C3初始回收记录，尺寸语义和安装仍需核实。

## 校准交接

逐资产列出来源尺寸、当前尺寸、整体缩放影响、实际编辑能力、缺失锚点/保护尺寸及建议路线。柜体开口和两面贴墙不能只看包围盒；保留几何节点重建、拆件、外部返工等明确选择。独立物件可保留网格及PBR。

本步骤分别报告文件读取、几何测量、纹理文件可用性；semantic_parts、installation、visual默认not_checked。纹理存在不证明视觉正确，文件导入不证明部件齐全，不用“检查通过”概括未验项目。后续校准按用户批准范围开展。

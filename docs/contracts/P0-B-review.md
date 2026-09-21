# P0-B 可执行契约与本地验收

日期：2026-09-15。范围：用户批准的下一批次P0-B；不进入P1-A或G0。

## 交付和使用

三份JSON Schema及共享字段位于[schemas](../../skills/spacebuilder-agent/assets/schemas/)，完整合成实例位于[examples](../../skills/spacebuilder-agent/assets/examples/)。
[校验器](../../skills/spacebuilder-agent/scripts/validate_contracts.py)同时执行Schema和跨契约语义检查；只用Schema不能覆盖引用、版本等约束。
[测试](../../tests/test_contracts.py)用合成数据，不依赖189资料、Hi3D或Blender。

在项目根执行：

```powershell
python -m pip install -r skills/spacebuilder-agent/scripts/requirements.txt
python skills/spacebuilder-agent/scripts/validate_contracts.py skills/spacebuilder-agent/assets/examples/space-plan.json --task skills/spacebuilder-agent/assets/examples/asset-task.json --assembly skills/spacebuilder-agent/assets/examples/asset-assembly.json
python -m unittest discover -s tests -v
```

本机已有所需库，本批未安装依赖。校验器支持单C1、C1+C2、C1+C2+C3；C3必须有C2。输出JSON含valid/errors/scope，成功退出0，输入或契约错误退出1。Schema按脚本位置加载，支持从其他工作目录调用。不会打开引用文件、访问网络或启动Blender。

## 从语义提案到机器字段的最小收敛

- contract_version固定为`0.1`；原`0.1-draft`示意片段不能直接作为实例，未知版本拒绝。未实现旧数据自动迁移。
- Measure增加quantity：length严格为正，offset允许零/负。unknown只能是null。内联目标值仅表示独立design或unknown，其余引用C1事实。已知measured/drawing必须带来源，生成参考不能作为这两类证据。
- 三维点使用长度3数组；锚点geometry带type，未知为null。任务锚点框架固定asset-local；源模型自身框架由C3保留。
- 显式空数组表示本次没有该内容；字段缺失视为不完整实例。C3 observed、frame、normalization按生命周期和使用条件要求。
- reference_generation保存本任务胜出的choice/specificity/effective_choice，choice与effective_choice相同。项目/批次覆盖选择过程仍由后续路由负责，当前不实现设置合并引擎。
- 安装容差允许null，相关精确passed要求已知尺度、观测锚点及容差存在。检查方法必须与C2一致。未计算实际距离或判断模型好坏。
- 变换明确from/to、4×4行数组、列向量、仿射且可逆。normalization记录的是已经完成的转换，already_applied必须true；不执行转换，也不能检测Blender中实际是否重复转换。
- 引用使用项目包相对路径（正斜杠）或`resource:ID`。拒绝绝对路径、URL、父目录跳转、反斜杠及编码路径。仅检查引用语法，不验证文件存在、哈希真假或符号链接目标；以后真正读取时仍需在批准资源根内解析。
- 同一份C3对应一个资产版本，可有多个实例。checks绑定规划和资产版本；任务、实例、产物派生版本须与当前输入一致。尚不实现跨回收记录去重、历史更新或变换修改后检查失效传播。

Schema使用标准JSON Schema Draft 2020-12；common仅复用三份契约实际使用的Measure、frame、anchor、变换等定义，不引入元数据注册平台。

## 验收与实际边界

本地命令行完整合成包验证通过；unittest共10个测试方法通过，其中包含31组一般拒绝输入和8组变换/实例拒绝输入的子测试。
正例覆盖只有照片、只有尺寸、空输入规划、合法零偏移、三种非混合生产路径、开启生图后人工交接、保留未检查项的组装草稿。
反例覆盖未知尺寸填零、错误单位/身份/版本、绝对及越界引用、生成图冒充测量、关闭生图却称已生成、缺少安装几何却称passed、退化/非有限矩阵、重复实例以及命令行无效JSON。
另验证从临时工作目录运行，测试输入和产物仅使用合成内容。

这些是契约测试，不是P0-A全部20场景的运行时实现。以下仍未实现：文件读回与内容哈希核验、实际几何和安装测量、座高保护的数值判定、图像一致性识别、历史版本失效传播、编辑请求重放/冲突事务、资产生成/导入、Skill入口、Web和动画。
合成实例中的全零sha256只用于展示合法字段形状，文件并不存在；valid不意味着资产收到或证据真实。normalization/observed/checked等声明真实性仍需后续执行工具验证。

## 依赖同步与停止点

同步AGENTS、CONSTITUTION、实施规划和C1/C2/C3状态入口。原P0-A示例保留为历史非完整片段，完整0.1实例以assets/examples为准。
旧test/outputs、用户原图/CAD/模型内容未改。新增Python缓存忽略规则。没有初始化Git、推送、安装Skill或创建项目memory；Git/CI为N/A。
下一批建议P1-A：简短Skill入口与部分输入路由。须另行批准；G0仍独立。

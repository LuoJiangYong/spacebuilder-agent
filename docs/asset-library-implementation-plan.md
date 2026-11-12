# 分类模型素材库实施方案

2026-11-11根据用户要求核对来源和具体候选。首期计划在工作台“资产盘点”增加分类素材入口，从当前房间和资产任务进入“复用已有模型”。选择条目后查看尺寸、格式、授权和本地状态，再决定获取、导入或试摆。入口同时容纳项目已回收资产、用户自带模型和已核来源的公共候选。

## 来源与使用范围

|来源|核到的家具家居素材|适合的接入方式|
|---|---|---|
|Poly Haven|逐模型页面标注 CC0，含桌几、座椅、沙发、收纳、灯具、摆件、绿植。官方许可页允许商用、修改和分发，无强制署名。|首选预设，保留作者、原页和许可。先从用户选择的 Blend 文件验证导入。以后接 API 时显示 Poly Haven 来源并遵循 API 条款。[资产许可](https://polyhaven.com/license) · [API 与使用条件](https://polyhaven.com/our-api)|
|Quaternius|Ultimate Furniture Pack 有 20 款低模家居，含床、椅、桌等，页面标注 CC0，提供 Blend、FBX、OBJ。|床和低模占位的备选源。实际选择时登记具体文件、尺寸与细节级别。[家具包](https://quaternius.com/packs/ultimatefurniture.html)|
|NVIDIA SimReady Assets|英伟达发布在 Hugging Face 的 OpenUSD 数据集标注 CC BY 4.0。官方目录列有布艺办公椅，数据集页面也列有工作台。|放入“需署名”来源。采用时锁定具体版本、依赖、署名和转换说明，再查 Blender 的材质与几何回读。[数据集与许可](https://huggingface.co/datasets/nvidia/simready-assets) · [官方精选目录](https://huggingface.co/spaces/nvidia/simready-central/blob/main/services/explorer/dist/featured.json)|
|NVIDIA Omniverse 资源包|Residential Assets Pack 有 507 件 OpenUSD 家居及配件。SimReady Furniture & Misc 有 202 件，含桌椅、橱柜、货架和厨房物件。官方页允许在工作中使用，独立再分发和随包交付的具体授权仍待核。|保留目录链接，按实际所选包/文件核条款。住宅样例可依赖 USD 引用、MDL 材质和烘焙纹理，导入需检查依赖及材质回读。[官方资源包](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/downloadable_packs.html) · [住宅样例目录结构](https://docs.omniverse.nvidia.com/usd/latest/usd_content_samples/res_lobby.html)|
|Epic Fab / Unreal Engine 生态|Next Level 3D 的 Free Furniture Pack 页面列出 37 款家具，标价免费，提供 Unreal Engine 格式。Fab Standard 允许商用、改造和兼容工具使用，允许随项目按条款分发，限制模型单独再分发。历史标为 UE-Only 的资产适用其取得时的 Epic 条款。|作为用户按条款获取的外部来源。记录具体资产许可、取得方式和实际可导出格式。目录中若有 CC BY 独立模型，按该模型的实际许可处理。[家具包](https://www.fab.com/listings/baece383-bc75-4de8-971d-25110a169a36?lang=en) · [Fab Standard EULA](https://www.fab.com/eula) · [Epic 内容许可](https://www.unrealengine.com/eula/content)|

素材卡独立显示价格、许可、使用范围和技术状态。按 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 和 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 分别呈现许可。CC BY 交付记录署名、来源、许可链接和修改说明。平台网页素材、品牌图标、预览图等依各自条款，首期可用有权使用的本地渲染做缩略图。

## 首期预设候选

每行指向具体模型或明确的候选包。本表先冻结选型和来源，取得文件后的版本、哈希、依赖及导入结果再登记。

|一级分类 / 子类|预设模型或包|授权与用途|
|---|---|---|
|桌几 / 边几|Poly Haven [Side Table 01](https://polyhaven.com/a/side_table_01)|CC0，木质双层边几，可试摆客厅或卧室|
|座椅 / 餐椅|Poly Haven [Dining Chair 02](https://polyhaven.com/a/dining_chair_02)|CC0，用于餐桌周边的单件复用|
|座椅 / 沙发|Poly Haven [Sofa 01](https://polyhaven.com/a/Sofa_01)|CC0，古典木框软包沙发，客厅候选|
|收纳 / 矮柜|Poly Haven [Modern Wooden Cabinet](https://polyhaven.com/a/modern_wooden_cabinet)|CC0，玄关或客厅候选|
|灯具 / 台灯|Poly Haven [Desk Lamp Arm 01](https://polyhaven.com/a/desk_lamp_arm_01)|CC0，夹装式，安装方式单独核对|
|摆件 / 花器|Poly Haven [Antique Ceramic Vase 01](https://polyhaven.com/a/antique_ceramic_vase_01)|CC0，台面摆件|
|绿植 / 盆栽|Poly Haven [Potted Plant 01](https://polyhaven.com/a/potted_plant_01)|CC0，带盆绿植，可用作点景|
|床具 / 低模床|Quaternius [Ultimate Furniture Pack](https://quaternius.com/packs/ultimatefurniture.html)|CC0，包级候选，导入时选并登记具体床模型|
|座椅 / 办公椅|NVIDIA `chair_office_fabric_manager_a01`，[官方精选目录](https://huggingface.co/spaces/nvidia/simready-central/blob/main/services/explorer/dist/featured.json)|数据集 CC BY 4.0，办公家具候选，锁定实际 USD 版本后登记依赖和署名|
|桌几 / 工作台|NVIDIA `furniture_workbench_standard_e01`，[数据集索引](https://huggingface.co/datasets/nvidia/simready-assets)|数据集 CC BY 4.0，工作间候选，依赖和几何待验|
|座椅 / 木椅|Fab [A Bunker Chair, 1920s](https://www.fab.com/listings/96f521c5-ef45-41c3-b50c-f79fc9d743e6?lang=en)|发布者标题声明 CC BY 4.0，页面列 FBX/GLB 等。取得文件后核授权凭证和署名，当前只作来源候选|

## 工作台与工程交接

1. 在“资产盘点”按类目、房间、风格、格式、是否本地可用和许可条件筛选。默认推荐同类、尺寸接近且授权与当前用途相符的素材。展示来源所报尺寸与实测包围盒各自的依据。
2. 候选有稳定目录 ID、原页/发布者、上游 ID/版本、许可证据和核对日期。取得后补模型/纹理依赖的哈希、单位、轴向、原点、安装面、材质及可编辑能力。项目只引用选中的本地版本，目录更新、文件缺失或授权证据变化时提示核对。
3. 首期复用已实现的 F2-B `existing_asset` 与 Blend/GLB 文件入口。卡片从“来源已登记”“本地已取得”“回收已检查”走到“当前任务已试摆”，分别由证据驱动。C2 冻结所选文件和任务规格，C3 保留资产版本、导入变换、检查与实例。重复采用同一模型时保留一个资产版本和各自实例身份。
4. 资产检查先读模型和依赖，核尺寸、单位、朝向、材质与原生编辑能力，再按房间、地面/墙面/台面支撑关系做试摆。USD/FBX 有真实转换与回读后才能进入现有复用入口，保留原文件与转换记录。涉及交付时，将许可与署名随实际产物回读。
5. 第三方生成服务回收的模型也可作为项目资产，记录供应商任务、产物授权和实际 C3。它们与公共目录共享分类和检查入口，各自沿用原有的生产/复用路径。

## 实施落位与验收

建议把素材入口接在 F2-B/W2 的“复用已有模型”，与后续 F2-D/W5 的回收和交付证据一起验收。先用一件 Poly Haven Blend 验证分类检索、授权卡、选择→既有复用→C3→新副本试摆→重开，再用一件带署名的 SimReady USD 验证依赖、转换和署名传递。Fab 的免费候选先验证链接、授权提示和手动取得后回收。版本变化、缺少纹理/授权、格式暂不支持时仍可浏览其他候选，既有采用继续指向所选版本。

当前完成来源调查、模型选型和实施规划。模型文件、下载适配与分类界面留到该功能实施批次。步骤9继续验证选定的第三方 3D 生成服务与 C3 回收。

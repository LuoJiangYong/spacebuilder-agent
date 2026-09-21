# 房地产户型建模 Agent
## 总体规划、系统架构与技术方案 V0.1

---

# 01. 项目定义

房地产户型建模 Agent 是一套以多模态大模型作为空间推理与任务编排中枢，将二维房地产资料自动转化为结构化三维空间资产的 AI 原生生产系统。

系统不是简单实现：

> 户型图 → Blender 模型

而是构建：

> **房地产二维资料 → Spatial Scene Graph → 参数化建筑空间 → AI 生成三维资产 → Blender 标准场景 → Web 交互空间 / 动画 / 渲染 / 下游三维应用**

其核心目标是让 AI 建模结果同时满足：

- 空间结构基本准确
- 几何关系可追踪
- 参数可修改
- 资产可替换
- 模型可继续人工编辑
- 可用于 Blender 高质量渲染
- 可用于 WebGL / Three.js 实时浏览
- 可用于漫游动画
- 可用于结构爆炸
- 可支持 AI 二次修改
- 可逐步形成房地产专用三维资产体系

因此系统本质上可以定义为：

> **AI Spatial Compiler + Real Estate 3D Agent System**

---

# 02. 核心产品目标

第一阶段重点解决住宅户型。

输入可以包括：

- 户型图 JPG / PNG
- 销售户型图
- PDF
- CAD 导出图片
- 室内效果图
- 样板间照片
- 装修参考图
- 用户补充文字要求

系统最终输出：

### Blender Production Scene

包含：

- 墙体
- 地面
- 顶板
- 门窗
- 梁柱
- 固定柜体
- 家具
- 灯具
- 洁具
- 电器
- 装饰物
- 材质
- 灯光
- 摄像机
- 动画

### Real-time Scene

输出：

- GLB / glTF
- Scene JSON
- Asset Manifest
- Material Manifest
- Camera Path
- Lighting Profile

用于 Three.js / WebGL。

### Interactive Experience

支持：

- 日景
- 黄昏
- 夜景
- 第一人称漫游
- 轨道浏览
- 房间视角切换
- 爆炸模式
- 隐藏墙体
- 家具替换
- 材质替换
- 资产移动
- 空间标注

### Video Output

支持：

- 自动漫游
- 房间展示动画
- 日夜切换
- 爆炸动画
- 建筑生成动画
- 摄像机轨迹动画

---

# 03. 系统设计原则

整个系统必须遵守五个原则。

## 3.1 数据优先，而不是 Mesh 优先

AI 不应该直接把“模型 Mesh”作为唯一真值。

真正的核心资产应该是：

> Spatial Scene Graph

Mesh 只是 Scene Graph 的一种表达。

## 3.2 参数化优先

只要属于规则性建筑构件，就尽量避免生成式建模。

例如：

- 墙
- 门
- 窗
- 柜体
- 踢脚线
- 吊顶
- 灯槽
- 台面

优先采用：

- Blender Geometry Nodes
- Blender Python
- 参数化 Asset

## 3.3 生成式模型只处理“复杂自由形态”

生成式 3D 更适合：

- 沙发
- 单椅
- 灯具
- 装饰品
- 雕塑
- 特殊家具
- 艺术造型

而不是墙体、门窗等需要高精度控制的对象。

## 3.4 AI 不直接依赖 Blender UI

尽量避免：

> AI 看屏幕 → 操作鼠标 → 修改模型

核心操作应该通过：

- Blender Python API
- Geometry Nodes
- Scene JSON
- Command DSL

完成。

## 3.5 所有模块围绕统一 Scene Schema 工作

GPT、Blender、Three.js、3D Model、Web Editor 不直接互相绑定。

统一通过：

> Scene Graph / JSON / Asset Manifest

进行通信。

---

# 04. 总体系统架构

```text
                  房地产资料输入
                        │
          ┌─────────────┴─────────────┐
          │                           │
       户型图                       参考图
     CAD / PDF                   效果图 / 照片
          │                           │
          └─────────────┬─────────────┘
                        ↓
               Multimodal Spatial Agent
                        │
                        ↓
              Floorplan Understanding
                        │
                        ↓
                Constraint Solver
                        │
                        ↓
                Spatial Scene Graph
                    House Graph
                        │
        ┌───────────────┼────────────────┐
        │               │                │
        ↓               ↓                ↓
 Architecture Agent  Asset Planner   Material Agent
        │               │                │
        ↓               ↓                ↓
 Geometry Nodes    Reference Pack     Shader Spec
 Blender Python      Generator
        │               │
        │               ↓
        │          Image Generation
        │               ↓
        │        3D Asset Generation
        │               ↓
        │           Asset QA Agent
        │               │
        └───────────────┬┘
                        ↓
                 Blender Composer
                        ↓
               Canonical 3D Scene
                        │
        ┌───────────────┼────────────────┐
        ↓               ↓                ↓
   Scene Editor    Three.js Runtime    Renderer
        │               │                │
        ↓               ↓                ↓
     JSON修改       Interactive Web     Video
        │
        ↓
      GPT Agent
        │
        ↓
    Blender Update
```

---

# 05. 核心中间层：Spatial Scene Graph

Spatial Scene Graph 是系统最重要的数据资产。

建议内部暂定名称：

> **House Graph**

它描述的是：

> “这个住宅是什么”

而不是：

> “Blender 当前有哪些 Mesh”。

---

# 06. House Graph 定义

House Graph 需要至少包含九类信息。

| 模块 | 内容 |
|---|---|
| Project | 项目基本信息 |
| Coordinate | 单位、坐标系统 |
| Spaces | 房间 |
| Architecture | 墙、梁、柱、楼板 |
| Openings | 门、窗、洞口 |
| Fixed Assets | 柜体、厨房、卫浴 |
| Assets | 家具、灯具、电器 |
| Materials | 材质 |
| Cameras / Lighting | 摄像机和灯光 |

示例：

```json
{
  "project": {
    "id": "apt_001",
    "unit": "mm",
    "floor_height": 3000,
    "ceiling_height": 2800
  },

  "spaces": [
    {
      "id": "living_room",
      "type": "living_room",
      "polygon": [
        [0, 0],
        [5200, 0],
        [5200, 4600],
        [0, 4600]
      ]
    }
  ],

  "walls": [
    {
      "id": "wall_001",
      "start": [0, 0],
      "end": [5200, 0],
      "height": 3000,
      "thickness": 200
    }
  ]
}
```

---

# 07. Agent 系统定义

整个系统建议采用多 Agent 架构。

核心不是让很多 Agent 自由聊天，而是每个 Agent 有明确边界。

## 7.1 Orchestrator Agent

### 定义

整个建模系统的总调度 Agent。

### 职责

判断：

- 当前任务进行到哪一步
- 哪个 Agent 应该执行
- 哪些信息不足
- 是否需要重新生成
- 是否需要人工确认

### 输入

```text
Project State
House Graph
QA Report
User Request
```

### 输出

```text
Next Action
Agent Task
Priority
Dependency
```

## 7.2 Floorplan Understanding Agent

### 定义

负责二维户型图空间语义理解。

### 识别内容

- 外墙
- 内墙
- 门
- 窗
- 房间
- 柜体
- 洁具
- 家具符号
- 尺寸标注
- 房间文字
- 朝向
- 标尺

### 输出

不是 Mesh。

而是：

```text
Floorplan Draft Graph
```

同时每个元素带：

```text
confidence
source
evidence
```

例如：

```json
{
  "id": "wall_04",
  "confidence": 0.96,
  "source": "floorplan"
}
```

## 7.3 Spatial Constraint Agent

这是户型建模准确度的关键模块。

### 定义

通过尺寸标注、空间拓扑和几何关系修正视觉识别误差。

例如识别：

```text
卧室宽度 = 3600mm
客厅宽度 = 4200mm
门宽 = 900mm
```

系统建立约束：

```text
WallA.length = 4200
Door.width = 900
Bedroom.width = 3600
```

然后反推出正确平面几何。

因此整体流程不是单纯：

```text
Image → Vision → Geometry
```

而是：

```text
Vision
+
OCR
+
Geometry Detection
+
Constraint Solving
+
Spatial Reasoning
```

## 7.4 Architecture Agent

### 定义

负责建筑主体结构。

包括：

- Wall
- Floor
- Ceiling
- Beam
- Column
- Door
- Window
- Opening
- Skirting

优先策略：

> Parametric First

主要通过：

```text
House Graph
↓
Blender Python
↓
Geometry Nodes
```

完成。

## 7.5 Room Agent

建议为不同房间增加领域 Agent。

例如：

```text
Living Room Agent
Bedroom Agent
Kitchen Agent
Bathroom Agent
Dining Room Agent
Balcony Agent
```

原因是不同空间的规则差异巨大。

例如 Kitchen Agent 需要理解：

- 地柜
- 吊柜
- 台面
- 水槽
- 烟机
- 冰箱
- 洗碗机
- 操作动线

Bathroom Agent：

- 马桶
- 台盆
- 淋浴
- 浴缸
- 玻璃隔断
- 壁龛
- 地漏

## 7.6 Asset Planner Agent

### 定义

分析场景中的所有物件，并决定采用什么建模策略。

策略分成：

```text
PARAMETRIC
LIBRARY
AI_3D
PROCEDURAL
IGNORE
```

例如：

| 资产 | 方法 |
|---|---|
| 墙 | PARAMETRIC |
| 柜体 | PARAMETRIC |
| 沙发 | AI_3D |
| 茶几 | LIBRARY / AI_3D |
| 射灯 | LIBRARY |
| 小书本 | IGNORE / LIBRARY |

---

# 08. Asset Priority System

建议把资产分三级。

## A 级

视觉核心资产。

例如：

- 主沙发
- 餐桌
- 主床
- 主灯
- 特色单椅
- 标志性家具

使用：

> Full Reference Pack + AI 3D

## B 级

重要但可标准化。

例如：

- 床头柜
- 边几
- 落地灯
- 常规餐椅

使用：

> Simplified Reference Pack / Library

## C 级

视觉影响很低。

例如：

- 书
- 小摆件
- 小花器
- 杂物

使用：

> Asset Library / Procedural Scatter

---

# 09. Asset Reference Pack Agent

这是复杂资产生成流程中非常关键的一层。

复杂资产不应该直接：

```text
Text
↓
3D Model
```

而应该：

```text
Asset Spec
↓
Reference Pack
↓
3D Model
```

---

# 10. Reference Pack 标准

一个 A 级资产建议包含：

```text
Hero View
Front View
Side View
Top View
Back View（必要时）

Dimension Sheet
Material Sheet
Part Breakdown
Context View

Asset Spec JSON
3D Prompt
Negative Prompt
```

---

# 11. Hero View

作用：

> 锁定设计语言。

重点确定：

- 整体比例
- 风格
- 材质
- 曲面语言
- 软硬关系
- 设计特征

这是整个资产的：

> Anchor Design

后续图片都必须继承 Hero View。

---

# 12. Orthographic View

包括：

```text
Front
Side
Top
Back
```

用途不是追求艺术性。

而是：

> 给 3D 模型明确几何轮廓。

要求：

- 干净背景
- 最小透视
- 轮廓明确
- 设计一致

---

# 13. Dimension Sheet

尺寸不能交给生图模型自行判断。

尺寸来源必须是：

```text
户型尺寸
标准家具尺寸
Spatial Constraint
用户指定
空间摆放约束
```

例如：

```json
{
  "width": 2800,
  "depth": 980,
  "height": 780,
  "seat_height": 420
}
```

生图模型只负责：

> 将这些确定数据视觉化。

---

# 14. Material Sheet

定义资产的：

```text
Material Type
Color
Roughness
Metalness
Texture Scale
Surface Detail
```

例如：

```json
{
  "material": "woven_fabric",
  "color": "#EAE5DD",
  "roughness": 0.72,
  "metallic": 0
}
```

可以同时生成微距材质参考图。

---

# 15. Part Breakdown

对于复杂资产，拆解成结构部件。

例如沙发：

```text
Sofa
├ Base
├ Seat Cushion
├ Backrest
├ Armrest
└ Legs
```

灯具：

```text
Lamp
├ Base
├ Support
├ Shade
├ Light Source
└ Cable
```

这一步可以显著提高 3D 结构正确率。

---

# 16. Asset Spec

每一个 AI 资产都应该拥有一份标准数据。

例如：

```json
{
  "asset_id": "sofa_001",

  "category": "sofa",

  "room": "living_room",

  "dimensions_mm": {
    "width": 2800,
    "depth": 980,
    "height": 780
  },

  "origin": "bottom_center",

  "forward_axis": "-Y",

  "materials": [
    "woven_fabric",
    "dark_metal"
  ],

  "generation": {
    "method": "AI_3D",
    "quality": "high"
  }
}
```

---

# 17. 3D Asset Generation Agent

输入：

```text
Reference Pack
+
Asset Spec
+
3D Prompt
```

输出：

```text
GLB
Texture
Metadata
Thumbnail
```

建议所有生成资产统一：

```text
Coordinate
Scale
Pivot
Naming
Material
LOD
```

否则无法自动集成。

---

# 18. 3D Asset QA Agent

生成的 GLB 不能直接进入项目。

必须经过 QA。

检查：

### Geometry

- Bounding Box
- Scale
- Polygon
- Normals
- Non-manifold
- Intersections

### Transform

- Origin
- Pivot
- Rotation
- Forward Axis
- Floor Contact

### Material

- PBR
- Texture
- UV
- Resolution
- Missing Map

### Semantic

对比 Reference Pack：

- 比例是否一致
- 部件是否缺失
- 材质是否一致
- 外形是否偏差过大

---

# 19. Blender Agent

Blender Agent 是三维生产环境的执行 Agent。

它不承担主要空间推理。

主要职责：

```text
Create
Import
Place
Modify
Organize
Material
Light
Camera
Export
Render
```

所有任务尽量通过：

> Blender Python API

执行。

---

# 20. Blender Collection 标准

建议场景固定结构：

```text
PROJECT
│
├── ARCHITECTURE
│   ├── WALL
│   ├── FLOOR
│   ├── CEILING
│   ├── DOOR
│   └── WINDOW
│
├── FIXED_FURNITURE
│
├── FURNITURE
│
├── LIGHTING_FIXTURE
│
├── APPLIANCE
│
├── DECORATION
│
├── ENVIRONMENT
│
├── LIGHT
│
└── CAMERA
```

---

# 21. Blender Object Metadata

每个 Object 必须包含 metadata。

例如：

```text
asset_id
category
room_id
editable
source
generation_method
lod
```

这样 GPT 可以理解：

> “把客厅主沙发向电视墙方向移动 300mm”

而不是搜索：

```text
Cube.037
```

---

# 22. Geometry Nodes Library

建议早期建立房地产专用 Geometry Nodes Library。

优先开发：

### Architecture

```text
Wall Generator
Door Generator
Window Generator
Floor Generator
Ceiling Generator
Baseboard Generator
```

### Interior

```text
Cabinet Generator
Kitchen Generator
Wardrobe Generator
Shelf Generator
Curtain Generator
Light Strip Generator
```

这些 Node Group 对外暴露：

```text
Width
Height
Depth
Thickness
Material
Module Count
```

---

# 23. Shader Node Library

同时建立标准 Shader Library。

例如：

```text
Paint
Wood
Stone
Marble
Metal
Glass
Fabric
Leather
Ceramic
Plastic
```

每个材质保持参数化。

例如 Stone：

```text
Base Color
Texture Scale
Roughness
Normal Strength
Vein Intensity
```

---

# 24. Scene Composer Agent

完成：

> 参数化建筑 + AI Asset + Library Asset

之后需要一个 Scene Composer。

负责：

- 导入
- 自动 Scale
- 自动 Pivot
- 自动摆放
- 碰撞检查
- 对齐
- 归类
- 材质链接
- LOD
- Collection

最终输出：

> Canonical Blender Scene

---

# 25. Placement System

家具摆放不能只有坐标。

需要同时支持：

### Absolute

```json
{
  "position": [2300, 1800, 0]
}
```

### Relative

```text
靠墙
居中
面对电视墙
距墙 300mm
```

### Constraint

例如：

```text
sofa.center_x = living_room.center_x
sofa.distance_to_wall >= 300
```

这样 AI 调整会更加稳定。

---

# 26. Scene Operation DSL

用户或者 Agent 修改空间时，不建议直接修改复杂 JSON。

可以增加一个 Operation Layer：

```json
{
  "operations": [
    {
      "op": "move",
      "target": "sofa_01",
      "delta": [0, -300, 0]
    },

    {
      "op": "align",
      "target": "coffee_table_01",
      "reference": "sofa_01",
      "mode": "center_x"
    }
  ]
}
```

Operation 可以包括：

```text
MOVE
ROTATE
SCALE
DELETE
ADD
REPLACE
ALIGN
DISTRIBUTE
MATERIAL
VISIBILITY
PARAMETER
```

---

# 27. 三维资产编辑器

Codex 可以负责开发一个独立 Web Scene Editor。

它不应该复制 Blender。

定位应该是：

> **AI Real Estate Scene Editor**

核心用途是：

> 快速修改空间和资产，而不是专业建模。

---

# 28. Scene Editor UI

建议布局：

```text
┌───────────────────────────────────────┐
│ Toolbar                               │
├──────────────┬────────────────────────┤
│              │                        │
│ Scene Tree   │      3D Viewport       │
│              │                        │
│ Living Room  │                        │
│ ├ Sofa       │                        │
│ ├ Table      │                        │
│ └ Lamp       │                        │
│              │                        │
├──────────────┴───────────────┬────────┤
│ AI Command                   │Inspector│
└──────────────────────────────┴────────┘
```

---

# 29. Scene Editor 功能

第一阶段：

```text
选择
移动
旋转
缩放
删除
复制
隐藏
替换
```

第二阶段：

```text
资产库
材质切换
房间切换
灯光切换
Camera
```

第三阶段：

> Natural Language Editing

例如：

> 沙发再远离电视墙一点，茶几重新居中。

GPT 输出 Scene Operation：

```json
{
  "operations": [
    {
      "op": "move",
      "target": "sofa_01",
      "delta": [0, -250, 0]
    }
  ]
}
```

---

# 30. Three.js Runtime

实时 Web 体验与 Blender Production Scene 是两种不同 Runtime。

Three.js Runtime 负责：

```text
实时浏览
交互
漫游
展示
营销
```

而 Blender 负责：

```text
编辑
高级材质
高质量渲染
动画生产
```

两端共享 Scene Graph。

---

# 31. Web Runtime 功能

基础：

- Orbit
- Zoom
- Pan
- First Person

空间功能：

- Room Focus
- Hide Wall
- Cutaway
- X-Ray

资产：

- Select
- Highlight
- Replace
- Material Variant

展示：

- Annotation
- Hotspot
- Floorplan Mini Map

---

# 32. Lighting Profile

日景、黄昏、夜景不能简单定义成三套模型。

应该定义：

> Lighting Profile

例如：

```json
{
  "profile": "sunset",

  "sun": {
    "elevation": 7,
    "azimuth": 225,
    "intensity": 1.2
  },

  "environment": 0.35,

  "interior_light": 0.65,

  "temperature": 3800
}
```

支持：

```text
DAY
SUNSET
NIGHT
CLOUDY
```

---

# 33. Look Profile

进一步增加：

> Look Profile

控制：

```text
Exposure
Contrast
Temperature
Bloom
Tone Mapping
Reflection
Shadow
```

例如：

```text
Luxury Day
Warm Sunset
Luxury Night
Marketing Bright
Architectural Neutral
```

---

# 34. 爆炸系统

爆炸动画不应该人工逐个制作。

Scene Graph 本身需要拥有层级。

例如：

```text
Apartment
├ Architecture
├ Fixed Furniture
├ Furniture
├ Lighting
└ Decoration
```

甚至：

```text
Building
→ Floor
→ Apartment
→ Room
→ Asset
```

因此系统可以自动：

```text
Building Explode
Floor Explode
Room Explode
Furniture Explode
```

---

# 35. Camera System

摄像机也应该数据化。

例如：

```json
{
  "camera_path": "living_room_tour",

  "keyframes": [
    {
      "position": [1, 2, 1.6],
      "lookAt": [4, 2, 1.4],
      "duration": 4
    }
  ]
}
```

同一份 Camera Path：

可以用于：

```text
Three.js
Blender
Animation
Video
```

---

# 36. 自动漫游 Agent

Camera Agent 根据空间自动判断：

```text
入口
客厅
餐厅
主卧
次卧
卫生间
阳台
```

自动生成 Camera Path。

并考虑：

- 碰撞
- 镜头高度
- 镜头速度
- 转弯
- 门洞
- 视觉重点

---

# 37. Animation System

至少支持：

### Walkthrough

```text
入口
→ 客厅
→ 餐厅
→ 主卧
```

### Exploded View

```text
Architecture
→ Furniture
→ Ceiling
```

### Build Animation

```text
Floor
→ Wall
→ Door
→ Furniture
```

### Day Transition

```text
Day
→ Sunset
→ Night
```

---

# 38. Canonical Scene 输出标准

每个项目最终建议保存：

```text
project/
│
├── project.json
│
├── house_graph.json
│
├── scene_operations.json
│
├── materials.json
│
├── camera.json
│
├── lighting.json
│
├── assets/
│
├── references/
│
├── textures/
│
├── blender/
│   └── project.blend
│
└── web/
    └── scene.glb
```

---

# 39. AI 状态管理

Agent 系统必须知道项目当前处于什么状态。

建议定义：

```text
INIT
PLAN_PARSED
PLAN_VALIDATED
ARCH_GENERATED
ASSET_PLANNED
ASSET_GENERATING
ASSET_VALIDATED
SCENE_COMPOSED
SCENE_VALIDATED
WEB_EXPORTED
FINAL
```

避免 Agent 重复执行或覆盖结果。

---

# 40. Confidence System

AI 不应该把所有判断都当作确定事实。

每个识别结果建议带：

```json
{
  "value": 4200,
  "confidence": 0.97,
  "source": "dimension_text"
}
```

例如：

```text
> 0.9
自动执行

0.7–0.9
执行但进入 QA

< 0.7
优先寻求其他证据
```

未来也可以向用户显示：

> 这个墙厚度为 AI 推测。

---

# 41. Human-in-the-loop

系统的目标不是完全消除人工。

而是：

> 把人工从“建模劳动”转化为“决策和调整”。

用户应该重点确认：

- 户型拓扑
- 尺寸异常
- 风格方向
- A 级资产
- 最终空间布局

其他步骤尽量自动执行。

---

# 42. 建议技术栈

## AI Layer

```text
Frontier Multimodal Reasoning Model
Vision
Image Generation
3D Generation
Embedding / Retrieval
```

其中 GPT-6 可以作为目标核心推理模型；工程设计上不应与某一个具体模型版本强耦合。

## Backend

建议：

```text
Python
FastAPI
Pydantic
PostgreSQL
Redis
Object Storage
```

## Blender

```text
Blender Python API
Geometry Nodes
Shader Nodes
Cycles
Eevee
```

## Web Editor

```text
React
TypeScript
Three.js
React Three Fiber
TransformControls
```

## Runtime

```text
Three.js
WebGL
WebGPU progressively
glTF / GLB
```

---

# 43. Asset Library

长期来看，系统应该逐渐减少 AI 从零生成。

形成房地产专用资产库：

```text
Furniture
Kitchen
Bathroom
Lighting
Appliance
Decoration
Material
```

每个资产包含：

```text
GLB
Blend
Thumbnail
Metadata
Style Tag
Dimensions
Material
LOD
```

Asset Planner 优先顺序应该逐渐变成：

```text
Existing Asset
↓
Parametric Asset
↓
AI Generated Asset
```

这样速度和质量都会越来越高。

---

# 44. 房地产 Knowledge Layer

未来还可以建立房地产空间知识库。

例如：

```text
常见门尺寸
常见床尺寸
厨房尺度
卫浴尺度
家具人体工学
住宅动线
常见户型
空间关系
```

这会显著提升 Spatial Constraint Agent 的能力。

---

# 45. QA 系统

建议设计五层 QA。

## QA 1

Floorplan QA

检查：

- 房间闭合
- 墙体连续
- 门窗关系
- 尺寸冲突

## QA 2

Architecture QA

检查：

- 墙体穿插
- Floor 高度
- 门窗位置

## QA 3

Asset QA

检查：

- Scale
- Bounding Box
- Material
- Polygon

## QA 4

Scene QA

检查：

- 家具碰撞
- 穿墙
- 悬空
- 动线冲突

## QA 5

Export QA

检查：

- GLB
- Texture
- Material
- Performance

---

# 46. 性能等级

针对不同输出定义不同资产等级。

### Production

用于 Blender：

```text
High Polygon
High Texture
Cycles
```

### Realtime High

用于桌面 Web：

```text
Medium Polygon
2K Texture
LOD
```

### Realtime Lite

用于移动端：

```text
Low Polygon
1K Texture
Aggressive LOD
```

因此一个资产可以具有：

```text
LOD0
LOD1
LOD2
LOD3
```

---

# 47. V0.1 MVP

第一阶段不要追求复杂豪宅。

推荐使用：

> 标准 2 房住宅户型。

输入：

```text
1 张带尺寸户型图
```

目标输出：

```text
Wall
Floor
Ceiling
Door
Window
Basic Furniture
```

核心验证：

> 户型图 → House Graph → Blender

必须稳定成立。

---

# 48. V0.2

加入：

```text
Asset Planner
Reference Pack
Image Generation
AI 3D
Asset QA
```

验证：

> 一张户型图是否可以自动得到完整基础室内空间。

---

# 49. V0.3

增加：

> Web Scene Editor

支持：

```text
Select
Move
Rotate
Delete
Replace
Export JSON
```

验证关键闭环：

```text
Web 编辑
↓
JSON
↓
GPT
↓
Blender 更新
```

---

# 50. V0.4

增加：

```text
Three.js Viewer
Day / Sunset / Night
Walkthrough
Explode
Room Focus
```

形成一个完整房地产交互展示 Demo。

---

# 51. V0.5

增加：

```text
Camera Agent
Animation Agent
Render Agent
```

最终自动输出：

```text
Web Experience
+
Walkthrough Video
+
Still Rendering
```

---

# 52. V1.0

形成真正的：

> Real Estate Spatial Agent

支持：

```text
Plan
CAD
Image
PDF
Reference Image
```

并支持：

```text
Structure
Interior
Furniture
Materials
Lighting
Camera
Animation
Realtime
```

---

# 53. 第一阶段最应该验证的技术问题

不要首先追求视觉质量。

先验证五件事情：

### ① House Graph 是否稳定

这是系统基础。

### ② Blender 是否完全可以由数据重建

做到：

```text
Delete Blender Scene
↓
Load JSON
↓
重新生成
```

仍然成立。

### ③ Geometry Nodes 是否足够参数化

人工可以继续调整。

### ④ AI Asset 是否可以可靠回装

Scale、Pivot、材质不能失控。

### ⑤ Web Editor 修改能否返回 Blender

这是整个 AI-native 工作流是否成立的关键。

---

# 54. 产品护城河

真正的长期壁垒不会只是：

> 能调用 GPT + Blender。

而应该形成以下资产。

### Spatial Schema

房地产专用空间数据模型。

### Constraint Engine

二维图纸 → 三维空间约束求解。

### Geometry Node Library

房地产参数化构件系统。

### Asset Library

房地产专业资产库。

### Spatial Knowledge

空间尺度和场景规则。

### Agent Workflow

房地产场景专业 Agent 编排。

### Scene Editor

AI 原生三维编辑交互。

---

# 55. 最终产品形态

长期可以形成五层产品。

```text
                Spatial Intelligence
                       │
                  House Graph
                       │
            ┌──────────┴──────────┐
            │                     │
      Production Engine       Runtime Engine
            │                     │
         Blender              Three.js
            │                     │
      Rendering / Video      Interactive Web
            │                     │
            └──────────┬──────────┘
                       │
                   AI Editor
```

最终用户感知到的不是 Blender、Three.js 或 3D Generator。

而是：

> 上传一张房地产户型图。

系统自动理解空间、搭建建筑结构、创建或匹配家具资产、生成完整三维住宅。

用户可以继续说：

> “把客厅改得更现代。”

> “餐桌换成圆桌。”

> “主卧床再往窗边移动 300mm。”

> “切换成黄昏。”

> “生成一条从玄关进入客厅再进入主卧的 30 秒漫游。”

系统在背后自动完成：

```text
Spatial Reasoning
→ Scene Operation
→ Blender
→ Assets
→ Material
→ Lighting
→ Camera
→ Three.js
→ Video
```

---

# 56. 一句话定义

这套系统最终不是：

> “AI 自动做一个 Blender 户型。”

而是：

> **一个能够理解、构建、编辑、生成并发布房地产三维空间的 Spatial Agent Operating System。**

其最重要的核心资产依次是：

```text
1. House Graph
2. Spatial Constraint Engine
3. Parametric Architecture System
4. Asset Reference Pack System
5. 3D Asset Pipeline
6. Blender Production Runtime
7. AI Scene Editor
8. Three.js Interactive Runtime
9. Camera / Lighting / Animation System
10. Real Estate Spatial Knowledge Base
```

这十个模块共同构成完整的房地产户型建模 Agent。

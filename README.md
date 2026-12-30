# Owl-cad

**中文** | [English](README.en.md)

GitHub 仓库：<https://github.com/CodeNightOwl/owl-cad>

> Owl-cad（猫头鹰 CAD）是一个自托管的 **AI 驱动 3D 建模工作台**：用自然语言描述需求，或从参数化模板出发，即可生成可制造的塑胶外壳、钣金件与机械零件；自动输出 3D 模型、2D 工程图、钣金展开图、BOM 清单和加工分析报告。

![工作区](docs/images/workspace.png)

技术栈：后端 **Python + FastAPI + build123d（OpenCASCADE）**，前端 **Vue 3 + TypeScript + Three.js**，数据存储为 SQLite，支持多用户、多版本、只读分享、PWA 离线外壳与 Docker/Systemd 自托管部署。

> 项目早期内部代号为 `cadforge`，为避免破坏已有数据与配置，环境变量（`CADFORGE_*`）、数据库文件名及部分内部标识仍沿用 `cadforge` 前缀，对外品牌名统一为 **Owl-cad**（v1.5.0）。

---

## 目录

- [核心亮点](#核心亮点)
- [功能详解](#功能详解)
  - [1. 账号、多用户与安全](#1-账号多用户与安全)
  - [2. 项目与版本管理](#2-项目与版本管理)
  - [3. 五种建模分类](#3-五种建模分类)
  - [4. 40 个内置参数化模板](#4-40-个内置参数化模板)
  - [5. 我的模板与代码模板](#5-我的模板与代码模板)
  - [6. AI 对话建模](#6-ai-对话建模)
  - [7. 外观方案模式（Concept）](#7-外观方案模式concept)
  - [8. 参数化脚本编辑器](#8-参数化脚本编辑器)
  - [9. 参数面板](#9-参数面板)
  - [10. 浮动特征树与点击着色](#10-浮动特征树与点击着色)
  - [11. 3D 视区：旋转/平移/缩放与面、边点选](#11-3d-视区旋转平移缩放与面边点选)
  - [12. 2D 工程图（SVG / DXF / PDF）](#12-2d-工程图svg--dxf--pdf)
  - [13. 钣金展开图](#13-钣金展开图)
  - [14. 导出格式一览](#14-导出格式一览)
  - [15. 版本对比与恢复](#15-版本对比与恢复)
  - [16. 分析面板：DFM、成本、智能报告](#16-分析面板dfm成本智能报告)
  - [17. 材料库与工艺库](#17-材料库与工艺库)
  - [18. 分享链接、二维码与公开只读页](#18-分享链接二维码与公开只读页)
  - [19. API Token 与操作日志](#19-api-token-与操作日志)
  - [20. 项目备份导入导出](#20-项目备份导入导出)
  - [21. 批量生成](#21-批量生成)
  - [22. 命令面板、主题与移动端](#22-命令面板主题与移动端)
  - [23. 选型校核计算器](#23-选型校核计算器)
  - [24. 导入外部模型（STEP/STL）](#24-导入外部模型stepstl)
  - [25. Webhook 事件通知](#25-webhook-事件通知)
  - [26. MCP Server 集成](#26-mcp-server-集成)
  - [27. 高级编辑工作室（v1.3）](#27-高级编辑工作室v13)
  - [28. 工程工艺扩展套件（v1.5）](#28-工程工艺扩展套件v15)
- [界面导览](#界面导览)
- [快速开始](#快速开始)
- [配置与环境变量](#配置与环境变量)
- [建模脚本模型与沙箱](#建模脚本模型与沙箱)
- [项目结构](#项目结构)
- [HTTP API 概览](#http-api-概览)
- [部署指南](#部署指南)
- [测试](#测试)
- [示例脚本](#示例脚本)
- [常见问题](#常见问题)
- [安全建议](#安全建议)
- [第三方组件](#第三方组件)
- [许可证](#许可证)

---

## 核心亮点

| 能力 | 说明 |
|---|---|
| 自然语言建模 | 接入任意 OpenAI 兼容接口（如 DeepSeek），描述清楚尺寸、结构、用途即可生成可制造的 CAD 脚本并执行出模型；失败时自动把错误回传给 AI 修正 |
| 模板驱动 | 40 个开箱即用的参数化模板，涵盖塑胶外壳、钣金、回转体、标准件、支架与通用件，全部参数可调 |
| 选型校核计算器 | 内置轴承寿命、螺栓扭矩、轴扭转、齿轮、弹簧、梁挠度 6 个工程计算器，给出结果、计算过程与校核结论 |
| 报价单导出 | 按所选材料 / 工艺 / 填充率 / 批量生成报价单 PDF 与 CSV，并随完整包 ZIP 一并打包 |
| 外部模型导入 | 直接把 STEP / STL 模型导入为新项目，可 3D 查看、分析、出图与导出 |
| 自动化集成 | 操作日志可推送到 Webhook（HMAC 签名）；附带基于 stdio 的 MCP Server，可被 AI 客户端直接调用 |
| 高级编辑工作室 | 在工作区点「编辑」打开 27 个页签的一站式编辑面板（左侧浮动，主 3D 视图实时预览，右侧面板可向右收起）：特征参数直改、尺寸变量、面/边直接编辑、配置表、约束草图、装配与配合、钣金折弯表、网格修复、协作分支与评论、工程图标注、AI 修改预览、外观实时调节，以及注塑 DFM、3D 打印、套料 CAM、标准件、公差链、多格式导出、自主设计 Agent、有限元、拓扑/晶格、ECAD 板壳配合、2D/图片导入、高级工程图、运动仿真、实时协作、钣金成形 |
| 工程工艺扩展（v1.5） | 面向制造全链路：注塑模 DFM、3D 打印最佳摆向与切片估算、2D 套料排版与 G-code 刀路、标准件库（型材/螺栓/轴承等）、尺寸公差链分析（极值/ RSS / 蒙特卡洛）、线弹性有限元、拓扑优化与晶格填充、KiCad 板壳配合校核、SVG/DXF 轮廓与图片转浮雕/铭牌、带剖视/局部放大/形位公差的高级工程图、装配运动仿真 GIF、WebSocket 实时多人协作、钣金百叶窗/冲桥/压铆/沉头/释放槽校核与展开 |
| 特征树可视化 | 类似 UG / ProE 的浮动特征树，列出加料、切除、修饰、基体与装配零件；点击节点在 3D 中着色高亮 |
| 面 / 边点选测量 | 3D 视区单击任意平面、圆柱面或边，显示类型、面积、法向、直径、高度、长度等参数 |
| 工程图与展开图 | 自动生成主/俯/右/等轴测四视图的 2D 工程图（SVG、DXF R2010、PDF）；钣金件自动展开为 DXF/SVG |
| 多格式导出 | STL、STEP、3MF（含彩色）、GLB / glTF / USDZ（iOS AR）/ OBJ+MTL、DXF、SVG、PDF、BOM CSV、完整包 ZIP；公开分享页可直接 AR 预览 |
| 可制造性分析 | 内置 19 种材料与 6 种工艺的工程经验估算：成本、质量、加工时间、悬垂占比、DFM 检查与 0–100 评分，并可生成审图报告 / 工艺单（Markdown） |
| 只读分享 | 生成带有效期的公开只读链接与二维码，无需登录即可查看模型与下载文件，不含脚本源码 |
| 自托管 | 单机 SQLite，无外部服务依赖；除 AI 调用外可完全离线使用 |
| 移动端与 PWA | 响应式布局，手机端分段切换 3D/对话/版本/规格；可安装为 PWA，离线可打开应用外壳（不缓存任何接口数据） |

---

## 功能详解

### 1. 账号、多用户与安全

- 首次启动自动创建默认管理员 `admin` / `admin123`（可通过环境变量修改或关闭），登录页已预填并提示；**首次登录后请在右上角用户菜单「修改密码」**。
- 支持注册新用户（`POST /api/auth/register`）、登录、查看当前用户、修改密码。
- 鉴权使用 JWT Bearer Token（默认有效期 30 天），每个用户只能访问自己的项目、模板、Token 与分享；管理员可查看全站操作日志。
- 还可为脚本或自动化创建 **API Token**（见[第 19 节](#19-api-token-与操作日志)）。

![登录页](docs/images/login.png)

### 2. 项目与版本管理

- 仪表盘「我的项目」列出所有项目，支持搜索、导入备份、操作日志、API Token 管理、从模板创建与新建项目。
- 每次生成/修改/参数调整都会产生一个**新版本**（v1、v2…），历史版本保留对应的模型文件、脚本源码、特征树、参数与生成说明，可随时恢复（`POST /api/projects/{pid}/restore`）。
- 项目可重命名、删除；版本列表显示每个版本的来源（模板参数、参数调整、AI 对话等）。

![项目仪表盘](docs/images/dashboard.png)

![版本面板](docs/images/versions.png)

### 3. 五种建模分类

分类决定 AI 的系统提示词与可用建模库，创建项目时选择：

| 分类 | 图标 | 适用场景 | 外观方案模式 |
|---|---|---|---|
| `plastic_enclosure` 塑胶外壳 | box | 注塑/3D 打印电子产品外壳：圆角造型、均匀壁厚、螺丝柱、加强筋、散热格栅、接口开孔、顶盖止口 | 支持 |
| `sheet_metal` 钣金外壳 | layers | 冷轧钢/不锈钢/铝板折弯件：盒体、支架、机箱、电控箱、盖板；自动生成展开图 DXF 与折弯参数 | 支持 |
| `mechanical` 机械零件 | gear | 机加工/标准件：法兰、轴、轴套、齿轮、皮带轮、联轴器、轴承座、散热片、螺母、L 形支架；内置 GB 标准孔表 | — |
| `bracket` 支架/结构件 | wrench | L 形 / U 形安装支架、壁挂板、电机座、加强角码、可调支架 | — |
| `general` 通用零件 | cube | 手机支架、治具、工装夹具、旋钮手柄、收纳件、摆件等任何其他零件 | — |

### 4. 40 个内置参数化模板

模板库按分类展示，内置 40 个模板，全部带参数定义，点击「使用模板」即可以默认参数生成第一个版本，随后可在参数面板中调整。模板清单：

**塑胶外壳（3）**

| ID | 名称 | 说明 |
|---|---|---|
| `pe_box` | 塑胶外壳（开口+螺丝柱） | 圆角空心外壳，四角 M3 螺丝柱，可带 USB-C 开口与侧面散热格栅 |
| `pe_plain` | 圆角空心外壳 | 纯圆角空心壳体（无内部结构），适合快速改造成任意外壳 |
| `pe_closed` | 闭合外壳（带止口顶盖） | 外壳 + 带止口顶盖合为一体的闭合外壳 |

**钣金外壳（4）**

| ID | 名称 | 说明 |
|---|---|---|
| `sm_box` | 钣金盒体（含展开图） | 开口折弯盒体，自动生成十字形展开图 DXF/SVG，底板可开安装孔 |
| `sm_lid` | 钣金盖板 | 圆角矩形平板，带安装孔（可当盒盖/顶板/安装板） |
| `sm_lbracket` | L 形折弯件 | 底板 + 立壁的 L 形折弯钣金件，带折弯圆角与安装孔 |
| `sm_ubracket` | U 形折弯件 | 底板 + 两侧立壁的 U 形折弯钣金件 |

**机械零件 — 回转体与结构件（8）**

| ID | 名称 | 说明 |
|---|---|---|
| `mech_flange` | 带颈法兰盘 | 中心通孔 + 颈部 + 分布圆螺栓通孔的法兰盘 |
| `mech_shaft` | 阶梯轴 | 2~3 段阶梯轴，端部倒角，可选平键键槽（按 GB 自动查表） |
| `mech_gear` | 直齿圆柱齿轮 | 渐开线直齿轮：模数、齿数、齿宽、中心孔、轮毂 |
| `mech_pulley` | V 带轮 | 单槽/多槽 V 带轮，带轮毂，可选键槽 |
| `mech_coupling` | 夹紧式联轴器 | 刚性夹紧联轴器，带夹紧开口与锁紧螺钉孔 |
| `mech_bushing` | 轴套 / 衬套 | 带倒角轴套，可选凸缘 |
| `mech_bearing_block` | 立式轴承座 | 按轴承型号自动定座孔和内腔宽度，带地脚螺钉孔 |
| `mech_heat_sink` | 散热片 | 底板 + 均布竖直鳍片 |

**机械零件 — 标准件（21）**

| ID | 名称 | 说明 |
|---|---|---|
| `mech_nut` | 六角螺母 | 按 GB/T 6170 自动取对边与厚度，底孔为攻丝底孔 |
| `mech_washer` | 平垫圈 | 平垫圈 |
| `mech_spacer` | 隔套 | 无倒角圆柱隔套 |
| `mech_shcs` | 内六角圆柱头螺钉 | GB/T 70.1 内六角圆柱头螺钉（简化），自动取头径、头高与内六角对边 |
| `mech_hex_bolt` | 六角头螺栓 | GB/T 5782 六角头螺栓（简化，光杆），自动取六角对边与头高 |
| `mech_pin` | 圆柱销 | GB/T 119.1 圆柱销，端部带倒角 |
| `mech_key` | 普通平键（A 型） | GB/T 1096 双圆头平键，宽度 × 高度 × 长度自定 |
| `mech_oring` | O 形密封圈 | O 形圈（圆环体），输入内径与线径 |
| `mech_spring` | 圆柱螺旋压缩弹簧 | 等节距螺旋弹簧（沿螺旋线扫掠圆截面），可导出 STEP 实体 |
| `mech_bearing` | 深沟球轴承（简化） | 按 GB/T 276 型号自动取内外径与宽度，含内外圈与钢球（外观/装配示意用） |
| `mech_collar` | 轴环 / 固定环 | 带径向紧定螺钉底孔的轴环，用于轴向定位 |
| `mech_hinge` | 合页铰链 | 两片合页 + 卷筒 + 销轴（含安装孔），适合机箱门/盖板 |
| `mech_leveling_foot` | 调节脚杯 | 圆形底座 + 螺杆 + 六角锁紧螺母，按螺纹规格自动取螺母尺寸 |
| `mech_handle_u` | U 型拉手 | 圆棒弯制的 U 型拉手（直角简化），带底座垫片 |
| `mech_timing_pulley` | 同步带轮（简化） | 按齿数/齿顶圆/齿宽生成的直齿形同步带轮，带轴孔与轮毂 |
| `mech_circlip` | 轴用弹性挡圈（简化） | GB/T 894 轴用卡簧（开口圆环），输入内/外径、厚度与开口宽 |
| `mech_tnut` | T 型螺母 | 铝型材/3D 打印常用锤子螺母（矩形法兰 + 方形凸台 + 底孔） |
| `mech_standoff` | 六角隔离柱 | 外六角隔离柱/铜柱，按螺纹规格自动取对边宽与底孔 |
| `mech_rack` | 齿条 | 直齿齿条（矩形齿简化），按模数与齿数自动定节距与总长 |
| `mech_knob` | 滚花手拧旋钮 | 直纹滚花旋钮（多棱柱近似），可带中心安装孔 |
| `mech_taper_pin` | 圆锥销 | GB/T 117 圆锥销，锥度 1:50，按小端直径与长度生成 |

**支架 / 结构件（2）**

| ID | 名称 | 说明 |
|---|---|---|
| `br_l` | L 形支架（带加强筋） | 底板 + 立板 + 三角加强筋，可带长圆调节孔 |
| `br_plate` | 安装底板 | 圆角矩形安装板，四角孔或圆周均布孔，可加中心孔 |

**通用零件（2）**

| ID | 名称 | 说明 |
|---|---|---|
| `gen_phone_stand` | 桌面手机支架 | 底座 + 前挡边 + 后仰靠背，底部充电线缺口 |
| `gen_tray` | 多格收纳托盘 | 圆角收纳盒，内部分隔成 NX×NY 格 |

![模板库](docs/images/templates.png)

### 5. 我的模板与代码模板

- **另存为我的模板**：任何项目的当前版本都可以保存为个人模板（`POST /api/projects/{pid}/save-template`），之后在模板库「我的模板」中以自定义参数重新生成。
- **新建代码模板**：在模板库中直接编写参数化脚本并保存为模板（`POST /api/user-templates`），适合把常用的结构固化成可复用模板。
- **模板包 `.owlpack` 导入导出**：模板库顶部「导出模板包」把全部我的模板打包为 `.owlpack`（JSON，`format: owlpack`）；「导入模板包」选择 `.owlpack` 文件即可批量导入（上限 120 个模板 / 20 MB）。同名模板会先跳过，确认后可用 `overwrite: true` 覆盖（`GET /api/user-templates/export?download=1`、`POST /api/user-templates/import`）。每个模板脚本都会在沙箱中校验可执行后才会入库。
- 我的模板支持删除；内置模板为只读。

### 6. AI 对话建模

- 在工作区右侧「对话」标签输入自然语言需求（例如“做一个 90×55×22mm 的遥控器后壳，壁厚 2mm，四角 M3 螺丝柱，顶部开 USB-C 口”），AI 依据当前分类的提示词与建模库生成参数化脚本，在沙箱中执行并返回模型、特征树与说明。
- **自动修正**：执行失败或几何检查不通过（尺寸、水密性、体积等）时，错误信息会自动回传给 AI 重试一次（`MAX_ATTEMPTS = 2`）。
- 后续对话可以在当前版本代码基础上增量修改，每次对话产生新版本，不会覆盖历史。
- 未配置 AI 时，对话功能不可用，但模板、参数面板、手动脚本、分析与导出等全部离线可用。

### 7. 外观方案模式（Concept）

针对**塑胶外壳**与**钣金外壳**两类分类，对话时会先给出多个外观方案卡片（ConceptCard），包含方案说明、渲染预览与预计尺寸；选择满意的方案点击「确认」后才生成最终精确模型（`POST /api/projects/{pid}/concepts/{cid}/confirm`），避免在错误方向上浪费生成次数。

### 8. 参数化脚本编辑器

- 工作区顶部「脚本」按钮打开当前版本的参数化脚本（build123d Python）。
- 说明：可用库 `build123d`、`cadlib`、`sheetlib`、`mechlib`、`gb` 及标准 `math`，把最终实体赋值给 `result`；钣金件可额外设置 `flat` 为展开实体；脚本在安全沙箱中执行。
- 直接编辑并运行即可生成新版本（`POST /api/projects/{pid}/run`），适合需要精细控制的场景。

![参数化脚本编辑器](docs/images/script-editor.png)

### 9. 参数面板

- 解析脚本顶层的数字常量（如 `L = 90.0`、`WALL = 2.0`）为参数滑块/输入框，例如遥控器后壳有 14 个参数。
- 拖动滑块确认后自动重建并生成新版本（`POST /api/projects/{pid}/params`），无需重新调用 AI。

![参数面板](docs/images/params.png)

### 10. 浮动特征树与点击着色

- 特征树浮动在工作区左侧，类似 UG / ProE 的模型树；显示特征类型（加料、切除、修饰、基体·零件）及层级。
- 支持展开/折叠、收起、清除高亮、重新解析；装配体按零件分组。
- **点击节点在 3D 中着色高亮**对应特征，再次点击取消；点击「清除高亮」恢复原始外观。
- 后端为每个版本生成着色 STL（`tree/hl/{sid}.stl`），无需在前端重建几何。

![特征树](docs/images/feature-tree.png)

![特征树点击着色动画](docs/animations/feature-tree.gif)

### 11. 3D 视区：旋转/平移/缩放与面、边点选

- 鼠标操作：**左键旋转、右键平移、滚轮缩放**；触屏：单指旋转、双指缩放/平移、点按拾取。Z 轴向上。
- **悬停预高亮**：鼠标移到面或边上立即高亮提示。
- **单击拾取**：单击选中并在视区下方浮条显示信息，点击空白处取消：
  - **平面**：面积（mm²）、法向（如 +Z）、所属零件 `k/n`
  - **圆柱面**：面积、直径 Ø、高度、轴向、所属零件
  - **边**：类型（直线/圆弧等）、长度（如 28 mm）
- 装配体（如遥控器整机、摄像头整机）可点选任一零件的面与边并显示所属零件序号。
- 工具栏：复位、线框、边线、标注、自动旋转、截图、全屏，以及顶/底/左/前/右/后/等轴测预设视角。
- 后端通过 `pick.bin`（压缩二进制格式 `CFPK`）下发三角网格的面/边归属与边点数据，前端纯 GPU 拾取，大模型也流畅。

![点选平面](docs/images/pick-plane.png)

![点选圆柱面](docs/images/pick-cyl.png)

![点选边](docs/images/pick-edge.png)

![3D 点选动画](docs/animations/pick.gif)

![自动旋转动画](docs/animations/orbit.gif)

### 12. 2D 工程图（SVG / DXF / PDF）

- 工作区顶部「2D 工程图」打开工程图弹窗：自动生成**主视图、俯视图、右视图、等轴测图**四视图并标注外形尺寸与主要孔径。
- **3D 剖切预览**：3D 视区工具条「剖切」可沿 X / Y / Z 平面实时切开模型（滑块或输入坐标，可反向保留另一侧），剖面轮廓以黄色高亮显示。
- **单页剖面图**：工作区顶部「剖面图」把 3D 模型沿 X / Y / Z 平面精确剖切（平面-三角网格求交），生成 A3 单页 2D 剖面图：45° 剖面线、剖面轮廓、外形尺寸、剖面面积与标题栏，可下载 SVG / DXF / PDF；剖切位置与 3D「剖切」联动。
- **高级工程图（UG 制图式 3D→2D）**：工作区顶部「高级工程图」或编辑工作室中的同名页签生成多页工程图：三视图 + 等轴测、A—A 精确轮廓剖视图（45° 剖面线，可按比例或按坐标 mm 定位，支持自定义剖切法向量）、局部放大、孔表、形位公差、技术要求与明细栏 BOM，可下载 SVG / DXF / PDF。
- 可导出：
  - `drawing.svg` — 矢量工程图，用于浏览器查看与打印
  - `drawing.dxf` — AutoCAD R2010 DXF（ezdxf 生成，含真实标注实体）
  - `drawing.pdf` — PDF 工程图
  - `drawing.json` — 图纸数据（供二次开发）

![2D 工程图](docs/images/drawing.png)

### 13. 钣金展开图

- 钣金分类的模板与 AI 脚本可在设置 `result` 的同时设置 `flat`（展开实体）。
- 自动输出 `flat.dxf` 与 `flat.svg`，工作区顶部「展开图」/「DXF」可直接预览和下载，包含折弯线、孔位与外形轮廓。

![钣金展开图](docs/images/flat-pattern.png)

### 14. 导出格式一览

| 文件 | 说明 |
|---|---|
| `model.stl` | 三角网格模型，3D 打印/查看 |
| `model.step` | STEP AP214 实体，供 SolidWorks / UG / Fusion 等继续编辑 |
| `model.3mf` | 3MF 模型（lib3mf 写入） |
| `flat.dxf` / `flat.svg` | 钣金展开图（仅钣金件） |
| `drawing.svg` / `drawing.dxf` / `drawing.pdf` / `drawing.json` | 2D 工程图 |
| `bom.csv` | BOM 清单（版本、名称、体积、表面积、包围盒、质量估算等） |
| `quote.csv` / `quote.pdf` | 报价单：按材料、工艺、填充率与批量估算成本明细，可直接发给客户或归档（见[第 16 节](#16-分析面板dfm成本智能报告)） |
| `package.zip` | 完整包：一次打包上述全部产物（含报价单 CSV / PDF），便于归档与交付 |

「更多」菜单中还包含另存为我的模板与导出项目备份。

![更多导出菜单](docs/images/export-menu.png)

### 15. 版本对比与恢复

- 工作区顶部「对比」打开版本对比弹窗，任选两个版本（如 v1 模板参数 vs v2 参数调整）。
- 对比内容：包围盒、体积、表面积、质量等 7 行指标差异；孔 / 圆柱等特征数量变化；参数变化；**脚本 diff**（逐行增删）。
- 任意历史版本可恢复为新版本。

![版本对比](docs/images/compare.png)

### 16. 分析面板：DFM、成本、智能报告

工作区右侧「分析」标签提供工程经验估算与可制造性检查（`GET /api/projects/{pid}/analysis`）：

- **可制造性评分**：0–100 环形评分（如 78「需关注」），汇总严重 / 警告 / 提示 / 通过各级 DFM 条目。
- **材料与工艺**：从 19 种材料、6 种工艺中选择（例如 ABS + FDM 3D 打印），可设置 FDM 填充率、注塑批量。
- **KPI 估算**：估算成本、质量、加工时间、表面积、悬垂占比。
- **DFM 检查列表**：按严重程度列出具体问题与建议（如悬垂、壁厚、深孔等）。
- **智能报告**：
  - 「审图报告」（`POST /api/projects/{pid}/review`）与「工艺单」（`POST /api/projects/{pid}/process-doc`）生成 Markdown 报告；
  - 已配置 AI 时由大模型生成（弹窗标记「AI 生成」），未配置时回退本地规则模板（标记「本地规则」）；
  - 弹窗内可一键复制或下载 `.md`。
- 面板底部也可直接导出当前版本的 PDF 工程图、3MF、BOM CSV、报价单 PDF / CSV 与完整包 ZIP。
- **报价单（PDF / CSV）**：按当前所选材料 / 工艺 / 填充率 / 批量生成（`GET /api/projects/{pid}/versions/{v}/quote.pdf|quote.csv?material=&process=&infill=&batch=`）。报价单包含项目与版本、材料与工艺、质量、材料费、加工费、单件成本、批量总价与有效期说明等；PDF 为正式单页排版，CSV 便于导入表格。

![分析面板](docs/images/analysis.png)

### 17. 材料库与工艺库

**材料（19 种，`GET /api/materials`）**

| 类别 | 材料 | 密度 g/cm³ | 参考价 元/kg | 特点 |
|---|---|---|---|---|
| 3D 打印 | PLA | 1.24 | 120 | 易打印、精度好，耐热约 55℃ |
| 3D 打印 | PETG | 1.27 | 140 | 韧性好、耐化学 |
| 3D 打印 | ABS | 1.05 | 130 | 耐冲击、可打磨，易翘边 |
| 3D 打印 | TPU 95A | 1.21 | 320 | 柔性弹性体 |
| 3D 打印 | 尼龙 PA12 | 1.01 | 480 | 高强度耐磨 |
| 3D 打印 | PC | 1.20 | 260 | 高耐热、透明可选 |
| 3D 打印 | 光敏树脂 | 1.15 | 260 | 表面细腻、细节好 |
| 注塑 | PP 注塑 | 0.91 | 14 | 耐弯折、低成本，收缩大 |
| 注塑 | ABS 注塑 | 1.05 | 20 | 外壳最常用 |
| 注塑 | PC 注塑 | 1.20 | 32 | 高强度、透明 |
| 注塑 | POM 赛钢 | 1.41 | 38 | 低摩擦、尺寸稳定 |
| 板材 | 亚克力 PMMA | 1.19 | 36 | 透光、易激光切割 |
| 金属 | 6061 铝合金 | 2.70 | 34 | 通用 CNC 铝，可阳极氧化 |
| 金属 | 5052 铝合金板 | 2.68 | 32 | 钣金首选，折弯性好 |
| 金属 | 304 不锈钢 | 7.93 | 24 | 耐腐蚀，加工较难 |
| 金属 | Q235 碳钢 | 7.85 | 6 | 低成本结构钢 |
| 金属 | 黄铜 H62 | 8.50 | 68 | 易切削、导电好 |
| 金属 | 紫铜 T2 | 8.96 | 88 | 导热/导电极佳 |
| 金属 | TC4 钛合金 | 4.51 | 260 | 比强度高、难加工 |

**工艺（6 种）**

| 工艺 | 估算说明 |
|---|---|
| FDM 3D 打印 | 0.4 喷嘴 / 0.2 层高 / 60mm/s 估算，可调填充率 |
| SLA 光固化 | 0.05 层厚估算 |
| CNC 铣削 | 三轴加工中心 90 元/小时（含人工） |
| 注塑 | 按 1000 件批量分摊模具费 |
| 钣金（激光+折弯） | 激光切割 + 折弯估算 |
| 车削（数控车） | 数控车 80 元/小时 |

### 18. 分享链接、二维码与公开只读页

- 工作区顶部「分享」打开分享弹窗：填写标题（可选）、选择有效期（长期 / 1 天 / 7 天 / 30 天 / 90 天 / 365 天），点击生成即可得到 `…/s/<token>` 只读链接与二维码（SVG）。
- 分享卡片显示标题、版本、状态（有效 / 已过期 / 已撤销）、浏览次数、链接、复制链接、复制 Token、打开分享页、显示/隐藏二维码、撤销。
- 公开分享页**无需登录**，展示模型 3D 预览、KPI、文件下载（STL / 3MF / STEP / PDF / DXF / SVG / BOM / ZIP）与浏览次数，**不包含脚本源码**，不暴露其他项目与用户信息。
- 撤销后链接立即失效；过期后自动不可访问。
- 二维码由后端生成（`GET /api/public/share/{token}/qr.svg?origin=…`），可打印或贴到评审文档中。

![分享弹窗与二维码](docs/images/share.png)

![公开只读分享页](docs/images/share-page.png)

### 19. API Token 与操作日志

- **API Token**：在仪表盘「API Token」中创建，明文只显示一次；使用 `Authorization: Bearer <token>` 调用任意 API，适合脚本、CI 或第三方集成。可在同一处撤销（`GET/POST/DELETE /api/tokens`）。
- **操作日志**：仪表盘「操作日志」按时间查看登录、创建项目、生成版本、分享、删除等操作记录（`GET /api/activity?limit=&kind=&project_id=`）。

### 20. 项目备份导入导出

- 导出：项目「导出备份」得到 `.cadforge.json` 文件（`format: cadforge-project`, `version: 1`），包含项目信息与**全部历史版本**（脚本、参数、版本说明）。
- 导入：仪表盘「导入备份」选择 `.cadforge.json` 即可在新环境恢复项目与历史（`POST /api/projects/import`）。适合迁移服务器或备份归档。

### 21. 批量生成

- `POST /api/projects/batch` 支持一次创建/生成多个项目（或同一模板不同参数），返回每个任务的创建结果，便于批量出图或做配置对比。

### 22. 命令面板、主题与移动端

- **命令面板**：`Ctrl + K`（macOS `⌘ + K`）打开，可快速跳转页面、执行操作、切换主题、搜索并打开项目。
- **主题**：内置 4 套主题，可在顶栏切换并记住选择：极光（默认深空极光）、量子青绿、赛博紫红、全息蓝。
- **界面语言（多语言下拉菜单）**：登录页与顶栏（工作区标题栏）均有带地球图标的下拉菜单，列出各语言的本地名称（如 English、简体中文），可扩展更多语言（在 `i18n.ts` 的 `LANGUAGES` 中登记，文案以英文作回退）；全部界面文字、提示与错误信息随语言立即刷新，无需刷新页面。语言选择保存在浏览器 `localStorage`（键 `owl_lang`），首次访问默认英文（中文需手动切换，选择会被记住），并同步 `html[lang]`。
- **移动端**：≤720px 时顶栏精简、卡片单列，工作区改为「3D 模型 / AI 对话 / 版本 / 规格」分段切换，3D 工具栏移到底部；≤640px 弹窗全屏并适配安全区。
- **PWA**：可安装到主屏幕（standalone）；Service Worker 仅预缓存应用外壳（`/index.html`、入口 JS、图标、manifest），**完全不拦截 `/api/`，不缓存任何接口或用户数据**；离线时能打开应用外壳，联网后自动更新。

![命令面板](docs/images/command-palette.png)

| 移动端仪表盘 | 移动端工作区 | 移动端点选平面 | 移动端点选圆柱面 |
|---|---|---|---|
| ![移动端仪表盘](docs/images/mobile-dashboard.png) | ![移动端工作区](docs/images/mobile-workspace.png) | ![移动端点选平面](docs/images/mobile-pick-plane.png) | ![移动端点选圆柱面](docs/images/mobile-pick-cyl.png) |

### 23. 选型校核计算器

顶栏「计算」进入选型校核页（`/calc`），纯后端公式 + 前端交互，不依赖 AI，离线可用。左侧按分组列出 6 个计算器并支持搜索，右侧填写参数后自动计算（失焦或回车触发），显示校核结论（通过 / 关注 / 不通过）、关键结果、计算过程与说明，并提供「恢复默认值」。

| key | 名称 | 分组 | 主要输入 | 主要输出 |
|---|---|---|---|---|
| `bearing_life` | 滚动轴承寿命 | 传动件 | 基本额定动载荷 C、当量动载荷 P、转速 n、轴承类型（球 / 滚子）、期望寿命 | 寿命指数 ε、L10（百万转）、L10h（小时）与校核结论 |
| `bolt_torque` | 螺栓预紧力 / 拧紧扭矩 | 紧固件 | 规格 M3–M30、性能等级 4.8–12.9、预紧利用系数 φ、扭矩系数 K | 预紧力、拧紧扭矩、拉应力与利用率 |
| `shaft_torsion` | 轴扭转强度 / 刚度 | 传动件 | 功率、转速、外径、内径（实心 / 空心）、轴段长度、材料、许用扭转角 | 扭矩、切应力、单位长度扭转角、总扭转角与安全系数 |
| `gear_check` | 直齿圆柱齿轮简化校核 | 传动件 | 模数、齿数、齿宽、扭矩、使用系数、材料、要求安全系数 | 齿根弯曲应力 / 安全系数、齿面接触应力 / 安全系数 |
| `spring_check` | 圆柱螺旋压缩弹簧 | 弹性元件 | 丝径、中径、有效圈数、载荷、材料 | 旋绕比、刚度、变形、最大切应力（Wahl 系数）、压并高度 |
| `beam_deflection` | 梁弯曲强度 / 挠度 | 结构 | 支承与载荷形式（简支 / 悬臂 × 集中 / 均布）、跨度、截面、弹性模量、许用应力与许用挠度 | 最大弯矩、弯曲应力、最大挠度与校核结论 |

- 接口：`GET /api/calc` 返回计算器清单与输入定义；`POST /api/calc/{key}`，请求体 `{"inputs": {"C": 30500, ...}}`，返回 `summary`、`verdict`（`ok` / `warn` / `bad`）、`steps`、`notes` 与 `disclaimer`。服务端会对输入做范围清洗与类型转换。
- 页面底部附免责声明：结果为简化工程估算，用于方案选型参考，实际设计请以国家标准 / 有限元分析 / 厂家样本为准。

### 24. 导入外部模型（STEP/STL）

仪表盘顶部「导入模型」按钮支持把外部 CAD 模型导入为新项目（`POST /api/projects/import-model`）：

| 格式 | 扩展名 | 说明 |
|---|---|---|
| STEP | `.step` / `.stp` | 在沙箱中通过 build123d `import_step` 读取实体，自动生成 STL / 工程图 / 体积、包围盒、表面积等指标；可继续 3D 查看、分析、导出与让 AI 参考重建参数化模型 |
| STL | `.stl` | 直接作为模型文件保存，解析三角形数量、体积、包围盒、表面积与最小坐标；可 3D 查看、分析、出图与导出，不含参数化特征 |

- 限制：单文件 ≤ 40 MB（前端同样校验），STL 包围盒最大边长不超过 `MAX_DIM_MM`（默认 2000 mm），文件名与字段有长度限制。
- 导入时可填写项目名称、选择建模分类、填写备注；导入完成后自动跳转到工作区，版本来源显示为 `import`，操作日志记录 `import`。
- **反向代理注意**：请求体为 Base64 编码的文件，Nginx 需把 `client_max_body_size` 调到至少 `60m`（示例配置为 `64m`）。

### 25. Webhook 事件通知

仪表盘顶部「Webhook」打开管理弹窗。当用户产生操作日志（创建项目、生成版本、分享、导出模板包等）时，Owl-cad 会把事件异步 POST 到你配置的 URL，方便接入飞书 / 钉钉机器人、企业微信、n8n、Zapier 或自建服务。

- 配置字段：URL（`http://` 或 `https://`）、事件过滤（`*` 表示全部，或逗号分隔的 kind，如 `create,run,share`）、签名密钥（可选）、启用开关。
- 投递格式：`POST`，`Content-Type: application/json`，请求头 `X-OwlCAD-Event: activity`，配置密钥时附 `X-OwlCAD-Signature: sha256=<HMAC-SHA256 hex>`（对原始请求体计算）。请求体：

```json
{"event": "activity", "kind": "create", "text": "创建项目：……", "project_id": "…", "timestamp": "2026-01-01T00:00:00+00:00"}
```

- 投递超时 5 秒、失败仅记录日志不影响主流程；`kind == "webhook"` 的事件（添加 / 删除 Webhook 本身）不会触发投递，避免循环。
- 接口：`GET /api/webhooks`、`POST /api/webhooks`、`DELETE /api/webhooks/{wid}`、`POST /api/webhooks/{wid}/test`（立即发送测试消息并返回 HTTP 状态码）。

校验签名示例（Python）：

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
assert hmac.compare_digest(expected, request.headers.get("X-OwlCAD-Signature", ""))
```

### 26. MCP Server 集成

仓库根目录的 `mcp_server.py` 是一个仅依赖 Python 标准库的 **MCP（Model Context Protocol）** 服务器，通过 stdio 与客户端通信，把 Owl-cad 的建模、计算、分析、报价与导出能力暴露给兼容 MCP 的 AI 客户端（如 Claude Desktop、Claude Code 或其他 MCP 客户端）。

- 鉴权：推荐在 Owl-cad 仪表盘创建 **API Token**，通过 `OWLCAD_TOKEN` 传入；也可用 `OWLCAD_USERNAME` / `OWLCAD_PASSWORD`（默认 `admin` / `admin123`）登录，Token 失效时自动重登（仅账号密码模式）。HTTP 客户端绕过系统代理，自签名证书环境可设 `OWLCAD_INSECURE=1`。
- 提供 52 个工具。基础 14 个：`list_templates`、`build_template`、`create_project_from_template`、`list_projects`、`get_project`、`get_project_params`、`update_project_params`、`run_project_code`、`get_analysis`、`get_quote`、`export_file`、`list_calculators`、`run_calculator`、`import_model`；其中 `export_file` 支持 `stl` / `step` / `dxf` / `flat_svg` / `drawing_pdf` / `drawing_svg` / `drawing_dxf` / `3mf` / `glb` / `gltf` / `usdz` / `obj` / `bom` / `quote_csv` / `quote_pdf` / `package`。
- 高级编辑（v1.3）16 个：`get_features`、`edit_feature`、`insert_feature`、`reorder_feature`、`pick_operation`、`direct_op`、`preview_code`、`apply_code`、`list_variables`、`set_variable`、`list_configs`、`compare_configs`、`apply_config`、`mesh_analyze`、`mesh_process`、`list_branches`。
- 工程工艺（v1.5）22 个：`dfm_mold_analysis`、`print_orientation`、`print_slice`、`nest_layout`、`cam_toolpath`、`list_stdparts`、`build_stdpart`、`tolerance_stack`、`fea_materials`、`fea_static`、`topology_optimize`、`lattice_fill`、`ecad_parse`、`ecad_analyze`、`import_2d_sketch`、`image_to_model`、`drawing_adv`、`motion_simulate`、`collab_members`、`sheet_forming_check`、`sheet_unfold`、`design_agent`。
- 传输兼容换行分隔 JSON 与 `Content-Length` 两种消息分帧；协议版本 `2024-11-05`。

客户端配置示例（Claude Desktop 的 `claude_desktop_config.json`，或任意支持 `mcpServers` 的客户端）：

```json
{
  "mcpServers": {
    "owl-cad": {
      "command": "python",
      "args": ["/path/to/owl-cad/mcp_server.py"],
      "env": {
        "OWLCAD_BASE": "http://127.0.0.1:3402",
        "OWLCAD_TOKEN": "<在 Owl-cad 中生成的 API Token>"
      }
    }
  }
}
```

Claude Code 可用命令行添加：

```bash
claude mcp add owl-cad -e OWLCAD_BASE=https://<host>:3402 -e OWLCAD_TOKEN=<token> \
  -- python /path/to/owl-cad/mcp_server.py
```

自检：`python mcp_server.py --selftest`（列出工具并调用 `list_projects`）。MCP 服务器本身不保存任何密钥，Token 只从环境变量读取。

---

### 27. 高级编辑工作室（v1.3）

工作区顶栏的「编辑」按钮会打开 **高级编辑工作室**：它像特征树一样以浮动面板停靠在 3D 视区左侧（不再遮挡全屏，可拖动右缘调宽、点击收起按钮折叠为「高级编辑」小标签，Esc 关闭），右侧 3D 视图保持可自由旋转/缩放。v1.3 提供下列十二个页签（v1.5 新增的十五个工艺页签见第 28 节），全部共用同一套「先预览、后应用」机制：点「预览」后改动结果直接在主 3D 视图实时显示（面板底部同时列出预览尺寸/体积/质量与「应用为新版本 / 取消预览」），点「应用」才生成新版本，未应用直接关闭不会改动项目。右侧的对话/版本/参数/分析/规格面板也可以点标签栏右端的箭头向右收起为窄条，随时再展开，把空间让给 3D 视图。

| 页签 | 能力 | 主要接口 |
|---|---|---|
| 特征 | 直接修改特征参数、抑制 / 恢复、重排顺序、回滚到指定特征、在任意位置插入新特征 | `GET /features`、`POST /features/edit\|insert\|reorder\|rollback` |
| 变量 | 编辑脚本顶层尺寸变量（如 `L = 120`），一键替换脚本中所有引用并重建 | `GET/POST /variables` |
| 直接编辑（类 UG） | 针对 3D 中拾取的面 / 边或直接填参执行：倒圆、对称/非对称倒角、普通/沉头/埋头/螺纹/锥形孔（盲孔/通孔）、抽壳（向内保留外形或向外加厚；顶/底/上下/封闭/拾取面开口）、删除圆角/倒角（恢复尖角）、调整圆角半径/倒角距离、删除面（自动愈合：移除通孔/盲孔/凸台/圆角/倒角等规则特征并补面）、推拉面、偏置区域（平面推拉或完整圆柱面改孔/凸台半径）、旋转面/倾斜平面、拔模（拾取面或全部侧面，可选脱模方向与中性面）、替换面、镜像（保留/不保留原体）、阵列面/镜像面（拾取完整圆柱孔或凸台，按线性/圆周/镜像复制）、分割体/修剪体、缩放体、整体偏置/加厚、平移、旋转、筋板、线性/圆周阵列、简化体（按最大孔径/圆角半径批量移除小孔、凸台与圆角倒角）、移动面（平面沿法向推拉，或整体平移完整圆柱孔/凸台）、移动边（直线边按两个相邻平面的法向分量平移）、偏置边（沿两面法向角平分线偏置直线边）、可变半径圆角（沿边从 r1 平滑过渡到 r2）、面倒圆（依次拾取两个相邻面，对公共边倒圆）、复制面/粘贴面（平移拾取平面后加厚并加料或切除）、曲面加厚（拾取任意面——平面、圆柱面、孔壁、圆角或球面等——沿法向加厚成实体并加料或切除，正值沿外法向、孔壁缩孔，负值压凹减薄）、边法兰（钣金沿板边生成指定角度的翻边）、面间放样/混合（依次拾取两个平面截面，在其外轮廓之间平滑或直纹放样成过渡体并加料/切除，可连接两个分离实体）、沿边扫掠/沿曲线扫描（拾取一个平面截面和一条模型边，自动沿相切连续边链/圆弧/圆环扫掠成实体，可设末端缩放比例并加料/切除）、布尔方块/圆柱/圆锥（加料、切除或相交取交集）、分解、合并、清理共面；选错元素类型（如在曲面上打孔）会给出明确的中文提示 | `POST /pick-op`、`POST /direct-op` |
| 配置表 | 保存多组变量配置，一键切换生成、两两对比差异、批量重建并导出 CSV | `GET/POST/PATCH/DELETE /configs`、`/configs/{cid}/apply\|compare`、`/configs/rebuild-all`、`/configs/export.csv` |
| 草图（类 UG 草图建模） | 工作区点「草图建模」或在工作室打开草图页：连续线 / 矩形 / 圆 / 圆弧 / 槽口 / 正多边形 / 点，吸附已有点与原点、滚轮缩放、中键平移、撤销重做、实时尺寸标注，自动添加水平/竖直/宽高/半径约束，另有水平、垂直、重合、平行、相切、等长、同心、角度等约束；可选草图平面 XY/XZ/YZ 与偏移。拉伸支持正向/反向/两侧、拔模斜度与布尔加材料/减材料/相交；旋转按平面映射旋转轴；扫掠支持直线/螺旋/圆路径以及自定义引导线（在引导线画布中画连续线与圆弧），并支持多截面扫掠（主草图位于路径起点，额外截面按路径位置 t∈(0,1] 沿引导线定位并自动对齐切线方向，实现沿路径缩放/过渡；闭合线框内的圆或纯圆同心/内含圆自动作为内孔形成空心截面）；放样/混合（Loft）支持主草图 + 多个额外截面（可逐个切换编辑、复制主草图并设置各自所在平面与偏移；纯圆同心/内含圆同样自动识别为空心环截面，带孔截面需保持孔数一致），可选平滑/直纹过渡与布尔加料/减料/相交 | `GET/PUT /sketch`、`POST /sketch/solve\|build`、`POST /sketch/project`（把已有面投影成草图） |
| 装配 | 把多个项目的零件组装在一起：轴向配合（对齐 / 距离）以及面级配合——同轴/同心（圆柱孔与凸台）、相切（圆柱-圆柱、圆柱-平面、平面-圆柱）、贴合/共面（平面-平面）；保存装配或求解配合时自动从 STEP 提取完整圆柱面与平面特征（孔/凸台/平面），按特征求解旋转与平移；静默干涉检查、装配预览 STL 与爆炸视图 | `GET/PUT /assembly`、`/assembly/mates/apply\|explode\|preview`、`preview.stl` |
| 钣金 | 折弯表编辑与展开计算：折弯角、内半径、K 因子 → 折弯余量 BA / 扣除 BD、展开长度、孔到折弯最小边距校核，导出 CSV | `GET/PUT /sheet`、`POST /sheet/calc`、`GET /sheet/export.csv` |
| 网格 | 网格健康分析（流形 / 边界边 / 非流形边 / 壳数 / 包围盒 / 体积 / 面积）、壁厚估算、悬垂检测，以及修复（补洞 / 去重）、简化、统一法线等离线处理，处理后可直接下载 STL | `GET /mesh/analyze`、`POST /mesh/process`、`GET /mesh/file/{token}.stl` |
| 协作 | 轻量版本协作：新建分支、在分支上提交、检出、合并（含冲突提示）、删除分支；按行 / 按模型范围评论批注；项目快照保存与恢复 | `GET/POST /branches`、`/branches/{bid}/commit\|checkout\|merge`、`GET/POST /comments`、`GET/POST /snapshots` |
| 工程图 | 在自动出图基础上手工编辑标题栏、技术要求、比例、材料与尺寸标注数字（增删改坐标与文字），保存后重新输出 SVG / DXF / PDF | `GET/PUT /drawing` |
| AI 预览 | 先用 AI 按自然语言生成修改后的脚本，沙箱试跑并预览模型差异，确认满意后再应用为新版本；失败自动回传错误让 AI 修正 | `POST /ai/preview`、`POST /code/preview\|apply`、`GET /previews/{token}/model.stl\|step` |
| 外观 | 实时调节材质、颜色、金属度、粗糙度、透明度与工艺并同步到 3D 视区预览；可保存到项目，重新打开项目后自动恢复（着色器基于 PBR 近似） | `GET/PUT /appearance` |

补充说明：

- 所有预览模型（`/previews/{token}/…`）与网格处理产物（`/mesh/file/{token}.stl`）均带一次性 token 并校验项目归属，不落用户可猜路径。
- 3D 视区拾取到面或边后，视区右上角会出现快捷操作条：边 → 倒圆 / 倒角 / 可变圆角 / 移动边 / 偏置边 / 边法兰 / 沿边扫掠；平面 → 打孔 / 推拉 / 倾斜 / 替换面 / 镜像 / 复制面 / 放样混合；任意面 → 偏置区域 / 曲面加厚 / 删除面 / 抽壳 / 移动面 / 面倒圆（圆柱面另有 阵列面，圆角圆柱面与倒角平面另有 删圆角 / 改圆角），竖直侧面与曲面（圆柱/圆锥）还会出现拔模；以及 直接编辑 / 问 AI；「问 AI」会把拾取元素的类型、标签与中心坐标作为上下文附带到对话请求里（`/chat` 的 `context` 与 `selected` 字段）。
- 所有脚本类操作（AI 预览、草图拉伸、装配、直接编辑等）都仍经同一个受限 worker 沙箱执行：禁止写工作目录之外、禁止联网、禁止派生子进程。

---

### 28. 工程工艺扩展套件（v1.5）

v1.5 在高级编辑工作室中新增 **15 个页签**（左侧共 27 个），把设计链路延伸到可制造性、仿真、出图、导出与团队协作。所有会生成模型的页签都遵守同一套规则：先预览、后应用为新版本，原始版本不受影响；新增能力同时全部暴露为 MCP 工具。

| 页签 | 能力 | 主要接口 |
|---|---|---|
| 注塑DFM | 面向注塑件的可制造性检查：最小/最大壁厚、拔模角与倒扣、深腔、圆角、加强筋厚度、螺丝柱、顶出行程等，输出评分、风险项与修改建议 | `POST /dfm/mold` |
| 3D打印 | 自动枚举候选摆放方向，估算支撑体积、接触面积、悬垂与高度，给出「最佳摆向」并可一键应用为新版本；检测本机切片器（Cura / PrusaSlicer / OrcaSlicer / Bambu Studio 等）做切片估算 | `GET /print3d/slicers`、`POST /print3d/analyze\|slice` |
| 套料CAM | 2D 零件自动排样（支持旋转、间距、边距、每种数量、多张板材、利用率统计，输出 SVG 预览与套料 DXF）；随后生成分层 2D 铣削刀路，支持 GRBL / LinuxCNC / Marlin 后处理，输出 G-code 与 NC 文件 | `POST /nest`、`GET /nest/{token}.svg\|.dxf`、`POST /cam`、`GET /cam/{token}.nc` |
| 标准件 | 参数化标准件库，可预览并直接插入为新版本：外六角头螺栓（GB/T 5782）、内六角圆柱头螺钉（GB/T 70.1）、六角螺母（GB/T 6170）、平垫圈（GB/T 97.1）、深沟球轴承（GB/T 276）、O 形密封圈（GB/T 3452.1）、圆柱销（GB/T 119.1）、工业铝型材（槽 6 / 槽 8）、NEMA 步进电机、直齿圆柱齿轮 | `GET/POST /stdparts` |
| 公差链 | 多尺寸装配公差叠加分析：每个尺寸可设名义值、上/下偏差与分布（正态 / 均匀 / 三角），支持封闭环目标尺寸；同时给出极值法（WC）、均方根法（RSS）与蒙特卡洛模拟（良率、PPM、Cp / Cpk、直方图、各尺寸贡献度） | `POST /tolerance` |
| 导出 | 一站式导出列表：STL / STEP / 3MF（彩色）/ GLB / glTF / USDZ / OBJ+MTL、平面 DXF/SVG、工程图 SVG/DXF/PDF/JSON、BOM CSV、报价单 CSV/PDF（按材料 / 工艺 / 填充率 / 批量）、整包 ZIP | `GET /appearance`；`GET /versions/{v}/model.glb\|gltf\|usdz\|obj\|mtl\|model.3mf?colored=1`、`quote.*`、`package.zip` |
| 自主设计 | 设计 Agent：给定自然语言目标（如「做 100×60×30 的电池盒，壁厚 2mm，带螺丝柱」），Agent 自主循环「改脚本 → 沙箱构建 → 几何/DFM/成本指标评估 → 决定继续或完成」，展示每一轮动作、回复、指标变化、彩色脚本 diff，确认后应用为新版本 | `POST /agent` |
| 有限元 | 线弹性静力分析：从项目实体四面体网格化，按所选固定面与受力面（面 / 方向 / 力 / 重力）求解，输出最大位移、最大 von Mises 应力与位置、安全系数、应力直方图、支反力与结论 | `GET /fea/materials`、`POST /fea` |
| 拓扑晶格 | 拓扑优化：在给定体积分数与载荷/约束下迭代删减低效材料并保留传力路径（输出收敛历史、实体单元数与预览）；晶格填充：把实体替换为 Gyroid / Diamond / Schwarz / Cubic 多孔晶格（可设胞元尺寸、壁厚与最大尺寸） | `POST /topopt`、`POST /lattice` |
| 板壳配合 | 解析 KiCad `.kicad_pcb`（或加载演示板）提取板框、安装孔、连接器、元件高度与限高区；与塑壳内腔、安全间隙、支撑柱、壳体壁厚校核高度/限高/开孔/支撑柱位置，给出通过 / 提醒 / 失败清单，可导出板框 DXF 与布局 SVG | `GET /ecad`、`POST /ecad/parse\|demo\|analyze`、`GET /ecad/board.dxf\|board.svg` |
| 2D/图片 | 2D 轮廓 → 3D：粘贴或上传 SVG（path / polygon / rect / circle / ellipse）或 DXF（闭合多段线 / 圆 / 弧 / 样条），自动识别外轮廓与内孔并拉伸为实体；图片转模型：照片按灰度生成高度浮雕、Logo / 文字按阈值生成平面凸起铭牌，可选 AI 识图自动推荐参数 | `POST /import/2d`、`POST /image-to-model`、`POST /ai/image-to-model` |
| 高级工程图 | 自动出图之上增加：标题栏（图名 / 图号 / 材料 / 设计 / 公司 / 日期）、第一/第三角投影、视图选择、A—A 剖视图（精确轮廓 + 45° 剖面线，可按比例或按坐标 mm 定位，支持自定义法向量）、局部放大图、孔表、形位公差、技术要求，实时预览 SVG 并导出 SVG / DXF / PDF（`POST` 返回 `pdf_url`） | `GET/POST /drawing-adv`、`GET /drawing-adv.svg\|.dxf`、`GET /drawing-adv/preview/{token}.pdf` |
| 单页剖面图 | 沿 X / Y / Z（或自定义法向量）精确剖切模型，输出 A3 单页剖面图（45° 剖面线、尺寸、剖面面积、标题栏），SVG / DXF / PDF；3D 视区支持实时剖切预览 | `POST /section`、`GET /section.svg\|.dxf`、`GET /section/preview/{token}.svg\|.dxf\|.pdf` |
| 运动仿真 | 为装配体生成运动仿真：旋转 / 爆炸动画，按帧计算并在指定间隔做干涉检查，输出逐帧时间轴、碰撞表与 GIF 动图 | `GET/POST /assembly/motion`、`GET /motion/{token}.gif` |
| 实时协作 | 基于 WebSocket 的房间协作：在线成员与颜色、所在页签实时同步、聊天（保留最近历史）、编辑锁（同一目标同时仅一人编辑，抢占时提示持有者）、光标共享；断线自动指数退避重连并回退到成员轮询，鉴权失败 / 满员有明确提示 | `WS /api/projects/{pid}/collab?token=`、`GET /collab/members` |
| 钣金成形 | 钣金成形工艺校核：百叶窗（长宽 / 数量 / 节距 / 翻边）、冲桥、压铆螺母/螺柱（PEM）、沉头/沉孔（含剩余板厚校核）、折弯释放槽、包边/压死边，逐项给出通过 / 提醒与尺寸建议；并可基于上方板厚 / 材料 / 折弯内 R 生成项目展开图（SVG 预览 + DXF 下载） | `POST /sheet/forming-calc`、`POST /sheet/unfold`、`GET /sheet/unfold.dxf\|.svg` |

补充说明：

- 公开分享页新增 **AR / 3D 查看**：iOS 可直接点 USDZ 进入 AR，其他设备可下载 GLB；分享文件列表同时提供 `model.glb` 与 `model.usdz`。
- 3D 打印切片与 AI 识图、自主设计 Agent 依赖本机软件或外部大模型；未配置时其余功能完全离线可用。
- 实时协作需要服务端安装 `websockets`（已列入 `requirements.txt`）以及反向代理透传 WebSocket 升级头（见下方部署示例）。

---

## 界面导览

| 区域 | 内容 |
|---|---|
| 顶栏 | 品牌与版本号、项目 / 模板库 / 计算导航、命令面板（Ctrl K）、主题切换、语言切换（中 / EN）、用户菜单（修改密码 / 退出登录） |
| 仪表盘 | 我的项目、搜索项目、导入备份、导入模型（STEP/STL）、Webhook、操作日志、API Token、从模板创建、新建项目 |
| 模板库 | 分类筛选 + «我的模板» + 导出 / 导入模板包（`.owlpack`）+ 新建代码模板；模板卡片展示参数数量与说明 |
| 计算页 | 6 个选型校核计算器：分组筛选、动态表单、结论 / 结果 / 过程 / 说明、恢复默认值 |
| 工作区 · 顶部 | 项目名、编辑（高级编辑工作室）、2D 工程图、DXF、剖面图、高级工程图、展开图、STL、STEP、脚本、分享、对比、更多、版本切换 |
| 工作区 · 3D | StlViewer：复位 / 线框 / 边线 / 标注 / 自动旋转 / 截图 / 全屏 + 预设视角；底部操作提示；拾取面/边后右上角出现快捷操作条（边：倒圆 / 倒角 / 可变圆角 / 移动边 / 偏置边 / 边法兰 / 沿边扫掠；平面：打孔 / 推拉 / 倾斜 / 替换面 / 镜像 / 复制面 / 放样混合；面：偏置区域 / 曲面加厚 / 删除面 / 抽壳 / 移动面 / 面倒圆，圆柱面：阵列面，圆角面或倒角面：删圆角 / 改圆角；侧面/曲面：拔模；直接编辑 / 问 AI） |
| 工作区 · 左侧 | 浮动特征树（展开 / 折叠 / 收起 / 清除高亮 / 重新解析），图例：加料 / 切除 / 修饰 / 基体·零件 |
| 工作区 · 右侧 | 对话 / 版本 / 参数 / 分析 / 规格 五个标签页 |

---

## 快速开始

环境要求：**Python 3.11+**（推荐 3.12）、**Node.js 18+**、npm。`build123d` 及其 OCCT 依赖以 wheel 形式提供，主流 Windows / Linux / macOS 平台可直接安装。

### 1. 后端

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python run.py --port 8000          # 默认监听 127.0.0.1:8000
```

首次启动会在 `backend/data/` 生成 SQLite 数据库、JWT 密钥与文件目录，并创建默认账号 `admin` / `admin123`。

### 2. 前端开发（热更新）

```bash
cd frontend
npm install
npm run dev                        # http://127.0.0.1:5173，/api 代理到 127.0.0.1:8000
```

### 3. 生产构建（由后端直接托管）

```bash
cd frontend
npm run build                      # 产物在 frontend/dist
```

后端启动时自动探测 `frontend/dist`（或 `CADFORGE_STATIC` 指定的目录），访问 `http://127.0.0.1:8000/` 即可使用完整应用。

### 4. 配置 AI（可选）

```bash
cp backend/config.example.json backend/config.json
```

编辑 `backend/config.json`：

```json
{
  "ai_api": {
    "url": "https://api.deepseek.com/v1/chat/completions",
    "model": "deepseek-chat",
    "api_key": "sk-你的密钥"
  }
}
```

`url` 可以是任意 OpenAI 兼容的 `/chat/completions` 接口。也可以通过环境变量 `CADFORGE_AI_KEY`、`CADFORGE_AI_URL` 覆盖。模型名在 `config.json` 的 `ai_api.model` 中指定。**`config.json` 含密钥，必须加入 .gitignore，且不得放入任何静态目录或公开仓库。**

未配置 AI 时：模板、参数面板、脚本编辑、特征树、点选、分析、工程图、导出、分享等全部可用；AI 对话与「AI 生成」报告不可用（报告自动回退本地规则模板）。

---

## 配置与环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `CADFORGE_CONFIG` | `backend/config.json` | 配置文件路径（含 AI Key，权限建议 600） |
| `CADFORGE_DATA_DIR` | `backend/data` | 数据目录：`cadforge.db`、`files/<项目>/v<N>/`、`jwt_secret.key` |
| `CADFORGE_STATIC` | 自动探测 | 前端构建产物目录（`frontend/dist` 或 `backend/web`） |
| `CADFORGE_HOST` / `CADFORGE_PORT` | `127.0.0.1` / `8000` | 监听地址（`run.py --host/--port` 亦可） |
| `CADFORGE_AI_KEY` / `CADFORGE_AI_URL` | — | 覆盖配置文件中的 AI Key / URL（模型名在 `ai_api.model` 中指定） |
| `CADFORGE_JWT_SECRET` | 自动生成 | 不设置则首次启动生成并保存到数据目录 |
| `CADFORGE_DEFAULT_USER` | `admin` | 默认管理员用户名；不存在时自动创建，设为空字符串关闭。已存在的同名用户不会重置密码 |
| `CADFORGE_DEFAULT_PASSWORD` | `admin123` | 默认管理员密码（仅在自动创建时生效） |

其它内置限制：单次脚本执行超时 60 秒（`WORKER_TIMEOUT`）、模型包围盒最大边长 2000 mm（`MAX_DIM_MM`）、生成失败自动重试 1 次（`MAX_ATTEMPTS = 2`）、AI 调用超时 180 秒（`AI_TIMEOUT`）、JWT 有效期 30 天。

---

## 建模脚本模型与沙箱

AI、模板和手动编辑生成的脚本均为 **build123d 参数化 Python 脚本**，在独立子进程中执行：

```
python -I app/worker.py code.py out.stl workdir out.step out.dxf out.flat.svg out.drawing.json out.pick.bin
```

- **可用库**：`build123d`、`cadlib`（外壳/孔/凸台/槽等常用封装）、`sheetlib`（钣金折弯与展开）、`mechlib`（齿轮、带轮、法兰、阶梯轴、轴承座等）、`gb`（GB 标准查表）以及标准 `math` 等计算模块。
- **输出约定**：把最终实体赋值给 `result`（单个实体或实体列表）；钣金件可额外设置 `flat` 为展开实体。
- **沙箱**：worker 以 `python -I` 隔离模式启动，通过审计钩子（`sys.addaudithook`）：
  - 禁止网络访问（`socket.connect/bind/sendto/getaddrinfo`、`urllib.Request` 等）；
  - 禁止子进程与进程控制（`subprocess.Popen`、`os.system`、`os.exec*`、`os.fork`、`os.kill` 等）；
  - 禁止读写工作目录（workdir）之外的文件；
  - 仅允许白名单模块导入，移除 `open`、`eval`、`exec`、`compile`、`input`、`exit` 等内建函数。
- **主进程校验**：产物体积 > 0、包围盒 ≤ 2000 mm、几何有效性与水密性；失败时把错误信息回传给 AI 自动修正。
- **拾取数据**：worker 同时导出 `pick.bin`（`CFPK` 格式：`"CFPK" | u32 版本 | u32 metaLen | u32 nTri | u32 nEdgePts | meta JSON | Float32 顶点 | Uint32 三角面归属 | Float32 边点`），供前端 3D 点选面/边使用；上限 8 MB、6000 面、4000 边。

> 沙箱用于防止生成脚本误用系统资源，并非面向恶意代码的强安全边界；请勿开放不可信用户的注册，或将其部署在不受信任的网络中。

---

## 项目结构

```
cadforge/
├── backend/                       # FastAPI 后端
│   ├── run.py                     # 启动入口：python run.py [--host] [--port]
│   ├── requirements.txt           # 固定版本依赖
│   ├── config.example.json        # 配置示例（复制为 config.json 填 API Key，勿提交）
│   └── app/
│       ├── main.py                # FastAPI 入口、/api/health、SPA 静态托管
│       ├── config.py              # 路径 / AI 配置 / JWT 密钥 / 限制参数
│       ├── database.py models.py security.py schemas.py service.py
│       ├── categories.py          # 5 大分类定义
│       ├── prompts.py llm.py      # 提示词与 LLM 调用（OpenAI 兼容接口）
│       ├── generation.py          # 对话建模 / 外观方案 / 确认生成 / 自动修正
│       ├── templates.py           # 40 个内置参数化模板
│       ├── utemplates.py          # 我的模板 / 代码模板
│       ├── calc.py                # 6 个机械选型校核计算器（轴承/螺栓/轴/齿轮/弹簧/梁）
│       ├── webhooks.py            # Webhook 异步投递与 HMAC 签名
│       ├── params.py              # 顶层数字常量解析为参数
│       ├── worker.py              # 沙箱子进程：受限执行建模脚本并导出
│       ├── runner.py              # 主进程调用 worker、校验产物
│       ├── cadlib.py              # 塑胶/通用建模封装
│       ├── sheetlib.py            # 钣金折弯、展开、DXF/SVG 展开图
│       ├── mechlib.py             # 机械零件建模
│       ├── gb.py                  # GB 标准查表
│       ├── materials.py           # 19 种材料、6 种工艺、成本与 DFM 估算
│       ├── drawing.py             # 2D 工程图 SVG 渲染
│       ├── drawing_dxf.py         # 2D 工程图 DXF（ezdxf，R2010）
│       ├── exports.py threemf.py  # 3MF、PDF、BOM、报价单（CSV/PDF）、ZIP 等导出
│       ├── tracer.py              # 特征树追踪与着色高亮
│       ├── script_edit.py         # v1.3：特征定位/参数改写/重排/插入/回滚
│       ├── sketch_solver.py       # v1.3：约束草图求解与拉伸/旋转/扫掠/放样
│       ├── assembly.py            # v1.3：项目零件装配、配合与干涉检查
│       ├── sheet_adv.py           # v1.3：钣金折弯表与展开计算
│       ├── mesh_adv.py            # v1.3：网格分析、壁厚/悬垂检测与修复简化
│       ├── dfm_mold.py            # v1.5：注塑模 DFM（壁厚/拔模/倒扣/深腔/加强筋/螺丝柱/顶出）
│       ├── print3d.py             # v1.5：3D 打印摆向评分与切片器对接
│       ├── nest_cam.py            # v1.5：2D 套料排版与 2.5D 铣削刀路 / G-code 后处理
│       ├── stdparts.py            # v1.5：标准件库（紧固件/轴承/O 形圈/销/铝型材/步进电机/齿轮）
│       ├── tolerance.py           # v1.5：公差链（极值 / RSS / 蒙特卡洛 / Cp·Cpk / 贡献度）
│       ├── agent.py               # v1.5：自主设计 Agent（改脚本-构建-评估循环）
│       ├── fea.py topopt.py       # v1.5：线弹性有限元；拓扑优化与晶格填充
│       ├── ecad.py                # v1.5：KiCad PCB 解析与板壳配合校核
│       ├── import2d.py            # v1.5：SVG/DXF 轮廓拉伸；图片转浮雕/铭牌
│       ├── drawing_adv.py         # v1.5：高级工程图（标题栏/剖视/局部放大/孔表/形位公差）
│       ├── motion.py              # v1.5：装配运动仿真与 GIF 输出
│       ├── collab_ws.py           # v1.5：WebSocket 实时协作房间与成员轮询接口
│       ├── mesh_formats.py        # v1.5：GLB / glTF / USDZ / OBJ+MTL 与彩色 3MF 导出
│       ├── vendor/segno/          # 内置二维码库（BSD-3-Clause）
│       └── routers/               # auth projects generate files templates extra calc advanced craft
├── frontend/                      # Vue 3 + TypeScript 前端
│   ├── index.html package.json package-lock.json vite.config.ts tsconfig.json
│   ├── public/                    # manifest.webmanifest、sw.js、icons/
│   ├── scripts/gen_icons.py       # 生成 PWA / Apple Touch 图标
│   ├── src/
│   │   ├── api.ts router.ts stores/auth.ts toast.ts themes.ts md.ts styles.css
│   │   ├── views/                 # Login / Dashboard / Templates / Workspace / Share / Calc
│   │   └── components/            # StlViewer ChatPanel ConceptCard VersionPanel
│   │                              # FeatureTreePanel ParamPanel AnalysisPanel
│   │                              # CompareModal ShareModal CommandPalette TopBar ...
│   │       └── studio/            # 高级编辑工作室：EditStudioModal + 27 个面板 + SketchCanvas
│   │                              # v1.5 新增：DfmPanel PrintPanel NestPanel StdPartsPanel TolPanel ExportPanel AgentPanel
│   │                              #   FeaPanel TopoptPanel EcadPanel Import2dPanel DrawingAdvPanel MotionPanel
│   │                              #   RealtimePanel FormingPanel + craftUtil.ts
│   └── dist/                      # npm run build 产物（不入库）
├── mcp_server.py                  # MCP stdio 服务器（52 个工具，仅标准库）
├── tests/                         # 自动化测试：smoke / remote_check / v11_check / v12_check / v13_check / v15_check / mcp_check / ui_check / v11_ui_check / mobile_check
├── examples/                      # 示例模型脚本
│   ├── remote/                    # 手持遥控器：后壳 / 前盖 / 按键 / 电池盖 + 整机装配
│   ├── camera/                    # 枪式摄像头：机身 / 前盖 / 遮阳罩 / 壁挂支架 + 整机装配
│   ├── make_assembly.py           # 由零件脚本合并生成 00_assembly.py 整机装配
│   ├── run_demo.py                # 本地沙箱跑通全部示例，输出到 examples/_out/
│   └── publish_demo.py            # 把示例发布到运行中的实例（我的模板 + 演示项目）
├── docs/                          # 文档资源
│   ├── images/                    # 界面截图（23 张）
│   └── animations/                # 功能演示 GIF（3 个）
├── .gitignore
├── LICENSE
└── README.md / README.en.md
```

---

## HTTP API 概览

所有接口以 `/api` 为前缀。除 `/api/health`、`/api/categories`、`/api/meta`、注册/登录与公开分享接口外，均需要 `Authorization: Bearer <JWT 或 API Token>`。文件接口同样鉴权并校验资源归属。

| 模块 | 方法与路径 | 说明 |
|---|---|---|
| 系统 | `GET /api/health` | `{ok, app, version, ai_configured}` |
| | `GET /api/categories` / `GET /api/meta` | 分类、材料与工艺等元数据 |
| 认证 | `POST /api/auth/register` `POST /api/auth/login` `GET /api/auth/me` `POST /api/auth/change-password` | 注册、登录、当前用户、修改密码 |
| 项目 | `GET/POST /api/projects` `GET/PATCH/DELETE /api/projects/{pid}` | 列表、创建、详情、重命名、删除 |
| | `POST /api/projects/from-template` | 从内置/我的模板创建项目并生成首版 |
| | `POST /api/projects/{pid}/run` `POST /api/projects/{pid}/restore` | 运行脚本生成新版本；恢复到指定版本 |
| | `POST /api/projects/batch` | 批量生成 |
| | `GET /api/projects/{pid}/export` `POST /api/projects/import` | 项目备份导出 / 导入 |
| | `POST /api/projects/import-model` | 导入 STEP / STL 模型为新项目（Base64，≤ 40 MB） |
| 生成 | `POST /api/projects/{pid}/chat` | AI 对话建模（或外观方案） |
| | `POST /api/projects/{pid}/concepts/{cid}/confirm` | 确认外观方案生成最终模型 |
| 模板 | `GET /api/templates` `GET /api/templates/{tid}` `POST /api/templates/{tid}/build` | 内置模板列表、详情、用参数构建 |
| 我的模板 | `GET/POST /api/user-templates` `DELETE /api/user-templates/{tid}` | 我的模板 CRUD |
| | `GET /api/user-templates/export?download=1` `POST /api/user-templates/import` | 导出 / 导入 `.owlpack` 模板包（`overwrite` 可选） |
| | `POST /api/projects/{pid}/save-template` | 将项目当前版本另存为我的模板 |
| 计算 | `GET /api/calc` `POST /api/calc/{key}` | 计算器清单；执行选型校核计算 |
| | `GET /api/projects/{pid}/versions/{v}/quote.csv` `…/quote.pdf` | 报价单 CSV / PDF（`material` `process` `infill` `batch` 查询参数） |
| 参数/特征 | `GET/POST /api/projects/{pid}/params` | 解析参数；提交参数重建 |
| | `GET /api/projects/{pid}/versions/{v}/tree` | 特征树 |
| | `GET /api/projects/{pid}/versions/{v}/tree/hl/{sid}.stl` | 特征着色高亮 STL |
| | `GET /api/projects/{pid}/versions/{v}/pick.bin` | 面/边拾取数据 |
| 分析 | `GET /api/materials` | 材料与工艺库 |
| | `GET /api/projects/{pid}/analysis` | DFM、成本、质量、时间、评分 |
| | `POST /api/projects/{pid}/review` `POST /api/projects/{pid}/process-doc` | 审图报告 / 工艺单（Markdown） |
| 对比 | `GET /api/projects/{pid}/compare` | 版本指标、特征与脚本对比 |
| 文件 | `GET /api/projects/{pid}/versions/{v}/{name}` | `model.stl` `model.step` `flat.dxf` `flat.svg` `drawing.json` `drawing.svg` `drawing.dxf` `model.3mf`（`?colored=1&color=`）`model.glb` `model.gltf` `model.usdz` `model.obj` `model.mtl` `drawing.pdf` `bom.csv` `quote.csv` `quote.pdf` `package.zip` |
| | `GET /api/projects/{pid}/concepts/{cid}/model.stl` | 外观方案预览模型 |
| 分享 | `POST/GET /api/projects/{pid}/shares` `DELETE /api/projects/{pid}/shares/{sid}` `DELETE /api/shares/{sid}` | 创建、列出、撤销分享 |
| | `GET /api/public/share/{token}` `…/qr.svg?origin=` `…/{name}` | 公开只读信息、二维码、文件下载 |
| 集成 | `GET/POST /api/tokens` `DELETE /api/tokens/{tid}` | API Token 管理 |
| | `GET /api/activity?limit=&kind=&project_id=` | 操作日志 |
| | `GET/POST /api/webhooks` `DELETE /api/webhooks/{wid}` `POST /api/webhooks/{wid}/test` | Webhook 管理、删除与测试投递 |
| 高级编辑 | `GET /api/projects/{pid}/features` `POST …/features/edit\|insert\|reorder\|rollback` | 特征参数直改、抑制恢复、重排、回滚、插入 |
| | `GET/POST /api/projects/{pid}/variables` | 尺寸变量读取与更新 |
| | `POST /api/projects/{pid}/pick-op` `POST …/direct-op` | 面/边拾取操作（倒圆/非对称倒角/删除与调整圆角倒角/删除面（自动愈合）/打孔（沉头/埋头/螺纹/锥形）/抽壳（向内/向外）/推拉/偏置区域/旋转面（倾斜）/拔模/替换面/镜像/阵列面（线性/圆周/镜像）/分割/修剪/缩放/整体偏置/平移/旋转/筋板/简化体/移动面/移动边/偏置边/可变圆角/面倒圆/复制面/曲面加厚/边法兰/面间放样/沿边扫掠/清理/布尔（加/减/相交，方块/圆柱/圆锥）） |
| | `GET/POST/PATCH/DELETE /api/projects/{pid}/configs…` `POST …/configs/compare` `…/rebuild-all` `GET …/configs/export.csv` | 配置表管理与批量重建 |
| | `GET/PUT /api/projects/{pid}/sketch` `POST …/sketch/solve\|build` `GET /api/sketch/default` `POST /api/sketch/project` | 约束草图保存、求解、生成实体与投影 |
| | `GET/PUT /api/projects/{pid}/assembly` `POST …/assembly/mates/apply\|explode\|preview` `GET …/assembly/preview.stl` | 装配、配合（对齐/距离/同轴/相切/贴合）、特征提取、干涉、爆炸与预览 |
| | `GET/PUT /api/projects/{pid}/sheet` `POST …/sheet/calc` `GET …/sheet/export.csv` | 钣金折弯表、展开计算与导出 |
| | `GET /api/projects/{pid}/mesh/analyze` `POST …/mesh/process` `GET …/mesh/file/{token}.stl` | 网格分析、修复/简化与下载 |
| | `GET/POST /api/projects/{pid}/branches` `POST …/branches/{bid}/commit\|checkout\|merge` `DELETE …/branches/{bid}` | 分支创建、提交、检出、合并、删除 |
| | `GET/POST /api/projects/{pid}/comments` `PATCH/DELETE /api/comments/{cid}` | 评论批注 |
| | `GET/POST /api/projects/{pid}/snapshots` `POST …/snapshots/{sid}/restore` `DELETE …/snapshots/{sid}` | 快照保存、恢复、删除 |
| | `GET/PUT /api/projects/{pid}/drawing` | 2D 工程图标题、标注与技术要求编辑 |
| | `POST /api/projects/{pid}/ai/preview` `POST …/code/preview\|apply` `GET …/previews/{token}/model.stl\|step` | AI 修改预览、脚本预览与应用 |
| | `GET/PUT /api/projects/{pid}/appearance` | 材质外观方案读取与保存 |
| 工艺扩展（v1.5） | `POST /api/projects/{pid}/dfm/mold` | 注塑模 DFM 分析（评分、壁厚、拔模、倒扣、深腔、加强筋、螺丝柱、顶出） |
| | `GET /api/projects/{pid}/print3d/slicers` `POST …/print3d/analyze\|slice` | 本机切片器清单；3D 打印最佳摆向分析与切片估算 |
| | `POST /api/projects/{pid}/nest` `GET …/nest/{token}.svg\|.dxf` | 2D 套料排版、预览与 DXF 下载 |
| | `POST /api/projects/{pid}/cam` `GET …/cam/{token}.nc` | 生成铣削刀路（G-code / NC 下载） |
| | `GET/POST /api/projects/{pid}/stdparts` | 标准件清单与参数化构建（`apply=true` 插入为新版本） |
| | `POST /api/projects/{pid}/tolerance` | 公差链分析（极值 / RSS / 蒙特卡洛） |
| | `POST /api/projects/{pid}/agent` | 自主设计 Agent（`apply=false` 返回预览与脚本，`apply=true` 应用为新版本） |
| | `GET /api/projects/{pid}/fea/materials` `POST …/fea` `POST …/topopt` `POST …/lattice` | 有限元材料与面列表；静力分析；拓扑优化；晶格填充 |
| | `GET /api/projects/{pid}/ecad` `POST …/ecad/parse\|demo\|analyze` `GET …/ecad/board.dxf\|board.svg` | ECAD 板壳配合：保存的参数、KiCad 解析、演示板、配合校核与板框导出 |
| | `POST /api/projects/{pid}/import/2d` `POST …/image-to-model` `POST …/ai/image-to-model` | SVG/DXF 轮廓拉伸；图片转浮雕/铭牌；AI 识图推荐参数 |
| | `GET/POST /api/projects/{pid}/drawing-adv` `GET …/drawing-adv.svg\|.dxf` | 高级工程图配置、生成、预览与下载 |
| | `POST /api/projects/{pid}/section` `GET …/section.svg\|.dxf` | 单页剖面图生成（`axis` / `pos` / `frac` / `normal`）与直接下载 |
| | `GET /api/projects/{pid}/section/preview/{token}.svg\|.dxf\|.pdf` | 剖面图预览 / 下载（SVG、DXF、A3 PDF） |
| | `GET/POST /api/projects/{pid}/assembly/motion` `GET …/motion/{token}.gif` | 装配运动仿真（旋转 / 爆炸）与 GIF 下载 |
| | `WS /api/projects/{pid}/collab?token=&tab=` `GET …/collab/members` | WebSocket 实时协作；成员轮询兜底 |
| | `POST /api/projects/{pid}/sheet/forming-calc` `POST …/sheet/unfold` `GET …/sheet/unfold.dxf\|.svg` | 钣金成形工艺校核；按折弯表展开与下载 |

---

## 部署指南

Owl-cad 是标准 FastAPI 应用，任何能运行 Python 的环境均可部署。推荐架构：

```
浏览器 ──HTTPS──▶ Nginx ──┬─ /            → 前端静态目录 web/（SPA 回退 index.html）
                          └─ /api/        → uvicorn 127.0.0.1:8000（读写超时 300s）
```

### 示例：Linux + systemd + Nginx

```bash
# 1) 目录
sudo mkdir -p /opt/owlcad/{web,backend,data}
sudo useradd -r -s /usr/sbin/nologin owlcad

# 2) 代码与虚拟环境
sudo cp -r backend/* /opt/owlcad/backend/
python3 -m venv /opt/owlcad/venv
/opt/owlcad/venv/bin/pip install -r /opt/owlcad/backend/requirements.txt

# 3) 前端构建
cd frontend && npm ci && npm run build
sudo cp -r dist/* /opt/owlcad/web/

# 4) AI 配置（放在静态根目录之外，权限 600）
sudo cp backend/config.example.json /opt/owlcad/config.json
sudo chmod 600 /opt/owlcad/config.json      # 然后填入真实 api_key
sudo chown -R owlcad:owlcad /opt/owlcad
```

`/etc/systemd/system/owlcad.service`：

```ini
[Unit]
Description=Owl-cad
After=network.target

[Service]
User=owlcad
WorkingDirectory=/opt/owlcad/backend
Environment=CADFORGE_CONFIG=/opt/owlcad/config.json
Environment=CADFORGE_DATA_DIR=/opt/owlcad/data
Environment=CADFORGE_STATIC=/opt/owlcad/web
Environment=CADFORGE_JWT_SECRET=请替换为随机长字符串
# 首次创建管理员账号（已存在则不会重置密码）
Environment=CADFORGE_DEFAULT_USER=admin
Environment=CADFORGE_DEFAULT_PASSWORD=请替换为强密码
ExecStart=/opt/owlcad/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

> 由于工作目录是 `backend/`，`ExecStart` 也可以直接用 `/opt/owlcad/venv/bin/python run.py --port 8000`。

Nginx 站点片段（`Upgrade` / `Connection` 两行用于透传实时协作 WebSocket，`websockets` 已随 `requirements.txt` 安装）：

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 443 ssl;
    server_name cad.example.com;
    ssl_certificate     /etc/ssl/certs/cad.example.com.pem;
    ssl_certificate_key /etc/ssl/private/cad.example.com.key;

    root /opt/owlcad/web;
    index index.html;
    client_max_body_size 64m;

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }

    location = /sw.js               { add_header Cache-Control "no-cache"; }
    location = /manifest.webmanifest { add_header Cache-Control "no-cache"; }
    location = /index.html          { add_header Cache-Control "no-cache"; }
    location /assets/               { add_header Cache-Control "public, max-age=31536000, immutable"; }
    location /icons/                { add_header Cache-Control "public, max-age=604800"; }

    location / { try_files $uri $uri/ /index.html; }
}
```

完成后 `sudo systemctl enable --now owlcad && sudo nginx -s reload`。备份只需打包 `/opt/owlcad/data/` 与 `/opt/owlcad/config.json`。

---

## 测试

```bash
# 在仓库根目录执行（测试脚本会自动定位 backend/）
python tests/smoke.py                      # 后端接口冒烟（假 LLM + 临时数据目录）
python tests/remote_check.py               # 部署后自检（不调用 LLM）
python tests/v11_check.py                  # v1.1 扩展功能接口回归（分享、Token、备份、分析等）
python tests/v12_check.py                  # v1.2 扩展功能接口回归（计算器、报价单、模板包、模型导入、Webhook、40 模板）
python tests/v13_check.py                  # v1.3 高级编辑接口回归（特征、变量、直接编辑、配置表、草图、装配、钣金、网格、分支、评论、快照、工程图、AI 预览、外观）
python tests/v15_check.py                  # v1.5 工艺扩展接口回归（注塑 DFM、3D 打印、套料 CAM、标准件、公差链、有限元、拓扑/晶格、ECAD、2D/图片导入、高级工程图、运动仿真、实时协作、钣金成形、Agent、多格式导出与 AR）
python tests/mcp_check.py                  # MCP Server 端到端测试（临时服务 + stdio 驱动 52 个工具）
python tests/ui_check.py http://127.0.0.1:8000            # Playwright 端到端 UI 检查（桌面 1600×1000）
python tests/ui_check.py http://127.0.0.1:8000 --chat     # 同上，并调用真实 AI 对话
python tests/v11_ui_check.py http://127.0.0.1:8000        # v1.1 扩展功能 UI 检查
python tests/mobile_check.py http://127.0.0.1:8000        # 移动端布局 + PWA 注册/缓存/离线外壳
```

需要 `PYTHONIOENCODING=utf-8`（Windows 控制台 GBK）。UI 测试使用 Playwright + 本机 Edge（`channel="msedge"`）。测试使用临时数据目录，不污染正式数据。

---

## 示例脚本

`examples/` 提供两套完整示例，全部用与线上相同的沙箱 runner 执行：

- `examples/remote/`：手持遥控器 — 后壳、前盖、按键、电池盖 + 整机装配
- `examples/camera/`：室内枪式摄像头 — 机身、前盖、遮阳罩、壁装支架 + 整机装配
- `examples/run_demo.py`：本地跑通全部零件并输出 STL/STEP/图纸到 `examples/_out/`
- `examples/make_assembly.py`：生成整机装配的模型脚本（`00_assembly.py`）
- `examples/publish_demo.py`：把示例发布到运行中的 Owl-cad 实例，可用环境变量 `CF_BASE`（默认 `http://127.0.0.1:8000`）、`CF_USER`、`CF_PASS` 指定地址与账号

```bash
python examples/run_demo.py
CF_BASE=http://127.0.0.1:8000 CF_USER=admin CF_PASS=admin123 python examples/publish_demo.py
```

---

## 常见问题

**Q：没有配置 AI 能用吗？**
可以。模板库、参数调整、手动脚本、特征树、点选、工程图、展开图、导出、分析（本地规则报告）与分享都不依赖 AI。

**Q：支持哪些 AI 模型？**
任何提供 OpenAI Chat Completions 兼容接口的模型都能接入，在 `config.json` 的 `ai_api.url` 与 `model` 中指定即可。提示词按中文工程语境设计，中文模型效果通常更好。

**Q：为什么生成的模型尺寸不对或脚本报错？**
系统会把编译/几何错误自动回传给 AI 修正一次；仍不理想时可在对话中补充更明确的尺寸与结构，或打开「脚本」直接修改，也可以从模板出发在参数面板中微调。

**Q：3D 点选看不到数据？**
点选数据 `pick.bin` 在生成时创建，仅对 v1.1 之后的新版本可用；旧版本或超过上限（6000 面 / 4000 边 / 8MB）的复杂模型可能不提供点选。

**Q：分享链接会泄露脚本源码吗？**
不会。公开接口 `GET /api/public/share/{token}` 只返回标题、版本号、KPI 与可下载文件，不返回脚本内容；撤销或过期后立即失效。

**Q：导入的 STEP / STL 模型能参数化修改吗？**
STL 是三角网格，不含参数化信息，只能查看、分析、出图与导出；STEP 导入后会转成实体并生成指标，可直接查看、分析与导出，也可以在对话中让 AI 参考原模型尺寸重新生成参数化脚本。真正的参数化编辑请优先使用模板或让 AI 建模。

**Q：选型校核计算器的结果能直接用于正式设计吗？**
计算器采用简化工程经验公式，用于方案阶段的快速估算与选型对比；正式设计请以国家标准、有限元分析和厂家样本为准。

**Q：怎么升级？**
替换代码、重新 `pip install -r requirements.txt` 与 `npm run build` 即可，`data/` 目录与 `config.json` 保持不动。会新增字段时数据库自动兼容旧库。

---

## 安全建议

- 首次登录后立即修改默认密码 `admin123`；生产环境通过 `CADFORGE_DEFAULT_PASSWORD` 指定强密码。
- `config.json` 含 AI API Key：权限设为 `600`，放在静态目录之外，**永远不要提交到版本库、打包进前端产物或发送给他人**。
- `backend/data/` 包含数据库、模型文件与 JWT 密钥，同样不入库、不对外暴露；`.gitignore` 已排除。
- 建议通过 HTTPS 反向代理对外提供服务；服务监听 `127.0.0.1`。
- 如开放注册，请评估沙箱边界（见[建模脚本模型与沙箱](#建模脚本模型与沙箱)）；自用或小团队使用时建议关闭公开注册入口或置于内网/VPN 之后。
- 定期备份 `data/` 与 `config.json`；可使用项目的「导出备份」功能做单项目归档。
- Webhook 只会向你自己配置的 URL 发起出站请求，请只填写可信地址；配置签名密钥后，接收端应校验 `X-OwlCAD-Signature`。MCP Server 的 API Token 仅通过环境变量传入，不要写入配置文件或提交到版本库。

---

## 第三方组件

Owl-cad 使用了以下优秀的开源项目，感谢它们的作者与社区：

- **后端**：FastAPI、Uvicorn、SQLAlchemy、PyJWT、httpx、build123d / OpenCASCADE（OCCT）、ezdxf、lib3mf、NumPy、SciPy、Matplotlib、Pillow、websockets（BSD-3-Clause，实时协作）、segno（BSD-3-Clause，内置于 `backend/app/vendor/segno`，许可证见同目录 `LICENSE`）
- **前端**：Vue 3、Vue Router、Pinia、Three.js、Vite、TypeScript
- **标准参考**：GB/T 6170、GB/T 70.1、GB/T 5782、GB/T 119.1、GB/T 1096、GB/T 276 等紧固件与轴承标准尺寸表

各组件版权归其各自作者所有，遵循各自的开源许可证。

---

## 许可证

本项目以 [MIT License](LICENSE) 开源，Copyright (c) 2026 Owl-cad contributors。

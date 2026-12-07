# AI 漫剧自动化生产平台・一期复现设计文档

日期：2026-12-07 ｜ 状态：待批准 ｜ 时间盒：2–3 天（AI 执行开发） ｜ 路线：A 垂直切片先行

## 1. 意图与背景

依据两份项目表述文档（`docs/漫剧平台-项目展示-面试版.md`、`docs/项目表述-纯文本.md`），在 `D:\dev\ideaWork\aigc-manju` 从零复现一个**真实可运行**的 AI 漫剧生产线，用于求职面试展示。面试官追问的每个机制（事件状态机、幂等去重、崩溃恢复、机械判据、预算预占、回归门）都要能在代码里指出实现、在本机现场跑出来。

**验收线（用户已确认）**：一期 = 完整链路本机可用 + git 版本历史；六模块全部进一期做最小可用版；媒体 / LLM 走 Provider 抽象，mock 默认、真实接口预留（真实测试时间另议）；规模数字（138 判据 / 124 API / 4296 测试 / 28 规则块 / 20 套评测）为二期补齐目标，一期不凑数。

## 2. 目标 / 非目标 / 反目标

**目标**



* 端到端：建项目 → 市场分析 → 故事开发 → 分镜与资产 → 样片 → 全量出片 → 带字幕可播放 mp4 → 账单对账，全程在工作台点击推进，9 个人工门真实挂起 / 放行。

* 「Java 管状态、Python 管内容」的双语言架构真实成立，三个 Schema 是唯一跨语言边界。

* 三个面试王牌用例一期必须有：崩溃恢复（kill 子进程后续跑不二次扣费）、幂等去重（重复投递 0 重复扣费）、时长求解器性质测试（20–97s 逐 0.5s 扫描零失败）。

* git 按里程碑提交，历史可佐证独立开发过程。

**非目标（二期）**



* 判据补到 138 条、API 补到 124 个、评测补到 20 套 254 条、规则块补到 28 个。

* 真实 Seedance /gpt-image/ DeepSeek 计费运行与成本实测。

* Docker Compose 容器化、公网部署、MCP server 对外暴露。

* 多集并行压测调优（一期保留并发防护实现，不做大规模压测）。

**反目标（出现即算失败）**



* 状态被业务代码直接 UPDATE（绕过事件）。

* mock 模式下链路造假：人工门、账本、判据任何一处走「假通过」旁路。

* 为了赶工期把王牌用例砍掉。

## 3. 约束与已核实事实



| 项           | 结论                                                                                   |
| ----------- | ------------------------------------------------------------------------------------ |
| JDK         | JAVA\_HOME=JDK17（`D:\dev\sdk\jdk17`）；`D:\dev\sdk\jdk-21_windows-x64_bin` 待确认可用后优先 21 |
| Spring Boot | 4.1.3（Maven Central 已发布，基线 Java 17+），与文档口径 4.1 一致                                    |
| Maven       | 3.9.4（`D:\dev\sdk\apache-maven-3.9.4`）                                               |
| Python      | 3.14.6（`D:\dev\sdk\python-3.14.6`），与文档口径一致；依赖管理用 uv                                  |
| Node        | v22.23.2，npm 源 npmmirror                                                             |
| Git         | 2.53（`C:\Program Files\Git`）                                                         |
| FFmpeg      | 未装，D1 由执行方下载安装（winget 或静态构建），剪辑层硬依赖                                                  |
| Docker      | 不装，一期本机进程直跑                                                                          |
| 存储          | SQLite WAL，单写者 = Java 控制面；Python 只写产物文件，结果经信封回传由 Java 入库                             |
| 网络          | npmmirror / 清华 PyPI / GitHub 连通已验证                                                   |

## 4. 路线选择（已与用户确认）



* **A 垂直切片先行（选定）**：D1 内打通最薄端到端线，之后横向补齐六模块。第 1 天结束即有可演示版本；集成风险最早暴露；时间不够砍「量」不砍「链路」。

* B 横向按模块：每模块一次到位，但演示出现晚、跨语言联调风险后置，紧时间盒下风险最高。

* C 前端先行假后端：页面最快成型，但与「机制真实」的核心卖点倒置，否决。

## 5. 架构与仓库布局

三进程 + 前端，与文档服务拆分一致（eval-runner、mcp-server 一期为命令行 / 预留）：



```
aigc-manju/
├── docs/                    # 表述原文、本设计、实施计划、里程碑记录
├── contracts/               # 跨语言唯一契约（双向校验共用）
│   ├── task-envelope.schema.json
│   ├── result-envelope.schema.json
│   └── artifact-ref.md      # ref://<类型>/<run>/<步骤> 规范
├── control-plane/           # Java 21 + Spring Boot 4.1.3 + Maven，端口 8080
│   └── (DAG / 7态状态机 / 人工门 / 幂等 / 预算令牌 / REST API / SQLite 唯一写者)
├── agent-runtime/           # Python 3.14 + LangGraph + Pydantic，子进程 stdin/stdout
│   └── (task_type 路由 / 各环节子图 / 机械判据 / 时长求解器 / 规则块装配器)
├── media-gateway/           # Python + FastAPI，端口 8001
│   └── (Provider 四通道抽象 / mock+real 适配器 / 账本幂等 / FFmpeg 剪辑 / 视觉度量)
├── eval-runner/             # pytest 参数化评测，命令行触发
├── studio-web/              # React 19 + TS + Vite + Tailwind 4 + React Query，5173
├── skills/L1/               # 规则块 md（YAML front-matter 元数据）
└── data/                    # SQLite + 按 run 隔离产物（.gitignore）
```

**跨语言契约**（字段与文档时序一致）：



* TaskEnvelope：`taskId, idempotencyKey, taskType, runNo, stepKey, revisionNo, upstreamRefs[], budget, payload`

* ResultEnvelope：`taskId, status(ok|insufficient_evidence|failed), artifacts[], judgeReport, assemblyManifest, error`

* 幂等键：`sha256(runNo + stepKey + revisionNo + 上游产物指纹)`；结果去重：canonical JSON（`sort_keys, separators`）→ sha256 指纹比对 `wf_event`。

* Java 出站与 Python 入站用同一份 JSON Schema 双向校验，版本不匹配拒绝执行。

**数据库**：文档 24 张表一期全部建齐（建表成本低、表结构即叙事资产）：wf\_run /wf\_step/wf\_event /artifact\_version/storyboard /shot\_spec/judge\_rule /judge\_result/asset\_anchor /asset\_ref\_image/prop\_ledger /identity\_check/budget\_token /gen\_task/price\_table /reconcile\_record/eval\_suite /eval\_case/eval\_run /eval\_result/skill\_block /skill\_block\_meta/task\_type\_binding /assembly\_log。SQLite 落地，DDL 按文档 MySQL 规范双份留存。

## 6. 六模块一期最小版定义

### 模块一・控制面（全量机制，规模缩小）



* 7 态状态机（PENDING/READY/RUNNING/WAITING\_GATE/SUCCEEDED/FAILED/ESCALATED），状态只由事件推进；四阶段 DAG 一期约 20 节点、9 人工门全保留。

* 事件追加 + seq\_no 回放恢复；幂等键派生；修订预算初审 + 2 轮用尽转人工；预算令牌原子预占（BEGIN IMMEDIATE + version 乐观锁）。

* API 一期约 30 个核心端点（runs/gates/timeline/storyboards/assets/media/evals/skills 八类资源），文档接口签名照抄。

* 验收：kill 子进程三点位（提交前 / 提交后 / 回执前）恢复用例全绿；重复投递 0 重复扣费用例全绿。

### 模块二・规格引擎（算法全量，判据子集）



* ShotSpec Pydantic 封闭枚举（景别 / CAM1–4 / 运动 / 光源 / 起止态 / 道具持有者 / 生成单元）。

* 时长求解器完整实现：分组枚举 + 水位填充 + 余数铺排 + 邻域爬山；性质测试 20–97s 逐 0.5s 扫描零失败。

* 机械判据一期 30–40 条，每类事故至少一条代表（一镜一动作、相邻重复动作、场景锚一致、道具接续、时长合计、枚举封闭、引用存在性…），fail-closed + 镜号 + 改法。

* 定向修订只重写被打回镜头，其余冻结。

* 验收：对故意写坏的分镜能精确打回并单镜修复。

### 模块三・一致性（三层防线全部真实）



* 锚点登记（@CHR/@SCN/@PRP）+ 三视图 + 身份锁可开关；尾帧链用 FFmpeg 真实截尾帧传递末状态。

* 结构校验：锚点存在性、场景锚与镜头文本一致、道具三态账本逐镜接续。

* 视觉度量真实跑：FFmpeg 抽帧 → YuNet 检脸 → SFace 128 维余弦 → 低分走 VLM 结构化复核（mock VLM 返回确定性结论）。mock 首帧渲染贴开源人脸样本图，保证检测链路有真实输入；检不出脸走「无法验证」分支而非假通过。

* 验收：换脸素材能被比对链路标红并定位镜号。

### 模块四・媒体与成本（全量机制）



* Provider 四通道（IMAGE/VIDEO/AUDIO/EDIT）统一「提交 - 查询 - 回填」；mock 适配器默认，real 适配器（seedance/gpt-image）接口与配置位预留，`.env` 切 key 即换。

* mock 出图 = 本地渲染占位帧（镜号 / 景别 / 角色 / 场景 / 台词）；mock 出片 = 占位帧序列合成 mp4；剪辑层 FFmpeg 按分镜时长裁切 + 台词时间轴字幕 + AIGC 标识烧录，**成片真实可播放**。

* 预算预占 / 硬刹车、样片门（SAMPLE 1 镜→人工确认→FULL）、best-of-2、任务账本、对账记录、按供应商 Semaphore + 指数退避、悬挂任务轮询兜底。

* 验收：预估→实扣→对账数字闭环；并发提交不超扣（pytest+asyncio 用例）。

### 模块五・EvalOps（1 套样本闭环）



* 一期 1 套 14 条样本（分镜 Agent），POS/NEG 极性 + DEV/HOLDOUT 分层齐全。

* pytest 参数化加载；机判优先，NA 走 LLM-as-judge（mock judge 默认、DeepSeek-R1 预留）；原始回答留档；基线逐条 diff；退步即 BLOCK。

* 验收：改一条 prompt 触发全量重跑，人为制造退步能被回归门拦下。

### 模块六・知识注入（轻量装配器）



* 一期 8–10 个 L1 规则块 md + YAML front-matter（来源 / 许可 / 适用边界 / 失效条件），Pydantic 校验元数据完整性。

* task\_type 绑定、必带 / 候选、字符预算、优先级裁剪、关键规则置首尾；装配清单 + system 指纹落 assembly\_log 随产物存档。

* 验收：改一个 md 文件下次任务即生效；装配预览接口能展示装入 / 裁剪清单。

### LLM 策略（横切）

统一 OpenAI 兼容客户端；mock 默认 = 确定性模板生成（种子可复现，保证演示稳定）；DeepSeek V3/R1 适配器预留，`.env` 填 key 即切真实。评测与生产走同一条 Agent 路径。

### 前端工作台

13 条路由骨架一次建齐；一期核心可用页：项目列表 / 新建、市场分析、故事开发、分镜工作台（打回标红 + 原因悬浮）、资产页（三视图）、出片页（预估 / 样片 / 全量）、成片页（播放 + 账单）、运行时间线；管理端规则块页 + 评测页做简版。

## 7. 里程碑（2–3 天，AI 执行开发）

开发主体是 AI，不按人日估工期，按**工作阶段 P1–P6**推进；每阶段结束跑验收用例 + git tag，阶段即回退点。用户只在人工验收点介入（看演示、批里程碑），不占开发时间。

| 阶段 | 时段 | 交付 | 验收 / 演示点 |
|---|---|---|---|
| P1 | D1 上午 | 仓库 + 三契约 + 控制面骨架 + 7 态状态机 + echo agent 信封往返；FFmpeg / uv 环境就绪；24+1 张表建齐 | 中文信封往返冒烟过；事件时间线可查 |
| P2 | D1 下午–晚 | **垂直切片**：建项目→mock 市场/故事→3 镜规格→mock 出片→FFmpeg 合成→工作台播放 | ✅ 第一演示点：D1 结束端到端可跑 |
| P3 | D2 上午 | 规格引擎全量（求解器+性质测试）+ 判据 30–40 + 定向修订；市场/故事 Agent 模板全量 | 坏分镜精确打回、单镜修复 |
| P4 | D2 下午–晚 | 一致性三层（锚点/三视图/尾帧链/账本/视觉度量）+ 成本治理全量（预占/样片门/best-of-2/对账/限流） | 换脸标红；预估→实扣→对账闭环 |
| P5 | D3 上午 | 评测闭环（14 条样本+回归门）+ 知识装配器 + 前端 13 路由补齐 | 人为退步被回归门拦下；装配审计可查 |
| P6 | D3 下午–晚 | 王牌测试专项（崩溃恢复/幂等/并发/性质测试）+ 全量回归 + README + 演示彩排 | 测试全绿；完整彩排通过 |

D3 为弹性缓冲：P3–P5 任何阶段超时先按砍量顺序缩规模，保证 D3 晚全链路可演示。

**时间盒砍量顺序**（时间不够时从上往下砍，链路与王牌用例永不砍）：评测 UI 精致度 → 判据条数 → 规则块数量 → 前端次要页面 → best-of-2。

## 8. 风险与对策



* Windows 子进程中文编码：信封 IO 强制 UTF-8，D1 用中文 payload 冒烟。

* LangGraph interrupt/checkpoint 与 Java 人工门的双层挂起：一期人工门只在 Java 侧挂起，子图内 interrupt 仅媒体长任务用，避免双层状态纠缠。

* mock 人脸素材版权：用 OpenCV 官方测试集 / 公有领域人像。

* Spring Boot 4.1 + JDK17 兼容性：D1 冒烟验证，异常则切 JDK21。

* 紧工期：每阶段（P1–P6）结束 git tag，任何时点可回退到最近可演示版本；D1 晚即有保底演示版本。

## 9. 留给执行方的决策

包名 / 类名 / 组件划分、mock 素材具体样式、页面视觉细节、判据具体条目清单（在 30–40 条额度内自选代表性条目）、规则块选题（8–10 个额度内）。这些不改变对外行为与验收线。

**施工自检后已定的三个决策**（表述文档未明说，按架构自洽原则定，可否决）：



1. **补一张 project 表**：文档 24 张表里没有项目主表，但 wf\_run/asset\_anchor 都挂 project\_id，「建项目」是一期链路第一步，必须有。字段：id/name/topic/genre/episode\_target\_sec/budget\_credit/ 时间戳。

2. **账本与预算的写路径**：文档一边说「SQLite 单写者 = Java」，一边说 media-gateway 回填账本，存在张力。一期定死：media-gateway 只**读** SQLite（WAL 并发读），预占 / 记账 / 回填全部调 control-plane 内部 API 由 Java 落库，单写者原则不破。评测结果同理经 API 回传。

3. **Python 拉起方式**：Java 用绝对路径 `D:\dev\sdk\python-3.14.6` 的 uv venv 解释器启动子进程，信封 IO 强制 UTF-8；不依赖 PATH。

## 10. 决策记录（用户已确认）



1. 一期验收线 = 完整链路可用，规模二期补（2026-12-07）

2. 六模块全进一期最小版（2026-12-07）

3. ~~时间盒两周~~ → 时间盒 2–3 天，开发由 AI 执行，用户只做里程碑验收（2026-12-07 修订）

4. 本机演示 + git 版本控制，不部署公网（2026-12-07）

5. 路线 A 垂直切片先行（2026-12-07）

6. 真实模型接口预留，测试时间另议（2026-12-07）

7. FFmpeg 需要则装、Docker 二期（执行方声明，用户未反对）

8. 前端视觉规格逐项确认（2026-12-07，见 §11）

## 11. 前端视觉规格（用户逐项反问确认，2026-12-07）

实现基准：`prototype/分镜工作台终稿.html`；令牌与规则见 `design-system/default/MASTER.md`（人工修正版，覆盖库默认值）。

| 决策点 | 结论 |
|--------|------|
| 交互范式 | ArcReel 式三栏：左资产库树（剧本/角色/场景/道具/分集）/ 中画布 / 右 Agent 聊天气泡 |
| 主题 | 亮色默认，顶栏亮暗切换 |
| 质感 | 利落 SaaS（Linear/Notion 系）：白底、细边框、6px 小圆角、几乎无阴影 |
| 强调色 | 石墨黑主按钮（暗色反白）；彩色只留给状态：绿成功 / 红打回 / 琥珀等待 |
| 字体 | 全黑体 Noto Sans SC + 等宽数字（时长/积分/ID/镜号，tabular-nums） |
| 密度 | 顶栏可切换，默认紧凑（行高 ~32px / 12.5px） |
| 题材元素 | 零修仙视觉符号，通用中台；题材只进内容文案 |
| 动效 | 仅响应动作：气泡入场/行展开/toast，≤300ms ease-out，reduced-motion 全关 |

**对标结论**：ArcReel（github.com/ArcReel/ArcReel，AGPL-3.0）为最同构开源系统，面试叙事可引用「调研过 ArcReel 类工作台，差异在 Java 控制面 + 确定性判据 + 预算账本」；LTX Studio 参考分镜交互，NarratoAI 参考审查页，MoneyPrinterTurbo 为表单式反面教材。

**studio-web 落地映射**：三栏 App Shell 为全局布局；分镜表行内展开详情；资产详情为中栏替换视图；Agent 面板一期为事件驱动的只读气泡流 + 快捷指令（真实指令路由二期），不接自由对话 LLM。
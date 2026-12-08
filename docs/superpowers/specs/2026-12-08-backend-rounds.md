# 幻暮 · 后端开发轮次清单（R0–R6）

日期：2026-12-08 ｜ 状态：待批准 ｜ 前置：设计文档 v2 + 前端原型 v3 已确认
口径：六模块全部进一期最小版；mock 默认真实接口预留；本机演示 + git；开发由 AI 执行，2–3 天完成
本清单只写「做什么、产出什么文件、怎么验收」，不写实现细节；实现细节查 `docs/项目表述-纯文本.md`（表 DDL / 接口签名 / 时序 / 踩坑案例）

---

## 0. 全局约定（每轮都遵守）

| 项 | 约定 |
|---|---|
| 端口 | control-plane 8080 · media-gateway 8001 · studio-web 5173 |
| 编码 | 信封 IO 强制 UTF-8；日志不打印 API Key |
| 存储 | SQLite WAL；**唯一写者 = control-plane**；agent-runtime / media-gateway 只读或走内部 API |
| 幂等键 | `sha256(runNo + stepKey + revisionNo + 上游产物指纹)` |
| 去重 | 结果 canonical JSON（`sort_keys, separators`）→ sha256 → 比对 `wf_event.payload_fp` |
| 契约 | `contracts/*.schema.json` 双向校验，版本不匹配拒绝执行 |
| mock | 确定性模板 + 固定种子，同输入同输出，演示可复现 |
| 提交 | 每轮末打 tag（`r0`…`r6`）；轮内小步提交（feat / fix / test） |

**环境事实**：JAVA_HOME=`D:\dev\sdk\jdk17`（17.0.12）· Maven 3.9.4 · Python 3.14.6 + uv · Node 22 · Git 2.53 · **FFmpeg 未装（R0 装）** · Docker 二期。

**反目标（出现即失败）**：状态被业务代码直接 UPDATE 绕过事件；mock 走「假通过」旁路；为赶工期砍掉王牌用例。

---

## R0 骨架与契约（前置）

| # | 任务 | 产出 |
|---|------|------|
| R0-1 | git init、`.gitignore`（排除 `data/`、`.venv`、`target`、`node_modules`）、目录骨架 | `contracts/ control-plane/ agent-runtime/ media-gateway/ eval-runner/ studio-web/ skills/L1/ data/ scripts/` |
| R0-2 | 环境自检脚本 | `scripts/env-check.ps1`：逐项验证 java / mvn / uv / node / git / ffmpeg，输出 PASS/FAIL |
| R0-3 | 安装 FFmpeg 并验证 | `ffmpeg -version` 可用；记入 README 前置 |
| R0-4 | 任务信封契约 | `contracts/task-envelope.schema.json`：`taskId, idempotencyKey, taskType, runNo, stepKey, revisionNo, upstreamRefs[], budget, payload` |
| R0-5 | 结果信封契约 | `contracts/result-envelope.schema.json`：`taskId, status(ok\|insufficient_evidence\|failed), artifacts[], judgeReport, assemblyManifest, error` |
| R0-6 | 产物引用规范 | `contracts/artifact-ref.md`：`ref://<类型>/<runNo>/<stepKey>` + `content_fp` 计算口径 |
| R0-7 | 建表脚本 | `data/schema.sqlite.sql`：文档 24 表 + 补 `project` 表，SQLite 方言（WAL、唯一键、索引） |
| R0-8 | 种子数据 | `data/seed.sql`：`price_table`（出图 12/张、出视频 19/镜）、`judge_rule` 初始 30–40 条、`task_type_binding`、`skill_block` 8–10 条 |
| R0-9 | 契约双向校验用例 | Java（networknt）+ Python（jsonschema）各一条：合法通过、缺字段拒绝 |

**验收**：`env-check.ps1` 全 PASS；建表后 `sqlite3 data/manju.db ".tables"` 列出 25 张表；两个 schema 校验用例绿。

---

## R1 控制面骨架 + 信封往返

| # | 任务 | 产出 / 要点 |
|---|------|------------|
| R1-1 | Spring Boot 4.1.3 工程 | `control-plane/`：`application.yml` 配端口、SQLite 路径、子进程解释器**绝对路径**、信封 UTF-8 |
| R1-2 | 领域模型 | `Run / Step / Event / ArtifactVersion` + 7 态枚举（PENDING/READY/RUNNING/WAITING_GATE/SUCCEEDED/FAILED/ESCALATED）+ 事件类型枚举（DISPATCH/SUCCEED/INSUFFICIENT/RETRY/REVISION_CAP） |
| R1-3 | 状态机 | 状态**只由事件推进**；非法转移抛异常；单测覆盖 7 态 × 事件矩阵 |
| R1-4 | 事件存储 | `EventStore`：只追加、`seq_no` 单调、`uk_task_event(task_id, event_type, payload_fp)` 幂等 |
| R1-5 | 幂等键派生器 | `IdempotencyKey.of(runNo, stepKey, revisionNo, upstreamFp)` |
| R1-6 | 子进程投递 | `AgentClient`：`ProcessBuilder` 拉起 uv venv 解释器，stdin 写任务信封 / stdout 读结果信封，UTF-8 强制，超时与退出码处理 |
| R1-7 | 结果入库 | `ResultIngest`：schema 校验 → canonical JSON 指纹 → `artifact_version` 落库 → 判据结果落库 |
| R1-8 | DAG 装载 | 四阶段节点表（一期约 20 节点、9 人工门），就绪步骤置 READY |
| R1-9 | 三个核心端点 | `POST /api/runs`、`GET /api/runs/{runNo}/timeline`、`POST /api/runs/{runNo}/gates/{stepKey}/decision` |
| R1-10 | agent-runtime 骨架 | `router` 按 `task_type` 分发 + `echo` 子图返回固定产物 |
| R1-11 | 中文冒烟 | 信封含中文 payload，Java ↔ Python 往返无乱码 |

**验收**：curl 建 run → timeline 出现 DISPATCH + SUCCEED；同一 `taskId` 投递两次，`wf_event` 只 1 条；中文往返无乱码；状态机非法转移单测绿。

---

## R2 垂直切片（最小端到端）

| # | 任务 | 产出 / 要点 |
|---|------|------------|
| R2-1 | 项目主表与接口 | `project` 表 + `POST /api/projects`（选题 / 目标时长 / 题材 / 预算上限） |
| R2-2 | mock LLM 客户端 | 确定性模板 + 固定种子，可复现；OpenAI 兼容接口形状，`.env` 切真实 |
| R2-3 | 市场 / 故事 mock Agent | 产出市场报告、梗概 / 人物小传 / 分集大纲 / 剧本（结构化 JSON） |
| R2-4 | 分镜编译最小版 | 剧本 → 3 镜 `ShotSpec`（先用简化时长分配，求解器留到 R3） |
| R2-5 | media-gateway 最小版 | FastAPI + mock IMAGE / VIDEO provider：本地渲染占位帧、占位帧序列 mp4 |
| R2-6 | FFmpeg 剪辑最小版 | 按分镜时长拼接 + 台词时间轴字幕 + AIGC 角标 → **真实可播放 mp4** |
| R2-7 | 预算令牌最小版 | 预占（`BEGIN IMMEDIATE` + `version` 乐观锁）+ 硬刹车 |
| R2-8 | 产物入库 | `ref://` + `content_fp` + 版本号递增 |
| R2-9 | 端到端脚本 | `scripts/e2e-smoke.ps1`：建项目 → 跑完 → 打印成片路径与账本数字 |

**验收**：跑完 e2e 脚本得到 `data/runs/<runNo>/film.mp4`，可播放、时长≈目标、含字幕与角标；预占 = 实扣，账本数字闭环。
**这是第一个演示点**：R2 结束即可现场演示全链路。

> ✅ **2026-12-08 完成（tag r2）**：`scripts/e2e-r2-smoke.ps1` 16 断言全绿（成片 24.000s / 账本 93/93/0 / 低预算硬刹车）；Java 17 + Python 28 + R1 冒烟 15 + 前端实连 5 全绿。落地偏差：e2e 脚本名带 r2 后缀；对账端点提前最小落地；新项目复制种子锚点模板（R4 换真实登记）；修复门阻塞与门事件 run 级作用域两个 R1 遗留缺陷（见 development.md §3.6）。

---

## R3 规格引擎 + 判据 + 定向修订

| # | 任务 | 产出 / 要点 |
|---|------|------------|
| R3-1 | ShotSpec 强类型 | Pydantic 封闭枚举：景别 / CAM1–4 / 运动 / 光源 / 起止态 / 道具持有者 / 生成单元 |
| R3-2 | 时长求解器 | 分组枚举 + 水位填充 + 余数铺排 + 邻域爬山；约束 12–20 镜、单镜 4–15s、合计 20–97s |
| R3-3 | 性质测试 | `tests/test_duration_solver.py`：20–97s 逐 0.5s 扫描**零失败** |
| R3-4 | 判据库 30–40 条 | 每类事故至少一条（一镜一动作 / 相邻重复动作 / 场景锚一致 / 道具接续 / 时长合计 / 枚举封闭 / 引用存在性…）；**fail-closed**，缺证据即 FAIL |
| R3-5 | 违规明细 | `judge_result` 落库 + `GET /api/storyboards/{storyboardId}/violations`（逐条 + 镜号 + 改法） |
| R3-6 | 定向修订 | `POST /api/storyboards/{storyboardId}/revise`：只重写被打回镜，其余冻结；上限初审 + 2 轮，用尽转 ESCALATED |
| R3-7 | 坏分镜 fixture | 相邻重复动作 / 一镜多动作 / 枚举越界 / 锚点不存在 / 时长越界 各一条 |

**验收**：坏 fixture 被精确打回且带镜号与改法；修订后只有被打回的 2 镜变化；性质测试全绿；violations 接口返回逐条明细。

> ✅ **2026-12-08 完成（tag r3）**：求解器 20~97s 逐 0.5s 共 155 档扫描零失败；判据引擎分镜阶段 25 条求值器（SHOT18+EP4+ASSET 接续 3），8 个坏 fixture 精确打回带镜号改法；定向修订冻结其余镜（性质测试断言），上限初审+2 轮转 ESCALATED；`e2e-r3-smoke.ps1` 13 断言全绿；Java 17 + Python 194 + R1/R2/前端回归全绿。落地偏差：目标时长不足 12 镜可行域时退化为 SIMPLIFIED 演示口径（保 R2 路径）；ASSET 人脸/三视图类与 SCRIPT 类判据留待 R4/剧本门阶段评估。

---

## R4 一致性三层防线

| # | 任务 | 产出 / 要点 |
|---|------|------------|
| R4-1 | 锚点登记 | `asset_anchor` + `asset_ref_image`：`@CHR/@SCN/@PRP` 登记、三视图引用、身份锁开关 |
| R4-2 | 结构校验 | 锚点存在性、场景锚与镜头文本一致、道具三态账本逐镜接续（`prop_ledger`） |
| R4-3 | 尾帧链 | FFmpeg 截上一镜尾帧 → 作为下一镜参考（真实文件，不是占位） |
| R4-4 | 视觉度量 | OpenCV YuNet 检脸 + SFace 128 维余弦；mock 首帧贴开源人脸样本，保证检测链路有真实输入 |
| R4-5 | 低分复核 | 低分走 VLM 结构化复核（mock 确定性结论）；**检不出脸走「无法验证」分支，不假通过** |
| R4-6 | 两个端点 | `POST /api/shots/{shotId}/identity-check`、`GET /api/storyboards/{storyboardId}/props` |
| R4-7 | 换脸 fixture | 换脸素材 → 比对链路标红并定位镜号 |

**验收**：`identity_check` 表里有真实余弦分；换脸 fixture 被标红；无脸素材走「无法验证」。

> ✅ R4 完成（2026-12-08，tag r4）：e2e-r4 16 断言全绿；视觉测试 7 条；回归 R1/R2/R3/前端实连全绿。
> 口径注记：一期度量主体 chars[0]（同 SINGLE-SUBJECT），多人帧逐脸关联留二期；mock VLM 复核为余弦确定性函数。
> 踩坑见 development.md §3.8（贴脸裁半/视图双拼路径/BOARD vs MEDIA runNo）。

---

## R5 媒体与成本治理

| # | 任务 | 产出 / 要点 |
|---|------|------------|
| R5-1 | Provider 四通道抽象 | IMAGE / VIDEO / AUDIO / EDIT 统一「提交-查询-回填」；mock 默认，real（seedance / gpt-image）配置位预留 |
| R5-2 | 任务账本 | `gen_task`：幂等键唯一、提交前查账、实扣回填 |
| R5-3 | 样片门 | SAMPLE（1 镜）→ 人工门 → FULL（逐镜预占） |
| R5-4 | best-of-2 | 同镜两次取优，记账两笔 |
| R5-5 | 并发治理 | 按供应商 Semaphore + 指数退避 + 悬挂任务轮询兜底 |
| R5-6 | 对账 | `reconcile_record` 汇总 est / actual / diff + `diff_detail` 定位镜号；`GET /api/runs/{runNo}/reconcile` |
| R5-7 | 预估与提交 | `POST /api/runs/{runNo}/media/estimate`（价表计算 + 余额校验）、`POST /api/runs/{runNo}/media/submit` |
| R5-8 | 并发不超扣测试 | pytest + asyncio：N 个并发预占只成功到余额上限 |

**验收**：预估 → 实扣 → 对账数字闭环；并发用例绿；样片不满意可退回分镜，不烧全量钱。

> ✅ R5 完成（2026-12-08，tag r5）：e2e-r5 17 断言全绿（预估 109 / 余额 567 / 样片两轮 66 / 终账 142 / AUDIO 3 笔 / EDIT 价 0 / 重复提交零扣费）；
> 并发不超扣 18/18（100 预算 8 并发 → 3 成功 5 刹车 99）；回归 Java 17 / Python 195 / e2e r1–r4 / 前端实连 5 / 原型 16 页全绿。
> 口径注记：MEDIA 钱包按项目余额切额（createRun 持锁串行）；BOARD 修订只重开 compile+judge，下游门首轮已批不重停。
> 踩坑见 development.md §3.9（共享队列错路由 / ROUTES 漏 revise / 异步契约波及旧冒烟 / schema 与迁移双写）。

---

## R6 EvalOps + 知识注入 + 王牌测试

| # | 任务 | 产出 / 要点 |
|---|------|------------|
| R6-1 | 评测落地 | `eval_suite / eval_case / eval_run / eval_result` + pytest 参数化加载（1 套 14 条，POS/NEG + DEV/HOLDOUT 齐全） |
| R6-2 | 判分策略 | 机判优先；NA 走 LLM-as-judge（mock judge，DeepSeek-R1 预留）；原始回答留档 |
| R6-3 | 回归门 | 与基线逐条 diff → PASS / BLOCK；`POST /api/evals/runs`、`GET /api/evals/runs/{evalRunId}/report` |
| R6-4 | 退步用例 | 人为制造退步 → 回归门 BLOCK |
| R6-5 | 规则块 | `skills/L1/` 8–10 个 md + YAML front-matter（来源 / 许可 / 适用边界 / 失效条件），Pydantic 校验元数据完整性 |
| R6-6 | 装配器 | `task_type` 绑定、必带 / 候选、字符预算、优先级裁剪、关键规则置首尾；`assembly_log` 落 system 指纹 |
| R6-7 | 两个端点 | `POST /api/skills/assemble/preview`、`GET /api/skills/blocks/{blockCode}`；改一个 md 下次任务即生效 |
| R6-8 | 王牌用例 | ① 崩溃恢复三点位（提交前 / 提交后 / 回执前）kill 子进程后续跑**不二次扣费**；② 重复投递 0 重复扣费；③ 并发不超扣；④ 求解器性质测试 |
| R6-9 | 收口 | 全量回归 + README（启动步骤 / 演示脚本 / 已知限制）+ tag `r6` |

**验收**：pytest 全绿；kill 三态用例全绿；照 README 能从零跑出成片。

> ✅ R6 完成（2026-12-08，tag r6）：e2e-r6 26 断言全绿（评测 14 条基线 PASS / 退步 BLOCK 定位装配用例 / md 热生效指纹变化与回退 /
> 崩溃 before_submit·after_submit·before_ingest 三点位 halt 续跑账本 3 笔实扣 33 预占归零 / 重复投递零新增）；
> 回归 Java 17 / Python 227（含评测 14 参数化 + 装配器 8 元数据 + 求解器 200 种子性质）/ 网关 18 / e2e r1–r5 / 前端实连 5 / 原型 16 页全绿。
> 口径注记：评测单写者=控制面（Python 只算不写）；crashPoint 为测试专用钩子 + flag 一次性闩；装配置首块永不裁。
> 踩坑见 development.md §3.10（评测种子独立守卫 / assembly_log 按族取指纹 / 崩溃闩 / 预占幂等重构）。

---

## 附一：横切检查（每轮末过一遍）

- 编码：信封 IO UTF-8，日志无 key
- 单写者：只有 control-plane 写 SQLite
- mock 确定性：同种子同输出
- 契约：出站与入站同一份 schema，版本不匹配拒绝执行
- 反目标：状态未被业务代码直接 UPDATE；无「假通过」旁路

## 附二：可选 R7 前端联调

R2 末先接两页（运行时间线 + 分镜工作台），R5 末把原型 17 页换成真实数据：按 OpenAPI 生成 TS 类型，React Query 接管请求，mock 数据全部下线。**不在 2–3 天时间盒内，属加分项。**

## 附三：砍量顺序（仅超时才砍）

评测 UI 精致度 → 判据条数（保底 30）→ 规则块数量（保底 8）→ best-of-2 → 前端次要页。
**链路完整性与四个王牌用例永不砍。**

## 附四：风险与预案

| 风险 | 预案 |
|------|------|
| Spring Boot 4.1 + JDK17 兼容 | R1 冒烟即验证，异常切 JDK21（`D:\dev\sdk\jdk-21_windows-x64_bin` 待确认可用） |
| FFmpeg 装不上 | 改用静态构建解压到 `D:\dev\sdk\ffmpeg`，脚本里写绝对路径 |
| Windows 子进程中文乱码 | R1-11 中文冒烟前置，不通过不进 R2 |
| OpenCV 模型下载失败 | YuNet / SFace onnx 预先下载到 `data/models/`，R4 启动只读本地 |
| 工期紧 | 每轮 tag 可回退；R2 末即有保底演示版本 |

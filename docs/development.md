# 幻暮（aigc-manju）· 开发文档

版本：v1.0 ｜ 2026-12-08 ｜ 用途：spec coding 的开发基线（接口 / 表 / 选型 / 术语，自包含防上下文爆炸）
配套：`docs/requirements.md`（需求）、`contracts/`（信封 Schema）、`data/schema.sqlite.sql`（建表）、`docs/项目表述-纯文本.md`（规格全文，行号索引见文末）

---

## 1. 技术选型（已锁定）

| 层 | 选型 | 版本/路径 | 说明 |
|---|---|---|---|
| 控制面 | Java + Spring Boot | JDK 17.0.12（`D:\dev\sdk\jdk17`）+ Spring Boot 4.1.3 | 状态机/DAG/人工门/预算/API；Maven 3.9.4，阿里云镜像 `scripts/maven-settings.xml` |
| 状态库 | SQLite WAL | sqlite-jdbc 3.50.3.0 | 唯一写者=控制面；Hikari pool=1 串行写；busy_timeout=5000 |
| 契约校验 | networknt json-schema-validator | 1.5.6（Java）/ jsonschema（Python） | 同一份 `contracts/*.schema.json` 双向校验 |
| 内容侧 | Python + Pydantic v2 | 3.14.6（`D:\dev\sdk\python-3.14.6`）+ uv | agent-runtime 子进程，stdin/stdout 信封；LangGraph R2 起引入 |
| 媒体网关 | FastAPI | 端口 8001（R2 落地） | Provider 四通道 IMAGE/VIDEO/AUDIO/EDIT |
| 剪辑/抽帧 | FFmpeg | 6.1.1（`D:\dev\software\FFmpeg`） | 拼接/字幕烧录/AIGC 角标/尾帧截取 |
| 视觉度量 | OpenCV YuNet + SFace | R4 落地，onnx 预下载 `data/models/` | 检脸 + 128 维余弦 |
| 前端 | 单文件原型 → React 19 + Vite | 原型已交付；工程化 R7 可选 | 端口 5173；设计系统 `design-system/default/MASTER.md` |
| 测试 | JUnit 5 + pytest | mvn test / uv run pytest | 王牌用例见需求文档 §5 |
| 真实模型 | DeepSeek-V4.1-Flash（文本+judge 已接，model=`deepseek-flash`）；Seedance/Seedream/TTS（即梦 CLI 适配器待授权）；VLM 二期 | OpenAI 兼容，key=`DEEPSEEK_API_KEY` | mock 默认；日志禁打 key |

**进程模型**：studio-web(5173) → control-plane(8080) → agent-runtime(子进程，无端口) / media-gateway(8001) / eval-runner(命令行)。Python 不写状态库。

## 2. 仓库布局

```
aigc-manju/
├── contracts/                 # 三个契约（跨语言唯一事实源）
│   ├── task-envelope.schema.json
│   ├── result-envelope.schema.json
│   └── artifact-ref.md        # ref:// 格式 + canonical JSON + 幂等键口径
├── control-plane/             # Java Spring Boot（com.huanmu.control）
│   └── src/main/java/com/huanmu/control/
│       ├── api/               # RunController / ApiResponse / WebConfig(CORS+异常)
│       ├── engine/            # WorkflowEngine / StateMachine / IdempotencyKeys / CanonicalJson
│       ├── store/             # EventStore（只追加+去重）
│       ├── agent/             # AgentClient(子进程) / ContractValidator / HuanmuProperties
│       ├── dag/               # DagTemplates（四阶段 17 节点 9 门）
│       └── domain/            # StepState(7态) / EventType(9类)
├── agent-runtime/             # Python uv 工程
│   ├── agent_runtime/         # envelope.py(Pydantic) / main.py(入口) / agents/(echo→各子图)
│   └── tests/                 # 契约+信封+中文往返
├── media-gateway/  eval-runner/  studio-web/   # R2/R6/R7 落地
├── skills/L1/*.md             # 8 个规则块（YAML front-matter）
├── data/                      # schema.sqlite.sql / seed.sql / manju.db(git忽略) / runs/(产物)
├── scripts/                   # env-check.ps1 / init-db.py / maven-settings.xml / e2e-smoke.ps1(R2)
├── prototype/                 # 已交付前端原型（17 页）
├── design-system/             # 设计令牌 + 幻暮品牌标
└── docs/                      # 本文档 + requirements + 规格全文 + superpowers/specs
```

## 3. 核心约定（写代码前必读）

### 3.1 状态机（7 态 × 事件）
`PENDING → READY → RUNNING → {SUCCEEDED | WAITING_GATE | FAILED | ESCALATED}`

| 当前态 | 事件 → 新态 |
|---|---|
| PENDING | RETRY(激活)→READY |
| READY | DISPATCH→RUNNING |
| RUNNING | SUCCEED→SUCCEEDED（gate 步骤→WAITING_GATE）；INSUFFICIENT→READY(rev+1)；RETRY→READY；REVISION_CAP→ESCALATED；FAIL/BRAKE→FAILED |
| WAITING_GATE | GATE_APPROVE→SUCCEEDED；GATE_REVISE→READY(rev+1)；REVISION_CAP→ESCALATED |
| FAILED | RETRY→READY；REVISION_CAP→ESCALATED |

- **状态只由事件推进**，业务代码禁止直接 UPDATE state；非法转移抛异常。
- 修订上限：初审 + 2 轮（revision_no 0→2），用尽发 REVISION_CAP 转人工。
- 事件类型 9 类：DISPATCH / SUCCEED / INSUFFICIENT / RETRY / REVISION_CAP / GATE_APPROVE / GATE_REVISE / BRAKE / FAIL（后 4 类为落地补充）。

### 3.2 幂等与去重
- `idempotencyKey = sha256_hex(runNo|stepKey|revisionNo|upstreamFp)`；`upstreamFp = sha256_hex(join(",", 上游最新 content_fp 按 refUri 排序))`，无上游=sha256("")。
- `taskId = "t-" + key[0:12]`。重试同键；修订/上游变更变键。
- 派发前 DISPATCH 事件 + 幂等键**同事务先落库**，再拉子进程（崩溃恢复前提）。
- 结果指纹 `payload_fp = sha256(canonicalJSON(整个结果信封))`；`wf_event.uk_task_event(task_id,event_type,payload_fp)` 重复回执直接丢弃。
- canonical JSON：键排序 + `,`/`:` 紧凑 + **非 ASCII 原样 UTF-8**（Python `ensure_ascii=False` ↔ Jackson `ORDER_MAP_ENTRIES_BY_KEYS`）。有跨语言对齐测试。

### 3.3 信封协议
- stdin 一行任务信封 / stdout 一行结果信封（UTF-8 无 BOM）；日志只走 stderr。
- 结果 status 只有 `ok / insufficient_evidence / failed`，**不夹带调度指令**。
- schemaVersion="1.0"，不匹配双侧拒绝；Python 入口 Pydantic 校验，idempotencyKey 缺失拒绝执行。

### 3.4 产物
- `ref://<artifactType>/<runNo>/<stepKey>`；`(ref_uri, version)` 唯一，修订一次版本+1。
- `content_fp = sha256(canonicalJSON(content))`；文件本体落 `data/runs/<runNo>/<stepKey>/`，content 存元数据。

### 3.5 DAG（一期 17 节点 / 9 人工门）
- MARKET(2)：market.research → **market.report**🚪
- STORY(4)：story.premise → story.characters → **story.outline**🚪 → **story.script**🚪
- BOARD(4)：board.compile → board.judge → **board.assets**🚪 → **board.confirm**🚪
- MEDIA(7)：media.estimate → **media.sample**🚪 → media.full → media.identity → **media.edit**🚪 → media.reconcile → **media.final**🚪
- R1 全部路由 echo；R2 起内容步骤按 taskType 路由真实 mock 子图（market/story/storyboard/asset/noop），**media.\* 由 Java MediaService 直连网关，不走子进程**。

### 3.6 R2 落地要点（踩坑记录，改代码前必读）

- **人工门阻塞**：门步骤 SUCCEED → WAITING_GATE 时**不激活下游**；只有 GATE_APPROVE 才 activateNext。否则样片门形同虚设（全量先跑先扣费）。
- **门事件 taskId 必须 run 级**：`gate-<runNo>-<stepKey>`。唯一键 (task_id,event_type,payload_fp) 是全局的，只用 stepKey 会让跨 run 的同决策被去重吞掉事件。
- **跨 run 产物引用**：runs 按阶段独立。BOARD compile 的 scriptRef 由 Java 按 project 解析最新 script 产物；MediaService 按 project 取最新 storyboard。Python 经 `db.latest_artifact(ref)` 只读正文。
- **FFmpeg drawtext 盘符转义**：fontfile 必须 `C\\:/Windows/Fonts/msyh.ttc`（双反斜杠，6.1.1 实测单反斜杠会把路径劈成位置参数 text，报 "Both text and text file provided"）。textfile 用相对路径 + cwd=media 目录；字幕 enable=`between(t\,a\,b)`。
- **新项目锚点**：R2 mock 口径下 POST /api/projects 复制种子项目 8 锚点模板（真实登记流程 R4）；否则判据 SHOT-ANCHOR-REGISTERED 全挂 → 三轮修订用尽 ESCALATED。
- **schema 漂移**：init-db.py 含 wf_event CHECK 枚举迁移（旧库缺 FAIL 时重建表）。改 CHECK 约束必须同步迁移，CREATE TABLE IF NOT EXISTS 不会更新旧表。
- **R2 演示口径**：targetSec=24（3 镜×8s，0.5 步进简化分配；完整求解器 R3）；成本 3×(12+19)=93，sample 31 / full 62；种子项目 1001 是 60s 留给 R3。

### 3.7 R3 落地要点

- **求解器**（`solver.py`，纯函数）：分组枚举（可行域 `[ceil(t/15), floor(t/4)]` ∩ shotRange，默认 12~20）→ 水位填充（t/n 夹 4~15 取 0.5）→ 余数按节奏权重铺排 → 邻域爬山**最大化**相邻镜长差（节奏变化，不是抹平）。合计严格等于目标；性质测试 20~97s 逐 0.5s 共 155 档。
- **SIMPLIFIED 退化**：可行域与 12~20 无交集（如 24s）→ 镜数=场次数、用核心拍（带台词）、首尾 ±0.5s 造节奏；保 R2 演示路径。EP-SHOT-COUNT-RANGE 对可行域内镜数放行（非假通过：12~20 在该目标下数学不可行）。
- **判据分阶段**：分镜阶段评估 SHOT18 + EPISODE4 + ASSET 接续 3（道具账本/场景一致/光向），共 25 求值器；ASSET 人脸/三视图/服装类 R4、SCRIPT 类剧本门评估。范围内无求值器 → FAIL（fail-closed）。WARN 级（手部 ECU/节奏/尾镜钩子/光向）上报不阻塞。
- **道具账本**：持有者跨镜携带前传（未声明转移不出账）；变化须动作正文含道具名+转移动词+新持有者名（防瞬移）。
- **judge_result 批次替换**：每轮重判 DELETE 再插（结果表非事件日志；wf_event 仍只追加）。storyboard.status：BLOCK 失败 CHECKING / 全过 PASSED / 修订上限 ESCALATED。
- **定向修订走事件重开**：状态机新增 SUCCEEDED/ESCALATED + RETRY → READY；revise 给 compile 与 judge 各发 RETRY 再 DISPATCH，不直接 UPDATE 状态。上限 `MAX_REVISION=2`（初审+2 轮）。
- **shot_spec 表 CHECK**（camera 枚举/时长 4~15）只存合法产物；坏 fixture 在 Python 判据层拦截，不会落 shot_spec。

### 3.8 R4 落地要点（一致性三层防线）

- **三层防线**：① 锚点登记（`asset_anchor` + `asset_ref_image` 三视图 + `lock_enabled` 身份锁）；② 结构校验（判据锚点存在性/场景一致/道具账本 + `prop_ledger` 逐镜三态落库）；③ 视觉度量（YuNet 检脸 + SFace 128 维余弦，阈值 0.363）。
- **模型与样本**：ONNX 在 `data/models/`（gitignore），`scripts/fetch-models.ps1` 挂代理可复现下载；人脸样本在 `media-gateway/assets/faces/`（已入库，来源见脚本注释：opencv lena + face_recognition 示例图，均为公开 CV 测试图）。
- **mock 贴脸**：网关 submit IMAGE 按 `faceKey`（=主体锚点）把样本脸 scale=240 居中叠到底图；**360px 贴脸会被 360p 画幅裁半导致检不出脸**（踩坑）。底图优先用上一镜尾帧 `last{N-1}.png`（R4-3 尾帧链，VIDEO 生成后 `-sseof -0.2` 截真实尾帧）。
- **度量口径**：一期只度量**主体 chars[0]**（与 SHOT-SINGLE-SUBJECT 同口径）；多人帧逐脸关联留二期 VLM。低分（<0.363）走 mock VLM 确定性复核（余弦 ≥0.25 判 SAME_LOW_CONF，否则 MISMATCH）；**检不出脸/参考图无脸/文件缺失 → UNVERIFIED，passed=false，绝不假通过**。
- **runNo 陷阱**：分镜稿挂在 **BOARD run** 下，媒体文件在 **MEDIA run** 目录；identity-check 端点必须取项目最新 MEDIA run 的 runNo，拿 storyboard.run_id 会找错目录（踩坑）。
- **DAG 拦截**：`media.identity` 步骤逐镜度量落 `identity_check`；任一镜 red → 步骤 FAILED（IDENTITY_RED，消息带镜号），run 停 FAILED；换脸 fixture 在样片门期间经网关错贴他人脸注入。
- **视图路径陷阱**：网关 `/media/views` 返回 `dir`=media 目录、`ref`="views/xx.png"；Java 拼 `dir+"/"+ref`，若 dir 误返 views 子目录会双拼路径致 imread 失败全 UNVERIFIED（踩坑）。

### 3.9 R5 落地要点（媒体与成本治理）

- **四通道任务池**：`providers.py` 四通道 Mock（IMAGE/VIDEO/AUDIO/EDIT）+ RealStub 配置位（env `HUANMU_PROVIDER_<CH>`）；`workers.py` WorkerPool **每通道独立队列** + Semaphore 封顶（IMAGE2/VIDEO1/AUDIO4/EDIT1）。**共享单队列会被别通道 worker 取走误渲染**（EDIT worker 拿到 IMAGE 任务抛 ValueError 落 FAILED，踩坑）。
- **提交-查询-回填**：submit 落 PENDING 即返回；Java `awaitTasks` 指数退避 200ms×2 封顶 2s、deadline 120s；query/submit 时 `requeue_stale` 重投悬挂（PENDING/RUNNING 不在队列）兜底崩溃恢复。**网关响应裸 JSON 无 {code,data} 包装**（控制面才有 ApiResponse）。
- **不二次扣费**：submit 槽位级查账（doneKeys 全槽成功整镜跳过、部分完成只预占未完成槽）；幂等键含**门步修订号**（样片 REVISE 后新键重烧样片，FULL 未放行不烧）。
- **钱包切额**：`budget_token` 仍 run 级，但 MEDIA createRun 的 limit = min(申请, 项目余额−已预占−已实扣)，createRun 全程持 driveLock 串行 → N 并发 MEDIA 只成功到余额上限（R5-8：100 预算 33/样片 → 3 成功 5 刹车）。**run 级各自 limit 不切额则并发不刹车**（踩坑）。
- **样片退回分镜**：`media.sample` REVISE 特判调 `reviseStoryboard(sbId,[1],comment)`；BOARD 修订只重开 compile+judge，下游门首轮已批不重停 → BOARD run 修订后直接 SUCCEEDED（与 R3 同机制，验收断言按此写）。
- **路由漏注册潜伏坑**：`agent_runtime.agents.ROUTES` 曾漏 `storyboard.revise` → 修订信封 UNKNOWN_TASK_TYPE、compile FAILED；R3 冒烟只断言响应形状没看 BOARD 状态故潜伏到 R5 才暴露（已补路由+回归测试）。**改路由表必须配 main 级断言**。
- **异步契约波及旧冒烟**：R5 submit 异步后，e2e-r4 的换脸/无脸 fixture 提交后必须轮询 query 至 SUCCEEDED 再度量，否则读到旧帧（已加 WaitTasks）。
- **对账明细**：`diff_detail` 库存 JSON 字符串，`GET /reconcile` 端点解析成数组返回（含 EDIT 价 0 行）；直接返字符串前端/冒烟 Where-Object 取不到 channel（踩坑）。
- **主 schema 与迁移双写**：`wf_run.input_json` 既加进 `data/schema.sqlite.sql`（Java 集成测试直接读主 schema 建临时库），也保留 `init-db.py` PRAGMA 幂等迁移（旧库升级）；只写迁移不写主 schema 会炸集成测试（踩坑）。

### 3.10 R6 落地要点（EvalOps + 知识注入 + 王牌）

- **评测单写者**：Python `evalops.run_case` 只算不写；Java `EvalService` 派发 `eval.case` 信封 → 机判 PASS/FAIL/NA → NA 再派 `eval.judge`（mock 确定性打分，`HUANMU_EVAL_JUDGE=deepseek` 已接（6f1b596），思考模式、rawJudge/reasoning 留档）→ `eval_result.raw_output` 留档原始回答 → 与基线逐条 diff，任一回退即 `verdict=BLOCK`。
- **用例种子独立守卫**：`seed-eval.sql`（1 套 14 条 POS8/NEG6、DEV10/HOLDOUT4）由 init-db 按 `eval_suite` 空判单独执行——旧库已有 judge_rule 会跳过 seed.sql，评测种子不能搭车（踩坑）。
- **装配器**：`skills.py` Pydantic `SkillMeta` 校验 front-matter（来源/许可/适用边界/失效条件）；绑定必带/候选按优先级升序，预算裁剪先候选后必带、**置首块永不裁**；首块全文置首 + 其自检问句复置尾；指纹=装配后 system 全文 canonical sha256。md 每次现读 → 改一个 md 下次任务即生效；DB 登记指纹滞后由 blocks 端点 `stale` 标记。
- **assembly_log**：内容子图回执经 `_with_assembly` 包装附 `assemblyManifest`（契约本就预留该字段），Java ingest 落 `assembly_log`；**取指纹比对要按 task_type 族过滤**（最新行可能是 asset/script 族，踩坑）。
- **崩溃三点位**：`crashPoint`（run input_json，测试专用）在 before_submit / after_submit / before_ingest 触发 `halt(93)`；**flag 文件一次性闩**防 resume 二次 halt（踩坑：无闩则续跑请求再死）。续跑 `POST /api/runs/{runNo}/resume`：RUNNING 步经 RETRY 事件回 READY 再 drive。
- **预占幂等重构**：submit 先释放本步悬挂预占（gen_task 非 SUCCEEDED 的 est 合计）再按未完成槽全额预占 → 崩溃续跑不二次预占/不泄漏；settle 只 settle 一次实扣。
- **求解器性质测试**：200 确定性种子断言合计/边界/0.5 步进/镜数口径/可复现；不可行目标（<20 / >97 / 非 0.5）必抛。

### 3.11 R8 落地要点（真实模型接入：文本已闭环 / 媒体口子预留）

- **文本真接**（6f1b596）：`llm.py` real 分支走 DeepSeek-V4.1-Flash（`deepseek-flash`，生成非思考+temp0，Json Output）；`evalops.judge_case` deepseek 分支思考模式、rawJudge/reasoning 留档。开关 `HUANMU_LLM=real` / `HUANMU_EVAL_JUDGE=deepseek`，控制面重启载 env（子进程继承）。
- **T3 实测（2026-12-09）**：real 环境 e2e-r2/r3 全绿（真剧本→FULL 12~20 镜→修订环→mock 媒体成片）；eval manju-core 14 条 verdict=PASS、deepseek judge 0.93/0.25 与 mock 基线逐条 SAME（区分度复现）。
- **P6 实测（2026-12-09）**：`seed-eval-p6.sql` 19 新套 94 条，init-db 无条件 executescript（uk_suite_case 幂等）+ 旧例 input/expect UPDATE 迁移；20 套 108 条全绿、每套含 HOLDOUT，e2e-r6 BLOCK 演练 ALL PASS。踩坑：solver 目标硬界 20~97s、单镜 4~15s（越界抛 ValueError 走 error 期望）；asset 族默认预算=min(binding)=8000 装不下必带块（须显式 16000），置首块为 prop-continuity 而非 identity-lock；`judge_case` 返回的 passed 语义是"判分与期望一致"，不是判分本身过线。
- **真模型越界台词坑**：real 剧本 dialogue.line 超 22 字契约 → `Storyboard.model_validate` 整稿拒（fail-closed 生效但链路断）。修法双层：① real prompt 加硬约束句「dialogue.line 每句≤22字（含标点）」；② compile 转换层 `_fit_line` 兜底截断（限内标点优先、保留≥8字、无标点硬截），修复留痕进 compile note「转换层台词截断:shotN」。mock 路径零影响；单测 `tests/test_dialogue_fit.py` 5 条。
- **媒体口子预留（T1⏸）**：`media_gateway/jimeng.py` 三通道适配器+五实测规则+余额预检冒烟脚本就绪；阻塞于即梦积分（余额 2）与 Seedream 5.5 付费 VIP 门；充值后 `pwsh -File scripts/e2e-real-smoke.ps1` 复跑即闭环。价表实测回写：jimeng-video per_sec 2、jimeng-image per_image 3（Lite 2K 报价）、TTS 1/句（待 AUDIO 通道实装）。
- **排障口径**：agent stderr 仅 DEBUG 级（`LOGGING_LEVEL_COM_HUANMU_CONTROL_AGENT=DEBUG`）；业务失败 msg 不进控制面 WARN，手工投信封（idempotencyKey 须 64 位 hex）可复现拿 error.message；网关/控制面死了先探活再归因（本次 r2 MEDIA 失败实为 8001 无监听）。

### 3.12 二期 P3 落地要点（MCP server）

- `mcp-server/server.py`：stdio 换行分隔 JSON-RPC，纯标准库（urllib 转发控制面/网关），6 tool：run_create/run_gate/run_view/estimate/eval_run/produce；produce 服务端编排项目→四阶段→九门→成片，外部 Agent 一次调用完成生产。
- 验收 `scripts/mcp-smoke.py`：initialize 握手→tools/list 6→produce SUCCEEDED+成片落盘→estimate mock 62→eval PASS；错误以 `isError` 回传不崩会话。
- P1 阻塞注记：本机未装 docker，compose up 验收顺延（装 docker 或云主机评估）。

## 4. 接口文档

统一响应 `{code:0, msg:"ok", data:{...}}`；错误 code=400（参数）/409（状态冲突）。Base `http://localhost:8080`。CORS 开发期全放开。

### 4.1 已实现（R0/R1/R2）

| # | 方法 路径 | 请求 | 响应 data |
|---|---|---|---|
| 1 | POST `/api/projects` | `{name, topic, genre?, targetSec?, budgetCredit?}` | `{projectId, name}`（R2：自动复制种子锚点模板） |
| 2 | GET `/api/projects` | — | `[{id,name,topic,genre,targetSec,budgetCredit}]` |
| 3 | POST `/api/runs` | `{projectId, stage: MARKET\|STORY\|BOARD\|MEDIA, budgetCredit?}` | `{runNo, status, stage, steps:[{stepKey,state,revisionNo,isGate}], gates}` |
| 4 | GET `/api/runs/{runNo}` | — | 同上 |
| 5 | GET `/api/runs/{runNo}/timeline?fromSeq=0` | 增量拉取 | `{spentCredit, next: "HUMAN:step"\|"AGENT:step"\|"DONE"\|"ESCALATED:step"\|"FAILED:step", events:[{seq,step,type,taskId,fp,time}]}` |
| 6 | POST `/api/runs/{runNo}/gates/{stepKey}/decision` | `{decision: APPROVE\|REVISE, comment?}` | `{stepKey, state, revisionNo, eventSeq}` |
| 6b | GET `/api/runs/{runNo}/reconcile` | — | `{estTotal, actualTotal, diff, diffDetail:[{shotNo,channel,est,actual}]}`（R5：diffDetail 解析为数组，含 EDIT 价 0 行） |
| 7 | POST `/api/storyboards/compile` | `{runNo(上游运行), episodeNo?, targetSec?, shotRange?}` | `{storyboardId, runNo, status, revisionNo, totalSec, mode, shots[], judge{total,failed,failedShots}}`（R3：创建 BOARD run 同步驱动） |
| 8 | POST `/api/storyboards/{id}/revise` | `{shotNos?[], humanComment?}`（不传取最近 BLOCK 失败镜） | `{revisionNo, rewritten[], judge{failed,failedShots}, status}`（上限 2 轮转 ESCALATED） |
| 9 | GET `/api/storyboards/{id}/violations?scope=` | scope 可选 SHOT/ASSET/SCRIPT/EPISODE | `{items:[{shotNo, rule, scope, severity, detail(含改法)}]}` |
| 10 | POST `/api/assets/characters` | `{projectId, name, anchorCode?, specText?, lockEnabled?}` | `{anchorId, anchorCode, lockEnabled, views:[{view, imageRef}]}`（R4：三视图真实文件，FRONT 贴锚点脸） |
| 10b | POST `/api/assets/anchors` | `{projectId, anchorCode, anchorType?: SCN\|PRP, specText?}` | `{anchorId, anchorCode, anchorType}` |
| 10c | GET `/api/assets?projectId=` | — | `{items:[{id, anchorCode, anchorType, lockEnabled, specText, views[]}]}` |
| 11 | POST `/api/shots/{shotId}/identity-check` | `{}` | `{shotId, red, measure:{shotNo, results:[{anchor, faceFound, cosSim, vlmVerdict, passed, status: PASS\|FAIL\|UNVERIFIED, reason}], threshold}}`（R4：主体口径，落 identity_check） |
| 12 | GET `/api/storyboards/{id}/props` | — | `{ledger:[{shotNo, prop, initPos, holder, endState}], breaks:[{shotNo, prop, from?, to?, reason}]}`（R4：读 prop_ledger + 断点定位） |
| 13 | POST `/api/runs/{runNo}/media/estimate` | `{}` | `{estCredit, breakdown, balance:{limit,reserved,actual,available,affordable}}`（R5：价表+余额校验，limit 为项目切额后钱包） |
| 14 | POST `/api/runs/{runNo}/media/submit` | `{mode: SAMPLE\|FULL}` | `{tasks, reserved, actual, mode, bestOf2Shots}`（R5：槽位级查账不二次扣费；重复提交零新增） |
| 15 | POST `/api/runs/{runNo}/resume` | `{}` | runView（R6-8①：RUNNING 步 RETRY 回 READY 续跑，幂等键不变不二次扣费） |
| 16 | POST `/api/evals/runs` | `{suiteCode?, split?: ALL\|DEV\|HOLDOUT, baselineRunId?}` | report（R6：机判+NA mock judge+基线回归门 PASS/BLOCK） |
| 17 | GET `/api/evals/runs/{evalRunId}/report` | — | `{evalRunId, suiteCode, split, model, promptFp, passRate, verdict, baselineRunId, cases:[{case_code,polarity,split,mech_verdict,judge_score,passed,diff}], regressions[]}` |
| 18 | POST `/api/skills/assemble/preview` | `{taskType, budgetChars?}` | `{system, included, trimmed, totalChars, promptFp, head, budgetChars}`（R6：md 现读热生效） |
| 19 | GET `/api/skills/blocks/{blockCode}` | — | `{block_code, level, domain, priority, file_path, content_fp, source, license, applies_to, invalid_when, content, liveFp, stale}` |

runNo 格式 `RyyyyMMdd-NNNN`。createRun 同步驱动到第一个人工门。MEDIA 阶段含 FFmpeg 渲染，createRun/放行可能耗时 10–30s。

**media-gateway（:8001，R2，Java 内部调用，不直接对前端）**：

| 方法 路径 | 请求 | 响应 |
|---|---|---|
| GET `/health` | — | `{ok, service, mode:"mock", providers:{通道:供应商}, concurrency:{供应商:上限}}` |
| POST `/media/estimate` | `{shotCount, bestOf2Shots?, dialogueCount?}` | `{estCredit, breakdown:{image,video,audio}}`（读价表） |
| POST `/media/submit` | `{runNo, mode: SAMPLE\|FULL, shots:[{shotNo,durationSec,sceneLabel,charsLabel,dialogue?,faceKey?,bestOf2?}], keys:{"镜号:通道[:候选]":幂等键}}` | `{tasks:[{shotNo,channel,submitId,status,file,estCredit,actualCredit,...}], dir}`（**R5 异步：落 PENDING 即返回**；按幂等键去重；IMAGE 贴脸+尾帧链底图，VIDEO 截 last{N}.png；bestOf2 两候选都 SUCCEEDED 才取优晋升） |
| POST `/media/query` | `{runNo, keys?:[]}` | `{tasks:[账本 rec + key]}`（**裸 JSON 无包装**；空 keys=全账本；顺带重投悬挂任务） |
| POST `/media/edit` | `{runNo, shots, aigcLabel?, key?}` | `{path, durationSec, expectedSec, subtitleCount, aigcLabel}`（concat→字幕+AIGC 角标→film.mp4→ffprobe 验时长；R5：key 入 EDIT 账价 0） |
| POST `/media/views` | `{runNo, key, anchorCode, label?}` | `{views:[{view, ref}], dir}`（R4：三视图占位渲染，FRONT 贴脸） |
| POST `/media/identity` | `{runNo, shotNo, anchors[], refs?:{anchor:绝对路径}}` | `{shotNo, results:[{anchor,faceFound,cosSim,vlmVerdict,passed,status,reason}], threshold}`（R4：YuNet+SFace 真实度量） |

### 4.2 规格已定义、R2–R6 落地（请求/响应形状按规格文档）

| # | 方法 路径 | 轮次 | 请求要点 | 响应要点 |
|---|---|---|---|---|
| 7 | POST `/api/storyboards/compile` | R2 | 已落地见 4.1（R3）；shotRange 完整求解器口径一致 | — |
| 8 | POST `/api/storyboards/{id}/revise` | R3 | 已落地见 4.1 | — |
| 9 | GET `/api/storyboards/{id}/violations?scope=SHOT` | R3 | 已落地见 4.1 | — |
| 10 | POST `/api/assets/characters` | R4 + P11 | 已落地见 4.1；P11：`spec` 可传结构化对象（落 `spec_text`，读回时 `GET /api/assets?projectId=` 附带结构化 `spec` 字段） | — |
| 11 | POST `/api/shots/{shotId}/identity-check` | R4 + P10/P11 | 已落地见 4.1；P10：body 可传 `{multiFace:true}` 度量全部 chars（逐脸关联）；P11：网关 `/media/identity` 支持 `sampleFps` 抽帧逐帧度量；另见 P8/P9 `POST /api/shots/{shotId}/quality-check` | — |
| 12 | GET `/api/storyboards/{id}/props` | R4 + P11 | 已落地见 4.1；P11：`?propAnchor=@PRP_xxx` 按道具锚过滤 | — |
| 13 | POST `/api/runs/{runNo}/media/estimate` | R5 | `{storyboardId, bestOf2Shots?:[1,8]}` | `{estCredit, budgetLeft, breakdown:{image:{count,provider},video:{count,provider}}}` |
| 14 | POST `/api/runs/{runNo}/media/submit` | R5 | `{mode: SAMPLE\|FULL, shotNos?}` | `{reserved, tasks:[{shotNo,channel,submitId,status}]}` |
| 15 | GET `/api/runs/{runNo}/reconcile` | R5 | — | `{estTotal, actualTotal, diffDetail}`（R2 最小版已落地，见 4.1 #6b；R5 补 best-of-2 差额明细） |
| 16 | POST `/api/evals/runs` | R6 | `{suiteCode, split: DEV\|HOLDOUT, model?, baselineRunId?}` | `{evalRunId, caseCount, status}` |
| 17 | GET `/api/evals/runs/{id}/report` | R6 | — | `{passRate, vsBaseline:{baseline,regressed[]}, failedCases[], gate: PASS\|BLOCK}` |
| 18 | POST `/api/skills/assemble/preview` | R6 | `{taskType, budgetChars?, extraBlocks?[]}` | `{included:[{block,chars,source}], trimmed:[{block,reason}], totalChars, promptFp}` |
| 19 | GET `/api/skills/blocks/{blockCode}` | R6 | — | `{blockCode, level, domain, meta:{source,license,appliesTo,invalidWhen}, boundTaskTypes}` |

### 4.3 P2/P5/P7/P8/P9/P10/P11/P12 新增接口（与 4.1/4.2 并存）

**质量门 / 多人帧 / 抽帧（P8/P9/P10/P11）**

| 方法 路径 | 请求 | 响应 |
|---|---|---|
| POST `/api/shots/{shotId}/quality-check` | `{}` | `{shotId, quality:{shotNo, passed, ocr:{detected[],matched[],unexpected[],pass,status,fileFound}, asr:{ok,text,language,duration,reason}, dialogue:{pass,status,similarity,threshold}}}`（只读；文件缺失/转写不出=UNVERIFIED 不假通过） |
| POST `/api/runs/{runNo}/shots/{shotNo}/quality-check` | `{}` | 同上（按 runNo+shotNo 定位最新 BOARD 分镜） |
| POST `/api/runs/{runNo}/shots/{shotNo}/identity-check` | `{multiFace?:true}` | `{shotId, measure:{shotNo, results[], threshold, multiFace}, red, multiFace}`（/sample 按钮调用） |
| POST `/media/identity`（网关） | `{runNo, shotNo, anchors[], refs?, sampleFps?, multiFace?}` | 默认主体度量；`multiFace:true` → 逐脸关联（结果含 faceCount/bestFaceIndex/extraFaces）；`sampleFps>0` → 抽帧逐帧，任一帧 FAIL 即 FAIL |
| POST `/media/quality`（网关） | `{runNo, shotNo, expected?, dialogueLine?}` | 同 quality-check 的 quality 字段 |

**平台账本对账（P12）**

| 方法 路径 | 请求 | 响应 |
|---|---|---|
| POST `/media/reconcile/platform`（网关） | `{runNo}` | `{runNo, rows:[{key,channel,resourceId,localActual,platform,mismatch,skipped?}], mismatches[], totalLocal, totalPlatform, diff, ok}`（mock 任务 skipped；平台查不到=null→mismatch，fail-closed） |
| GET `/media/account`（网关） | — | `{availableCredits: int\|null}` |

**认证与行级权限（P2，默认关闭；`HUANMU_AUTH_ENABLED=true` 开启）**

- 请求头 `X-API-Key` 或 `Authorization: Bearer <key>`（app_user 表）；首启 `HUANMU_BOOTSTRAP_KEY` 建 admin。
- 无/错 key → 401；越权/非 ADMIN → 403。`project.owner_id` 为空视为公共模板项目。
- 管理员门：`POST /api/evals/runs`、`POST /api/users`（认证关闭时自动跳过）。
- 公网部署形态：`deploy/nginx-tls.conf` + `deploy/compose-tls.override.yml` + `deploy/README.md`（80→443、TLS、HSTS、/api 限流、后端只绑 127.0.0.1）。

**治理 / 只读 REST（P7，`GovernanceController`，均 `GET`）**

| 资源 | 端点 |
|---|---|
| 运行 | `/api/runs/recent` `/api/runs/status-summary` `/api/runs/{runNo}/steps` `/steps/{stepKey}` `/events` `/artifacts` `/artifacts/{artifactId}` `/budget` `/gates` `/tasks` `/checks` `/summary` `/spend` `/reconcile/history` `/media/ledger` `/media/estimate` `/media/reconcile` `/media/quality` `/media/progress` |
| 事件/产物 | `/api/events` `/api/events/summary` `/api/events/{eventId}` `/api/audit/summary` `/api/audit/events` |
| 项目 | `/api/projects/{projectId}` `/runs` `/assets` `/storyboards` `/storyboards/latest` `/budget` `/stats` |
| 分镜/镜头/判据 | `/api/storyboards/{id}` `/shots` `/shots/{shotNo}` `/judge-results` `/judge/blocking` `/summary`；`/api/shots/{shotId}` `/identity-checks` `/gen-tasks` `/props`；`/api/shot-specs` `/api/judge-results` `/api/judge/rules/{ruleId}` `/api/judge/scopes` `/api/judge/failed` `/api/judge/summary` |
| 资产 | `/api/assets/anchors/{anchorId}` `/refs` `/refs/{view}` `/checks` `/props` `/usage`；`/api/assets/refs/{refId}` `/api/assets/search` `/api/assets/types` `/api/assets/anchor-count` `/api/props/ledger` |
| 价格/预算/媒体 | `/api/prices` `/api/prices/{id}` `/api/prices/current` `/api/prices/summary`；`/api/budget/tokens/{tokenId}` `/api/budget/summary` `/api/budget/braked`；`/api/media/tasks` `/api/media/tasks/{id}` `/api/media/channels` `/api/media/providers` `/api/media/tasks/stats` `/api/media/tasks/failed` |
| 评测 | `/api/evals/suites/{suiteId}` `/cases` `/summary`；`/api/evals/runs` `/api/evals/runs/{id}` `/results` `/failed` `/summary`；`/api/evals/cases` `/api/evals/cases/{caseId}` `/api/evals/stats` `/api/evals/latest` |
| 规则块/装配 | `/api/skills/bindings` `/api/skills/bindings/{taskType}` `/api/skills/task-types` `/api/skills/blocks/{code}/file` `/api/skills/assembly-logs` `/api/skills/assembly-logs/{taskId}` `/api/skills/assembly-logs/latest` `/api/skills/stats` `/api/skills/domains` `/api/skills/levels` `/api/skills/block-count` |
| 用户/流程 | `/api/users` `/api/users/{userId}` `POST /api/users`（admin）`/api/flow/stages` |

## 5. 数据库（26 张表：25 + P2 app_user）

DDL 唯一事实源：`data/schema.sqlite.sql`（SQLite 方言；语义与规格 MySQL 规范一一对应）。初始化：`python scripts/init-db.py`（schema → 登记规则块算指纹 → seed）。

| 模块 | 表 | 关键列 / 唯一键 |
|---|---|---|
| 主数据 | **project** | name/topic/genre/target_sec/budget_credit |
| 控制面 | **wf_run** | run_no(UK), project_id, stage, status, budget_credit, spent_credit |
| | **wf_step** | (run_id,step_key)UK, state(7态CHECK), revision_no(0~2), is_gate, idempotency_key(UK) |
| | **wf_event** | 只追加；(task_id,event_type,payload_fp)UK, seq_no, idx(run_id,seq_no) |
| | **artifact_version** | (ref_uri,version)UK, content_fp, content_json(落地增列) |
| 分镜 | **storyboard** | (run_id,episode_no)UK, target_sec, shot_count, status(DRAFT/CHECKING/PASSED/ESCALATED) |
| | **shot_spec** | (storyboard_id,shot_no)UK, shot_size, camera(CAM1~4 CHECK), movement, duration_sec(4~15 CHECK), spec_json, gen_unit |
| | **judge_rule** | rule_code(UK), scope(SHOT/ASSET/SCRIPT/EPISODE), severity(BLOCK/WARN), incident_ref, fix_hint |
| | **judge_result** | storyboard_id, shot_id(可空=整集级), rule_id, passed, detail |
| 一致性 | **asset_anchor** | (project_id,anchor_code)UK, anchor_type(CHR/SCN/PRP), identity_lock, lock_enabled, spec_text |
| | **asset_ref_image** | (anchor_id,view)UK, view(FRONT/SIDE/BACK), image_ref, face_embedding(BLOB), provider_task_id |
| | **prop_ledger** | (storyboard_id,prop_anchor_id,shot_no)UK, init_pos, holder_anchor_id, end_state |
| | **identity_check** | shot_id, anchor_id, face_found, cos_sim, vlm_verdict, passed |
| 媒体成本 | **budget_token** | run_id(UK), limit/reserved/actual_credit, brake_status(OPEN/BRAKED), version(乐观锁) |
| | **gen_task** | idempotency_key(UK), run_id, shot_no, channel(IMAGE/VIDEO/AUDIO/EDIT), provider, submit_id, est/actual_credit, status |
| | **price_table** | provider, channel, unit, credit_per_unit, effective_from |
| | **reconcile_record** | run_id(UK), est_total, actual_total, diff, diff_detail |
| 评测 | **eval_suite** | (suite_code,version)UK, agent_name, case_count, error_taxonomy |
| | **eval_case** | (suite_id,case_code)UK, polarity(POS/NEG), split(DEV/HOLDOUT), input_json, expect_json |
| | **eval_run** | suite_id, split, prompt_fp, model, pass_rate, baseline_run_id |
| | **eval_result** | (eval_run_id,case_id)UK, mech_verdict(PASS/FAIL/NA), judge_score, raw_output, passed |
| 知识 | **skill_block** | block_code(UK), level(L1/L2), domain, priority(越小越重要), char_len, file_path, content_fp |
| | **skill_block_meta** | block_id(UK), source, license, applies_to, invalid_when |
| | **task_type_binding** | (task_type,block_id)UK, required, budget_chars |
| | **assembly_log** | task_id, task_type, included, trimmed, total_chars, prompt_fp |

种子（`data/seed.sql`）：项目 1001 青霄宗；价表 6 行（mock 四通道 + gpt-image 12/图 + seedance 19/镜）；判据 36 条（SHOT18/ASSET8/SCRIPT6/EPISODE4，每条带事故来源+改法）；绑定 11 条；锚点 8 个（3 角色 2 场景 3 道具）。规则块 8 个由 init-db.py 从 `skills/L1/*.md` 登记。

## 6. 专业术语表

| 术语 | 含义 |
|---|---|
| 控制面 / 内容侧 | Java 管状态与调度；Python 管内容生成。互不越界 |
| 任务信封 / 结果信封 | 跨语言协议：stdin 下发任务（含幂等键/上游 ref/预算），stdout 回结果（产物+判据报告），双向 Schema 校验 |
| 幂等键 | 派发的稳定身份 sha256(runNo\|stepKey\|revisionNo\|上游指纹)；重试不变，防重复扣费 |
| canonical JSON / 指纹 | 键排序+紧凑+UTF-8 原样的规范化序列化，sha256 得 fp；跨语言必须一致 |
| 事件溯源 | 状态不覆盖写，wf_event 只追加带 seq_no，按序回放恢复任意时刻 |
| 人工门 (gate) | 必须停等人确认的步骤；APPROVE 放行 / REVISE 打回 |
| 定向修订 | 只重写被打回镜头，其余冻结；上限初审+2 轮，用尽 ESCALATED 转人工 |
| fail-closed | 判据缺证据/不通过即拦下，绝不默认通过 |
| ShotSpec | 镜头规格强类型模型：景别/机位/运动+动机/光源/起止态/道具持有者/生成单元，封闭枚举 |
| 时长求解器 | 确定性算法（分组枚举+水位填充+余数铺排+邻域爬山）：合计=目标、单镜 4~15s |
| 锚点 | @CHR_角色 / @SCN_场景 / @PRP_道具 的统一资产登记编号 |
| 身份锁 | 标志特征+发型，出图出片随锚点携带；可开关做 A/B |
| 尾帧链 | 上一镜末状态（站位/服装/动作结束态）作为下一镜起点 |
| 道具三态账本 | 初始位置→持有者→结束状态，逐镜接续，断裂即拦 |
| 预算令牌 / 硬刹车 | 预占(reserved)→实扣(actual)；超上限 BRAKED 停止提交 |
| 样片门 | SAMPLE 出 1 镜→人工确认→FULL 全量，防整集烧钱 |
| best-of-2 | 关键镜出两张候选取优，记两笔账 |
| 对账 | 预估 vs 实扣 vs 差额，差异定位镜号 |
| 规则块 / 装配 | L1 工艺知识 md（来源/许可/边界/失效条件）；按 task_type+预算+优先级拼进 system prompt，审计留指纹 |
| EvalOps / 回归门 | 评测集(POS/NEG, DEV/HOLDOUT)→机判优先→NA 走 LLM judge→与基线 diff，退步 BLOCK |
| mock 确定性 | 模板+固定种子，同输入同输出，演示可复现；非"假通过" |
| ref:// | 产物引用协议 ref://类型/runNo/stepKey，版本化，不复制正文 |
| 王牌用例 | 崩溃恢复三点位 / 重复投递幂等 / 并发不超扣 / 求解器性质测试 |

### 6.1 二期验收坑（P4/P6/P1，改代码前必读）

- P4：seed 迁移与基线 seed 撞唯一键时三类表（judge_rule/price_table/asset_anchor）用 INSERT OR IGNORE；迁移语句放 seed-eval-p6.sql 尾部 UPDATE 修旧插用例（OR IGNORE 不更新旧行）。
- P6：`skills.assemble` 默认预算 = min(绑定块 budget_chars)，asset 族 8000 装不下必带块会抛 ValueError——用例显式传预算；solver 硬界单镜 4~15s、目标 20~97s，越界抛 ValueError（期望 error 而非 REVISE）；`judge_case` 的 passed 语义="判分与期望一致"，断言直接取 passed。
- P1：Docker Desktop `com.docker.service` 停着报 unable to start（提权 Start-Service + Automatic）；WSL2 建 docker_data.vhdx 报 ERROR_INVALID_NAME 先 diskpart 预建 expandable VHDX；clash 只监听 loopback → netsh portproxy 0.0.0.0:7898→127.0.0.1:7897 + 防火墙放行，Desktop 代理填 vEthernet(WSL) host 侧 IP:7898（host.docker.internal 休眠换网解析到死 IP）；daemon.json registry-mirrors 国内源；apt 大依赖（ffmpeg 拖 llvm）本网络必卡 → npmmirror 静态 ffmpeg/ffprobe + fonts-wqy-zenhei 小 apt 包；sqlite 不放 Windows bind mount（9p 锁 disk I/O error）→ DB named volume、runs bind 共享；Git Bash smoke 要 MSYS_NO_PATHCONV=1 且 curl -d @body 用 cygpath -w；**新库 seed 守卫不能查 judge_rule 总数**（P4 迁移先插 102 条误判已 seed）→ 查基线判据 SHOT-ONE-ACTION 存在性，test_init_db_fresh.py 锁死新库+幂等二跑。
- T6：studio-web（React 19 + Vite 6 + Tailwind 4 + React Query 5）17 路由 = 原型 16 页 + assets/:id；**设计系统与原型同源**：灰阶 token 亮暗双主题（`index.css` :root/[data-theme=dark]），Tailwind slate/amber/emerald/rose 调色板经 `@theme inline` 映射到 token（页面 utility 类随主题自动切换），logo mark（落日渐变半穹+地平线）、顶栏主题/密度切换 + LIVE/mock 徽章、状态栏均移植；主题/密度存 localStorage（hm-theme/hm-density），main.tsx 首帧前落 dataset 防闪烁；API 客户端 `src/api.js` 浏览器走 vite 代理（/api、/gw）、Node 冒烟走 env 直连，一份代码两端复用；**MEDIA 页选 run 不能取最新**——崩溃演练 run 有账本无 EDIT/无对账记录，要挑有 EDIT SUCCEEDED 的（recon 另挑差 0 的）；DagTemplates 实际 8 人工门（旧注释 9 是错的，ReadEndpointsTest 锁 17 节点/8 门）；网关 /media/file 只读预览路径 resolve 后锁死本 run media 目录防穿越；**列表治理**：Card 标题可折叠（默认展开，extra 控件不触发折叠）、Table 超 20 行自动分页（页脚翻页+总条数），687 运行/138 判据不再整页扑满；`/sample`、`/film` 增「真实样片」折叠区（R8REAL-152628 图/片/音 + R8AUD-154257/154521 配音，账本与产物经网关 /media/query、/media/file live 读取，默认折叠展开才挂播放器；R8REAL 为修复前账本快照需注明视频估 8 真扣 10）；studio-live-check 增 5 条真实样片断言共 36 条。
- T1/T2 实测校准（2026-12-10 积分窗口）：jimeng-video per_sec 2 实测正确，但**估价必须按提交秒数**——非 VIP 时 2.0 mini 撞 5006 回退 1.0 Fast（下限 5s），`clip_price` 对 jimeng-video 用 5s 下限；`actualCredit` 以即梦侧快照 `jimengCredits` 为准（workers），wait 回执缺 `creditsAmount` 时按 skill 定向补查 `resource get`（只读）；real 开关是 IMAGE/VIDEO/**AUDIO** 三个 env（漏一个该通道留 mock）；TTS 全链路（voice ls→create→quote→run wait）实测 >90s，轮询窗 ≥300s；**并发不超扣用例只能在 mock 模式跑**——real 模式会经控制面真提交真渲染扣积分（本轮曾因此泄漏 25 积分），`test_concurrent_reserve` 已加模式保险丝（网关非 mock 即 skip）；没外网的以太网口抢默认路由会致即梦直连超时（绑 WLAN 实测 200 定位），改 InterfaceMetric 需管理员权限。
- 推送纪律：GitHub 直连被 reset，必须经用户 clash（7897）；**clash 内核归用户管，Agent 不代起/代杀/不占用**（曾手动起 verge-mihomo 占 7897 被纠偏）；`scripts/git-push.ps1` 只探测端口，内核没开就 exit 2 提示用户自开；隔夜休眠后 clash 内核可能不自启，推送前先探测。

## 7. 常用命令

```powershell
pwsh -File scripts/env-check.ps1                      # 环境自检（8 项）
python scripts/init-db.py                             # 建库+规则块+种子（幂等）
cd agent-runtime; uv sync; uv run pytest -q           # Python 测试
cd control-plane
$env:JAVA_HOME='D:\dev\sdk\jdk17'
& 'D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd' -s ..\scripts\maven-settings.xml test     # Java 测试
& 'D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd' -s ..\scripts\maven-settings.xml spring-boot:run  # 起控制面 :8080
cd ..\media-gateway; uv sync; uv run uvicorn media_gateway.app:app --port 8001                # 起媒体网关 :8001
pwsh -File scripts/e2e-r1-smoke.ps1                   # R1 API 冒烟（15 断言）
pwsh -File scripts/e2e-r2-smoke.ps1                   # R2 全链路（16 断言）：四阶段→成片→账本
pwsh -File scripts/e2e-r3-smoke.ps1                   # R3（13 断言）：FULL 编译→violations→修订→上限
node scripts/frontend-live-check.mjs                  # 原型 API 代码连真实后端
node scripts/studio-live-check.mjs                    # T6 studio-web 17 路由 live 冒烟（需 :8080 + :8001）
cd studio-web; npm install; npm run build             # T6 工程化构建（npmmirror）
```

## 8. 规格全文行号索引（需要更细字段时再查）

`docs/项目表述-纯文本.md`（2157 行）：功能清单 199–218 ｜ 架构图 244 ｜ 控制面 DDL 380–437 / 接口 438–552 / 时序 555 / LangGraph 590 ｜ 分镜 DDL 673–726 / 编译 730 / 修订 789 / 违规 828 ｜ 资产 DDL 978–1030 / 登记 1034 / 身份 1092 / 道具 1144 ｜ 媒体 DDL 1307–1364 / 预估 1368 / 提交 1410 / 对账 1446 ｜ 评测 DDL 1585–1638 / 发起 1642 / 报告 1672 ｜ 知识 DDL 1820–1871 / 装配 1875 / 详情 1925 ｜ 前端路由 2035。

# 幻暮 · AI 漫剧自动化生产平台（aigc-manju）

> 一句话：把「选题 → 市场分析 → 故事 → 分镜 → 资产 → 样片 → 全量出片 → 对账」整条漫剧生产线搬进一个可逐步确认的工作台。**Java 管状态，Python 管内容**，两边只靠三个 Schema 通信。

单人自研项目（求职面试用途），按 2–3 天 AI 执行时间盒分轮复现中。演示题材：**青霄宗·废柴觉醒**（沈青梧 / 赵衡 / 玄铁令）。

## 架构

```
studio-web (React 工作台，开发端口 :5173，部署由 nginx 提供静态资源)
      │ REST
control-plane (Java 17 + Spring Boot 4.1.3, :8080)
  7 态事件状态机 · 四阶段 DAG(17 节点/8 人工门) · 幂等键派生 · 预算令牌
      │ 任务信封(stdin) / 结果信封(stdout)，JSON Schema 双向校验
agent-runtime (Python 3.14 + Pydantic, 子进程无端口)
  Router → 各内容子图（R1: echo；R2 起: 市场/故事/分镜/资产）
media-gateway (FastAPI :8001, R2)  ·  eval-runner (pytest, R6)
存储：SQLite WAL（唯一写者=控制面）· 产物按 run 隔离 data/runs/<runNo>/
```

核心机制（已落地并有测试）：

- **事件溯源**：状态只由事件推进，`wf_event` 只追加带 `seq_no`，崩溃后按序回放。
- **幂等键**：`sha256(runNo|stepKey|revisionNo|上游产物指纹)`，重试同键，防重复扣费。
- **canonical JSON 指纹**：键排序 + 紧凑 + UTF-8 原样，Java/Python 跨语言对齐（有对齐测试）。
- **人工门**：APPROVE 放行 / REVISE 定向修订；初审 + 2 轮用尽转人工（ESCALATED）。
- **fail-closed**：判据缺证据即拦，mock 不走假通过旁路。

## 快速开始（Windows）

前置：JDK 17（`D:\dev\sdk\jdk17`）、Maven 3.9.4、Python 3.14 + uv、Node 22、Git、FFmpeg（`D:\dev\software\FFmpeg`）。

一键启动（推荐，幂等复用、`-Restart` 强制重起；后端默认 mock 不烧积分）：

```powershell
pwsh -File scripts/start-backend.ps1     # 控制面 :8080 + 媒体网关 :8001（mock）；就绪后探测真实样片账本
pwsh -File scripts/start-frontend.ps1    # studio-web :5173（缺依赖自动 npm install；自检 /api 与 /gw 双代理）
pwsh -File scripts/start-frontend.ps1 -Open   # 同上并自动开浏览器
```

工作台列表均支持面板折叠 + 表格分页（20 行/页）；`/sample`、`/film` 含「真实样片」折叠区（付费真链路产物，经网关只读预览）。

手动分步：

```powershell
pwsh -File scripts/env-check.ps1          # 1) 环境自检（8 项全 PASS）
python scripts/init-db.py                 # 2) 建库：26 张表 + 138 判据 + 28 规则块 + 20 套 108 条评测（含 HOLDOUT）+ 种子（幂等，旧库自动迁移）
pwsh -File scripts/fetch-models.ps1       # 3) YuNet/SFace 人脸模型（R4 视觉度量需要；挂代理下载，落 data/models/）
cd agent-runtime; uv sync; cd ..          # 4) Python 依赖（清华源可选 $env:UV_DEFAULT_INDEX）

cd control-plane
$env:JAVA_HOME='D:\dev\sdk\jdk17'
& 'D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd' -s ..\scripts\maven-settings.xml spring-boot:run   # 5) 起控制面 :8080

cd ..\media-gateway; uv sync; uv run uvicorn media_gateway.app:app --port 8001                  # 6) 起媒体网关 :8001（R2 成片需要）
```

正式工作台在 `studio-web/`。运行 `npm ci` 后执行 `npm run dev`，访问 http://127.0.0.1:5173/ 。部署见 [部署说明](deploy/README.md)，隔离测试和验收状态见 [执行清单](docs/remaining-work.md)。真实冒烟脚本默认只预检。

历史原型可在浏览器打开 `prototype/幻暮工作台原型.html` → 「运行时间线」页：自动探测控制面，**LIVE** 后可选阶段创建运行、看真实事件流、对人工门放行/打回；断连自动回退 MOCK。

在线原型（与本地逐字同步，发布哈希校验一致；在线环境连不到本机后端时自动回退 MOCK）：https://wcnac7h0chg2.doubao.link/app/app_17khp91c60a

**演示脚本（从零到成片）**：`pwsh -File scripts/e2e-r2-smoke.ps1` 一条命令跑完四阶段并产出真实成片 `data/runs/<runNo>/media/film.mp4`（FFmpeg 拼接 + 字幕烧录 + AIGC 角标 + ffprobe 验时长）；成本闭环看 `e2e-r5-smoke.ps1`（预估→样片门→best-of-2→对账 142）；治理王牌看 `e2e-r6-smoke.ps1`（评测回归门 BLOCK + 崩溃三点位续跑不二次扣费，会自行重启控制面）。

API 冒烟：

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8080/api/runs -ContentType 'application/json' -Body '{"projectId":1001,"stage":"MARKET","budgetCredit":600}'
Invoke-RestMethod http://localhost:8080/api/runs/<runNo>/timeline
Invoke-RestMethod -Method Post -Uri http://localhost:8080/api/runs/<runNo>/gates/market.report/decision -ContentType 'application/json' -Body '{"decision":"APPROVE"}'
```

## 测试

```powershell
cd agent-runtime; uv run pytest -q        # Python 359 条：契约/信封/指纹/内容 Agent/求解器性质 200 种子/判据 fixture/修订冻结/评测 14 参数化/装配器元数据与热生效/台词转换层 5/P4 五批 138 判据正反例+夹具守卫+分布验收/P6 二十套全绿+HOLDOUT 切分/P1 新库首启 seed 守卫回归
cd control-plane; & 'D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd' -s ..\scripts\maven-settings.xml test
                                          # Java 24 条：状态机矩阵/幂等键/跨语言指纹/契约/真实子进程集成/T6 只读端点契约 7
node scripts/prototype-smoke.mjs          # 前端 16 页 + LIVE/MOCK 时间线冒烟
pwsh -File scripts/e2e-r1-smoke.ps1       # R1 API 冒烟（15 断言，需控制面 :8080）
pwsh -File scripts/e2e-r2-smoke.ps1       # R2 全链路（16 断言，需 :8080 + :8001）：四阶段 → 真实成片 → 账本 97/97/0
pwsh -File scripts/e2e-r3-smoke.ps1       # R3（13 断言）：FULL 12~20 镜编译 → violations → 定向修订 → 上限转人工
pwsh -File scripts/e2e-r4-smoke.ps1       # R4（16 断言）：三视图登记 → 道具账本 → 真实余弦 → 换脸标红 → 无脸无法验证 → DAG 拦截
pwsh -File scripts/e2e-r5-smoke.ps1       # R5（17 断言）：预估余额 → 样片 REVISE 退回分镜 → best-of-2 两笔取优 → AUDIO/EDIT 入账 → 对账 142 闭环 → 重复提交零扣费
pwsh -File scripts/e2e-r6-smoke.ps1       # R6（26 断言）：评测 14 条基线 → 退步 BLOCK → md 热生效 → 崩溃三点位续跑不二次扣费 → 重复投递零扣费
cd media-gateway; uv run pytest -q       # 29 条：视觉 7 + providers 6 + workers 4 + 并发不超扣 1 + 即梦适配器 10（AUDIO TTS/element 参考）+ 产物只读端点 1（并发需 :8080 且网关 mock，否则自动 skip——real 模式会真扣积分；视觉需 data/models）
node scripts/frontend-live-check.mjs      # 原型 API 代码原样连真实后端（REVISE + 两门放行 → DONE）
node scripts/studio-live-check.mjs        # T6：studio-web 17 路由 live 冒烟 31 断言（需 :8080 + :8001）
cd studio-web; npm install; npm run build # T6：React 19 + Vite + Tailwind 4 + React Query 工程化构建
python scripts/mcp-smoke.py               # P3：外部 Agent 经 MCP stdio 一次生产 + estimate + eval（需 :8080 + :8001）
# P1 容器栈验收（Docker Desktop + WSL2；验收端口 18080/18001/18081 避开本机开发服务）：
docker compose -f deploy/docker-compose.yml -f deploy/compose-acceptance.override.yml -p huanmu up -d --build
& 'C:\Program Files\Git\bin\bash.exe' -lc 'cd /d/dev/ideaWork/aigc-manju; HUANMU_SMOKE_BASE=http://127.0.0.1:18080 JQ_PY=/d/dev/sdk/python-3.14.6/python.exe bash deploy/compose-smoke.sh'
                                          # 5 断言：建项目 → 编译分镜 → MEDIA SUCCEEDED → 成片落容器卷 → 评测回归门 PASS
```

## 进度（轮次制，每轮 tag 可回退）

| 轮次 | 内容 | 状态 |
|---|---|---|
| R0 | 骨架 + 三契约 + 25 张表 + 种子 + 规则块 8 + FFmpeg + 环境自检 | ✅ tag `r0` |
| R1 | Java 控制面（状态机/事件/幂等/子进程信封/5 端点）+ echo 子图 + 需求/开发文档 | ✅ tag `r1` |
| R2 | 垂直切片：mock LLM → 分镜 → media-gateway → FFmpeg 真实成片 + 预算最小版 | ✅ tag `r2` |
| R3 | 时长求解器 + 判据引擎 + 定向修订 + violations | ✅ tag `r3` |
| R4 | 一致性三层：锚点三视图/道具账本/尾帧链 + YuNet/SFace 真实余弦 + 换脸标红 | ✅ tag `r4` |
| R5 | Provider 四通道 + 样片门 + best-of-2 + 对账 + 并发不超扣 | ✅ tag `r5` |
| R6 | EvalOps + 规则装配器 + 四个王牌用例 + 全量回归 | ✅ tag `r6` |
| R7（可选） | 前端工程化（React 19 + Vite），17 页全量接真实 API | ✅ T6 已验收（17 路由、live-check 36 断言） |
| R8 | 真实模型接入：文本闭环（DeepSeek-V4.1-Flash + judge）；即梦媒体适配器+价表校准就绪、真实冒烟待积分 | ✅ 文本 / ⏸ 媒体 |
| 二期 P3 | MCP server（stdio 6 tool）+ 外部客户端一次生产冒烟 | ✅ |

## 文档

- `docs/usage.md` —— 使用说明：从零启动 / 完整演示 / 治理王牌 / 测试矩阵 / 排障
- `docs/requirements.md` —— 功能需求 / 用户故事 / 验收标准 / 王牌用例
- `docs/development.md` —— 接口文档 / 26 张表字典 / 技术选型 / 术语表 / 常用命令
- `contracts/artifact-ref.md` —— ref:// 协议 + canonical JSON + 幂等键口径
- `docs/superpowers/specs/` —— 设计文档 v2、后端轮次清单、前端计划
- `design-system/` —— 设计令牌 + 幻暮品牌标（A3 叠影）

## 边界与已知限制（一期）

- mock 默认（确定性模板 + 固定种子）；文本真接已闭环：`HUANMU_LLM=real`（DeepSeek-V4.1-Flash）、`HUANMU_EVAL_JUDGE=deepseek`（思考模式留档）；即梦媒体通道适配器就绪、真实冒烟待积分充值；key 不入日志。
- 本机演示 + git，不做公网部署；Docker Compose 三容器（控制面/媒体网关/nginx）已于 P1 本机验收 ALL PASS（DB 走容器本地卷避 9p sqlite 锁；ffmpeg 静态二进制+中文字体入镜像）。
- 规模数字（124 API / 4296 测试 / 28 规则块）：28 规则块已于 P5 达成（分镜 16/剧本 8/资产 7 装配，31 绑定）；判据 138 条（SHOT70/ASSET32/SCRIPT23/EPISODE13）已于 P4 五批达成；评测 20 套 108 条（每套含 HOLDOUT）已于 P6 达成；API 已扩到 **控制面 131 个映射（P7 GovernanceController）+ 网关 9 个**，超过 124 口径；T6 前端工程化 studio-web（17 路由真 API）已验收。
- 多用户权限为可选（P2）：默认关闭（不设 `HUANMU_AUTH_ENABLED=true` 即一期行为）；开启后 `/api/**` 需 `X-API-Key`（或 `Authorization: Bearer`），`project.owner_id` 做项目归属隔离；首个管理员用 `HUANMU_BOOTSTRAP_KEY`。公网部署仍未做。
- SQLite 单机单写者；多用户权限二期已落可选认证与项目归属隔离（P2，默认关闭）；公网部署 TLS 反代配置已就绪（`deploy/nginx-tls.conf` + `compose-tls.override.yml`，容器内 443 实跑待 Docker）；MCP server 已实装（P3，`mcp-server/server.py`）。仍未完成：任务 #26 付费复跑 + `r8` tag、P12 `real run reconcile diff=0`、Docker 容器/TLS 实跑验证、P13 手机 APP 预留；详见 `HANDOFF.md` §6。
- 崩溃钩子 `crashPoint`（run 输入）仅测试用：三点位 halt(93) + flag 闩一次性；生产路径不携带该字段即无影响。
- 规则块 md 现读热生效；DB 登记指纹滞后时 `GET /api/skills/blocks/{code}` 标 `stale=true`，重跑 `init-db.py` 对齐。
- 前端一期原型 16 页（LIVE 桥覆盖 runs/timeline/gates）已保留；T6/R7 工程化前端 studio-web 17 路由全量接真实 API（live-check 36 断言绿）。
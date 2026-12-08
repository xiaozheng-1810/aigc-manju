# 幻暮 · 使用说明

AI 漫剧自动化生产平台（aigc-manju）从零启动、完整演示与排障手册。
配套：`README.md`（概览）、`docs/requirements.md`（需求）、`docs/development.md`（实现与踩坑）、`docs/superpowers/specs/2026-12-08-backend-rounds.md`（轮次规格）。

## 1. 系统构成

| 进程 | 端口 | 职责 |
|---|---|---|
| control-plane（Java 17 / Spring Boot） | 8080 | 工作流状态机、9 道人审门、预算账本、崩溃恢复、评测单写者、技能装配落库 |
| media-gateway（Python / FastAPI） | 8001 | 四通道异步任务池（IMAGE/VIDEO/AUDIO/EDIT）、幂等键、预占-实扣-对账、视觉一致性 |
| agent-runtime（Python 包，无独立端口） | — | 内容子图（剧本/分镜/资产）、求解器、机判、技能装配器、评测算子；被控制面经 CLI 调用 |
| 前端原型（单文件 HTML） | 文件直开 | 16 页工作台，mock/live 双数据源 |

数据：`data/manju.db`（SQLite，25 表，WAL 单写者=控制面）；产物：`data/runs/<runNo>/media/`；视觉模型：`data/models/`（gitignore，脚本可复现下载）。

## 2. 前置条件

- JDK 17（`JAVA_HOME=D:\dev\sdk\jdk17`）、Maven 3.9.4、Git、Python 3.14、uv（`%USERPROFILE%\.local\bin\uv.exe`）、Node 22、FFmpeg/ffprobe（`D:\dev\software\FFmpeg\`）。
- 一键核验：`pwsh -File scripts/env-check.ps1` → 期望 `RESULT: ALL PASS`（8 项）。
- 依赖安装（两个 Python 工程各一次）：
  ```powershell
  $env:UV_DEFAULT_INDEX='https://pypi.tuna.tsinghua.edu.cn/simple'
  cd agent-runtime; & "$env:USERPROFILE\.local\bin\uv.exe" sync
  cd ..\media-gateway; & "$env:USERPROFILE\.local\bin\uv.exe" sync
  ```
- 视觉模型（仅 R4 一致性校验需要，缺失时相关测试自动 skip）：`pwsh -File scripts/fetch-models.ps1`。

## 3. 从零启动（四步）

```powershell
# 1) 建库/迁移/种子（幂等，可重复执行；旧库自动补迁移与评测种子）
& 'D:\dev\sdk\python-3.14.6\python.exe' scripts\init-db.py

# 2) 媒体网关（前台或自开终端）
cd media-gateway; & "$env:USERPROFILE\.local\bin\uv.exe" run uvicorn media_gateway.app:app --port 8001

# 3) 控制面（另开终端）
cd control-plane; $env:JAVA_HOME='D:\dev\sdk\jdk17'
& 'D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd' -s ..\scripts\maven-settings.xml spring-boot:run

# 4) 前端：浏览器直接打开 prototype/幻暮工作台原型.html（live 模式连 8080/8001）
```

探活（**用 127.0.0.1，别用 localhost**，本机 IPv6 解析会慢/失败）：
```powershell
Invoke-RestMethod http://127.0.0.1:8080/api/projects   # 控制面
Invoke-RestMethod http://127.0.0.1:8001/health         # 网关，providers 应含 IMAGE/VIDEO/AUDIO/EDIT
```

## 4. 完整演示：一条片子从立项到成片

UI 路径：原型「项目列表 → 新建项目 → 运行详情」，逐门点「批准」，样片门看样片后批准，终片门下载 `film.mp4`。

API 路径（PowerShell，`$b='http://127.0.0.1:8080/api'`）：
```powershell
# 立项（种子项目 1001 已带锚点资产，可直接用）
$run = (Invoke-RestMethod "$b/runs" -Method Post -ContentType 'application/json' `
        -Body '{"projectId":1001,"stage":"SIMPLIFIED"}').data
$r = $run.runNo

# 看状态与待审门
(Invoke-RestMethod "$b/runs/$r").data | ConvertTo-Json -Depth 5
# 批门（stepKey 见 timeline；decision=APPROVE/REVISE/REJECT）
Invoke-RestMethod "$b/runs/$r/gates/script.review/decision" -Method Post `
  -ContentType 'application/json' -Body '{"decision":"APPROVE"}'

# 成本闭环：预估 → 样片提交 → 对账 → 全量提交
Invoke-RestMethod "$b/runs/$r/media/estimate" -Method Post
Invoke-RestMethod "$b/runs/$r/media/submit" -Method Post -ContentType 'application/json' -Body '{"mode":"SAMPLE"}'
Invoke-RestMethod "$b/runs/$r/reconcile"
Invoke-RestMethod "$b/runs/$r/media/submit" -Method Post -ContentType 'application/json' -Body '{"mode":"FULL"}'
```
门顺序与账本数字（24s SIMPLIFIED 3 镜）：样片 need=33、两样片 66、全片预估 109、终账 142；R2 plain 流程终账 97。价表：图 12/镜 19/句 2/剪辑 0。
一键复现：`pwsh -File scripts/e2e-r2-smoke.ps1`（出片）、`e2e-r5-smoke.ps1`（成本闭环 17 断言）。

## 5. 治理王牌演示

- **预算刹车**：项目余额 100、8 并发 createRun → 3 成功 5 刹车，占用 99（`scripts/e2e-r5-smoke.ps1` 并发段；口径=estimate 的 reserved+actual）。
- **崩溃恢复**：建 run 带 `"crashPoint":"before_submit|after_submit|before_ingest"` → 命中即 halt(93)；`POST /runs/{runNo}/resume` 续跑 → 账本 3 笔、实扣 33、预占 0、重复提交零新增（`e2e-r6-smoke.ps1`，flag 闩保证 resume 不再二次崩溃）。
- **评测回归门**：
  ```powershell
  $e = (Invoke-RestMethod "$b/evals/runs" -Method Post -ContentType 'application/json' -Body '{"suiteCode":"manju-core"}').data
  Invoke-RestMethod "$b/evals/runs/$($e.evalRunId)/report"   # 基线 14/14，passRate=1
  # 二跑带基线：{"baselineRunId":<id>} → diff 全 SAME；人为退步 → verdict=BLOCK + 退步清单
  ```
- **技能装配/热生效**：`POST /api/skills/assemble`（按 task_type 装配，置首块永不裁）、`GET /api/skills/preview?taskType=...`、`GET /api/skills/blocks/{code}`（liveFp/stale）。改 `skills/L1/*.md` 一行 → 指纹即变；还原即回退。装配回执落 `assembly_log`。

## 6. 测试自检矩阵（全绿基线）

| 命令 | 期望 |
|---|---|
| `pwsh -File scripts/env-check.ps1` | 8 项 ALL PASS |
| `mvn -s ..\scripts\maven-settings.xml test`（control-plane） | 17 |
| `uv run pytest -q`（agent-runtime） | 227 |
| `uv run pytest -q`（media-gateway） | 18 |
| `pwsh -File scripts/e2e-r1-smoke.ps1` … `r6` | 15/16/13/16/17/26 |
| `node scripts/frontend-live-check.mjs` | 5 ALL OK |
| `node scripts/prototype-smoke.mjs` | 16 页 ALL OK |
| `uv run python ..\scripts\llm-real-smoke.py`（agent-runtime 目录，耗少量 tokens） | LLM/JUDGE REAL PASS |

注意：e2e-r6 会自行停/起控制面三次（detached 拉起），跑完服务仍在；跑 e2e 期间不要并行跑依赖 8080 的其它测试。

## 7. 排障

- **端口占用**：`Get-NetTCPConnection -LocalPort 8080,8001` 找 PID；e2e 脚本自带 StopPlane/StartPlane。
- **uv 未找到**：不在 PATH，用绝对路径 `%USERPROFILE%\.local\bin\uv.exe`（env-check 已按此探测）。
- **模型缺失**：R4 视觉测试 skip 而非 fail；`fetch-models.ps1` 复现下载（yunet 232KB / sface 37MB）。
- **PowerShell 内嵌 python -c 转义炸**：用 `scripts/dbq.py "<SQL>"` 只读查库（打印首行首列）。
- **推送走代理**：`git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push origin master:main <tag>`。
- **网关响应是裸 JSON**（无 `{code,data}` 包装），控制面才有 ApiResponse；写脚本别套错层。
- **SQLite 单写者**：只有控制面写库；Python 侧只读。并发写入会 lock。

## 8. 已知限制

1. 视觉为 mock 占位渲染（渐变+标签+字幕+「AI生成」角标）；文本+judge 已接 DeepSeek-V4.1-Flash（`HUANMU_LLM=real` / `HUANMU_EVAL_JUDGE=deepseek`，key=`DEEPSEEK_API_KEY`；默认 mock 不影响回归）；媒体三通道即梦/LibTV 适配器待授权。
2. 单机 SQLite + 单写者，未做分布式/多实例。
3. HOLDOUT 4 条评测用例只留档不参与 DEV 回归门。
4. 崩溃钩子 crashPoint 仅测试用途，flag 闩一次性。
5. 修订上限 MAX_REVISION=2；BOARD 修订只重开 compile+judge，下游门首轮已批不重停。
6. 前端为单文件原型（mock/live 双源），工程化（R7）为可选加分项未启动。
7. 在线原型为 R3 桥版快照，与本地逐字一致但不随本地更新。
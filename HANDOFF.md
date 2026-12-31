# 幻暮（aigc-manju）工作状态交接

> **本地后续更新**　基于 b94649d 的实现与验证以[执行清单](docs/remaining-work.md)为准。下文为历史记录。付费脚本已改为默认只读预检。Docker TLS 及真实付费仍待验证，未发布 r8。


> 更新：2026-12-31（VLM real 实测 + HANDOFF 记录修正）。**换模型 / 上下文压缩后先读本文件再动手**。当前 HEAD=`81b6002` + 本次文档提交（已推送 origin/main）。
> 本文件是状态快照，不是设计文档；设计口径见 README.md 与 docs/development.md。
## 0. 恢复三步

1. 读本文件 + `docs/development.md` §6（坑位实录）+ README 快速开始。
2. 探端口 8080 / 8001 / 5173。**本机没有 pwsh（PowerShell 7），只有 Windows PowerShell 5.1**——`scripts/start-backend.ps1`/`start-frontend.ps1` 里的 `Start-Process pwsh` 不适用，需直接起服务：控制面 `mvn -s scripts/maven-settings.xml spring-boot:run`（cwd control-plane，JAVA_HOME=`D:\dev\sdk\jdk17`），网关 `uv run uvicorn media_gateway.app:app --port 8001`（cwd media-gateway，先清 `HUANMU_PROVIDER_*` 保 mock），前端 `npm run dev`（cwd studio-web）。默认 mock，不烧积分。
3. 回归基线：`node scripts/studio-live-check.mjs`（36 断言）；`cd studio-web; npm run build`；Java `mvn test`（34）；网关 `pytest`（45）；agent `pytest`（379）。付费链路先查余额再动（见 §6.1）。

## 1. 项目一句话

AI 漫剧自动化生产平台「幻暮」：Java 控制面管状态 / DAG / 人工门 / 预算，Python agent-runtime + media-gateway 管内容与渲染；4 阶段 17 节点 8 人工门、138 判据 fail-closed、20 套 108 评测含 HOLDOUT 门、mock/real 双供应商。求职面试复现项目，用户=小正。

## 2. 仓库与版本

- 本地 `D:\dev\ideaWork\aigc-manju`；远端 https://github.com/xiaozheng-1810/aigc-manju ，main=`d6d3a1d`，工作树干净、无未推 commit。
- 近期链（2026-12-31 本轮）：`2486594`(MEDIA 按钮) → `a8b7007`(P5) → `a5583f4`(P8/P9 网关) → `ccfc386`(P8/P9 控制面) → `a408587`(P11) → `8f4fde6`(P10) → `e08504b`(P2 认证/归属) → `8638554`(P7) → `7f0082d`(P2 行级访问) → `6c67756`(/sample 质检入口) → `a099673`(P2 公网部署/403) → `f7d4feb`(P12 自动对账) → `95143bc`(接口文档/schema) → `d6d3a1d`(HANDOFF 未完成清单)。
- tags r0–r6 在；**r8 未打**（等付费复跑，见 §6.1）。
- 推送只走 `scripts/git-push.ps1`：先探 7897（Clash Verge），不通自动回退系统代理端口（2026-12-31 用户新梯子在 **7892**，实测 GitHub 200）；都不通 exit 2，**不代起**，提示用户自开后复跑。**坑**：PowerShell 5.1 按 ANSI 读无 BOM 的 UTF-8 脚本会乱码解析失败 → 生成一份带 BOM 的临时副本（放回 `scripts/` 下以保 `$PSScriptRoot` 正确）再执行，跑完删掉；不要改仓库文件编码。

## 3. 环境路径（本机 Windows，pwsh 7，Bash 禁用）

- JDK17 `D:\dev\sdk\jdk17`；mvn `D:\dev\sdk\apache-maven-3.9.4\bin\mvn.cmd`（`-s scripts\maven-settings.xml`）
- python `D:\dev\sdk\python-3.14.6\python.exe`；uv `%USERPROFILE%\.local\bin\uv.exe`
- ffmpeg/ffprobe `D:\dev\software\FFmpeg\`；git `C:\Program Files\Git\cmd\git.exe`
- 服务日志：`%TEMP%\cp-live.log`（控制面）/ `gw-mock.log` + `gw-err.log`（网关）/ `studio-dev.log`

## 4. 服务状态（2026-12-31 实测）

- 控制面 :8080 **LISTEN**（认证默认关闭 auth-off，就绪探针 `/api/flow/templates`，**`/api/health` 是 404**）；网关 :8001 **LISTEN**（mock）；vite :5173 **LISTEN**（2026-12-31 本轮已起 `npm run dev`，live-check 36 断言 ALL PASS）。启动命令见 §0 第 2 条。
- Docker Desktop：**未运行**（`docker ps` 报 `npipe:////./pipe/dockerDesktopLinuxEngine` 找不到，`com.docker.service` Stopped）；`dreamina-canvas` CLI 不在 PATH；代理 7892 可通、7897 不通。

## 5. 已完成（不要重做）

- R0–R6 全阶段 + 二期（138 判据 / 20 套评测 / Docker compose 文件）；T1/T2 即梦三通道适配器与价表校准；T3 真实文本全链路；T5 在线原型发布；T6 studio-web 17 路由真 API。
- 12-10 付费窗口收尾：真冒烟三通道 SUCCEEDED（图 3 + 视频真扣 10 + 音 2 积分）、AUDIO 收尾 2×1，余额 40→0；四处修复在 `b80f4d7`（估价按提交秒 5s 下限 / actual 取 jimengCredits / wait 缺 creditsAmount 补查 / 并发用例 mock 保险丝）。
- 设计系统移植 `f78aee7`：logo mark、灰阶 token 亮暗双主题、密度切换、LIVE/mock 徽章、状态栏，与原型逐字同源；localStorage 持久化防闪烁。
- `8188e86`：全面板可折叠 + 表格 20 行/页分页；`/sample`、`/film`「真实样片」折叠区（R8REAL-152628 图/片/音 + R8AUD-154257/154521 配音，经网关 `/media/query`、`/media/file` live 只读读取，默认折叠）；启动脚本 `-Open`、双代理自检、样片账本探测；live-check 31→36 断言。
- Docker WSL 磁盘搬离 C：junction `C:\Users\21306\AppData\Local\Docker\wsl\disk` → `D:\dev\sdk\docker-deskbook\disk`（docker_data.vhdx 7.41GB，字节校验过，可逆：删 junction + robocopy 回搬）。
- 2026-12-31 本轮（除手机 P13 预留外，继续消化二期）：**MEDIA 发起按钮已进 `/sample`**（选项目→发起 MEDIA 运行，默认 mock）；**P5** 规则块 8→28 + 绑定 31（seed + init-db 旧库迁移）；**P8/P9** 网关 `quality.py`（RapidOCR 画面文字 + faster-whisper 语音校对，ffmpeg 解码绕 av 兼容坑）+ `POST /media/quality` + `POST /api/shots/{shotId}/quality-check`（只读，产物缺失=UNVERIFIED 不假通过）；**P10** 多人帧逐脸关联 `check_multi_face` + `/media/identity` multiFace + 低分复核 `vlm_review`（`HUANMU_VLM=real`+key 走真视觉模型，否则 mock）；**P11** 结构化 spec + `propAnchor` 过滤 + `sampleFps` 抽帧逐帧度量；**P2** 可选多用户权限（`AuthFilter` 默认关闭，`HUANMU_AUTH_ENABLED=true` 开启 API Key 认证；`app_user` 表 + `project.owner_id` 迁移；项目/运行归属隔离）；**P7** `GovernanceController` 补 60 个治理/只读 REST 端点（控制面映射 129 个 + 网关 9）。提交 `2486594`/`a8b7007`/`a5583f4`/`ccfc386`/`a408587`/`8f4fde6`/`e08504b`/`8638554`。
- 2026-12-31 本轮追加（goal round）：**P2 行级访问控制补齐**——`AccessGuard`（项目/运行/分镜/镜头/锚点/管理员角色）+ `RunController`/`AssetController`/`ShotController`/`StoryboardController` 接入 + `RowAccessInterceptor` 统一拦截 `/api` 下带资源编号路径；认证开启态实测：无 key/错 key=401、admin 访问正常、跨用户项目被拒（400）；实测后已清掉测试用户/项目、控制面恢复默认认证关闭模式。**`/sample` 接上 P8/P9/P10**：加「质检镜N」「多人帧身份度量」按钮 + 运行级便捷端点 `POST /api/runs/{runNo}/shots/{shotNo}/quality-check`、`.../identity-check`（body `{multiFace:true}`）；`tsc --noEmit` + `npm run build` 绿，live-check 36 绿，端点实测可用。提交 `7f0082d`/`6c67756`，已推送 origin/main（`625c274..6c67756`）。
- 2026-12-31 goal round 2：**P2 公网部署配置落地**——越权改 403（`AccessDeniedException` + `WebConfig.Errors.forbidden`）+ 管理员角色门（`/api/evals/runs` 写、`/api/users` 建；认证关闭时自动跳过）；新增 `deploy/nginx-tls.conf`（80→443、TLS1.2/1.3、HSTS 等安全头、/api 限流 10r/s 突发 20、透传 `X-API-Key`/`Authorization`）、`deploy/compose-tls.override.yml`（控制面/网关只绑 `127.0.0.1`）、`deploy/README.md`（证书生成/启动/认证/验证步骤）。auth-on 本机实测：无 key/错 key=401、越权=403、USER 建用户/跑评测=403、admin 正常；随后清空测试用户/项目并恢复 auth-off。提交 `a099673`。**注意**：本机无 nginx/Docker，TLS 配置只做了静态校验（大括号/指令/YAML 可解析），容器内 443 实跑待 Docker Desktop。
- 2026-12-31 goal round 3：**P12 自动对账已落**——新增 `media_gateway/platform_reconcile.py`（本地账本↔即梦平台账本逐资源 `resource get` 只读比对；CLI 缺失/查不到→platform=null 判 mismatch fail-closed；mock 任务 skipped）+ 网关 `POST /media/reconcile/platform`（body `{runNo}`）、`GET /media/account`；真实账本 R8REAL-152628 实测 `ok=false`（本机 dreamina-canvas 不在 PATH，平台值 null）不假通过。提交 `f7d4feb`/`5390508`。**P12 仍缺 real run diff=0**：需充值/授权后跑真链路。
- 2026-12-31 追加（不付费收尾）：**`HUANMU_VLM=real` 真视觉模型实测通过**——本机 env 有 `DEEPSEEK_API_KEY`，直接调 `vision._vlm_real`：同图 `chr_shenqingwu.jpg`→`SAME`、跨人 `shot1.png` vs `chr_shenqingwu.jpg`→`DIFFERENT`；`vlm_review` real 路径：同图→`('SAME_LOW_CONF', True)`、跨人→`('MISMATCH', False)`；mock 回退不变（cos≥0.25 同人低置信，否则 MISMATCH）。前端 :5173 已起，`node scripts/studio-live-check.mjs` 36 断言 ALL PASS。
- 测试基线：**Java 34**（含 AccessGuardTest 5）/ Python 379（含 20 个新规则块参数化）/ 网关 **45**（含 quality 5 + sampleFps 2 + multi_face 3 + platform_reconcile 6；并发不超扣用例**仅 mock**）/ studio-live-check 36 / npm build 绿。
- **仍需用户/外部条件**：任务 #26 付费全链路 + r8 tag（余额 0 等充值；`dreamina-canvas` CLI 本机不在 PATH、余额无法只读复核）；Docker Desktop 容器列表验证 + TLS 容器内 443 实跑（用户禁 kill/重启，等其自行启动）；`HUANMU_AUTH_ENABLED=true` 已实测通过；`HUANMU_VLM=real` 已实测通过。**仍完全没做**：P12 的 real run diff=0（依赖充值/授权）；P13 手机 APP 预留。
- 真片证据：`data/runs/R8REAL-152628/media/{shot1.png,shot1.mp4,shot1.wav,tasks.json}`、`R8AUD-*/media/shot1.wav`。

## 6. 未完成 / 挂起

> 截至 2026-12-31（VLM real 实测后），可自主推进且不卡外部条件的开发项已全部完成（P2/P5/P7/P8/P9/P10/P11 + P12 自动对账 + MEDIA 按钮 + /sample 质检入口 + 接口文档/schema + VLM real 实测）。以下为**仍未完成**的清单。

1. **任务 #26 付费施工（硬挂起，卡用户）**：充值 ≥17 积分后跑 `scripts/e2e-real-smoke.ps1` 全脚本 ALL PASS + 真实锚点脸 `real_shenqingwu.jpg` + identity 观察 + 打 tag **r8**（未打）。即梦 userId 3016662912079131、非 VIP、**余额 0**（40 积分窗口 12-10 已过期）。价表实测：图 3/张（Lite 2K）、视频 per_sec 2（pro_fast 5s 720p=10；mini 非 VIP 撞 5006 回退 pro_fast）、音 1/句；TTS 全链路 >90s，轮询窗 ≥300s；wait 回执缺 creditsAmount 需 `resource get` 只读补查。余量贪心脚本 `scripts/real-spend-rest.ps1`（AUDIO 真通道）。
   - 本机 `dreamina-canvas` CLI 不在 PATH（只找到 `%APPDATA%\dreamina-canvas` 配置目录），余额也无法只读复核；需用户充值并明确批准后再跑，且确认 CLI 可用方式。
2. **Docker Desktop 容器验证（卡用户）**：`docker` pipe 不通、Desktop 未起；用户禁 kill/重启 Desktop，等用户自行启动后验证 `docker ps`/compose 三容器列表。
3. **P2 公网部署容器内实跑（卡 Docker）**：`deploy/nginx-tls.conf` + `deploy/compose-tls.override.yml` 已落并静态校验，但**未在容器里实跑 443、401/403、跨用户 403**；本机也无 nginx 可 `nginx -t`。本机 auth-on 实测（401/403/管理员门）已通过。
4. **P12 真实计费 `real run reconcile diff=0`（卡充值/授权）**：`platform_reconcile.py` + `POST /media/reconcile/platform` + `GET /media/account` 已落（fake 测试 6 条绿）；真实账本 `R8REAL-152628` 在 CLI 缺失时按 fail-closed 返回 `ok=false`（预期）。需即梦 VIP/官方 key 后跑真链路凑齐 `diff=0`。
5. **P13 手机 APP（预留）**：用户 2026-12-31 明确“先预留，其他任务完成后再做”；目前非付费、非卡 Docker 的项已清零，可随时启动（需先出方案确认）。
6. **原型若再改动需与 studio-web 同步设计系统**（持续项；T5 发布流程，原型源 `prototype/幻暮工作台原型.html`）。

已解决、不再挂起：MEDIA 发起按钮（`2486594`）、P2 可选认证/行级访问/403/管理员门/公网部署配置（`e08504b`/`7f0082d`/`a099673`）、P5/P7/P8/P9/P10/P11、P12 自动对账（`f7d4feb`）、`/sample` 质检与多人帧入口（`6c67756`）、接口文档 4.3 与 `app_user` 入 schema（`95143bc`）、`HUANMU_VLM=real` 真视觉模型实测（2026-12-31 追加）。

> 备注：`data/manju.db` 共 147 个项目，其中 id 1141/1142/1143/1145 为 4 个「R5 并发不超扣」（无 1144；另有若干历史「R5 演示 · 青霄宗」「R5 并发不超扣」「MCP 冒烟生产」等测试项目），均非本会话创建；未改动，是否清理待用户决定。

## 7. 纪律（违反=事故）

- clash 内核归用户自管：不代起/代杀/占用 verge-mihomo 或 7897；推送只在脚本探测通过后走代理。
- Docker Desktop 禁 kill/重启；WSL 磁盘 junction 不拆。
- 并发不超扣用例只能在 mock 跑（real 会真扣积分，曾泄漏 25）；`test_concurrent_reserve` 已有模式保险丝，别删。
- creditsAmount 是预扣快照 ≠ 净花费；报真扣以 jimengCredits / resource get 为准。
- 任何付费动作先用户明确批准 + 查余额；日常默认 mock。
- 美学高标准：用户排斥廉价感；前端改动必须对齐原型 token，不得回退硬编码色板。

## 8. 坑位速查

- MEDIA 页选 run **不能取最新**：崩溃演练 run 有账本无 EDIT/无对账；挑 EDIT SUCCEEDED 的，recon 另挑差 0 的（`useMediaRun` 已实现）。
- 估价按**提交秒数**（jimeng-video 5s 下限），不是请求 4s。
- real 开关是 IMAGE/VIDEO/**AUDIO** 三个 env，漏一个该通道留 mock。
- 没外网的以太网口抢默认路由 → 即梦直连超时（绑 WLAN curl 200 定位）；改 InterfaceMetric 需管理员，曾被拒。
- 内置浏览器：/projects 页 AX 巨大（686 runs）会截断 → 截断 AX 下 getByRole 语义查询报错；改坐标点击或 DOM `evaluate`（**字符串源**，非函数）；screenshot 要路径须 `emit:false` 后 write；临时 tab 验完关。
- GitHub 直连 reset；推送只走 git-push.ps1（clash 代理）。
- R8REAL-152628 账本是**修复前快照**：视频 est=actual=8，即梦真扣 10；对外口径须注明（前端卡片已注）。
- **本机无 pwsh**：只有 Windows PowerShell 5.1；`scripts/*.ps1` 是 PowerShell 7 语法且含中文无 BOM，5.1 下直接 `& script.ps1` 会解析失败/执行策略报错。启动服务用 §0 的直启命令；推送用「带 BOM 临时副本」办法。
- **faster-whisper 1.2.1 与 av 19.1.0 不兼容**（`av.open(..., metadata_errors=)` 报 TypeError）：`quality.py` 用 ffmpeg 先解码成 16k 单声道数组再喂模型，绕开 `decode_audio`。
- **RapidOCR 装的是 `rapidocr_onnxruntime`（uv 解析为 1.4.4）**：`RapidOCR()(str(path))` 返回 (结果列表, 耗时)；模型在 `data/models/hf`（HF_HOME 已在 quality.py 设默认）。
- **平台对账 CLI 缺失必须 fail-closed**：`platform_credits_for` 整段包 try（含 `jimeng.canvas_id()`），否则 FileNotFoundError 会 500；查不到 → `platform=None, mismatch=True, ok=False`。
- **`data/manju.db` 测试项目**：共 147 个项目；id 1141/1142/1143/1145 为 4 个「R5 并发不超扣」（无 1144），另有若干「R5 演示 · 青霄宗」「MCP 冒烟生产」历史测试项目；未清理，待用户决定。
- **后台任务提醒**：`pwsh-652293c81ebc4980` 已 kill；无其他后台 job 在跑。

## 9. 关键文件索引

- 脚本：`scripts/{start-backend,start-frontend,git-push,e2e-real-smoke,real-spend-rest}.ps1`、`scripts/studio-live-check.mjs`
- 前端：`studio-web/src/{index.css,App.tsx,main.tsx,ui.tsx,api.js}`、`src/pages/{flow,media,gov}.tsx`（折叠/分页在 ui.tsx；真实样片在 media.tsx `RealSamples`）
- 网关：`media-gateway/media_gateway/{common,workers,jimeng,app}.py`（`/media/file` 路径锁死 run media 目录）
- 控制面：`control-plane/src/main/java/com/huanmu/control/{engine/WorkflowEngine,dag/DagTemplates,media/MediaService}.java`
- 数据：`data/manju.db`（138 判据/9 价行）；`data/runs/R8REAL-152628/media/tasks.json`（真账本）
- 文档：`docs/development.md` §6 坑位实录；`prototype/幻暮工作台原型.html`（token/Mark 源）

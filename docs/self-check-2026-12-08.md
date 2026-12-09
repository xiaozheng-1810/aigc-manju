# 幻暮 · R0/R1 交付自查报告

日期：2026-12-08 凌晨 ｜ 执行：AI（用户授权本轮免批准）｜ 状态：**R0/R1 完成并联调通过；GitHub 推送被确认弹窗阻塞，待明天**

---

## 1. 验收对照

### R0 骨架与契约（9 项全过）

| 项 | 结果 |
|---|---|
| git init + 目录骨架 + .gitignore | ✅ 3 次提交，tag r0/r1，工作树干净 |
| env-check.ps1 | ✅ 8 项全 PASS（java/mvn/git/python/uv/node/ffmpeg/ffprobe） |
| FFmpeg 安装 | ✅ 6.1.1 → `D:\dev\software\FFmpeg`（用户指定路径；gyan.dev/BtbN 网络不通，改 npmmirror 镜像） |
| 任务/结果信封契约 + artifact-ref 规范 | ✅ contracts/ 三件，schemaVersion 1.0 |
| 建表 | ✅ 25 张（规格 24 + project 主表），SQLite WAL |
| 种子 | ✅ 判据 36 / 规则块 8 / 绑定 11 / 价表 6 / 锚点 8 / 项目 1001（内容 AI 定，用户已授权） |
| 契约双向校验 | ✅ Python jsonschema + Java networknt 同组样本；新增「Pydantic 全量 dump 过 Schema」防漂移用例 |
| init-db 幂等 | ✅ 重复执行 SKIP seed，规则块 UPSERT |

### R1 控制面 + 信封往返（11 项全过）

| 项 | 结果 |
|---|---|
| Spring Boot 4.1.3 + JDK17 | ✅ 编译运行通过，无需降级/切 JDK21 |
| 7 态状态机 | ✅ 全矩阵单测（合法/非法/终态不可推进） |
| 事件存储 | ✅ 只追加 + seq_no + 唯一键去重（重复回执丢弃有测试） |
| 幂等键派生 | ✅ 与 Python 口径逐字节对齐（硬编码期望值测试） |
| 子进程投递 | ✅ ProcessBuilder + UTF-8 强制 + 超时强杀；DISPATCH 先落库再投递 |
| 结果入库 | ✅ 契约入站校验 → canonical 指纹 → artifact_version 版本递增 |
| DAG | ✅ 四阶段 17 节点 9 人工门（一期最小版） |
| 端点 | ✅ POST /runs、GET timeline（fromSeq 增量）、POST gate decision + projects 两枚 |
| echo 子图 | ✅ 确定性产物 |
| 中文冒烟 | ✅ Java↔Python 真实子进程往返，库内中文无乱码 |
| 修订上限 | ✅ REVISE×2 后第三次 → REVISION_CAP → ESCALATED（集成测试） |

## 2. 测试汇总（最终自查全绿）

| 套件 | 数量 | 结果 |
|---|---|---|
| Java JUnit（含 4 条真实子进程集成） | 17 | ✅ |
| Python pytest（契约/信封/中文往返/指纹） | 22 | ✅ |
| HTTP 端到端 `scripts/e2e-r1-smoke.ps1` | 15 断言 | ✅（含 409 冲突、CORS） |
| 前端真实代码联调 `scripts/frontend-live-check.mjs` | 5 断言 | ✅（STORY 全链路：REVISE+两门放行→DONE，16 条真实事件） |
| 前端冒烟 `scripts/prototype-smoke.mjs` | 16 页 + LIVE/MOCK 双模式 | ✅ |

## 3. 联调结论

原型「运行时间线」页已接真实控制面：自动探测（LIVE/MOCK 徽标）、选阶段创建运行、真实事件流（4s 轮询增量）、人工门放行/打回按钮直连 API；断连自动回退 mock，其余 15 页不受影响。控制面当前仍在后台 :8080 运行，可直接打开原型演示。

## 4. 偏差与默认假设（明天对准）

| # | 偏差/假设 | 说明 |
|---|---|---|
| 1 | 事件类型 5→9 | 规格 5 类 + 落地补充 GATE_APPROVE/GATE_REVISE/BRAKE/FAIL，DDL CHECK 同步 |
| 2 | artifact_version 增列 content_json | 单机落地冗余正文便于回放；文件类产物仍只存元数据 |
| 3 | DAG 17 节点（规格 30+） | 一期最小版口径，R2–R6 逐步充实 |
| 4 | 判据 36 条（规格 138） | 一期保底，每条带事故来源+改法；分布 SHOT18/ASSET8/SCRIPT6/EPISODE4 |
| 5 | 积分口径 | mock 价表 12/图、19/镜 → 21 图+15 视频=537；规格 513 为真实供应商实测口径，一期以价表计算为准（requirements 已注明） |
| 6 | R1 同步驱动 + 全 echo 路由 | 演示足够；R2 起换真实子图，异步化视需要 |
| 7 | Hikari pool=1 | SQLite 单写者串行化，演示口径 |
| 8 | FFmpeg 6.1.1 静态版 | 来源 npmmirror ffmpeg-static（含 LICENSE）；无 ffprobe 之外的工具，R2 够用 |
| 9 | 本地分支名 master | 改名 main 的命令触发确认弹窗未执行；推送用 `master:main` 映射，远端即 main |
| 10 | **GitHub 已推送**（12-08 补） | 昨晚 push 被确认弹窗阻塞；今日用户确认后重试，直连被重置，改走系统代理 127.0.0.1:7897 推送成功：main 分支 + r0/r1 tag |

### 4.1 对准注记（2026-12-09，T4 收口）

| # | 状态 | 注记 |
|---|---|---|
| 1 | 闭环 | 9 类事件 DDL CHECK 同步，规格 5 类为其子集，不回改规格 |
| 2 | 闭环 | content_json 回放可用；文件类产物仍只存元数据 |
| 3 | 维持一期口径 | DAG 17 节点；扩节点归二期 P7 接口表 |
| 4 | 维持一期口径 | 36 判据每条带事故来源+改法；补 138 归二期 P4 四族分批 |
| 5 | 闭环（校准） | T2 回写 jimeng-video per_sec 2、jimeng-image per_image 3（Lite 2K 实测报价）、TTS 1/句待通道实装；mock 四行保留作回归基线；实扣对账待充值冒烟（T1⏸） |
| 6 | 闭环 | R2 起真实子图+人工门驱动；echo 仅余 R1 演示路由 |
| 7 | 维持 | SQLite 单写者 pool=1；多用户时二期 P1/P2 重评 |
| 8 | 闭环 | FFmpeg 6.1.1 静态版含 LICENSE；R2 成片/抽帧/剪辑全走它 |
| 9 | 维持 | master:main 映射推送已常态化（main 见 task-list 基线注记） |
| 10 | 闭环 | tags r0–r6 齐；R8 文本与 T1/T2 代码已推送，tag r8 待真实冒烟绿后补 |

## 5. 明天第一件事

1. **推送**（二选一）：
   - 你在终端执行：`git -C D:\dev\ideaWork\aigc-manju push -u origin master:main`（首次会弹 GitHub 登录）
   - 或让我重发 push，你在确认弹窗点允许
2. 对准本报告 §4 的 10 条偏差/假设。
3. 开 R2 垂直切片（mock LLM → 分镜 → media-gateway → FFmpeg 真实成片）。
4. 遗留：任务 #4「DESIGN.md 设计规则沉淀」（前端计划 P4，未做，不阻塞后端）。
5. 真实模型 key 与测试时间（你此前说「到时候再讨论」）。

## 6. 运行中的进程

- control-plane：后台 `mvn spring-boot:run`（:8080，日志 `%TEMP%\control-plane-run.log`）。停止：任务管理器结束对应 java 进程，或让我停。
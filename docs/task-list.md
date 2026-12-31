# 幻暮任务清单（一期欠账 / 二期工程）

> **本地后续更新**　基于 b94649d 的实现与验证以[执行清单](remaining-work.md)为准。下文为历史记录。付费脚本已改为默认只读预检。Docker TLS 及真实付费仍待验证，未发布 r8。


基线：tags r0–r6；R8 文本=6f1b596、T1/T2=b344d85、T3/T4=2026-12-09 commit；一期验收矩阵全绿（Java 24 / Python 359 / 网关 29 / e2e r1–r6 / 前端实连 5 / 原型 16 页 / studio-web 17 路由 31 断言 / 环境自检 8 项）。
口径：一期欠账 = 一期承诺内或可选加分但尚未收口；二期 = `requirements.md` §6 明确一期不做。
每项含：改动点 / 验收 / 依赖。优先级 P0 > P1 > P2。

## 一、一期欠账

### T1 R8 媒体三通道适配器（即梦 CLI → media-gateway provider）【P0】
- 改动：`providers.py` RealProviderStub → JimengCliProvider；IMAGE=Seedream（会员 5.5/非会员按准入）、VIDEO=Seedance 兜底链、AUDIO=TTS（voice ls 选音色）；submit→submitId 落账本、operation wait→query、resource download→本地产物；信封/账本/幂等/预占零改动
- 内置实测规则：① 时长向上取整且下限随模型（2.0 mini 4s / 1.0 Fast 5s，整数步进；求解器 0.5 步进转换层）② 20115 版权校验失败→泛化提示词重试一次 ③ 报价 5006 VIP 门→非会员换档 seedance_pro_fast 720p ④ 计价 20 积分/10s 按时长口径 ⑤ 即梦水印右下，一致性抽帧避开该区域
- 验收：e2e-real-smoke 1 镜绿（真图过 YuNet/SFace）；mock 全矩阵不变
- 依赖：即梦授权 ✅、实测规则 ✅、剩余免费出图 2 次 / 积分 20（当晚过期需充值或等免费额度）

### T2 价表与求解器校准回写【P0，与 T1 并行】
- 改动：`data/seed.sql` 价表 seedance 19/镜→20/10s 按时长；gpt-image 12/图行→seedream 实测价；estimate/reconcile/e2e-r2/r5/r6 断言口径同步
- 验收：校准后全矩阵绿；账本实扣与即梦积分账本可对账
- 依赖：T1 实测单价

### T3 真实文本全链路跑通【P1】
- 改动：`HUANMU_LLM=real` 跑 BOARD 全流程一次（真生成过 36 判据 fail-closed、修订环实测）；`HUANMU_EVAL_JUDGE=deepseek` 跑 manju-core 与 mock 基线 diff
- 验收：real run SUCCEEDED；eval report 无 BLOCK 或退步清单逐条解释
- 依赖：DEEPSEEK_API_KEY ✅（已冒烟）

### T4 DESIGN.md 沉淀 + 交付自查（tracker #4）【P1】
- 改动：设计规则带用户原话与日期沉淀 DESIGN.md；`docs/self-check-2026-12-08.md` §4 十条偏差假设逐条对准
- 验收：DESIGN.md 入库；自查报告闭环注记
- 依赖：无

### T5 在线原型同步发布【P2】
- 改动：在线版现为 R3 桥版快照；按 html skill vm 发布流程重发，与本地逐字一致
- 验收：在线 16 页冒烟绿
- 依赖：本地原型稳定

### T6 R7 前端工程化（可选加分）【P2】✅
- 改动：React 19 + Vite + Tailwind 4 + React Query，17 路由全接真实 API（`studio-web/`；配套控制面 8 个只读 GET + 网关 /media/file）
- 验收：build 过 ✅ + live 冒烟 31 断言绿 ✅ + 原型交互不回退 ✅（16 页冒烟 ALL OK）
- 依赖：T1（媒体真链路可供前端展示）——mock 口径已验收，真链路展示待付费冒烟

## 二、二期工程（requirements.md §6 口径）

| # | 任务 | 改动点 | 验收 |
|---|---|---|---|
| P1 | Docker Compose 单机部署 ✅ | nginx 静态+反代、control-plane/media-gateway 三容器、agent 子进程池、DB 本地卷+产物 bind | compose up 后冒烟 5 断言 ALL PASS ✅ |
| P2 | 公网部署 + 多用户权限 ◐（本机认证/越权/管理员门实测通过；容器 443 实跑待 Docker） | 认证/项目隔离：**可选 API Key 认证（AuthFilter，默认关闭；HUANMU_AUTH_ENABLED=true 开启）** + `app_user` 表 + `project.owner_id` 归属隔离；**行级访问控制**：`AccessGuard`（项目/运行/分镜/镜头/锚点/管理员）+ `RowAccessInterceptor` 覆盖 `/api/**` 资源编号路径；**公网部署配置**：`deploy/nginx-tls.conf`（80→443、TLS1.2/1.3、HSTS 安全头、/api 限流 10r/s 突发 20、透传 X-API-Key）+ `deploy/compose-tls.override.yml`（后端只绑 127.0.0.1）+ `deploy/README.md` | auth-on 本机实测：无 key/错 key=401、越权=403、非 ADMIN 建用户/评测=403、admin 正常 ✅；AccessGuardTest 5 + AuthFilterTest 4 绿；nginx/compose 静态校验通过；**容器内 443 实跑待 Docker Desktop** |
| P3 | MCP server 实装 ✅ | run/gate/estimate/eval 能力暴露为 MCP tools | 外部 Agent 经 MCP 完成一次生产 ✅ mcp-smoke |
| P4 | 判据 36→138 | SHOT/ASSET/SCRIPT/EPISODE 四族补全 | 每条带事故来源+改法，参数化测试绿 |
| P5 | 规则块 8→28 + 绑定扩 ✅ | 新增 20 块（分镜 10/剧本 6/资产 4）+ 绑定 31 条（seed.sql + init-db 旧库迁移） | 装配不超预算/置首尾断言绿，379 测试 + live-check 36 绿 ✅ |
| P6 | 评测 1 套→20 套 + HOLDOUT 门 ✅ | DEV/HOLDOUT _split 治理、judge 生产校准 | 20 套 108 条全绿 + 回归门 BLOCK 演练绿 ✅ |
| P7 | API 19→124 ✅ | GovernanceController 补治理/只读 REST（运行步骤/事件/产物/预算/门/任务/清算历史、项目统计、分镜镜头判据、资产参考图/道具账本、价格/预算/媒体、评测/规则块装配/绑定、审计/用户）；控制面映射 **131** 个（+网关 9） | 60 个新端点对活服务冒烟全 code=0；契约测试绿 ✅ |
| P8 | faster-whisper 语音校对 ✅ | `media_gateway/quality.py`：ffmpeg 解码 + whisper 转写，`POST /media/quality` + `POST /api/shots/{shotId}/quality-check`（只读） | 音频缺失=UNVERIFIED 不假通过，5 网关测试绿 ✅ |
| P9 | RapidOCR 画面文字检查 ✅ | `quality.py`：RapidOCR 检出可疑文字（允许字幕/角标白名单），随质量门端点返回 | 字幕放行/可疑文字拦截测试绿 ✅ |
| P10 | VLM 多人帧逐脸关联 ✅ | `vision.check_multi_face`（帧内全脸→各锚点最佳余弦 + extraFaces）+ `/media/identity` multiFace；低分复核 `vlm_review`：`HUANMU_VLM=real`+key 走真视觉模型（2026-12-31 真调用实测通过：同图 SAME_LOW_CONF / 跨人 MISMATCH），否则 mock 确定性；`identity-check` 可传 multiFace | 合成双人帧各锚点匹配到自己的脸且 bestFaceIndex 不同、换脸 FAIL、无脸 UNVERIFIED；网关 39 测试绿 ✅ |
| P11 | 资产结构化 spec / propAnchor 过滤 / sampleFps 抽帧 ✅ | `spec` 对象落 spec_text 且读回结构化；`/props?propAnchor=` 过滤；`/media/identity` sampleFps 抽帧逐帧度量 | Java 25 / 网关 39 / agent 379 全绿 ✅ |
| P12 | 真实计费生产化 ◐ | **自动对账已落**：`platform_reconcile.py` 本地账本↔即梦平台账本逐资源（`resource get` 只读）比对，CLI 缺失/查不到→platform=null 判 mismatch（fail-closed，不假通过），mock 任务 skipped；网关 `POST /media/reconcile/platform` + `GET /media/account`。**仍缺**：即梦 VIP/官方 key 才能真跑 `real run reconcile diff=0` | fake 测试 6 条 + 真实账本 R8REAL-152628 实测 ok=false（CLI 不在 PATH 时按预期不通过）；**real run diff=0 待充值/授权后复跑** |
| P13 | 手机 APP | 预留，其他任务完成后再做（2026-12-31 用户确认） | — |

## 三、建议顺序

T1+T2（媒体真链路闭环）→ T3（文本真链路闭环）→ T4（自查收口）→ T5 → T6 可选 → 二期按 P1/P3/P4/P6 优先（部署与治理先行，规模量后置）。

## 四、可执行清单（命令级，按依赖序）

### T1+T2 即梦适配器与价表（今晚积分窗口优先）
1. ✅ `media_gateway/jimeng.py` 适配器（五规则）+ `providers.provider_for` jimeng 分支
2. ✅ `common.price_row/clip_price` + `app.py` estimate/submit 按时长 + Java `priceRow/slotPrice/providerName` 环境选价
3. ✅ `seed.sql` + `init-db.py` 迁移 jimeng 两行；`scripts/set-price.py` 校准回写
4. ✅ `tests/test_jimeng_adapter.py` 6 条 fake-CLI 单测；网关 24 / Java 17 绿
5. ⏸ `pwsh -File scripts/e2e-real-smoke.ps1`：三通道真渲染均已实测 SUCCEEDED 落盘（IMAGE/VIDEO=R8REAL-152628 扣 3+10；AUDIO=R8AUD-154257/154521 各扣 1，est=actual=jimeng=1），但**全脚本 ALL PASS 与真实锚点脸仍欠一次充值复跑**（本轮 40 积分窗口已用尽：13 冒烟 + 25 单测误泄 + 2 AUDIO 收尾）
6. ✅ 余量收口：AUDIO TTS 通道（voice ls 选音色→node create audio→转 16k wav，价表 jimeng-audio 1/句）、element 主体参考（HUANMU_JIMENG_ELEMENTS 映射→i2i/m2v + --ref + 正文占位）、fake-CLI 单测 10 条；e2e-r2/r5/r6 per_sec 口径复跑绿
7. ⏳ commit + push：校准修复 + 收尾脚本 + 文档已提交推送；**tag r8 待全冒烟绿后补**（未打）
8. ✅ T6 配套：控制面只读 8 GET（runs/anchors/suites/blocks/tokens/templates/storyboards/judge-rules）+ 网关 /media/file；Java 契约 7 条；studio-web 17 路由 live 31 断言
9. ✅ est/actual 口径修复：`clip_price` jimeng-video 5s 下限、workers actualCredit 取 jimengCredits、`_credits` resource get 补查；并发用例加 real 模式保险丝；网关 29 单测 + studio 31 断言绿

### T3 真实文本全链路
1. ✅ `HUANMU_LLM=real` 控制面重启载 env；e2e-r2/r3 真实全绿（真剧本→FULL 编译→修订环→成片）；越界台词坑双层修（prompt 硬约束 + `_fit_line` 转换层截断留痕），单测 5 条
2. ✅ `HUANMU_EVAL_JUDGE=deepseek` 跑 manju-core：verdict=PASS、14 条逐条 SAME（judge 0.93/0.25 区分度复现）
3. ✅ 注记 development.md §3.11 + commit（2026-12-09）

### T4 DESIGN.md + 自查
1. ✅ `DESIGN.md` 10 条规则（D1–D10，带原话/会话确认+日期+落点）
2. ✅ `docs/self-check-2026-12-08.md` §4.1 十条对准注记（闭环 6 / 维持一期口径 4）
3. ✅ commit（2026-12-09）

### T5 在线原型同步
1. ✅ vm 复发布 app_17khp91c60a（release finished）；`+export` 源码 sha256 与本地逐字一致（d63a5c61…）
2. ✅ 16 页冒烟 ALL OK（本地）+ 在线源码哈希一致 ⇒ 在线等价绿；README 在线链接注记已更新

### T6 R7 前端工程化（可选）✅
1. ✅ `studio-web/`：Vite + react-ts + Tailwind 4 + React Query；17 路由（16 页 + assets/:id）接真实 API
2. ✅ build 过 + `node scripts/studio-live-check.mjs` 31 断言 ALL PASS；原型 16 页冒烟不回退

### 二期首四件（P1/P3/P4/P6）
1. ✅ P1：Docker Compose 三容器本机验收 ALL PASS（`deploy/compose-acceptance.override.yml` 18080/18001/18081；DB 容器本地卷；ffmpeg 静态二进制+wqy 字体；seed 守卫改基线判据存在性防新库误跳）
2. ✅ P3：`mcp-server/server.py` stdio 6 tool（run_create/run_gate/run_view/estimate/eval_run/produce）；`scripts/mcp-smoke.py` 外部客户端一次生产 SUCCEEDED+成片+estimate 62+eval PASS
3. ✅ P4：判据 36→138 五批补全（B1 SHOT18→30 / B2a 30→50 / B2b 50→70 / B3 ASSET8→32 / B4 SCRIPT6→23 / B5 EPISODE4→13），138 条分布验收测试绿；355 单测 / mock+真 r2r3 / eval 全绿
4. ✅ P6：评测 1 套→20 套 108 条（seed-eval-p6.sql 19 新套 94 条，init-db 幂等灌库+旧例 UPDATE 迁移）；每套含 HOLDOUT；358 单测全绿 + e2e-r6 回归门 BLOCK 演练 ALL PASS

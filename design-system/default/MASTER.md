# Design System Master File · 漫剧生产线（人工修正版）

> 本文件已由用户逐项确认的视觉决策覆盖库默认值（2026-12-07）。
> 库原推荐中「纯黑背景 + Motion-Driven」为默认值，已废弃；App Shell + 高密度方向保留。
> 实现基准：`prototype/分镜工作台终稿.html`（三栏 + Agent 聊天，亮暗双主题）。

---

**Project:** 漫剧生产线 · 分镜工作台
**Confirmed:** 2026-12-07（用户逐项反问确认）
**Design Dials:** Motion 3/10（克制）| Density 8/10（紧凑默认，可切换舒适）

## 已确认的视觉决策

| 决策点 | 结论 |
|--------|------|
| 交互范式 | ArcReel 式三栏：左资产库树 / 中画布 / 右 Agent 聊天气泡 |
| 主题 | 亮色默认，右上角亮暗切换 |
| 质感 | 利落 SaaS（Linear/Notion 系）：白底、细边框、小圆角、几乎无阴影 |
| 强调色 | 石墨黑主按钮；彩色只留给状态（绿成功 / 红打回 / 琥珀等待） |
| 字体 | 全黑体（Noto Sans SC）+ 等宽数字（时长/积分/ID/镜号） |
| 密度 | 可切换，默认紧凑（行高 ~32px，12.5px） |
| 左栏 | 资产库树：剧本 / 角色 / 场景 / 道具 / 分集 |
| 题材元素 | 零修仙视觉符号，通用中台；题材只进内容文案 |
| 对标 | ArcReel（开源同构）、LTX Studio（分镜交互）、NarratoAI（审查页） |

## Color Palette

### Light（默认）

| Role | Hex | CSS Variable |
|------|-----|--------------|
| Background | `#F7F7F7` | `--bg` |
| Panel | `#FFFFFF` | `--panel` |
| Panel Alt | `#FAFAFA` | `--panel2` |
| Border | `#E5E5E5` | `--border` |
| Border Soft | `#EFEFEF` | `--border2` |
| Text | `#171717` | `--text` |
| Text Secondary | `#525252` | `--text2` |
| Muted | `#A3A3A3` | `--muted` |
| Primary（石墨黑） | `#171717` | `--pri` |
| On Primary | `#FFFFFF` | `--pri-text` |
| Success | `#15803D` / bg `#F0FDF4` / bd `#BBF7D0` | `--ok*` |
| Reject | `#B91C1C` / bg `#FEF2F2` / bd `#FECACA` | `--rej*` |
| Waiting | `#B45309` / bg `#FFFBEB` / bd `#FDE68A` | `--wait*` |
| Selected | `#F5F5F5` | `--sel` |

### Dark（切换）

| Role | Hex |
|------|-----|
| Background | `#161616` |
| Panel | `#1E1E1E` |
| Border | `#2E2E2E` |
| Text | `#EDEDED` |
| Primary（反白） | `#EDEDED` on `#161616` |
| Success | `#4ADE80` / bg `#10241A` |
| Reject | `#F87171` / bg `#2A1515` |
| Waiting | `#FBBF24` / bg `#28200E` |

**规则：全局无第二种高饱和强调色。按钮/链接/选中态一律石墨黑（暗色反白），彩色仅出现在状态徽章、状态点、打回边条。**

## Typography

- 正文/标题：Noto Sans SC（400/500/700），镜像 `miaoda.feishu.cn/fonts/css2`
- 数字/ID/镜号/积分：`ui-monospace, "SF Mono", "Cascadia Code", Consolas, monospace` + `tabular-nums`
- 字号：表体 12.5px（舒适 13.5px）、顶栏 12px、页标题 15px/700
- 禁止：衬线标题、全大写标签、单词强调色

## Layout

- 三栏 grid：`256px / minmax(0,1fr) / 320px`，100vh
- 左栏：项目卡 + 资产树（可折叠分组）；中栏：顶栏（run/门状态/预算/密度/主题）→ 阶段条 → 工具栏 → 分镜表（行内展开详情）；右栏：Agent 气泡流 + 快捷指令 + 输入框
- 圆角：按钮/徽章 6px，气泡 8px；阴影仅 toast 一处
- 响应式：<1180px 收右栏，<820px 收左栏

## Motion

- 仅响应动作的动效：气泡入场 200ms ease-out、行展开淡入 180ms、toast 200ms
- 无滚动 reveal、无 parallax、无逐卡 hover 动画
- `prefers-reduced-motion` 全量关闭

## Anti-Patterns

- ❌ 第二种强调色 / 渐变装饰 / 紫渐变
- ❌ 玻璃拟态（数据密集界面对比度差）
- ❌ 题材视觉符号（印章/纸纹/水墨）进 UI
- ❌ emoji 当图标；布局位移 hover；不可见 focus
- ❌ 亮色文本对比度 < 4.5:1

## Pre-Delivery Checklist

- [ ] 亮暗两主题下状态色对比度均 ≥ 4.5:1
- [ ] 等宽数字列对齐
- [ ] 所有可点元素 cursor:pointer + 可见 focus
- [ ] 动效 ≤ 300ms、ease-out、reduced-motion 生效
- [ ] 375 / 768 / 1024 / 1440 无横向滚动
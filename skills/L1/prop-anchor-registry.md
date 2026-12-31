---
block_code: prop-anchor-registry
level: L1
domain: 资产
priority: 20
source: 道具纯文本命名导致接续失效复盘
license: 内部
applies_to: 有道具叙事的资产登记
invalid_when: 无道具场景
---

# 道具锚登记

所有关键道具先登记 @PRP_ 锚点，再用三态账本追踪去向。

- 道具锚点用 @PRP_ 前缀，登记类型为 PRP，lock_enabled=0。
- 道具 spec 写明外形、材质、磨损等可辨识特征，不写「待定」。
- 道具锚点在项目内唯一，不重复登记同一道具。
- 分镜与剧本引用道具只用锚点编码，不写纯文本名字。
- 道具首次出现前完成登记，跨集复用同一锚点。

自检问题：这一镜出现的道具，能在锚点表里找到对应的 @PRP_ 吗？

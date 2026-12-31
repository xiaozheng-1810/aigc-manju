---
block_code: scene-anchor-consistency
level: L1
domain: 资产
priority: 18
source: 同场景不同集锚点复用混乱复盘
license: 内部
applies_to: 场景锚点登记与跨集复用
invalid_when: 一次性临时场景
---

# 场景锚一致性

同一场景全片共用一个 @SCN_ 锚点与同一份空间描述，不在各集重复登记。

- 场景锚点用 @SCN_ 前缀，登记类型为 SCN，lock_enabled=0。
- 同一场景跨集复用同一锚点，spec 描述空间布局与光源方向。
- 场景 spec 写明标志性物件与主光来源，不写情绪形容词堆砌。
- 换场才换锚点，同场不中途切换场景锚。
- 新场景先登记锚点再进分镜，不留无锚裸场景。

自检问题：这一场在上文出现过吗？用的是同一个 @SCN_ 锚点吗？

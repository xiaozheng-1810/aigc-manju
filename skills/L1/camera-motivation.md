---
block_code: camera-motivation
level: L1
domain: 分镜
priority: 20
source: 付费短剧 skill 整理 + 无动机运镜废片复盘
license: 内部整理（来源已购课程，允许内部使用）
applies_to: 图生视频分镜规格
invalid_when: 纯静态图流水线
---

# 机位与运镜动机

机位封闭枚举 CAM1~CAM4：CAM1 正面平视、CAM2 斜侧 45°、CAM3 过肩、CAM4 低角度仰视。

运动封闭枚举：STATIC / PAN / TILT / PUSH_IN / PULL_OUT / TRUCK / FOLLOW。**每个非 STATIC 运动必须写明动机**，三选一：

1. 情绪推进（PUSH_IN 逼近角色内心）
2. 信息揭示（PAN/TILT  reveal 关键道具或人物）
3. 空间交代（PULL_OUT/TRUCK 交代环境关系）

- 无动机的运镜一律改 STATIC——宁可不动，不可乱动。
- 一镜内不允许复合运镜（先推后摇），平台不支持，写了也是废片。
- 景别封闭枚举：ELS / LS / FS / MS / MCU / CU / ECU，相邻镜景别跨度不超过两级，避免跳切感。
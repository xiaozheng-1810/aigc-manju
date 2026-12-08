"""确定性时长求解器（R3-2）：分组枚举 + 水位填充 + 余数铺排 + 邻域爬山。
纯函数、可复现；约束：单镜 4~15s、0.5s 步进、合计严格等于目标。
镜数：请求范围（默认 12~20）与可行域 [ceil(t/15), floor(t/4)] 取交集；
交集为空（目标太短）时退化为可行域内选镜数（演示口径，mode=SIMPLIFIED）。
"""
from __future__ import annotations

import math

STEP = 0.5
MIN_DUR, MAX_DUR = 4.0, 15.0


def feasible_range(target: float) -> tuple[int, int]:
    lo = math.ceil(target / MAX_DUR - 1e-9)
    hi = math.floor(target / MIN_DUR + 1e-9)
    return lo, hi


def pick_count(target: float, shot_range: tuple[int, int] = (12, 20)) -> tuple[int, bool]:
    """返回 (镜数, 是否满足请求范围)。"""
    lo, hi = feasible_range(target)
    rlo, rhi = shot_range
    a, b = max(lo, rlo), min(hi, rhi)
    if a <= b:
        # 分组枚举：在交集里选让平均镜长最接近 6.5s（节奏中位）的镜数
        best = min(range(a, b + 1), key=lambda n: (abs(target / n - 6.5), n))
        return best, True
    if lo > hi:
        raise ValueError(f"目标时长不可行: {target}")
    best = min(range(lo, hi + 1), key=lambda n: (abs(target / n - 6.5), n))
    return best, False


def _rhythm_pattern(n: int) -> list[float]:
    """余数铺排权重：长短交替的节奏模板（确定性）。"""
    base = [1.0, 0.6, 1.2, 0.8, 1.4, 0.7]
    return [base[i % len(base)] for i in range(n)]


def _hill_climb(durs: list[float], target: float) -> list[float]:
    """邻域爬山：±0.5 邻域交换，最大化相邻镜长差（长短交替节奏），保持合计不变。"""
    def cost(ds: list[float]) -> float:
        return -sum(abs(ds[i] - ds[i + 1]) for i in range(len(ds) - 1))

    best = durs[:]
    improved = True
    rounds = 0
    while improved and rounds < 60:
        improved = False
        rounds += 1
        for i in range(len(best) - 1):
            for delta in (STEP, -STEP):
                a, b = best[i] + delta, best[i + 1] - delta
                if not (MIN_DUR <= a <= MAX_DUR and MIN_DUR <= b <= MAX_DUR):
                    continue
                cand = best[:]
                cand[i], cand[i + 1] = a, b
                if cost(cand) < cost(best) - 1e-9:
                    best = cand
                    improved = True
    return best


def solve(target: float, shot_range: tuple[int, int] = (12, 20)) -> tuple[list[float], bool]:
    """返回 (每镜时长列表, 是否满足请求镜数范围)。合计严格等于 target。"""
    target = round(target * 2) / 2
    if not (20 <= target <= 97):
        raise ValueError(f"目标时长超出 20~97: {target}")
    n, in_range = pick_count(target, shot_range)

    # 水位填充：基础水位 = 目标/镜数，夹到 [4,15]，0.5 取整
    water = math.floor(target / n / STEP) * STEP
    water = max(MIN_DUR, min(MAX_DUR, water))
    durs = [water] * n

    # 余数铺排：剩余秒数按节奏权重以 0.5 步进发放，不越上限
    remainder = round((target - water * n) / STEP)
    weights = _rhythm_pattern(n)
    order = sorted(range(n), key=lambda i: (-weights[i], i))
    idx = 0
    guard = 0
    while remainder > 0 and guard < 10000:
        i = order[idx % n]
        if durs[i] + STEP <= MAX_DUR:
            durs[i] += STEP
            remainder -= 1
        idx += 1
        guard += 1
        if idx % n == 0 and all(d + STEP > MAX_DUR for d in durs):
            break
    if remainder > 0:
        raise ValueError(f"余数无法铺排: target={target} n={n}")
    # 水位过低导致余数为负（target/n < 4 不会发生，pick_count 保证可行）
    assert abs(sum(durs) - target) < 1e-9

    durs = _hill_climb(durs, target)
    assert abs(sum(durs) - target) < 1e-9
    return [round(d, 1) for d in durs], in_range
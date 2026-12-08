"""R6-8④ 求解器性质测试：200 个确定性种子，合计/边界/步进/镜数口径/可复现。"""

from agent_runtime import solver


def test_properties_over_seeds():
    for seed in range(200):
        target = 20 + (seed * 7 % 155) * 0.5
        durs, in_range = solver.solve(target)
        assert abs(sum(durs) - target) < 1e-9, (seed, target, durs)
        assert all(solver.MIN_DUR <= d <= solver.MAX_DUR for d in durs), (seed, durs)
        assert all(abs(d * 2 - round(d * 2)) < 1e-9 for d in durs), (seed, durs)
        assert (12 <= len(durs) <= 20) == in_range, (seed, len(durs), in_range)


def test_deterministic_same_seed():
    for target in (24, 40, 60, 97):
        assert solver.solve(target) == solver.solve(target)


def test_infeasible_target_raises():
    for bad in (10, 19.5, 97.5, 120):
        try:
            solver.solve(bad)
        except ValueError:
            continue
        raise AssertionError(f"应拒绝不可行目标: {bad}")
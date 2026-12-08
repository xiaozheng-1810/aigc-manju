"""R3-3 性质测试：20~97s 逐 0.5s 扫描，求解零失败。"""
import pytest

from agent_runtime.solver import feasible_range, solve


@pytest.mark.parametrize("target", [round(20 + i * 0.5, 1) for i in range(155)])
def test_solver_scan_zero_failure(target):
    durs, in_range = solve(target)
    assert abs(sum(durs) - target) < 1e-9, f"合计不等于目标: {target}"
    assert all(4 <= d <= 15 for d in durs), f"单镜越界: {target}"
    assert all(round(d * 2) == d * 2 for d in durs), "非 0.5 步进"
    lo, hi = feasible_range(target)
    assert lo <= len(durs) <= hi
    if in_range:
        assert 12 <= len(durs) <= 20
    # 确定性：同输入同输出
    again, _ = solve(target)
    assert again == durs


def test_solver_full_mode_rhythm_varied():
    durs, in_range = solve(60)
    assert in_range and 12 <= len(durs) <= 20
    assert len(set(durs)) >= 3, "镜长均一，节奏呆板"


def test_solver_rejects_out_of_bounds():
    with pytest.raises(ValueError):
        solve(19.5)
    with pytest.raises(ValueError):
        solve(97.5)
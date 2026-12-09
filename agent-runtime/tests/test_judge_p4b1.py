"""P4-B1 参数化测试：SHOT 新增 12 判据逐条 正例/反例（36→48）。"""
import pytest

from agent_runtime import judge


def _shot(**kw):
    base = dict(shotNo=2, shotSize="MS", camera="CAM1", movement="PUSH_IN", motive="情绪推进",
                durationSec=5.0, sceneAnchor="@SCN_山门", chars=["@CHR_沈青梧"],
                action="沈青梧握紧断剑", startState="沈青梧垂手立于石阶", endState="沈青梧右手握紧断剑",
                propHolder={"@PRP_断剑": "@CHR_沈青梧"}, light="主光:晨光自东", genUnit=1,
                transition="情绪转折")
    base.update(kw)
    return base


def _ctx(shots):
    return judge.Ctx({"shots": shots, "targetSec": sum(s["durationSec"] for s in shots)}, {})


CASES = [
    ("SHOT-DURATION-STEP", _shot(), _shot(durationSec=5.3)),
    ("SHOT-CHARS-NONEMPTY", _shot(), _shot(chars=[])),
    ("SHOT-CHARS-DUP", _shot(), _shot(chars=["@CHR_沈青梧", "@CHR_沈青梧"])),
    ("SHOT-SCENE-ANCHOR-FORMAT", _shot(), _shot(sceneAnchor="山门")),
    ("SHOT-TRANSITION-FIRST-NULL", _shot(shotNo=1, transition=None), _shot(shotNo=1, transition="空间切换")),
    ("SHOT-TRANSITION-SPATIAL-IFF", _shot(), _shot(transition="空间切换")),
    ("SHOT-GENUNIT-FORMULA", _shot(), _shot(genUnit=3)),
    ("SHOT-ACTION-LEN", _shot(), _shot(action="沈青梧" + "握剑" * 20)),
    ("SHOT-STATE-LEN", _shot(), _shot(endState="态" * 41)),
    ("SHOT-LIGHT-LEN", _shot(), _shot(light="主光:" + "光" * 20)),
    ("SHOT-SPEAKER-FORMAT", _shot(dialogue={"speaker": "@CHR_沈青梧", "line": "拿回来。"}),
     _shot(dialogue={"speaker": "沈青梧", "line": "拿回来。"})),
    ("SHOT-HOLDER-ENUM", _shot(), _shot(propHolder={"@PRP_断剑": "赵衡手中"})),
]


@pytest.mark.parametrize("code,good,bad", CASES, ids=[c[0] for c in CASES])
def test_p4b1(code, good, bad):
    ev = judge.EVALUATORS[code]
    prev = _shot(shotNo=1, transition=None, genUnit=1)
    ctx = _ctx([prev, good])
    ok, _ = ev(ctx, good)
    assert ok, f"{code} 正例应过"
    ctx_bad = _ctx([prev, bad])
    ok_bad, _ = ev(ctx_bad, bad)
    assert not ok_bad, f"{code} 反例应拦"


def test_warn_codes_not_blocking():
    for code in ("SHOT-ACTION-LEN", "SHOT-STATE-LEN", "SHOT-LIGHT-LEN",
                 "SHOT-SPEAKER-FORMAT", "SHOT-HOLDER-ENUM"):
        item = judge.JudgeItem(rule=code, shotNo=1, passed=False, detail="x", fix="y")
        assert judge.blocking_failed(judge.JudgeReport(total=1, failed=1, items=[item])) == []
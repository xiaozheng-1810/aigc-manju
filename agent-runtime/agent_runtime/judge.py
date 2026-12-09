"""机械判据引擎（R3-4）：分镜阶段评估 SHOT(70) + EPISODE(4) + ASSET 接续类(3)。
fail-closed：范围内无求值器的判据一律 FAIL（缺证据即拦），不放行。
ASSET 人脸/三视图类与 SCRIPT 类在后续阶段（R4/剧本门）评估，不在本阶段范围。
WARN 级失败不阻塞（status 仍 ok），但逐条上报。
"""
from __future__ import annotations

import re
from typing import Any, Callable

from . import db
from .envelope import JudgeItem, JudgeReport
from .shotspec import MOTIVES, TRANSITION_MOTIVES
from .solver import feasible_range

SHOT_SIZES = {"ELS", "LS", "FS", "MS", "MCU", "CU", "ECU"}
CAMERAS = {"CAM1", "CAM2", "CAM3", "CAM4"}
MOVEMENTS = {"STATIC", "PAN", "TILT", "PUSH_IN", "PULL_OUT", "TRUCK", "FOLLOW"}
HOOK_WORDS = ("夺", "击", "摔", "抢", "拦", "觉醒")
TRANSFER_VERBS = ("夺", "交", "归", "落", "接", "握", "还")
GEN_UNIT_MAX = 4

# 本阶段范围：SHOT 全部 + EPISODE 全部 + ASSET 中可机械求值的接续类
STAGE_SCOPES = ["SHOT", "EPISODE"]
ASSET_CONTINUITY = {"ASSET-PROP-LEDGER-CONT", "ASSET-SCN-CONSISTENT", "ASSET-LIGHT-CONT"}


def _anchors_of(shot: dict) -> list[str]:
    out = [shot.get("sceneAnchor", ""), *shot.get("chars", []),
           *shot.get("propHolder", {}).keys(), *shot.get("propHolder", {}).values()]
    return [a for a in out if isinstance(a, str) and a.startswith("@")]


def _subject(shot: dict) -> str:
    chars = shot.get("chars", [])
    return chars[0].replace("@CHR_", "") if chars else ""


def _prop_mentions(shot: dict) -> set[str]:
    text = shot.get("action", "") + shot.get("startState", "") + shot.get("endState", "")
    return set(re.findall(r"@PRP_[\w\u4e00-\u9fff]+", text))


class Ctx:
    def __init__(self, sb: dict, registered: dict[str, str]):
        self.sb = sb
        self.shots = sb.get("shots", [])
        self.registered = registered          # anchor_code -> anchor_type

    def shot(self, no: int) -> dict | None:
        return next((s for s in self.shots if s.get("shotNo") == no), None)


# ---------- 求值器：返回 (passed, detail) ----------

def r_one_action(c: Ctx, s: dict) -> tuple[bool, str]:
    a = s.get("action", "")
    ok = "、" not in a and "+" not in a
    return ok, a


def r_adj_dup(c: Ctx, s: dict) -> tuple[bool, str]:
    prev = c.shot(s["shotNo"] - 1)
    if prev is None:
        return True, "首镜"
    dup = prev.get("action") == s.get("action")
    return not dup, f"与第 {prev['shotNo']} 镜重复「{s.get('action')}」" if dup else "动作不重复"


def r_single_subject(c: Ctx, s: dict) -> tuple[bool, str]:
    subj = _subject(s)
    ok = bool(subj) and s.get("action", "").startswith(subj)
    return ok, f"主体 {subj or '未声明'}"


def r_size_enum(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("shotSize", "")
    return v in SHOT_SIZES, v


def r_cam_enum(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("camera", "")
    return v in CAMERAS, v


def r_movement_enum(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("movement", "")
    return v in MOVEMENTS, v


def r_movement_motive(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("motive", "")
    return v in MOTIVES, v or "缺动机"


def r_duration_range(c: Ctx, s: dict) -> tuple[bool, str]:
    d = s.get("durationSec", 0)
    return 4 <= d <= 15, f"时长 {d}s"


def r_start_end(c: Ctx, s: dict) -> tuple[bool, str]:
    ok = bool(s.get("startState")) and bool(s.get("endState"))
    return ok, "起止态齐备" if ok else "缺起止态"


def r_prop_holder(c: Ctx, s: dict) -> tuple[bool, str]:
    missing = _prop_mentions(s) - set(s.get("propHolder", {}).keys())
    return not missing, ",".join(sorted(missing)) or "道具持有者齐备"


def r_light_named(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("light", "")
    return v.startswith("主光:"), v or "缺光源"


def r_scene_anchor_match(c: Ctx, s: dict) -> tuple[bool, str]:
    anchor = s.get("sceneAnchor", "")
    if c.registered.get(anchor) != "SCN":
        return False, f"场景锚 {anchor} 非 SCN 类型"
    same = [x for x in c.shots if x.get("sceneAnchor") == anchor]
    lights = {x.get("light") for x in same}
    return len(lights) == 1, f"场景 {anchor} 光源 {'一致' if len(lights) == 1 else '跳变'}"


def r_anchor_registered(c: Ctx, s: dict) -> tuple[bool, str]:
    missing = [a for a in _anchors_of(s) if a not in c.registered]
    return not missing, ",".join(missing) or "全部已登记"


def r_gen_unit(c: Ctx, s: dict) -> tuple[bool, str]:
    unit = s.get("genUnit", 0)
    group = [x for x in c.shots if x.get("genUnit") == unit]
    nos = sorted(x["shotNo"] for x in group)
    contiguous = nos == list(range(nos[0], nos[0] + len(nos))) if nos else False
    ok = 1 <= len(group) <= GEN_UNIT_MAX and contiguous
    return ok, f"单元 {unit} 共 {len(group)} 镜"


def r_dialogue_caption(c: Ctx, s: dict) -> tuple[bool, str]:
    d = s.get("dialogue")
    if not d:
        return True, "本镜无台词"
    ok = len(d.get("line", "")) <= 22 and d.get("speaker") in s.get("chars", [])
    return ok, f"台词 {len(d.get('line', ''))} 字 / 说话人在场"


def r_hand_closeup(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = s.get("shotSize") == "ECU" and "手" in s.get("action", "")
    return not bad, "手部 ECU" if bad else "无手部特写风险"


def r_rhythm(c: Ctx, s: dict) -> tuple[bool, str]:
    durs = [x.get("durationSec", 0) for x in c.shots]
    if len(durs) < 3:
        return True, "镜数少，节奏不评"
    equal_adj = sum(1 for i in range(len(durs) - 1) if durs[i] == durs[i + 1])
    ok = len(set(durs)) >= 3 and equal_adj <= (len(durs) - 1) // 2
    return ok, f"{len(set(durs))} 种镜长 / 相邻均等 {equal_adj} 对"


def r_transition(c: Ctx, s: dict) -> tuple[bool, str]:
    if s["shotNo"] == 1:
        return True, "首镜无转场"
    v = s.get("transition")
    return v in TRANSITION_MOTIVES, v or "缺转场动机"


def r_ep_total(c: Ctx, s: dict) -> tuple[bool, str]:
    total = sum(x.get("durationSec", 0) for x in c.shots)
    target = c.sb.get("targetSec", 0)
    return abs(total - target) < 0.05, f"合计 {total}s / 目标 {target}s"


def r_ep_count(c: Ctx, s: dict) -> tuple[bool, str]:
    n = len(c.shots)
    lo, hi = feasible_range(c.sb.get("targetSec", 0))
    if 12 <= n <= 20:
        return True, f"{n} 镜"
    if lo <= n <= hi:
        return True, f"{n} 镜（目标时长可行域 {lo}~{hi}，演示口径）"
    return False, f"{n} 镜超出可行域 {lo}~{hi}"


def r_ep_hook(c: Ctx, s: dict) -> tuple[bool, str]:
    first = c.shot(1)
    if not first:
        return False, "缺首镜"
    text = first.get("action", "") + (first.get("dialogue") or {}).get("line", "")
    ok = any(w in text for w in HOOK_WORDS)
    return ok, f"首镜「{first.get('action')}」"


def r_ep_cliff(c: Ctx, s: dict) -> tuple[bool, str]:
    last = c.shot(len(c.shots))
    if not last:
        return False, "缺尾镜"
    text = last.get("endState", "") + last.get("action", "")
    ok = any(w in text for w in ("目光", "悬念", "未", "待"))
    return ok, f"尾镜「{last.get('endState')}」"


def r_prop_ledger(c: Ctx, s: dict) -> tuple[bool, str]:
    """道具三态接续：持有者变化必须在本镜动作里声明转移。"""
    if s["shotNo"] == 1:
        return True, "首镜建立账本"
    prev = c.shot(s["shotNo"] - 1)
    if prev is None:
        return False, "缺前镜，账本无法接续"
    cur, before = s.get("propHolder", {}), prev.get("propHolder", {})
    breaks = []
    for prop, holder in cur.items():
        old = before.get(prop)
        if old is not None and old != holder:
            name = prop.replace("@PRP_", "")
            action = s.get("action", "")
            declared = name in action and any(v in action for v in TRANSFER_VERBS)
            target_ok = (not holder.startswith("@")) or holder.replace("@CHR_", "") in action
            if not declared or not target_ok:
                breaks.append(f"{prop}: {old}→{holder} 未声明转移")
    for prop in before:
        if prop not in cur:
            breaks.append(f"{prop} 出账未声明")
    return not breaks, "; ".join(breaks) or "账本接续"


def r_scn_consistent(c: Ctx, s: dict) -> tuple[bool, str]:
    return r_scene_anchor_match(c, s)


def r_light_cont(c: Ctx, s: dict) -> tuple[bool, str]:
    prev = c.shot(s["shotNo"] - 1)
    if prev is None or prev.get("sceneAnchor") != s.get("sceneAnchor"):
        return True, "换场允许换光"
    ok = prev.get("light") == s.get("light")
    return ok, "同场景光向延续" if ok else "同场景光向跳变"


# ---------- P4-B1：SHOT 18→30（7 BLOCK 结构类 + 5 WARN 质量类） ----------

def r_duration_step(c: Ctx, s: dict) -> tuple[bool, str]:
    import math
    d = s.get("durationSec", 0)
    if not isinstance(d, (int, float)) or not math.isfinite(d):
        return False, f"时长非法 {d!r}"
    ok = abs(d * 2 - round(d * 2)) < 1e-9
    return ok, f"时长 {d}s {'0.5' if ok else '非 0.5'} 步进"


def r_chars_nonempty(c: Ctx, s: dict) -> tuple[bool, str]:
    return bool(s.get("chars")), f"角色 {len(s.get('chars', []))} 个"


def r_chars_dup(c: Ctx, s: dict) -> tuple[bool, str]:
    chars = s.get("chars", [])
    ok = len(set(chars)) == len(chars)
    return ok, "角色去重" if ok else "角色列表重复"


def r_scene_format(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("sceneAnchor", "")
    return v.startswith("@SCN_"), v or "缺场景锚"


def r_transition_first_null(c: Ctx, s: dict) -> tuple[bool, str]:
    if s["shotNo"] != 1:
        return True, "非首镜"
    return s.get("transition") is None, "首镜转场为空" if s.get("transition") is None else "首镜带转场"


def r_transition_spatial_iff(c: Ctx, s: dict) -> tuple[bool, str]:
    if s["shotNo"] == 1:
        return True, "首镜"
    prev = c.shot(s["shotNo"] - 1)
    if prev is None:
        return False, "缺前镜"
    changed = prev.get("sceneAnchor") != s.get("sceneAnchor")
    ok = (s.get("transition") == "空间切换") == changed
    return ok, f"换场={changed} / 转场={s.get('transition')}"


def r_genunit_formula(c: Ctx, s: dict) -> tuple[bool, str]:
    want = (s["shotNo"] - 1) // GEN_UNIT_MAX + 1
    ok = s.get("genUnit") == want
    return ok, f"单元 {s.get('genUnit')} / 应为 {want}"


def r_action_len(c: Ctx, s: dict) -> tuple[bool, str]:
    n = len(s.get("action", ""))
    return n <= 30, f"动作 {n} 字"


def r_state_len(c: Ctx, s: dict) -> tuple[bool, str]:
    n = max(len(s.get("startState", "")), len(s.get("endState", "")))
    return n <= 40, f"起止态最长 {n} 字"


def r_light_len(c: Ctx, s: dict) -> tuple[bool, str]:
    n = len(s.get("light", ""))
    return n <= 20, f"光源 {n} 字"


def r_speaker_format(c: Ctx, s: dict) -> tuple[bool, str]:
    d = s.get("dialogue")
    if not d:
        return True, "本镜无台词"
    ok = str(d.get("speaker", "")).startswith("@CHR_")
    return ok, f"说话人 {d.get('speaker')}"


def r_holder_enum(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = [v for v in s.get("propHolder", {}).values()
           if not (str(v).startswith("@CHR_") or v == "地面")]
    return not bad, ",".join(bad) or "持有者取值合规"


# ---------- P4-B2a：SHOT 30→50（10 BLOCK 结构类 + 10 WARN 质量类） ----------

def r_no_seq(c: Ctx, s: dict) -> tuple[bool, str]:
    idx = next((i for i, x in enumerate(c.shots) if x.get("shotNo") == s["shotNo"]), -1)
    ok = s["shotNo"] == idx + 1
    return ok, f"镜号 {s['shotNo']} / 序位 {idx + 1}"


def r_total_match(c: Ctx, s: dict) -> tuple[bool, str]:
    total = sum(x.get("durationSec", 0) for x in c.shots)
    declared = c.sb.get("totalSec", total)
    ok = abs(declared - total) < 0.01
    return ok, f"声明 {declared}s / 实加 {total}s"


def r_count_match(c: Ctx, s: dict) -> tuple[bool, str]:
    declared = c.sb.get("shotCount", len(c.shots))
    ok = declared == len(c.shots)
    return ok, f"声明 {declared} 镜 / 实有 {len(c.shots)} 镜"


def r_genunit_contiguous(c: Ctx, s: dict) -> tuple[bool, str]:
    units = sorted({x.get("genUnit", 0) for x in c.shots})
    ok = units == list(range(1, len(units) + 1))
    return ok, f"单元序列 {units}"


def r_board_mode_enum(c: Ctx, s: dict) -> tuple[bool, str]:
    v = c.sb.get("mode", "FULL")
    return v in {"FULL", "SIMPLIFIED"}, v


def r_episode_no_pos(c: Ctx, s: dict) -> tuple[bool, str]:
    v = c.sb.get("episodeNo", 1)
    ok = isinstance(v, int) and v >= 1
    return ok, f"集号 {v}"


def r_dlg_line_nonempty(c: Ctx, s: dict) -> tuple[bool, str]:
    d = s.get("dialogue")
    if not d:
        return True, "本镜无台词"
    ok = bool(str(d.get("line", "")).strip())
    return ok, "台词非空" if ok else "台词为空串"


def r_holder_keys_prp(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = [k for k in s.get("propHolder", {}) if not str(k).startswith("@PRP_")]
    return not bad, ",".join(bad) or "道具键格式合规"


def r_chars_prefix(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = [a for a in s.get("chars", []) if not str(a).startswith("@CHR_")]
    return not bad, ",".join(bad) or "角色锚格式合规"


def r_chars_registered_type(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = [a for a in s.get("chars", []) if c.registered.get(a) != "CHR"]
    return not bad, ",".join(bad) or "角色锚均已登记为 CHR"


def r_state_diff(c: Ctx, s: dict) -> tuple[bool, str]:
    a, b = s.get("startState", ""), s.get("endState", "")
    ok = bool(a) and bool(b) and a != b
    return ok, "起止态有变化" if ok else "起止态相同或缺失"


def _full(c: Ctx) -> bool:
    return c.sb.get("mode", "FULL") == "FULL"


def r_size_variety(c: Ctx, s: dict) -> tuple[bool, str]:
    if not _full(c):
        return True, "演示口径不评景别丰富度"
    n = len({x.get("shotSize") for x in c.shots})
    return n >= 3, f"{n} 种景别"


def r_mov_variety(c: Ctx, s: dict) -> tuple[bool, str]:
    if not _full(c):
        return True, "演示口径不评运镜丰富度"
    n = len({x.get("movement") for x in c.shots})
    return n >= 2, f"{n} 种运镜"


def r_static_ratio(c: Ctx, s: dict) -> tuple[bool, str]:
    if not _full(c) or not c.shots:
        return True, "演示口径不评静止占比"
    r = sum(1 for x in c.shots if x.get("movement") == "STATIC") / len(c.shots)
    return r >= 0.4, f"静止镜占比 {r:.0%}"


def r_dlg_ratio(c: Ctx, s: dict) -> tuple[bool, str]:
    if not _full(c) or not c.shots:
        return True, "演示口径不评台词密度"
    r = sum(1 for x in c.shots if x.get("dialogue")) / len(c.shots)
    return 0.15 <= r <= 0.6, f"台词镜占比 {r:.0%}"


def r_cu_ratio(c: Ctx, s: dict) -> tuple[bool, str]:
    if not c.shots:
        return True, "无镜"
    r = sum(1 for x in c.shots if x.get("shotSize") in {"CU", "ECU"}) / len(c.shots)
    return r <= 0.5, f"特写占比 {r:.0%}"


def r_dlg_punct(c: Ctx, s: dict) -> tuple[bool, str]:
    d = s.get("dialogue")
    if not d:
        return True, "本镜无台词"
    line = str(d.get("line", ""))
    ok = bool(line) and line[-1] in "，。？！；…、"
    return ok, f"台词收尾「{line[-1:] or '空'}」"


def r_no4_same_size(c: Ctx, s: dict) -> tuple[bool, str]:
    sizes = [x.get("shotSize") for x in c.shots]
    run = best = 1
    for i in range(1, len(sizes)):
        run = run + 1 if sizes[i] == sizes[i - 1] else 1
        best = max(best, run)
    return best < 4, f"同景别最长连排 {best}"


def r_duration_mean(c: Ctx, s: dict) -> tuple[bool, str]:
    if not c.shots:
        return True, "无镜"
    m = sum(x.get("durationSec", 0) for x in c.shots) / len(c.shots)
    return 4 <= m <= 10, f"均镜长 {m:.1f}s"


def r_cam_mix(c: Ctx, s: dict) -> tuple[bool, str]:
    n = len({x.get("camera") for x in c.shots})
    return n >= 2, f"{n} 种机位"


# ---------- P4-B2b：SHOT 50→70（10 BLOCK 卫生类 + 10 WARN 调度类） ----------

def r_dlg_speaker_nonempty(c: Ctx, s: dict) -> tuple[bool, str]:
    d = s.get("dialogue")
    if not d:
        return True, "本镜无台词"
    ok = bool(str(d.get("speaker", "")).strip())
    return ok, "说话人非空" if ok else "说话人空串"


def r_holder_val_nonempty(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = [k for k, v in s.get("propHolder", {}).items() if not str(v).strip()]
    return not bad, ",".join(bad) or "持有者值非空"


def r_trans_str_type(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("transition")
    ok = v is None or (isinstance(v, str) and bool(v.strip()))
    return ok, f"转场 {v!r}"


def r_action_no_newline(c: Ctx, s: dict) -> tuple[bool, str]:
    ok = "\n" not in s.get("action", "") and "\r" not in s.get("action", "")
    return ok, "动作单行" if ok else "动作含换行"


def r_state_no_newline(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = any("\n" in s.get(k, "") or "\r" in s.get(k, "") for k in ("startState", "endState"))
    return not bad, "起止态单行" if not bad else "起止态含换行"


def r_anchor_no_ws(c: Ctx, s: dict) -> tuple[bool, str]:
    v = s.get("sceneAnchor", "")
    ok = bool(v) and not any(ch.isspace() for ch in v)
    return ok, f"场景锚 {v!r}"


def r_chars_no_ws(c: Ctx, s: dict) -> tuple[bool, str]:
    bad = [a for a in s.get("chars", []) if any(ch.isspace() for ch in str(a))]
    return not bad, ",".join(bad) or "角色锚无空白"


def r_duration_finite(c: Ctx, s: dict) -> tuple[bool, str]:
    import math
    d = s.get("durationSec")
    ok = isinstance(d, (int, float)) and math.isfinite(d)
    return ok, f"时长 {d!r}"


def r_shotno_int(c: Ctx, s: dict) -> tuple[bool, str]:
    ok = isinstance(s.get("shotNo"), int) and not isinstance(s.get("shotNo"), bool)
    return ok, f"镜号类型 {type(s.get('shotNo')).__name__}"


def r_genunit_int(c: Ctx, s: dict) -> tuple[bool, str]:
    ok = isinstance(s.get("genUnit"), int) and not isinstance(s.get("genUnit"), bool)
    return ok, f"单元类型 {type(s.get('genUnit')).__name__}"


def r_scene_balance(c: Ctx, s: dict) -> tuple[bool, str]:
    anchors = [x.get("sceneAnchor") for x in c.shots]
    if len(set(anchors)) < 2 or not anchors:
        return True, "单场景不评配比"
    top = max(anchors.count(a) for a in set(anchors)) / len(anchors)
    return top <= 0.7, f"最大场占比 {top:.0%}"


def r_open_size(c: Ctx, s: dict) -> tuple[bool, str]:
    if s["shotNo"] != 1 or not _full(c):
        return True, "非首镜/演示口径"
    ok = s.get("shotSize") in {"ELS", "LS", "FS", "MS"}
    return ok, f"开场景别 {s.get('shotSize')}"


def r_close_not_els(c: Ctx, s: dict) -> tuple[bool, str]:
    if s["shotNo"] != len(c.shots):
        return True, "非尾镜"
    ok = s.get("shotSize") != "ELS"
    return ok, f"收尾景别 {s.get('shotSize')}"


def r_pushin_motive(c: Ctx, s: dict) -> tuple[bool, str]:
    if s.get("movement") != "PUSH_IN":
        return True, "非推镜"
    ok = s.get("motive") == "情绪推进"
    return ok, f"推镜动机 {s.get('motive')}"


def r_cu_subject_single(c: Ctx, s: dict) -> tuple[bool, str]:
    if s.get("shotSize") not in {"CU", "ECU"}:
        return True, "非特写"
    n = len(s.get("chars", []))
    return n <= 2, f"特写主体 {n} 人"


def r_no_adj_same_cam(c: Ctx, s: dict) -> tuple[bool, str]:
    if not _full(c):
        return True, "演示口径不评机位交替"
    dup = 0
    for i in range(1, len(c.shots)):
        a, b = c.shots[i - 1], c.shots[i]
        if (a.get("sceneAnchor") == b.get("sceneAnchor")
                and a.get("camera") == b.get("camera")
                and a.get("shotSize") == b.get("shotSize")):
            dup += 1
    return dup == 0, f"同场同机位同景别相邻 {dup} 对"


def r_trans_emo_ratio(c: Ctx, s: dict) -> tuple[bool, str]:
    if not _full(c):
        return True, "演示口径不评转场配比"
    tr = [x.get("transition") for x in c.shots[1:]]
    if not tr:
        return True, "无转场"
    r = sum(1 for v in tr if v == "情绪转折") / len(tr)
    return r >= 0.5, f"情绪转折占比 {r:.0%}"


def r_ms_ratio(c: Ctx, s: dict) -> tuple[bool, str]:
    if not _full(c) or not c.shots:
        return True, "演示口径不评中景占比"
    r = sum(1 for x in c.shots if x.get("shotSize") in {"MS", "FS"}) / len(c.shots)
    return r >= 0.2, f"中全景占比 {r:.0%}"


def r_duration_spread(c: Ctx, s: dict) -> tuple[bool, str]:
    durs = [x.get("durationSec", 0) for x in c.shots]
    if not durs:
        return True, "无镜"
    sp = max(durs) - min(durs)
    return sp <= 6, f"镜长极差 {sp}s"


def r_scene_contiguous(c: Ctx, s: dict) -> tuple[bool, str]:
    seen: list[str] = []
    for x in c.shots:
        a = x.get("sceneAnchor")
        if not seen or seen[-1] != a:
            if a in seen:
                return False, f"场景 {a} 回跳（A-B-A）"
            seen.append(a)
    return True, "场景块连续"


EVALUATORS: dict[str, Callable[[Ctx, dict], tuple[bool, str]]] = {
    "SHOT-ONE-ACTION": r_one_action,
    "SHOT-ADJ-DUP-ACTION": r_adj_dup,
    "SHOT-SINGLE-SUBJECT": r_single_subject,
    "SHOT-SIZE-ENUM": r_size_enum,
    "SHOT-CAM-ENUM": r_cam_enum,
    "SHOT-MOVEMENT-ENUM": r_movement_enum,
    "SHOT-MOVEMENT-MOTIVE": r_movement_motive,
    "SHOT-DURATION-RANGE": r_duration_range,
    "SHOT-START-END-REQUIRED": r_start_end,
    "SHOT-PROP-HOLDER-REQUIRED": r_prop_holder,
    "SHOT-LIGHT-NAMED": r_light_named,
    "SHOT-SCENE-ANCHOR-MATCH": r_scene_anchor_match,
    "SHOT-ANCHOR-REGISTERED": r_anchor_registered,
    "SHOT-GEN-UNIT-LIMIT": r_gen_unit,
    "SHOT-DIALOGUE-IN-CAPTION": r_dialogue_caption,
    "SHOT-HAND-CLOSEUP": r_hand_closeup,
    "SHOT-RHYTHM-VARIATION": r_rhythm,
    "SHOT-TRANSITION-MOTIVE": r_transition,
    "EP-TOTAL-DURATION": r_ep_total,
    "EP-SHOT-COUNT-RANGE": r_ep_count,
    "EP-HOOK-FIRST-SHOT": r_ep_hook,
    "EP-CLIFFHANGER-LAST": r_ep_cliff,
    "ASSET-PROP-LEDGER-CONT": r_prop_ledger,
    "ASSET-SCN-CONSISTENT": r_scn_consistent,
    "ASSET-LIGHT-CONT": r_light_cont,
    "SHOT-DURATION-STEP": r_duration_step,
    "SHOT-CHARS-NONEMPTY": r_chars_nonempty,
    "SHOT-CHARS-DUP": r_chars_dup,
    "SHOT-SCENE-ANCHOR-FORMAT": r_scene_format,
    "SHOT-TRANSITION-FIRST-NULL": r_transition_first_null,
    "SHOT-TRANSITION-SPATIAL-IFF": r_transition_spatial_iff,
    "SHOT-GENUNIT-FORMULA": r_genunit_formula,
    "SHOT-ACTION-LEN": r_action_len,
    "SHOT-STATE-LEN": r_state_len,
    "SHOT-LIGHT-LEN": r_light_len,
    "SHOT-SPEAKER-FORMAT": r_speaker_format,
    "SHOT-HOLDER-ENUM": r_holder_enum,
    "SHOT-NO-SEQ": r_no_seq,
    "SHOT-TOTAL-MATCH": r_total_match,
    "SHOT-COUNT-MATCH": r_count_match,
    "SHOT-GENUNIT-CONTIGUOUS": r_genunit_contiguous,
    "SHOT-BOARD-MODE-ENUM": r_board_mode_enum,
    "SHOT-EPISODE-NO-POS": r_episode_no_pos,
    "SHOT-DLG-LINE-NONEMPTY": r_dlg_line_nonempty,
    "SHOT-HOLDER-KEYS-PRP": r_holder_keys_prp,
    "SHOT-CHARS-PREFIX": r_chars_prefix,
    "SHOT-CHARS-REGISTERED-TYPE": r_chars_registered_type,
    "SHOT-STATE-DIFF": r_state_diff,
    "SHOT-SIZE-VARIETY": r_size_variety,
    "SHOT-MOV-VARIETY": r_mov_variety,
    "SHOT-STATIC-RATIO": r_static_ratio,
    "SHOT-DLG-RATIO": r_dlg_ratio,
    "SHOT-CU-RATIO": r_cu_ratio,
    "SHOT-DLG-PUNCT": r_dlg_punct,
    "SHOT-NO-4-SAME-SIZE": r_no4_same_size,
    "SHOT-DURATION-MEAN": r_duration_mean,
    "SHOT-CAM-MIX": r_cam_mix,
    "SHOT-DLG-SPEAKER-NONEMPTY": r_dlg_speaker_nonempty,
    "SHOT-HOLDER-VAL-NONEMPTY": r_holder_val_nonempty,
    "SHOT-TRANS-STR-TYPE": r_trans_str_type,
    "SHOT-ACTION-NO-NEWLINE": r_action_no_newline,
    "SHOT-STATE-NO-NEWLINE": r_state_no_newline,
    "SHOT-SCENE-ANCHOR-NO-WS": r_anchor_no_ws,
    "SHOT-CHARS-NO-WS": r_chars_no_ws,
    "SHOT-DURATION-FINITE": r_duration_finite,
    "SHOT-SHOTNO-INT": r_shotno_int,
    "SHOT-GENUNIT-INT": r_genunit_int,
    "SHOT-SCENE-BALANCE": r_scene_balance,
    "SHOT-OPEN-SIZE": r_open_size,
    "SHOT-CLOSE-NOT-ELS": r_close_not_els,
    "SHOT-PUSHIN-MOTIVE": r_pushin_motive,
    "SHOT-CU-SUBJECT-SINGLE": r_cu_subject_single,
    "SHOT-NO-ADJ-SAME-CAM": r_no_adj_same_cam,
    "SHOT-TRANS-EMO-RATIO": r_trans_emo_ratio,
    "SHOT-MS-RATIO": r_ms_ratio,
    "SHOT-DURATION-SPREAD": r_duration_spread,
    "SHOT-SCENE-CONTIGUOUS": r_scene_contiguous,
}

EP_RULES = {"EP-TOTAL-DURATION", "EP-SHOT-COUNT-RANGE", "EP-HOOK-FIRST-SHOT", "EP-CLIFFHANGER-LAST"}
# 整稿级求值器只跑一次（其余逐镜）
ONCE_RULES = EP_RULES | {
    "SHOT-TOTAL-MATCH", "SHOT-COUNT-MATCH", "SHOT-GENUNIT-CONTIGUOUS", "SHOT-BOARD-MODE-ENUM",
    "SHOT-EPISODE-NO-POS", "SHOT-SIZE-VARIETY", "SHOT-MOV-VARIETY", "SHOT-STATIC-RATIO",
    "SHOT-DLG-RATIO", "SHOT-CU-RATIO", "SHOT-NO-4-SAME-SIZE", "SHOT-DURATION-MEAN", "SHOT-CAM-MIX",
    "SHOT-SCENE-BALANCE", "SHOT-NO-ADJ-SAME-CAM", "SHOT-TRANS-EMO-RATIO", "SHOT-DURATION-SPREAD",
    "SHOT-SCENE-CONTIGUOUS", "SHOT-MS-RATIO",
}


def judge(sb: dict, project_id: int) -> JudgeReport:
    registered = {a["anchor_code"]: a["anchor_type"] for a in db.anchors(project_id)}
    ctx = Ctx(sb, registered)
    rules = db.judge_rules(STAGE_SCOPES)
    rules += [r for r in db.judge_rules(["ASSET"]) if r["rule_code"] in ASSET_CONTINUITY]
    items: list[JudgeItem] = []
    for rule in rules:
        code = rule["rule_code"]
        ev = EVALUATORS.get(code)
        targets = [None] if code in ONCE_RULES else ctx.shots
        for s in targets:
            if ev is None:
                items.append(JudgeItem(rule=code, shotNo=s["shotNo"] if s else None, passed=False,
                                       detail="缺证据：本阶段无求值器（fail-closed）", fix=rule["fix_hint"] or ""))
                continue
            ok, detail = ev(ctx, s) if s else ev(ctx, {})
            items.append(JudgeItem(rule=code, shotNo=s["shotNo"] if s else None, passed=ok,
                                   detail=detail, fix="" if ok else (rule["fix_hint"] or "")))
    failed = [i for i in items if not i.passed]
    return JudgeReport(total=len(items), failed=len(failed), items=items)


def blocking_failed(report: JudgeReport) -> list[JudgeItem]:
    """BLOCK 级失败才拦（WARN 上报不阻塞）。severity 从规则表带出需另查，这里按编码表判定。"""
    warn_codes = {"SHOT-HAND-CLOSEUP", "SHOT-RHYTHM-VARIATION", "EP-CLIFFHANGER-LAST", "ASSET-LIGHT-CONT",
                  "SHOT-ACTION-LEN", "SHOT-STATE-LEN", "SHOT-LIGHT-LEN", "SHOT-SPEAKER-FORMAT", "SHOT-HOLDER-ENUM",
                  "SHOT-STATE-DIFF", "SHOT-SIZE-VARIETY", "SHOT-MOV-VARIETY", "SHOT-STATIC-RATIO",
                  "SHOT-DLG-RATIO", "SHOT-CU-RATIO", "SHOT-DLG-PUNCT", "SHOT-NO-4-SAME-SIZE",
                  "SHOT-DURATION-MEAN", "SHOT-CAM-MIX",
                  "SHOT-SCENE-BALANCE", "SHOT-OPEN-SIZE", "SHOT-CLOSE-NOT-ELS", "SHOT-PUSHIN-MOTIVE",
                  "SHOT-CU-SUBJECT-SINGLE", "SHOT-NO-ADJ-SAME-CAM", "SHOT-TRANS-EMO-RATIO",
                  "SHOT-MS-RATIO", "SHOT-DURATION-SPREAD", "SHOT-SCENE-CONTIGUOUS"}
    return [i for i in report.items if not i.passed and i.rule not in warn_codes]
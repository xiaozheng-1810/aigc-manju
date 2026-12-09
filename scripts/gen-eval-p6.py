# 生成 data/seed-eval-p6.sql：19 新套 + 用例（DEV/HOLDOUT 混合），幂等 INSERT OR IGNORE
import json, io
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

S = []  # (suite_code, agent_name, taxonomy, cases[(code,pol,split,input,expect)])

def J(fixture, n=None, passed=True):
    inp = {"target": "judge", "fixture": fixture}
    if n: inp["n"] = n
    return inp, {"passed": passed}

def SV(t, exp): return {"target": "solver", "targetSec": t}, exp
def AS(tt, exp, budget=None):
    inp = {"target": "assemble", "taskType": tt}
    if budget: inp["budgetChars"] = budget
    return inp, exp
def TO(line, speaker="@CHR_沈青梧", passed=True):
    return {"target": "tone", "speaker": speaker, "line": line}, {"passed": passed}
def AF(fixture, passed=True): return {"target": "asset", "fixture": fixture}, {"passed": passed}
def SC(fixture, passed=True): return {"target": "script", "fixture": fixture}, {"passed": passed}
def FIT(line, exp): return {"target": "fit", "line": line}, exp

OKS = {"sumEq": True, "bounds": True, "step": True}
ASM_SB = {"includes": ["shot-one-action", "camera-motivation", "duration-rhythm"], "head": "shot-one-action", "budgetOk": True, "trimmedNonEmpty": False}
ASM_SC = {"includes": ["dialogue-caption"], "head": "dialogue-caption", "budgetOk": True}

S.append(("shot-struct", "judge", {"judge": "BLOCK_FAIL"}, [
    ("SS-POS-3", "POS", "DEV", *J("clean", 3)),
    ("SS-POS-5", "POS", "HOLDOUT", *J("clean", 5)),
    ("SS-NEG-NOSEQ", "NEG", "DEV", *J("no-seq", passed=False)),
    ("SS-NEG-TOTAL", "NEG", "DEV", *J("total-mismatch", passed=False)),
    ("SS-NEG-COUNT", "NEG", "DEV", *J("count-mismatch", passed=False)),
    ("SS-NEG-UNITGAP", "NEG", "HOLDOUT", *J("genunit-gap", passed=False)),
]))
S.append(("shot-hygiene", "judge", {"judge": "BLOCK_FAIL"}, [
    ("SH-POS-3", "POS", "DEV", *J("clean", 3)),
    ("SH-NEG-NEWLINE", "NEG", "DEV", *J("action-newline", passed=False)),
    ("SH-NEG-ANCHORWS", "NEG", "DEV", *J("anchor-ws", passed=False)),
    ("SH-NEG-CHARSWS", "NEG", "DEV", *J("chars-ws", passed=False)),
    ("SH-NEG-NAN", "NEG", "HOLDOUT", *J("duration-nan", passed=False)),
    ("SH-NEG-FLOATNO", "NEG", "DEV", *J("shotno-float", passed=False)),
    ("SH-NEG-TRANSEMPTY", "NEG", "HOLDOUT", *J("trans-empty", passed=False)),
]))
S.append(("shot-quality", "judge", {"judge": "WARN_REPORT"}, [
    ("SQ-POS-5", "POS", "DEV", *J("clean", 5)),
    ("SQ-NEG-STATESAME", "NEG", "DEV", *J("state-same", passed=False)),
    ("SQ-NEG-SIZEMONO", "NEG", "DEV", *J("size-mono", passed=False)),
    ("SQ-NEG-CUOVER", "NEG", "HOLDOUT", *J("cu-overload", passed=False)),
    ("SQ-NEG-DLGEMPTY", "NEG", "DEV", *J("dlg-empty-line", passed=False)),
]))
S.append(("shot-continuity", "judge", {"judge": "BLOCK_FAIL"}, [
    ("SC-POS-3", "POS", "DEV", *J("clean", 3)),
    ("SC-NEG-MULTIACT", "NEG", "DEV", *J("multi-action", passed=False)),
    ("SC-NEG-TELEPORT", "NEG", "HOLDOUT", *J("prop-teleport", passed=False)),
    ("SC-NEG-SPEAKEROUT", "NEG", "DEV", *J("speaker-outsider", passed=False)),
]))
S.append(("episode-rhythm", "judge", {"judge": "BLOCK_FAIL"}, [
    ("ER-POS-5", "POS", "DEV", *J("clean", 5)),
    ("ER-NEG-HOOK", "NEG", "DEV", *J("hook-missing", passed=False)),
    ("ER-NEG-CLIFF", "NEG", "HOLDOUT", *J("cliff-missing", passed=False)),
    ("ER-NEG-UNITOVER", "NEG", "DEV", *J("unit-overload", passed=False)),
    ("ER-NEG-MODE", "NEG", "DEV", *J("mode-wild", passed=False)),
    ("ER-NEG-EPZERO", "NEG", "HOLDOUT", *J("episode-zero", passed=False)),
]))
S.append(("solver-bounds", "solver", {"solver": "CONSTRAINT_VIOLATION"}, [
    ("SB-POS-24", "POS", "DEV", *SV(24, {**OKS, "inRange": False})),
    ("SB-POS-60", "POS", "DEV", *SV(60, {**OKS, "inRange": True})),
    ("SB-POS-120", "POS", "HOLDOUT", *SV(97, OKS)),
    ("SB-NEG-10", "NEG", "DEV", *SV(10, {"error": True})),
    ("SB-NEG-3", "NEG", "HOLDOUT", *SV(3, {"error": True})),
]))
S.append(("solver-step", "solver", {"solver": "CONSTRAINT_VIOLATION"}, [
    ("ST-POS-45H", "POS", "DEV", *SV(45.5, OKS)),
    ("ST-POS-61H", "POS", "HOLDOUT", *SV(61.5, OKS)),
    ("ST-POS-97", "POS", "DEV", *SV(97, OKS)),
    ("ST-NEG-10", "NEG", "DEV", *SV(10, {"error": True})),
]))
S.append(("assemble-budget", "assemble", {"assemble": "BUDGET_OVERFLOW"}, [
    ("AB-POS-SB", "POS", "DEV", *AS("storyboard", ASM_SB)),
    ("AB-POS-SC", "POS", "HOLDOUT", *AS("script", ASM_SC)),
    ("AB-POS-ASSET", "POS", "DEV", *AS("asset", {"head": "prop-continuity", "budgetOk": True}, 16000)),
    ("AB-POS-SB-HO", "POS", "HOLDOUT", *AS("storyboard", ASM_SB)),
]))
S.append(("assemble-trim", "assemble", {"assemble": "BUDGET_OVERFLOW"}, [
    ("AT-NEG-600", "NEG", "DEV", *AS("storyboard", {"head": "shot-one-action", "budgetOk": True, "trimmedNonEmpty": True}, 600)),
    ("AT-NEG-300", "NEG", "DEV", *AS("storyboard", {"budgetOk": True, "trimmedNonEmpty": True}, 900)),
    ("AT-NEG-100", "NEG", "HOLDOUT", *AS("storyboard", {"budgetOk": True, "trimmedNonEmpty": True}, 1100)),
]))
S.append(("tone-voice", "tone", {"tone": "VOICE_MISMATCH"}, [
    ("TV-POS-1", "POS", "DEV", *TO("沈青梧冷笑：这一剑，替我父亲还给你。")),
    ("TV-POS-2", "POS", "HOLDOUT", *TO("赵衡嗤笑：杂役也配拿玄铁令？", "@CHR_赵衡")),
    ("TV-NEG-1", "NEG", "DEV", *TO("今天天气不错，适合出门散步。", passed=False)),
    ("TV-NEG-2", "NEG", "HOLDOUT", *TO("你好，请问地铁站怎么走？", passed=False)),
]))
S.append(("asset-reg", "judge", {"judge": "BLOCK_FAIL"}, [
    ("AR-POS", "POS", "DEV", *AF("clean")),
    ("AR-NEG-LOCKOFF", "NEG", "DEV", *AF("lock-off", passed=False)),
    ("AR-NEG-SPECEMPTY", "NEG", "DEV", *AF("spec-empty", passed=False)),
    ("AR-NEG-PREFIX", "NEG", "HOLDOUT", *AF("prefix-mismatch", passed=False)),
    ("AR-NEG-DUP", "NEG", "DEV", *AF("dup-code", passed=False)),
    ("AR-NEG-PLACEHOLDER", "NEG", "HOLDOUT", *AF("placeholder", passed=False)),
]))
S.append(("asset-triview", "judge", {"judge": "BLOCK_FAIL"}, [
    ("AT2-POS", "POS", "DEV", *AF("clean")),
    ("AT2-NEG-REFEMPTY", "NEG", "DEV", *AF("ref-empty", passed=False)),
    ("AT2-NEG-REFPATH", "NEG", "HOLDOUT", *AF("ref-path", passed=False)),
    ("AT2-NEG-ORPHAN", "NEG", "DEV", *AF("orphan-ref", passed=False)),
    ("AT2-NEG-VIEWWILD", "NEG", "DEV", *AF("view-wild", passed=False)),
    ("AT2-NEG-NOCHR", "NEG", "HOLDOUT", *AF("no-chr", passed=False)),
]))
S.append(("asset-identity", "judge", {"judge": "BLOCK_FAIL"}, [
    ("AI-POS", "POS", "DEV", *AF("clean")),
    ("AI-NEG-COSLOW", "NEG", "DEV", *AF("cos-low", passed=False)),
    ("AI-NEG-NOFACE", "NEG", "HOLDOUT", *AF("no-face-passed", passed=False)),
    ("AI-NEG-VLMWILD", "NEG", "DEV", *AF("vlm-wild", passed=False)),
]))
S.append(("script-struct", "judge", {"judge": "BLOCK_FAIL"}, [
    ("SS2-POS", "POS", "DEV", *SC("clean")),
    ("SS2-NEG-SEQ", "NEG", "DEV", *SC("scene-no-seq", passed=False)),
    ("SS2-NEG-SPEAKER", "NEG", "HOLDOUT", *SC("speaker-outsider", passed=False)),
    ("SS2-NEG-STATE", "NEG", "DEV", *SC("state-same", passed=False)),
    ("SS2-NEG-HOLDER", "NEG", "DEV", *SC("holder-plain", passed=False)),
]))
S.append(("script-quality", "judge", {"judge": "WARN_REPORT"}, [
    ("SQ2-POS", "POS", "DEV", *SC("clean")),
    ("SQ2-NEG-META", "NEG", "DEV", *SC("meta-leak", passed=False)),
    ("SQ2-NEG-BEATDUP", "NEG", "HOLDOUT", *SC("beat-dup", passed=False)),
    ("SQ2-NEG-REVEARLY", "NEG", "DEV", *SC("reversal-early", passed=False)),
    ("SQ2-NEG-DLGLONG", "NEG", "HOLDOUT", *SC("dlg-long", passed=False)),
]))
S.append(("dialogue-fit", "fit", {"fit": "LINE_OVERFLOW"}, [
    ("DF-POS-SHORT", "POS", "DEV", *FIT("这一剑，替我父亲还给你。", {"lenOk": True, "repaired": False})),
    ("DF-POS-PUNCT", "POS", "DEV", *FIT("玄铁令乃我沈家之物，凭何夺走？今日我必亲手拿回。", {"lenOk": True, "repaired": True})),
    ("DF-POS-HARD", "POS", "HOLDOUT", *FIT("没有任何标点的一句话故意写得非常非常长超过上限", {"lenOk": True, "repaired": True})),
    ("DF-POS-KEEP", "POS", "DEV", *FIT("短句八个字以上，后面还有很多很多余的话要截掉。", {"lenOk": True, "repaired": True, "keep": True})),
]))
S.append(("skills-order", "assemble", {"assemble": "HEAD_ORDER"}, [
    ("SO-POS-SB", "POS", "DEV", *AS("storyboard", {"head": "shot-one-action", "budgetOk": True})),
    ("SO-POS-SC", "POS", "HOLDOUT", *AS("script", {"head": "dialogue-caption", "budgetOk": True})),
    ("SO-POS-ASSET", "POS", "DEV", *AS("asset", {"head": "prop-continuity", "budgetOk": True}, 16000)),
    ("SO-POS-ASSET2", "POS", "DEV", *AS("asset", {"includes": ["identity-lock", "prop-continuity"], "budgetOk": True}, 16000)),
]))
S.append(("holdout-mix", "judge+solver+assemble+tone", {"mix": "CROSS_FAMILY"}, [
    ("HM-POS-JUDGE", "POS", "HOLDOUT", *J("clean", 5)),
    ("HM-POS-SOLVER", "POS", "HOLDOUT", *SV(97, OKS)),
    ("HM-POS-ASM", "POS", "HOLDOUT", *AS("script", ASM_SC)),
    ("HM-NEG-TONE", "NEG", "HOLDOUT", *TO("今天天气不错，适合出门散步。", passed=False)),
    ("HM-POS-ASSET", "POS", "HOLDOUT", *AF("clean")),
    ("HM-POS-SCRIPT", "POS", "HOLDOUT", *SC("clean")),
]))
S.append(("regression-guard", "judge+solver+assemble", {"mix": "BASELINE"}, [
    ("RG-POS-3", "POS", "DEV", *J("clean", 3)),
    ("RG-POS-5", "POS", "DEV", *J("clean", 5)),
    ("RG-POS-SOLVER", "POS", "DEV", *SV(60, {**OKS, "inRange": True})),
    ("RG-POS-ASM", "POS", "DEV", *AS("storyboard", ASM_SB)),
    ("RG-POS-SCRIPT", "POS", "HOLDOUT", *SC("clean")),
    ("RG-POS-ASSET", "POS", "HOLDOUT", *AF("clean")),
]))

out = io.StringIO()
out.write("-- P6 评测扩套：19 新套（+manju-core=20），DEV/HOLDOUT 混合；幂等。\n")
for code, agent, tax, cases in S:
    out.write(f"INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)\n"
              f"VALUES ('{code}', '{agent}', 1, {len(cases)}, '{json.dumps(tax, ensure_ascii=False)}');\n")
    for cc, pol, split, inp, exp in cases:
        ij = json.dumps(inp, ensure_ascii=False).replace("'", "''")
        ej = json.dumps(exp, ensure_ascii=False).replace("'", "''")
        out.write(f"INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)\n"
                  f"SELECT id, '{cc}', '{pol}', '{split}', '{ij}', '{ej}' FROM eval_suite WHERE suite_code='{code}';\n")
with open(ROOT / "data" / "seed-eval-p6.sql", "w", encoding="utf-8") as f:
    f.write(out.getvalue())
    # 旧库已插用例的预算修正（OR IGNORE 不更新）
    for cc, inp, exp in [
        ("AB-POS-ASSET", *AS("asset", {"head": "prop-continuity", "budgetOk": True}, 16000)),
        ("SO-POS-ASSET", *AS("asset", {"head": "prop-continuity", "budgetOk": True}, 16000)),
        ("SO-POS-ASSET2", *AS("asset", {"includes": ["identity-lock", "prop-continuity"], "budgetOk": True}, 16000)),
        ("AT-NEG-300", *AS("storyboard", {"budgetOk": True, "trimmedNonEmpty": True}, 900)),
        ("AT-NEG-100", *AS("storyboard", {"budgetOk": True, "trimmedNonEmpty": True}, 1100)),
        ("SB-POS-120", *SV(97, OKS)),
    ]:
        ij = json.dumps(inp, ensure_ascii=False).replace("'", "''")
        ej = json.dumps(exp, ensure_ascii=False).replace("'", "''")
        f.write(f"UPDATE eval_case SET input_json='{ij}', expect_json='{ej}' WHERE case_code='{cc}';\n")
print("suites", len(S), "cases", sum(len(c) for _, _, _, c in S))
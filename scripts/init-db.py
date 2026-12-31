#!/usr/bin/env python3
"""初始化状态库：schema -> 登记 skills/L1 规则块（算 content_fp/char_len）-> seed.sql
用法: python scripts/init-db.py [--db data/manju.db]
幂等：重复执行不产生重复行（skill_block 按 block_code UPSERT，seed 用 INSERT OR IGNORE / 先查后插）。
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def canonical_fp(obj) -> str:
    s = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def parse_front_matter(text: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise ValueError("缺少 YAML front-matter")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    required = ["block_code", "level", "domain", "priority", "source", "license", "applies_to"]
    missing = [k for k in required if k not in meta]
    if missing:
        raise ValueError(f"front-matter 缺字段: {missing}")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "manju.db"))
    args = ap.parse_args()
    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript((ROOT / "data" / "schema.sqlite.sql").read_text(encoding="utf-8"))

    # 迁移：旧库 wf_event CHECK 缺 FAIL（R1 中途加入枚举）→ 重建表补齐，幂等
    ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name='wf_event'").fetchone()[0]
    if "'FAIL'" not in ddl:
        conn.executescript("""
        CREATE TABLE wf_event_new (
          id          INTEGER PRIMARY KEY AUTOINCREMENT,
          run_id      INTEGER NOT NULL,
          step_id     INTEGER NOT NULL,
          event_type  TEXT    NOT NULL CHECK (event_type IN
                      ('DISPATCH','SUCCEED','INSUFFICIENT','RETRY','REVISION_CAP','GATE_APPROVE','GATE_REVISE','BRAKE','FAIL')),
          task_id     TEXT    NOT NULL,
          payload_fp  TEXT,
          seq_no      INTEGER NOT NULL,
          create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT INTO wf_event_new SELECT * FROM wf_event;
        DROP TABLE wf_event;
        ALTER TABLE wf_event_new RENAME TO wf_event;
        CREATE UNIQUE INDEX IF NOT EXISTS uk_task_event ON wf_event(task_id, event_type, payload_fp);
        CREATE INDEX IF NOT EXISTS idx_run_seq ON wf_event(run_id, seq_no);
        """)
        print("OK  迁移 wf_event：CHECK 枚举补齐 FAIL")

    # 迁移：R5 wf_run 增加 input_json（bestOf2Shots 等运行输入）
    cols = [r[1] for r in conn.execute("PRAGMA table_info(wf_run)")]
    if "input_json" not in cols:
        conn.execute("ALTER TABLE wf_run ADD COLUMN input_json TEXT")
        print("OK  迁移 wf_run：增加 input_json")

    # 迁移：R6 eval_run 增加 verdict（回归门 PASS/BLOCK）
    ecols = [r[1] for r in conn.execute("PRAGMA table_info(eval_run)")]
    if "verdict" not in ecols:
        conn.execute("ALTER TABLE eval_run ADD COLUMN verdict TEXT NOT NULL DEFAULT 'PASS'")
        print("OK  迁移 eval_run：增加 verdict")

    # 迁移：R8 即梦价表行（旧库 seed 不重跑，独立守卫补行）
    for prov, ch, unit, rate in (("jimeng-image", "IMAGE", "per_image", 3),
                                 ("jimeng-video", "VIDEO", "per_sec", 2),
                                 ("jimeng-audio", "AUDIO", "per_line", 1)):
        conn.execute(
            "INSERT INTO price_table (provider, channel, unit, credit_per_unit, effective_from) "
            "SELECT ?,?,?,?,'2026-12-08 00:00:00' WHERE NOT EXISTS "
            "(SELECT 1 FROM price_table WHERE provider=?)", (prov, ch, unit, rate, prov))
    print("OK  迁移 price_table：即梦两行（image Lite 实测 3 / video per_sec 2）")

    # 迁移：P4-B1 SHOT 判据 12 条（旧库 judge_rule 非空不重跑 seed，独立守卫补行）
    p4b1 = [
        ("SHOT-DURATION-STEP", "BLOCK", "0.3s 奇数时长剪辑帧率错位、音画漂移", "时长 0.5s 步进，求解器保证"),
        ("SHOT-CHARS-NONEMPTY", "BLOCK", "空角色列表出片主体漂移到路人", "每镜至少声明一个 @CHR 角色"),
        ("SHOT-CHARS-DUP", "BLOCK", "角色列表重复条目，参考图权重翻倍脸崩", "角色列表去重"),
        ("SHOT-SCENE-ANCHOR-FORMAT", "BLOCK", "场景锚写纯文本\"山门\"，参考检索失败", "统一 @SCN_ 前缀锚点"),
        ("SHOT-TRANSITION-FIRST-NULL", "BLOCK", "首镜带转场动机，开场节奏错乱", "首镜 transition 置空"),
        ("SHOT-TRANSITION-SPATIAL-IFF", "BLOCK", "同场切镜标空间切换，观众误判换场", "空间切换当且仅当场景锚变化"),
        ("SHOT-GENUNIT-FORMULA", "BLOCK", "生成单元编号错乱，批参考图跨单元", "genUnit=(shotNo-1)//4+1"),
        ("SHOT-ACTION-LEN", "WARN", "动作描述超 30 字模型注意力分散", "动作压缩 ≤30 字"),
        ("SHOT-STATE-LEN", "WARN", "起止态超 40 字关键信息被淹没", "起止态压缩 ≤40 字"),
        ("SHOT-LIGHT-LEN", "WARN", "光源描述过长主光方向不明", "光源 ≤20 字只留主光方向"),
        ("SHOT-SPEAKER-FORMAT", "WARN", "说话人写纯文本名字，身份锁失效", "说话人用 @CHR_ 锚点"),
        ("SHOT-HOLDER-ENUM", "WARN", "道具持有者写\"赵衡手中\"账本无法解析", "持有者仅 @CHR_ 锚点或\"地面\""),
    ]
    for code, sev, inc, fix in p4b1:
        conn.execute(
            "INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) "
            "VALUES (?, 'SHOT', ?, ?, ?)", (code, sev, inc, fix))
    print("OK  迁移 judge_rule：P4-B1 SHOT 12 条（36→48）")

    # 迁移：P4-B2a SHOT 判据 20 条（48→68）
    p4b2a = [
        ("SHOT-NO-SEQ", "BLOCK", "镜号跳号/重号，修订定位错镜", "镜号=序位，连续 1..N"),
        ("SHOT-TOTAL-MATCH", "BLOCK", "声明总时长与实加不符，成片超时", "totalSec=各镜时长之和"),
        ("SHOT-COUNT-MATCH", "BLOCK", "声明镜数与实有镜数不符", "shotCount=shots 长度"),
        ("SHOT-GENUNIT-CONTIGUOUS", "BLOCK", "生成单元编号断档，批调度漏单元", "单元编号连续 1..K"),
        ("SHOT-BOARD-MODE-ENUM", "BLOCK", "模式字段野值，下游分支走错", "mode 仅 FULL/SIMPLIFIED"),
        ("SHOT-EPISODE-NO-POS", "BLOCK", "集号 0/负数，分集归档错乱", "episodeNo ≥1 整数"),
        ("SHOT-DLG-LINE-NONEMPTY", "BLOCK", "台词空串占位，字幕轨空烧", "有 dialogue 必有非空 line"),
        ("SHOT-HOLDER-KEYS-PRP", "BLOCK", "账本键写纯文本道具名，接续失效", "账本键仅 @PRP_ 锚点"),
        ("SHOT-CHARS-PREFIX", "BLOCK", "角色写纯文本名字，身份锁失效", "角色仅 @CHR_ 锚点"),
        ("SHOT-CHARS-REGISTERED-TYPE", "BLOCK", "角色锚登记成 SCN，参考图取错", "角色锚登记类型必须 CHR"),
        ("SHOT-STATE-DIFF", "WARN", "起止态相同，镜头无信息增量", "起止态须有可见变化"),
        ("SHOT-SIZE-VARIETY", "WARN", "整集景别单一，视觉疲劳", "FULL 口径 ≥3 种景别"),
        ("SHOT-MOV-VARIETY", "WARN", "整集运镜单一，节奏呆板", "FULL 口径 ≥2 种运镜"),
        ("SHOT-STATIC-RATIO", "WARN", "运镜过满，观众眩晕", "FULL 口径静止镜 ≥40%"),
        ("SHOT-DLG-RATIO", "WARN", "台词过密/过疏，口播失衡", "FULL 口径台词镜 15%~60%"),
        ("SHOT-CU-RATIO", "WARN", "特写过半，空间感丢失", "CU+ECU 占比 ≤50%"),
        ("SHOT-DLG-PUNCT", "WARN", "台词无标点收尾，字幕断句错", "台词以标点收尾"),
        ("SHOT-NO-4-SAME-SIZE", "WARN", "同景别四连排，剪辑跳切感", "同景别连排 <4"),
        ("SHOT-DURATION-MEAN", "WARN", "均镜长过短/过长，节奏失衡", "均镜长 4~10s"),
        ("SHOT-CAM-MIX", "WARN", "单机位整集，视角单调", "≥2 种机位"),
    ]
    for code, sev, inc, fix in p4b2a:
        conn.execute(
            "INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) "
            "VALUES (?, 'SHOT', ?, ?, ?)", (code, sev, inc, fix))
    print("OK  迁移 judge_rule：P4-B2a SHOT 20 条（48→68）")

    # 迁移：P4-B2b SHOT 判据 20 条（68→88）
    p4b2b = [
        ("SHOT-DLG-SPEAKER-NONEMPTY", "BLOCK", "说话人空串，字幕轨无名", "有 dialogue 必有非空 speaker"),
        ("SHOT-HOLDER-VAL-NONEMPTY", "BLOCK", "持有者空串，道具去向不明", "账本值非空"),
        ("SHOT-TRANS-STR-TYPE", "BLOCK", "转场空串占位，剪辑分支走错", "transition 为 null 或非空串"),
        ("SHOT-ACTION-NO-NEWLINE", "BLOCK", "动作含换行，提示词注入断句", "动作单行文本"),
        ("SHOT-STATE-NO-NEWLINE", "BLOCK", "起止态含换行，首尾帧提示词断裂", "起止态单行文本"),
        ("SHOT-SCENE-ANCHOR-NO-WS", "BLOCK", "场景锚带空格，参考检索 miss", "锚点无空白字符"),
        ("SHOT-CHARS-NO-WS", "BLOCK", "角色锚带空格，身份锁 miss", "角色锚无空白字符"),
        ("SHOT-DURATION-FINITE", "BLOCK", "时长 NaN/inf，求解器与剪辑崩", "时长为有限数值"),
        ("SHOT-SHOTNO-INT", "BLOCK", "镜号浮点/字符串，排序错乱", "镜号为整数"),
        ("SHOT-GENUNIT-INT", "BLOCK", "单元号浮点，批调度键错", "genUnit 为整数"),
        ("SHOT-SCENE-BALANCE", "WARN", "单场占比过高压垮其他场", "多场时最大场占比 ≤70%"),
        ("SHOT-OPEN-SIZE", "WARN", "开场特写缺空间交代，观众迷失", "FULL 首镜用 ELS/LS/FS/MS"),
        ("SHOT-CLOSE-NOT-ELS", "WARN", "大远景收尾情绪散掉", "尾镜不用 ELS"),
        ("SHOT-PUSHIN-MOTIVE", "WARN", "推镜用于空间交代，动机错配", "PUSH_IN 动机=情绪推进"),
        ("SHOT-CU-SUBJECT-SINGLE", "WARN", "特写塞多人，主体不明", "CU/ECU 主体 ≤2 人"),
        ("SHOT-NO-ADJ-SAME-CAM", "WARN", "同场同机位同景别相邻，跳切感", "FULL 口径同场相邻镜机位或景别须变化"),
        ("SHOT-TRANS-EMO-RATIO", "WARN", "转场全是空间切换，情绪断线", "FULL 口径情绪转折 ≥50%"),
        ("SHOT-MS-RATIO", "WARN", "中全景过少，空间交代不足", "FULL 口径 MS+FS 占比 ≥20%"),
        ("SHOT-DURATION-SPREAD", "WARN", "镜长极差过大，节奏失控", "镜长极差 ≤6s"),
        ("SHOT-SCENE-CONTIGUOUS", "WARN", "场景 A-B-A 回跳，空间混乱", "场景块连续不回头"),
    ]
    for code, sev, inc, fix in p4b2b:
        conn.execute(
            "INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) "
            "VALUES (?, 'SHOT', ?, ?, ?)", (code, sev, inc, fix))
    print("OK  迁移 judge_rule：P4-B2b SHOT 20 条（68→88）")
    # B2b 口径修正：旧库已插行同步（OR IGNORE 不更新）
    conn.execute("DELETE FROM judge_rule WHERE rule_code='SHOT-LAST-NO-DLG'")
    conn.execute("UPDATE judge_rule SET fix_hint='多场时最大场占比 ≤70%' WHERE rule_code='SHOT-SCENE-BALANCE'")
    conn.execute("UPDATE judge_rule SET incident_ref='同场同机位同景别相邻，跳切感', fix_hint='FULL 口径同场相邻镜机位或景别须变化' "
                 "WHERE rule_code='SHOT-NO-ADJ-SAME-CAM'")

    # 迁移：P4-B3 ASSET 判据 24 条（88→112）
    p4b3 = [
        ("ASSET-ANCHOR-TYPE-ENUM", "BLOCK", "锚点类型野值，参考检索分支错", "类型仅 CHR/SCN/PRP"),
        ("ASSET-ANCHOR-PREFIX-MATCH", "BLOCK", "类型与锚点前缀错配，身份锁取错图", "前缀与类型一致 @CHR_/@SCN_/@PRP_"),
        ("ASSET-ANCHOR-CODE-NO-WS", "BLOCK", "锚点带空格，提示词注入断锚", "锚点无空白字符"),
        ("ASSET-ANCHOR-CODE-UNIQUE", "BLOCK", "同码重复登记，参考图权重翻倍", "项目内锚点码唯一"),
        ("ASSET-SPEC-NONEMPTY", "BLOCK", "spec 空串，出图无主体描述", "spec 非空"),
        ("ASSET-SPEC-TRIM", "BLOCK", "spec 首尾空白，指纹对齐漂移", "spec 去首尾空白"),
        ("ASSET-NO-PLACEHOLDER", "BLOCK", "spec/锁留\"待定\"占位流到出图", "不得含 待定/TODO/占位"),
        ("ASSET-TRIVIEW-REF-NONEMPTY", "BLOCK", "参考图引用空串，身份度量取空图", "image_ref 非空"),
        ("ASSET-TRIVIEW-REF-PATH", "BLOCK", "参考图引用非路径，读图失败", "image_ref 为含 / 的无空白路径"),
        ("ASSET-REF-ONLY-CHR", "BLOCK", "场景/道具挂人脸视图，度量错贴", "参考图仅挂 CHR 锚点"),
        ("ASSET-SCN-PRP-LOCK-OFF", "BLOCK", "非角色开锁，身份度量空转", "SCN/PRP lock_enabled=0"),
        ("ASSET-TRIVIEW-ANCHOR-ACTIVE", "BLOCK", "参考图挂已删锚点，孤儿图误用", "参考图均挂活跃锚点"),
        ("ASSET-CHR-EXISTS", "BLOCK", "项目无角色锚点，出图无主体", "至少 1 个 CHR"),
        ("ASSET-SCN-EXISTS", "BLOCK", "项目无场景锚点，空间无参考", "至少 1 个 SCN"),
        ("ASSET-SPEC-LEN", "WARN", "spec 超 200 字注意力分散", "spec ≤200 字"),
        ("ASSET-LOCK-LEN", "WARN", "身份锁超 200 字注入稀释", "lock ≤200 字"),
        ("ASSET-CHR-SPEC-OUTFIT", "WARN", "角色 spec 缺服装，跨镜换装", "长 spec 含 袍/衣/衫/裙"),
        ("ASSET-SCN-SPEC-LIGHT", "WARN", "场景 spec 缺光源，光向跳变", "长 spec 含光源描述"),
        ("ASSET-LOCK-MARKS", "WARN", "JSON 锁 marks 空，标志特征丢失", "marks 非空列表"),
        ("ASSET-LOCK-HAIR", "WARN", "JSON 锁 hair 空，发型漂移", "hair 非空"),
        ("ASSET-SPEC-NO-META", "WARN", "spec 泄漏提示词元数据", "spec 不得含 提示词/prompt/模型指令"),
        ("ASSET-SPEC-DISTINCT", "WARN", "两锚点同 spec，主体混淆", "spec 项目内互异"),
        ("ASSET-ANCHOR-COUNT-MIN", "WARN", "锚点过少，世界不完整", "活跃锚点 ≥5"),
        ("ASSET-TRIVIEW-VIEW-ENUM", "WARN", "视图野值，三视图检索 miss", "视图仅 FRONT/SIDE/BACK"),
    ]
    for code, sev, inc, fix in p4b3:
        conn.execute(
            "INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) "
            "VALUES (?, 'ASSET', ?, ?, ?)", (code, sev, inc, fix))
    print("OK  迁移 judge_rule：P4-B3 ASSET 24 条（88→112）")

    # 迁移：P4-B4 SCRIPT 判据 17 条（112→129）
    p4b4 = [
        ("SCRIPT-SCENE-NO-SEQ", "BLOCK", "场号跳号，分镜配额错场", "sceneNo=序位连续 1..N"),
        ("SCRIPT-SCENE-ANCHOR-FORMAT", "BLOCK", "场景锚纯文本，参考检索 miss", "统一 @SCN_ 前缀"),
        ("SCRIPT-CHARS-PREFIX", "BLOCK", "角色纯文本名字，身份锁失效", "chars 非空且全 @CHR_ 锚点"),
        ("SCRIPT-CHARS-REGISTERED-TYPE", "BLOCK", "角色锚登记成 SCN，参考取错", "chars 登记类型必须 CHR"),
        ("SCRIPT-DIALOGUE-SPEAKER-IN-CHARS", "BLOCK", "说话人不在场，口型错贴", "speaker ∈ 本场 chars"),
        ("SCRIPT-DIALOGUE-NONEMPTY", "BLOCK", "台词空串，字幕轨空烧", "有 dialogue 必有非空 line"),
        ("SCRIPT-STATE-NONEMPTY", "BLOCK", "起止态缺失，首尾帧无提示", "起止态非空"),
        ("SCRIPT-STATE-DIFF", "BLOCK", "起止态相同，场无信息增量", "startState ≠ endState"),
        ("SCRIPT-HOLDER-KEYS-PRP", "BLOCK", "账本键纯文本，接续失效", "账本键仅 @PRP_ 锚点"),
        ("SCRIPT-HOLDER-VAL-ENUM", "BLOCK", "持有者写\"手中\"，账本无法解析", "值仅 @CHR_ 锚点或\"地面\""),
        ("SCRIPT-LOGLINE-LEN", "WARN", "logline 超 60 字卖点稀释", "logline ≤60 字"),
        ("SCRIPT-TITLE-LEN", "WARN", "标题空/超 30 字封面放不下", "标题非空 ≤30 字"),
        ("SCRIPT-BEAT-DISTINCT", "WARN", "两场同节拍，剧情原地踏步", "场间节拍互异"),
        ("SCRIPT-SCENE-COUNT", "WARN", "场数过少/过多，节奏失衡", "2~8 场"),
        ("SCRIPT-DIALOGUE-COVER", "WARN", "台词场过半不足，口播失衡", "台词场占比 ≥50%"),
        ("SCRIPT-ACTION-LEN", "WARN", "场动作超 30 字拆镜爆炸", "action ≤30 字"),
        ("SCRIPT-REVERSAL-LAST-THIRD", "WARN", "反转不在后 1/3，后段乏力", "反转场位 ≥2N/3"),
    ]
    for code, sev, inc, fix in p4b4:
        conn.execute(
            "INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) "
            "VALUES (?, 'SCRIPT', ?, ?, ?)", (code, sev, inc, fix))
    print("OK  迁移 judge_rule：P4-B4 SCRIPT 17 条（112→129）")

    # 迁移：P4-B5 EPISODE 判据 9 条（129→138，二期目标分布达成）
    p4b5 = [
        ("EP-TARGET-POS", "BLOCK", "目标时长 0/负/与声明不符", "targetSec>0 且 totalSec=targetSec"),
        ("EP-TRANS-COUNT", "BLOCK", "非首镜缺转场动机，剪辑分支错", "转场数=镜数-1"),
        ("EP-DURATION-BUDGET", "WARN", "单集超 180s 成本与完播失衡", "单集 ≤180s"),
        ("EP-SHOT-DENSITY", "WARN", "镜/秒过密或过疏", "FULL 口径 0.15~0.5 镜/秒"),
        ("EP-SCENE-COVER", "WARN", "整集单场景，空间单调", "FULL 口径 ≥2 场景"),
        ("EP-HOOK-DURATION", "WARN", "开场镜过长钩子迟到", "FULL 首镜 ≤6s"),
        ("EP-LAST-SIZE", "WARN", "大远景收尾情绪散掉", "FULL 尾镜不用 ELS/LS"),
        ("EP-UNIT-DURATION", "WARN", "生成单元超 30s 批渲染超时", "单元合计 ≤30s"),
        ("EP-DLG-SPEAKER-REGISTERED", "WARN", "说话人未登记 CHR，口型错贴", "说话人锚点登记类型 CHR"),
    ]
    for code, sev, inc, fix in p4b5:
        conn.execute(
            "INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) "
            "VALUES (?, 'EPISODE', ?, ?, ?)", (code, sev, inc, fix))
    print("OK  迁移 judge_rule：P4-B5 EPISODE 9 条（129→138）")

    # 登记规则块
    blocks = sorted((ROOT / "skills" / "L1").glob("*.md"))
    if not blocks:
        print("FAIL: skills/L1 下没有规则块")
        return 1
    for f in blocks:
        text = f.read_text(encoding="utf-8")
        meta = parse_front_matter(text)
        fp = hashlib.sha256(text.encode("utf-8")).hexdigest()
        rel = f.relative_to(ROOT).as_posix()
        row = conn.execute("SELECT id FROM skill_block WHERE block_code=?", (meta["block_code"],)).fetchone()
        if row:
            conn.execute(
                "UPDATE skill_block SET level=?,domain=?,priority=?,char_len=?,file_path=?,content_fp=?,update_time=CURRENT_TIMESTAMP WHERE id=?",
                (meta["level"], meta["domain"], int(meta["priority"]), len(text), rel, fp, row[0]),
            )
            bid = row[0]
        else:
            cur = conn.execute(
                "INSERT INTO skill_block (block_code,level,domain,priority,char_len,file_path,content_fp) VALUES (?,?,?,?,?,?,?)",
                (meta["block_code"], meta["level"], meta["domain"], int(meta["priority"]), len(text), rel, fp),
            )
            bid = cur.lastrowid
        conn.execute(
            "INSERT INTO skill_block_meta (block_id,source,license,applies_to,invalid_when) VALUES (?,?,?,?,?) "
            "ON CONFLICT(block_id) DO UPDATE SET source=excluded.source,license=excluded.license,applies_to=excluded.applies_to,invalid_when=excluded.invalid_when",
            (bid, meta["source"], meta["license"], meta["applies_to"], meta.get("invalid_when")),
        )
    print(f"OK  规则块登记 {len(blocks)} 个")

    # seed（判据/绑定/价表按存在性跳过，保证幂等）
    # 守卫用 seed 基线判据而非总数：P4 迁移先于 seed 灌 102 条，新库总数非 0 会误跳 seed（P1 容器首启踩坑）
    seeded = conn.execute("SELECT COUNT(*) FROM judge_rule WHERE rule_code='SHOT-ONE-ACTION'").fetchone()[0]
    if seeded == 0:
        conn.executescript((ROOT / "data" / "seed.sql").read_text(encoding="utf-8"))
        print("OK  seed.sql 执行完成")
    else:
        print(f"SKIP 已有 seed 基线判据，跳过 seed")

    # R6-1 评测种子独立守卫（旧库升级补 14 条用例）
    ev = conn.execute("SELECT COUNT(*) FROM eval_suite").fetchone()[0]
    if ev == 0:
        conn.executescript((ROOT / "data" / "seed-eval.sql").read_text(encoding="utf-8"))
        print("OK  seed-eval.sql 执行完成（1 套 14 条）")
    else:
        print(f"SKIP 已有 {ev} 套评测，跳过 seed-eval")

    # P6 评测扩套：19 新套 94 条（幂等，旧库升级补套）
    conn.executescript((ROOT / "data" / "seed-eval-p6.sql").read_text(encoding="utf-8"))
    n_suite = conn.execute("SELECT COUNT(*) FROM eval_suite").fetchone()[0]
    n_case = conn.execute("SELECT COUNT(*) FROM eval_case").fetchone()[0]
    print(f"OK  seed-eval-p6.sql 执行完成（累计 {n_suite} 套 {n_case} 条）")

    # 迁移：P5 规则块 8→28，旧库补 20 条绑定（新库 seed.sql 已含，INSERT OR IGNORE 幂等）
    p5_bindings = [
        ("storyboard", "establishing-shot"), ("storyboard", "eyeline-match"),
        ("storyboard", "shot-size-progression"), ("storyboard", "screen-direction"),
        ("storyboard", "cut-on-action"), ("storyboard", "closeup-motivation"),
        ("storyboard", "scene-geography"), ("storyboard", "insert-shot-purpose"),
        ("storyboard", "dialogue-shot-coverage"), ("storyboard", "continuity-wardrobe"),
        ("script", "beat-structure"), ("script", "scene-goal-conflict"),
        ("script", "cliffhanger-hook"), ("script", "character-voice"),
        ("script", "exposition-rule"), ("script", "script-duration-budget"),
        ("asset", "tri-view-reference"), ("asset", "scene-anchor-consistency"),
        ("asset", "prop-anchor-registry"), ("asset", "negative-prompt-hygiene"),
    ]
    for task_type, block_code in p5_bindings:
        conn.execute(
            "INSERT OR IGNORE INTO task_type_binding (task_type, block_id, required, budget_chars) "
            "SELECT ?, id, 0, ? FROM skill_block WHERE block_code=?",
            (task_type, 12000 if task_type == "storyboard" else 8000, block_code),
        )
    n_bind_total = conn.execute("SELECT COUNT(*) FROM task_type_binding WHERE is_deleted=0").fetchone()[0]
    print(f"OK  迁移 task_type_binding：P5 规则块 8→28（绑定 {n_bind_total} 条）")

    # 迁移：P2 多用户权限（可选认证，默认关闭）——app_user 表 + project.owner_id 列
    conn.execute("""
        CREATE TABLE IF NOT EXISTS app_user (
          id          INTEGER PRIMARY KEY AUTOINCREMENT,
          username    TEXT    NOT NULL UNIQUE,
          api_key     TEXT    NOT NULL UNIQUE,
          role        TEXT    NOT NULL DEFAULT 'USER' CHECK (role IN ('ADMIN','USER')),
          is_deleted  INTEGER NOT NULL DEFAULT 0,
          create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    pcols = [r[1] for r in conn.execute("PRAGMA table_info(project)")]
    if "owner_id" not in pcols:
        conn.execute("ALTER TABLE project ADD COLUMN owner_id INTEGER")
        print("OK  迁移 project：增加 owner_id（多用户归属）")
    print("OK  P2 app_user 表就绪（可选认证，支持 PUBLIC 接口按需开启）")

    conn.commit()
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("project", "judge_rule", "skill_block", "task_type_binding", "price_table", "asset_anchor")}
    print(f"OK  表数量 {len(tables)}: {', '.join(tables)}")
    print("OK  行数 " + json.dumps(counts, ensure_ascii=False))
    conn.close()
    return 0 if len(tables) >= 25 else 1


if __name__ == "__main__":
    sys.exit(main())

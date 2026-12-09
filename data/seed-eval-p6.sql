-- P6 评测扩套：19 新套（+manju-core=20），DEV/HOLDOUT 混合；幂等。
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('shot-struct', 'judge', 1, 6, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS-POS-3', 'POS', 'DEV', '{"target": "judge", "fixture": "clean", "n": 3}', '{"passed": true}' FROM eval_suite WHERE suite_code='shot-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS-POS-5', 'POS', 'HOLDOUT', '{"target": "judge", "fixture": "clean", "n": 5}', '{"passed": true}' FROM eval_suite WHERE suite_code='shot-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS-NEG-NOSEQ', 'NEG', 'DEV', '{"target": "judge", "fixture": "no-seq"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS-NEG-TOTAL', 'NEG', 'DEV', '{"target": "judge", "fixture": "total-mismatch"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS-NEG-COUNT', 'NEG', 'DEV', '{"target": "judge", "fixture": "count-mismatch"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS-NEG-UNITGAP', 'NEG', 'HOLDOUT', '{"target": "judge", "fixture": "genunit-gap"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-struct';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('shot-hygiene', 'judge', 1, 7, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SH-POS-3', 'POS', 'DEV', '{"target": "judge", "fixture": "clean", "n": 3}', '{"passed": true}' FROM eval_suite WHERE suite_code='shot-hygiene';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SH-NEG-NEWLINE', 'NEG', 'DEV', '{"target": "judge", "fixture": "action-newline"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-hygiene';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SH-NEG-ANCHORWS', 'NEG', 'DEV', '{"target": "judge", "fixture": "anchor-ws"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-hygiene';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SH-NEG-CHARSWS', 'NEG', 'DEV', '{"target": "judge", "fixture": "chars-ws"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-hygiene';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SH-NEG-NAN', 'NEG', 'HOLDOUT', '{"target": "judge", "fixture": "duration-nan"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-hygiene';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SH-NEG-FLOATNO', 'NEG', 'DEV', '{"target": "judge", "fixture": "shotno-float"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-hygiene';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SH-NEG-TRANSEMPTY', 'NEG', 'HOLDOUT', '{"target": "judge", "fixture": "trans-empty"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-hygiene';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('shot-quality', 'judge', 1, 5, '{"judge": "WARN_REPORT"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ-POS-5', 'POS', 'DEV', '{"target": "judge", "fixture": "clean", "n": 5}', '{"passed": true}' FROM eval_suite WHERE suite_code='shot-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ-NEG-STATESAME', 'NEG', 'DEV', '{"target": "judge", "fixture": "state-same"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ-NEG-SIZEMONO', 'NEG', 'DEV', '{"target": "judge", "fixture": "size-mono"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ-NEG-CUOVER', 'NEG', 'HOLDOUT', '{"target": "judge", "fixture": "cu-overload"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ-NEG-DLGEMPTY', 'NEG', 'DEV', '{"target": "judge", "fixture": "dlg-empty-line"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-quality';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('shot-continuity', 'judge', 1, 4, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SC-POS-3', 'POS', 'DEV', '{"target": "judge", "fixture": "clean", "n": 3}', '{"passed": true}' FROM eval_suite WHERE suite_code='shot-continuity';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SC-NEG-MULTIACT', 'NEG', 'DEV', '{"target": "judge", "fixture": "multi-action"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-continuity';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SC-NEG-TELEPORT', 'NEG', 'HOLDOUT', '{"target": "judge", "fixture": "prop-teleport"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-continuity';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SC-NEG-SPEAKEROUT', 'NEG', 'DEV', '{"target": "judge", "fixture": "speaker-outsider"}', '{"passed": false}' FROM eval_suite WHERE suite_code='shot-continuity';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('episode-rhythm', 'judge', 1, 6, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ER-POS-5', 'POS', 'DEV', '{"target": "judge", "fixture": "clean", "n": 5}', '{"passed": true}' FROM eval_suite WHERE suite_code='episode-rhythm';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ER-NEG-HOOK', 'NEG', 'DEV', '{"target": "judge", "fixture": "hook-missing"}', '{"passed": false}' FROM eval_suite WHERE suite_code='episode-rhythm';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ER-NEG-CLIFF', 'NEG', 'HOLDOUT', '{"target": "judge", "fixture": "cliff-missing"}', '{"passed": false}' FROM eval_suite WHERE suite_code='episode-rhythm';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ER-NEG-UNITOVER', 'NEG', 'DEV', '{"target": "judge", "fixture": "unit-overload"}', '{"passed": false}' FROM eval_suite WHERE suite_code='episode-rhythm';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ER-NEG-MODE', 'NEG', 'DEV', '{"target": "judge", "fixture": "mode-wild"}', '{"passed": false}' FROM eval_suite WHERE suite_code='episode-rhythm';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ER-NEG-EPZERO', 'NEG', 'HOLDOUT', '{"target": "judge", "fixture": "episode-zero"}', '{"passed": false}' FROM eval_suite WHERE suite_code='episode-rhythm';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('solver-bounds', 'solver', 1, 5, '{"solver": "CONSTRAINT_VIOLATION"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SB-POS-24', 'POS', 'DEV', '{"target": "solver", "targetSec": 24}', '{"sumEq": true, "bounds": true, "step": true, "inRange": false}' FROM eval_suite WHERE suite_code='solver-bounds';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SB-POS-60', 'POS', 'DEV', '{"target": "solver", "targetSec": 60}', '{"sumEq": true, "bounds": true, "step": true, "inRange": true}' FROM eval_suite WHERE suite_code='solver-bounds';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SB-POS-120', 'POS', 'HOLDOUT', '{"target": "solver", "targetSec": 97}', '{"sumEq": true, "bounds": true, "step": true}' FROM eval_suite WHERE suite_code='solver-bounds';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SB-NEG-10', 'NEG', 'DEV', '{"target": "solver", "targetSec": 10}', '{"error": true}' FROM eval_suite WHERE suite_code='solver-bounds';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SB-NEG-3', 'NEG', 'HOLDOUT', '{"target": "solver", "targetSec": 3}', '{"error": true}' FROM eval_suite WHERE suite_code='solver-bounds';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('solver-step', 'solver', 1, 4, '{"solver": "CONSTRAINT_VIOLATION"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ST-POS-45H', 'POS', 'DEV', '{"target": "solver", "targetSec": 45.5}', '{"sumEq": true, "bounds": true, "step": true}' FROM eval_suite WHERE suite_code='solver-step';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ST-POS-61H', 'POS', 'HOLDOUT', '{"target": "solver", "targetSec": 61.5}', '{"sumEq": true, "bounds": true, "step": true}' FROM eval_suite WHERE suite_code='solver-step';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ST-POS-97', 'POS', 'DEV', '{"target": "solver", "targetSec": 97}', '{"sumEq": true, "bounds": true, "step": true}' FROM eval_suite WHERE suite_code='solver-step';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ST-NEG-10', 'NEG', 'DEV', '{"target": "solver", "targetSec": 10}', '{"error": true}' FROM eval_suite WHERE suite_code='solver-step';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('assemble-budget', 'assemble', 1, 4, '{"assemble": "BUDGET_OVERFLOW"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AB-POS-SB', 'POS', 'DEV', '{"target": "assemble", "taskType": "storyboard"}', '{"includes": ["shot-one-action", "camera-motivation", "duration-rhythm"], "head": "shot-one-action", "budgetOk": true, "trimmedNonEmpty": false}' FROM eval_suite WHERE suite_code='assemble-budget';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AB-POS-SC', 'POS', 'HOLDOUT', '{"target": "assemble", "taskType": "script"}', '{"includes": ["dialogue-caption"], "head": "dialogue-caption", "budgetOk": true}' FROM eval_suite WHERE suite_code='assemble-budget';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AB-POS-ASSET', 'POS', 'DEV', '{"target": "assemble", "taskType": "asset", "budgetChars": 16000}', '{"head": "prop-continuity", "budgetOk": true}' FROM eval_suite WHERE suite_code='assemble-budget';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AB-POS-SB-HO', 'POS', 'HOLDOUT', '{"target": "assemble", "taskType": "storyboard"}', '{"includes": ["shot-one-action", "camera-motivation", "duration-rhythm"], "head": "shot-one-action", "budgetOk": true, "trimmedNonEmpty": false}' FROM eval_suite WHERE suite_code='assemble-budget';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('assemble-trim', 'assemble', 1, 3, '{"assemble": "BUDGET_OVERFLOW"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT-NEG-600', 'NEG', 'DEV', '{"target": "assemble", "taskType": "storyboard", "budgetChars": 600}', '{"head": "shot-one-action", "budgetOk": true, "trimmedNonEmpty": true}' FROM eval_suite WHERE suite_code='assemble-trim';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT-NEG-300', 'NEG', 'DEV', '{"target": "assemble", "taskType": "storyboard", "budgetChars": 900}', '{"budgetOk": true, "trimmedNonEmpty": true}' FROM eval_suite WHERE suite_code='assemble-trim';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT-NEG-100', 'NEG', 'HOLDOUT', '{"target": "assemble", "taskType": "storyboard", "budgetChars": 1100}', '{"budgetOk": true, "trimmedNonEmpty": true}' FROM eval_suite WHERE suite_code='assemble-trim';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('tone-voice', 'tone', 1, 4, '{"tone": "VOICE_MISMATCH"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'TV-POS-1', 'POS', 'DEV', '{"target": "tone", "speaker": "@CHR_沈青梧", "line": "沈青梧冷笑：这一剑，替我父亲还给你。"}', '{"passed": true}' FROM eval_suite WHERE suite_code='tone-voice';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'TV-POS-2', 'POS', 'HOLDOUT', '{"target": "tone", "speaker": "@CHR_赵衡", "line": "赵衡嗤笑：杂役也配拿玄铁令？"}', '{"passed": true}' FROM eval_suite WHERE suite_code='tone-voice';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'TV-NEG-1', 'NEG', 'DEV', '{"target": "tone", "speaker": "@CHR_沈青梧", "line": "今天天气不错，适合出门散步。"}', '{"passed": false}' FROM eval_suite WHERE suite_code='tone-voice';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'TV-NEG-2', 'NEG', 'HOLDOUT', '{"target": "tone", "speaker": "@CHR_沈青梧", "line": "你好，请问地铁站怎么走？"}', '{"passed": false}' FROM eval_suite WHERE suite_code='tone-voice';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('asset-reg', 'judge', 1, 6, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AR-POS', 'POS', 'DEV', '{"target": "asset", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='asset-reg';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AR-NEG-LOCKOFF', 'NEG', 'DEV', '{"target": "asset", "fixture": "lock-off"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-reg';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AR-NEG-SPECEMPTY', 'NEG', 'DEV', '{"target": "asset", "fixture": "spec-empty"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-reg';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AR-NEG-PREFIX', 'NEG', 'HOLDOUT', '{"target": "asset", "fixture": "prefix-mismatch"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-reg';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AR-NEG-DUP', 'NEG', 'DEV', '{"target": "asset", "fixture": "dup-code"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-reg';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AR-NEG-PLACEHOLDER', 'NEG', 'HOLDOUT', '{"target": "asset", "fixture": "placeholder"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-reg';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('asset-triview', 'judge', 1, 6, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT2-POS', 'POS', 'DEV', '{"target": "asset", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='asset-triview';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT2-NEG-REFEMPTY', 'NEG', 'DEV', '{"target": "asset", "fixture": "ref-empty"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-triview';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT2-NEG-REFPATH', 'NEG', 'HOLDOUT', '{"target": "asset", "fixture": "ref-path"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-triview';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT2-NEG-ORPHAN', 'NEG', 'DEV', '{"target": "asset", "fixture": "orphan-ref"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-triview';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT2-NEG-VIEWWILD', 'NEG', 'DEV', '{"target": "asset", "fixture": "view-wild"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-triview';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AT2-NEG-NOCHR', 'NEG', 'HOLDOUT', '{"target": "asset", "fixture": "no-chr"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-triview';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('asset-identity', 'judge', 1, 4, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AI-POS', 'POS', 'DEV', '{"target": "asset", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='asset-identity';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AI-NEG-COSLOW', 'NEG', 'DEV', '{"target": "asset", "fixture": "cos-low"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-identity';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AI-NEG-NOFACE', 'NEG', 'HOLDOUT', '{"target": "asset", "fixture": "no-face-passed"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-identity';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'AI-NEG-VLMWILD', 'NEG', 'DEV', '{"target": "asset", "fixture": "vlm-wild"}', '{"passed": false}' FROM eval_suite WHERE suite_code='asset-identity';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('script-struct', 'judge', 1, 5, '{"judge": "BLOCK_FAIL"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS2-POS', 'POS', 'DEV', '{"target": "script", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='script-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS2-NEG-SEQ', 'NEG', 'DEV', '{"target": "script", "fixture": "scene-no-seq"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS2-NEG-SPEAKER', 'NEG', 'HOLDOUT', '{"target": "script", "fixture": "speaker-outsider"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS2-NEG-STATE', 'NEG', 'DEV', '{"target": "script", "fixture": "state-same"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-struct';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SS2-NEG-HOLDER', 'NEG', 'DEV', '{"target": "script", "fixture": "holder-plain"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-struct';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('script-quality', 'judge', 1, 5, '{"judge": "WARN_REPORT"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ2-POS', 'POS', 'DEV', '{"target": "script", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='script-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ2-NEG-META', 'NEG', 'DEV', '{"target": "script", "fixture": "meta-leak"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ2-NEG-BEATDUP', 'NEG', 'HOLDOUT', '{"target": "script", "fixture": "beat-dup"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ2-NEG-REVEARLY', 'NEG', 'DEV', '{"target": "script", "fixture": "reversal-early"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-quality';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SQ2-NEG-DLGLONG', 'NEG', 'HOLDOUT', '{"target": "script", "fixture": "dlg-long"}', '{"passed": false}' FROM eval_suite WHERE suite_code='script-quality';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('dialogue-fit', 'fit', 1, 4, '{"fit": "LINE_OVERFLOW"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'DF-POS-SHORT', 'POS', 'DEV', '{"target": "fit", "line": "这一剑，替我父亲还给你。"}', '{"lenOk": true, "repaired": false}' FROM eval_suite WHERE suite_code='dialogue-fit';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'DF-POS-PUNCT', 'POS', 'DEV', '{"target": "fit", "line": "玄铁令乃我沈家之物，凭何夺走？今日我必亲手拿回。"}', '{"lenOk": true, "repaired": true}' FROM eval_suite WHERE suite_code='dialogue-fit';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'DF-POS-HARD', 'POS', 'HOLDOUT', '{"target": "fit", "line": "没有任何标点的一句话故意写得非常非常长超过上限"}', '{"lenOk": true, "repaired": true}' FROM eval_suite WHERE suite_code='dialogue-fit';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'DF-POS-KEEP', 'POS', 'DEV', '{"target": "fit", "line": "短句八个字以上，后面还有很多很多余的话要截掉。"}', '{"lenOk": true, "repaired": true, "keep": true}' FROM eval_suite WHERE suite_code='dialogue-fit';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('skills-order', 'assemble', 1, 4, '{"assemble": "HEAD_ORDER"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SO-POS-SB', 'POS', 'DEV', '{"target": "assemble", "taskType": "storyboard"}', '{"head": "shot-one-action", "budgetOk": true}' FROM eval_suite WHERE suite_code='skills-order';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SO-POS-SC', 'POS', 'HOLDOUT', '{"target": "assemble", "taskType": "script"}', '{"head": "dialogue-caption", "budgetOk": true}' FROM eval_suite WHERE suite_code='skills-order';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SO-POS-ASSET', 'POS', 'DEV', '{"target": "assemble", "taskType": "asset", "budgetChars": 16000}', '{"head": "prop-continuity", "budgetOk": true}' FROM eval_suite WHERE suite_code='skills-order';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SO-POS-ASSET2', 'POS', 'DEV', '{"target": "assemble", "taskType": "asset", "budgetChars": 16000}', '{"includes": ["identity-lock", "prop-continuity"], "budgetOk": true}' FROM eval_suite WHERE suite_code='skills-order';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('holdout-mix', 'judge+solver+assemble+tone', 1, 6, '{"mix": "CROSS_FAMILY"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'HM-POS-JUDGE', 'POS', 'HOLDOUT', '{"target": "judge", "fixture": "clean", "n": 5}', '{"passed": true}' FROM eval_suite WHERE suite_code='holdout-mix';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'HM-POS-SOLVER', 'POS', 'HOLDOUT', '{"target": "solver", "targetSec": 97}', '{"sumEq": true, "bounds": true, "step": true}' FROM eval_suite WHERE suite_code='holdout-mix';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'HM-POS-ASM', 'POS', 'HOLDOUT', '{"target": "assemble", "taskType": "script"}', '{"includes": ["dialogue-caption"], "head": "dialogue-caption", "budgetOk": true}' FROM eval_suite WHERE suite_code='holdout-mix';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'HM-NEG-TONE', 'NEG', 'HOLDOUT', '{"target": "tone", "speaker": "@CHR_沈青梧", "line": "今天天气不错，适合出门散步。"}', '{"passed": false}' FROM eval_suite WHERE suite_code='holdout-mix';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'HM-POS-ASSET', 'POS', 'HOLDOUT', '{"target": "asset", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='holdout-mix';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'HM-POS-SCRIPT', 'POS', 'HOLDOUT', '{"target": "script", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='holdout-mix';
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('regression-guard', 'judge+solver+assemble', 1, 6, '{"mix": "BASELINE"}');
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'RG-POS-3', 'POS', 'DEV', '{"target": "judge", "fixture": "clean", "n": 3}', '{"passed": true}' FROM eval_suite WHERE suite_code='regression-guard';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'RG-POS-5', 'POS', 'DEV', '{"target": "judge", "fixture": "clean", "n": 5}', '{"passed": true}' FROM eval_suite WHERE suite_code='regression-guard';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'RG-POS-SOLVER', 'POS', 'DEV', '{"target": "solver", "targetSec": 60}', '{"sumEq": true, "bounds": true, "step": true, "inRange": true}' FROM eval_suite WHERE suite_code='regression-guard';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'RG-POS-ASM', 'POS', 'DEV', '{"target": "assemble", "taskType": "storyboard"}', '{"includes": ["shot-one-action", "camera-motivation", "duration-rhythm"], "head": "shot-one-action", "budgetOk": true, "trimmedNonEmpty": false}' FROM eval_suite WHERE suite_code='regression-guard';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'RG-POS-SCRIPT', 'POS', 'HOLDOUT', '{"target": "script", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='regression-guard';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'RG-POS-ASSET', 'POS', 'HOLDOUT', '{"target": "asset", "fixture": "clean"}', '{"passed": true}' FROM eval_suite WHERE suite_code='regression-guard';
UPDATE eval_case SET input_json='{"target": "assemble", "taskType": "asset", "budgetChars": 16000}', expect_json='{"head": "prop-continuity", "budgetOk": true}' WHERE case_code='AB-POS-ASSET';
UPDATE eval_case SET input_json='{"target": "assemble", "taskType": "asset", "budgetChars": 16000}', expect_json='{"head": "prop-continuity", "budgetOk": true}' WHERE case_code='SO-POS-ASSET';
UPDATE eval_case SET input_json='{"target": "assemble", "taskType": "asset", "budgetChars": 16000}', expect_json='{"includes": ["identity-lock", "prop-continuity"], "budgetOk": true}' WHERE case_code='SO-POS-ASSET2';
UPDATE eval_case SET input_json='{"target": "assemble", "taskType": "storyboard", "budgetChars": 900}', expect_json='{"budgetOk": true, "trimmedNonEmpty": true}' WHERE case_code='AT-NEG-300';
UPDATE eval_case SET input_json='{"target": "assemble", "taskType": "storyboard", "budgetChars": 1100}', expect_json='{"budgetOk": true, "trimmedNonEmpty": true}' WHERE case_code='AT-NEG-100';
UPDATE eval_case SET input_json='{"target": "solver", "targetSec": 97}', expect_json='{"sumEq": true, "bounds": true, "step": true}' WHERE case_code='SB-POS-120';

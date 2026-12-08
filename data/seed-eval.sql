-- R6-1 评测种子：1 套 14 条（POS 8 / NEG 6；DEV 10 / HOLDOUT 4）。
-- input/expect 为 JSON 字符串；fixture 由 agent_runtime.evalops 确定性构建（同种子同输出）。
INSERT OR IGNORE INTO eval_suite (suite_code, agent_name, version, case_count, error_taxonomy)
VALUES ('manju-core', 'judge+solver+assemble+tone', 1, 14,
        '{"judge":"BLOCK_FAIL","solver":"CONSTRAINT_VIOLATION","assemble":"BUDGET_OVERFLOW","tone":"VOICE_MISMATCH"}');

INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'JUDGE-POS-DEV', 'POS', 'DEV',
       '{"target":"judge","fixture":"clean","n":3}', '{"passed":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'JUDGE-NEG-MULTIACTION', 'NEG', 'DEV',
       '{"target":"judge","fixture":"multi-action"}', '{"passed":false}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'JUDGE-NEG-PROPTELEPORT', 'NEG', 'DEV',
       '{"target":"judge","fixture":"prop-teleport"}', '{"passed":false}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'JUDGE-POS-HOLDOUT', 'POS', 'HOLDOUT',
       '{"target":"judge","fixture":"clean","n":5}', '{"passed":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'JUDGE-NEG-CAMENUM', 'NEG', 'HOLDOUT',
       '{"target":"judge","fixture":"camera-enum"}', '{"passed":false}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SOLVER-POS-24S', 'POS', 'DEV',
       '{"target":"solver","targetSec":24}', '{"sumEq":true,"bounds":true,"step":true,"inRange":false}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SOLVER-POS-60S', 'POS', 'DEV',
       '{"target":"solver","targetSec":60}', '{"sumEq":true,"bounds":true,"step":true,"inRange":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SOLVER-NEG-10S', 'NEG', 'DEV',
       '{"target":"solver","targetSec":10}', '{"error":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'SOLVER-POS-97S', 'POS', 'HOLDOUT',
       '{"target":"solver","targetSec":97}', '{"sumEq":true,"bounds":true,"step":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ASSEMBLE-POS-STORYBOARD', 'POS', 'DEV',
       '{"target":"assemble","taskType":"storyboard"}',
       '{"includes":["shot-one-action","camera-motivation","duration-rhythm"],"head":"shot-one-action","budgetOk":true,"trimmedNonEmpty":false}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ASSEMBLE-NEG-TINYBUDGET', 'NEG', 'DEV',
       '{"target":"assemble","taskType":"storyboard","budgetChars":600}',
       '{"head":"shot-one-action","budgetOk":true,"trimmedNonEmpty":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'ASSEMBLE-POS-SCRIPT', 'POS', 'HOLDOUT',
       '{"target":"assemble","taskType":"script"}',
       '{"includes":["dialogue-caption"],"head":"dialogue-caption","budgetOk":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'TONE-POS-DEV', 'POS', 'DEV',
       '{"target":"tone","speaker":"@CHR_沈青梧","line":"沈青梧冷笑：这一剑，替我父亲还给你。"}', '{"passed":true}' FROM eval_suite WHERE suite_code='manju-core';
INSERT OR IGNORE INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json)
SELECT id, 'TONE-NEG-HOLDOUT', 'NEG', 'HOLDOUT',
       '{"target":"tone","speaker":"@CHR_沈青梧","line":"今天天气不错，适合出门散步。"}', '{"passed":false}' FROM eval_suite WHERE suite_code='manju-core';
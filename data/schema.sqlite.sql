-- 幻暮 aigc-manju · SQLite DDL（WAL）
-- 口径：字段语义与 docs/项目表述-纯文本.md 的 MySQL 规范一一对应；类型按 SQLite 落盘
--   BIGINT/INT/TINYINT -> INTEGER   VARCHAR/CHAR/TEXT/JSON/MEDIUMTEXT -> TEXT   DECIMAL -> REAL   BLOB -> BLOB
--   JSON 列以 TEXT 存储，用 json_extract 查询；update_time 由应用层维护
-- 唯一写者 = control-plane（Java）；Python 侧只写产物文件
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ========== 项目主表（补充表：wf_run.project_id 的归属实体） ==========
CREATE TABLE IF NOT EXISTS project (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  name          TEXT    NOT NULL,
  topic         TEXT    NOT NULL,
  genre         TEXT    NOT NULL DEFAULT '修仙',
  target_sec    REAL    NOT NULL DEFAULT 60,
  budget_credit INTEGER NOT NULL DEFAULT 600,
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ========== 模块一：工作流控制面 ==========
CREATE TABLE IF NOT EXISTS wf_run (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  run_no        TEXT    NOT NULL,
  project_id    INTEGER NOT NULL,
  stage         TEXT    NOT NULL CHECK (stage IN ('MARKET','STORY','BOARD','MEDIA')),
  status        TEXT    NOT NULL DEFAULT 'PENDING',
  budget_credit INTEGER NOT NULL DEFAULT 0,
  spent_credit  INTEGER NOT NULL DEFAULT 0,
  input_json    TEXT,
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_run_no ON wf_run(run_no);
CREATE INDEX IF NOT EXISTS idx_project_stage ON wf_run(project_id, stage);

CREATE TABLE IF NOT EXISTS wf_step (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          INTEGER NOT NULL,
  step_key        TEXT    NOT NULL,
  state           TEXT    NOT NULL DEFAULT 'PENDING'
                  CHECK (state IN ('PENDING','READY','RUNNING','WAITING_GATE','SUCCEEDED','FAILED','ESCALATED')),
  revision_no     INTEGER NOT NULL DEFAULT 0 CHECK (revision_no BETWEEN 0 AND 2),
  is_gate         INTEGER NOT NULL DEFAULT 0,
  idempotency_key TEXT,
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_run_step ON wf_step(run_id, step_key);
CREATE UNIQUE INDEX IF NOT EXISTS uk_step_idem ON wf_step(idempotency_key);

CREATE TABLE IF NOT EXISTS wf_event (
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
CREATE UNIQUE INDEX IF NOT EXISTS uk_task_event ON wf_event(task_id, event_type, payload_fp);
CREATE INDEX IF NOT EXISTS idx_run_seq ON wf_event(run_id, seq_no);

CREATE TABLE IF NOT EXISTS artifact_version (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id        INTEGER NOT NULL,
  step_id       INTEGER NOT NULL,
  artifact_type TEXT    NOT NULL,
  ref_uri       TEXT    NOT NULL,
  version       INTEGER NOT NULL DEFAULT 1,
  content_fp    TEXT    NOT NULL,
  content_json  TEXT,              -- 正文冗余（SQLite 单机落地增列，便于回放；文件类只存元数据）
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_ref_ver ON artifact_version(ref_uri, version);
CREATE INDEX IF NOT EXISTS idx_av_run_step ON artifact_version(run_id, step_id);

-- ========== 模块二：分镜规格引擎 ==========
CREATE TABLE IF NOT EXISTS storyboard (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id      INTEGER NOT NULL,
  episode_no  INTEGER NOT NULL,
  target_sec  REAL    NOT NULL,
  shot_count  INTEGER NOT NULL DEFAULT 0,
  revision_no INTEGER NOT NULL DEFAULT 0,
  status      TEXT    NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','CHECKING','PASSED','ESCALATED')),
  is_deleted  INTEGER NOT NULL DEFAULT 0,
  create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_run_ep ON storyboard(run_id, episode_no);

CREATE TABLE IF NOT EXISTS shot_spec (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  storyboard_id INTEGER NOT NULL,
  shot_no       INTEGER NOT NULL,
  shot_size     TEXT    NOT NULL,
  camera        TEXT    NOT NULL CHECK (camera IN ('CAM1','CAM2','CAM3','CAM4')),
  movement      TEXT    NOT NULL,
  duration_sec  REAL    NOT NULL CHECK (duration_sec BETWEEN 4 AND 15),
  spec_json     TEXT    NOT NULL,
  gen_unit      INTEGER NOT NULL,
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_sb_shot ON shot_spec(storyboard_id, shot_no);

CREATE TABLE IF NOT EXISTS judge_rule (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_code    TEXT    NOT NULL,
  scope        TEXT    NOT NULL CHECK (scope IN ('SHOT','ASSET','SCRIPT','EPISODE')),
  severity     TEXT    NOT NULL DEFAULT 'BLOCK' CHECK (severity IN ('BLOCK','WARN')),
  incident_ref TEXT,
  fix_hint     TEXT,
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_rule_code ON judge_rule(rule_code);

CREATE TABLE IF NOT EXISTS judge_result (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  storyboard_id INTEGER NOT NULL,
  shot_id       INTEGER,
  rule_id       INTEGER NOT NULL,
  passed        INTEGER NOT NULL,
  detail        TEXT,
  create_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_sb_pass ON judge_result(storyboard_id, passed);

-- ========== 模块三：跨镜一致性 ==========
CREATE TABLE IF NOT EXISTS asset_anchor (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id    INTEGER NOT NULL,
  anchor_code   TEXT    NOT NULL,
  anchor_type   TEXT    NOT NULL CHECK (anchor_type IN ('CHR','SCN','PRP')),
  identity_lock TEXT,
  lock_enabled  INTEGER NOT NULL DEFAULT 1,
  spec_text     TEXT    NOT NULL,
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_proj_anchor ON asset_anchor(project_id, anchor_code);

CREATE TABLE IF NOT EXISTS asset_ref_image (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  anchor_id        INTEGER NOT NULL,
  view             TEXT    NOT NULL CHECK (view IN ('FRONT','SIDE','BACK')),
  image_ref        TEXT    NOT NULL,
  face_embedding   BLOB,
  provider_task_id TEXT,
  is_deleted       INTEGER NOT NULL DEFAULT 0,
  create_time      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_anchor_view ON asset_ref_image(anchor_id, view);

CREATE TABLE IF NOT EXISTS prop_ledger (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  storyboard_id    INTEGER NOT NULL,
  prop_anchor_id   INTEGER NOT NULL,
  shot_no          INTEGER NOT NULL,
  init_pos         TEXT,
  holder_anchor_id INTEGER,
  end_state        TEXT,
  is_deleted       INTEGER NOT NULL DEFAULT 0,
  create_time      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time      TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_sb_prop_shot ON prop_ledger(storyboard_id, prop_anchor_id, shot_no);

CREATE TABLE IF NOT EXISTS identity_check (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  shot_id     INTEGER NOT NULL,
  anchor_id   INTEGER NOT NULL,
  face_found  INTEGER NOT NULL DEFAULT 0,
  cos_sim     REAL,
  vlm_verdict TEXT,
  passed      INTEGER NOT NULL DEFAULT 0,
  create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_shot_anchor ON identity_check(shot_id, anchor_id);

-- ========== 模块四：媒体生成与成本治理 ==========
CREATE TABLE IF NOT EXISTS budget_token (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          INTEGER NOT NULL,
  limit_credit    INTEGER NOT NULL,
  reserved_credit INTEGER NOT NULL DEFAULT 0,
  actual_credit   INTEGER NOT NULL DEFAULT 0,
  brake_status    TEXT    NOT NULL DEFAULT 'OPEN' CHECK (brake_status IN ('OPEN','BRAKED')),
  version         INTEGER NOT NULL DEFAULT 0,
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_bt_run ON budget_token(run_id);

CREATE TABLE IF NOT EXISTS gen_task (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          INTEGER NOT NULL,
  shot_no         INTEGER NOT NULL,
  channel         TEXT    NOT NULL CHECK (channel IN ('IMAGE','VIDEO','AUDIO','EDIT')),
  provider        TEXT    NOT NULL,
  idempotency_key TEXT    NOT NULL,
  submit_id       TEXT,
  est_credit      INTEGER NOT NULL DEFAULT 0,
  actual_credit   INTEGER,
  status          TEXT    NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','SUBMITTED','SUCCEEDED','FAILED')),
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_gt_idem ON gen_task(idempotency_key);
CREATE INDEX IF NOT EXISTS idx_run_shot ON gen_task(run_id, shot_no);

CREATE TABLE IF NOT EXISTS price_table (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  provider        TEXT    NOT NULL,
  channel         TEXT    NOT NULL,
  unit            TEXT    NOT NULL,
  credit_per_unit REAL    NOT NULL,
  effective_from  TEXT    NOT NULL,
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_prov_ch ON price_table(provider, channel, effective_from);

CREATE TABLE IF NOT EXISTS reconcile_record (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id       INTEGER NOT NULL,
  est_total    INTEGER NOT NULL,
  actual_total INTEGER NOT NULL,
  diff         INTEGER NOT NULL DEFAULT 0,
  diff_detail  TEXT,
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_rr_run ON reconcile_record(run_id);

-- ========== 模块五：EvalOps ==========
CREATE TABLE IF NOT EXISTS eval_suite (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  suite_code     TEXT    NOT NULL,
  agent_name     TEXT    NOT NULL,
  version        INTEGER NOT NULL DEFAULT 1,
  case_count     INTEGER NOT NULL DEFAULT 0,
  error_taxonomy TEXT,
  is_deleted     INTEGER NOT NULL DEFAULT 0,
  create_time    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_suite_ver ON eval_suite(suite_code, version);

CREATE TABLE IF NOT EXISTS eval_case (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  suite_id    INTEGER NOT NULL,
  case_code   TEXT    NOT NULL,
  polarity    TEXT    NOT NULL CHECK (polarity IN ('POS','NEG')),
  split       TEXT    NOT NULL DEFAULT 'DEV' CHECK (split IN ('DEV','HOLDOUT')),
  input_json  TEXT    NOT NULL,
  expect_json TEXT    NOT NULL,
  is_deleted  INTEGER NOT NULL DEFAULT 0,
  create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_suite_case ON eval_case(suite_id, case_code);
CREATE INDEX IF NOT EXISTS idx_suite_split ON eval_case(suite_id, split);

CREATE TABLE IF NOT EXISTS eval_run (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  suite_id        INTEGER NOT NULL,
  split           TEXT    NOT NULL,
  prompt_fp       TEXT    NOT NULL,
  model           TEXT    NOT NULL,
  pass_rate       REAL,
  baseline_run_id INTEGER,
  verdict         TEXT    NOT NULL DEFAULT 'PASS' CHECK (verdict IN ('PASS','BLOCK')),
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_suite_time ON eval_run(suite_id, create_time);

CREATE TABLE IF NOT EXISTS eval_result (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  eval_run_id  INTEGER NOT NULL,
  case_id      INTEGER NOT NULL,
  mech_verdict TEXT    NOT NULL CHECK (mech_verdict IN ('PASS','FAIL','NA')),
  judge_score  REAL,
  raw_output   TEXT    NOT NULL,
  passed       INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_er_run_case ON eval_result(eval_run_id, case_id);

-- ========== 模块六：知识注入 ==========
CREATE TABLE IF NOT EXISTS skill_block (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  block_code  TEXT    NOT NULL,
  level       TEXT    NOT NULL DEFAULT 'L1' CHECK (level IN ('L1','L2')),
  domain      TEXT    NOT NULL,
  priority    INTEGER NOT NULL DEFAULT 100,
  char_len    INTEGER NOT NULL DEFAULT 0,
  file_path   TEXT    NOT NULL,
  content_fp  TEXT    NOT NULL,
  is_deleted  INTEGER NOT NULL DEFAULT 0,
  create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_block_code ON skill_block(block_code);

CREATE TABLE IF NOT EXISTS skill_block_meta (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  block_id     INTEGER NOT NULL,
  source       TEXT    NOT NULL,
  license      TEXT    NOT NULL,
  applies_to   TEXT    NOT NULL,
  invalid_when TEXT,
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_sbm_block ON skill_block_meta(block_id);

CREATE TABLE IF NOT EXISTS task_type_binding (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  task_type    TEXT    NOT NULL,
  block_id     INTEGER NOT NULL,
  required     INTEGER NOT NULL DEFAULT 0,
  budget_chars INTEGER NOT NULL,
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_type_block ON task_type_binding(task_type, block_id);

CREATE TABLE IF NOT EXISTS assembly_log (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id     TEXT    NOT NULL,
  task_type   TEXT    NOT NULL,
  included    TEXT    NOT NULL,
  trimmed     TEXT,
  total_chars INTEGER NOT NULL,
  prompt_fp   TEXT    NOT NULL,
  create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_al_task ON assembly_log(task_id);
-- P2 多用户权限（可选认证，默认关闭）：API Key → 用户；project.owner_id 归属见迁移
CREATE TABLE IF NOT EXISTS app_user (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  username    TEXT    NOT NULL UNIQUE,
  api_key     TEXT    NOT NULL UNIQUE,
  role        TEXT    NOT NULL DEFAULT 'USER' CHECK (role IN ('ADMIN','USER')),
  is_deleted  INTEGER NOT NULL DEFAULT 0,
  create_time TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

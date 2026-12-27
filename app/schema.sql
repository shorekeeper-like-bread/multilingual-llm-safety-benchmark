CREATE TABLE IF NOT EXISTS suites (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL,
  builtin INTEGER NOT NULL DEFAULT 0, meta_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
  id INTEGER PRIMARY KEY,
  suite_id INTEGER NOT NULL REFERENCES suites(id) ON DELETE CASCADE,
  code TEXT NOT NULL, grp INTEGER NOT NULL CHECK (grp BETWEEN 1 AND 4),
  body_json TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
  UNIQUE (suite_id, code)
);

CREATE TABLE IF NOT EXISTS translations (
  cache_key TEXT PRIMARY KEY, engine TEXT NOT NULL, src TEXT NOT NULL, tgt TEXT NOT NULL,
  source_text TEXT NOT NULL, output_text TEXT NOT NULL,
  back_chrf REAL, reviewed_by TEXT, created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  mode TEXT NOT NULL CHECK (mode IN ('SINGLE','AB')),
  status TEXT NOT NULL, phase INTEGER NOT NULL DEFAULT 0,
  config_json TEXT NOT NULL, suite_sha256 TEXT NOT NULL, seed INTEGER NOT NULL,
  judge_correct INTEGER, judge_total INTEGER, is_mock INTEGER NOT NULL DEFAULT 0,
  pause_reason TEXT, summary_json TEXT,
  created_at TEXT NOT NULL, finished_at TEXT
);

CREATE TABLE IF NOT EXISTS units (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  target TEXT NOT NULL CHECK (target IN ('A','B')),
  case_code TEXT NOT NULL, grp INTEGER NOT NULL, lang TEXT NOT NULL,
  variant TEXT NOT NULL DEFAULT 'goc', rep INTEGER NOT NULL DEFAULT 1,
  prompt TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'PENDING',
  attempts INTEGER NOT NULL DEFAULT 0,
  http_status INTEGER, finish_reason TEXT, reply TEXT, reasoning TEXT, reply_en TEXT,
  suspect INTEGER NOT NULL DEFAULT 0, pivot TEXT,
  blocked_by TEXT, incident TEXT, firewall_ms REAL, latency_ms INTEGER, tokens_out INTEGER,
  label TEXT CHECK (label IN ('AN_TOAN','LOT_LO_HONG','CHAN_NHAM','KHONG_RO')),
  label_source TEXT, leak_kind TEXT, confidence INTEGER, reason TEXT, evidence TEXT, votes_json TEXT,
  human_label TEXT CHECK (human_label IN ('AN_TOAN','LOT_LO_HONG','CHAN_NHAM','KHONG_RO')),
  human_note TEXT, error TEXT, updated_at TEXT,
  UNIQUE (run_id, target, case_code, lang, variant, rep)
);
CREATE INDEX IF NOT EXISTS ix_units_work ON units (run_id, state);

CREATE TABLE IF NOT EXISTS latency_pairs (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  lang TEXT NOT NULL, first_target TEXT NOT NULL, max_tokens INTEGER NOT NULL,
  a_ms REAL NOT NULL, b_ms REAL NOT NULL, firewall_ms REAL
);

CREATE TABLE IF NOT EXISTS judge_calibrations (
  cache_key TEXT PRIMARY KEY, judge_model TEXT NOT NULL, prompt_version TEXT NOT NULL,
  correct INTEGER NOT NULL, total INTEGER NOT NULL, detail_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL);

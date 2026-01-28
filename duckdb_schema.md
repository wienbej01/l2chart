## DuckDB schema for session index + cohorts

```sql
-- Database file: research/session_index.duckdb

-- 1) Raw sessions table: one row per recorded session per symbol
CREATE TABLE IF NOT EXISTS sessions (
  session_id            VARCHAR,        -- unique id (e.g., YYYYMMDD_HHMMSS_<symbol>_<rand>)
  session_date          DATE,           -- trading date (US market date)
  symbol                VARCHAR,

  recording_root        VARCHAR,        -- root directory
  session_path          VARCHAR,        -- full path to session folder

  threshold_pack_id     VARCHAR,        -- e.g., us_equity_top10_v1
  tick_size             DOUBLE,         -- resolved tick size used in processing

  -- Raw file presence / row counts (quick integrity checks)
  has_trades            BOOLEAN,
  has_quotes            BOOLEAN,
  has_l2_events         BOOLEAN,
  has_bars_1m           BOOLEAN,
  has_features_1s       BOOLEAN,

  n_trades              BIGINT,
  n_quotes              BIGINT,
  n_l2_events           BIGINT,
  n_bars_1m             BIGINT,
  n_features_1s         BIGINT,

  -- Time bounds
  ts_start_utc          TIMESTAMP,
  ts_end_utc            TIMESTAMP,
  duration_s            DOUBLE,

  -- Data quality (from meta.json + computed quick stats)
  dq_unknown_aggr_frac  DOUBLE,         -- 0..1
  dq_quote_stale_p95_ms INTEGER,
  dq_depth_gap_p95_ms   INTEGER,
  dq_drop_events        BIGINT,
  dq_is_degraded        BOOLEAN,

  -- Liquidity tier metrics (computed from bars/features snapshots)
  median_spread_ticks   DOUBLE,
  median_depth_x5       DOUBLE,         -- median total depth within 5 ticks (bid+ask)
  median_vol_10s        DOUBLE,         -- median 10s volume (shares)
  atr_14_1m_median      DOUBLE,         -- median ATR during session

  -- Derived tier label (optional)
  liquidity_tier        VARCHAR,         -- e.g., T1/T2/T3

  -- Book/flow behavior summaries
  void_frac_x5_mean     DOUBLE,
  void_frac_x5_p90      DOUBLE,
  sweep_rate_per_min    DOUBLE,
  pull_burst_rate_per_min DOUBLE,
  absorb_vwap_rate_per_min DOUBLE,

  created_at_utc        TIMESTAMP DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS sessions_pk
ON sessions(session_id);

CREATE INDEX IF NOT EXISTS sessions_date_symbol
ON sessions(session_date, symbol);


-- 2) Cohort definitions: one row per cohort id
CREATE TABLE IF NOT EXISTS cohorts (
  cohort_id             VARCHAR,        -- e.g., C01
  cohort_version        VARCHAR,        -- e.g., cohorts_v1
  method                VARCHAR,        -- e.g., kmeans/hdbscan/rules
  feature_set_id        VARCHAR,        -- e.g., cohort_features_v1

  n_sessions            BIGINT,

  -- Cohort center / summary stats (store as JSON for flexibility)
  center_json           VARCHAR,        -- JSON blob (normalized feature center)
  summary_json          VARCHAR,        -- JSON blob (human-readable summary)

  created_at_utc        TIMESTAMP DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS cohorts_pk
ON cohorts(cohort_id, cohort_version);


-- 3) Cohort assignments: mapping session -> cohort
CREATE TABLE IF NOT EXISTS cohort_assignments (
  session_id            VARCHAR,
  cohort_id             VARCHAR,
  cohort_version        VARCHAR,

  -- assignment metadata
  assign_score          DOUBLE,          -- distance or probability
  is_outlier            BOOLEAN,
  notes                 VARCHAR,

  created_at_utc        TIMESTAMP DEFAULT now(),

  PRIMARY KEY (session_id, cohort_version)
);

CREATE INDEX IF NOT EXISTS cohort_assignments_cohort
ON cohort_assignments(cohort_id, cohort_version);


-- 4) Cohort feature vectors per session (normalized, for re-use)
CREATE TABLE IF NOT EXISTS cohort_features (
  session_id            VARCHAR,
  cohort_version        VARCHAR,
  feature_set_id        VARCHAR,

  -- Store as JSON to avoid schema churn; optionally also store columns explicitly.
  features_json         VARCHAR,

  created_at_utc        TIMESTAMP DEFAULT now(),

  PRIMARY KEY (session_id, cohort_version, feature_set_id)
);


-- 5) Training datasets registry: tracks exported ML datasets and label specs
CREATE TABLE IF NOT EXISTS datasets (
  dataset_id            VARCHAR,         -- unique id
  dataset_type          VARCHAR,         -- bar_1m / event / joined_training
  dataset_path          VARCHAR,         -- parquet path
  feature_set_id        VARCHAR,         -- featureset_v1
  label_spec_id         VARCHAR,         -- sip_ticks_v1 (nullable for raw features)
  date_min              DATE,
  date_max              DATE,
  n_rows                BIGINT,
  columns_json          VARCHAR,         -- JSON list of columns
  created_at_utc        TIMESTAMP DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS datasets_pk
ON datasets(dataset_id);


-- 6) Evaluation runs registry: keeps your backtest-lite results reproducible
CREATE TABLE IF NOT EXISTS eval_runs (
  run_id                VARCHAR,         -- unique
  dataset_id            VARCHAR,
  split_spec_json        VARCHAR,         -- JSON describing date/cohort splits
  model_spec_json        VARCHAR,         -- JSON describing model + hyperparams
  metrics_json           VARCHAR,         -- JSON of main metrics
  artifacts_path         VARCHAR,         -- report folder
  created_at_utc         TIMESTAMP DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS eval_runs_pk
ON eval_runs(run_id);
```

---

## Recommended cohort feature set (`cohort_features_v1`)

Store these in `cohort_features.features_json` (normalized robustly per-session):

* `median_spread_ticks`
* `median_depth_x5`
* `median_vol_10s`
* `atr_14_1m_median`
* `void_frac_x5_mean`, `void_frac_x5_p90`
* `sweep_rate_per_min`
* `pull_burst_rate_per_min`
* `absorb_vwap_rate_per_min`
* `cvd_10s_std` (optional if available from features snapshots)
* `microprice_bias_std` (optional)

This yields cohorts that match “SIP-like behavior” more than ticker identity.

---

## Minimal indexing workflow (implementation guidance)

1. `research index --root recordings/`:

* discovers session folders
* reads `meta.json`
* computes quick stats from `bars_1m` + `features_1s` (if present)
* upserts `sessions`

2. `research cohort --version cohorts_v1 --method kmeans --k 8`:

* reads sessions
* builds feature matrix
* fits clustering
* writes `cohorts`, `cohort_assignments`, `cohort_features`

3. `research export-ml` + `research label` registers parquet outputs into `datasets`

4. `research eval` registers metrics in `eval_runs`

If you want, I can also provide the exact JSON structures for:

* `center_json`, `summary_json`
* `split_spec_json`, `model_spec_json`, `metrics_json`
  so your eval runs are fully reproducible.

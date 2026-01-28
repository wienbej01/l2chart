## `featureset_v1` exact column list

### Bar-aligned dataset: `ml/bar_1m_features.parquet`

**Primary key**

* `ts_bar_end` (UTC ns)
* `symbol` (string)
* `session_date` (YYYY-MM-DD)

**Market structure / price**

* `o`, `h`, `l`, `c` (float)
* `v` (int)
* `ret_1m` (float)  — log or simple, pick one and stay consistent
* `range_1m` (float) — `h-l`
* `body_1m` (float) — `c-o`
* `atr_14_1m` (float) — ATR(14) on 1m bars (computed from your own bars)

**VWAP + key level distances (ticks + normalized)**

* `vwap` (float)
* `tick_size` (float)
* `spread_mid_ticks` (float) — at bar end
* `dist_to_vwap_ticks` (float) — `(c - vwap)/tick`
* `dist_to_pdh_ticks` (float|null)
* `dist_to_pdl_ticks` (float|null)
* `pdh` (float|null)
* `pdl` (float|null)

**Top-of-book (bar end)**

* `bid_px`, `bid_sz`, `ask_px`, `ask_sz` (float/int)
* `mid_px` (float)
* `microprice` (float)
* `microprice_bias_ticks` (float) — `(microprice-mid)/tick`
* `inside_imbalance` (float) — `(bid_sz-ask_sz)/(bid_sz+ask_sz)` (0 if denom=0)

**Depth-to-X (bar end)**
For X ∈ {2,5,10}:

* `depth_bid_x2`, `depth_ask_x2` (int)
* `depth_bid_x5`, `depth_ask_x5` (int)
* `depth_bid_x10`, `depth_ask_x10` (int)
* `depth_imb_x2`, `depth_imb_x5`, `depth_imb_x10` (float) — `(bid-ask)/(bid+ask)`

**Void / travel**
For X ∈ {2,5,10}:

* `void_frac_x2`, `void_frac_x5`, `void_frac_x10` (float) — fraction of bins with size < `void_min_sz`
* `depth_total_x2`, `depth_total_x5`, `depth_total_x10` (int)

**Order flow**

* `cvd_10s` (int) — CVD at bar end, last 10s window
* `cvd_30s` (int)
* `cvd_10s_norm` (float) — `cvd_10s / max(1, vol_10s)`
* `cvd_30s_norm` (float)
* `vol_10s` (int) — total trade size in last 10s at bar end
* `vol_30s` (int)

**Sweeps**

* `sweep_cnt_1m` (int) — count in this bar
* `sweep_buy_cnt_1m` (int)
* `sweep_sell_cnt_1m` (int)
* `sweep_max_run_ticks_1m` (int) — max contiguous travel in ticks during sweep-like bursts

**Key-level interactions (aggregated over bar)**

* `vwap_zone_touch_cnt_1m` (int)
* `absorption_score_vwap_max_1m` (float)
* `absorption_score_vwap_last` (float) — at bar end snapshot
* `pull_ratio_near_touch_max_1m` (float)
* `pull_removed_shares_max_1m` (int)
* `refill_cnt_vwap_1m` (int)

**Data quality flags (bar end / bar aggregate)**

* `dq_quote_stale_ms` (int)
* `dq_depth_gap_ms` (int)
* `dq_unknown_aggr_frac_1m` (float)
* `dq_is_degraded` (bool)

---

### Event-aligned dataset: `ml/event_features.parquet`

**Primary key**

* `ts_event` (UTC ns)
* `symbol`
* `session_date`

**Event identity**

* `event_type` (string) one of:

  * `SWEEP`
  * `PULL_BURST`
  * `ABSORB_CROSS`
  * `VWAP_TOUCH`
  * `PDH_TOUCH`
  * `PDL_TOUCH`
* `event_side` (string|null): `BUY`/`SELL`/`NA`
* `event_level_px` (float|null) — e.g., VWAP/PDH/PDL/nearest level
* `event_level_kind` (string|null): `VWAP`/`PDH`/`PDL`/`NEAR_TOUCH`
* `event_strength` (float|null) — standardized score (e.g., z-score within session)

**Snapshot features (same naming as bar set where applicable; at event timestamp)**

* `tick_size`, `bid_px`, `bid_sz`, `ask_px`, `ask_sz`, `mid_px`
* `spread_mid_ticks`, `microprice`, `microprice_bias_ticks`, `inside_imbalance`
* `depth_bid_x2`, `depth_ask_x2`, `depth_imb_x2`, `void_frac_x2`, `depth_total_x2`
* `depth_bid_x5`, `depth_ask_x5`, `depth_imb_x5`, `void_frac_x5`, `depth_total_x5`
* `depth_bid_x10`, `depth_ask_x10`, `depth_imb_x10`, `void_frac_x10`, `depth_total_x10`
* `cvd_10s`, `cvd_30s`, `cvd_10s_norm`, `cvd_30s_norm`, `vol_10s`, `vol_30s`
* `vwap`, `dist_to_vwap_ticks`, `pdh`, `pdl`, `dist_to_pdh_ticks`, `dist_to_pdl_ticks`
* `absorption_score_vwap_last` (float)
* `pull_ratio_last` (float)
* `pull_removed_shares_last` (int)
* `refill_cnt_vwap_last` (int)
* `dq_is_degraded` (bool)

**Optional convenience join keys**

* `ts_bar_end_nearest` (UTC ns) — nearest 1m bar end (for joining)

---

## Default `label_spec.yaml` (SIP scalps, ticks-based barriers)

```yaml
label_spec_id: sip_ticks_v1
timezone: "UTC"

# Alignment
primary_timeframe: "1m"
event_timeframes_s: [10, 30, 60]

# Price definition used for labels
price_ref: "mid"     # mid is less noisy than last; use "last" only if you must
tick_mode: true      # barriers in ticks
tick_size_source: "contract_or_config"

# Triple-barrier (bar-aligned labels)
triple_barrier:
  horizons_s: [30, 60, 300]     # 30s, 60s, 5m
  barrier_ticks:
    pt: [6, 10, 18]             # profit-take ticks per horizon
    sl: [4, 7, 12]              # stop-loss ticks per horizon
  min_move_ticks_for_label: 2   # else neutral (reduces noise)
  neutral_if_no_hit: true       # if neither barrier hit, label by sign at horizon (optional below)
  no_hit_fallback:
    mode: "sign_at_horizon"     # {sign_at_horizon, neutral}
    neutral_band_ticks: 2       # if |ret| < band => neutral
  output_fields:
    - tb_label_h30
    - tb_t_hit_h30
    - tb_ret_h30_ticks
    - tb_label_h60
    - tb_t_hit_h60
    - tb_ret_h60_ticks
    - tb_label_h300
    - tb_t_hit_h300
    - tb_ret_h300_ticks

# Event-forward return labels (event-aligned)
forward_returns:
  horizons_s: [10, 30, 60]
  outputs:
    - fwd_ret_10s_ticks
    - fwd_ret_30s_ticks
    - fwd_ret_60s_ticks
    - mfe_10s_ticks
    - mae_10s_ticks
    - mfe_30s_ticks
    - mae_30s_ticks
    - mfe_60s_ticks
    - mae_60s_ticks

# Event outcome labels (binary)
event_outcomes:
  did_sweep_next_10s:
    horizon_s: 10
    sweep_def:
      min_travel_ticks: 4
      max_time_ms: 500
      min_aggr_shares: 1200
  did_cross_vwap_next_60s:
    horizon_s: 60
    cross_def:
      zone_ticks: 1
      require_close_outside_zone: true

# Execution pain proxies (research-only)
execution_pain:
  horizons_s: [1, 3]
  outputs:
    - slippage_mid_1s_ticks
    - slippage_mid_3s_ticks

# Data quality gating (labels can be masked)
quality_gates:
  drop_if_degraded: true
  degraded_rules:
    max_quote_stale_ms: 750
    max_depth_gap_ms: 1000
    max_unknown_aggr_frac: 0.35

# Splits guidance (for eval harness)
split_guidance:
  split_unit: "date"
  min_sessions_train: 20
  min_sessions_test: 5
  optional:
    cohort_holdout: true
    leave_one_symbol_out: true
```

### Notes (implementation-level, but important)

* Those tick barriers are sane starting points for liquid SIP names; they should later be **tiered** by liquidity (median spread + depth-to-5t + 10s volume).
* Use **mid price** for labels to reduce micro-noise and IB last-print quirks; keep `last` available as a toggle.


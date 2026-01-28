"""Feature engine for near-touch L2 derivatives."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from statistics import median
from typing import Any, Iterable

from l2viz.core.config import AppConfig
from l2viz.core.schemas import DepthUpdate, FeatureSlice, Quote, Trade
from l2viz.engine.book import L2BookTop10
from l2viz.engine.features.cvd import CvdTracker
from l2viz.engine.features.depth_metrics import compute_depth_metrics
from l2viz.engine.features.microprice import compute_microprice
from l2viz.engine.features.sweeps import SweepDetector, SweepEvent
from l2viz.engine.key_levels import KeyLevelTracker, PolygonKeyLevelProvider
from l2viz.engine.vwap import VwapCalculator


@dataclass
class _RollingMedian:
    window_s: float
    max_samples: int = 2000
    _values: deque[tuple[float, float]] = field(default_factory=deque)

    def add(self, ts: float, value: float) -> None:
        self._values.append((ts, value))
        self._trim(ts)
        if len(self._values) > self.max_samples:
            self._values.popleft()

    def value(self) -> float | None:
        if not self._values:
            return None
        return float(median(val for _ts, val in self._values))

    def _trim(self, ts: float) -> None:
        cutoff = ts - self.window_s
        while self._values and self._values[0][0] < cutoff:
            self._values.popleft()


@dataclass
class _SymbolState:
    book: L2BookTop10
    quote: Quote | None
    vwap: float | None
    cvd: CvdTracker
    sweeps: SweepDetector
    depth_median_x5: _RollingMedian
    queue_shift_ewma: float | None
    last_emit_ts: float | None
    last_sweep: SweepEvent | None
    key_level_tracker: KeyLevelTracker
    pdh: float | None
    pdl: float | None


class FeatureEngine:
    """Compute near-touch features at a fixed cadence."""

    def __init__(
        self,
        *,
        thresholds: dict[str, Any],
        symbols: Iterable[str],
        cadence_ms: int = 200,
        tick_size: float | None = None,
        depth_median_window_s: float = 300.0,
        session_date: str | None = None,
        key_level_provider: PolygonKeyLevelProvider | None = None,
    ) -> None:
        self.thresholds = thresholds
        self.cadence_s = cadence_ms / 1000.0
        self.tick_size = tick_size
        self._states: dict[str, _SymbolState] = {}
        self._vwap = VwapCalculator()
        self._session_date = session_date
        self._key_level_provider = key_level_provider

        sweep_min_travel = int(thresholds.get("sweep_min_travel_ticks", 4))
        sweep_max_time_ms = int(thresholds.get("sweep_max_time_ms", 500))
        min_aggr_shares = int(thresholds.get("min_aggr_shares", 1000))
        key_cfg = thresholds.get("key_levels", {})
        zone_ticks = int(key_cfg.get("zone_ticks", 1))
        absorption_window_s = float(key_cfg.get("absorption_window_s", 20))
        pull_window_s = float(key_cfg.get("pull_window_s", 5))
        refill_window_s = float(key_cfg.get("refill_window_s", 30))
        self._absorption_score_min = float(
            key_cfg.get("absorption_score_min", min_aggr_shares)
        )
        self._pull_ratio_min = float(
            key_cfg.get("pull_ratio_min", thresholds.get("pull_ratio_min", 0.7))
        )
        self._refill_min_count = int(key_cfg.get("refill_min_count", 2))

        for symbol in symbols:
            pdh, pdl = self._load_pdh_pdl(symbol)
            self._states[symbol] = _SymbolState(
                book=L2BookTop10(max_levels=10, tick_size=tick_size),
                quote=None,
                vwap=None,
                cvd=CvdTracker(),
                sweeps=SweepDetector(
                    tick_size=tick_size,
                    min_travel_ticks=sweep_min_travel,
                    max_time_ms=sweep_max_time_ms,
                    min_aggr_shares=min_aggr_shares,
                ),
                depth_median_x5=_RollingMedian(window_s=depth_median_window_s),
                queue_shift_ewma=None,
                last_emit_ts=None,
                last_sweep=None,
                key_level_tracker=KeyLevelTracker(
                    tick_size=tick_size,
                    zone_ticks=zone_ticks,
                    absorption_window_s=absorption_window_s,
                    pull_window_s=pull_window_s,
                    refill_window_s=refill_window_s,
                ),
                pdh=pdh,
                pdl=pdl,
            )

    @classmethod
    def from_config(
        cls,
        config: AppConfig,
        *,
        symbols: Iterable[str],
        cadence_ms: int = 200,
        tick_size: float | None = None,
        depth_median_window_s: float = 300.0,
        session_date: str | None = None,
    ) -> "FeatureEngine":
        thresholds = config.threshold_packs[config.default_threshold_pack]
        provider = None
        key_cfg = config.key_levels
        if key_cfg.get("provider") == "polygon":
            provider = PolygonKeyLevelProvider(
                api_key_env=key_cfg.get("api_key_env", "POLYGON_API_KEY"),
                base_url=key_cfg.get("polygon_base_url", "https://api.polygon.io"),
                lookback_days=int(key_cfg.get("pdh_pdl_lookback_days", 7)),
            )
        return cls(
            thresholds=thresholds,
            symbols=symbols,
            cadence_ms=cadence_ms,
            tick_size=tick_size,
            depth_median_window_s=depth_median_window_s,
            session_date=session_date,
            key_level_provider=provider,
        )

    def ingest(self, event: Trade | Quote | DepthUpdate) -> list[FeatureSlice]:
        if isinstance(event, Trade):
            return self.on_trade(event)
        if isinstance(event, Quote):
            return self.on_quote(event)
        return self.on_depth(event)

    def on_trade(self, trade: Trade) -> list[FeatureSlice]:
        state = self._state_for(trade.symbol)
        state.cvd.update(trade)
        sweep_event = state.sweeps.update(trade)
        if sweep_event:
            state.last_sweep = sweep_event
        state.vwap = self._vwap.update(trade)
        state.key_level_tracker.update_trade(trade, state.book)
        return self._maybe_emit(trade.symbol, trade.ts)

    def on_quote(self, quote: Quote) -> list[FeatureSlice]:
        state = self._state_for(quote.symbol)
        state.quote = quote
        microprice, _spread, inside_imb = compute_microprice(
            quote.bid_px, quote.bid_sz, quote.ask_px, quote.ask_sz
        )
        if inside_imb is not None:
            state.queue_shift_ewma = self._update_ewma(
                state.queue_shift_ewma,
                inside_imb,
                quote.ts,
                state.last_emit_ts,
            )
        return self._maybe_emit(quote.symbol, quote.ts)

    def on_depth(self, depth: DepthUpdate) -> list[FeatureSlice]:
        state = self._state_for(depth.symbol)
        state.book.apply_update(depth)
        state.key_level_tracker.update_depth(depth.ts, state.book)
        return self._maybe_emit(depth.symbol, depth.ts)

    def _state_for(self, symbol: str) -> _SymbolState:
        if symbol not in self._states:
            raise ValueError(f"Unknown symbol {symbol} for FeatureEngine")
        return self._states[symbol]

    def _maybe_emit(self, symbol: str, ts: float) -> list[FeatureSlice]:
        state = self._state_for(symbol)
        if state.last_emit_ts is None or ts - state.last_emit_ts >= self.cadence_s:
            state.last_emit_ts = ts
            fields = self._compute_fields(symbol, ts, state)
            return [FeatureSlice(ts=ts, symbol=symbol, fields=fields)]
        return []

    def _compute_fields(self, symbol: str, ts: float, state: _SymbolState) -> dict[str, Any]:
        bid_px, bid_sz, ask_px, ask_sz = self._best_quote(state)
        microprice, spread, inside_imb = compute_microprice(
            bid_px, bid_sz, ask_px, ask_sz
        )
        queue_shift = state.queue_shift_ewma

        depth_metrics = compute_depth_metrics(state.book)
        depth_total_x5 = depth_metrics.get("depth_total_x5") or 0.0
        state.depth_median_x5.add(ts, float(depth_total_x5))
        depth_median = state.depth_median_x5.value()

        cvd = state.cvd.snapshot(ts)
        sweep = state.last_sweep
        state.last_sweep = None

        vwap = state.vwap
        state.key_level_tracker.set_levels(
            {"VWAP": vwap, "PDH": state.pdh, "PDL": state.pdl}
        )
        mid_px = None
        if bid_px is not None and ask_px is not None:
            mid_px = (bid_px + ask_px) / 2.0
        level_metrics = state.key_level_tracker.metrics(
            ts=ts,
            mid_price=mid_px,
            absorption_score_min=self._absorption_score_min,
            pull_ratio_min=self._pull_ratio_min,
            refill_min_count=self._refill_min_count,
        )

        fields: dict[str, Any] = {
            "bid_px": bid_px,
            "bid_sz": bid_sz,
            "ask_px": ask_px,
            "ask_sz": ask_sz,
            "mid_px": mid_px,
            "spread": spread,
            "inside_imbalance": inside_imb,
            "microprice": microprice,
            "queue_shift_ewma": queue_shift,
            "cvd_10s": cvd.cvd_10s,
            "cvd_30s": cvd.cvd_30s,
            "vol_10s": cvd.vol_10s,
            "vol_30s": cvd.vol_30s,
            "depth_median_x5": depth_median,
            "vwap": vwap,
            "pdh": state.pdh,
            "pdl": state.pdl,
        }
        fields.update(depth_metrics)
        fields.update(level_metrics)
        fields.update(
            {
                "sweep_flag": 1 if sweep else 0,
                "sweep_side": sweep.side if sweep else None,
                "sweep_run_ticks": sweep.run_ticks if sweep else None,
                "sweep_aggr_shares": sweep.aggr_shares if sweep else None,
                "sweep_count": state.sweeps.total_count,
                "sweep_buy_count": state.sweeps.buy_count,
                "sweep_sell_count": state.sweeps.sell_count,
                "sweep_max_run_ticks": state.sweeps.max_run_ticks,
            }
        )
        return fields

    def _load_pdh_pdl(self, symbol: str) -> tuple[float | None, float | None]:
        if not self._key_level_provider or not self._session_date:
            return None, None
        try:
            return self._key_level_provider.get_pdh_pdl(symbol, self._session_date)
        except Exception as exc:
            raise RuntimeError(f"Failed to load PDH/PDL for {symbol}: {exc}") from exc

    def _best_quote(
        self, state: _SymbolState
    ) -> tuple[float | None, float | None, float | None, float | None]:
        if state.quote is not None:
            return (
                float(state.quote.bid_px),
                float(state.quote.bid_sz),
                float(state.quote.ask_px),
                float(state.quote.ask_sz),
            )
        dom = state.book.get_dom()
        bids = dom["bids"]
        asks = dom["asks"]
        if bids and asks:
            return bids[0][0], bids[0][1], asks[0][0], asks[0][1]
        return None, None, None, None

    def reset_symbol(self, symbol: str) -> None:
        """Reset all state for a symbol (for ticker switching)."""
        if symbol not in self._states:
            return
        
        # Reset VWAP calculator for this symbol
        self._vwap.reset(symbol)
        
        # Reload PDH/PDL for the symbol
        pdh, pdl = self._load_pdh_pdl(symbol)
        
        # Get threshold values
        sweep_min_travel = int(self.thresholds.get("sweep_min_travel_ticks", 4))
        sweep_max_time_ms = int(self.thresholds.get("sweep_max_time_ms", 500))
        min_aggr_shares = int(self.thresholds.get("min_aggr_shares", 1000))
        key_cfg = self.thresholds.get("key_levels", {})
        zone_ticks = int(key_cfg.get("zone_ticks", 1))
        absorption_window_s = float(key_cfg.get("absorption_window_s", 20))
        pull_window_s = float(key_cfg.get("pull_window_s", 5))
        refill_window_s = float(key_cfg.get("refill_window_s", 30))
        
        # Recreate state with fresh components
        self._states[symbol] = _SymbolState(
            book=L2BookTop10(max_levels=10, tick_size=self.tick_size),
            quote=None,
            vwap=None,
            cvd=CvdTracker(),
            sweeps=SweepDetector(
                tick_size=self.tick_size,
                min_travel_ticks=sweep_min_travel,
                max_time_ms=sweep_max_time_ms,
                min_aggr_shares=min_aggr_shares,
            ),
            depth_median_x5=_RollingMedian(window_s=300.0),
            queue_shift_ewma=None,
            last_emit_ts=None,
            last_sweep=None,
            key_level_tracker=KeyLevelTracker(
                tick_size=self.tick_size,
                zone_ticks=zone_ticks,
                absorption_window_s=absorption_window_s,
                pull_window_s=pull_window_s,
                refill_window_s=refill_window_s,
            ),
            pdh=pdh,
            pdl=pdl,
        )

    @staticmethod
    def _update_ewma(
        current: float | None,
        value: float,
        ts: float,
        last_ts: float | None,
        *,
        halflife_s: float = 5.0,
    ) -> float:
        if current is None or last_ts is None:
            return value
        dt = max(ts - last_ts, 0.0)
        if dt == 0:
            return current
        alpha = 1.0 - 2 ** (-dt / halflife_s)
        return current + alpha * (value - current)

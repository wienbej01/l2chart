"""Test ticker switching resets state correctly."""

from l2viz.core.schemas import DepthUpdate, Trade
from l2viz.engine.feature_engine import FeatureEngine


def test_ticker_switch_resets_state():
    """Verify that switching tickers resets VWAP, book, and feature buffers."""
    thresholds = {
        "sweep_min_travel_ticks": 4,
        "sweep_max_time_ms": 500,
        "min_aggr_shares": 1000,
        "key_levels": {
            "zone_ticks": 1,
            "absorption_window_s": 20,
            "pull_window_s": 5,
            "refill_window_s": 30,
        },
    }
    
    engine = FeatureEngine(
        thresholds=thresholds,
        symbols=["AAPL", "MSFT"],
        cadence_ms=200,
        tick_size=0.01,
    )
    
    # Send trades to AAPL
    t1 = Trade(ts=1000.0, symbol="AAPL", price=150.0, size=100, aggr="BUY")
    t2 = Trade(ts=1001.0, symbol="AAPL", price=150.5, size=200, aggr="BUY")
    engine.on_trade(t1)
    engine.on_trade(t2)
    
    # Send depth to AAPL
    d1 = DepthUpdate(ts=1002.0, symbol="AAPL", side="BID", price=150.0, size=500, level=0)
    engine.on_depth(d1)
    
    # Verify AAPL has state
    aapl_state = engine._states["AAPL"]
    assert aapl_state.vwap is not None
    assert len(aapl_state.book.get_dom()["bids"]) > 0
    
    # Reset AAPL
    engine.reset_symbol("AAPL")
    
    # Verify state is cleared
    aapl_state_after = engine._states["AAPL"]
    assert aapl_state_after.vwap is None
    assert len(aapl_state_after.book.get_dom()["bids"]) == 0
    assert aapl_state_after.last_emit_ts is None
    assert aapl_state_after.queue_shift_ewma is None
    
    # Verify MSFT state is untouched
    msft_state = engine._states["MSFT"]
    assert msft_state.vwap is None  # Never had trades


def test_vwap_reset_on_ticker_switch():
    """Verify VWAP calculator is reset for the symbol."""
    thresholds = {
        "sweep_min_travel_ticks": 4,
        "sweep_max_time_ms": 500,
        "min_aggr_shares": 1000,
        "key_levels": {},
    }
    
    engine = FeatureEngine(
        thresholds=thresholds,
        symbols=["AAPL"],
        cadence_ms=200,
        tick_size=0.01,
    )
    
    # Build up VWAP
    t1 = Trade(ts=1000.0, symbol="AAPL", price=100.0, size=100, aggr="BUY")
    t2 = Trade(ts=1001.0, symbol="AAPL", price=102.0, size=100, aggr="BUY")
    engine.on_trade(t1)
    engine.on_trade(t2)
    
    vwap_before = engine._vwap.get("AAPL")
    assert vwap_before == 101.0
    
    # Reset
    engine.reset_symbol("AAPL")
    
    # VWAP should be cleared
    vwap_after = engine._vwap.get("AAPL")
    assert vwap_after is None

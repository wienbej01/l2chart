from __future__ import annotations

from pathlib import Path

from l2viz.__main__ import main
from l2viz.core.config import load_config
from l2viz.core.schemas import Bar, DepthUpdate, FeatureSlice, Quote, Trade


def test_smoke_load_config_and_entrypoint() -> None:
    root_dir = Path(__file__).resolve().parents[1]
    cfg = load_config(root_dir)
    assert cfg.symbols
    assert "us_equity_top10_v1" in cfg.threshold_packs
    assert cfg.features_l2_dir.name == "features"
    assert main([]) == 0
    assert Trade
    assert Quote
    assert DepthUpdate
    assert Bar
    assert FeatureSlice

"""Config loaders for thresholds and symbol selection."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class AppConfig:
    data_root: Path
    raw_l2_dir: Path
    features_l2_dir: Path
    selection_log_dir: Path
    threshold_packs: dict[str, dict[str, Any]]
    default_threshold_pack: str
    symbols: list[str]
    key_levels: dict[str, Any]


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing config file: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {path}")
    return data


def load_threshold_packs(config_dir: Path) -> dict[str, dict[str, Any]]:
    packs_path = config_dir / "threshold_packs.yaml"
    packs = _load_yaml(packs_path)
    return {str(key): value or {} for key, value in packs.items()}


def load_key_levels_config(config_dir: Path) -> dict[str, Any]:
    path = config_dir / "key_levels.yaml"
    if not path.exists():
        return {}
    return _load_yaml(path)


def _load_symbols_config(config_dir: Path) -> dict[str, Any]:
    symbols_path = config_dir / "symbols.yaml"
    return _load_yaml(symbols_path)


def _list_selection_files(selection_log_dir: Path) -> list[Path]:
    direct_files = sorted(selection_log_dir.glob("*.json"))
    if direct_files:
        return direct_files
    date_dirs = sorted(
        [path for path in selection_log_dir.glob("date=*") if path.is_dir()]
    )
    files: list[Path] = []
    for date_dir in date_dirs:
        candidate = date_dir / "sip_universe.json"
        if candidate.exists():
            files.append(candidate)
    return files


def _load_selection_symbols(selection_log_dir: Path, date: str | None) -> list[str]:
    if date:
        candidates = [
            selection_log_dir / f"date={date}" / "sip_universe.json",
            selection_log_dir / f"{date}.json",
        ]
        chosen = next((candidate for candidate in candidates if candidate.exists()), None)
        if not chosen:
            raise FileNotFoundError(
                f"Selection log not found for date {date} in {selection_log_dir}"
            )
        files = [chosen]
    else:
        files = _list_selection_files(selection_log_dir)
    if not files:
        raise FileNotFoundError(f"No selection logs found in {selection_log_dir}")
    latest = files[-1]
    with latest.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    symbols = payload.get("symbols")
    if not symbols:
        raise ValueError(f"Selection log missing symbols: {latest}")
    return [str(sym) for sym in symbols]


def resolve_symbols(config_dir: Path) -> tuple[list[str], Path]:
    symbols_cfg = _load_symbols_config(config_dir)
    override = symbols_cfg.get("symbols")
    selection_log_dir = Path(
        symbols_cfg.get(
            "selection_log_dir", "/home/jacobw/intraday_stack/data/daily_sip"
        )
    )
    date = symbols_cfg.get("date")
    if override:
        return [str(sym) for sym in override], selection_log_dir
    return _load_selection_symbols(selection_log_dir, date), selection_log_dir


def load_config(root_dir: Path | None = None) -> AppConfig:
    base_dir = root_dir or Path.cwd()
    config_dir = base_dir / "config"
    threshold_packs = load_threshold_packs(config_dir)
    key_levels = load_key_levels_config(config_dir)
    default_pack = "us_equity_top10_v1"
    if default_pack not in threshold_packs:
        raise ValueError(
            f"Default threshold pack '{default_pack}' missing in {config_dir}"
        )
    symbols, selection_log_dir = resolve_symbols(config_dir)
    data_root = Path(
        os.environ.get("L2_DATA_ROOT", "/home/jacobw/gcs-mount/l2")
    ).expanduser()
    raw_l2_dir = data_root / "l2_maximum" / "raw"
    features_l2_dir = data_root / "l2_maximum" / "features"
    return AppConfig(
        data_root=data_root,
        raw_l2_dir=raw_l2_dir,
        features_l2_dir=features_l2_dir,
        selection_log_dir=selection_log_dir,
        threshold_packs=threshold_packs,
        default_threshold_pack=default_pack,
        symbols=symbols,
        key_levels=key_levels,
    )

"""Historical L2 depth tracker - captures depth snapshots at bar intervals."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Tuple
from zoneinfo import ZoneInfo
import time


@dataclass
class DepthSnapshot:
    """L2 depth snapshot at a point in time."""
    ts: float
    bids: List[Tuple[float, float]]  # [(price, size), ...]
    asks: List[Tuple[float, float]]


@dataclass 
class DepthHistory:
    """Tracks L2 depth history for a symbol over time."""
    
    symbol: str
    interval_s: int = 60  # Snapshot interval in seconds
    snapshots: List[DepthSnapshot] = field(default_factory=list)
    _last_snapshot_ts: float = 0.0
    _current_bids: List[Tuple[float, float]] = field(default_factory=list)
    _current_asks: List[Tuple[float, float]] = field(default_factory=list)
    
    def update_depth(self, bids: List[Tuple[float, float]], asks: List[Tuple[float, float]]) -> None:
        """Update current depth state."""
        self._current_bids = list(bids)
        self._current_asks = list(asks)
        
        # Take snapshot if interval elapsed
        now = time.time()
        if now - self._last_snapshot_ts >= self.interval_s:
            self._take_snapshot(now)
    
    def _take_snapshot(self, ts: float) -> None:
        """Record current depth as snapshot."""
        if self._current_bids or self._current_asks:
            self.snapshots.append(DepthSnapshot(
                ts=ts,
                bids=list(self._current_bids),
                asks=list(self._current_asks),
            ))
            self._last_snapshot_ts = ts
    
    def get_depth_matrix(
        self,
        start_ts: float,
        end_ts: float,
        price_min: float,
        price_max: float,
        time_buckets: int = 100,
        price_buckets: int = 50,
    ) -> Tuple[List[List[float]], List[List[float]], List[float], List[float]]:
        """
        Get depth intensity matrices for bid/ask.
        
        Returns:
            bid_matrix: 2D array [time][price] of bid depth intensity
            ask_matrix: 2D array [time][price] of ask depth intensity  
            time_edges: Time bucket edges
            price_edges: Price bucket edges
        """
        # Create bucket edges
        time_step = (end_ts - start_ts) / time_buckets if time_buckets > 0 else 1
        price_step = (price_max - price_min) / price_buckets if price_buckets > 0 else 0.01
        
        time_edges = [start_ts + i * time_step for i in range(time_buckets + 1)]
        price_edges = [price_min + i * price_step for i in range(price_buckets + 1)]
        
        # Initialize matrices
        bid_matrix = [[0.0] * price_buckets for _ in range(time_buckets)]
        ask_matrix = [[0.0] * price_buckets for _ in range(time_buckets)]
        
        # Fill matrices from snapshots
        for snapshot in self.snapshots:
            if snapshot.ts < start_ts or snapshot.ts > end_ts:
                continue
                
            # Find time bucket
            t_idx = int((snapshot.ts - start_ts) / time_step)
            t_idx = min(t_idx, time_buckets - 1)
            
            # Add bid depths
            for price, size in snapshot.bids:
                if price_min <= price <= price_max:
                    p_idx = int((price - price_min) / price_step)
                    p_idx = min(p_idx, price_buckets - 1)
                    bid_matrix[t_idx][p_idx] = max(bid_matrix[t_idx][p_idx], size)
            
            # Add ask depths
            for price, size in snapshot.asks:
                if price_min <= price <= price_max:
                    p_idx = int((price - price_min) / price_step)
                    p_idx = min(p_idx, price_buckets - 1)
                    ask_matrix[t_idx][p_idx] = max(ask_matrix[t_idx][p_idx], size)
        
        return bid_matrix, ask_matrix, time_edges, price_edges
    
    def clear(self) -> None:
        """Clear all history."""
        self.snapshots.clear()
        self._last_snapshot_ts = 0.0


class DepthHistoryManager:
    """Manages depth history for multiple symbols."""
    
    def __init__(self, interval_s: int = 60):
        self.interval_s = interval_s
        self._histories: Dict[str, DepthHistory] = {}
    
    def get_history(self, symbol: str) -> DepthHistory:
        """Get or create depth history for symbol."""
        if symbol not in self._histories:
            self._histories[symbol] = DepthHistory(symbol=symbol, interval_s=self.interval_s)
        return self._histories[symbol]
    
    def update_depth(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
    ) -> None:
        """Update depth for symbol."""
        self.get_history(symbol).update_depth(bids, asks)
    
    def set_interval(self, interval_s: int) -> None:
        """Set snapshot interval for all histories."""
        self.interval_s = interval_s
        for history in self._histories.values():
            history.interval_s = interval_s
    
    def clear_symbol(self, symbol: str) -> None:
        """Clear history for symbol."""
        if symbol in self._histories:
            self._histories[symbol].clear()

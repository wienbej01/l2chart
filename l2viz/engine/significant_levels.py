"""Significant L2 level tracker - identifies and tracks unusual volume levels."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import List, Tuple
import time


@dataclass
class SignificantLevel:
    """A significant L2 level that stood out."""
    price: float
    side: str  # "bid" or "ask"
    max_size: float
    first_seen_ts: float
    last_seen_ts: float
    bar_index_start: int
    bar_index_end: int
    
    @property
    def duration_s(self) -> float:
        return self.last_seen_ts - self.first_seen_ts


class SignificantLevelTracker:
    """
    Tracks significant L2 levels (99th percentile+) over time.
    
    Only surfaces levels that are unusually large compared to recent history.
    """
    
    def __init__(
        self,
        quantile: float = 0.99,
        history_window: int = 1000,  # Number of observations for quantile calc
        min_duration_s: float = 30.0,  # Minimum time level must persist
        merge_ticks: float = 0.02,  # Merge levels within this price range
    ):
        self.quantile = quantile
        self.history_window = history_window
        self.min_duration_s = min_duration_s
        self.merge_ticks = merge_ticks
        
        # Rolling history of all sizes for quantile calculation
        self._size_history: deque[float] = deque(maxlen=history_window)
        
        # Active significant levels being tracked
        self._active_levels: dict[float, SignificantLevel] = {}  # price -> level
        
        # Completed significant levels (persisted long enough)
        self._completed_levels: List[SignificantLevel] = []
        
        # Current bar index (updated externally)
        self._current_bar_index: int = 0
        
        # Threshold cache
        self._threshold: float = 0.0
    
    def set_bar_index(self, index: int) -> None:
        """Update current bar index for tracking level duration."""
        self._current_bar_index = index
    
    def update(
        self,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
    ) -> None:
        """Update with new L2 depth data."""
        now = time.time()
        
        # Add all sizes to history for quantile calculation
        for _, size in bids + asks:
            self._size_history.append(size)
        
        # Calculate threshold (99th percentile)
        if len(self._size_history) >= 100:
            sorted_sizes = sorted(self._size_history)
            idx = int(len(sorted_sizes) * self.quantile)
            self._threshold = sorted_sizes[min(idx, len(sorted_sizes) - 1)]
        
        # Track significant bid levels
        for price, size in bids:
            if size >= self._threshold and self._threshold > 0:
                self._track_level(price, "bid", size, now)
        
        # Track significant ask levels
        for price, size in asks:
            if size >= self._threshold and self._threshold > 0:
                self._track_level(price, "ask", size, now)
        
        # Expire levels not seen recently
        self._expire_levels(now)
    
    def _track_level(self, price: float, side: str, size: float, ts: float) -> None:
        """Track or update a significant level."""
        # Find existing level at similar price
        key = self._find_nearby_level(price, side)
        
        if key is not None:
            # Update existing level
            level = self._active_levels[key]
            level.max_size = max(level.max_size, size)
            level.last_seen_ts = ts
            level.bar_index_end = self._current_bar_index
        else:
            # Create new level
            self._active_levels[price] = SignificantLevel(
                price=price,
                side=side,
                max_size=size,
                first_seen_ts=ts,
                last_seen_ts=ts,
                bar_index_start=self._current_bar_index,
                bar_index_end=self._current_bar_index,
            )
    
    def _find_nearby_level(self, price: float, side: str) -> float | None:
        """Find existing level within merge_ticks of price."""
        for key, level in self._active_levels.items():
            if level.side == side and abs(key - price) <= self.merge_ticks:
                return key
        return None
    
    def _expire_levels(self, now: float, timeout_s: float = 60.0) -> None:
        """Move levels not seen recently to completed list."""
        expired = []
        for price, level in self._active_levels.items():
            if now - level.last_seen_ts > timeout_s:
                # Check if it persisted long enough to be significant
                if level.duration_s >= self.min_duration_s:
                    self._completed_levels.append(level)
                expired.append(price)
        
        for price in expired:
            del self._active_levels[price]
    
    def get_significant_levels(
        self,
        bar_start: int = 0,
        bar_end: int | None = None,
        top_n: int = 5,
    ) -> List[SignificantLevel]:
        """
        Get significant levels visible in bar range.
        
        Returns top N levels by max_size that overlap with the bar range.
        """
        if bar_end is None:
            bar_end = self._current_bar_index
        
        # Combine active and completed levels
        all_levels = list(self._active_levels.values()) + self._completed_levels
        
        # Filter to levels that overlap with bar range
        visible = [
            level for level in all_levels
            if level.bar_index_start <= bar_end and level.bar_index_end >= bar_start
        ]
        
        # Sort by max_size descending, take top N
        visible.sort(key=lambda x: x.max_size, reverse=True)
        return visible[:top_n]
    
    def get_current_threshold(self) -> float:
        """Get current significance threshold."""
        return self._threshold
    
    def clear(self) -> None:
        """Clear all tracked levels."""
        self._size_history.clear()
        self._active_levels.clear()
        self._completed_levels.clear()
        self._threshold = 0.0
        self._current_bar_index = 0

"""Near-touch heatmap widget (top-10 only)."""

from __future__ import annotations

import time

import numpy as np
import pyqtgraph as pg


class HeatmapWidget(pg.GraphicsLayoutWidget):
    """Heatmap for top-10 bid/ask sizes with rate limiting."""

    def __init__(self, *, update_cadence_ms: int = 500) -> None:
        super().__init__()
        self._view = self.addViewBox()
        self._image = pg.ImageItem()
        self._view.addItem(self._image)
        self._view.setAspectLocked(False)
        self.setBackground("#f6f1ea")
        cmap = pg.colormap.get("CET-L9")
        self._image.setLookupTable(cmap.getLookupTable(0.0, 1.0, 256))
        self._image.setLevels([0, 1])
        
        # Rate limiting
        self._update_cadence_s = update_cadence_ms / 1000.0
        self._last_update_ts = 0.0
        self._pending_data = None

    def update_levels(
        self,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
    ) -> None:
        # Rate limit updates
        now = time.monotonic()
        if now - self._last_update_ts < self._update_cadence_s:
            self._pending_data = (bids, asks)
            return
        
        self._last_update_ts = now
        self._apply_update(bids, asks)
    
    def _apply_update(
        self,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
    ) -> None:
        bid_sizes = [size for _px, size in bids[:10]]
        ask_sizes = [size for _px, size in asks[:10]]
        if not bid_sizes and not ask_sizes:
            return
        while len(bid_sizes) < 10:
            bid_sizes.append(0.0)
        while len(ask_sizes) < 10:
            ask_sizes.append(0.0)
        data = np.array([bid_sizes, ask_sizes], dtype=float).T
        vmax = float(np.max(data)) if data.size else 1.0
        vmax = vmax if vmax > 0 else 1.0
        self._image.setLevels([0, vmax])
        self._image.setImage(data, autoLevels=False)

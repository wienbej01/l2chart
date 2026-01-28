"""Combined candlestick chart with significant L2 levels overlay."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from l2viz.core.schemas import Bar
from l2viz.engine.significant_levels import SignificantLevelTracker


@dataclass
class CandlePoint:
    ts: float
    o: float
    h: float
    l: float
    c: float
    v: int = 0


class CombinedChartWidget(QtWidgets.QWidget):
    """Candlesticks with significant L2 levels as horizontal lines."""

    interval_changed = QtCore.Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._bars: deque[CandlePoint] = deque(maxlen=500)
        self._candle_items: list[pg.GraphicsObject] = []
        self._level_items: list[pg.GraphicsObject] = []
        self._current_interval = 1
        self._level_tracker = SignificantLevelTracker(
            quantile=0.99,
            min_duration_s=30.0,
        )
        self._init_ui()

    def _init_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Header with interval selector
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Price + Significant L2 Levels")
        title.setStyleSheet("font-weight: bold;")
        header.addWidget(title)
        header.addStretch()

        self._btn_1m = QtWidgets.QPushButton("1m")
        self._btn_2m = QtWidgets.QPushButton("2m")
        self._btn_5m = QtWidgets.QPushButton("5m")

        for btn in [self._btn_1m, self._btn_2m, self._btn_5m]:
            btn.setCheckable(True)
            btn.setMaximumWidth(50)
            header.addWidget(btn)

        self._btn_1m.setChecked(True)
        self._btn_1m.clicked.connect(lambda: self._set_interval(1))
        self._btn_2m.clicked.connect(lambda: self._set_interval(2))
        self._btn_5m.clicked.connect(lambda: self._set_interval(5))

        layout.addLayout(header)

        # Plot widget
        self._plot = pg.PlotWidget()
        self._plot.setBackground("#1a1a2e")  # Dark background
        self._plot.showGrid(x=True, y=True, alpha=0.1)
        self._plot.setLabel("left", "Price", color="#888")
        self._plot.setLabel("bottom", "Bar", color="#888")
        
        # Style axes
        self._plot.getAxis("left").setTextPen("#888")
        self._plot.getAxis("bottom").setTextPen("#888")

        self._no_data_text = pg.TextItem(
            "Loading bars...",
            anchor=(0.5, 0.5),
            color="#666",
        )
        self._plot.addItem(self._no_data_text)

        layout.addWidget(self._plot)

    def _set_interval(self, minutes: int):
        self._current_interval = minutes
        self._btn_1m.setChecked(minutes == 1)
        self._btn_2m.setChecked(minutes == 2)
        self._btn_5m.setChecked(minutes == 5)
        self._level_tracker.clear()
        self.interval_changed.emit(minutes)

    def update_bar(self, bar: Bar) -> None:
        self._bars.append(
            CandlePoint(ts=bar.bar_end_ts, o=bar.o, h=bar.h, l=bar.l, c=bar.c, v=bar.v)
        )
        self._level_tracker.set_bar_index(len(self._bars) - 1)
        self._redraw()

    def set_bars(self, bars: list[Bar]) -> None:
        self._bars.clear()
        for bar in bars:
            self._bars.append(
                CandlePoint(ts=bar.bar_end_ts, o=bar.o, h=bar.h, l=bar.l, c=bar.c, v=bar.v)
            )
        self._level_tracker.set_bar_index(len(self._bars) - 1)
        self._redraw()

    def update_depth(
        self,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
    ) -> None:
        """Update L2 depth - tracks significant levels."""
        self._level_tracker.update(bids, asks)
        self._redraw_levels()

    def _redraw(self) -> None:
        # Clear old candles
        for item in self._candle_items:
            self._plot.removeItem(item)
        self._candle_items.clear()

        if not self._bars:
            self._no_data_text.show()
            return

        self._no_data_text.hide()

        # Draw candles
        for idx, candle in enumerate(self._bars):
            is_up = candle.c >= candle.o
            body_color = "#26a69a" if is_up else "#ef5350"  # Teal up, coral down
            wick_color = "#26a69a" if is_up else "#ef5350"

            # Body
            body_top = max(candle.o, candle.c)
            body_bottom = min(candle.o, candle.c)
            body_height = max(body_top - body_bottom, 0.001)

            rect = pg.QtWidgets.QGraphicsRectItem(idx - 0.35, body_bottom, 0.7, body_height)
            rect.setBrush(pg.mkBrush(body_color))
            rect.setPen(pg.mkPen(body_color))
            self._plot.addItem(rect)
            self._candle_items.append(rect)

            # Wick
            wick = pg.PlotDataItem([idx, idx], [candle.l, candle.h], pen=pg.mkPen(wick_color, width=1))
            self._plot.addItem(wick)
            self._candle_items.append(wick)

        # Auto-range
        self._plot.setXRange(-1, len(self._bars) + 1)
        prices = [c.h for c in self._bars] + [c.l for c in self._bars]
        if prices:
            margin = (max(prices) - min(prices)) * 0.05
            self._plot.setYRange(min(prices) - margin, max(prices) + margin)

        # Redraw significant levels
        self._redraw_levels()

    def _redraw_levels(self) -> None:
        """Draw significant L2 levels as horizontal lines."""
        # Clear old level lines
        for item in self._level_items:
            self._plot.removeItem(item)
        self._level_items.clear()

        if not self._bars:
            return

        # Get significant levels
        levels = self._level_tracker.get_significant_levels(
            bar_start=0,
            bar_end=len(self._bars) - 1,
            top_n=6,  # Top 3 bid + top 3 ask
        )

        # Get price range for filtering
        prices = [c.h for c in self._bars] + [c.l for c in self._bars]
        if not prices:
            return
        price_min, price_max = min(prices), max(prices)
        margin = (price_max - price_min) * 0.1

        for level in levels:
            # Skip if outside visible price range
            if level.price < price_min - margin or level.price > price_max + margin:
                continue

            # Color based on side
            if level.side == "bid":
                color = "#26a69a"  # Teal for support
                alpha = 180
            else:
                color = "#ef5350"  # Coral for resistance
                alpha = 180

            # Line thickness based on relative size
            threshold = self._level_tracker.get_current_threshold()
            thickness = min(3, max(1, int(level.max_size / threshold))) if threshold > 0 else 2

            # Draw horizontal line spanning the bars where level was active
            x_start = max(0, level.bar_index_start)
            x_end = min(len(self._bars), level.bar_index_end + 1)
            
            line = pg.PlotDataItem(
                [x_start, x_end],
                [level.price, level.price],
                pen=pg.mkPen(color, width=thickness, style=QtCore.Qt.DashLine),
            )
            self._plot.addItem(line)
            self._level_items.append(line)

            # Add small label at the end
            label = pg.TextItem(
                f"{level.price:.2f} ({int(level.max_size/1000)}k)",
                anchor=(0, 0.5),
                color=color,
            )
            label.setPos(x_end + 0.5, level.price)
            label.setFont(pg.QtGui.QFont("Arial", 8))
            self._plot.addItem(label)
            self._level_items.append(label)

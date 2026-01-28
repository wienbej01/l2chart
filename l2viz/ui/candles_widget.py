"""Candles + VWAP widget."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from l2viz.core.schemas import Bar


@dataclass
class CandlePoint:
    ts: float
    o: float
    h: float
    l: float
    c: float
    v: int = 0


class CandlesWidget(QtWidgets.QWidget):
    """Candlestick chart with VWAP line, volume bars, and interval selector."""

    interval_changed = QtCore.Signal(int)  # Signal when interval changes

    def __init__(self) -> None:
        super().__init__()
        self._bars: deque[CandlePoint] = deque(maxlen=500)
        self._candle_items: list[pg.GraphicsObject] = []
        self._current_interval = 1
        self._init_ui()

    def _init_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Header with interval selector
        header = QtWidgets.QHBoxLayout()
        header.addWidget(QtWidgets.QLabel("Candles + VWAP"))
        header.addStretch()

        # Interval buttons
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
        self._plot_widget = pg.PlotWidget()
        self._plot_widget.setBackground("#f6f1ea")
        self._plot_widget.showGrid(x=True, y=True, alpha=0.15)
        self._plot_widget.setLabel("left", "Price")
        self._plot_widget.setLabel("bottom", "Time")

        self._vwap_curve = self._plot_widget.plot([], [], pen=pg.mkPen("#1f4a5a", width=2))

        self._no_data_text = pg.TextItem(
            "No trade data available\n(Waiting for bars...)",
            anchor=(0.5, 0.5),
            color="#666",
        )
        self._no_data_text.setPos(0.5, 0.5)
        self._plot_widget.addItem(self._no_data_text)

        layout.addWidget(self._plot_widget)

    def _set_interval(self, minutes: int):
        """Set the interval and emit signal."""
        self._current_interval = minutes
        self._btn_1m.setChecked(minutes == 1)
        self._btn_2m.setChecked(minutes == 2)
        self._btn_5m.setChecked(minutes == 5)
        self.interval_changed.emit(minutes)
        self._bars.clear()
        self._redraw()

    def update_bar(self, bar: Bar) -> None:
        self._bars.append(
            CandlePoint(
                ts=bar.bar_end_ts,
                o=bar.o,
                h=bar.h,
                l=bar.l,
                c=bar.c,
                v=bar.v,
            )
        )
        self._redraw()

    def set_bars(self, bars: list[Bar]) -> None:
        self._bars.clear()
        for bar in bars:
            self._bars.append(
                CandlePoint(
                    ts=bar.bar_end_ts,
                    o=bar.o,
                    h=bar.h,
                    l=bar.l,
                    c=bar.c,
                    v=bar.v,
                )
            )
        self._redraw()

    def update_vwap(self, vwap_points: list[float]) -> None:
        if not vwap_points or not self._bars:
            return
        xs = list(range(len(self._bars)))
        ys = vwap_points[-len(self._bars) :]
        self._vwap_curve.setData(xs, ys)

    def _redraw(self) -> None:
        # Clear old candles
        for item in self._candle_items:
            self._plot_widget.removeItem(item)
        self._candle_items.clear()

        if not self._bars:
            self._no_data_text.show()
            return

        self._no_data_text.hide()

        # Draw candles as rectangles and lines
        for idx, candle in enumerate(self._bars):
            color = "#2e7d32" if candle.c >= candle.o else "#c62828"  # Green up, red down

            # Body rectangle
            body_top = max(candle.o, candle.c)
            body_bottom = min(candle.o, candle.c)
            body_height = body_top - body_bottom

            if body_height > 0:
                rect = pg.QtWidgets.QGraphicsRectItem(idx - 0.3, body_bottom, 0.6, body_height)
                rect.setBrush(pg.mkBrush(color))
                rect.setPen(pg.mkPen(color))
                self._plot_widget.addItem(rect)
                self._candle_items.append(rect)

            # Wick line
            wick = pg.PlotDataItem([idx, idx], [candle.l, candle.h], pen=pg.mkPen(color, width=1))
            self._plot_widget.addItem(wick)
            self._candle_items.append(wick)

        # Auto-range
        if self._bars:
            self._plot_widget.setXRange(0, len(self._bars))
            prices = [c.h for c in self._bars] + [c.l for c in self._bars]
            if prices:
                self._plot_widget.setYRange(min(prices) * 0.999, max(prices) * 1.001)

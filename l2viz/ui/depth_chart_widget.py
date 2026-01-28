"""Depth chart widget with horizontal volume bars at price levels."""

from __future__ import annotations

import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets


class DepthChartWidget(QtWidgets.QWidget):
    """Price ladder with horizontal depth bars (bid left, ask right)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self._bids: list[tuple[float, float]] = []
        self._asks: list[tuple[float, float]] = []
        self._max_depth = 1000.0

    def _init_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Title
        title = QtWidgets.QLabel("Depth Chart (Top 10)")
        title.setStyleSheet("font-weight: bold; color: #243238; padding: 4px;")
        title.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(title)

        # Graphics view for depth bars
        self._view = pg.GraphicsLayoutWidget()
        self._view.setBackground("#f6f1ea")
        self._plot = self._view.addPlot()
        self._plot.hideAxis("bottom")
        self._plot.hideAxis("left")
        self._plot.setMouseEnabled(x=False, y=False)
        self._plot.setMenuEnabled(False)

        # Bid bars (green, extending left from center)
        self._bid_bars = pg.BarGraphItem(
            x=[], y=[], height=0.8, width=[], brush="#2e7d32"
        )
        self._plot.addItem(self._bid_bars)

        # Ask bars (red, extending right from center)
        self._ask_bars = pg.BarGraphItem(
            x=[], y=[], height=0.8, width=[], brush="#c62828"
        )
        self._plot.addItem(self._ask_bars)

        # Price labels
        self._price_labels = []
        for i in range(10):
            label = pg.TextItem("", anchor=(0.5, 0.5), color="#243238")
            self._plot.addItem(label)
            self._price_labels.append(label)

        layout.addWidget(self._view)

    def update_depth(
        self,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
    ) -> None:
        """Update depth bars with bid/ask levels."""
        self._bids = bids[:10]
        self._asks = asks[:10]

        # Calculate max depth for scaling
        all_sizes = [s for _, s in self._bids] + [s for _, s in self._asks]
        self._max_depth = max(all_sizes) if all_sizes else 1000.0

        self._render()

    def _render(self) -> None:
        """Render depth bars and price labels."""
        # Prepare bid bars (negative x for left side)
        bid_y = list(range(len(self._bids)))
        bid_widths = [-s / self._max_depth * 5 for _, s in self._bids]  # Scale to -5
        bid_x = [w / 2 for w in bid_widths]  # Center at half width

        # Prepare ask bars (positive x for right side)
        ask_y = list(range(len(self._asks)))
        ask_widths = [s / self._max_depth * 5 for _, s in self._asks]  # Scale to +5
        ask_x = [w / 2 for w in ask_widths]  # Center at half width

        # Update bars
        self._bid_bars.setOpts(x=bid_x, y=bid_y, width=bid_widths)
        self._ask_bars.setOpts(x=ask_x, y=ask_y, width=ask_widths)

        # Update price labels (center, between bid and ask)
        for i in range(10):
            if i < len(self._bids) and i < len(self._asks):
                bid_px, _ = self._bids[i]
                ask_px, _ = self._asks[i]
                mid_px = (bid_px + ask_px) / 2
                self._price_labels[i].setText(f"{mid_px:.2f}")
                self._price_labels[i].setPos(0, i)
                self._price_labels[i].show()
            elif i < len(self._bids):
                bid_px, _ = self._bids[i]
                self._price_labels[i].setText(f"{bid_px:.2f}")
                self._price_labels[i].setPos(0, i)
                self._price_labels[i].show()
            elif i < len(self._asks):
                ask_px, _ = self._asks[i]
                self._price_labels[i].setText(f"{ask_px:.2f}")
                self._price_labels[i].setPos(0, i)
                self._price_labels[i].show()
            else:
                self._price_labels[i].hide()

        # Set plot range
        self._plot.setYRange(-0.5, 9.5)
        self._plot.setXRange(-6, 6)

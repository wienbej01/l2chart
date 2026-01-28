"""Data quality indicator widget."""

from __future__ import annotations

from dataclasses import dataclass
from time import time

from PySide6 import QtCore, QtGui, QtWidgets


@dataclass
class DataQualityMetrics:
    """Data quality metrics for display."""

    last_quote_ts: float | None = None
    depth_gap_count: int = 0
    unknown_aggressor_pct: float = 0.0
    total_trades: int = 0


class DataQualityWidget(QtWidgets.QWidget):
    """Display data quality indicators in header."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._metrics = DataQualityMetrics()
        self._init_ui()

    def _init_ui(self):
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        # Stale quote indicator
        self._quote_label = QtWidgets.QLabel("Quote: --")
        self._quote_label.setStyleSheet("font-size: 11px; color: #666;")
        layout.addWidget(self._quote_label)

        # Depth gaps indicator
        self._depth_label = QtWidgets.QLabel("Depth gaps: 0")
        self._depth_label.setStyleSheet("font-size: 11px; color: #666;")
        layout.addWidget(self._depth_label)

        # Unknown aggressor indicator
        self._aggr_label = QtWidgets.QLabel("Unknown aggr: 0%")
        self._aggr_label.setStyleSheet("font-size: 11px; color: #666;")
        layout.addWidget(self._aggr_label)

        # Update timer
        self._timer = QtCore.QTimer()
        self._timer.timeout.connect(self._update_display)
        self._timer.start(1000)  # Update every second

    def update_metrics(self, metrics: DataQualityMetrics) -> None:
        """Update metrics and refresh display."""
        self._metrics = metrics
        self._update_display()

    def _update_display(self) -> None:
        """Refresh display with current metrics."""
        # Quote staleness
        if self._metrics.last_quote_ts is not None:
            age_s = time() - self._metrics.last_quote_ts
            if age_s < 1.0:
                self._quote_label.setText("Quote: fresh")
                self._quote_label.setStyleSheet("font-size: 11px; color: #2e7d32;")
            elif age_s < 5.0:
                self._quote_label.setText(f"Quote: {age_s:.1f}s")
                self._quote_label.setStyleSheet("font-size: 11px; color: #f57c00;")
            else:
                self._quote_label.setText(f"Quote: {age_s:.1f}s STALE")
                self._quote_label.setStyleSheet(
                    "font-size: 11px; color: #c62828; font-weight: bold;"
                )
        else:
            self._quote_label.setText("Quote: --")
            self._quote_label.setStyleSheet("font-size: 11px; color: #666;")

        # Depth gaps
        if self._metrics.depth_gap_count > 10:
            self._depth_label.setStyleSheet(
                "font-size: 11px; color: #c62828; font-weight: bold;"
            )
        elif self._metrics.depth_gap_count > 3:
            self._depth_label.setStyleSheet("font-size: 11px; color: #f57c00;")
        else:
            self._depth_label.setStyleSheet("font-size: 11px; color: #2e7d32;")
        self._depth_label.setText(f"Depth gaps: {self._metrics.depth_gap_count}")

        # Unknown aggressor
        pct = self._metrics.unknown_aggressor_pct
        if pct > 50.0:
            self._aggr_label.setStyleSheet(
                "font-size: 11px; color: #c62828; font-weight: bold;"
            )
        elif pct > 20.0:
            self._aggr_label.setStyleSheet("font-size: 11px; color: #f57c00;")
        else:
            self._aggr_label.setStyleSheet("font-size: 11px; color: #2e7d32;")
        self._aggr_label.setText(f"Unknown aggr: {pct:.0f}%")

    def is_degraded(self) -> bool:
        """Check if data quality is degraded."""
        if self._metrics.last_quote_ts is not None:
            age_s = time() - self._metrics.last_quote_ts
            if age_s > 5.0:
                return True
        if self._metrics.depth_gap_count > 10:
            return True
        if self._metrics.unknown_aggressor_pct > 50.0:
            return True
        return False

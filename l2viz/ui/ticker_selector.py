"""Ticker selector widget with live and historic tickers."""

from __future__ import annotations

from PySide6 import QtWidgets

from l2viz.core.ticker_discovery import TickerInfo


class TickerSelector(QtWidgets.QWidget):
    def __init__(self, tickers: list[TickerInfo], parent=None):
        super().__init__(parent)
        self.tickers = tickers
        self._init_ui()
    
    def _init_ui(self):
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        layout.addWidget(QtWidgets.QLabel("Ticker:"))
        
        self.combo = QtWidgets.QComboBox()
        self.combo.setMinimumWidth(200)
        
        # Group by source
        live_tickers = [t for t in self.tickers if t.source == "live"]
        historic_tickers = [t for t in self.tickers if t.source == "historic"]
        
        if live_tickers:
            self.combo.addItem("── Live (SIP) ──", None)
            for ticker in live_tickers:
                label = f"{ticker.symbol} ({ticker.date})"
                self.combo.addItem(label, ticker)
        
        if historic_tickers:
            self.combo.addItem("── Historic ──", None)
            for ticker in historic_tickers:
                label = f"{ticker.symbol} ({ticker.date})"
                self.combo.addItem(label, ticker)
        
        layout.addWidget(self.combo)
    
    def current_ticker(self) -> TickerInfo | None:
        """Get currently selected ticker info."""
        return self.combo.currentData()
    
    def on_change(self, callback):
        """Register callback for ticker selection changes."""
        self.combo.currentIndexChanged.connect(
            lambda: callback(self.current_ticker())
        )

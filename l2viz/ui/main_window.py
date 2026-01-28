"""Main window layout for L2Viz."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from PySide6 import QtCore, QtGui, QtWidgets

from l2viz.core.schemas import Bar, DepthUpdate, Quote, Trade
from l2viz.core.ticker_discovery import TickerInfo
from l2viz.engine.book import L2BookTop10
from l2viz.engine.candle_agg import CandleAggregator
from l2viz.engine.vwap import VwapCalculator
from l2viz.ui.candles_widget import CandlesWidget
from l2viz.ui.combined_chart_widget import CombinedChartWidget
from l2viz.ui.data_quality_widget import DataQualityMetrics, DataQualityWidget
from l2viz.ui.decision_strip import DecisionStrip
from l2viz.ui.depth_chart_widget import DepthChartWidget
from l2viz.ui.dom_widget import DomWidget
from l2viz.ui.ticker_selector import TickerSelector


@dataclass
class _SymbolState:
    book: L2BookTop10
    candles: CandleAggregator
    vwap: VwapCalculator
    bars: list[Bar] = field(default_factory=list)
    latest_quote: Quote | None = None
    latest_feature: dict | None = None
    last_quote_ts: float | None = None
    depth_gap_count: int = 0
    unknown_aggressor_count: int = 0
    total_trades: int = 0


class MainWindow(QtWidgets.QMainWindow):
    """Primary L2Viz UI window."""

    def __init__(
        self,
        symbols: list[str],
        *,
        tick_size: float | None = None,
        available_tickers: list[TickerInfo] | None = None,
        on_ticker_change=None,
    ) -> None:
        super().__init__()
        self._symbols = symbols
        self._states = {
            symbol: _SymbolState(
                book=L2BookTop10(max_levels=10, tick_size=tick_size),
                candles=CandleAggregator([60]),
                vwap=VwapCalculator(),
            )
            for symbol in symbols
        }
        self._current_symbol = symbols[0]
        self._on_ticker_change = on_ticker_change

        self.setWindowTitle("L2Viz")
        self.setMinimumSize(1200, 720)
        self._apply_theme()

        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 12)

        header = self._build_header(available_tickers)
        layout.addWidget(header)

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(12)
        self._combined_chart = CombinedChartWidget()
        self._dom = DomWidget()

        body.addWidget(self._combined_chart, 4)
        body.addWidget(self._dom, 1)
        layout.addLayout(body)

        self._decision = DecisionStrip()
        layout.addWidget(self._decision)

        self.setCentralWidget(central)

    def on_event(self, event: Any) -> None:
        if isinstance(event, Trade):
            self._handle_trade(event)
        elif isinstance(event, Quote):
            self._handle_quote(event)
        elif isinstance(event, DepthUpdate):
            self._handle_depth(event)

    def on_feature(self, slice_fields: dict[str, Any], symbol: str, ts: float) -> None:
        state = self._states.get(symbol)
        if not state:
            return
        state.latest_feature = slice_fields
        if symbol == self._current_symbol:
            self._decision.update_fields(slice_fields)
            vwap_val = state.vwap.get(symbol)
            if vwap_val is not None:
                self._candles.update_vwap([vwap_val] * 200)

    def _handle_trade(self, trade: Trade) -> None:
        state = self._states[trade.symbol]
        state.vwap.update(trade)
        state.total_trades += 1
        if trade.aggr == "UNK":
            state.unknown_aggressor_count += 1
        for bar in state.candles.on_trade(trade):
            state.bars.append(bar)
            if trade.symbol == self._current_symbol:
                self._combined_chart.update_bar(bar)
        self._update_data_quality()

    def _handle_quote(self, quote: Quote) -> None:
        state = self._states[quote.symbol]
        state.latest_quote = quote
        state.last_quote_ts = quote.ts
        self._update_data_quality()

    def _handle_depth(self, depth: DepthUpdate) -> None:
        state = self._states[depth.symbol]
        state.book.apply_update(depth)
        if depth.symbol == self._current_symbol:
            dom = state.book.get_dom()
            self._dom.update_dom(bids=dom["bids"], asks=dom["asks"])
            self._combined_chart.update_depth(bids=dom["bids"], asks=dom["asks"])
    
    def _update_data_quality(self) -> None:
        """Update data quality widget with current symbol metrics."""
        state = self._states[self._current_symbol]
        unknown_pct = 0.0
        if state.total_trades > 0:
            unknown_pct = (state.unknown_aggressor_count / state.total_trades) * 100.0
        metrics = DataQualityMetrics(
            last_quote_ts=state.last_quote_ts,
            depth_gap_count=state.depth_gap_count,
            unknown_aggressor_pct=unknown_pct,
            total_trades=state.total_trades,
        )
        self._dq_widget.update_metrics(metrics)
        
        # Gray out decision strip if degraded
        if self._dq_widget.is_degraded():
            self._decision.setEnabled(False)
            self._decision.setStyleSheet("QLabel { color: #999; }")
        else:
            self._decision.setEnabled(True)
            self._decision.setStyleSheet("")

    def _build_header(self, available_tickers: list[TickerInfo] | None) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 6)
        title = QtWidgets.QLabel("L2Viz — Manual Trading Console")
        title.setStyleSheet("font-size: 20px; font-weight: 700; color: #243238;")
        layout.addWidget(title)
        layout.addStretch(1)
        
        # Data quality indicator
        self._dq_widget = DataQualityWidget()
        layout.addWidget(self._dq_widget)
        
        if available_tickers:
            self._ticker_selector = TickerSelector(available_tickers)
            self._ticker_selector.on_change(self._on_ticker_selected)
            layout.addWidget(self._ticker_selector)
        else:
            self._symbol_combo = QtWidgets.QComboBox()
            self._symbol_combo.addItems(self._symbols)
            self._symbol_combo.currentTextChanged.connect(self._switch_symbol)
            layout.addWidget(QtWidgets.QLabel("Symbol:"))
            layout.addWidget(self._symbol_combo)
        
        return widget
    
    def _on_ticker_selected(self, ticker: TickerInfo | None) -> None:
        """Handle ticker selection from dropdown."""
        if ticker and self._on_ticker_change:
            self._on_ticker_change(ticker)

    def _switch_symbol(self, symbol: str) -> None:
        if symbol not in self._states:
            return
        self._current_symbol = symbol
        state = self._states[symbol]
        self._combined_chart.set_bars(state.bars[-120:])
        vwap_val = state.vwap.get(symbol)
        if vwap_val is not None:
            pass  # TODO: Add VWAP to combined chart
        if state.latest_feature:
            self._decision.update_fields(state.latest_feature)
        dom = state.book.get_dom()
        self._dom.update_dom(bids=dom["bids"], asks=dom["asks"])
        self._combined_chart.update_depth(bids=dom["bids"], asks=dom["asks"])
    
    def reset_symbol_state(self, symbol: str) -> None:
        """Reset all state for a symbol (for ticker switching)."""
        if symbol in self._states:
            state = self._states[symbol]
            state.book = L2BookTop10(max_levels=10, tick_size=state.book.tick_size)
            state.candles = CandleAggregator([60])
            state.vwap = VwapCalculator()
            state.bars.clear()
            state.latest_quote = None
            state.latest_feature = None
            state.last_quote_ts = None
            state.depth_gap_count = 0
            state.unknown_aggressor_count = 0
            state.total_trades = 0

    def _apply_theme(self) -> None:
        font = QtGui.QFont()
        font.setFamily("IBM Plex Sans")
        font.setPointSize(10)
        self.setFont(font)
        palette = self.palette()
        palette.setColor(QtGui.QPalette.Window, QtGui.QColor("#f6f1ea"))
        palette.setColor(QtGui.QPalette.Base, QtGui.QColor("#f6f1ea"))
        palette.setColor(QtGui.QPalette.Text, QtGui.QColor("#243238"))
        self.setPalette(palette)


class EventBridge(QtCore.QObject):
    """Qt signal bridge for event bus callbacks."""

    event_received = QtCore.Signal(object)

    def publish(self, event: Any) -> None:
        self.event_received.emit(event)

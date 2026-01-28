"""DOM ladder widget (top-10)."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets


class DomWidget(QtWidgets.QTableWidget):
    """DOM ladder with 10 levels per side."""

    def __init__(self) -> None:
        super().__init__(10, 4)
        self.setHorizontalHeaderLabels(["Bid Sz", "Bid Px", "Ask Px", "Ask Sz"])
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        self.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.setAlternatingRowColors(True)
        self.setStyleSheet(
            "QTableWidget { background: #f6f1ea; gridline-color: #d6c7b0; }"
            "QHeaderView::section { background: #efe6d8; color: #243238; }"
        )

    def update_dom(
        self,
        *,
        bids: list[tuple[float, float]],
        asks: list[tuple[float, float]],
    ) -> None:
        for row in range(10):
            bid_px, bid_sz = self._get_level(bids, row)
            ask_px, ask_sz = self._get_level(asks, row)
            self._set_item(row, 0, bid_sz)
            self._set_item(row, 1, bid_px)
            self._set_item(row, 2, ask_px)
            self._set_item(row, 3, ask_sz)

    def _set_item(self, row: int, col: int, value: float | None) -> None:
        text = "" if value is None else f"{value:.2f}" if col in {1, 2} else f"{value:.0f}"
        item = QtWidgets.QTableWidgetItem(text)
        item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.setItem(row, col, item)

    @staticmethod
    def _get_level(
        levels: list[tuple[float, float]],
        idx: int,
    ) -> tuple[float | None, float | None]:
        if idx < len(levels):
            return levels[idx][0], levels[idx][1]
        return None, None

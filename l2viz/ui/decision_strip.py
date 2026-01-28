"""Decision strip widget."""

from __future__ import annotations

from PySide6 import QtWidgets


class DecisionStrip(QtWidgets.QWidget):
    """Compact summary of key feature outputs."""

    def __init__(self) -> None:
        super().__init__()
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        self._status = QtWidgets.QLabel("Status: --")
        self._vwap = QtWidgets.QLabel("VWAP: --")
        self._pdh = QtWidgets.QLabel("PDH/PDL: --")
        self._pull = QtWidgets.QLabel("Pull: --")
        self._refill = QtWidgets.QLabel("Refill: --")
        self._cvd = QtWidgets.QLabel("CVD 10s/30s: --")
        self._sweep = QtWidgets.QLabel("Sweep: --")
        for label in (
            self._status,
            self._vwap,
            self._pdh,
            self._pull,
            self._refill,
            self._cvd,
            self._sweep,
        ):
            label.setStyleSheet("color: #243238; font-weight: 600;")
            layout.addWidget(label)
        layout.addStretch(1)
        self.setStyleSheet("background: #efe6d8; border-top: 1px solid #d6c7b0;")

    def update_fields(self, fields: dict) -> None:
        status = fields.get("level_status", "NONE")
        self._status.setText(f"Status: {status}")
        vwap = fields.get("vwap")
        self._vwap.setText(f"VWAP: {vwap:.2f}" if vwap is not None else "VWAP: --")
        pdh = fields.get("pdh")
        pdl = fields.get("pdl")
        if pdh is not None or pdl is not None:
            pdh_text = f"{pdh:.2f}" if pdh is not None else "--"
            pdl_text = f"{pdl:.2f}" if pdl is not None else "--"
            self._pdh.setText(f"PDH/PDL: {pdh_text}/{pdl_text}")
        else:
            self._pdh.setText("PDH/PDL: --")
        pull = fields.get("pull_ratio")
        self._pull.setText(f"Pull: {pull:.2f}" if pull is not None else "Pull: --")
        refill = fields.get("refill_count")
        self._refill.setText(f"Refill: {refill}" if refill is not None else "Refill: --")
        cvd10 = fields.get("cvd_10s")
        cvd30 = fields.get("cvd_30s")
        if cvd10 is not None and cvd30 is not None:
            self._cvd.setText(f"CVD 10s/30s: {cvd10}/{cvd30}")
        else:
            self._cvd.setText("CVD 10s/30s: --")
        sweep = fields.get("sweep_flag")
        self._sweep.setText(f"Sweep: {sweep}" if sweep is not None else "Sweep: --")

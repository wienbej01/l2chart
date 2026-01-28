#!/usr/bin/env python3
"""Manual test for ticker switching in UI.

Run this to verify:
1. Ticker dropdown shows available tickers
2. Selecting a ticker resets state
3. UI updates correctly after switch
"""

import sys
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from l2viz.ui.app import run_ui

if __name__ == "__main__":
    session_path = "./recordings/date=2026-01-27/session_id=20260127_1769570293"
    
    print("=" * 60)
    print("MANUAL TEST: Ticker Switching")
    print("=" * 60)
    print()
    print("Instructions:")
    print("1. UI should show a ticker dropdown in the header")
    print("2. Dropdown should list available tickers (GM, INTC, NTLA)")
    print("3. Select different tickers from dropdown")
    print("4. Verify charts/DOM reset when switching")
    print("5. Check console for 'Switching to: <symbol>' messages")
    print()
    print("Starting replay UI...")
    print("=" * 60)
    
    exit_code = run_ui(
        mode="replay",
        symbols=None,  # Will load from session
        date=None,
        raw_l2_dir=None,
        session_path=session_path,
        speed=1.0,
        jump_to=None,
        tick_size=0.01,
        cadence_ms=200,
        poll_interval=0.1,
    )
    
    sys.exit(exit_code)

"""Fetch bar data from Polygon API."""

from __future__ import annotations

import os
from datetime import datetime, timedelta

import requests

from l2viz.core.schemas import Bar


class PolygonBarFetcher:
    """Fetch 1/2/5 minute bars from Polygon API."""

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("POLYGON_API_KEY")
        self.base_url = "https://api.polygon.io"

    def fetch_bars(
        self,
        symbol: str,
        interval_minutes: int = 1,
        lookback_hours: int = 4,
    ) -> list[Bar]:
        """Fetch recent bars for symbol."""
        if not self.api_key:
            return []

        # Calculate time range
        end = datetime.now()
        start = end - timedelta(hours=lookback_hours)

        # Polygon API endpoint
        url = f"{self.base_url}/v2/aggs/ticker/{symbol}/range/{interval_minutes}/minute/{start.strftime('%Y-%m-%d')}/{end.strftime('%Y-%m-%d')}"

        params = {"adjusted": "true", "sort": "asc", "limit": 5000, "apiKey": self.api_key}

        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            bars = []
            if data.get("results"):
                for result in data["results"]:
                    bar = Bar(
                        bar_start_ts=result["t"] / 1000.0,
                        bar_end_ts=(result["t"] + interval_minutes * 60 * 1000) / 1000.0,
                        symbol=symbol,
                        o=result["o"],
                        h=result["h"],
                        l=result["l"],
                        c=result["c"],
                        v=result["v"],
                    )
                    bars.append(bar)
            return bars
        except Exception as e:
            print(f"Error fetching bars from Polygon: {e}")
            return []

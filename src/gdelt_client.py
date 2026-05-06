import time
from datetime import datetime
from typing import Dict, List

import pandas as pd
import requests

GDELT_BASE = "https://api.gdeltproject.org/api/v2/doc/doc"


class GDELTClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "PropagandaChecker/1.0"

    @staticmethod
    def _fmt(d) -> str:
        if isinstance(d, datetime):
            return d.strftime("%Y%m%d%H%M%S")
        return f"{d.year:04d}{d.month:02d}{d.day:02d}000000"

    def _get(self, params: dict, retries: int = 3):
        for attempt in range(retries):
            try:
                r = self.session.get(GDELT_BASE, params=params, timeout=30)
                r.raise_for_status()
                return r.json()
            except Exception:
                if attempt < retries - 1:
                    time.sleep(2 ** attempt)
        return None

    def search_articles(self, query: str, start, end, max_records: int = 250) -> List[Dict]:
        data = self._get({
            "query": query,
            "mode": "artlist",
            "maxrecords": max_records,
            "format": "json",
            "startdatetime": self._fmt(start),
            "enddatetime": self._fmt(end),
            "sort": "DateDesc",
        })
        if not data:
            return []
        return data.get("articles") or []

    def get_timeline(self, query: str, start, end) -> pd.DataFrame:
        data = self._get({
            "query": query,
            "mode": "timelinevolraw",
            "format": "json",
            "startdatetime": self._fmt(start),
            "enddatetime": self._fmt(end),
        })
        if not data or not data.get("timeline"):
            return pd.DataFrame(columns=["date", "count"])

        rows = data["timeline"][0].get("data") or []
        if not rows:
            return pd.DataFrame(columns=["date", "count"])

        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"].astype(str), format="%Y%m%d%H%M%S", errors="coerce")
        df["count"] = pd.to_numeric(df["value"], errors="coerce").fillna(0)
        df = df[["date", "count"]].dropna(subset=["date"])
        df = df.set_index("date").resample("D")["count"].sum().reset_index()
        return df

    def get_country_coverage(self, query: str, start, end) -> Dict[str, int]:
        data = self._get({
            "query": query,
            "mode": "timelinecountryraw",
            "format": "json",
            "startdatetime": self._fmt(start),
            "enddatetime": self._fmt(end),
        })
        if not data or not data.get("timeline"):
            return {}

        counts: Dict[str, int] = {}
        for series in data["timeline"]:
            country = (series.get("geo") or "").strip()
            if not country:
                continue
            total = sum(item.get("value", 0) for item in series.get("data") or [])
            if total > 0:
                counts[country] = counts.get(country, 0) + int(total)
        return counts

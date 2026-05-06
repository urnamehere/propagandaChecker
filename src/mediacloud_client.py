from datetime import datetime, date
from typing import Dict, List
from urllib.parse import urlparse

import pandas as pd
import requests

MC_BASE = "https://api.mediacloud.org/api/v2"


class MediaCloudClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "PropagandaChecker/1.0"

    def _solr_date(self, d) -> str:
        if isinstance(d, datetime):
            return d.strftime("%Y-%m-%dT%H:%M:%SZ")
        return f"{d.year:04d}-{d.month:02d}-{d.day:02d}T00:00:00Z"

    def _date_filter(self, start, end) -> str:
        return f"publish_date:[{self._solr_date(start)} TO {self._solr_date(end)}]"

    def _get(self, endpoint: str, params: dict):
        params["key"] = self.api_key
        try:
            r = self.session.get(f"{MC_BASE}{endpoint}", params=params, timeout=30)
            if r.status_code == 401:
                raise ValueError("Invalid or expired Media Cloud API key. Get a free key at mediacloud.org.")
            if r.status_code == 403:
                raise ValueError("Media Cloud API key does not have permission for this request.")
            r.raise_for_status()
            return r.json()
        except ValueError:
            raise
        except Exception as e:
            return None

    def search_stories(self, query: str, start, end, rows: int = 100) -> List[Dict]:
        data = self._get("/stories/list", {
            "q": query,
            "fq": self._date_filter(start, end),
            "rows": rows,
            "sort": "publish_date desc",
        })
        if data is None:
            return []
        if isinstance(data, list):
            return data
        # Handle Solr-style wrapper
        for key in ("stories", "docs"):
            if key in data:
                v = data[key]
                return v if isinstance(v, list) else []
        if "response" in data:
            resp = data["response"]
            return resp.get("docs", []) if isinstance(resp, dict) else []
        return []

    def get_story_count(self, query: str, start, end) -> int:
        data = self._get("/stories/count", {
            "q": query,
            "fq": self._date_filter(start, end),
        })
        if not data:
            return 0
        return int(data.get("count", 0))

    def get_timeline(self, query: str, start, end) -> pd.DataFrame:
        stories = self.search_stories(query, start, end, rows=500)
        if not stories:
            return pd.DataFrame(columns=["date", "count"])

        pub_dates = []
        for s in stories:
            raw = s.get("publish_date") or s.get("date_published") or ""
            if raw:
                try:
                    pub_dates.append(pd.to_datetime(raw).normalize())
                except Exception:
                    pass

        if not pub_dates:
            return pd.DataFrame(columns=["date", "count"])

        counts = (
            pd.Series(pub_dates)
            .value_counts()
            .sort_index()
            .reset_index()
        )
        counts.columns = ["date", "count"]
        counts["date"] = pd.to_datetime(counts["date"])
        return counts

    @staticmethod
    def extract_domain(story: dict) -> str:
        name = story.get("media_name", "").strip()
        if name:
            return name.lower()
        url = story.get("url", "") or story.get("media_url", "")
        if url:
            try:
                return urlparse(url).netloc.lower().replace("www.", "")
            except Exception:
                pass
        return "unknown"

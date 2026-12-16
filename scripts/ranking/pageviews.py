"""Wikipedia pageview windows, parsing, and disk cache."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from config import RankingConfig
from httpclient import WikiError, WikimediaSession
from mathutil import median


@dataclass(frozen=True)
class MonthWindow:
    start: date
    end: date

    def api_token(self, day: date) -> str:
        return day.strftime("%Y%m%d")


@dataclass
class PageviewSeries:
    title: str
    status: str
    months: dict[str, int]
    error: str | None = None

    @property
    def observed_months(self) -> int:
        return len(self.months)

    def median_views(self) -> float | None:
        if not self.months:
            return None
        return median(list(self.months.values()))


def complete_month_window(today: date, months: int) -> MonthWindow:
    """The last `months` complete calendar months. The current month is excluded."""
    if months < 1:
        raise ValueError("lookback must be at least one month")
    end = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    year, month = end.year, end.month - (months - 1)
    while month <= 0:
        month += 12
        year -= 1
    return MonthWindow(date(year, month, 1), end)


def parse_pageviews(payload: dict) -> dict[str, int]:
    months: dict[str, int] = {}
    for item in payload.get("items", []):
        stamp = str(item.get("timestamp", ""))
        views = item.get("views")
        if len(stamp) < 6 or not isinstance(views, int) or views < 0:
            continue
        months[f"{stamp[:4]}-{stamp[4:6]}"] = views
    return months


def pageview_url(cfg: RankingConfig, title: str, window: MonthWindow) -> str:
    article = quote(title.replace(" ", "_"), safe="()_,'-")
    return (
        f"{cfg.pageviews_endpoint}/{cfg.wiki_project}/{cfg.wiki_access}/"
        f"{cfg.wiki_agent}/{article}/{cfg.wiki_granularity}/"
        f"{window.api_token(window.start)}/{window.api_token(window.end)}"
    )


class PageviewCache:
    def __init__(self, root: Path):
        self.root = root

    def _path(self, title: str, window: MonthWindow) -> Path:
        key = f"{title}|{window.start.isoformat()}|{window.end.isoformat()}"
        digest = hashlib.sha256(key.encode()).hexdigest()[:20]
        return self.root / "pageviews" / f"{digest}.json"

    def get(self, title: str, window: MonthWindow) -> PageviewSeries | None:
        path = self._path(title, window)
        if not path.exists():
            return None
        payload = json.loads(path.read_text())
        if payload.get("title") != title:
            return None
        return PageviewSeries(title=title, status=payload["status"], months=dict(payload.get("months") or {}), error=payload.get("error"))

    def put(self, series: PageviewSeries, window: MonthWindow) -> None:
        path = self._path(series.title, window)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "title": series.title,
            "status": series.status,
            "months": series.months,
            "error": series.error,
            "start": window.start.isoformat(),
            "end": window.end.isoformat(),
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
        }, indent=2, sort_keys=True))


def fetch_pageviews(session: WikimediaSession, cfg: RankingConfig, title: str, window: MonthWindow, cache: PageviewCache | None, refresh: bool = False) -> PageviewSeries:
    if cache and cfg.cache_enabled and not refresh:
        cached = cache.get(title, window)
        if cached is not None and cached.status == "ok":
            return cached
    try:
        payload = session.request_json("GET", pageview_url(cfg, title, window))
    except WikiError as exc:
        series = PageviewSeries(title=title, status="fetch_failed", months={}, error=str(exc))
        return series
    months = parse_pageviews(payload)
    # Keep only months inside the requested complete window. Missing months stay
    # missing; they are not filled with zero.
    kept = {
        month: views for month, views in months.items()
        if window.start.isoformat()[:7] <= month <= window.end.isoformat()[:7]
    }
    series = PageviewSeries(title=title, status="ok", months=kept)
    if cache and cfg.cache_enabled:
        cache.put(series, window)
    return series

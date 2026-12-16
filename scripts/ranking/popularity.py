"""Global popularity from median monthly pageviews. Anchors are shared by every question."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from config import Anchors, RankingConfig
from identity import Identity
from mathutil import log1p_normalize, percentile
from pageviews import PageviewSeries


@dataclass(frozen=True)
class Popularity:
    player_id: str
    score: float
    raw_score: float | None
    median_views: float | None
    observed_months: int
    log_median: float | None
    quality: str
    provisional: bool
    wikipedia_title: str | None
    wikidata_id: str | None
    identity_status: str
    identity_method: str


def anchor_file(root: Path, version: str) -> Path:
    return root / f"anchors_{version}.json"


def read_anchors(path: Path) -> Anchors | None:
    if not path.exists():
        return None
    payload = json.loads(path.read_text())
    return Anchors(
        low_monthly_views=float(payload["low_monthly_views"]),
        high_monthly_views=float(payload["high_monthly_views"]),
        low_percentile=float(payload["low_percentile"]),
        high_percentile=float(payload["high_percentile"]),
        min_population=int(payload["min_population"]),
        source=str(payload.get("source") or "calibrated"),
    )


def write_anchors(path: Path, anchors: Anchors, population: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "low_monthly_views": anchors.low_monthly_views,
        "high_monthly_views": anchors.high_monthly_views,
        "low_percentile": anchors.low_percentile,
        "high_percentile": anchors.high_percentile,
        "min_population": anchors.min_population,
        "population": population,
        "source": anchors.source,
    }, indent=2, sort_keys=True))


def calibrate_anchors(medians: list[float], cfg: RankingConfig) -> Anchors | None:
    if len(medians) < cfg.anchors.min_population:
        return None
    return Anchors(
        low_monthly_views=percentile(medians, cfg.anchors.low_percentile),
        high_monthly_views=percentile(medians, cfg.anchors.high_percentile),
        low_percentile=cfg.anchors.low_percentile,
        high_percentile=cfg.anchors.high_percentile,
        min_population=cfg.anchors.min_population,
        source="calibrated",
    )


def popularity_for(identity: Identity, series: PageviewSeries | None, cfg: RankingConfig, anchors: Anchors) -> Popularity:
    if identity.method == "not_cached":
        return Popularity(
            player_id=identity.player_id, score=cfg.fallback["not_cached"], raw_score=None,
            median_views=None, observed_months=0, log_median=None, quality="not_cached",
            provisional=True, wikipedia_title=None, wikidata_id=None,
            identity_status="not_cached", identity_method="not_cached",
        )
    base = dict(
        player_id=identity.player_id,
        wikipedia_title=identity.wikipedia_title,
        wikidata_id=identity.wikidata_id,
        identity_status=identity.status,
        identity_method=identity.method,
    )
    if identity.status != "verified" or not identity.wikipedia_title:
        quality = identity.status if identity.status in cfg.fallback else "not_cached"
        return Popularity(
            score=cfg.fallback[quality], raw_score=None, median_views=None, observed_months=0,
            log_median=None, quality=quality, provisional=True, **base,
        )
    if series is None or series.status != "ok":
        return Popularity(
            score=cfg.fallback["fetch_failed"], raw_score=None, median_views=None,
            observed_months=0 if series is None else series.observed_months,
            log_median=None, quality="fetch_failed", provisional=True, **base,
        )
    observed = series.observed_months
    median_views = series.median_views()
    if median_views is None or observed < cfg.min_observed_months:
        return Popularity(
            score=cfg.fallback["insufficient_history"], raw_score=None, median_views=median_views,
            observed_months=observed, log_median=None, quality="limited_history", provisional=True, **base,
        )
    logged, raw = log1p_normalize(median_views, anchors.low_monthly_views, anchors.high_monthly_views)
    return Popularity(
        score=raw, raw_score=raw, median_views=median_views, observed_months=observed,
        log_median=logged, quality="verified", provisional=False, **base,
    )

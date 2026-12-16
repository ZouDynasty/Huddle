"""Shared numeric helpers. Thresholds and weights come from the caller."""
from __future__ import annotations

import math


def clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def saturate(value: float, point: float) -> float:
    if point <= 0:
        raise ValueError(f"saturation point must be positive, got {point}")
    return clip(value / point)


def median(values: list[float]) -> float:
    if not values:
        raise ValueError("median of an empty series")
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def percentile(values: list[float], p: float) -> float:
    if not values:
        raise ValueError("percentile of an empty series")
    if not 0 <= p <= 1:
        raise ValueError(f"percentile {p} is outside 0–1")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    k = (len(ordered) - 1) * p
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return float(ordered[lo])
    return ordered[lo] * (hi - k) + ordered[hi] * (k - lo)


def log1p_normalize(median_views: float, low_views: float, high_views: float) -> tuple[float, float]:
    """Return (log1p(median), clipped 0–1 score) using fixed view anchors."""
    if high_views <= low_views:
        raise ValueError("high anchor must be above the low anchor")
    if median_views < 0 or low_views < 0 or high_views < 0:
        raise ValueError("pageview anchors cannot be negative")
    logged = math.log1p(median_views)
    span = math.log1p(high_views) - math.log1p(low_views)
    return logged, clip((logged - math.log1p(low_views)) / span)


def obviousness(popularity: float, association: float, popularity_weight: float, association_weight: float) -> float:
    return clip(popularity_weight * popularity + association_weight * association)


def rarity(obvious: float) -> float:
    return 100.0 * (1.0 - clip(obvious))

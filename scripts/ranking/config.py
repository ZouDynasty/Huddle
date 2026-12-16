"""Load and validate ranking.toml. Scoring numbers are not hardcoded in callers."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from components import QUESTION_TYPES, association_errors

CONFIG_PATH = Path(__file__).resolve().parents[1] / "question_bank" / "ranking.toml"

AUTOMATIC_TIERS = ("hail_mary", "deep_shot", "slant", "checkdown")
YARD_KEYS = ("touchdown", "hail_mary", "deep_shot", "slant", "checkdown", "incomplete")
FALLBACK_KEYS = ("insufficient_history", "no_article", "ambiguous", "fetch_failed", "not_cached")


class ConfigError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Invalid ranking.toml:\n- " + "\n- ".join(errors))


@dataclass(frozen=True)
class AssociationSection:
    weights: dict[str, float]
    saturation: dict[str, float]


@dataclass(frozen=True)
class Anchors:
    low_monthly_views: float
    high_monthly_views: float
    low_percentile: float
    high_percentile: float
    min_population: int
    source: str


@dataclass(frozen=True)
class RankingConfig:
    version: str
    enabled: bool
    popularity_weight: float
    association_weight: float
    wiki_project: str
    wiki_access: str
    wiki_agent: str
    wiki_granularity: str
    lookback_months: int
    wiki_aggregation: str
    requests_per_second: float
    max_retries: int
    cache_enabled: bool
    batch_size: int
    max_failure_fraction: float
    pageviews_endpoint: str
    sparql_endpoint: str
    search_endpoint: str
    pfr_property: str
    football_occupation: str
    disambiguation_item: str
    require_birth_precision: str
    birth_precision_day: int
    search_limit: int
    suffixes: tuple[str, ...]
    popularity_transformation: str
    popularity_normalization: str
    min_observed_months: int
    anchors: Anchors
    fallback: dict[str, float]
    tier_max: dict[str, float]
    yards: dict[str, int]
    touchdown_manual_only: bool
    llm_enabled: bool
    top_n: int
    bottom_n: int
    outlier_high_popularity: float
    outlier_low_association: float
    association_fallback: float
    benchmarks: dict[str, dict[str, float]]
    association: dict[str, AssociationSection]
    source_path: Path

    def benchmark(self, scope: str, stat: str | None) -> float | None:
        if not stat:
            return None
        value = self.benchmarks.get(scope, {}).get(stat)
        return None if value is None else float(value)

    def section(self, question_type: str) -> AssociationSection:
        return self.association[question_type]


def _table(raw: dict, key: str) -> dict:
    value = raw.get(key)
    if not isinstance(value, dict):
        raise KeyError(key)
    return value


def _require(errors: list[str], ok: bool, message: str) -> None:
    if not ok:
        errors.append(message)


def load_config(path: Path | None = None) -> RankingConfig:
    path = path or CONFIG_PATH
    with path.open("rb") as handle:
        raw = tomllib.load(handle)
    errors: list[str] = []
    try:
        ranking = _table(raw, "ranking")
        weights = _table(raw, "weights")
        wiki = _table(raw, "wikipedia")
        identity = _table(raw, "identity")
        popularity = _table(raw, "popularity")
        anchor_raw = _table(popularity, "anchors")
        fallback = _table(popularity, "fallback")
        tiers = _table(raw, "tiers")
        yards = _table(raw, "yards")
        touchdown = _table(raw, "touchdown")
        llm = _table(raw, "llm")
        reporting = _table(raw, "reporting")
        outliers = _table(reporting, "outliers")
        association = _table(raw, "association")
        benchmarks = _table(raw, "benchmarks")
    except KeyError as exc:
        raise ConfigError([f"missing table {exc}"]) from None

    pop_w = float(weights.get("popularity", -1))
    assoc_w = float(weights.get("association", -1))
    _require(errors, abs((pop_w + assoc_w) - 1.0) <= 1e-6, "[weights] popularity + association must sum to 1")
    _require(errors, 0 <= pop_w <= 1 and 0 <= assoc_w <= 1, "[weights] must be between 0 and 1")
    _require(errors, bool(ranking.get("version")), "[ranking] version is required")
    _require(errors, ranking.get("enabled") is True, "[ranking] enabled must be true to score")
    _require(errors, wiki.get("project") == "en.wikipedia.org", "[wikipedia] project must be en.wikipedia.org")
    _require(errors, wiki.get("access") == "all-access", "[wikipedia] access must be all-access")
    _require(errors, wiki.get("agent") == "user", "[wikipedia] agent must be user")
    _require(errors, wiki.get("granularity") == "monthly", "[wikipedia] granularity must be monthly")
    _require(errors, wiki.get("aggregation") == "median", "[wikipedia] aggregation must be median")
    _require(errors, popularity.get("transformation") == "log1p", "[popularity] transformation must be log1p")
    _require(errors, popularity.get("normalization") == "global_fixed", "[popularity] normalization must be global_fixed")
    _require(errors, int(wiki.get("lookback_months", 0)) >= 1, "[wikipedia] lookback_months must be >= 1")
    _require(errors, float(wiki.get("requests_per_second", 0)) > 0, "[wikipedia] requests_per_second must be > 0")
    _require(errors, int(wiki.get("max_retries", -1)) >= 0, "[wikipedia] max_retries must be >= 0")
    _require(errors, int(wiki.get("batch_size", 0)) >= 1, "[wikipedia] batch_size must be >= 1")
    _require(errors, 0 <= float(wiki.get("max_failure_fraction", -1)) <= 1, "[wikipedia] max_failure_fraction must be 0–1")
    _require(errors, identity.get("require_birth_precision") == "day", "[identity] biographical matches require a day-precision birth date")
    _require(errors, bool(re.fullmatch(r"P[0-9]+", str(identity.get("pfr_property", "")))), "[identity] pfr_property must look like P3561")
    _require(errors, bool(re.fullmatch(r"Q[0-9]+", str(identity.get("football_occupation", "")))), "[identity] football_occupation must look like Q19204627")
    _require(errors, bool(re.fullmatch(r"Q[0-9]+", str(identity.get("disambiguation_item", "")))), "[identity] disambiguation_item must look like Q4167410")
    suffixes = identity.get("suffixes")
    _require(errors, isinstance(suffixes, list) and all(isinstance(s, str) and s for s in suffixes), "[identity] suffixes must be a list of strings")
    _require(errors, int(popularity.get("min_observed_months", 0)) >= 1, "[popularity] min_observed_months must be >= 1")
    low = float(anchor_raw.get("low_monthly_views", 0))
    high = float(anchor_raw.get("high_monthly_views", 0))
    _require(errors, 0 <= low < high, "[popularity.anchors] high_monthly_views must be above low_monthly_views")
    _require(errors, 0 <= float(anchor_raw.get("low_percentile", -1)) < float(anchor_raw.get("high_percentile", -1)) <= 1, "[popularity.anchors] percentiles must satisfy 0 <= low < high <= 1")
    _require(errors, int(anchor_raw.get("min_population", 0)) >= 1, "[popularity.anchors] min_population must be >= 1")
    for key in FALLBACK_KEYS:
        value = fallback.get(key)
        _require(errors, isinstance(value, (int, float)) and 0 < float(value) < 1, f"[popularity.fallback] {key} must be between 0 and 1, exclusive, so missing data is not zero and not a superstar")
    hail = float(tiers.get("hail_mary_max_obviousness", 0))
    deep = float(tiers.get("deep_shot_max_obviousness", 0))
    slant = float(tiers.get("slant_max_obviousness", 0))
    _require(errors, 0 < hail < deep < slant < 1, "[tiers] bounds must satisfy 0 < hail mary < deep shot < slant < 1")
    for key in YARD_KEYS:
        _require(errors, key in yards, f"[yards] missing {key}")
    if "incomplete" in yards:
        _require(errors, int(yards["incomplete"]) == 0, "[yards] incomplete must be 0")
    for key in YARD_KEYS:
        if key == "incomplete" or key not in yards:
            continue
        _require(errors, int(yards[key]) > 0, f"[yards] {key} must be > 0")
    _require(errors, touchdown.get("manual_only") is True, "[touchdown] manual_only must be true; Touchdown is never assigned automatically")
    _require(errors, llm.get("enabled") is False, "[llm] enabled must be false; LLM ranking is not implemented")
    _require(errors, int(reporting.get("top_n", 0)) >= 1 and int(reporting.get("bottom_n", 0)) >= 1, "[reporting] top_n and bottom_n must be >= 1")
    errors.extend(association_errors(association))
    for scope, table in benchmarks.items():
        if not isinstance(table, dict):
            errors.append(f"[benchmarks.{scope}] must be a table of statistics")
            continue
        for stat, value in table.items():
            if not isinstance(value, (int, float)) or float(value) <= 0:
                errors.append(f"[benchmarks.{scope}.{stat}] must be > 0")
    if errors:
        raise ConfigError(errors)

    sections = {
        qtype: AssociationSection(
            weights={k: float(v) for k, v in association[qtype]["weights"].items()},
            saturation={k: float(v) for k, v in association[qtype]["saturation"].items()},
        )
        for qtype in QUESTION_TYPES
    }
    return RankingConfig(
        version=str(ranking["version"]),
        enabled=True,
        popularity_weight=pop_w,
        association_weight=assoc_w,
        wiki_project=str(wiki["project"]),
        wiki_access=str(wiki["access"]),
        wiki_agent=str(wiki["agent"]),
        wiki_granularity=str(wiki["granularity"]),
        lookback_months=int(wiki["lookback_months"]),
        wiki_aggregation=str(wiki["aggregation"]),
        requests_per_second=float(wiki["requests_per_second"]),
        max_retries=int(wiki["max_retries"]),
        cache_enabled=bool(wiki["cache_enabled"]),
        batch_size=int(wiki["batch_size"]),
        max_failure_fraction=float(wiki["max_failure_fraction"]),
        pageviews_endpoint=str(wiki["pageviews_endpoint"]).rstrip("/"),
        sparql_endpoint=str(wiki["sparql_endpoint"]),
        search_endpoint=str(wiki["search_endpoint"]),
        pfr_property=str(identity["pfr_property"]),
        football_occupation=str(identity["football_occupation"]),
        disambiguation_item=str(identity["disambiguation_item"]),
        require_birth_precision=str(identity["require_birth_precision"]),
        birth_precision_day=int(identity["birth_precision_day"]),
        search_limit=int(identity["search_limit"]),
        suffixes=tuple(str(s) for s in suffixes),
        popularity_transformation=str(popularity["transformation"]),
        popularity_normalization=str(popularity["normalization"]),
        min_observed_months=int(popularity["min_observed_months"]),
        anchors=Anchors(
            low_monthly_views=low,
            high_monthly_views=high,
            low_percentile=float(anchor_raw["low_percentile"]),
            high_percentile=float(anchor_raw["high_percentile"]),
            min_population=int(anchor_raw["min_population"]),
            source="config",
        ),
        fallback={k: float(fallback[k]) for k in FALLBACK_KEYS},
        tier_max={"hail_mary": hail, "deep_shot": deep, "slant": slant},
        yards={k: int(yards[k]) for k in YARD_KEYS},
        touchdown_manual_only=True,
        llm_enabled=False,
        top_n=int(reporting["top_n"]),
        bottom_n=int(reporting["bottom_n"]),
        outlier_high_popularity=float(outliers["high_popularity"]),
        outlier_low_association=float(outliers["low_association"]),
        association_fallback=float(association["fallback"]["score"]),
        benchmarks={scope: {stat: float(value) for stat, value in table.items()} for scope, table in benchmarks.items()},
        association=sections,
        source_path=path,
    )

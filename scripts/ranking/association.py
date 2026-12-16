"""Question-specific association. Scores use configured saturations, not within-question percentiles."""
from __future__ import annotations

from dataclasses import dataclass

from config import RankingConfig
from mathutil import clip, saturate

SEASON_SCOPE = {
    "season": "season",
    "team_season": "season",
    "specific_season": "season",
    "repeated": "season",
    "consecutive": "season",
    "combined_season": "season",
    "season_rank": "season",
    "game": "game",
    "recent_game": "game",
    "combined_game": "game",
    "playoff_game": "game",
    "super_bowl": "game",
    "playoff_season": "playoff",
    "career": "career",
    "career_rank": "career",
    "playoff_career": "playoff",
}


@dataclass(frozen=True)
class AssociationScore:
    score: float
    provisional: bool
    reason: str | None
    components: dict[str, float]
    evidence: str


def _fallback(cfg: RankingConfig, reason: str, evidence: str) -> AssociationScore:
    return AssociationScore(cfg.association_fallback, True, reason, {"fallback": cfg.association_fallback}, evidence)


def _blend(components: dict[str, float], weights: dict[str, float], evidence: str, provisional: bool = False, reason: str | None = None) -> AssociationScore:
    score = clip(sum(components[name] * weight for name, weight in weights.items()))
    return AssociationScore(score, provisional, reason, components, evidence)


def _stat_component(best: float, threshold: float, saturation: float, benchmark: float | None) -> float:
    if benchmark:
        return saturate(best, benchmark)
    if threshold <= 0:
        return 0.0
    return saturate(max(0.0, (best - threshold) / threshold), saturation)


def _fmt(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.1f}"
    return f"{int(value):,}"


def _count_list(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, list):
        return len(value)
    if isinstance(value, (int, float)):
        return int(value)
    return None


def _combined_strength(rows: list, conditions: list, cfg: RankingConfig, scope: str, saturation: float) -> float | None:
    if not rows or not conditions:
        return None
    best = 0.0
    saw = False
    for row in rows:
        stats = row.get("stats") if isinstance(row, dict) else None
        if not isinstance(stats, dict):
            continue
        parts = []
        for cond in conditions:
            stat = cond.get("statistic") or cond.get("stat")
            threshold = cond.get("threshold")
            if stat not in stats or threshold is None:
                parts = []
                break
            parts.append(_stat_component(float(stats[stat]), float(threshold), saturation, cfg.benchmark(scope, stat)))
        if parts:
            saw = True
            best = max(best, min(parts))
    return best if saw else None


def score_association(question_type: str, features: dict, cfg: RankingConfig) -> AssociationScore:
    if question_type not in cfg.association:
        return _fallback(cfg, f"no association strategy for {question_type}", "no strategy")
    section = cfg.section(question_type)
    weights = section.weights
    saturation = section.saturation
    stat = features.get("statistic")
    threshold = features.get("threshold")
    best = features.get("best_value")
    count = features.get("qualifying_count")
    scope = SEASON_SCOPE.get(question_type, "season")
    bench = cfg.benchmark(scope, stat)

    def margin() -> float | None:
        if best is None or threshold is None:
            return None
        return _stat_component(float(best), float(threshold), saturation.get("best_margin", saturation.get("career_total", 1.0)), bench)

    if question_type in {"season", "game", "playoff_season", "super_bowl"}:
        if count is None or margin() is None:
            return _fallback(cfg, "missing count or best value", "missing qualifying count or best value")
        components = {"qualifying_count": saturate(float(count), saturation["qualifying_count"]), "best_margin": margin() or 0.0}
        return _blend(components, weights, f"{_fmt(count)} qualifying, best {_fmt(best)} vs {_fmt(threshold)}")

    if question_type == "team_season":
        share_n = features.get("seasons_with_team")
        career_n = features.get("career_seasons")
        if count is None or margin() is None or share_n is None or not career_n:
            return _fallback(cfg, "missing team career length", "missing team stint or career length")
        share = saturate(float(share_n) / float(career_n), saturation["team_share"])
        components = {
            "qualifying_count": saturate(float(count), saturation["qualifying_count"]),
            "best_margin": margin() or 0.0,
            "team_share": share,
        }
        team = features.get("team_abbr") or "?"
        return _blend(components, weights, f"{_fmt(count)} seasons with {team}, {int(share_n)} of {int(career_n)} career seasons, best {_fmt(best)}")

    if question_type in {"career", "playoff_career"}:
        span = features.get("qualifying_count")
        if best is None or threshold is None or span is None:
            return _fallback(cfg, "missing career total", "missing career total")
        point = saturation["career_total"]
        total = _stat_component(float(best), float(threshold), point, bench if question_type == "career" else cfg.benchmark("playoff", stat) or bench)
        components = {"career_total": total}
        if question_type == "career":
            components["season_span"] = saturate(float(span), saturation["season_span"])
        return _blend(components, weights, f"total {_fmt(best)} vs threshold {_fmt(threshold)} across {_fmt(span)} seasons")

    if question_type == "recent_game":
        slots = features.get("performance_slots")
        recent = features.get("most_recent_season")
        end = features.get("coverage_end")
        if slots is None or recent is None or end is None:
            return _fallback(cfg, "missing recent-game position", "missing recent performance")
        years = max(0, int(end) - int(recent))
        components = {
            "appearances": saturate(float(slots), saturation["appearances"]),
            "recency": clip(1 - saturate(years, saturation["recency"])),
        }
        return _blend(components, weights, f"{_fmt(slots)} of the recent games, most recent season {int(recent)}")

    if question_type in {"combined_season", "combined_game"}:
        strength = _combined_strength(features.get("qualifying") or [], features.get("conditions") or [], cfg, scope, saturation["combined_strength"])
        if count is None or strength is None:
            return _fallback(cfg, "missing combined-stat rows", "missing per-season or per-game combined stats")
        components = {
            "qualifying_count": saturate(float(count), saturation["qualifying_count"]),
            "combined_strength": saturate(strength, saturation["combined_strength"]),
        }
        return _blend(components, weights, f"{_fmt(count)} times meeting every condition")

    if question_type in {"season_rank", "career_rank"}:
        rank = features.get("rank")
        if rank is None:
            return _fallback(cfg, "missing rank", "missing rank")
        component = clip(1 - (float(rank) - 1) / saturation["rank"])
        return _blend({"rank": component}, weights, f"rank {_fmt(rank)}, total {_fmt(best)}")

    if question_type == "specific_season":
        if margin() is None:
            return _fallback(cfg, "missing season value", "missing season value")
        return _blend({"best_margin": margin() or 0.0}, weights, f"{features.get('most_recent_season') or '?'} season value {_fmt(best)} vs {_fmt(threshold)}")

    if question_type == "repeated":
        required = features.get("required_seasons")
        if count is None or required is None or margin() is None:
            return _fallback(cfg, "missing repeated-season count", "missing repeated-season count")
        extra = max(0.0, float(count) - float(required))
        components = {"extra_seasons": saturate(extra, saturation["extra_seasons"]), "best_margin": margin() or 0.0}
        return _blend(components, weights, f"{_fmt(count)} seasons (needs {_fmt(required)}), best {_fmt(best)}")

    if question_type == "consecutive":
        longest = features.get("longest_streak")
        required = features.get("required_streak")
        streaks = features.get("qualifying_streaks")
        if longest is None or required is None or streaks is None or margin() is None:
            return _fallback(cfg, "missing streak length", "missing streak length")
        components = {
            "extra_streak": saturate(max(0.0, float(longest) - float(required)), saturation["extra_streak"]),
            "qualifying_streaks": saturate(float(streaks), saturation["qualifying_streaks"]),
            "best_margin": margin() or 0.0,
        }
        return _blend(components, weights, f"longest streak {_fmt(longest)} (needs {_fmt(required)}), {_fmt(streaks)} qualifying streaks")

    if question_type == "team_count":
        franchises = features.get("qualifying_count")
        if franchises is None:
            return _fallback(cfg, "missing franchise count", "missing franchise count")
        return _blend(
            {"franchises": saturate(float(franchises), saturation["franchises"])},
            weights,
            f"{_fmt(franchises)} franchises",
        )

    if question_type == "team_pair":
        by_team = features.get("seasons_by_team") or {}
        franchises = features.get("franchises") or []
        if len(franchises) != 2 or not isinstance(by_team, dict):
            return _fallback(cfg, "missing seasons for both teams", "missing seasons for both teams")
        lengths = [_count_list(by_team.get(team)) for team in franchises]
        if any(length is None for length in lengths):
            return _fallback(cfg, "missing seasons for both teams", "missing seasons for both teams")
        shorter = min(int(length or 0) for length in lengths)
        career_n = features.get("career_seasons")
        if not career_n:
            share = cfg.association_fallback
            provisional = True
            reason = "career length unavailable; shorter-team share uses the configured fallback"
        else:
            share = saturate((shorter / float(career_n)), saturation["shorter_share"])
            provisional = False
            reason = None
        components = {"shorter_stint": saturate(shorter, saturation["shorter_stint"]), "shorter_share": share}
        label = f"{franchises[0]} {lengths[0]} seasons, {franchises[1]} {lengths[1]} seasons"
        return _blend(components, weights, label, provisional, reason)

    if question_type == "playoff_game":
        if count is None or margin() is None:
            return _fallback(cfg, "missing playoff game", "missing playoff game")
        rounds = features.get("rounds") or []
        bowl = 1.0 if "SB" in rounds else 0.0
        components = {
            "qualifying_count": saturate(float(count), saturation["qualifying_count"]),
            "best_margin": margin() or 0.0,
            "super_bowl": bowl,
        }
        return _blend(components, weights, f"{_fmt(count)} playoff games, best {_fmt(best)}, rounds {', '.join(map(str, rounds)) or 'n/a'}")

    return _fallback(cfg, f"unhandled {question_type}", "unhandled question type")

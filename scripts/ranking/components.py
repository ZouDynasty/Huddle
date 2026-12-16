"""Question types and the association inputs each one is allowed to use."""
from __future__ import annotations

QUESTION_TYPES = (
    "season",
    "team_season",
    "career",
    "game",
    "recent_game",
    "combined_season",
    "combined_game",
    "season_rank",
    "career_rank",
    "specific_season",
    "repeated",
    "consecutive",
    "team_count",
    "team_pair",
    "playoff_game",
    "playoff_season",
    "playoff_career",
    "super_bowl",
)

# Components whose 0–1 value is not divided by a saturation point.
UNSCALED = {"super_bowl"}

COMPONENTS: dict[str, tuple[str, ...]] = {
    "season": ("qualifying_count", "best_margin"),
    "team_season": ("qualifying_count", "best_margin", "team_share"),
    "career": ("career_total", "season_span"),
    "game": ("qualifying_count", "best_margin"),
    "recent_game": ("appearances", "recency"),
    "combined_season": ("qualifying_count", "combined_strength"),
    "combined_game": ("qualifying_count", "combined_strength"),
    "season_rank": ("rank",),
    "career_rank": ("rank",),
    "specific_season": ("best_margin",),
    "repeated": ("extra_seasons", "best_margin"),
    "consecutive": ("extra_streak", "qualifying_streaks", "best_margin"),
    "team_count": ("franchises",),
    "team_pair": ("shorter_stint", "shorter_share"),
    "playoff_game": ("qualifying_count", "best_margin", "super_bowl"),
    "playoff_season": ("qualifying_count", "best_margin"),
    "playoff_career": ("career_total",),
    "super_bowl": ("qualifying_count", "best_margin"),
}


def association_errors(raw: dict) -> list[str]:
    errors: list[str] = []
    fallback = raw.get("fallback", {})
    score = fallback.get("score") if isinstance(fallback, dict) else None
    if not isinstance(score, (int, float)) or not 0 <= float(score) <= 1:
        errors.append("[association.fallback] score must be between 0 and 1")
    for qtype in QUESTION_TYPES:
        section = raw.get(qtype)
        if not isinstance(section, dict):
            errors.append(f"[association.{qtype}] is missing")
            continue
        weights = section.get("weights")
        saturation = section.get("saturation")
        if not isinstance(weights, dict) or not isinstance(saturation, dict):
            errors.append(f"[association.{qtype}] needs weights and saturation tables")
            continue
        expected = set(COMPONENTS[qtype])
        if set(weights) != expected:
            errors.append(
                f"[association.{qtype}.weights] must be exactly {', '.join(COMPONENTS[qtype])}"
            )
        needed = expected - UNSCALED
        if set(saturation) != needed:
            errors.append(
                f"[association.{qtype}.saturation] must be exactly {', '.join(sorted(needed))}"
            )
        if expected and abs(sum(float(v) for v in weights.values()) - 1.0) > 1e-6:
            errors.append(f"[association.{qtype}.weights] must sum to 1")
        for name, weight in weights.items():
            if not isinstance(weight, (int, float)) or float(weight) < 0:
                errors.append(f"[association.{qtype}.weights.{name}] must be >= 0")
        for name, point in saturation.items():
            if not isinstance(point, (int, float)) or float(point) <= 0:
                errors.append(f"[association.{qtype}.saturation.{name}] must be > 0")
    return errors

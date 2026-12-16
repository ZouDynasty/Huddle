"""Turn a stored question answer into the inputs an association strategy reads."""
from __future__ import annotations

import json
from decimal import Decimal
from typing import Any


def as_dict(value: Any) -> dict:
    if not value:
        return {}
    if isinstance(value, str):
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    if isinstance(value, dict):
        return value
    return {}


def _float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    return float(value)


def _int(value: Any) -> int | None:
    number = _float(value)
    if number is None:
        return None
    return int(number)


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, Decimal):
        return float(value)
    return value


def build_features(question: dict, answer: dict, career: dict | None = None) -> dict:
    meta = as_dict(answer.get("metadata"))
    params = as_dict(question.get("params"))
    definition = as_dict(params.get("definition"))
    streaks = meta.get("streaks") or []
    required_streak = _int(meta.get("required_streak") if meta.get("required_streak") is not None else definition.get("consecutive_seasons"))
    qualifying_streaks = None
    if isinstance(streaks, list) and required_streak is not None:
        qualifying_streaks = sum(
            1 for streak in streaks
            if isinstance(streak, dict) and _int(streak.get("length")) is not None and int(streak["length"]) >= required_streak
        )
    features = {
        "question_id": question.get("question_id"),
        "question_type": question.get("question_type"),
        "statistic": question.get("statistic"),
        "threshold": _float(question.get("threshold")),
        "team_abbr": question.get("team_abbr") or meta.get("team"),
        "coverage_end": _int(question.get("coverage_end")),
        "qualifying_count": _int(answer.get("qualifying_count")),
        "best_value": _float(answer.get("best_value")),
        "most_recent_season": _int(answer.get("most_recent_season")),
        "rank": _int(meta.get("rank")),
        "longest_streak": _int(meta.get("longest_streak")),
        "required_streak": required_streak,
        "required_seasons": _int(definition.get("min_qualifying_seasons")),
        "performance_slots": _int(meta.get("performance_slots") if meta.get("performance_slots") is not None else answer.get("qualifying_count")),
        "seasons_by_team": meta.get("seasons_by_team") or {},
        "qualifying": meta.get("qualifying") or [],
        "rounds": meta.get("rounds") or [],
        "conditions": definition.get("conditions") or [],
        "franchises": definition.get("franchises") or [],
        "qualifying_streaks": qualifying_streaks,
        "seasons_with_team": None,
        "career_seasons": None,
    }
    if career is not None:
        features["career_seasons"] = _int(career.get("seasons"))
        team = features["team_abbr"]
        by_team = career.get("by_team") or {}
        if team:
            features["seasons_with_team"] = int(by_team.get(team, 0))
    return features

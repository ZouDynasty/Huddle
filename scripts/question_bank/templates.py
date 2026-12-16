"""Load curated question definitions from questions.toml."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common import FIRST_SEASON, LAST_COMPLETED_SEASON

CONFIG_PATH = Path(__file__).with_name("questions.toml")

COVERAGE_LABEL = f"Regular seasons {FIRST_SEASON}–{LAST_COMPLETED_SEASON}"
CAREER_COVERAGE_NOTE = (
    f"Totals cover regular seasons {FIRST_SEASON}–{LAST_COMPLETED_SEASON} only; "
    "not complete all-time careers."
)
RANK_POLICY = (
    "Ranks use SQL RANK() (highest total = rank 1). Tied players share a rank, and every "
    "player with rank at or above the cutoff is included, so the answer set can be larger than N."
)

COVERAGE_NOTES = {
    "regular": COVERAGE_LABEL,
    "career": CAREER_COVERAGE_NOTE,
    "recent": "Recency is relative to the latest imported regular-season game.",
    "combined_season": f"Both bars in the same regular season, {FIRST_SEASON}–{LAST_COMPLETED_SEASON}.",
    "combined_game": "Both bars in the same regular-season game.",
    "season_rank": RANK_POLICY + " Single regular season only.",
    "career_rank": CAREER_COVERAGE_NOTE + " " + RANK_POLICY,
    "specific": "One regular season. Years are curated; not every season is generated.",
    "repeated": f"Counts distinct regular seasons (combined team totals), {FIRST_SEASON}–{LAST_COMPLETED_SEASON}.",
    "consecutive": f"Consecutive means season years differ by 1. A gap year breaks the streak. Window {FIRST_SEASON}–{LAST_COMPLETED_SEASON}.",
    "teams": (
        f"'Played for' means at least one regular-season game with a stat row for that franchise "
        f"in {FIRST_SEASON}–{LAST_COMPLETED_SEASON} (not a roster-only listing). "
        "Franchise relocations use current codes (OAK→LV, SD→LAC, STL→LA). "
        "Teams from before this window are unknown."
    ),
    "playoff_game": (
        f"Postseason games only, seasons {FIRST_SEASON}–{LAST_COMPLETED_SEASON}. "
        "Regular-season stats are excluded."
    ),
    "playoff_season": (
        f"One postseason only: the sum of that year's playoff games, seasons {FIRST_SEASON}–{LAST_COMPLETED_SEASON}."
    ),
    "super_bowl": (
        f"Super Bowl games only (game_type = SB), seasons {FIRST_SEASON}–{LAST_COMPLETED_SEASON}."
    ),
    "playoff_career": (
        f"Sum of postseason games in {FIRST_SEASON}–{LAST_COMPLETED_SEASON} only. "
        "Not a complete all-time playoff career."
    ),
}

STAT_LABELS = {
    "receiving_yards": "receiving yards",
    "receptions": "receptions",
    "receiving_tds": "receiving touchdowns",
    "rushing_yards": "rushing yards",
    "rushing_tds": "rushing touchdowns",
    "passing_yards": "passing yards",
    "passing_tds": "passing touchdowns",
    "def_sacks": "sacks",
    "def_interceptions": "interceptions",
    "scoring_tds": "rushing or receiving touchdowns",
    "franchises": "NFL franchises",
}

WHO = {
    "WR": "WR",
    "QB": "QB",
    "RB": "RB",
    "rusher": "rusher",
    "defender": "defender",
    "receiver": "receiver",
    "any": "player",
}

DEFENDER_POSITIONS = (
    "DE", "DT", "NT", "DL", "LB", "OLB", "ILB", "MLB",
    "CB", "DB", "S", "FS", "SS", "SAF",
)


@dataclass(frozen=True)
class Template:
    template_id: str
    question_type: str
    prompt_template: str
    statistic: str
    threshold: float
    position_mode: str
    expand_teams: bool = False
    season_type: str = "REG"
    recent_limit: int | None = None
    min_answers: int = 5
    coverage_note: str | None = None
    enabled: bool = True
    notes: str | None = None
    conditions: tuple[tuple[str, float], ...] = ()
    rank_n: int | None = None
    seasons: tuple[int, ...] = ()
    min_qualifying_seasons: int | None = None
    consecutive_seasons: int | None = None
    min_franchises: int | None = None
    franchises: tuple[str, ...] = ()
    game_type: str | None = None
    min_answers_solo: int = 1

    def definition(self) -> dict[str, Any]:
        return {
            "conditions": [{"statistic": s, "threshold": t} for s, t in self.conditions],
            "rank_n": self.rank_n,
            "rank_policy": (
                "RANK() descending. Ties share a rank. Every player with rank <= N is included, "
                "so the answer set can be larger than N."
            ) if self.rank_n else None,
            "seasons": list(self.seasons),
            "min_qualifying_seasons": self.min_qualifying_seasons,
            "consecutive_seasons": self.consecutive_seasons,
            "min_franchises": self.min_franchises,
            "franchises": list(self.franchises),
            "game_type": self.game_type,
            "min_answers_solo": self.min_answers_solo,
        }

    def as_row(self) -> dict[str, Any]:
        return {
            "template_id": self.template_id,
            "question_type": self.question_type,
            "prompt_template": self.prompt_template,
            "statistic": self.statistic,
            "threshold": self.threshold,
            "position_mode": self.position_mode,
            "expand_teams": self.expand_teams,
            "season_type": self.season_type,
            "recent_limit": self.recent_limit,
            "min_answers": self.min_answers,
            "coverage_note": self.coverage_note,
            "enabled": self.enabled,
            "notes": self.notes,
            "definition": self.definition(),
            "min_answers_solo": self.min_answers_solo,
        }


class _Keep(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _fmt(n: float) -> str:
    if float(n).is_integer():
        return f"{int(n):,}"
    return f"{n:g}"


def _opt_int(value: Any) -> int | None:
    return None if value is None else int(value)


def _load_raw() -> dict[str, Any]:
    with CONFIG_PATH.open("rb") as f:
        return tomllib.load(f)


def _question_to_template(raw: dict[str, Any], types: dict[str, Any]) -> Template:
    qtype = raw["type"]
    if qtype not in types:
        raise ValueError(f"{raw.get('id')}: unknown question type {qtype}")
    spec = types[qtype]
    position = raw["position"]
    conditions = tuple(
        (c["stat"], float(c["threshold"])) for c in raw.get("conditions", [])
    )
    if conditions:
        stat = conditions[0][0]
        threshold = conditions[0][1]
        stat_label = raw.get("stat_label") or raw["conditions"][0].get("label") or STAT_LABELS[stat]
        second = raw["conditions"][1]
        stat_label_2 = second.get("label") or STAT_LABELS[second["stat"]]
        threshold_2 = _fmt(float(second["threshold"]))
    else:
        stat = raw.get("stat", "franchises")
        rank_n = raw.get("rank_n")
        if rank_n is not None:
            threshold = float(rank_n)
        elif "threshold" in raw:
            threshold = float(raw["threshold"])
        else:
            threshold = float(len(raw.get("franchises", [])) or 0)
        stat_label = raw.get("stat_label") or STAT_LABELS[stat]
        stat_label_2 = ""
        threshold_2 = ""
    rank_n = _opt_int(raw.get("rank_n"))
    if rank_n is not None:
        threshold = float(rank_n)
    franchises = tuple(raw.get("franchises", []))
    min_franchises = _opt_int(raw.get("min_franchises"))
    if qtype == "team_count":
        min_franchises = int(threshold)
    prompt = raw.get("prompt") or spec["prompt"]
    who = raw.get("who") or WHO[position]
    fields: dict[str, Any] = {
        "threshold": _fmt(threshold),
        "threshold_2": threshold_2,
        "stat_label": stat_label,
        "stat_label_2": stat_label_2,
        "who": who,
        "article": "an" if who == "RB" else "a",
        "start": str(FIRST_SEASON),
        "end": str(LAST_COMPLETED_SEASON),
        "count": raw.get("min_qualifying_seasons", ""),
        "streak_phrase": raw.get("streak_phrase", ""),
        "teams_label": raw.get("teams_label", ""),
    }
    if qtype != "recent_game":
        fields["n"] = rank_n or spec.get("recent_limit") or ""
    text = prompt.format_map(_Keep(fields))
    coverage_key = spec["coverage"]
    return Template(
        template_id=raw["id"],
        question_type=qtype,
        prompt_template=text,
        statistic=stat,
        threshold=threshold,
        position_mode=position,
        expand_teams=bool(spec.get("expand_teams", False)),
        season_type=spec.get("season_type", "REG"),
        recent_limit=_opt_int(spec.get("recent_limit")),
        min_answers=int(raw.get("min_answers", spec.get("min_answers", 5))),
        coverage_note=COVERAGE_NOTES[coverage_key],
        enabled=bool(raw.get("enabled", True)),
        notes=raw.get("notes"),
        conditions=conditions,
        rank_n=rank_n,
        seasons=tuple(int(y) for y in raw.get("seasons", [])),
        min_qualifying_seasons=_opt_int(raw.get("min_qualifying_seasons")),
        consecutive_seasons=_opt_int(raw.get("consecutive_seasons")),
        min_franchises=min_franchises,
        franchises=franchises,
        game_type=spec.get("game_type"),
        min_answers_solo=int(raw.get("min_answers_solo", spec.get("min_answers_solo", 1))),
    )


def curated_templates() -> list[Template]:
    data = _load_raw()
    types = data["types"]
    return [_question_to_template(q, types) for q in data["questions"]]


TEMPLATES_BY_ID = {t.template_id: t for t in curated_templates()}

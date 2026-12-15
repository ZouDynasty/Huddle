"""The single list of statistics we store, and how they map to nflreadpy columns.

Everything that touches stat columns (transform, loader, validation, SQL
migration tests) reads this list, so a column is added in exactly one place
(plus the matching line in database/migrations/).

Naming rule: keep nflreadpy's column name unless it is ambiguous once the
columns sit side by side in one table. Renames and derived columns are marked
below and documented in the README.

agg:
    "sum" - additive counts/yards. Season = sum of games.
    "max" - "longest" fields. Season = max of games (never summed).
era_dependent:
    The source stores 0 (not NULL) when a stat was simply not recorded in
    that era, and sometimes leaves a handful of stray non-zero values (e.g.
    `targets` has 3-17 non-zero rows per season in 2003-2008 vs ~4,000 when
    recorded). For these columns a season is treated as "not recorded" when
    the share of player-game rows with a non-zero value is below `min_rate`,
    and the whole season is stored as NULL instead of misleading zeros.
    `min_rate` is about a third of the lowest rate seen in well-recorded
    seasons (see data_coverage / the validation report for the real rates).
    Other columns keep source zeros: they are legitimately zero most of the
    time (e.g. a 60+ yard field goal), so zeros there cannot be told apart
    from "recorded, none happened".
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Stat:
    db: str  # column name in PostgreSQL
    src: str | None  # nflreadpy column (None => derived, see transform.py)
    category: str  # offense | defense | special_teams
    sql_type: str = "smallint"
    agg: str = "sum"
    era_dependent: bool = False
    min_rate: float = 0.0  # only used when era_dependent


NUM = "numeric(5,1)"  # half sacks exist

STATS: list[Stat] = [
    # ---- offense ----------------------------------------------------------
    Stat("pass_completions", "completions", "offense"),  # renamed
    Stat("pass_attempts", "attempts", "offense"),  # renamed
    Stat("passing_yards", "passing_yards", "offense"),
    Stat("passing_tds", "passing_tds", "offense"),
    Stat("passing_interceptions", "passing_interceptions", "offense"),
    Stat("sacks_suffered", "sacks_suffered", "offense"),
    Stat("sack_yards_lost", "sack_yards_lost", "offense"),
    Stat("rushing_attempts", "carries", "offense"),  # renamed
    Stat("rushing_yards", "rushing_yards", "offense"),
    Stat("rushing_tds", "rushing_tds", "offense"),
    Stat("targets", "targets", "offense", era_dependent=True, min_rate=0.10),
    Stat("receptions", "receptions", "offense"),
    Stat("receiving_yards", "receiving_yards", "offense"),
    Stat("receiving_tds", "receiving_tds", "offense"),
    Stat("receiving_air_yards", "receiving_air_yards", "offense", era_dependent=True, min_rate=0.10),
    Stat("receiving_yards_after_catch", "receiving_yards_after_catch", "offense", era_dependent=True, min_rate=0.08),
    Stat("fumbles", "fumbles_total", "offense"),  # renamed: all of the player's fumbles
    Stat("fumbles_lost", "fumbles_lost_total", "offense"),  # renamed
    # ---- defense ----------------------------------------------------------
    Stat("def_tackles_solo", "def_tackles_solo", "defense"),
    Stat("def_tackle_assists", "def_tackle_assists", "defense"),  # "assisted tackles"
    Stat("def_tackles_combined", None, "defense"),  # DERIVED: solo + assists
    Stat("def_tackles_for_loss", "def_tackles_for_loss", "defense", era_dependent=True, min_rate=0.03),
    Stat("def_qb_hits", "def_qb_hits", "defense", era_dependent=True, min_rate=0.02),
    Stat("def_sacks", "def_sacks", "defense", NUM),
    Stat("def_interceptions", "def_interceptions", "defense"),
    Stat("def_interception_yards", "def_interception_yards", "defense"),
    Stat("def_pass_defended", "def_pass_defended", "defense"),
    Stat("def_fumbles_forced", "def_fumbles_forced", "defense"),
    Stat("fumble_recovery_own", "fumble_recovery_own", "defense"),
    Stat("fumble_recovery_opp", "fumble_recovery_opp", "defense"),
    Stat("fumble_recovery_tds", "fumble_recovery_tds", "defense"),
    Stat("def_tds", "def_tds", "defense"),
    Stat("def_safeties", "def_safeties", "defense"),
    # ---- special teams / kicking / punting --------------------------------
    Stat("special_teams_tds", "special_teams_tds", "special_teams"),
    Stat("punt_returns", "punt_returns", "special_teams"),
    Stat("punt_return_yards", "punt_return_yards", "special_teams"),
    Stat("kickoff_returns", "kickoff_returns", "special_teams"),
    Stat("kickoff_return_yards", "kickoff_return_yards", "special_teams"),
    Stat("fg_made", "fg_made", "special_teams"),
    Stat("fg_att", "fg_att", "special_teams"),
    Stat("fg_missed", "fg_missed", "special_teams"),
    Stat("fg_blocked", "fg_blocked", "special_teams"),
    Stat("fg_long", "fg_long", "special_teams", agg="max"),
    Stat("fg_made_20_29", "fg_made_20_29", "special_teams"),
    Stat("fg_made_30_39", "fg_made_30_39", "special_teams"),
    Stat("fg_made_40_49", "fg_made_40_49", "special_teams"),
    Stat("fg_made_50_59", "fg_made_50_59", "special_teams"),
    Stat("fg_made_60_plus", "fg_made_60_", "special_teams"),  # renamed
    Stat("pat_made", "pat_made", "special_teams"),
    Stat("pat_att", "pat_att", "special_teams"),
    Stat("pat_missed", "pat_missed", "special_teams"),
    Stat("pat_blocked", "pat_blocked", "special_teams"),
    Stat("gwfg_made", "gwfg_made", "special_teams"),
    Stat("gwfg_att", "gwfg_att", "special_teams"),
    Stat("pt_att", "pt_att", "special_teams"),
    Stat("pt_yards", "pt_yards", "special_teams"),
    Stat("pt_long", "pt_long", "special_teams", agg="max"),
    Stat("pt_inside_20", "pt_inside_20", "special_teams"),
]

STAT_DB_COLUMNS: list[str] = [s.db for s in STATS]
STAT_BY_DB: dict[str, Stat] = {s.db: s for s in STATS}
ERA_DEPENDENT_COLUMNS: list[str] = [s.db for s in STATS if s.era_dependent]
MIN_RATE: dict[str, float] = {s.db: s.min_rate for s in STATS if s.era_dependent}

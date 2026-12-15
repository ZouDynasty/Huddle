"""Transform step: raw nflreadpy Parquet -> clean frames shaped like our SQL tables.

All the interesting logic lives in small pure functions (DataFrame in,
DataFrame out) so it can be unit-tested without a database. `build_all()`
wires them together for a list of seasons and returns a `TransformResult`;
`import_db.py` loads that result and this file's CLI saves it to
data/processed/ for inspection.

    python scripts/nfl_data/transform.py                 # 2024
    python scripts/nfl_data/transform.py --start 2000 --end 2025

Key rules (details in README):
  * team codes -> the 32 current franchise codes
  * rows with no player id (team rows, unnamed players) are dropped + counted
  * stats the source did not record in an era are NULL, never 0
  * team-specific season totals are re-derived from game rows
"""
from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl
from common import PROCESSED_DIR, RAW_DIR, add_season_args, resolve_seasons, setup_logging
from download import global_path, season_path
from stat_columns import ERA_DEPENDENT_COLUMNS, MIN_RATE, STAT_DB_COLUMNS, STATS

log = logging.getLogger("transform")

SRC_PLAYERS = "nflreadpy.load_players"
SRC_STUB = "nflreadpy.load_player_stats"

# --------------------------------------------------------------------------- teams
CANONICAL_TEAMS = frozenset(
    "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA "
    "MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS".split()
)
# Legacy / alternate abbreviations -> current franchise code. Schedules use
# STL/SD/OAK for old seasons, rosters use ARZ/BLT/CLV/HST/SL, etc.
TEAM_ALIASES = {
    "ARZ": "ARI", "BLT": "BAL", "CLV": "CLE", "HST": "HOU", "SL": "LA", "STL": "LA",
    "LAR": "LA", "OAK": "LV", "SD": "LAC", "SDG": "LAC", "JAC": "JAX", "WSH": "WAS",
    "LVR": "LV", "NOR": "NO", "KAN": "KC", "GNB": "GB", "NWE": "NE", "SFO": "SF", "TAM": "TB",
}


def normalize_teams(df: pl.DataFrame, cols: list[str], strict: bool = True) -> pl.DataFrame:
    """Map legacy codes to current ones. strict=True raises on any unknown code."""
    df = df.with_columns([pl.col(c).replace(TEAM_ALIASES) for c in cols])
    if strict:
        for c in cols:
            bad = set(df[c].drop_nulls().unique().to_list()) - CANONICAL_TEAMS
            if bad:
                raise ValueError(f"Unknown team codes in column '{c}': {sorted(bad)}")
    return df


# The source marks "could not identify the player" with a null id, or with
# placeholder ids such as "0" or "XX-0000001". They are not people: drop them.
UNRESOLVED_ID_RE = r"^(0|XX-.*)$"


def unresolved(col: str = "player_id") -> pl.Expr:
    return pl.col(col).is_null() | pl.col(col).str.contains(UNRESOLVED_ID_RE)


# --------------------------------------------------------------------------- reporting
@dataclass
class Report:
    """Collects data-quality findings so nothing is silently dropped."""

    rows: list[tuple[str, str, int, str]] = field(default_factory=list)

    def add(self, scope: str, check: str, count: int, detail: str = "") -> None:
        self.rows.append((scope, check, int(count), detail))
        if count:
            log.warning("[%s] %s: %d %s", scope, check, count, detail)

    def to_frame(self) -> pl.DataFrame:
        return pl.DataFrame(
            self.rows, schema=["scope", "check", "count", "detail"], orient="row"
        )


@dataclass
class SeasonTables:
    season: int
    games: pl.DataFrame
    player_game_stats: pl.DataFrame
    player_season_stats: pl.DataFrame
    player_team_season_stats: pl.DataFrame
    player_team_seasons: pl.DataFrame
    data_coverage: pl.DataFrame
    stub_players: pl.DataFrame
    roster_external_ids: pl.DataFrame


@dataclass
class TransformResult:
    seasons: list[int]
    teams: pl.DataFrame
    players: pl.DataFrame
    player_external_ids: pl.DataFrame
    by_season: dict[int, SeasonTables]
    report: Report


# --------------------------------------------------------------------------- helpers
def blank_to_null(df: pl.DataFrame) -> pl.DataFrame:
    cols = [c for c, t in df.schema.items() if t == pl.String]
    return df.with_columns(
        [
            pl.when(pl.col(c).str.strip_chars() == "")
            .then(None)
            .otherwise(pl.col(c).str.strip_chars())
            .alias(c)
            for c in cols
        ]
    )


def _stat_dtype(sql_type: str) -> pl.DataType:
    return pl.Float64 if sql_type.startswith("numeric") else pl.Int16


def to_stat_frame(df: pl.DataFrame) -> pl.DataFrame:
    """Rename nflreadpy columns to our names, derive combined tackles, set dtypes.

    Casting is strict: a value that overflows smallint raises instead of being
    silently truncated.
    """
    df = df.with_columns([pl.col(s.src).alias(s.db) for s in STATS if s.src is not None])
    df = df.with_columns(
        (pl.col("def_tackles_solo").cast(pl.Int32) + pl.col("def_tackle_assists").cast(pl.Int32)).alias(
            "def_tackles_combined"
        )
    )
    return df.with_columns(
        [
            (pl.col(s.db).cast(pl.Float64).round(1) if s.sql_type.startswith("numeric") else pl.col(s.db).cast(pl.Int16))
            for s in STATS
        ]
    )


def nonzero_counts(df: pl.DataFrame) -> pl.DataFrame:
    """Per season: rows with a non-zero, non-null value for each stat, plus `_total` rows."""
    return df.group_by("season").agg(
        pl.len().alias("_total"),
        *[(pl.col(c).fill_null(0) != 0).sum().alias(c) for c in STAT_DB_COLUMNS],
    ).sort("season")


def find_unrecorded(df: pl.DataFrame) -> dict[int, set[str]]:
    """{season: era-dependent columns the source did not (meaningfully) record}.

    Not recorded = all zeros, or fewer non-zero rows than the stat's min_rate
    (stray values in an otherwise unrecorded season).
    """
    out: dict[int, set[str]] = {}
    for row in nonzero_counts(df).iter_rows(named=True):
        missing = {c for c in ERA_DEPENDENT_COLUMNS if row[c] == 0 or row[c] < MIN_RATE[c] * row["_total"]}
        if missing:
            out[row["season"]] = missing
    return out


def apply_unrecorded(df: pl.DataFrame, unrecorded: dict[int, set[str]]) -> pl.DataFrame:
    """Replace the 'fake zeros' of unrecorded stats with NULL."""
    exprs = []
    for col in ERA_DEPENDENT_COLUMNS:
        seasons = [s for s, cols in unrecorded.items() if col in cols]
        if seasons:
            exprs.append(
                pl.when(pl.col("season").is_in(seasons))
                .then(pl.lit(None, dtype=pl.Int16))
                .otherwise(pl.col(col))
                .alias(col)
            )
    return df.with_columns(exprs) if exprs else df


def aggregate_stats_exprs() -> list[pl.Expr]:
    """Null-aware aggregation: SUM for counts, MAX for 'long' fields.

    polars' sum() of an all-null column is 0, which would invent a zero for a
    stat that was not recorded - so an all-null group stays null.
    """
    exprs = []
    for s in STATS:
        c = pl.col(s.db)
        if s.agg == "max":
            exprs.append(c.max().alias(s.db))
        else:
            wide = c.cast(pl.Float64 if s.sql_type.startswith("numeric") else pl.Int64)
            total = wide.sum().round(1) if s.sql_type.startswith("numeric") else wide.sum()
            exprs.append(pl.when(c.is_null().all()).then(None).otherwise(total).alias(s.db))
    return exprs


def cast_stats(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns([pl.col(s.db).cast(_stat_dtype(s.sql_type)) for s in STATS])


# --------------------------------------------------------------------------- dimensions
def build_teams(raw_teams: pl.DataFrame) -> pl.DataFrame:
    t = raw_teams.filter(pl.col("team_abbr").is_in(sorted(CANONICAL_TEAMS))).select(
        "team_abbr", "team_name", "team_nick", "team_conf", "team_division"
    )
    if t.height != 32:
        raise ValueError(f"expected 32 franchises, found {t.height}")
    return t.sort("team_abbr")


PLAYER_ID_COLUMNS_FROM_PLAYERS = {
    "gsis": "gsis_id", "esb": "esb_id", "nfl": "nfl_id", "pfr": "pfr_id",
    "pff": "pff_id", "otc": "otc_id", "espn": "espn_id", "smart": "smart_id",
}
PLAYER_ID_COLUMNS_FROM_ROSTERS = {
    "sportradar": "sportradar_id", "yahoo": "yahoo_id", "rotowire": "rotowire_id",
    "fantasy_data": "fantasy_data_id", "sleeper": "sleeper_id",
}


def build_players(raw_players: pl.DataFrame, report: Report) -> pl.DataFrame:
    df = blank_to_null(raw_players)
    dup = df.height - df.unique("gsis_id").height
    report.add("players", "duplicate gsis_id (keeping first)", dup)
    df = df.unique("gsis_id", keep="first", maintain_order=True)
    df = normalize_teams(df, ["draft_team"], strict=False)
    return df.select(
        pl.col("gsis_id").alias("player_id"),
        "display_name",
        "first_name",
        "last_name",
        "suffix",
        pl.col("birth_date").str.strptime(pl.Date, "%Y-%m-%d", strict=False),
        "position",
        "position_group",
        pl.col("height").cast(pl.Int16).alias("height_in"),
        pl.col("weight").cast(pl.Int16).alias("weight_lb"),
        "college_name",
        pl.col("rookie_season").cast(pl.Int16),
        pl.col("last_season").cast(pl.Int16),
        pl.col("draft_year").cast(pl.Int16),
        pl.col("draft_round").cast(pl.Int16),
        pl.col("draft_pick").cast(pl.Int16),
        "draft_team",
        pl.col("headshot").alias("headshot_url"),
        pl.lit(SRC_PLAYERS).alias("source"),
    )


def build_stub_players(stat_rows: pl.DataFrame, known_ids: set[str]) -> pl.DataFrame:
    """Minimal player rows for stat-bearing ids missing from load_players."""
    missing = (
        stat_rows.filter(~unresolved() & ~pl.col("player_id").is_in(list(known_ids)))
        .group_by("player_id")
        .agg(
            pl.col("player_display_name").drop_nulls().first().alias("display_name"),
            pl.col("player_name").drop_nulls().first().alias("fallback_name"),
            pl.col("position").drop_nulls().first().alias("position"),
            pl.col("position_group").drop_nulls().first().alias("position_group"),
            pl.col("headshot_url").drop_nulls().first().alias("headshot_url"),
        )
    )
    return missing.select(
        "player_id",
        pl.coalesce("display_name", "fallback_name", pl.concat_str([pl.lit("Unknown "), pl.col("player_id")])).alias(
            "display_name"
        ),
        pl.lit(None, dtype=pl.String).alias("first_name"),
        pl.lit(None, dtype=pl.String).alias("last_name"),
        pl.lit(None, dtype=pl.String).alias("suffix"),
        pl.lit(None, dtype=pl.Date).alias("birth_date"),
        "position",
        "position_group",
        pl.lit(None, dtype=pl.Int16).alias("height_in"),
        pl.lit(None, dtype=pl.Int16).alias("weight_lb"),
        pl.lit(None, dtype=pl.String).alias("college_name"),
        pl.lit(None, dtype=pl.Int16).alias("rookie_season"),
        pl.lit(None, dtype=pl.Int16).alias("last_season"),
        pl.lit(None, dtype=pl.Int16).alias("draft_year"),
        pl.lit(None, dtype=pl.Int16).alias("draft_round"),
        pl.lit(None, dtype=pl.Int16).alias("draft_pick"),
        pl.lit(None, dtype=pl.String).alias("draft_team"),
        "headshot_url",
        pl.lit(SRC_STUB).alias("source"),
    ).sort("player_id")


def external_ids_from(df: pl.DataFrame, id_col: str, mapping: dict[str, str]) -> pl.DataFrame:
    frames = [
        df.select(pl.col(id_col).alias("player_id"), pl.lit(src).alias("source"), pl.col(col).cast(pl.String).alias("external_id"))
        for src, col in mapping.items()
        if col in df.columns
    ]
    out = pl.concat(frames).filter(pl.col("player_id").is_not_null() & pl.col("external_id").is_not_null())
    return out.filter(pl.col("external_id").str.strip_chars() != "")


def combine_external_ids(frames: list[pl.DataFrame], valid_player_ids: set[str], report: Report) -> pl.DataFrame:
    """Union id mappings; an external id may map to only ONE player."""
    df = pl.concat(frames).unique(maintain_order=True)
    df = df.filter(pl.col("player_id").is_in(list(valid_player_ids)))
    conflicts = (
        df.group_by("source", "external_id").agg(pl.col("player_id").n_unique().alias("n")).filter(pl.col("n") > 1)
    )
    report.add("external_ids", "external id mapped to >1 player (first kept)", conflicts.height)
    return (
        df.unique(["source", "external_id"], keep="first", maintain_order=True)
        .select("source", "external_id", "player_id")
        .sort("source", "external_id")
    )


# --------------------------------------------------------------------------- per-season facts
def build_games(schedules: pl.DataFrame, season: int, report: Report) -> pl.DataFrame:
    df = normalize_teams(schedules, ["home_team", "away_team"])
    dup = df.height - df.unique("game_id").height
    report.add(str(season), "duplicate game_id in schedule", dup)
    return (
        df.unique("game_id", keep="first", maintain_order=True)
        .select(
            "game_id",
            pl.col("season").cast(pl.Int16),
            pl.col("week").cast(pl.Int16),
            pl.when(pl.col("game_type") == "REG").then(pl.lit("REG")).otherwise(pl.lit("POST")).alias("season_type"),
            "game_type",
            pl.col("gameday").str.strptime(pl.Date, "%Y-%m-%d").alias("game_date"),
            "home_team",
            "away_team",
            pl.col("home_score").cast(pl.Int16),
            pl.col("away_score").cast(pl.Int16),
        )
        .sort("game_date", "game_id")
    )


def build_player_game_stats(weekly: pl.DataFrame, games: pl.DataFrame, season: int, report: Report) -> pl.DataFrame:
    """Returns PRE-mask stats (all-zero era columns still 0); caller masks."""
    s = str(season)
    no_id = weekly.filter(unresolved())
    report.add(s, "weekly rows without a usable player_id dropped (team rows, unnamed, placeholder ids)", no_id.height)
    df = weekly.filter(~unresolved())
    df = normalize_teams(df, ["team", "opponent_team"])

    bad_type = df.filter(~pl.col("season_type").is_in(["REG", "POST"]))
    if bad_type.height:
        raise ValueError(f"{season}: unexpected season_type {bad_type['season_type'].unique().to_list()}")

    dup = df.height - df.unique(["player_id", "game_id"]).height
    report.add(s, "duplicate (player_id, game_id) dropped", dup)
    df = df.unique(["player_id", "game_id"], keep="first", maintain_order=True)

    # every row must reference a known game, and the team must have played in it
    df = df.join(
        games.select("game_id", pl.col("season").alias("g_season"), pl.col("week").alias("g_week"), "home_team", "away_team"),
        on="game_id",
        how="left",
    )
    orphan = df.filter(pl.col("g_season").is_null())
    report.add(s, "stat rows whose game_id is not in schedule (dropped)", orphan.height)
    wrong_side = df.filter(
        pl.col("g_season").is_not_null()
        & ~(
            ((pl.col("team") == pl.col("home_team")) & (pl.col("opponent_team") == pl.col("away_team")))
            | ((pl.col("team") == pl.col("away_team")) & (pl.col("opponent_team") == pl.col("home_team")))
        )
    )
    report.add(s, "stat rows where team/opponent disagree with schedule (dropped)", wrong_side.height)
    df = df.filter(
        pl.col("g_season").is_not_null()
        & (
            ((pl.col("team") == pl.col("home_team")) & (pl.col("opponent_team") == pl.col("away_team")))
            | ((pl.col("team") == pl.col("away_team")) & (pl.col("opponent_team") == pl.col("home_team")))
        )
    )

    df = to_stat_frame(df)
    return df.select(
        "player_id",
        "game_id",
        pl.col("season").cast(pl.Int16),
        pl.col("week").cast(pl.Int16),
        "season_type",
        "team",
        pl.col("opponent_team").alias("opponent"),
        "position",
        *STAT_DB_COLUMNS,
    ).sort("game_id", "player_id")


def build_player_season_stats(
    reg: pl.DataFrame, unrecorded: dict[int, set[str]], season: int, report: Report
) -> pl.DataFrame:
    s = str(season)
    report.add(s, "season-summary rows without a usable player_id dropped", reg.filter(unresolved()).height)
    df = reg.filter(~unresolved())
    df = normalize_teams(df, ["recent_team"])
    dup = df.height - df.unique(["player_id", "season", "season_type"]).height
    report.add(s, "duplicate season-summary rows dropped", dup)
    df = df.unique(["player_id", "season", "season_type"], keep="first", maintain_order=True)
    df = to_stat_frame(df)
    df = apply_unrecorded(df.with_columns(pl.col("season").cast(pl.Int16)), unrecorded)
    return df.select(
        "player_id",
        "season",
        "season_type",
        "recent_team",
        "position",
        pl.col("games").cast(pl.Int16),
        *STAT_DB_COLUMNS,
    ).sort("player_id")


def build_player_team_season_stats(pgs: pl.DataFrame) -> pl.DataFrame:
    """Aggregate game rows per (player, season, season_type, team).

    This is the table that prevents a traded player's combined total from
    qualifying them for either individual team.
    """
    out = pgs.group_by("player_id", "season", "season_type", "team").agg(
        pl.col("position").drop_nulls().mode().sort().first().alias("position"),
        pl.len().cast(pl.Int16).alias("games"),
        *aggregate_stats_exprs(),
    )
    return cast_stats(out).select(
        "player_id", "season", "season_type", "team", "position", "games", *STAT_DB_COLUMNS
    ).sort("player_id", "season_type", "team")


def build_player_team_seasons(
    pgs: pl.DataFrame, rosters: pl.DataFrame, valid_player_ids: set[str], season: int, report: Report
) -> pl.DataFrame:
    s = str(season)
    played = pgs.group_by("player_id", "season", "team").agg(pl.len().cast(pl.Int16).alias("games_played"))

    r = rosters.filter(pl.col("gsis_id").is_not_null())
    report.add(s, "roster rows without gsis_id dropped", rosters.height - r.height)
    r = normalize_teams(r, ["team"])
    unknown = r.filter(~pl.col("gsis_id").is_in(list(valid_player_ids)))
    report.add(s, "roster rows for players missing from players table dropped", unknown.height)
    r = r.filter(pl.col("gsis_id").is_in(list(valid_player_ids)))
    on_roster = (
        r.select(pl.col("gsis_id").alias("player_id"), pl.col("season").cast(pl.Int16), "team")
        .unique()
        .with_columns(pl.lit(True).alias("on_roster"))
    )
    out = played.join(on_roster, on=["player_id", "season", "team"], how="full", coalesce=True)
    return (
        out.with_columns(
            pl.col("games_played").fill_null(0).cast(pl.Int16),
            pl.col("on_roster").fill_null(False),
        )
        .select("player_id", "season", "team", "games_played", "on_roster")
        .sort("player_id", "team")
    )


def build_coverage(
    season: int,
    pgs_premask: pl.DataFrame,
    unrecorded: dict[int, set[str]],
    games: pl.DataFrame,
    rosters_loaded: int,
    rosters_raw: int,
    report: Report,
) -> pl.DataFrame:
    counts = nonzero_counts(pgs_premask).row(0, named=True) if pgs_premask.height else {}
    total = pgs_premask.height
    rows = []
    for st in STATS:
        nz = int(counts.get(st.db, 0))
        if st.db in unrecorded.get(season, set()):
            status = "not_recorded"
            note = (f"source has {nz} non-zero rows of {total} (needs >= {st.min_rate:.0%}); "
                    "treated as not recorded, stored as NULL")
        elif nz > 0:
            status, note = "available", None
        else:
            status, note = "all_zero", "source reports only zeros; plausible for a rare stat, kept as 0"
        rows.append((season, st.category, st.db, status, nz, total, note))

    with_stats = set(pgs_premask["game_id"].unique().to_list())
    missing = sorted(set(games["game_id"].to_list()) - with_stats)
    rows.append(
        (
            season, "games", "_games_with_stats",
            "complete" if not missing else "partial",
            len(with_stats), games.height,
            None if not missing else f"no stat rows for: {', '.join(missing)}",
        )
    )
    report.add(str(season), "scheduled games with no stat rows", len(missing), ", ".join(missing))
    rows.append((season, "rosters", "_roster_rows", "complete" if rosters_loaded else "partial", rosters_loaded, rosters_raw, None))
    return pl.DataFrame(
        rows,
        schema={"season": pl.Int16, "category": pl.String, "item": pl.String, "status": pl.String,
                "nonzero_rows": pl.Int32, "total_rows": pl.Int32, "notes": pl.String},
        orient="row",
    )


def compare_game_sums_to_season(pgs: pl.DataFrame, pss: pl.DataFrame) -> tuple[pl.DataFrame, dict[str, int]]:
    """Sum regular-season game rows per player and diff against the season summary.

    Returns (mismatching players, {stat: n_mismatches}). NULL == NULL counts as equal.
    """
    reg = pgs.filter(pl.col("season_type") == "REG")
    agg = cast_stats(reg.group_by("player_id", "season").agg(pl.len().cast(pl.Int16).alias("games"), *aggregate_stats_exprs()))
    j = agg.join(pss, on=["player_id", "season"], how="full", coalesce=True, suffix="_s")
    per_stat: dict[str, int] = {}
    conds = []
    for c in ["games", *STAT_DB_COLUMNS]:
        diff = ~pl.col(c).eq_missing(pl.col(f"{c}_s"))
        per_stat[c] = j.filter(diff).height
        conds.append(diff)
    bad = j.filter(pl.any_horizontal(conds))
    return bad, {k: v for k, v in per_stat.items() if v}


# --------------------------------------------------------------------------- orchestration
def _read(path: Path) -> pl.DataFrame:
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run: python scripts/nfl_data/download.py --seasons ...")
    return pl.read_parquet(path)


def build_all(seasons: list[int], raw_dir: Path = RAW_DIR) -> TransformResult:
    report = Report()
    teams = build_teams(_read(global_path("teams", raw_dir)))
    players = build_players(_read(global_path("players", raw_dir)), report)
    known_ids = set(players["player_id"].to_list())
    id_frames = [external_ids_from(blank_to_null(_read(global_path("players", raw_dir))), "gsis_id", PLAYER_ID_COLUMNS_FROM_PLAYERS)]

    by_season: dict[int, SeasonTables] = {}
    stubs: list[pl.DataFrame] = []
    roster_ids: list[pl.DataFrame] = []
    weekly_by_season: dict[int, pl.DataFrame] = {}

    for season in seasons:
        log.info("transforming %d", season)
        weekly = _read(season_path("player_stats_week", season, raw_dir))
        reg = _read(season_path("player_stats_reg", season, raw_dir))
        rosters = _read(season_path("rosters", season, raw_dir))
        sched = _read(season_path("schedules", season, raw_dir))

        games = build_games(sched, season, report)
        stub = build_stub_players(pl.concat([weekly, reg], how="diagonal_relaxed"), known_ids)
        report.add(str(season), "stat players missing from load_players (stub rows created)", stub.height)
        stubs.append(stub)
        valid = known_ids | set(stub["player_id"].to_list())

        pgs_pre = build_player_game_stats(weekly, games, season, report)
        unrecorded = find_unrecorded(pgs_pre)
        pgs = apply_unrecorded(pgs_pre, unrecorded)
        pss = build_player_season_stats(reg, unrecorded, season, report)
        ptss = build_player_team_season_stats(pgs)
        pts = build_player_team_seasons(pgs, rosters, valid, season, report)
        cov = build_coverage(season, pgs_pre, unrecorded, games, pts.filter(pl.col("on_roster")).height, rosters.height, report)

        _, per_stat = compare_game_sums_to_season(pgs, pss)
        for col, n in per_stat.items():
            report.add(str(season), f"game sums != season summary: {col}", n)

        r_ids = external_ids_from(blank_to_null(rosters), "gsis_id", PLAYER_ID_COLUMNS_FROM_ROSTERS)
        roster_ids.append(r_ids)
        weekly_by_season[season] = weekly
        by_season[season] = SeasonTables(season, games, pgs, pss, ptss, pts, cov, stub, r_ids)

    if stubs:
        all_stubs = pl.concat(stubs).unique("player_id", keep="first", maintain_order=True)
        players = pl.concat([players, all_stubs])
    valid_ids = set(players["player_id"].to_list())
    external = combine_external_ids(id_frames + roster_ids, valid_ids, report)
    return TransformResult(seasons, teams, players, external, by_season, report)


def save_processed(result: TransformResult, out_dir: Path = PROCESSED_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("teams", "players", "player_external_ids"):
        getattr(result, name).write_parquet(out_dir / f"{name}.parquet", compression="zstd")
    for season, t in result.by_season.items():
        for name in ("games", "player_game_stats", "player_season_stats", "player_team_season_stats",
                     "player_team_seasons", "data_coverage"):
            p = out_dir / name / f"{season}.parquet"
            p.parent.mkdir(parents=True, exist_ok=True)
            getattr(t, name).write_parquet(p, compression="zstd")
    result.report.to_frame().write_csv(out_dir / "transform_report.csv")


def summarize(result: TransformResult) -> None:
    print(f"\nteams={result.teams.height}  players={result.players.height}  external_ids={result.player_external_ids.height}")
    print(f"{'season':>6} {'games':>6} {'game_stats':>11} {'season_stats':>13} {'team_season':>12} {'team_seasons':>13}")
    for s, t in result.by_season.items():
        print(f"{s:>6} {t.games.height:>6} {t.player_game_stats.height:>11} {t.player_season_stats.height:>13} "
              f"{t.player_team_season_stats.height:>12} {t.player_team_seasons.height:>13}")
    findings = [r for r in result.report.rows if r[2] > 0]
    print(f"\n{len(findings)} data-quality findings with count > 0:")
    for scope, check, n, detail in findings:
        print(f"  [{scope}] {check}: {n} {detail[:100]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    add_season_args(ap)
    ap.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    ap.add_argument("--out-dir", type=Path, default=PROCESSED_DIR)
    ap.add_argument("--no-save", action="store_true", help="Only transform + report")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    setup_logging(args.verbose)
    seasons = resolve_seasons(args)
    result = build_all(seasons, args.raw_dir)
    if not args.no_save:
        save_processed(result, args.out_dir)
        log.info("wrote processed Parquet to %s", args.out_dir)
    summarize(result)


if __name__ == "__main__":
    main()

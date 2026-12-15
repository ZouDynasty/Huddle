"""Offline unit tests: no database, no network (the real-data tests need cached raw files)."""
import polars as pl
import pytest
import transform as T
from common import RAW_DIR
from stat_columns import ERA_DEPENDENT_COLUMNS, STAT_DB_COLUMNS, STATS


def stat_rows(rows: list[dict]) -> pl.DataFrame:
    """Build a post-transform-style frame: every stat 0 unless overridden."""
    data = []
    for r in rows:
        base = {s.db: 0 for s in STATS}
        base.update({"player_id": "p1", "season": 2024, "season_type": "REG", "team": "PIT", "position": "WR", "game_id": "g"})
        base.update(r)
        data.append(base)
    return T.cast_stats(pl.DataFrame(data, strict=False).with_columns(pl.col("season").cast(pl.Int16)))


def test_team_aliases_map_to_current_franchises():
    df = pl.DataFrame({"t": ["OAK", "SD", "STL", "ARZ", "BLT", "CLV", "HST", "SL", "LV", "PIT"]})
    out = T.normalize_teams(df, ["t"])["t"].to_list()
    assert out == ["LV", "LAC", "LA", "ARI", "BAL", "CLE", "HOU", "LA", "LV", "PIT"]


def test_unknown_team_code_fails_loudly():
    with pytest.raises(ValueError):
        T.normalize_teams(pl.DataFrame({"t": ["XYZ"]}), ["t"])


def test_all_zero_era_stat_becomes_null_but_recorded_season_keeps_zeros():
    df = stat_rows([
        {"season": 2005, "targets": 0, "receiving_yards": 80},
        {"season": 2005, "player_id": "p2", "targets": 0},
        {"season": 2024, "targets": 7},
        {"season": 2024, "player_id": "p2", "targets": 0},   # a real zero in a recorded season
    ])
    unrecorded = T.find_unrecorded(df)
    assert "targets" in unrecorded[2005]
    assert "targets" not in unrecorded.get(2024, set())  # 7 targets recorded in 2024
    out = T.apply_unrecorded(df, unrecorded)
    t05 = out.filter(pl.col("season") == 2005)
    assert t05["targets"].null_count() == t05.height          # NULL, not 0
    assert t05["receiving_yards"].to_list() == [80, 0]        # normal stats untouched
    assert out.filter(pl.col("season") == 2024)["targets"].to_list() == [7, 0]  # zero kept where recorded


def test_non_era_all_zero_stat_is_not_nulled():
    # fg_made_60_plus is legitimately all-zero in many seasons; it must stay 0
    df = stat_rows([{"season": 2010}, {"season": 2010, "player_id": "p2"}])
    assert T.find_unrecorded(df).get(2010, set()).isdisjoint({"fg_made_60_plus"})
    assert set(T.find_unrecorded(df)[2010]) == set(ERA_DEPENDENT_COLUMNS)


def test_aggregation_is_null_aware_and_uses_max_for_long_fields():
    df = stat_rows([
        {"game_id": "g1", "targets": 5, "fg_long": 40, "def_sacks": 0.5},
        {"game_id": "g2", "targets": 3, "fg_long": 52, "def_sacks": 1.0},
    ])
    df = df.with_columns(pl.lit(None, dtype=pl.Int16).alias("receiving_air_yards"))
    out = T.cast_stats(df.group_by("player_id").agg(T.aggregate_stats_exprs()))
    row = out.row(0, named=True)
    assert row["targets"] == 8
    assert row["fg_long"] == 52                     # max, not 92
    assert row["def_sacks"] == 1.5
    assert row["receiving_air_yards"] is None       # all-null stays null, not 0


def test_traded_player_is_split_by_team_and_neither_team_reaches_the_total():
    pgs = stat_rows([
        {"game_id": "g1", "team": "PIT", "receiving_yards": 600},
        {"game_id": "g2", "team": "PIT", "receiving_yards": 0},
        {"game_id": "g3", "team": "NYJ", "receiving_yards": 500},
    ])
    ptss = T.build_player_team_season_stats(pgs).sort("team")
    assert ptss["team"].to_list() == ["NYJ", "PIT"]
    assert ptss["receiving_yards"].to_list() == [500, 600]
    assert ptss["games"].to_list() == [1, 2]
    assert ptss["receiving_yards"].max() < 1000 <= ptss["receiving_yards"].sum()


def test_team_seasons_combine_game_teams_and_roster_only_teams():
    pgs = stat_rows([{"game_id": "g1", "team": "PIT"}, {"game_id": "g2", "team": "NYJ"}])
    rosters = pl.DataFrame({"gsis_id": ["p1", "p1", "p3", None], "season": [2024] * 4,
                            "team": ["NYJ", "SEA", "SEA", "SEA"]}).with_columns(pl.col("season").cast(pl.Int32))
    out = T.build_player_team_seasons(pgs, rosters, {"p1", "p3"}, 2024, T.Report())
    got = {(r["player_id"], r["team"]): (r["games_played"], r["on_roster"]) for r in out.iter_rows(named=True)}
    assert got == {("p1", "PIT"): (1, False), ("p1", "NYJ"): (1, True),
                   ("p1", "SEA"): (0, True), ("p3", "SEA"): (0, True)}


def test_stub_players_created_only_for_unknown_ids():
    stats = pl.DataFrame({"player_id": ["a", "b", None], "player_display_name": ["Known", "New Guy", None],
                          "player_name": ["K.Nown", "N.Guy", None], "position": ["WR", "RB", None],
                          "position_group": ["WR", "RB", None], "headshot_url": [None, None, None]})
    stub = T.build_stub_players(stats, known_ids={"a"})
    assert stub["player_id"].to_list() == ["b"] and stub["display_name"].to_list() == ["New Guy"]


def test_placeholder_player_ids_are_not_turned_into_players():
    stats = pl.DataFrame({"player_id": ["0", "XX-0000001", None, "00-0012345"], "player_display_name": [None] * 4,
                          "player_name": ["x"] * 4, "position": [None] * 4, "position_group": [None] * 4,
                          "headshot_url": [None] * 4})
    assert T.build_stub_players(stats, known_ids=set())["player_id"].to_list() == ["00-0012345"]
    assert stats.filter(T.unresolved()).height == 3


def test_conflicting_external_ids_keep_one_player_and_are_reported():
    f = pl.DataFrame({"player_id": ["a", "b"], "source": ["pfr", "pfr"], "external_id": ["X", "X"]})
    rep = T.Report()
    out = T.combine_external_ids([f], {"a", "b"}, rep)
    assert out.height == 1 and any(r[1].startswith("external id mapped") and r[2] == 1 for r in rep.rows)


# ---- tests against the real cached 2024 download (skipped if not downloaded) ----
needs_2024 = pytest.mark.skipif(not (RAW_DIR / "player_stats_week" / "2024.parquet").exists(),
                                reason="run scripts/nfl_data/download.py first")


@needs_2024
def test_real_2024_game_sums_match_season_summary_and_no_duplicates():
    res = T.build_all([2024])
    t = res.by_season[2024]
    bad, per_stat = T.compare_game_sums_to_season(t.player_game_stats, t.player_season_stats)
    assert per_stat == {} and bad.height == 0
    assert t.player_game_stats.height == t.player_game_stats.unique(["player_id", "game_id"]).height
    assert set(t.player_game_stats["player_id"]) <= set(res.players["player_id"])
    assert set(t.player_game_stats["game_id"]) <= set(t.games["game_id"])
    assert res.teams.height == 32 and res.players["player_id"].is_unique().all()


@pytest.mark.skipif(len(list((RAW_DIR / "player_stats_week").glob("*.parquet"))) < 10, reason="needs >= 10 cached seasons")
def test_no_unflagged_stat_has_a_coverage_cliff_between_seasons():
    """Guards against source drift: if nflverse stops recording some other stat in some
    season, this fails and the stat must be added to the era-dependent list."""
    rates = []
    for path in sorted((RAW_DIR / "player_stats_week").glob("*.parquet")):
        season = int(path.stem)
        games = T.build_games(pl.read_parquet(RAW_DIR / "schedules" / path.name), season, T.Report())
        pre = T.build_player_game_stats(pl.read_parquet(path), games, season, T.Report())
        c = T.nonzero_counts(pre).row(0, named=True)
        rates.append({"season": season, **{k: v / c["_total"] for k, v in c.items() if k not in ("season", "_total")}})
    df = pl.DataFrame(rates)
    cliffs = {}
    for col in STAT_DB_COLUMNS:
        if col in ERA_DEPENDENT_COLUMNS:
            continue
        med = df[col].median()
        if med >= 0.005:  # common stats only; rare events (60+ yd FGs...) legitimately fluctuate
            low = df.filter(pl.col(col) < 0.35 * med)["season"].to_list()
            if low:
                cliffs[col] = low
    assert not cliffs, f"stats with a coverage cliff that are NOT marked era_dependent: {cliffs}"


def test_database_url_mistakes_give_clear_errors_without_echoing_the_password(monkeypatch):
    import db
    monkeypatch.setattr(db, "load_dotenv", lambda *a, **k: None)
    for url, expect in [("postgresql://postgres.abc:[Sup3rSecret!]@aws-0-us.pooler.supabase.com:5432/postgres", "square brackets"),
                        ("postgresql://postgres.abc:YOUR_PASSWORD@h:5432/postgres", "placeholder")]:
        monkeypatch.setenv("DATABASE_URL", url)
        with pytest.raises(SystemExit) as e:
            db.get_database_url()
        assert expect in str(e.value) and "Sup3rSecret" not in str(e.value)

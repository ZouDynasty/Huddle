"""Integration tests against a REAL PostgreSQL. Skipped unless TEST_DATABASE_URL is set.

Use a scratch database (e.g. a local Postgres with the migration applied) - NOT your
Supabase project. These tests replace the 2024 rows of the stats tables.

    TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:54329/postgres pytest scripts/nfl_data/tests
"""
import os

import import_db as I
import polars as pl
import psycopg
import pytest
import transform as T
import validate as V
from common import RAW_DIR
from db import connect

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not URL or not (RAW_DIR / "player_stats_week" / "2024.parquet").exists(),
    reason="set TEST_DATABASE_URL and download 2024 first",
)


@pytest.fixture(scope="module")
def conn():
    with connect(URL) as c:
        c.autocommit = True
        yield c


@pytest.fixture(scope="module")
def result():
    return T.build_all([2024])


def counts(conn):
    with conn.cursor() as cur:
        out = {"players": cur.execute("select count(*) from players").fetchone()[0]}
        for t in ("games", "player_game_stats", "player_season_stats", "player_team_season_stats", "player_team_seasons"):
            out[t] = cur.execute(f"select count(*) from {t} where season = 2024").fetchone()[0]  # other seasons may exist
        return out


def fingerprint(conn):
    with conn.cursor() as cur:
        return V.fingerprint(cur, [2024])


def test_import_twice_creates_no_duplicates_and_changes_nothing(conn, result):
    I.load_dimensions(conn, result)
    I.load_season(conn, result.by_season[2024])
    first, fp1 = counts(conn), fingerprint(conn)
    I.load_dimensions(conn, result)
    I.load_season(conn, result.by_season[2024])
    assert counts(conn) == first
    assert fingerprint(conn) == fp1
    assert first["player_game_stats"] == result.by_season[2024].player_game_stats.height


def test_failed_season_load_rolls_back_and_keeps_previous_data(conn, result):
    I.load_dimensions(conn, result)
    I.load_season(conn, result.by_season[2024])
    before, fp = counts(conn), fingerprint(conn)

    bad = result.by_season[2024]
    # a game row pointing at a player that does not exist violates the foreign key
    broken = bad.player_game_stats.with_columns(
        pl.when(pl.int_range(pl.len()) == pl.len() - 1).then(pl.lit("00-NOSUCH")).otherwise(pl.col("player_id")).alias("player_id"))
    broken_tables = T.SeasonTables(**{**bad.__dict__, "player_game_stats": broken})
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        I.load_season(conn, broken_tables)

    assert counts(conn) == before          # nothing half-deleted, nothing half-inserted
    assert fingerprint(conn) == fp


def test_public_api_roles_cannot_read_the_tables(conn):
    with conn.cursor() as cur:
        roles = [r[0] for r in cur.execute("select rolname from pg_roles where rolname in ('anon','authenticated')").fetchall()]
        if not roles:
            pytest.skip("no Supabase roles in this database")
        for r in roles:
            for t in ("players", "player_game_stats"):
                assert cur.execute("select has_table_privilege(%s, %s, 'SELECT')", (r, f"public.{t}")).fetchone()[0] is False


def test_source_changes_are_applied_and_stale_rows_removed(conn, result):
    I.load_dimensions(conn, result)
    I.load_season(conn, result.by_season[2024])
    original = fingerprint(conn)
    n = counts(conn)["player_game_stats"]

    t = result.by_season[2024]
    changed = t.player_game_stats.slice(1)  # first row vanished from the source
    changed = changed.with_columns(  # second row (now first) got a corrected value
        pl.when(pl.int_range(pl.len()) == 0).then(pl.col("passing_yards") + 7).otherwise(pl.col("passing_yards")).alias("passing_yards"))
    I.load_season(conn, T.SeasonTables(**{**t.__dict__, "player_game_stats": changed}))
    assert counts(conn)["player_game_stats"] == n - 1
    assert fingerprint(conn) != original

    I.load_season(conn, t)  # source goes back to the original
    assert counts(conn)["player_game_stats"] == n
    assert fingerprint(conn) == original


def test_unchanged_reimport_writes_nothing(conn, result):
    I.load_season(conn, result.by_season[2024])
    with conn.cursor() as cur:

        def size():
            return cur.execute("select pg_relation_size('player_game_stats')").fetchone()[0]

        before = size()
        I.load_season(conn, result.by_season[2024])
        I.load_season(conn, result.by_season[2024])
        assert size() == before  # no new row versions => no growth, no dead rows

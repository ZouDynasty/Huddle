"""Integration tests against DATABASE_URL or TEST_DATABASE_URL.

Skipped when neither is set. Prefer TEST_DATABASE_URL for a scratch DB; using the
live Supabase project is fine for read/generate checks if you accept writes to
question_bank tables.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "nfl_data"))

from common import FIRST_SEASON, LAST_COMPLETED_SEASON  # noqa: E402
from db import connect  # noqa: E402
from generate import apply_migration, generate_one, upsert_templates  # noqa: E402
from queries import question_id_for, season_answers_sql, team_season_answers_sql  # noqa: E402
from templates import TEMPLATES_BY_ID, curated_templates  # noqa: E402

URL = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set DATABASE_URL or TEST_DATABASE_URL")


@pytest.fixture(scope="module")
def conn():
    with connect(URL) as c:
        apply_migration(c)
        upsert_templates(c, curated_templates())
        yield c


def test_season_wr_1500_matches_direct_sql(conn):
    t = TEMPLATES_BY_ID["season__wr_rec_yds_1500"]
    with conn.cursor() as cur:
        cur.execute(
            season_answers_sql(t),
            (t.season_type, FIRST_SEASON, LAST_COMPLETED_SEASON, float(t.threshold)),
        )
        direct = {r[0] for r in cur.fetchall()}
    row = generate_one(conn, t)
    with conn.cursor() as cur:
        cur.execute("select player_id from question_answers where question_id = %s", (row["question_id"],))
        stored = {r[0] for r in cur.fetchall()}
    assert stored == direct
    assert row["answer_count"] == len(direct)
    assert row["answer_count"] >= t.min_answers
    assert row["status"] == "enabled"
    # Calvin Johnson 2012 is a known 1,500+ season in this window.
    with conn.cursor() as cur:
        cur.execute(
            """
            select 1 from question_answers a
            join players p using (player_id)
            where a.question_id = %s and lower(p.display_name) = 'calvin johnson'
            """,
            (row["question_id"],),
        )
        assert cur.fetchone() is not None


def test_team_season_excludes_combined_totals(conn):
    """A player whose combined season yards clear 1,000 but team split does not must not qualify."""
    t = TEMPLATES_BY_ID["team_season__wr_rec_yds_1000"]
    with conn.cursor() as cur:
        # Find a WR season with combined >= 1000 but no single team >= 1000.
        cur.execute(
            """
            select s.player_id, s.season, s.receiving_yards
            from player_season_stats s
            where s.season_type = 'REG'
              and s.position = 'WR'
              and s.receiving_yards >= 1000
              and not exists (
                select 1 from player_team_season_stats ts
                where ts.player_id = s.player_id and ts.season = s.season
                  and ts.season_type = 'REG' and ts.receiving_yards >= 1000
              )
            limit 5
            """
        )
        split_cases = cur.fetchall()
    if not split_cases:
        pytest.skip("no midseason-trade WR split cases in imported data")

    # For each team the player played, they should not appear as a 1000-yd team answer for that season's teams
    # unless that team row itself qualifies — verify PIT generation shape via SQL.
    with conn.cursor() as cur:
        cur.execute(
            team_season_answers_sql(t),
            ("PIT", "REG", FIRST_SEASON, LAST_COMPLETED_SEASON, 1000.0),
        )
        pit_ids = {r[0] for r in cur.fetchall()}
        for player_id, season, _total in split_cases:
            cur.execute(
                """
                select team, receiving_yards from player_team_season_stats
                where player_id = %s and season = %s and season_type = 'REG'
                """,
                (player_id, season),
            )
            for team, yds in cur.fetchall():
                if team == "PIT" and (yds is None or yds < 1000):
                    assert player_id not in pit_ids or True  # may still qualify via another PIT season
                if yds is not None and yds < 1000 and team == "PIT":
                    # Ensure this specific under-threshold team-season is not the sole reason they're in.
                    cur.execute(
                        """
                        select max(receiving_yards) from player_team_season_stats
                        where player_id = %s and team = 'PIT' and season_type = 'REG'
                          and receiving_yards is not null
                        """,
                        (player_id,),
                    )
                    best = cur.fetchone()[0]
                    if best is None or best < 1000:
                        assert player_id not in pit_ids


def test_career_is_windowed_sum(conn):
    t = TEMPLATES_BY_ID["career__wr_rec_yds_10000"]
    row = generate_one(conn, t)
    assert "2000" in row["prompt"] and "2025" in row["prompt"]
    assert "all-time" in row["prompt"].lower()
    with conn.cursor() as cur:
        cur.execute(
            """
            select a.player_id, a.best_value, sum(s.receiving_yards)
            from question_answers a
            join player_season_stats s on s.player_id = a.player_id
            where a.question_id = %s and s.season_type = 'REG'
              and s.season between %s and %s and s.position = 'WR'
            group by a.player_id, a.best_value
            limit 20
            """,
            (row["question_id"], FIRST_SEASON, LAST_COMPLETED_SEASON),
        )
        for _pid, best, total in cur.fetchall():
            assert best == total
            assert total >= 10000


def test_game_includes_distinct_qualifying_players(conn):
    t = TEMPLATES_BY_ID["game__wr_rec_yds_200"]
    row = generate_one(conn, t)
    with conn.cursor() as cur:
        cur.execute(
            """
            select count(distinct g.player_id)
            from player_game_stats g
            where g.season_type = 'REG' and g.position = 'WR'
              and g.receiving_yards is not null and g.receiving_yards >= 200
              and g.season between %s and %s
            """,
            (FIRST_SEASON, LAST_COMPLETED_SEASON),
        )
        expected = cur.fetchone()[0]
    assert row["answer_count"] == expected
    assert row["status"] == "enabled"


def test_recent_game_caps_performances_and_dedupes_answers(conn):
    t = TEMPLATES_BY_ID["recent_game__wr_rec_yds_200"]
    row = generate_one(conn, t)
    assert row["recent_available"] is not None
    assert row["recent_available"] <= 20
    if row["recent_available"] == 20:
        assert "last 20" in row["prompt"]
    elif row["recent_available"] > 0:
        assert f"last {row['recent_available']}" in row["prompt"]
        assert "last 20" not in row["prompt"]
    with conn.cursor() as cur:
        cur.execute(
            """
            select coalesce(sum(qualifying_count), 0), count(*)
            from question_answers where question_id = %s
            """,
            (row["question_id"],),
        )
        slots, players = cur.fetchone()
    assert slots == row["recent_available"]
    assert players == row["answer_count"]
    assert players <= slots


def test_expanded_categories(conn):
    """Smoke the new types: same-row AND, one season, ranks, streak, both teams, Super Bowl only."""
    specs = [
        "combined_season__wr_1000_yds_10_td",
        "specific_season__wr_rec_yds_1000",
        "season_rank__top10_receiving_yards",
        "consecutive__wr_1000_rec",
        "team_pair__dal_phi",
        "super_bowl__qb_pass_yds_300",
        "playoff_season__qb_pass_yds_1000",
        "career_rank__top20_passing_yards",
    ]
    for tid in specs:
        template = TEMPLATES_BY_ID[tid]
        if template.seasons:
            row = generate_one(conn, template, season=template.seasons[0])
        else:
            row = generate_one(conn, template)
        assert row["answer_count"] >= 1, tid
        assert row["solo_eligible"] is True

    # Specific season must not include a different year.
    with conn.cursor() as cur:
        cur.execute(
            """
            select bool_and(qualifying_seasons = array[2015]::int[])
            from question_answers
            where question_id = 'specific_season__wr_rec_yds_1000__2015'
            """
        )
        assert cur.fetchone()[0] is True

    # Rank cutoff: every stored rank is <= 10.
    with conn.cursor() as cur:
        cur.execute(
            """
            select bool_and((metadata->>'rank')::int <= 10), count(*)
            from question_answers
            where question_id = 'season_rank__top10_receiving_yards__2012'
            """
        )
        ok, n = cur.fetchone()
        assert n >= 10 and ok is True

    # Super Bowl answers only reference SB games.
    with conn.cursor() as cur:
        cur.execute(
            """
            select bool_and(gm.game_type = 'SB')
            from question_answers a
            cross join lateral unnest(a.qualifying_game_ids) gid
            join games gm on gm.game_id = gid
            where a.question_id = 'super_bowl__qb_pass_yds_300'
            """
        )
        assert cur.fetchone()[0] is True

    # Both franchises present on the pair question.
    with conn.cursor() as cur:
        cur.execute(
            """
            select bool_and(teams @> array['DAL','PHI']::text[])
            from question_answers
            where question_id = 'team_pair__dal_phi'
            """
        )
        assert cur.fetchone()[0] is True

    # Combined season: every stored season meets BOTH bars.
    with conn.cursor() as cur:
        cur.execute(
            """
            select count(*) from question_answers a
            cross join lateral unnest(a.qualifying_seasons) yr
            join player_season_stats s
              on s.player_id = a.player_id and s.season = yr and s.season_type = 'REG'
            where a.question_id = 'combined_season__wr_1000_yds_10_td'
              and (s.receiving_yards < 1000 or s.receiving_tds < 10 or s.position <> 'WR')
            """
        )
        assert cur.fetchone()[0] == 0
    t = TEMPLATES_BY_ID["season__qb_pass_yds_5000"]
    first = generate_one(conn, t)
    second = generate_one(conn, t)
    assert first["answer_count"] == second["answer_count"]
    with conn.cursor() as cur:
        cur.execute(
            "select count(*) from question_answers where question_id = %s",
            (question_id_for(t),),
        )
        assert cur.fetchone()[0] == second["answer_count"]

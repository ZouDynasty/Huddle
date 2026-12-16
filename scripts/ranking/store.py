"""Postgres reads and writes for rarity scores. Eligibility rows are only read, never changed."""
from __future__ import annotations

import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

_NFL = Path(__file__).resolve().parents[1] / "nfl_data"
sys.path.insert(0, str(_NFL))

from common import FIRST_SEASON, LAST_COMPLETED_SEASON, REPO_ROOT  # noqa: E402
from config import Anchors, RankingConfig  # noqa: E402
from db import connect, describe_url, get_database_url  # noqa: E402
from identity import Identity  # noqa: E402
from popularity import Popularity  # noqa: E402
from score import AnswerInput, RankingRow  # noqa: E402

MIGRATION = REPO_ROOT / "database" / "migrations" / "004_ranking.sql"


def open_connection():
    url = get_database_url()
    return connect(url), describe_url(url)


def apply_migration(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(MIGRATION.read_text())
    conn.commit()


def _missing_table(exc: Exception) -> bool:
    return exc.__class__.__name__ == "UndefinedTable"


def load_answers(conn: psycopg.Connection, question_ids: list[str] | None) -> list[AnswerInput]:
    where = "where q.status = 'enabled'"
    params: list = []
    if question_ids:
        where += " and q.question_id = any(%s)"
        params.append(question_ids)
    sql = f"""
    select q.question_id, q.question_type, q.prompt, q.statistic, q.threshold,
           q.team_abbr, q.coverage_end, q.params, q.status,
           a.player_id, a.qualifying_count, a.best_value, a.most_recent_season, a.metadata,
           p.display_name, p.birth_date
    from questions q
    join question_answers a using (question_id)
    join players p using (player_id)
    {where}
    order by q.question_id, p.display_name, a.player_id
    """
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            fetched = list(cur.fetchall())
    except psycopg.Error as exc:
        if _missing_table(exc):
            raise SystemExit("Question tables are missing. Generate the question bank before ranking.") from exc
        raise
    return [
        AnswerInput(
            question={key: row[key] for key in ("question_id", "question_type", "prompt", "statistic", "threshold", "team_abbr", "coverage_end", "params", "status")},
            answer={key: row[key] for key in ("player_id", "qualifying_count", "best_value", "most_recent_season", "metadata")},
            player_name=row["display_name"],
        )
        for row in fetched
    ]


def load_players(conn: psycopg.Connection, player_ids: list[str]) -> list[dict]:
    if not player_ids:
        return []
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            select p.player_id, p.display_name, p.birth_date,
                   array_remove(array_agg(distinct e.external_id), null) as pfr_ids
            from players p
            left join player_external_ids e
              on e.player_id = p.player_id and e.source = 'pfr'
            where p.player_id = any(%s)
            group by p.player_id, p.display_name, p.birth_date
            order by p.player_id
            """,
            (player_ids,),
        )
        return list(cur.fetchall())


def load_careers(conn: psycopg.Connection, player_ids: list[str]) -> dict[str, dict]:
    if not player_ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select player_id, team, season
            from player_team_seasons
            where games_played > 0
              and season between %s and %s
              and player_id = any(%s)
            """,
            (FIRST_SEASON, LAST_COMPLETED_SEASON, player_ids),
        )
        rows = cur.fetchall()
    seasons: dict[str, set] = {}
    by_team: dict[str, dict[str, set]] = {}
    for player_id, team, season in rows:
        seasons.setdefault(player_id, set()).add(season)
        by_team.setdefault(player_id, {}).setdefault(team, set()).add(season)
    return {
        player_id: {
            "seasons": len(seasons.get(player_id, ())),
            "by_team": {team: len(years) for team, years in by_team.get(player_id, {}).items()},
        }
        for player_id in player_ids
    }


def _write_rows(conn: psycopg.Connection, sql: str, rows: list[tuple], page_size: int = 400) -> None:
    """Send inserts in batches. One round trip per row would dominate the full bank."""
    for start in range(0, len(rows), page_size):
        chunk = rows[start:start + page_size]
        try:
            with conn.pipeline(), conn.cursor() as cur:
                cur.executemany(sql, chunk)
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def save_run(conn: psycopg.Connection, cfg: RankingConfig, anchors: Anchors, config_payload: dict) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            insert into ranking_runs (scoring_version, config, anchors)
            values (%s, %s, %s)
            on conflict (scoring_version) do update set
              config = excluded.config,
              anchors = excluded.anchors,
              updated_at = now()
            """,
            (cfg.version, Jsonb(config_payload), Jsonb({
                "low_monthly_views": anchors.low_monthly_views,
                "high_monthly_views": anchors.high_monthly_views,
                "low_percentile": anchors.low_percentile,
                "high_percentile": anchors.high_percentile,
                "min_population": anchors.min_population,
                "source": anchors.source,
            })),
        )
    conn.commit()


def save_identities(conn: psycopg.Connection, identities: list[Identity]) -> None:
    _write_rows(
        conn,
        """
        insert into player_wikipedia (
          player_id, wikipedia_title, wikidata_id, external_source, external_id,
          status, confidence, method, detail
        ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        on conflict (player_id) do update set
          wikipedia_title = excluded.wikipedia_title,
          wikidata_id = excluded.wikidata_id,
          external_source = excluded.external_source,
          external_id = excluded.external_id,
          status = excluded.status,
          confidence = excluded.confidence,
          method = excluded.method,
          detail = excluded.detail,
          resolved_at = now()
        where player_wikipedia.status = 'fetch_failed'
           or excluded.status <> 'fetch_failed'
        """,
        [
            (
                item.player_id, item.wikipedia_title, item.wikidata_id, item.external_source,
                item.external_id, item.status, item.confidence, item.method, Jsonb(item.detail),
            )
            for item in identities
        ],
    )


def save_pageviews(conn: psycopg.Connection, title: str, months: dict[str, int]) -> None:
    _write_rows(
        conn,
        """
        insert into wikipedia_pageview_months (wikipedia_title, month_start, views)
        values (%s, %s, %s)
        on conflict (wikipedia_title, month_start) do update set
          views = excluded.views,
          fetched_at = now()
        """,
        [(title, f"{month}-01", views) for month, views in months.items()],
    )


def save_popularity(conn: psycopg.Connection, rows: list[Popularity], cfg: RankingConfig, anchors: Anchors, windows: dict[str, tuple]) -> None:
    _write_rows(
        conn,
        """
        insert into player_popularity (
          player_id, scoring_version, wikipedia_title, wikidata_id, identity_status,
          identity_method, median_monthly_views, observed_months, log_median,
          popularity_raw, popularity, quality, provisional, view_start, view_end,
          anchor_low, anchor_high, anchor_source
        ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        on conflict (player_id, scoring_version) do update set
          wikipedia_title = excluded.wikipedia_title,
          wikidata_id = excluded.wikidata_id,
          identity_status = excluded.identity_status,
          identity_method = excluded.identity_method,
          median_monthly_views = excluded.median_monthly_views,
          observed_months = excluded.observed_months,
          log_median = excluded.log_median,
          popularity_raw = excluded.popularity_raw,
          popularity = excluded.popularity,
          quality = excluded.quality,
          provisional = excluded.provisional,
          view_start = excluded.view_start,
          view_end = excluded.view_end,
          anchor_low = excluded.anchor_low,
          anchor_high = excluded.anchor_high,
          anchor_source = excluded.anchor_source,
          updated_at = now()
        """,
        [
            (
                row.player_id, cfg.version, row.wikipedia_title, row.wikidata_id, row.identity_status,
                row.identity_method, row.median_views, row.observed_months, row.log_median,
                row.raw_score, row.score, row.quality, row.provisional,
                windows.get(row.wikipedia_title or "", (None, None))[0],
                windows.get(row.wikipedia_title or "", (None, None))[1],
                anchors.low_monthly_views, anchors.high_monthly_views, anchors.source,
            )
            for row in rows
        ],
    )


def save_rankings(conn: psycopg.Connection, rows: list[RankingRow], version: str) -> None:
    _write_rows(
        conn,
        """
        insert into question_rankings (
          question_id, player_id, scoring_version, popularity, association, obviousness,
          rarity, tier, yards, formula_obviousness, formula_rarity, formula_tier,
          formula_yards, override_kind, llm_adjustment, quality, provisional,
          median_monthly_views, evidence, metadata
        ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        on conflict (question_id, player_id, scoring_version) do update set
          popularity = excluded.popularity,
          association = excluded.association,
          obviousness = excluded.obviousness,
          rarity = excluded.rarity,
          tier = excluded.tier,
          yards = excluded.yards,
          formula_obviousness = excluded.formula_obviousness,
          formula_rarity = excluded.formula_rarity,
          formula_tier = excluded.formula_tier,
          formula_yards = excluded.formula_yards,
          override_kind = excluded.override_kind,
          llm_adjustment = excluded.llm_adjustment,
          quality = excluded.quality,
          provisional = excluded.provisional,
          median_monthly_views = excluded.median_monthly_views,
          evidence = excluded.evidence,
          metadata = excluded.metadata,
          calculated_at = now()
        """,
        [
            (
                row.question_id, row.player_id, version, row.popularity, row.association,
                row.obviousness, row.rarity, row.tier, row.yards, row.formula_obviousness,
                row.formula_rarity, row.formula_tier, row.formula_yards, row.override_kind,
                Jsonb(None) if row.metadata.get("llm_adjustment") is None else Jsonb(row.metadata.get("llm_adjustment")),
                row.quality, row.provisional, row.median_views, row.evidence, Jsonb(row.metadata),
            )
            for row in rows
        ],
    )


def load_overrides(conn: psycopg.Connection) -> dict[tuple[str, str], str]:
    try:
        with conn.cursor() as cur:
            cur.execute("select question_id, player_id, kind from ranking_overrides where active")
            return {(question_id, player_id): kind for question_id, player_id, kind in cur.fetchall()}
    except psycopg.Error as exc:
        if _missing_table(exc):
            return {}
        raise


def set_touchdown(conn: psycopg.Connection, question_id: str, player_id: str, note: str, version: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "select 1 from question_answers where question_id = %s and player_id = %s",
            (question_id, player_id),
        )
        if cur.fetchone() is None:
            raise SystemExit(f"{player_id} is not an eligible answer for {question_id}. Overrides cannot add eligibility.")
        cur.execute(
            """
            insert into ranking_overrides (question_id, player_id, kind, note, active)
            values (%s, %s, 'touchdown', %s, true)
            on conflict (question_id, player_id) do update set
              kind = 'touchdown', note = excluded.note, active = true
            """,
            (question_id, player_id, note),
        )
        cur.execute(
            """
            update question_rankings
            set tier = 'touchdown',
                yards = (select (config->'yards'->>'touchdown')::int from ranking_runs where scoring_version = %s),
                override_kind = 'touchdown'
            where question_id = %s and player_id = %s and scoring_version = %s
            """,
            (version, question_id, player_id, version),
        )
    conn.commit()


def load_rankings(conn: psycopg.Connection, version: str, question_id: str | None = None) -> list[RankingRow]:
    params: list = [version]
    where = "where r.scoring_version = %s"
    if question_id:
        where += " and r.question_id = %s"
        params.append(question_id)
    sql = f"""
    select r.*, q.prompt, q.question_type, p.display_name
    from question_rankings r
    join questions q using (question_id)
    join players p using (player_id)
    {where}
    order by q.question_id, r.obviousness desc, p.display_name
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        fetched = list(cur.fetchall())
    rows = []
    for row in fetched:
        rows.append(RankingRow(
            question_id=row["question_id"],
            player_id=row["player_id"],
            player_name=row["display_name"],
            prompt=row["prompt"],
            question_type=row["question_type"],
            popularity=float(row["popularity"]),
            association=float(row["association"]),
            obviousness=float(row["obviousness"]),
            rarity=float(row["rarity"]),
            tier=row["tier"],
            yards=int(row["yards"]),
            formula_obviousness=float(row["formula_obviousness"]),
            formula_rarity=float(row["formula_rarity"]),
            formula_tier=row["formula_tier"],
            formula_yards=int(row["formula_yards"]),
            override_kind=row["override_kind"],
            quality=row["quality"],
            provisional=bool(row["provisional"]),
            median_views=None if row["median_monthly_views"] is None else float(row["median_monthly_views"]),
            evidence=row["evidence"],
            metadata=row["metadata"] if isinstance(row["metadata"], dict) else {},
        ))
    return rows


def load_quality_counts(conn: psycopg.Connection, version: str):
    from collections import Counter
    with conn.cursor() as cur:
        cur.execute(
            "select quality, count(*) from player_popularity where scoring_version = %s group by quality",
            (version,),
        )
        return Counter({quality: count for quality, count in cur.fetchall()})

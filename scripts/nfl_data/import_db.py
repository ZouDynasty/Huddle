"""Load step: transform cached raw data and load it into PostgreSQL (Supabase).

    python scripts/nfl_data/import_db.py --check            # test the connection only
    python scripts/nfl_data/import_db.py --dry-run          # transform + show plan, no DB
    python scripts/nfl_data/import_db.py                    # import 2024
    python scripts/nfl_data/import_db.py --start 2000 --end 2025 --batch-size 5

How loading works
  * Parent tables (teams, players, external ids, games) are UPSERTED:
    INSERT ... ON CONFLICT DO UPDATE, via a temporary staging table filled
    with COPY. Re-running changes nothing unless the source data changed.
  * Fact tables (stats, season stats, team-season stats, team seasons,
    coverage) are SYNCED PER SEASON: the season's rows are staged, rows that no
    longer exist in the source are deleted, and new/changed rows are upserted.
    The end state equals "replace the season", but an unchanged re-import
    touches zero rows (so no dead rows pile up and the database does not
    grow). Other seasons are never touched. Everything for one season runs in
    ONE transaction, so a failure rolls back to the previous state.
  * Everything is bulk-loaded with COPY (orders of magnitude faster than
    row-by-row INSERT).
"""
from __future__ import annotations

import argparse
import io
import logging
import time
from pathlib import Path

import polars as pl
import psycopg
from common import RAW_DIR, add_season_args, resolve_seasons, setup_logging
from db import TABLES, connect, describe_url, get_database_url
from psycopg import sql
from transform import SeasonTables, TransformResult, build_all, summarize

log = logging.getLogger("import")

CHUNK_ROWS = 100_000


# --------------------------------------------------------------------------- bulk helpers
def copy_frame(cur: psycopg.Cursor, table: str, df: pl.DataFrame) -> None:
    """Stream a DataFrame into `table` with COPY ... FROM STDIN (CSV)."""
    if df.height == 0:
        return
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in df.columns)
    stmt = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT csv, NULL '')").format(sql.Identifier(table), cols)
    with cur.copy(stmt) as copy:
        for start in range(0, df.height, CHUNK_ROWS):
            buf = io.BytesIO()
            df.slice(start, CHUNK_ROWS).write_csv(buf, include_header=False, null_value="")
            copy.write(buf.getvalue())


def upsert_frame(
    cur: psycopg.Cursor, table: str, df: pl.DataFrame, key: list[str], delete_stale_for_season: int | None = None
) -> None:
    """COPY into a temp staging table, then INSERT .. ON CONFLICT DO UPDATE.

    The WHERE ... IS DISTINCT FROM clause skips rows that did not change, so a
    repeat import rewrites nothing (no table bloat, no spurious updated_at).
    """
    ident = sql.Identifier
    if df.height == 0:
        if delete_stale_for_season is not None:  # source has nothing: clear the season
            cur.execute(sql.SQL("DELETE FROM {} WHERE season = %s").format(ident(table)), (delete_stale_for_season,))
        return
    staging = f"_stage_{table}"
    cols = df.columns
    update_cols = [c for c in cols if c not in key]
    cur.execute(sql.SQL("CREATE TEMP TABLE {} (LIKE {} INCLUDING DEFAULTS) ON COMMIT DROP").format(ident(staging), ident(table)))
    copy_frame(cur, staging, df)
    if delete_stale_for_season is not None:
        on = sql.SQL(" AND ").join(sql.SQL("s.{c} = t.{c}").format(c=ident(c)) for c in key)
        cur.execute(
            sql.SQL("DELETE FROM {t} t WHERE t.season = %s AND NOT EXISTS (SELECT 1 FROM {s} s WHERE {on})").format(
                t=ident(table), s=ident(staging), on=on),
            (delete_stale_for_season,),
        )
    col_list = sql.SQL(", ").join(ident(c) for c in cols)
    sets = [sql.SQL("{c} = EXCLUDED.{c}").format(c=ident(c)) for c in update_cols]
    if table == "players":
        sets.append(sql.SQL("updated_at = now()"))
    changed = sql.SQL("({}) IS DISTINCT FROM ({})").format(
        sql.SQL(", ").join(sql.SQL("{}.{}").format(ident(table), ident(c)) for c in update_cols),
        sql.SQL(", ").join(sql.SQL("EXCLUDED.{}").format(ident(c)) for c in update_cols),
    )
    if not update_cols:  # every column is part of the key: insert-only
        cur.execute(sql.SQL("INSERT INTO {t} ({cols}) SELECT {cols} FROM {s} ON CONFLICT ({k}) DO NOTHING").format(
            t=ident(table), cols=col_list, s=ident(staging), k=sql.SQL(", ").join(ident(c) for c in key)))
        return
    cur.execute(
        sql.SQL("INSERT INTO {t} ({cols}) SELECT {cols} FROM {s} ON CONFLICT ({k}) DO UPDATE SET {sets} WHERE {changed}").format(
            t=ident(table), cols=col_list, s=ident(staging),
            k=sql.SQL(", ").join(ident(c) for c in key), sets=sql.SQL(", ").join(sets), changed=changed,
        )
    )


SEASON_TABLE_KEYS = {
    "player_game_stats": ["player_id", "game_id"],
    "player_season_stats": ["player_id", "season", "season_type"],
    "player_team_season_stats": ["player_id", "season", "season_type", "team"],
    "player_team_seasons": ["player_id", "season", "team"],
    "data_coverage": ["season", "category", "item"],
}


def sync_season(cur: psycopg.Cursor, table: str, season: int, df: pl.DataFrame) -> None:
    """Make the DB rows for `season` in `table` exactly equal `df` (minimal writes)."""
    upsert_frame(cur, table, df, SEASON_TABLE_KEYS[table], delete_stale_for_season=season)


# --------------------------------------------------------------------------- orchestration
def check_schema(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        have = {r[0] for r in cur.fetchall()}
    missing = [t for t in TABLES if t not in have]
    if missing:
        raise SystemExit(
            f"Missing tables: {missing}\n"
            "Run database/migrations/001_initial_schema.sql in the Supabase SQL Editor first "
            "(see scripts/nfl_data/README.md, step 3)."
        )


def load_dimensions(conn: psycopg.Connection, res: TransformResult) -> None:
    t = time.time()
    with conn.transaction(), conn.cursor() as cur:
        upsert_frame(cur, "teams", res.teams, ["team_abbr"])
        upsert_frame(cur, "players", res.players, ["player_id"])
        upsert_frame(cur, "player_external_ids", res.player_external_ids, ["source", "external_id"])
    log.info("dimensions   teams=%d players=%d external_ids=%d  (%.1fs)",
             res.teams.height, res.players.height, res.player_external_ids.height, time.time() - t)


def load_season(conn: psycopg.Connection, tables: SeasonTables) -> None:
    t = time.time()
    s = tables.season
    with conn.transaction(), conn.cursor() as cur:  # one transaction per season: all or nothing
        upsert_frame(cur, "games", tables.games, ["game_id"])
        sync_season(cur, "player_game_stats", s, tables.player_game_stats)
        sync_season(cur, "player_season_stats", s, tables.player_season_stats)
        sync_season(cur, "player_team_season_stats", s, tables.player_team_season_stats)
        sync_season(cur, "player_team_seasons", s, tables.player_team_seasons)
        sync_season(cur, "data_coverage", s, tables.data_coverage)
    log.info(
        "season %d  games=%d game_stats=%d season_stats=%d team_season=%d team_seasons=%d  (%.1fs)",
        s, tables.games.height, tables.player_game_stats.height, tables.player_season_stats.height,
        tables.player_team_season_stats.height, tables.player_team_seasons.height, time.time() - t,
    )


def maintain(conn: psycopg.Connection) -> None:
    """VACUUM (ANALYZE) after a bulk load.

    Replacing a season deletes old rows; PostgreSQL keeps them as "dead tuples"
    until vacuumed. VACUUM makes that space reusable (so repeat imports do not
    grow the database) and ANALYZE refreshes the planner's statistics so queries
    stay fast. Must run outside a transaction, hence autocommit.
    """
    t = time.time()
    for table in TABLES:
        conn.execute(sql.SQL("VACUUM (ANALYZE) {}").format(sql.Identifier(table)))
    log.info("vacuum + analyze done (%.1fs)", time.time() - t)


def check_connection() -> None:
    url = get_database_url()
    log.info("connecting to %s", describe_url(url))
    with connect(url) as conn, conn.cursor() as cur:
        cur.execute("SELECT version(), current_user, current_database()")
        version, user, dbname = cur.fetchone()
        # Ask the CLIENT side (laptop -> server). pg_stat_ssl would report the server's own
        # session, which behind Supabase's pooler is the pooler -> database hop, not ours.
        tls = conn.pgconn.ssl_in_use
        print(f"connected: {version.split(',')[0]} | user={user} | db={dbname} | tls={'yes' if tls else 'NO'}")
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
        have = {r[0] for r in cur.fetchall()}
        for t in TABLES:
            print(f"  {'ok     ' if t in have else 'MISSING'} {t}")
        if not all(t in have for t in TABLES):
            print("Run database/migrations/001_initial_schema.sql in the Supabase SQL Editor.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    add_season_args(ap)
    ap.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    ap.add_argument("--dry-run", action="store_true", help="Transform and report; never connect to the database")
    ap.add_argument("--check", action="store_true", help="Only test the database connection and tables")
    ap.add_argument("--skip-vacuum", action="store_true", help="Do not VACUUM ANALYZE after loading")
    ap.add_argument("--batch-size", type=int, default=0, help="Transform+load this many seasons at a time (0 = all at once)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    setup_logging(args.verbose)

    if args.check:
        check_connection()
        return

    seasons = resolve_seasons(args)
    log.info("importing seasons %s", f"{seasons[0]}-{seasons[-1]} ({len(seasons)})" if len(seasons) > 1 else seasons)
    batches = [seasons[i:i + args.batch_size] for i in range(0, len(seasons), args.batch_size)] if args.batch_size > 0 else [seasons]

    if args.dry_run:
        for b in batches:
            summarize(build_all(b, args.raw_dir))
        log.info("dry run complete: nothing written to the database")
        return

    url = get_database_url()
    log.info("target: %s", describe_url(url))
    started = time.time()
    with connect(url) as conn:
        # autocommit => each `with conn.transaction()` below is a real BEGIN..COMMIT
        # block that rolls back as a unit if anything inside it raises.
        conn.autocommit = True
        check_schema(conn)
        for i, b in enumerate(batches, 1):
            log.info("batch %d/%d: seasons %s", i, len(batches), f"{b[0]}-{b[-1]}" if len(b) > 1 else b[0])
            res = build_all(b, args.raw_dir)  # transform failures happen BEFORE touching the DB
            try:
                load_dimensions(conn, res)
                for season in b:
                    load_season(conn, res.by_season[season])
            except Exception:
                log.exception("load failed; the failing transaction was rolled back (earlier committed seasons remain)")
                raise SystemExit(1) from None
        if not args.skip_vacuum:
            maintain(conn)
    log.info("import finished in %.1fs. Next: python scripts/nfl_data/validate.py", time.time() - started)


if __name__ == "__main__":
    main()

"""Validate what is IN the database. Exits non-zero if any check fails.

    python scripts/nfl_data/validate.py                       # 2024
    python scripts/nfl_data/validate.py --all --report data/processed/validation_report.md
    python scripts/nfl_data/validate.py --save-fingerprint /tmp/fp.json     # after import #1
    python scripts/nfl_data/validate.py --check-fingerprint /tmp/fp.json    # after import #2 => must match

Checks (each prints PASS / FAIL / INFO):
  1. row counts in the DB equal what the transform produces from the raw files
  2. no orphan foreign keys; stat rows agree with the games table
  3. game rows summed per player == the source's season summary (every stat)
  4. team-season table == game rows grouped by team (independent SQL aggregate)
  5. per-team splits of traded players add back up to their season totals
  6. unrecorded stats are NULL (not 0); recorded stats have no NULLs
  7. RLS enabled and no public-API grants
  8. storage used
  9. every query in database/queries/example_questions.sql runs
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import psycopg
from common import RAW_DIR, REPO_ROOT, add_season_args, resolve_seasons, setup_logging
from db import TABLES, connect, describe_url, get_database_url
from stat_columns import STAT_DB_COLUMNS, STATS
from transform import build_all

QUERIES_FILE = REPO_ROOT / "database" / "queries" / "example_questions.sql"
SEASON_TABLES = ["games", "player_game_stats", "player_season_stats", "player_team_season_stats", "player_team_seasons", "data_coverage"]
NULLABLE_ALWAYS = {"fg_long", "pt_long"}  # NULL legitimately means "no attempt"


class Results:
    def __init__(self) -> None:
        self.lines: list[tuple[str, str, str]] = []

    def add(self, status: str, name: str, detail: str = "") -> None:
        self.lines.append((status, name, detail))
        print(f"[{status}] {name}" + (f" -- {detail}" if detail else ""))

    def check(self, ok: bool, name: str, detail: str = "") -> bool:
        self.add("PASS" if ok else "FAIL", name, detail)
        return ok

    @property
    def failed(self) -> int:
        return sum(1 for s, _, _ in self.lines if s == "FAIL")


def q(cur: psycopg.Cursor, sql: str, params: tuple | list | None = None) -> list[tuple]:
    cur.execute(sql, params)
    return cur.fetchall()


def scalar(cur: psycopg.Cursor, sql: str, params: tuple | list | None = None):
    return q(cur, sql, params)[0][0]


# ----------------------------------------------------------------------------- checks
def check_counts(cur, seasons, res: Results, raw_dir: Path) -> dict:
    expected = build_all(seasons, raw_dir)
    res.check(scalar(cur, "select count(*) from teams") == 32, "teams: 32 franchises")
    db_players = {r[0] for r in q(cur, "select player_id from players")}
    missing = set(expected.players["player_id"].to_list()) - db_players
    res.check(not missing, "players: every transformed player is in the DB",
              f"{len(db_players)} in DB, {expected.players.height} expected, {len(missing)} missing")
    ext = scalar(cur, "select count(*) from player_external_ids")
    res.check(ext >= expected.player_external_ids.height, "player_external_ids: all present", f"{ext} in DB")
    for t in SEASON_TABLES:
        db = dict(q(cur, f"select season, count(*) from {t} where season = any(%s) group by 1", (seasons,)))
        bad = []
        for s in seasons:
            exp = getattr(expected.by_season[s], t).height
            if db.get(s, 0) != exp:
                bad.append(f"{s}: db={db.get(s, 0)} expected={exp}")
        res.check(not bad, f"{t}: row counts match transform output for {len(seasons)} season(s)",
                  "; ".join(bad[:5]) or f"{sum(db.values())} rows")
    return {"expected": expected}


def check_integrity(cur, seasons, res: Results) -> None:
    orphan_sql = {
        "player_game_stats -> players": "select count(*) from player_game_stats x left join players p using (player_id) where p.player_id is null and x.season = any(%s)",
        "player_game_stats -> games": "select count(*) from player_game_stats x left join games g using (game_id) where g.game_id is null and x.season = any(%s)",
        "player_season_stats -> players": "select count(*) from player_season_stats x left join players p using (player_id) where p.player_id is null and x.season = any(%s)",
        "player_team_season_stats -> players": "select count(*) from player_team_season_stats x left join players p using (player_id) where p.player_id is null and x.season = any(%s)",
        "player_team_seasons -> players": "select count(*) from player_team_seasons x left join players p using (player_id) where p.player_id is null and x.season = any(%s)",
    }
    for name, sql in orphan_sql.items():
        res.check(scalar(cur, sql, (seasons,)) == 0, f"no orphan rows: {name}")

    n = scalar(cur, """select count(*) from player_game_stats s join games g using (game_id)
        where s.season = any(%s) and (s.season <> g.season or s.week <> g.week or s.season_type <> g.season_type
          or not ((s.team = g.home_team and s.opponent = g.away_team) or (s.team = g.away_team and s.opponent = g.home_team)))""", (seasons,))
    res.check(n == 0, "game stats agree with games table (season, week, type, team vs opponent)", f"{n} bad rows" if n else "")

    n = scalar(cur, """select count(*) from (select 1 from player_game_stats where season = any(%s)
        group by player_id, season, season_type, week having count(*) > 1) d""", (seasons,))
    res.check(n == 0, "no player has two game rows in the same week", f"{n} duplicates" if n else "")

    n = scalar(cur, """select count(*) from (select lower(display_name), birth_date from players where birth_date is not null
        group by 1, 2 having count(*) > 1) d""")
    res.add("INFO", "players with same name AND birth date but different ids (review; can be genuinely different people, e.g. two 'Kevin White's)", f"{n}")
    n = scalar(cur, "select count(*) from (select lower(display_name) from players group by 1 having count(*) > 1) d")
    res.add("INFO", "players sharing a display name (why names are not keys)", f"{n} names used by 2+ different player_ids")


def stat_diff_report(cur, left: str, right: str, join_on: str, seasons, extra_where: str = "") -> tuple[int, dict[str, int], list]:
    """Compare two relations that both expose the stat columns, NULL-safely."""
    cols = STAT_DB_COLUMNS
    per_col = ", ".join(f"count(*) filter (where l.{c} is distinct from r.{c}) as {c}" for c in cols)
    row = q(cur, f"""select count(*) as joined,
                           count(*) filter (where l.player_id is null or r.player_id is null) as one_sided,
                           count(*) filter (where l.games is distinct from r.games) as games_diff, {per_col}
                    from {left} l full join {right} r on {join_on}
                    where coalesce(l.season, r.season) = any(%s) {extra_where}""", (seasons,))[0]
    joined, one_sided, games_diff, *diffs = row
    bad = {c: d for c, d in zip(cols, diffs, strict=True) if d}
    if games_diff:
        bad["games"] = games_diff
    if one_sided:
        bad["_rows_on_one_side_only"] = one_sided
    return joined, bad, []


def check_sums(cur, seasons, res: Results) -> None:
    game_sum = f"""(select player_id, season, count(*)::smallint as games,
        {", ".join((f"max({s.db})" if s.agg == "max" else f"sum({s.db})") + f" as {s.db}" for s in STATS)}
        from player_game_stats where season_type = 'REG' group by 1, 2)"""
    joined, bad, _ = stat_diff_report(
        cur, game_sum, "(select * from player_season_stats where season_type = 'REG')",
        "l.player_id = r.player_id and l.season = r.season", seasons)
    res.check(not bad, "game rows summed per player == source season totals (REG, every stat)",
              f"{joined} player-seasons compared" + (f"; mismatches by column: {bad}" if bad else ""))

    team_sum = f"""(select player_id, season, season_type, team, count(*)::smallint as games,
        {", ".join((f"max({s.db})" if s.agg == "max" else f"sum({s.db})") + f" as {s.db}" for s in STATS)}
        from player_game_stats group by 1, 2, 3, 4)"""
    joined, bad, _ = stat_diff_report(
        cur, team_sum, "player_team_season_stats",
        "l.player_id = r.player_id and l.season = r.season and l.season_type = r.season_type and l.team = r.team", seasons)
    res.check(not bad, "player_team_season_stats == game rows grouped by (player, season, type, team)",
              f"{joined} rows compared" + (f"; mismatches: {bad}" if bad else ""))

    split_sum = f"""(select player_id, season, sum(games)::smallint as games,
        {", ".join((f"max({s.db})" if s.agg == "max" else f"sum({s.db})") + f" as {s.db}" for s in STATS)}
        from player_team_season_stats where season_type = 'REG' group by 1, 2)"""
    joined, bad, _ = stat_diff_report(
        cur, split_sum, "(select * from player_season_stats where season_type = 'REG')",
        "l.player_id = r.player_id and l.season = r.season", seasons)
    res.check(not bad, "per-team splits add back up to season totals (traded players included)",
              f"{joined} player-seasons compared" + (f"; mismatches: {bad}" if bad else ""))

    n = scalar(cur, """select count(*) from (select 1 from player_team_season_stats where season_type='REG' and season = any(%s)
        group by player_id, season having count(*) > 1) t""", (seasons,))
    res.add("INFO", "traded players (2+ teams in one regular season)", f"{n}")
    rows = q(cur, """with t as (
          select s.player_id, s.season, s.receiving_yards as season_total, max(ts.receiving_yards) as best_single_team
          from player_season_stats s join player_team_season_stats ts
            on ts.player_id = s.player_id and ts.season = s.season and ts.season_type = 'REG'
          where s.season_type = 'REG' and s.season = any(%s) group by 1, 2, 3)
        select p.display_name, t.season, t.season_total, t.best_single_team
        from t join players p using (player_id) where t.season_total >= 1000 and t.best_single_team < 1000
        order by t.season, p.display_name""", (seasons,))
    res.add("INFO", "traded players over 1,000 rec yds in total but < 1,000 for any single team (would be false positives with season totals)",
            f"{len(rows)}" + (": " + "; ".join(f"{r[0]} {r[1]} ({r[2]} total, {r[3]} best team)" for r in rows[:6]) if rows else ""))


def check_nulls(cur, seasons, res: Results) -> None:
    bad = []
    for table in ("player_game_stats", "player_season_stats", "player_team_season_stats"):
        for s in seasons:
            nulls = q(cur, f"select {', '.join(f'count(*) filter (where {c} is null)' for c in STAT_DB_COLUMNS)}, count(*) from {table} where season = %s", (s,))[0]
            total = nulls[-1]
            status = dict(q(cur, "select item, status from data_coverage where season = %s and category <> 'games' and category <> 'rosters'", (s,)))
            for c, n in zip(STAT_DB_COLUMNS, nulls[:-1], strict=True):
                st = status.get(c)
                if total == 0:
                    continue
                if st == "not_recorded" and n != total:
                    bad.append(f"{table} {s} {c}: not_recorded but {total - n} non-NULL values")
                elif st != "not_recorded" and c not in NULLABLE_ALWAYS and n:
                    bad.append(f"{table} {s} {c}: {n} unexpected NULLs")
    res.check(not bad, "unrecorded stats are NULL; recorded stats contain no NULLs", "; ".join(bad[:5]))
    rows = q(cur, "select season, item from data_coverage where status = 'not_recorded' and season = any(%s) order by 1, 2", (seasons,))
    if rows:
        by: dict[int, list[str]] = {}
        for s, i in rows:
            by.setdefault(s, []).append(i)
        res.add("INFO", "stats the source did NOT record (stored as NULL)", "; ".join(f"{s}: {', '.join(v)}" for s, v in by.items()))


def check_security(cur, res: Results) -> None:
    rls = dict(q(cur, "select relname, relrowsecurity from pg_class where relnamespace = 'public'::regnamespace and relkind = 'r'"))
    off = [t for t in TABLES if not rls.get(t)]
    res.check(not off, "row level security enabled on all tables", f"RLS off: {off}" if off else "")
    roles = [r[0] for r in q(cur, "select rolname from pg_roles where rolname in ('anon', 'authenticated')")]
    if not roles:
        res.add("INFO", "anon/authenticated roles not present (plain Postgres): grant check skipped")
        return
    leaks = [f"{r}:{t}" for r in roles for t in TABLES
             if scalar(cur, "select has_table_privilege(%s, %s, 'SELECT,INSERT,UPDATE,DELETE')", (r, f"public.{t}"))]
    res.check(not leaks, "anon/authenticated have no privileges on any NFL table", ", ".join(leaks[:5]))


def check_storage(cur, res: Results) -> dict[str, int]:
    sizes = {t: scalar(cur, "select pg_total_relation_size(%s::regclass)", (f"public.{t}",)) for t in TABLES}
    total = sum(sizes.values())
    res.add("INFO", "storage (table + indexes)", ", ".join(f"{t}={v / 1e6:.1f}MB" for t, v in sizes.items()))
    res.add("INFO", "storage total for NFL tables", f"{total / 1e6:.1f} MB (Supabase free plan database limit: 500 MB)")
    return sizes


def run_example_queries(cur, res: Results) -> list[tuple[str, int]]:
    text = QUERIES_FILE.read_text()
    parts = re.split(r"^-- @query\s+", text, flags=re.M)[1:]
    out = []
    for part in parts:
        title, _, body = part.partition("\n")
        try:
            rows = q(cur, body.strip().rstrip(";"))
            out.append((title.strip(), len(rows)))
            res.check(True, f"example query runs: {title.strip()}", f"{len(rows)} rows")
        except psycopg.Error as e:
            res.check(False, f"example query runs: {title.strip()}", str(e).splitlines()[0])
            cur.connection.rollback()
    if not parts:
        res.check(False, "example queries file has '-- @query' sections")
    return out


def fingerprint(cur, seasons) -> dict:
    fp = {}
    for t in TABLES:
        where = "where season = any(%s)" if t in SEASON_TABLES else ""
        params = (seasons,) if where else None
        # order-independent hash of every row, ignoring volatile timestamp columns
        fp[t] = [str(x) for x in q(cur, f"""select count(*), coalesce(sum(hashtextextended((to_jsonb(t) - 'updated_at' - 'checked_at')::text, 0)::numeric), 0)
                                           from {t} t {where}""", params)[0]]
    return fp


# ----------------------------------------------------------------------------- report
DEFENSE_REPORT_ITEMS = (
    "def_tackles_solo", "def_sacks", "def_interceptions",
    "def_pass_defended", "def_tackles_for_loss", "def_qb_hits",
)


def _coverage_cell(entry: tuple | None) -> str:
    """Format one (nonzero_rows, total_rows, status) coverage entry for the markdown report."""
    if entry is None:
        return "-"
    nonzero, total, status = entry
    if status == "not_recorded":
        return "NULL (not recorded)"
    return f"{100 * nonzero / max(total, 1):.1f}%"


def write_report(path: Path, cur, seasons, res: Results, sizes: dict, qrows: list) -> None:
    L = ["# NFL database validation report", "", f"Seasons: {seasons[0]}-{seasons[-1]} ({len(seasons)})", ""]
    L += ["## Row counts", "", "| table | rows |", "|---|---|"]
    for t in TABLES:
        n = scalar(cur, f"select count(*) from {t}")
        L.append(f"| {t} | {n:,} |")
    L += ["", "## Per season", "", "| season | games | game stats | season stats | team-season | team seasons | players with stats |", "|---|---|---|---|---|---|---|"]
    for s in seasons:
        c = [scalar(cur, f"select count(*) from {t} where season = %s", (s,)) for t in
             ("games", "player_game_stats", "player_season_stats", "player_team_season_stats", "player_team_seasons")]
        pl_n = scalar(cur, "select count(distinct player_id) from player_game_stats where season = %s", (s,))
        L.append(f"| {s} | " + " | ".join(f"{x:,}" for x in c) + f" | {pl_n:,} |")
    L += ["", "## Stats not recorded by the source (stored as NULL)", ""]
    rows = q(cur, "select season, string_agg(item, ', ' order by item) from data_coverage where status = 'not_recorded' and season = any(%s) group by 1 order by 1", (seasons,))
    L += [f"- **{s}**: {items}" for s, items in rows] or ["- none"]
    L += ["", "## Stats that are all zero in a season but kept as 0 (rare events)", ""]
    rows = q(cur, "select season, string_agg(item, ', ' order by item) from data_coverage where status = 'all_zero' and season = any(%s) group by 1 order by 1", (seasons,))
    L += [f"- **{s}**: {items}" for s, items in rows] or ["- none"]
    L += ["", "## Incomplete datasets", ""]
    rows = q(cur, "select season, item, nonzero_rows, total_rows, notes from data_coverage where status = 'partial' and season = any(%s) order by 1", (seasons,))
    L += [f"- **{s}** `{i}`: {a}/{b} - {n}" for s, i, a, b, n in rows] or ["- none"]
    L += ["", "## Defensive data availability (share of player-game rows with a non-zero value)", "",
          "| season | solo tackles | sacks | interceptions | passes defended | tackles for loss | QB hits |", "|---|---|---|---|---|---|---|"]
    for s in seasons:
        d = {i: (nz, tot, st) for i, nz, tot, st in q(cur, "select item, nonzero_rows, total_rows, status from data_coverage where season = %s and category = 'defense'", (s,))}
        cells = [_coverage_cell(d.get(k)) for k in DEFENSE_REPORT_ITEMS]
        L.append(f"| {s} | " + " | ".join(cells) + " |")
    L += ["", "## Storage", "", "| table | MB |", "|---|---|"] + [f"| {t} | {v / 1e6:.2f} |" for t, v in sizes.items()]
    L += [f"| **total** | **{sum(sizes.values()) / 1e6:.1f}** |", ""]
    L += ["## Example queries", "", "| query | rows |", "|---|---|"] + [f"| {t} | {n:,} |" for t, n in qrows]
    L += ["", "## All checks", ""] + [f"- **{s}** {n}" + (f" - {d}" if d else "") for s, n, d in res.lines]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L) + "\n")
    print(f"\nreport written to {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    add_season_args(ap)
    ap.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    ap.add_argument("--report", type=Path, help="Write a markdown validation report")
    ap.add_argument("--save-fingerprint", type=Path)
    ap.add_argument("--check-fingerprint", type=Path)
    ap.add_argument("--skip-counts", action="store_true", help="Skip re-running the transform for row-count comparison")
    args = ap.parse_args()
    setup_logging(False)
    seasons = resolve_seasons(args)
    url = get_database_url()
    print(f"validating seasons {seasons if len(seasons) < 4 else f'{seasons[0]}-{seasons[-1]}'} on {describe_url(url)}\n")
    res = Results()
    with connect(url) as conn:
        conn.autocommit = True
        cur = conn.cursor()
        have = {r[0] for r in q(cur, "select table_name from information_schema.tables where table_schema = 'public'")}
        if not res.check(all(t in have for t in TABLES), "all tables exist"):
            sys.exit(1)
        if not args.skip_counts:
            check_counts(cur, seasons, res, args.raw_dir)
        check_integrity(cur, seasons, res)
        check_sums(cur, seasons, res)
        check_nulls(cur, seasons, res)
        check_security(cur, res)
        sizes = check_storage(cur, res)
        qrows = run_example_queries(cur, res)

        fp = fingerprint(cur, seasons)
        if args.save_fingerprint:
            args.save_fingerprint.write_text(json.dumps(fp, indent=2))
            print(f"fingerprint saved to {args.save_fingerprint}")
        if args.check_fingerprint:
            old = json.loads(args.check_fingerprint.read_text())
            diff = {t: (old.get(t), fp[t]) for t in fp if old.get(t) != fp[t]}
            res.check(not diff, "idempotent: row counts and row contents identical to the saved fingerprint", str(diff) if diff else "")
        if args.report:
            write_report(args.report, cur, seasons, res, sizes, qrows)

    print(f"\n{sum(1 for s, _, _ in res.lines if s == 'PASS')} passed, {res.failed} failed")
    sys.exit(1 if res.failed else 0)


if __name__ == "__main__":
    main()

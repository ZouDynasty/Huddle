#!/usr/bin/env python3
"""Generate (or regenerate) the NFL trivia question bank into Postgres.

Idempotent: re-running replaces answers for the selected questions.

  python scripts/question_bank/generate.py --migrate          # apply 002_*.sql
  python scripts/question_bank/generate.py --smoke            # small test batch
  python scripts/question_bank/generate.py                    # full bank
  python scripts/question_bank/generate.py --report PATH.md
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

# Reuse ETL helpers (same DATABASE_URL / season constants).
_NFL = Path(__file__).resolve().parents[1] / "nfl_data"
sys.path.insert(0, str(_NFL))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import FIRST_SEASON, LAST_COMPLETED_SEASON, REPO_ROOT, setup_logging  # noqa: E402
from db import connect, describe_url, get_database_url  # noqa: E402
from queries import (  # noqa: E402
    career_answers_sql,
    game_answers_sql,
    question_id_for,
    recent_answers_from_performances,
    recent_performances_sql,
    season_answers_sql,
    team_season_answers_sql,
)
from queries_ext import (  # noqa: E402
    career_rank_sql,
    combined_game_sql,
    combined_season_sql,
    consecutive_sql,
    playoff_career_sql,
    playoff_game_sql,
    playoff_season_sql,
    repeated_sql,
    season_rank_sql,
    specific_season_sql,
    team_count_sql,
    team_pair_sql,
)
from templates import COVERAGE_LABEL, Template, curated_templates  # noqa: E402

log = logging.getLogger("question_bank")

MIGRATIONS = [
    REPO_ROOT / "database" / "migrations" / "002_question_bank.sql",
    REPO_ROOT / "database" / "migrations" / "003_question_bank_expand.sql",
]
SMOKE_IDS = (
    "season__wr_rec_yds_1500",
    "team_season__wr_rec_yds_1000",  # expands; smoke keeps PIT only via --teams
    "career__wr_rec_yds_10000",
    "game__wr_rec_yds_200",
    "recent_game__wr_rec_yds_200",
)

def apply_migration(conn: psycopg.Connection) -> None:
    for path in MIGRATIONS:
        with conn.cursor() as cur:
            cur.execute(path.read_text())
        conn.commit()
        log.info("Applied %s", path.relative_to(REPO_ROOT))


def upsert_templates(conn: psycopg.Connection, templates: list[Template]) -> None:
    sql = """
    insert into question_templates (
      template_id, question_type, prompt_template, statistic, threshold,
      position_mode, expand_teams, season_type, recent_limit, min_answers,
      coverage_note, enabled, notes, definition, min_answers_solo
    ) values (
      %(template_id)s, %(question_type)s, %(prompt_template)s, %(statistic)s, %(threshold)s,
      %(position_mode)s, %(expand_teams)s, %(season_type)s, %(recent_limit)s, %(min_answers)s,
      %(coverage_note)s, %(enabled)s, %(notes)s, %(definition)s, %(min_answers_solo)s
    )
    on conflict (template_id) do update set
      question_type = excluded.question_type,
      prompt_template = excluded.prompt_template,
      statistic = excluded.statistic,
      threshold = excluded.threshold,
      position_mode = excluded.position_mode,
      expand_teams = excluded.expand_teams,
      season_type = excluded.season_type,
      recent_limit = excluded.recent_limit,
      min_answers = excluded.min_answers,
      coverage_note = excluded.coverage_note,
      enabled = excluded.enabled,
      notes = excluded.notes,
      definition = excluded.definition,
      min_answers_solo = excluded.min_answers_solo
    """
    with conn.cursor() as cur:
        for t in templates:
            row = t.as_row()
            row["definition"] = Jsonb(row["definition"])
            cur.execute(sql, row)
    conn.commit()
    log.info("Upserted %d templates", len(templates))


def load_teams(conn: psycopg.Connection) -> list[tuple[str, str, str]]:
    with conn.cursor() as cur:
        cur.execute("select team_abbr, team_name, team_nick from teams order by team_abbr")
        return list(cur.fetchall())


def fetch_answers(
    conn: psycopg.Connection,
    template: Template,
    team_abbr: str | None,
    season: int | None = None,
) -> tuple[list[dict], int | None]:
    """Return (answer rows, recent_available). recent_available is set only for recent_game."""
    season_type = template.season_type
    start, end = FIRST_SEASON, LAST_COMPLETED_SEASON
    thr = float(template.threshold)

    with conn.cursor() as cur:
        if template.question_type == "season":
            cur.execute(season_answers_sql(template), (season_type, start, end, thr))
        elif template.question_type == "team_season":
            assert team_abbr
            cur.execute(team_season_answers_sql(template), (team_abbr, season_type, start, end, thr))
        elif template.question_type == "career":
            cur.execute(career_answers_sql(template), (season_type, start, end, thr))
        elif template.question_type == "game":
            cur.execute(game_answers_sql(template), (season_type, start, end, thr))
        elif template.question_type == "recent_game":
            limit = int(template.recent_limit or 20)
            cur.execute(recent_performances_sql(template), (season_type, start, end, thr, limit))
            perf = cur.fetchall()
            return recent_answers_from_performances(perf), len(perf)
        elif template.question_type == "combined_season":
            cur.execute(combined_season_sql(template), (season_type, start, end))
        elif template.question_type == "combined_game":
            cur.execute(combined_game_sql(template), (season_type, start, end))
        elif template.question_type == "season_rank":
            cur.execute(season_rank_sql(template), (season, int(template.rank_n or template.threshold)))
        elif template.question_type == "career_rank":
            cur.execute(career_rank_sql(template), (start, end, int(template.rank_n or template.threshold)))
        elif template.question_type == "specific_season":
            cur.execute(specific_season_sql(template), (season, thr))
        elif template.question_type == "repeated":
            cur.execute(repeated_sql(template), (start, end, thr, int(template.min_qualifying_seasons or 1)))
        elif template.question_type == "consecutive":
            need = int(template.consecutive_seasons or 2)
            cur.execute(consecutive_sql(template), (start, end, thr, need, need))
        elif template.question_type == "team_count":
            cur.execute(team_count_sql(template), (start, end, int(template.min_franchises or template.threshold)))
        elif template.question_type == "team_pair":
            a, b = template.franchises
            cur.execute(team_pair_sql(template), (start, end, a, b))
        elif template.question_type == "playoff_game":
            cur.execute(playoff_game_sql(template, super_bowl=False), (start, end, thr))
        elif template.question_type == "super_bowl":
            cur.execute(playoff_game_sql(template, super_bowl=True), (start, end, thr))
        elif template.question_type == "playoff_season":
            cur.execute(playoff_season_sql(template), (start, end, thr))
        elif template.question_type == "playoff_career":
            cur.execute(playoff_career_sql(template), (start, end, thr))
        else:
            raise ValueError(template.question_type)

        cols = [d.name for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()], None


def render_prompt(
    template: Template,
    team: tuple[str, str, str] | None,
    recent_n: int | None,
    season: int | None = None,
) -> str:
    text = template.prompt_template
    fields = {
        "n": recent_n if recent_n is not None else (template.rank_n or template.recent_limit or ""),
        "year": season if season is not None else "",
    }
    if team:
        abbr, name, nick = team
        fields.update(team_abbr=abbr, team_name=name, team_nick=nick)
    if any(tok in text for tok in ("{n}", "{year}", "{team_nick}", "{team_name}", "{team_abbr}")):
        text = text.format(**fields)
    return text


def eligibility(
    template: Template, answer_count: int, recent_available: int | None,
) -> tuple[str, bool, bool]:
    """Return (status, solo_eligible, multiplayer_eligible).

    Solo uses min_answers_solo. Multiplayer (Puffer Party) uses min_answers.
    A question can be enabled for Solo without enough answers for multiplayer.
    """
    if not template.enabled:
        return "disabled", False, False
    if template.question_type == "recent_game" and not recent_available:
        return "skipped", False, False
    solo = answer_count >= template.min_answers_solo
    multi = answer_count >= template.min_answers
    if not solo:
        return "insufficient_answers", False, False
    return "enabled", True, multi


def upsert_question(
    conn: psycopg.Connection,
    *,
    qid: str,
    template: Template,
    prompt: str,
    team_abbr: str | None,
    answers: list[dict],
    recent_available: int | None,
    season: int | None = None,
) -> dict:
    answer_count = len(answers)
    status, solo, multi = eligibility(template, answer_count, recent_available)
    # For recent_game with fewer than the requested window, rewrite "last N" accurately.
    if template.question_type == "recent_game" and recent_available is not None:
        n = recent_available
        if n < (template.recent_limit or 20):
            if n == 0:
                prompt = template.prompt_template.replace("one of the last {n}", "a")
                prompt = prompt.replace(" games ", " game ").replace("{n}", str(n))
            else:
                prompt = template.prompt_template.format(n=n)
            if n == 0:
                status = "skipped"

    coverage_start = season if season is not None else FIRST_SEASON
    coverage_end = season if season is not None else LAST_COMPLETED_SEASON
    coverage_label = template.coverage_note or COVERAGE_LABEL
    params = {
        "min_answers": template.min_answers,
        "min_answers_solo": template.min_answers_solo,
        "recent_limit": template.recent_limit,
        "recent_available": recent_available,
        "season": season,
        "definition": template.definition(),
    }

    with conn.cursor() as cur:
        cur.execute(
            """
            insert into questions (
              question_id, template_id, question_type, prompt, statistic, threshold,
              position_mode, team_abbr, season_type, coverage_start, coverage_end,
              coverage_label, recent_limit, recent_available, answer_count, status,
              solo_eligible, multiplayer_eligible, params, generated_at
            ) values (
              %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now()
            )
            on conflict (question_id) do update set
              template_id = excluded.template_id,
              question_type = excluded.question_type,
              prompt = excluded.prompt,
              statistic = excluded.statistic,
              threshold = excluded.threshold,
              position_mode = excluded.position_mode,
              team_abbr = excluded.team_abbr,
              season_type = excluded.season_type,
              coverage_start = excluded.coverage_start,
              coverage_end = excluded.coverage_end,
              coverage_label = excluded.coverage_label,
              recent_limit = excluded.recent_limit,
              recent_available = excluded.recent_available,
              answer_count = excluded.answer_count,
              status = excluded.status,
              solo_eligible = excluded.solo_eligible,
              multiplayer_eligible = excluded.multiplayer_eligible,
              params = excluded.params,
              generated_at = now()
            """,
            (
                qid, template.template_id, template.question_type, prompt,
                template.statistic, template.threshold, template.position_mode,
                team_abbr, template.season_type, coverage_start, coverage_end,
                coverage_label, template.recent_limit, recent_available,
                answer_count, status, solo, multi, Jsonb(params),
            ),
        )
        cur.execute("delete from question_answers where question_id = %s", (qid,))
        for a in answers:
            meta = a.get("metadata") or {}
            if isinstance(meta, dict):
                meta = Jsonb(meta)
            cur.execute(
                """
                insert into question_answers (
                  question_id, player_id, qualifying_count, best_value,
                  qualifying_seasons, qualifying_game_ids, qualifying_game_dates,
                  teams, most_recent_season, most_recent_game_id, most_recent_game_date, metadata
                ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    qid, a["player_id"], a["qualifying_count"], a["best_value"],
                    a["qualifying_seasons"], a["qualifying_game_ids"], a["qualifying_game_dates"],
                    a["teams"], a["most_recent_season"], a["most_recent_game_id"],
                    a["most_recent_game_date"], meta,
                ),
            )
    conn.commit()
    return {
        "question_id": qid,
        "question_type": template.question_type,
        "prompt": prompt,
        "answer_count": answer_count,
        "status": status,
        "coverage_label": coverage_label,
        "team_abbr": team_abbr,
        "recent_available": recent_available,
        "solo_eligible": solo,
        "multiplayer_eligible": multi,
    }


def generate_one(
    conn: psycopg.Connection,
    template: Template,
    team: tuple[str, str, str] | None = None,
    season: int | None = None,
) -> dict:
    team_abbr = team[0] if team else None
    qid = question_id_for(template, team_abbr, season)
    answers, recent_available = fetch_answers(conn, template, team_abbr, season)
    prompt = render_prompt(
        template, team,
        recent_n=recent_available if recent_available is not None else template.recent_limit,
        season=season,
    )
    return upsert_question(
        conn, qid=qid, template=template, prompt=prompt, team_abbr=team_abbr,
        answers=answers, recent_available=recent_available, season=season,
    )


def write_report(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Question bank report",
        "",
        f"Coverage window: **{FIRST_SEASON}–{LAST_COMPLETED_SEASON}** (regular season).",
        "",
        f"Generated questions: **{len(rows)}**",
        f"Enabled: **{sum(1 for r in rows if r['status'] == 'enabled')}**",
        f"Solo-eligible: **{sum(1 for r in rows if r.get('solo_eligible'))}**",
        f"Multiplayer-eligible: **{sum(1 for r in rows if r.get('multiplayer_eligible'))}**",
        f"Insufficient answers: **{sum(1 for r in rows if r['status'] == 'insufficient_answers')}**",
        f"Skipped: **{sum(1 for r in rows if r['status'] == 'skipped')}**",
        "",
        "Solo uses each template's `min_answers_solo`. Multiplayer uses `min_answers`.",
        "",
        "| question_id | type | answers | status | solo | multi | coverage | prompt |",
        "|---|---|---:|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda x: (x["question_type"], x["question_id"])):
        prompt = r["prompt"].replace("|", "\\|")
        lines.append(
            f"| `{r['question_id']}` | {r['question_type']} | {r['answer_count']} | "
            f"{r['status']} | {r.get('solo_eligible', '')} | {r.get('multiplayer_eligible', '')} | "
            f"{r['coverage_label']} | {prompt} |"
        )
    path.write_text("\n".join(lines) + "\n")
    log.info("Wrote report %s", path)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--migrate", action="store_true", help="Apply question-bank migrations, then generate unless this is the only step you need")
    p.add_argument("--smoke", action="store_true", help="Small verification batch (see SMOKE_IDS)")
    p.add_argument("--templates", nargs="+", help="Only these template_id values")
    p.add_argument("--teams", nargs="+", help="Limit team expansion to these abbreviations")
    p.add_argument(
        "--types", nargs="+",
        choices=[
            "season", "team_season", "career", "game", "recent_game",
            "combined_season", "combined_game", "season_rank", "career_rank",
            "specific_season", "repeated", "consecutive",
            "team_count", "team_pair",
            "playoff_game", "playoff_season", "playoff_career", "super_bowl",
        ],
    )
    p.add_argument("--report", type=Path, help="Write a markdown report to this path")
    p.add_argument("--dry-run", action="store_true", help="Compute answer counts without writing")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    setup_logging(args.verbose)
    url = get_database_url()
    log.info("Database %s", describe_url(url))

    templates = curated_templates()
    if args.smoke:
        templates = [t for t in templates if t.template_id in SMOKE_IDS]
    if args.templates:
        wanted = set(args.templates)
        templates = [t for t in templates if t.template_id in wanted]
    if args.types:
        templates = [t for t in templates if t.question_type in args.types]
    if not templates:
        raise SystemExit("No templates selected.")

    with connect(url) as conn:
        if args.migrate:
            apply_migration(conn)

        # Ensure tables exist when generating.
        with conn.cursor() as cur:
            cur.execute(
                "select to_regclass('public.question_templates'), "
                "to_regclass('public.questions'), to_regclass('public.question_answers')"
            )
            regs = cur.fetchone()
        if any(r is None for r in regs):
            raise SystemExit("Question-bank tables missing. Re-run with --migrate first.")

        if not args.dry_run:
            upsert_templates(conn, curated_templates())  # always keep full curated set in sync

        teams = load_teams(conn)
        if args.smoke and not args.teams:
            args.teams = ["PIT"]
        if args.teams:
            allow = {a.upper() for a in args.teams}
            teams = [t for t in teams if t[0] in allow]

        report_rows: list[dict] = []

        def record(template: Template, team, season: int | None) -> None:
            if args.dry_run:
                answers, n = fetch_answers(conn, template, team[0] if team else None, season)
                qid = question_id_for(template, team[0] if team else None, season)
                status, solo, multi = eligibility(template, len(answers), n)
                log.info("[dry-run] %s answers=%d status=%s", qid, len(answers), status)
                report_rows.append({
                    "question_id": qid,
                    "question_type": template.question_type,
                    "prompt": render_prompt(template, team, n or template.recent_limit, season),
                    "answer_count": len(answers),
                    "status": status,
                    "solo_eligible": solo,
                    "multiplayer_eligible": multi,
                    "coverage_label": template.coverage_note or COVERAGE_LABEL,
                    "team_abbr": team[0] if team else None,
                    "recent_available": n,
                })
                return
            row = generate_one(conn, template, team, season)
            log.info(
                "%s answers=%d status=%s solo=%s multi=%s",
                row["question_id"], row["answer_count"], row["status"],
                row["solo_eligible"], row["multiplayer_eligible"],
            )
            report_rows.append(row)

        for template in templates:
            if template.expand_teams:
                for team in teams:
                    record(template, team, None)
            elif template.seasons:
                for year in template.seasons:
                    record(template, None, year)
            else:
                record(template, None, None)

    report_path = args.report
    if report_path is None and not args.dry_run:
        report_path = REPO_ROOT / "data" / "processed" / "question_bank_report.md"
    if report_path is not None:
        write_report(report_rows, report_path)

    enabled = sum(1 for r in report_rows if r["status"] == "enabled")
    log.info("Done. %d questions (%d enabled).", len(report_rows), enabled)


if __name__ == "__main__":
    main()

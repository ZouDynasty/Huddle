#!/usr/bin/env python3
"""Score eligible NFL answers for rarity and write the result to Postgres.

Wikipedia is fetched only by this offline command, never during a game.

  python scripts/ranking/rank.py validate
  python scripts/ranking/rank.py migrate
  python scripts/ranking/rank.py score --question season__wr_rec_yds_1500 --dry-run
  python scripts/ranking/rank.py score --questions season__wr_rec_yds_1500 career__qb_pass_yds_40000 game__qb_pass_tds_5
  python scripts/ranking/rank.py score --all-enabled
  python scripts/ranking/rank.py score --question season__wr_rec_yds_1500 --cache-only
  python scripts/ranking/rank.py report --question season__wr_rec_yds_1500
  python scripts/ranking/rank.py report --bank
  python scripts/ranking/rank.py calibrate
  python scripts/ranking/rank.py override --question QUESTION --player PLAYER --note "why"

HUDDLE_WIKIMEDIA_CONTACT must be set before a command contacts Wikimedia.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

_NFL = Path(__file__).resolve().parents[1] / "nfl_data"
sys.path.insert(0, str(_NFL))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import store  # noqa: E402
from common import REPO_ROOT, setup_logging  # noqa: E402
from config import RankingConfig, load_config  # noqa: E402
from diskcache import IdentityCache  # noqa: E402
from httpclient import WikimediaSession, require_contact  # noqa: E402
from identity import (  # noqa: E402
    TERMINAL,
    HttpLookup,
    Identity,
    PlayerIdentityInput,
    keep_resolved,
    load_manuals,
    resolve_players,
)
from pageviews import PageviewCache, complete_month_window, fetch_pageviews  # noqa: E402
from popularity import (  # noqa: E402
    anchor_file,
    calibrate_anchors,
    popularity_for,
    read_anchors,
    write_anchors,
)
from report import format_bank, format_question, write_csv  # noqa: E402
from score import AnswerInput, rank_answers  # noqa: E402

log = logging.getLogger("ranking")
MANUALS = Path(__file__).with_name("identity_overrides.toml")
DATA_ROOT = REPO_ROOT / "data" / "ranking"
CACHE_ROOT = DATA_ROOT / "cache"
REPORT_DIR = REPO_ROOT / "data" / "processed"


def _questions(args: argparse.Namespace) -> list[str] | None:
    if getattr(args, "all_enabled", False) or getattr(args, "bank", False):
        return None
    ids: list[str] = []
    if getattr(args, "question", None):
        ids.append(args.question)
    ids.extend(getattr(args, "questions", None) or [])
    if not ids:
        raise SystemExit("Pass --question, --questions, or --all-enabled.")
    return list(dict.fromkeys(ids))


def _anchors(cfg: RankingConfig, prefer_config: bool):
    if prefer_config:
        return cfg.anchors
    stored = read_anchors(anchor_file(DATA_ROOT, cfg.version))
    return stored or cfg.anchors


def _players(conn, rows: list[AnswerInput]) -> list[PlayerIdentityInput]:
    ids = list(dict.fromkeys(row.answer["player_id"] for row in rows))
    found = {row["player_id"]: row for row in store.load_players(conn, ids)}
    players = []
    for player_id in ids:
        row = found.get(player_id, {"display_name": player_id, "birth_date": None, "pfr_ids": []})
        pfr_ids = [item for item in (row.get("pfr_ids") or []) if item]
        players.append(PlayerIdentityInput(
            player_id=player_id,
            display_name=row["display_name"],
            birth_date=row.get("birth_date"),
            pfr_id=pfr_ids[0] if len(pfr_ids) == 1 else None,
        ))
    return players


def _with_careers(conn, rows: list[AnswerInput]) -> list[AnswerInput]:
    careers = store.load_careers(conn, list({row.answer["player_id"] for row in rows}))
    return [
        AnswerInput(row.question, row.answer, row.player_name, careers.get(row.answer["player_id"]))
        for row in rows
    ]


def _resolve(players: list[PlayerIdentityInput], cfg: RankingConfig, cache_only: bool, refresh: set[str]) -> list[Identity]:
    cache = IdentityCache(CACHE_ROOT) if cfg.cache_enabled else None
    manuals = load_manuals(MANUALS)
    resolved: dict[str, Identity] = {}
    pending: list[PlayerIdentityInput] = []
    for player in players:
        if player.player_id in manuals:
            resolved[player.player_id] = manuals[player.player_id]
            if cache:
                cache.put(manuals[player.player_id])
            continue
        cached = None if cache is None or player.player_id in refresh else cache.get(player.player_id)
        if cached is not None and cached.status in TERMINAL:
            resolved[player.player_id] = cached
            continue
        if cache_only:
            resolved[player.player_id] = Identity(
                player_id=player.player_id, status="fetch_failed", method="not_cached",
                confidence="unresolved", detail={"reason": "no cached identity"},
            )
            continue
        pending.append(player)
    if pending:
        contact = require_contact(os.environ.get("HUDDLE_WIKIMEDIA_CONTACT"))
        session = WikimediaSession(contact, cfg.requests_per_second, cfg.max_retries)
        fresh = resolve_players(pending, HttpLookup(session, cfg), cfg)
        for item in fresh:
            previous = cache.get(item.player_id) if cache else None
            if item.player_id in refresh:
                previous = None
            chosen = keep_resolved(previous, item)
            resolved[item.player_id] = chosen
            if cache:
                cache.put(chosen)
    return [resolved[player.player_id] for player in players]


def _pageviews(identities: list[Identity], cfg: RankingConfig, cache_only: bool, refresh: set[str]):
    window = complete_month_window(date.today(), cfg.lookback_months)
    cache = PageviewCache(CACHE_ROOT) if cfg.cache_enabled else None
    titles = []
    for item in identities:
        if item.status == "verified" and item.wikipedia_title:
            titles.append(item.wikipedia_title)
    session = None
    found = {}
    for title in dict.fromkeys(titles):
        cached = None if cache is None or title in refresh else cache.get(title, window)
        if cached is not None and cached.status == "ok":
            found[title] = cached
            continue
        if cache_only:
            continue
        if session is None:
            contact = require_contact(os.environ.get("HUDDLE_WIKIMEDIA_CONTACT"))
            session = WikimediaSession(contact, cfg.requests_per_second, cfg.max_retries)
        found[title] = fetch_pageviews(session, cfg, title, window, cache, refresh=title in refresh)
    return window, found


def _too_many_failures(identities: list[Identity], cfg: RankingConfig) -> bool:
    if not identities:
        return False
    failed = sum(1 for item in identities if item.status == "fetch_failed" or item.method == "not_cached")
    return failed / len(identities) > cfg.max_failure_fraction


def _write_reports(rows, counts, cfg: RankingConfig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_bank(rows, counts, cfg))
    write_csv(rows, path.with_suffix(".csv"))
    log.info("Wrote %s and %s", path, path.with_suffix(".csv"))


def _config_payload(cfg: RankingConfig) -> dict:
    return {"version": cfg.version, "path": str(cfg.source_path), "weights": {
        "popularity": cfg.popularity_weight, "association": cfg.association_weight,
    }}


def command_score(args: argparse.Namespace) -> None:
    cfg = load_config()
    anchors = _anchors(cfg, args.anchors == "config")
    conn, described = store.open_connection()
    log.info("Database %s", described)
    try:
        rows = _with_careers(conn, store.load_answers(conn, _questions(args)))
        if not rows:
            raise SystemExit("No enabled answers matched that selection.")
        refresh = set(args.refresh or [])
        players = _players(conn, rows)
        identities = _resolve(players, cfg, args.cache_only, refresh)
        if _too_many_failures(identities, cfg) and not args.allow_partial and not args.dry_run:
            raise SystemExit(
                "Too many players have no usable Wikipedia identity "
                f"({sum(1 for item in identities if item.status != 'verified')} of {len(identities)}). "
                "Rankings were not written. Re-run after fetching, or pass --allow-partial to store provisional scores."
            )
        refresh_titles = {item.wikipedia_title for item in identities if item.player_id in refresh and item.wikipedia_title}
        window, series = _pageviews(identities, cfg, args.cache_only, refresh_titles)
        popularity = {
            item.player_id: popularity_for(item, series.get(item.wikipedia_title or ""), cfg, anchors)
            for item in identities
        }
        # Pageview fetches can take hours. The pooler drops that idle session,
        # so open a new one before the writes.
        conn.close()
        conn, described = store.open_connection()
        log.info("Database %s", described)
        overrides = store.load_overrides(conn)
        ranked = rank_answers(rows, popularity, cfg, overrides, anchors)
        counts = Counter(item.quality for item in popularity.values())
        if args.dry_run:
            questions = list(dict.fromkeys(row.question_id for row in ranked))
            if len(questions) == 1:
                print(format_question([row for row in ranked if row.question_id == questions[0]], cfg), end="")
            else:
                print(format_bank(ranked, counts, cfg), end="")
            log.info("Dry run: %d pairs, nothing written to the database", len(ranked))
            return
        store.save_run(conn, cfg, anchors, _config_payload(cfg))
        store.save_identities(conn, identities)
        for title, item in series.items():
            if item.status == "ok":
                store.save_pageviews(conn, title, item.months)
        store.save_popularity(conn, list(popularity.values()), cfg, anchors, {
            title: (window.start, window.end) for title in series
        })
        store.save_rankings(conn, ranked, cfg.version)
        report = Path(args.report) if args.report else REPORT_DIR / "ranking_report.md"
        _write_reports(ranked, counts, cfg, report)
        log.info(
            "Scored %d pairs on %d questions with %s anchors (%.0f–%.0f monthly views)",
            len(ranked), len({row.question_id for row in ranked}), anchors.source,
            anchors.low_monthly_views, anchors.high_monthly_views,
        )
    finally:
        conn.close()


def command_report(args: argparse.Namespace) -> None:
    cfg = load_config()
    conn, described = store.open_connection()
    log.info("Database %s", described)
    try:
        question = None if args.bank else args.question
        rows = store.load_rankings(conn, cfg.version, question)
        if not rows:
            raise SystemExit(f"No {cfg.version} rankings stored. Score the question first.")
        counts = store.load_quality_counts(conn, cfg.version)
        if question:
            print(format_question(rows, cfg), end="")
        path = Path(args.report) if args.report else REPORT_DIR / ("ranking_report.md" if args.bank else f"ranking_{question}.md")
        _write_reports(rows, counts, cfg, path)
        if args.bank:
            print(format_bank(rows, counts, cfg), end="")
    finally:
        conn.close()


def command_calibrate(_args: argparse.Namespace) -> None:
    cfg = load_config()
    conn, described = store.open_connection()
    log.info("Database %s", described)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                select p.median_monthly_views
                from player_popularity p
                where p.scoring_version = %s and p.quality = 'verified' and p.median_monthly_views is not null
                """,
                (cfg.version,),
            )
            medians = [float(row[0]) for row in cur.fetchall()]
    except Exception as exc:
        if exc.__class__.__name__ == "UndefinedTable":
            medians = []
        else:
            raise
    finally:
        conn.close()
    anchors = calibrate_anchors(medians, cfg)
    if anchors is None:
        raise SystemExit(
            f"Need at least {cfg.anchors.min_population} verified players with pageviews before calibrating. "
            f"Found {len(medians)}. The config anchors stay in use until then."
        )
    path = anchor_file(DATA_ROOT, cfg.version)
    write_anchors(path, anchors, len(medians))
    log.info(
        "Calibrated anchors from %d players: low %.1f, high %.1f. Wrote %s",
        len(medians), anchors.low_monthly_views, anchors.high_monthly_views, path,
    )


def command_override(args: argparse.Namespace) -> None:
    cfg = load_config()
    conn, _described = store.open_connection()
    try:
        store.set_touchdown(conn, args.question, args.player, args.note or "", cfg.version)
    finally:
        conn.close()
    log.info("Touchdown override stored for %s / %s. Formula scores were left in place.", args.question, args.player)


def command_migrate(_args: argparse.Namespace) -> None:
    conn, described = store.open_connection()
    log.info("Database %s", described)
    try:
        store.apply_migration(conn)
    finally:
        conn.close()
    log.info("Applied %s", store.MIGRATION.relative_to(REPO_ROOT))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="Check ranking.toml and exit")
    sub.add_parser("migrate", help="Apply database/migrations/004_ranking.sql")

    score = sub.add_parser("score", help="Resolve identities, fetch missing pageviews, and score answers")
    score.add_argument("--question")
    score.add_argument("--questions", nargs="+")
    score.add_argument("--all-enabled", action="store_true")
    score.add_argument("--dry-run", action="store_true")
    score.add_argument("--cache-only", action="store_true")
    score.add_argument("--allow-partial", action="store_true", help="Write provisional scores even when many Wikipedia identities are missing")
    score.add_argument("--anchors", choices=("stored", "config"), default="stored")
    score.add_argument("--refresh", nargs="*", help="Player ids whose identity and pageview cache should be fetched again")
    score.add_argument("--report", type=Path)

    report = sub.add_parser("report", help="Print stored rankings")
    report.add_argument("--question")
    report.add_argument("--bank", action="store_true")
    report.add_argument("--report", type=Path)
    sub.add_parser("calibrate", help="Replace normalization anchors from verified pageviews already stored")

    override = sub.add_parser("override", help="Mark one eligible answer as a manual Touchdown")
    override.add_argument("--question", required=True)
    override.add_argument("--player", required=True)
    override.add_argument("--note", default="")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    setup_logging(args.verbose)
    if args.command == "validate":
        cfg = load_config()
        log.info("ranking.toml %s is valid (%s)", cfg.source_path, cfg.version)
        return
    if args.command == "migrate":
        command_migrate(args)
        return
    if args.command == "score":
        command_score(args)
        return
    if args.command == "report":
        if not args.bank and not args.question:
            raise SystemExit("Pass --question or --bank.")
        command_report(args)
        return
    if args.command == "calibrate":
        command_calibrate(args)
        return
    if args.command == "override":
        command_override(args)
        return
    parser.error(args.command)


if __name__ == "__main__":
    main()

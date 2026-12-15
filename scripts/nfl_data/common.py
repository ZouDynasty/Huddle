"""Shared paths, season arguments and logging for the NFL ETL scripts."""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"

FIRST_SEASON = 2000
# Last *completed* NFL season. Bump this when a new season finishes.
LAST_COMPLETED_SEASON = 2025

SOURCE = "nflreadpy"


def setup_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )


def add_season_args(parser: argparse.ArgumentParser, default: str = "2024") -> None:
    """Adds --seasons and --start/--end. Every ETL script shares these flags."""
    g = parser.add_argument_group("season selection")
    g.add_argument(
        "--seasons",
        nargs="+",
        type=int,
        help="Explicit seasons, e.g. --seasons 2023 2024",
    )
    g.add_argument("--start", type=int, help="First season of a range (inclusive)")
    g.add_argument("--end", type=int, help="Last season of a range (inclusive)")
    g.add_argument(
        "--all",
        action="store_true",
        help=f"All completed seasons {FIRST_SEASON}-{LAST_COMPLETED_SEASON}",
    )
    parser.set_defaults(_default_seasons=default)


def resolve_seasons(args: argparse.Namespace) -> list[int]:
    if args.all:
        seasons = list(range(FIRST_SEASON, LAST_COMPLETED_SEASON + 1))
    elif args.seasons:
        seasons = sorted(set(args.seasons))
    elif args.start is not None or args.end is not None:
        start = args.start if args.start is not None else FIRST_SEASON
        end = args.end if args.end is not None else LAST_COMPLETED_SEASON
        if start > end:
            raise SystemExit(f"--start {start} is after --end {end}")
        seasons = list(range(start, end + 1))
    else:
        seasons = [int(args._default_seasons)]
    bad = [s for s in seasons if s < FIRST_SEASON or s > LAST_COMPLETED_SEASON]
    if bad:
        raise SystemExit(
            f"Seasons {bad} outside supported range {FIRST_SEASON}-{LAST_COMPLETED_SEASON}"
        )
    return seasons

"""Extract step: download nflreadpy datasets and cache them as Parquet.

Layout (one file per season so batches/backfills never re-download):

    data/raw/players.parquet                       (global, all players)
    data/raw/teams.parquet                         (global)
    data/raw/player_stats_week/<season>.parquet    (game-level, reg+post)
    data/raw/player_stats_reg/<season>.parquet     (regular-season totals)
    data/raw/rosters/<season>.parquet
    data/raw/schedules/<season>.parquet

Examples:
    python scripts/nfl_data/download.py                      # 2024 proof of concept
    python scripts/nfl_data/download.py --start 2000 --end 2025
    python scripts/nfl_data/download.py --seasons 2023 --force
"""
from __future__ import annotations

import argparse
import logging
import time
from collections.abc import Callable
from pathlib import Path

import nflreadpy as nfl
import polars as pl
from common import RAW_DIR, add_season_args, resolve_seasons, setup_logging

log = logging.getLogger("download")

# dataset name -> function(season) -> DataFrame. Signatures verified against
# nflreadpy 0.1.5.
SEASON_DATASETS: dict[str, Callable[[int], pl.DataFrame]] = {
    "player_stats_week": lambda s: nfl.load_player_stats(seasons=[s], summary_level="week"),
    "player_stats_reg": lambda s: nfl.load_player_stats(seasons=[s], summary_level="reg"),
    "rosters": lambda s: nfl.load_rosters(seasons=[s]),
    "schedules": lambda s: nfl.load_schedules(seasons=[s]),
}
GLOBAL_DATASETS: dict[str, Callable[[], pl.DataFrame]] = {
    "players": nfl.load_players,
    "teams": nfl.load_teams,
}


def season_path(dataset: str, season: int, raw_dir: Path = RAW_DIR) -> Path:
    return raw_dir / dataset / f"{season}.parquet"


def global_path(dataset: str, raw_dir: Path = RAW_DIR) -> Path:
    return raw_dir / f"{dataset}.parquet"


def _save(df: pl.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    df.write_parquet(tmp, compression="zstd")
    tmp.replace(path)  # atomic: a crash never leaves a half-written cache file


def download(seasons: list[int], force: bool = False, raw_dir: Path = RAW_DIR) -> None:
    for name, fn in GLOBAL_DATASETS.items():
        path = global_path(name, raw_dir)
        if path.exists() and not force:
            log.info("cached   %-18s %s", name, path.relative_to(raw_dir.parent.parent))
            continue
        t = time.time()
        df = fn()
        _save(df, path)
        log.info("download %-18s %7d rows  %.1fs", name, df.height, time.time() - t)

    for season in seasons:
        for name, fn in SEASON_DATASETS.items():
            path = season_path(name, season, raw_dir)
            if path.exists() and not force:
                log.info("cached   %-18s %d", name, season)
                continue
            t = time.time()
            df = fn(season)
            if df.height == 0:
                raise RuntimeError(f"{name} {season}: source returned 0 rows")
            _save(df, path)
            log.info("download %-18s %d %7d rows  %.1fs", name, season, df.height, time.time() - t)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    add_season_args(ap)
    ap.add_argument("--force", action="store_true", help="Re-download even if cached")
    ap.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    setup_logging(args.verbose)
    seasons = resolve_seasons(args)
    log.info("Seasons: %s", seasons if len(seasons) < 6 else f"{seasons[0]}-{seasons[-1]} ({len(seasons)})")
    download(seasons, force=args.force, raw_dir=args.raw_dir)
    log.info("Done.")


if __name__ == "__main__":
    main()

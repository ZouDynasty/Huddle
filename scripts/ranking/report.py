"""Readable ranking reports. Rows come from the caller; this module does not invent players."""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from config import RankingConfig
from score import RankingRow


def _name(value: str, width: int = 22) -> str:
    text = value if len(value) <= width else value[: width - 1] + "…"
    return text.ljust(width)


def format_question(rows: list[RankingRow], cfg: RankingConfig) -> str:
    if not rows:
        return "No ranked answers.\n"
    prompt = rows[0].prompt or rows[0].question_id
    ordered = sorted(rows, key=lambda row: (-row.obviousness, row.player_name, row.player_id))
    lines = [
        "QUESTION:",
        prompt,
        "",
        f"Eligible answers: {len(rows)}",
        f"Scoring version: {cfg.version}",
        "",
        f"{'Player':<22} {'Wiki views':>12} {'Popularity':>12} {'Association':>13} {'Rarity':>8} {'Yards':>6}  Tier",
        "-" * 90,
    ]
    def add(group: list[RankingRow]) -> None:
        for row in group:
            views = "n/a" if row.median_views is None else f"{row.median_views:,.0f}"
            flag = " *" if row.provisional else ""
            lines.append(
                f"{_name(row.player_name)} {views:>12} {row.popularity:12.3f} {row.association:13.3f} "
                f"{row.rarity:8.1f} {row.yards:6d}  {row.tier}{flag}"
            )
    top = ordered[: cfg.top_n]
    lines.append(f"Most obvious {len(top)}")
    add(top)
    top_ids = {row.player_id for row in top}
    bottom = [row for row in reversed(ordered) if row.player_id not in top_ids][: cfg.bottom_n]
    if bottom:
        lines.append("")
        lines.append(f"Most obscure {len(bottom)}")
        add(bottom)
    lines.append("")
    lines.append("Evidence")
    for row in ordered:
        quality = row.quality + (" provisional" if row.provisional else "")
        lines.append(f"  {row.player_name}: {row.evidence} [{quality}]")
    lines.append("")
    lines.append("* provisional: Wikipedia identity or association evidence was incomplete. Missing pageviews are not treated as zero.")
    return "\n".join(lines) + "\n"


def outliers(rows: list[RankingRow], cfg: RankingConfig) -> list[str]:
    found = []
    for row in rows:
        if row.tier == "hail_mary" and row.popularity >= cfg.outlier_high_popularity:
            found.append(f"{row.question_id} {row.player_name}: Hail Mary with popularity {row.popularity:.2f}")
        if row.popularity >= cfg.outlier_high_popularity and row.association <= cfg.outlier_low_association:
            found.append(f"{row.question_id} {row.player_name}: high popularity {row.popularity:.2f} and low association {row.association:.2f}")
    return found


def format_bank(rows: list[RankingRow], identity_counts: Counter, cfg: RankingConfig) -> str:
    by_question: dict[str, list[RankingRow]] = {}
    for row in rows:
        by_question.setdefault(row.question_id, []).append(row)
    formula = Counter(row.formula_tier for row in rows)
    by_type: dict[str, Counter] = {}
    for row in rows:
        by_type.setdefault(row.question_type, Counter())[row.tier] += 1
    provisional = sum(1 for row in rows if row.provisional)
    lines = [
        "# Rarity report",
        "",
        f"Scoring version: `{cfg.version}`",
        "",
        f"Questions scored: **{len(by_question)}**",
        f"Player-question pairs: **{len(rows)}**",
        f"Provisional pairs: **{provisional}**",
        "",
        "## Wikipedia identities",
        "",
    ]
    for status in ("verified", "limited_history", "no_article", "ambiguous", "fetch_failed", "not_cached"):
        if identity_counts.get(status):
            lines.append(f"- {status}: {identity_counts[status]}")
    if not identity_counts:
        lines.append("- none recorded")
    lines.extend(["", "## Automatic tier distribution", ""])
    for tier in ("hail_mary", "deep_shot", "slant", "checkdown", "touchdown"):
        lines.append(f"- {tier}: {sum(1 for row in rows if row.tier == tier)}")
    lines.extend(["", "Touchdown is manual. It is not the lowest formula score.", "", "## By question type", ""])
    lines.append("| type | pairs | hail mary | deep shot | slant | checkdown | touchdown |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for qtype in sorted(by_type):
        counts = by_type[qtype]
        total = sum(counts.values())
        lines.append(
            f"| {qtype} | {total} | {counts['hail_mary']} | {counts['deep_shot']} | "
            f"{counts['slant']} | {counts['checkdown']} | {counts['touchdown']} |"
        )
    flagged = outliers(rows, cfg)
    lines.extend(["", "## Review", ""])
    if flagged:
        for item in flagged:
            lines.append(f"- {item}")
    else:
        lines.append("- No configured outliers.")
    lines.append("")
    lines.append(f"Formula tiers, before manual Touchdowns: {dict(formula)}")
    return "\n".join(lines) + "\n"


def write_csv(rows: list[RankingRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "question_id", "question_type", "player_id", "player_name", "median_views",
        "popularity", "association", "obviousness", "rarity", "tier", "yards",
        "formula_tier", "formula_yards", "quality", "provisional", "evidence", "override_kind",
    ]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: getattr(row, field) for field in fields})

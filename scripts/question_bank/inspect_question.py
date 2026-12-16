#!/usr/bin/env python3
"""Show a generated question and its valid answers with qualifying stats.

  python scripts/question_bank/inspect_question.py season__wr_rec_yds_1500
  python scripts/question_bank/inspect_question.py team_season__wr_rec_yds_1000__PIT --limit 20
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_NFL = Path(__file__).resolve().parents[1] / "nfl_data"
sys.path.insert(0, str(_NFL))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db import connect, get_database_url  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("question_id")
    p.add_argument("--limit", type=int, default=50, help="Max answers to print")
    args = p.parse_args()

    with connect(get_database_url()) as conn, conn.cursor() as cur:
        cur.execute(
            """
            select question_id, question_type, prompt, statistic, threshold,
                   position_mode, team_abbr, coverage_label, answer_count, status,
                   recent_limit, recent_available, generated_at
            from questions where question_id = %s
            """,
            (args.question_id,),
        )
        q = cur.fetchone()
        if not q:
            raise SystemExit(f"No question {args.question_id!r}. Generate the bank first.")
        (
            qid, qtype, prompt, statistic, threshold, position_mode, team_abbr,
            coverage_label, answer_count, status, recent_limit, recent_available, generated_at,
        ) = q

        print(f"question_id:  {qid}")
        print(f"type:         {qtype}")
        print(f"status:       {status}")
        print(f"answers:      {answer_count}")
        print(f"coverage:     {coverage_label}")
        print(f"statistic:    {statistic} >= {threshold}  (position_mode={position_mode})")
        if team_abbr:
            print(f"team:         {team_abbr}")
        if recent_limit is not None:
            print(f"recent:       limit={recent_limit} available={recent_available}")
        print(f"generated_at: {generated_at}")
        print()
        print(prompt)
        print()

        cur.execute(
            """
            select a.player_id, p.display_name, a.qualifying_count, a.best_value,
                   a.qualifying_seasons, a.qualifying_game_ids, a.qualifying_game_dates,
                   a.teams, a.most_recent_season, a.most_recent_game_id, a.most_recent_game_date
            from question_answers a
            join players p using (player_id)
            where a.question_id = %s
            order by a.best_value desc nulls last, p.display_name
            limit %s
            """,
            (args.question_id, args.limit),
        )
        rows = cur.fetchall()
        if not rows:
            print("(no answers)")
            return

        print(f"{'player_id':<14} {'name':<24} {'n':>3} {'best':>8} seasons/games")
        print("-" * 90)
        for (
            player_id, name, n, best, seasons, game_ids, game_dates, teams,
            most_recent_season, most_recent_game_id, most_recent_game_date,
        ) in rows:
            detail = ""
            if seasons:
                detail = f"seasons={list(seasons)}"
            if game_ids:
                # Show a short sample of games with dates.
                sample = list(zip(game_ids[:3], (game_dates or [])[:3]))
                detail = f"games={sample}{'…' if len(game_ids) > 3 else ''}"
            team_s = f" teams={list(teams)}" if teams else ""
            print(f"{player_id:<14} {name:<24} {n:>3} {best!s:>8} {detail}{team_s}")

        if answer_count > args.limit:
            print(f"… {answer_count - args.limit} more")


if __name__ == "__main__":
    main()

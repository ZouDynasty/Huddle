#!/usr/bin/env python3
"""Write the scored question bank that solo mode plays.

A drive should be guessable. Questions with fewer than 8 answers are trivia
with almost no pool, and the two giant franchise-count lists accept thousands
of names. Both stay in the database; they are left out of the solo file.

  python scripts/ranking/export_solo.py
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

_NFL = Path(__file__).resolve().parents[1] / "nfl_data"
sys.path.insert(0, str(_NFL))

from common import REPO_ROOT  # noqa: E402
from db import connect  # noqa: E402

OUT = REPO_ROOT / "frontend" / "src" / "soloLiveBank.json"
SCORING_VERSION = "v1"
MIN_ANSWERS = 8
MAX_ANSWERS = 500
YARDS = {10, 30, 60, 85, 100}

# Same nicknames as backend/internal/names/aliases.go. A suffix stays part of
# the name, so RG3 attaches to Robert Griffin III and not Robert Griffin.
ALIASES = (
    ("RG3", "Robert Griffin III"),
    ("RGIII", "Robert Griffin III"),
    ("TB12", "Tom Brady"),
    ("OBJ", "Odell Beckham Jr."),
    ("CMC", "Christian McCaffrey"),
    ("Megatron", "Calvin Johnson"),
)


def name_key(value: str) -> str:
    text = unicodedata.normalize("NFD", value)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = re.sub(r"[^a-z0-9 ]", "", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def main() -> None:
    by_target: dict[str, list[str]] = {}
    for alias, target in ALIASES:
        by_target.setdefault(name_key(target), []).append(alias)

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                select q.question_id, q.prompt, p.display_name, r.yards
                from questions q
                join question_rankings r
                  on r.question_id = q.question_id and r.scoring_version = %s
                join players p on p.player_id = r.player_id
                where q.status = 'enabled'
                  and q.solo_eligible
                  and q.answer_count between %s and %s
                order by q.question_id, p.display_name, r.yards
                """,
                (SCORING_VERSION, MIN_ANSWERS, MAX_ANSWERS),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    questions: list[dict] = []
    current: dict | None = None
    answers = 0
    for question_id, prompt, display_name, yards in rows:
        if not display_name or int(yards) not in YARDS:
            raise SystemExit(f"Unusable answer {question_id} {display_name!r} yards={yards}")
        if current is None or current["id"] != question_id:
            current = {"id": question_id, "prompt": prompt, "answers": []}
            questions.append(current)
        answer = {"name": display_name, "yards": int(yards)}
        aliases = by_target.get(name_key(display_name))
        if aliases:
            answer["aliases"] = aliases
        current["answers"].append(answer)
        answers += 1

    if len(questions) < 7:
        raise SystemExit(f"Only {len(questions)} solo questions exported.")
    OUT.write_text(json.dumps(questions, ensure_ascii=False, separators=(",", ":")))
    print(f"Wrote {len(questions)} questions, {answers} answers, to {OUT}")


if __name__ == "__main__":
    main()

# NFL trivia question bank

Precomputes valid answer sets for Huddle trivia from the imported NFL stats
(seasons **2000–2025**, regular season only). Answers are stored as canonical
`player_id` values — never exposed to the frontend from this layer.

```
questions.toml  →  templates.py
        │
        ▼
SQL against player_*_stats  ──►  questions + question_answers  (Supabase)
        │
        ▼
report / inspect_question.py
```

## Quick start

```bash
source .venv/bin/activate

# 1. Create tables (idempotent)
python scripts/question_bank/generate.py --migrate

# 2. Small verification batch (season / PIT team / career / game / recent)
python scripts/question_bank/generate.py --migrate --smoke

# 3. Inspect one question + qualifying stats
python scripts/question_bank/inspect_question.py season__wr_rec_yds_1500

# 4. Full regenerate (after importing new seasons, bump LAST_COMPLETED_SEASON first)
python scripts/question_bank/generate.py --migrate \
  --report data/processed/question_bank_report.md
```

Thresholds, ranks, seasons, team pairs, and solo/multiplayer cutoffs live in [`questions.toml`](questions.toml). Change a value there and regenerate; prompt text picks up `{threshold}` from that file.

## Question types

Original five: `season`, `team_season`, `career`, `game`, `recent_game`.

Added:

| type | what it checks |
|---|---|
| `combined_season` / `combined_game` | Every condition on the **same** season or game row |
| `season_rank` / `career_rank` | `RANK()` cutoff (top 10 or top 20). Ties share a rank and all are included |
| `specific_season` | One curated year, not every season and not decades |
| `repeated` / `consecutive` | Distinct qualifying seasons, or a streak of consecutive years |
| `team_count` / `team_pair` | Distinct franchises with a **regular-season** stat row, 2000–2025 only |
| `playoff_game` / `playoff_season` / `playoff_career` / `super_bowl` | Postseason only. Super Bowl uses `game_type = 'SB'` |

Career and playoff-career prompts say the window is **2000–2025**, not all-time.

`questions.solo_eligible` uses `min_answers_solo`. `questions.multiplayer_eligible` uses `min_answers` (Puffer Party). A question can be on for Solo and off for multiplayer.

## Regenerate

```bash
python scripts/question_bank/generate.py --migrate \
  --report data/processed/question_bank_report.md

# new categories only
python scripts/question_bank/generate.py --types combined_season season_rank playoff_game \
  --report data/processed/question_bank_expanded_report.md
```


## Commands

| command | purpose |
|---|---|
| `generate.py --migrate` | Apply `database/migrations/002_question_bank.sql` |
| `generate.py` | Full bank + write `data/processed/question_bank_report.md` |
| `generate.py --smoke` | Five-template batch (PIT only for team questions) |
| `generate.py --templates …` / `--types …` / `--teams …` | Partial runs |
| `generate.py --dry-run` | Counts only (no writes) |
| `inspect_question.py <question_id>` | Prompt + player names + qualifying seasons/games |

## Tests

```bash
# unit (no DB)
pytest scripts/question_bank/tests/test_templates_unit.py

# integration (writes question_bank tables)
DATABASE_URL=… pytest scripts/question_bank/tests/test_db_integration.py
```

## Rarity

Eligible answers are scored offline by `scripts/ranking/`. Thresholds in this file are not changed by that pipeline. See `scripts/ranking/README.md`.

## Schema

See `database/migrations/002_question_bank.sql`:

- `question_templates` — curated definitions
- `questions` — generated prompts, coverage, status, answer_count
- `question_answers` — `player_id` + rarity-ready metadata (seasons, games, best value, teams, most recent)

RLS enabled; `anon` / `authenticated` revoked (same posture as the stats tables).

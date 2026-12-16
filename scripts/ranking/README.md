# Rarity scoring

Offline scores for every eligible `(question_id, player_id)` pair. The game does not call Wikimedia, and this pipeline does not change who is eligible for a question.

`questions.toml` still decides the trivia. `ranking.toml`, next to it, decides the weights, Wikipedia window, association saturations, and yardage tiers.

```text
obviousness = popularity_weight * popularity + association_weight * association
rarity      = 100 * (1 - obviousness)
```

Popularity is one global 0–1 score per player, from the median of the last 60 complete months of English Wikipedia pageviews, transformed with `log1p` and fixed anchors. Association is question-specific and uses the qualifying counts, best values, ranks, streaks, and team stints already stored on `question_answers`. It is not a percentile inside the question, so a pool of famous players does not get forced into a Hail Mary.

| Obviousness | Tier | Yards |
|---|---|---|
| [0, 0.25) | Hail Mary | 85 |
| [0.25, 0.45) | Deep Shot | 60 |
| [0.45, 0.70) | Slant | 30 |
| [0.70, 1] | Checkdown | 10 |

Touchdown (100) is only a manual override. Incomplete (0) is not stored; it is what an ineligible answer scores at game time.

Missing Wikipedia data uses the configured fallback around 0.5. It is not treated as zero views, and those rows are marked provisional.

## Identity

Players are matched in this order:

1. A row in `scripts/ranking/identity_overrides.toml`, if you add one after review.
2. The stored Pro-Football-Reference id (`player_external_ids.source = 'pfr'`) via Wikidata property `P3561`. nflverse ids such as `MahoPa00` are sent as `M/MahoPa00`.
3. A Wikidata search that matches the display name, the occupation American football player, and the exact day of birth.

A shared article, a disambiguation page, or two plausible people becomes `ambiguous` and is not given someone else's pageviews. `no_article` and `ambiguous` are cached and not retried. `fetch_failed` is retried on the next run.

## Commands

```bash
source .venv/bin/activate

python scripts/ranking/rank.py validate
python scripts/ranking/rank.py migrate

# Needs HUDDLE_WIKIMEDIA_CONTACT in .env (an email or URL you control).
python scripts/ranking/rank.py score --question season__wr_rec_yds_1500
python scripts/ranking/rank.py score \
  --questions season__wr_rec_yds_1500 career__qb_pass_yds_40000 game__qb_pass_tds_5 \
              team_season__wr_rec_yds_1000__PIT recent_game__wr_rec_yds_200

python scripts/ranking/rank.py score --all-enabled
python scripts/ranking/rank.py score --question season__wr_rec_yds_1500 --cache-only --dry-run
python scripts/ranking/rank.py report --question season__wr_rec_yds_1500
python scripts/ranking/rank.py report --bank
python scripts/ranking/rank.py calibrate
python scripts/ranking/rank.py override --question QUESTION_ID --player PLAYER_ID --note "why"
```

`--dry-run` prints scores and does not write Postgres. It still fills `data/ranking/cache/` when it is allowed to fetch, so the next run can resume. `--cache-only` never contacts Wikimedia.

The first runs use the anchor pair in `ranking.toml` (`source = config`). After enough verified players are stored, `calibrate` writes `data/ranking/anchors_v1.json` from the configured percentiles. Later scores reuse that file, so a weight change does not require another Wikipedia download. Bump `ranking.version` when the previous scores should stay beside the new ones.

A run with too many unresolved identities does not write rankings unless you pass `--allow-partial`.

## What is stored

Migration `database/migrations/004_ranking.sql`:

- `player_wikipedia` — article, Wikidata id, match status.
- `wikipedia_pageview_months` — cached monthly views.
- `player_popularity` — raw median, log value, normalized score, quality, anchors used.
- `question_rankings` — formula score and tier, plus the effective tier after a Touchdown override. Keyed by question, player, and scoring version.
- `ranking_overrides` — manual Touchdown only, and only for an existing eligible pair.
- `ranking_adjustments` — empty. Reserved for a later LLM review. v1 does not write it, and an LLM must not change eligibility.

`anon` and `authenticated` have no access. The React app does not read these tables.

## Tests

```bash
pytest scripts/ranking/tests/test_ranking.py
```

## Calibration notes

Association saturations and the `[benchmarks]` tables are initial heuristics. The bank report lists Hail Marys with high popularity, and high-popularity answers with low association, so those guesses can be tightened in `ranking.toml` and recomputed without refetching pageviews.

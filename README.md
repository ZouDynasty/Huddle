# Huddle

Huddle is an NFL arcade game. A prompt asks for a player who met a statistical bar, and the player types a name. A correct answer is a completed pass. The more obscure the name, the farther it travels.

A solo drive is seven questions and a 25-second clock. An unrecognized name stays on the question so the player can try again. When the clock hits zero, the text in the box is graded, and a name that does not match is an incomplete. Multiplayer is a local two-to-four-player lobby, called Puffer Party, played against bots on this machine.

## Run the app

```bash
pnpm install
pnpm dev
```

The app is at [http://localhost:3000](http://localhost:3000).

| Route | What it plays |
|---|---|
| `/` | Home |
| `/solo` | A seven-question drive from the scored bank |
| `/multiplayer` | Puffer Party, still on the hand-written demo bank |

Solo reads `frontend/src/soloLiveBank.json`. That file is a snapshot of scored questions that have between 8 and 500 eligible answers. Refresh it after a new scoring run:

```bash
source .venv/bin/activate
python scripts/ranking/export_solo.py
```

## Yardage

Each eligible player on a question has a stored score. Obviousness is 60% Wikipedia popularity and 40% how strongly the stats tie that player to the question. Rarity is the complement of obviousness.

| Obviousness | Call | Yards |
|---|---|---:|
| [0, 0.25) | Hail Mary | 85 |
| [0.25, 0.45) | Deep Shot | 60 |
| [0.45, 0.70) | Slant | 30 |
| [0.70, 1] | Checkdown | 10 |
| manual only | Touchdown | 100 |
| not an answer | Incomplete | 0 |

Touchdown is never assigned by the formula. Weights, tier bounds, and the Wikipedia window live in `scripts/question_bank/ranking.toml`. Question thresholds and prompt text live in `scripts/question_bank/questions.toml`.

## Layout

| Path | Role |
|---|---|
| `frontend/` | React app (Vite) |
| `backend/` | Go name resolver and answer check |
| `scripts/nfl_data/` | nflverse download, transform, and Postgres load |
| `scripts/question_bank/` | Question generation from the stats tables |
| `scripts/ranking/` | Offline rarity scoring |
| `database/migrations/` | Schema, applied by the Python commands |
| `data/` | Local caches and reports. Gitignored. |

## Setup

Python 3.12, Go 1.23, and pnpm are the toolchain. Copy `.env.example` to `.env` and set:

- `DATABASE_URL` — Supabase session-pooler string. Used by the Python jobs and the Go service. It does not belong in the frontend.
- `HUDDLE_WIKIMEDIA_CONTACT` — an email or URL you control. Sent only as the User-Agent while the ranking job fetches Wikipedia. Cache-only runs do not need it.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Data pipeline

The game does not call nflverse, Wikidata, or the pageviews API. Those run offline, in this order.

1. **Stats.** Seasons 2000–2025 from nflverse into Postgres. See [scripts/nfl_data/README.md](scripts/nfl_data/README.md).
2. **Questions.** Prompts and eligible `player_id`s from those stats. See [scripts/question_bank/README.md](scripts/question_bank/README.md).
3. **Rarity.** One Wikipedia identity and pageview series per player, then a score per eligible answer. See [scripts/ranking/README.md](scripts/ranking/README.md).
4. **Solo snapshot.** `python scripts/ranking/export_solo.py` writes the file the drive plays.

A ranking run can be stopped and started again. Finished pageview downloads stay in `data/ranking/cache/` and are skipped on the next run. Do not pass `--refresh` unless those players should be fetched again.

## Checking a name

Solo grades a typed name against that question's exported answers: exact name, unique surname, then a close spelling. A correction is shown with an arrow and accepted on the next submit. A trailing Jr., Sr., or Roman suffix is ignored.

The Go service resolves a name against the full player catalog, then checks whether that player is eligible for the question. The React app does not call it.

```bash
cd backend
go run ./cmd/huddle -question season__qb_pass_tds_40 -answer "Joe Burro"
go run ./cmd/huddle -serve    # POST /v1/answers/check on :8080
```

## Tests

```bash
source .venv/bin/activate
pytest scripts/nfl_data/tests/test_transform.py scripts/nfl_data/tests/test_schema_files.py
pytest scripts/question_bank/tests/test_templates_unit.py
pytest scripts/ranking/tests/test_ranking.py

cd frontend && npx tsc --noEmit -p tsconfig.frontend.json
cd backend && go test ./...
```

`test_db_integration.py` under `scripts/nfl_data` and `scripts/question_bank`, and `backend/internal/store/live_test.go`, open the database named in `.env`.

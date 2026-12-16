# NFL statistics database (nflreadpy -> Parquet -> PostgreSQL on Supabase)

This folder is the data foundation for the rarity-based NFL trivia game: a Python
ETL that loads **seasons 2000-2025** from [nflreadpy](https://nflreadpy.nflverse.com/api/load_functions/)
into a PostgreSQL database hosted on Supabase, plus checks that prove the data is right.

```
nflverse (GitHub releases)
        |  download.py            Extract
        v
data/raw/*.parquet               local cache, one file per dataset per season
        |  transform.py          Transform  (clean, fix, derive, report problems)
        v
clean DataFrames shaped like the SQL tables
        |  import_db.py          Load       (COPY + upsert, one transaction per season)
        v
Supabase PostgreSQL  <---- validate.py  (does the database agree with the source?)
        ^
        |  Go backend (later): reads with SQL, serves JSON to the React app
```

## Quick start

```bash
# one-time: Python environment (lives in .venv, gitignored)
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Extract: download 2024 only (proof of concept)
python scripts/nfl_data/download.py                  # cached: re-running downloads nothing

# 2. Transform without touching any database
python scripts/nfl_data/import_db.py --dry-run

# 3. Create the tables in Supabase  -> follow "Supabase setup" below, then:
python scripts/nfl_data/import_db.py --check         # tests the connection
python scripts/nfl_data/import_db.py                 # imports 2024
python scripts/nfl_data/validate.py                  # must end with "0 failed"

# 4. Everything: 2000-2025, five seasons per batch
python scripts/nfl_data/download.py --all
python scripts/nfl_data/import_db.py --all --batch-size 5
python scripts/nfl_data/validate.py --all --report data/processed/validation_report.md

# 5. (Optional) Rebuild the trivia question bank from the imported stats
python scripts/question_bank/generate.py --migrate \
  --report data/processed/question_bank_report.md
```

Season flags work on every script: `--seasons 2023 2024`, `--start 2010 --end 2015`, `--all`.
Re-running an import is always safe (see [Idempotent imports](#why-imports-can-be-re-run-safely)).
After importing new seasons, regenerate the question bank the same way (see [`scripts/question_bank/README.md`](../question_bank/README.md)).

## Concepts

### What is ETL?
**E**xtract (get data from a source), **T**ransform (clean it and reshape it to fit your
tables), **L**oad (write it to the database). Keeping the three steps separate means a
bug in one does not force you to redo the others: raw files are cached, so changing a
transformation never re-downloads anything, and a failed load never corrupts the cache.

### How nflreadpy works
nflreadpy is a Python client for the [nflverse](https://github.com/nflverse) project, which
publishes cleaned NFL data as files on GitHub. `nfl.load_player_stats(seasons=[2024], summary_level="week")`
downloads a file and returns a **Polars** DataFrame. Signatures and schemas were checked
against the installed version (0.1.5), not old examples:

| function | what we use | grain |
|---|---|---|
| `load_players()` | player identities + other sites' ids | 1 row / player (26,513) |
| `load_player_stats(seasons, summary_level="week")` | offense, defense and kicking **together** (no `stat_type` argument any more) | 1 row / player / game |
| `load_player_stats(seasons, summary_level="reg")` | the source's own season totals | 1 row / player / season (**summed over all teams**) |
| `load_rosters(seasons)` | team affiliation | 1 row / player / team / season |
| `load_schedules(seasons)` | games, dates, home/away | 1 row / game |
| `load_teams()` | franchises | 36 rows (32 + legacy aliases) |

### What are Parquet files?
A compressed, **column-oriented**, typed file format. Unlike CSV it remembers that a column
is an integer or a date, it is several times smaller (29 MB for all 26 seasons), and reading a
few columns does not require parsing the whole file. `download.py` writes
`data/raw/<dataset>/<season>.parquet` (zstd compression, written atomically so an
interrupted download never leaves a half-written file).

### Why player IDs matter
There are **891 display names shared by two or more different players** in the data
(two different "Kevin White"s share a birth date and a rookie year, one a WR and one a CB).
A name is a label, not an identity: join on a name and you merge two careers or split one.
Every table therefore uses `players.player_id`, the nflverse **GSIS id** (`00-0033873`),
which never changes. `player_external_ids` maps ids from other sites (PFR, ESPN, PFF, OTC,
Sleeper, ...) to that canonical id, so when you add a pre-2000 dataset later you map its ids
instead of matching on names.

## The database

```mermaid
erDiagram
    teams ||--o{ games : "home / away"
    players ||--o{ player_external_ids : "other sites' ids"
    players ||--o{ player_game_stats : ""
    games   ||--o{ player_game_stats : ""
    players ||--o{ player_season_stats : ""
    players ||--o{ player_team_season_stats : ""
    players ||--o{ player_team_seasons : ""
    teams   ||--o{ player_game_stats : "team / opponent"
    teams   ||--o{ player_team_season_stats : ""
    teams   ||--o{ player_team_seasons : ""
```

| table | one row per | key | purpose |
|---|---|---|---|
| `teams` | franchise (32) | `team_abbr` | normalised team codes |
| `players` | person | `player_id` | identity, position, college, draft |
| `player_external_ids` | (site, id) | `(source, external_id)` | other datasets' ids -> `player_id` |
| `games` | game | `game_id` | season, week, REG/POST, date, home/away, score |
| `player_game_stats` | player x game | `(player_id, game_id)` | every stat for one game |
| `player_season_stats` | player x season x type | `(player_id, season, season_type)` | source season totals, **all teams combined** |
| `player_team_season_stats` | player x season x type x **team** | `(player_id, season, season_type, team)` | totals for **one team** |
| `player_team_seasons` | player x season x team | `(player_id, season, team)` | who was on which team, regardless of stats |
| `data_coverage` | season x stat | `(season, category, item)` | which stats the source actually recorded |

The three stat tables share one list of ~58 statistic columns, defined once in
[`stat_columns.py`](stat_columns.py) (a test checks the SQL matches it). Names follow
nflreadpy except a few renames to avoid ambiguity: `attempts`->`pass_attempts`,
`completions`->`pass_completions`, `carries`->`rushing_attempts`,
`fumbles_total`->`fumbles`, `fg_made_60_`->`fg_made_60_plus`; and one **derived** column,
`def_tackles_combined = def_tackles_solo + def_tackle_assists`.

### The traded-player problem (why there are two season tables)
A receiver with 600 yards for Team A and 500 for Team B has 1,100 yards in
`player_season_stats` but must **not** count as a 1,000-yard receiver for either team.
`player_team_season_stats` is built by summing that player's *game* rows per team, so "for
Pittsburgh" questions use it. The real data has examples: Amari Cooper 2018 (1,005 total,
725 for his best team) and Davante Adams 2024 (1,063 total, 854 for his best team). The
validator checks that, for every player, the team splits add back up to the season total.

### Missing data: NULL means "not recorded", 0 means "recorded zero"
nflreadpy stores 0 even when a statistic was never tracked. Storing those zeros would make
"names a player with 100 targets in 2006" silently wrong, so for five stats that were not
tracked in certain seasons the ETL stores **NULL** and records it in `data_coverage`:

| stat | not recorded (stored NULL) |
|---|---|
| `receiving_yards_after_catch` | 2000-2005 |
| `receiving_air_yards` | 2000-2008 |
| `targets` | 2003-2008 |
| `def_tackles_for_loss` | 2003-2011 |
| `def_qb_hits` | 2003-2005 |

(Exact seasons come from the data - see the generated validation report. The rule is a
per-stat minimum share of rows with a non-zero value, because the source often leaves a
handful of stray values in an otherwise empty season: `targets` has 3-17 non-zero rows per
season in 2003-2008 versus ~4,000 when recorded.) A test scans every other stat across all
seasons and fails if one develops a similar cliff, so new gaps cannot slip in unnoticed.
Everything else (tackles, sacks, interceptions, passes defended, forced fumbles, kicking,
returns) has consistent coverage in every season 2000-2025. Questions that use an era stat
must restrict to seasons where it is recorded (`where def_tackles_for_loss is not null`).

Rare events (60+ yard field goals, defensive safeties) are legitimately zero in many
seasons; those stay 0 and `data_coverage` marks them `all_zero` so you can see it.

### Team codes
Stats already use current codes, but schedules/rosters use legacy ones (`STL`, `SD`, `OAK`,
`ARZ`, `BLT`, `CLV`, `HST`, `SL`). They are mapped to the 32 current franchises
(`STL->LA`, `SD->LAC`, `OAK->LV`, ...). Consequence: "played for four teams" counts
franchises. An unknown code stops the import instead of being loaded.

### What is deliberately not loaded
- ~22 rows per season with no usable `player_id`: "Team" rows (team-level defensive tallies),
  unnamed players, and placeholder ids `0` / `XX-0000001`. Counted per season in the report.
- Two 2000 games (`2000_03_SD_KC`, `2000_06_BUF_MIA`) exist in the schedule but have **no** stat rows in
  the source; they are recorded as `partial` in `data_coverage`.
- Roster rows without a GSIS id (1-4 per season).
- Postseason **season totals** from the source (only regular-season totals were requested). Postseason
  per-team totals are available from `player_team_season_stats` (`season_type = 'POST'`).

### Team history caveat
`load_rosters` gives each player's final team of that season, not every stop, so team history is
built from two sources: **games with a stat row** (`games_played > 0`, used for "played for") and
roster membership (`on_roster`). Players who never record a stat (some linemen) are only visible
through their roster team.

## Supabase setup (manual steps, ~10 minutes)

> You never paste credentials into chat or into code. The password lives only in a local
> `.env` file, which git ignores.

**Part A - create the tables**

1. Open <https://supabase.com/dashboard> and sign in.
2. Click your existing project on the projects list.
3. In the left sidebar choose **SQL Editor**, then open a new blank query tab.
4. In Cursor open **`database/migrations/001_initial_schema.sql`**, select all (`Cmd+A`), copy
   (`Cmd+C`), and paste into the SQL Editor.
5. Click **Run** (or `Cmd+Enter`). You should see "Success. No rows returned". The script has no
   `DROP` statements and is safe to run twice. If a confirmation dialog appears because the
   script contains `revoke`/`alter` statements, confirm it.
6. **Verify:** in the sidebar open **Table Editor**, schema `public`: you should see 9 tables
   (`teams`, `players`, `player_external_ids`, `games`, `player_game_stats`, `player_season_stats`,
   `player_team_season_stats`, `player_team_seasons`, `data_coverage`), all empty, each marked as
   having RLS enabled. For a stronger check, run this in the SQL Editor:

   ```sql
   -- expect 9 rows, all true
   select relname, relrowsecurity from pg_class
   where relnamespace = 'public'::regnamespace and relkind = 'r'
     and relname in ('teams','players','player_external_ids','games','player_game_stats',
                     'player_season_stats','player_team_season_stats','player_team_seasons','data_coverage');

   -- expect 0 rows: the public API roles hold no privileges on these tables
   select grantee, table_name, privilege_type from information_schema.role_table_grants
   where table_schema = 'public' and grantee in ('anon','authenticated')
     and table_name in ('teams','players','player_external_ids','games','player_game_stats',
                        'player_season_stats','player_team_season_stats','player_team_seasons','data_coverage');
   ```

**Part B - get a connection string**

7. At the top of your project page click **Connect**.
8. Pick **Session pooler** and copy the string. It looks like
   `postgresql://postgres.<project-ref>:[YOUR-PASSWORD]@aws-0-<region>.pooler.supabase.com:5432/postgres`.
   (Copy it from the dialog: the pooler host cannot be guessed from your region.)
9. Don't remember the database password? It is never shown after project creation. Use
   **Reset database password** in that dialog (or under Database Settings -> Database access). A reset
   breaks any existing connection using the old password.

**Part C - put it in `.env`**

10. From the repo root: `cp .env.example .env`, then open `.env` in the editor (typing the
    password in the editor keeps it out of your shell history) and replace the placeholder so the line reads
    `DATABASE_URL=postgresql://postgres.<ref>:<password>@<pooler-host>:5432/postgres`.
    If the password contains `@ : / ? # & %` or spaces, percent-encode it (`@` becomes `%40`). This
    prompts without echoing and prints the encoded form:
    `python -c "import urllib.parse,getpass; print(urllib.parse.quote(getpass.getpass(), safe=''))"`
11. `chmod 600 .env` and confirm git ignores it: `git check-ignore -v .env` must print a
    `.gitignore` rule. (`.env.example`, the placeholder template, is the only env file that is committed.)
12. **Test the connection:** `python scripts/nfl_data/import_db.py --check`. It prints host,
    user, TLS status and which tables exist - never the password. Success looks like
    `connected: PostgreSQL <version> | user=postgres.<ref> | tls=yes` followed by nine `ok` lines.

### Direct vs Session pooler vs Transaction pooler

| | Direct | Session pooler | Transaction pooler |
|---|---|---|---|
| Host:port | `db.<ref>.supabase.co:5432` | `aws-N-<region>.pooler.supabase.com:5432` | same host, port `6543` |
| Username | `postgres` | `postgres.<ref>` | `postgres.<ref>` |
| IP version | **IPv6** (IPv4 only with the paid add-on) | **IPv4** (and works everywhere) | IPv4 |
| Connection held | whole session | whole session (pooler in the middle) | only for one transaction |
| Prepared statements, temp tables, `SET` | yes | yes | **no** (state is lost between transactions) |
| Best for | long-running servers on IPv6 hosts, `pg_dump`, migrations | persistent apps / tools on IPv4 networks | serverless/edge functions with many short connections |

**Recommendation for you:** use the **Session pooler** for both the local Python ETL and the
local Go backend. Many home and campus networks are IPv4-only, which rules out the direct
connection unless you buy the IPv4 add-on; session mode behaves exactly like a normal Postgres
connection (COPY, temp staging tables, transactions all work). When you later deploy the Go
server, use **Direct** if the host has IPv6, otherwise stay on the session pooler. Only choose
the transaction pooler if the backend becomes serverless, and then disable prepared statements in the driver.

### Security model
- **The React app never sees the database.** Browser code is public; anything in `frontend/` can be
  read by any visitor. Never put `DATABASE_URL` in the frontend, and never prefix it `VITE_`
  (Vite copies `VITE_*` variables into the browser bundle).
- The Go backend and the ETL connect with the database password (server-side only) and reach the
  tables through the `postgres` role, which bypasses Row Level Security by design.
- Supabase's Data API (the auto-generated REST endpoint the browser could call with the public
  `anon` key) is closed to these tables twice over: **RLS is enabled with no policies** (denies
  everything), **and the `anon`/`authenticated` grants are revoked** (Supabase's docs note that
  existing projects grant these automatically and that policies alone do not remove the grants).
  `validate.py` re-checks both on every run.
- Optional extra hardening: since only the Go server talks to this database, in the dashboard open the
  **Data API** settings and turn off **Automatically expose new tables**, or disable the Data
  API entirely if nothing uses it. New tables you create later then start closed.
- If a password ever lands in git or a chat, reset it (step 9) - deleting the commit is not enough.

## Running the import

```bash
python scripts/nfl_data/import_db.py                          # 2024
python scripts/nfl_data/import_db.py --seasons 2023 2024
python scripts/nfl_data/import_db.py --all --batch-size 5     # 2000-2025, five seasons per batch
python scripts/nfl_data/import_db.py --dry-run --all          # transform + data-quality report, no database
```

What happens: **transform first** (any problem aborts before the database is touched); then per
batch, a transaction loads the dimension tables (`teams`, `players`, `player_external_ids`) in
parent-before-child order; then **one transaction per season** loads `games` and the four fact tables
plus `data_coverage`. A failure rolls back that season's transaction and leaves earlier committed
seasons intact. Finally `VACUUM (ANALYZE)` refreshes statistics.

All loading uses `COPY` (a bulk stream into a temporary staging table) rather than row-by-row
`INSERT`: all 26 seasons (~460k game rows) load in ~15 seconds.

### Why imports can be re-run safely
Each season is **synced**, not appended: its rows are staged, rows no longer in the source are
deleted, and rows that are new or different are upserted (`INSERT ... ON CONFLICT DO UPDATE ... WHERE
row IS DISTINCT FROM new row`). Primary keys make duplicates impossible; unchanged data causes zero
writes, so a re-import does not grow the database (verified: size and a content hash
were identical before and after re-importing all 26 seasons). Other seasons are never touched.

## Validate

```bash
python scripts/nfl_data/validate.py --all --report data/processed/validation_report.md
pytest scripts/nfl_data/tests          # unit tests; DB tests run only if TEST_DATABASE_URL is set
```

`validate.py` checks the **database**: row counts equal what the transform produces; no orphan
foreign keys; stat rows agree with their game (season, week, team vs opponent); game rows summed per
player equal the source's season totals for **every** stat (47,809 player-seasons in the full run);
`player_team_season_stats` equals an independent SQL `GROUP BY`; per-team splits of traded players
add back to season totals; unrecorded stats are NULL and recorded ones contain no NULLs; RLS is on and
public roles hold no grants; every query in `example_questions.sql` runs. It exits non-zero on any failure.

To prove idempotency yourself: `validate.py --save-fingerprint fp.json`, import again,
`validate.py --check-fingerprint fp.json`.

The integration tests (`test_db_integration.py`) also verify rollback: a season load with one bad
row (an unknown player) raises a foreign-key error and leaves the table identical to before. **Point
`TEST_DATABASE_URL` only at a scratch database**, never at your Supabase project:
`initdb`/`pg_ctl` with Homebrew's `postgresql@15` works, apply the migration, then run pytest.

Storage for all 2000-2025: **~209 MB** of Supabase's 500 MB free-plan database limit (the stats
table is the bulk: ~310 bytes/row including indexes). The 2024 proof of concept alone is ~35 MB, of which ~29 MB is the
one-time `players` + `player_external_ids` load.

## Example trivia queries

[`database/queries/example_questions.sql`](../../database/queries/example_questions.sql) contains
the nine requested questions. Run them in the Supabase SQL Editor or
`psql "$DATABASE_URL" -f database/queries/example_questions.sql`.

| # | question | scope | table |
|---|---|---|---|
| 1 | WR, 1,000+ rec yds | a season, any team | `player_season_stats` |
| 2 | WR, 1,500+ rec yds | a season, any team | `player_season_stats` + team lookup |
| 3 | WR, 150+ rec yds | one game | `player_game_stats` |
| 4 | QB, 400+ pass yds | one game | `player_game_stats` |
| 5 | RB, 1,500+ rush yds | a season, any team | `player_season_stats` |
| 6 | defender, 2+ INT | one game | `player_game_stats` |
| 7 | Steelers WR, 1,000+ yds **for PIT** | a team-season | `player_team_season_stats` |
| 8 | played for 4+ teams | career, 2000-2025 | `player_team_seasons` |
| 9 | five 1,000-yd receiving seasons | career, 2000-2025 | `player_season_stats` |

All return **one row per `player_id`** (grouped by id, never by name) with how many times they
qualified, which seasons/games, the teams involved and the best value: the shape a question
bank needs. Every query is bounded to 2000-2025, so "career" means "career within the data".

## How Go will query it

Go uses the same `DATABASE_URL` (loaded from the environment, never from the frontend) and any
Postgres driver; [pgx](https://github.com/jackc/pgx) is the usual choice. A sketch (not compiled
here: Go is not installed on this machine):

```go
pool, err := pgxpool.New(ctx, os.Getenv("DATABASE_URL")) // create once at startup
// keep the pool small on the free plan, e.g. pool config MaxConns = 5

rows, err := pool.Query(ctx, `
    select p.player_id, p.display_name, s.season, s.receiving_yards
    from player_season_stats s join players p using (player_id)
    where s.season_type = 'REG' and s.position = 'WR' and s.receiving_yards >= $1
    order by s.receiving_yards desc`, 1000)   // always parameters ($1), never string concatenation
```

The Go server runs the SQL and returns JSON to React over its own HTTP API; the browser never talks
to PostgreSQL. A guess is checked against `lower(display_name)` (indexed) and then by `player_id`, so
two players with the same name stay distinct. If you switch to the transaction pooler, add
`default_query_exec_mode=simple_protocol` to the URL because that pooler does not support prepared statements.

## File map

| path | role |
|---|---|
| `scripts/nfl_data/download.py` | Extract + Parquet cache (skips cached files; `--force` re-downloads) |
| `scripts/nfl_data/transform.py` | pure transformation functions + data-quality `Report`; CLI writes `data/processed/` |
| `scripts/nfl_data/stat_columns.py` | the one list of stat columns, renames, aggregation rule, era thresholds |
| `scripts/nfl_data/import_db.py` | loader (`--check`, `--dry-run`, `--batch-size`) |
| `scripts/nfl_data/db.py` | connection helper (`DATABASE_URL`, TLS required for remote hosts) |
| `scripts/nfl_data/validate.py` | database validation, report, fingerprints |
| `scripts/nfl_data/tests/` | pytest unit + integration tests |
| `database/migrations/001_initial_schema.sql` | the schema (idempotent; includes RLS + revokes) |
| `database/queries/example_questions.sql` | the nine example queries |
| `database/migrations/002_question_bank.sql` | question templates + precomputed answers |
| `scripts/question_bank/` | generate / inspect / test the trivia answer bank |
| `data/raw/`, `data/processed/` | generated, gitignored |
| `requirements.txt`, `.env.example` | dependencies; connection-string template |

## Known limitations

- **Source accuracy is not independently verified.** Checks prove the database matches nflverse, and
  that totals are internally consistent; they cannot prove nflverse is right. Numbers for well-known
  players (e.g. Calvin Johnson's 1,964 yards in 2012) look correct, which is a good sign, not a proof.
- Defensive stats (tackles, sacks, interceptions...) are present with stable coverage rates for every
  season 2000-2025; only the five stats above have gaps.
- Seasons before 2000 are not loaded. The schema has no 2000 assumption (`smallint` seasons, text player ids),
  so older data can be added by a new loader that maps ids through `player_external_ids`.
- Source data for the in-progress season (2026) is not loaded; raise `LAST_COMPLETED_SEASON` in
  `common.py` when a season finishes, then `download.py --seasons 2026` and import.
- `player_season_stats` holds regular-season totals only.

## Troubleshooting

| symptom | fix |
|---|---|
| `DATABASE_URL is not set` | `cp .env.example .env` and fill it in |
| `Tenant or user not found` | pooler usernames are `postgres.<project-ref>`, not `postgres` |
| `password authentication failed` | reset the password in Connect; percent-encode special characters |
| `could not translate host` / `Network is unreachable` | you used the Direct string on an IPv4-only network; use the Session pooler string |
| `Missing tables` | run the migration (Supabase setup part A) |
| `Unknown team codes ...` | a new legacy abbreviation: add it to `TEAM_ALIASES` in `transform.py` |
| `Missing .../x.parquet` | run `download.py` for those seasons |

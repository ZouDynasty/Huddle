-- =============================================================================
-- 001_initial_schema.sql  --  NFL statistics database (nflreadpy, seasons 2000+)
--
-- Run this once in the Supabase SQL Editor (see scripts/nfl_data/README.md).
-- It is idempotent: every statement uses IF NOT EXISTS / OR REPLACE, so running
-- it a second time changes nothing.
--
-- Load order (parents before children):
--   teams -> players -> player_external_ids -> games ->
--   player_game_stats / player_season_stats / player_team_season_stats /
--   player_team_seasons / data_coverage
--
-- Conventions
--   * player_id is TEXT. For nflverse players it is the GSIS id ('00-0033873'),
--     a stable id that never changes. Names are NOT unique (890 shared names).
--     A future pre-2000 player with no GSIS id can get a namespaced id such as
--     'pfr:SmitEm00' without a schema change.
--   * Team codes are the 32 current franchise codes (OAK->LV, SD->LAC, STL->LA)
--     so "played for N teams" counts franchises, not city names.
--   * Stat columns are NULL when the source did not record that stat that
--     season. 0 means "recorded, and it was zero". See data_coverage.
--   * season_type is 'REG' or 'POST'. game_type keeps the finer detail
--     (REG, WC, DIV, CON, SB).
-- =============================================================================

begin;

-- ---------------------------------------------------------------------------
-- teams: the 32 franchises. Small dimension table so team columns are FKs.
-- ---------------------------------------------------------------------------
create table if not exists teams (
  team_abbr     text primary key,
  team_name     text not null,
  team_nick     text not null,
  team_conf     text,
  team_division text
);

-- ---------------------------------------------------------------------------
-- players: one row per unique person.
-- ---------------------------------------------------------------------------
create table if not exists players (
  player_id     text primary key,
  display_name  text not null,
  first_name    text,
  last_name     text,
  suffix        text,
  birth_date    date,
  position      text,
  position_group text,
  height_in     smallint,
  weight_lb     smallint,
  college_name  text,
  rookie_season smallint,
  last_season   smallint,
  draft_year    smallint,
  draft_round   smallint,
  draft_pick    smallint,
  draft_team    text,
  headshot_url  text,
  -- 'nflreadpy.load_players' normally; 'nflreadpy.load_player_stats' for the
  -- rare stat-bearing player missing from load_players (minimal stub row).
  source        text not null,
  updated_at    timestamptz not null default now()
);
-- Answer checking in the game: lower(display_name) = lower($1)
create index if not exists players_lower_name_idx on players (lower(display_name));

-- ---------------------------------------------------------------------------
-- player_external_ids: other datasets' ids -> our canonical player_id.
-- (source, external_id) is unique, so one external id can never point at two
-- different players.
-- ---------------------------------------------------------------------------
create table if not exists player_external_ids (
  source      text not null,   -- gsis, pfr, pff, espn, otc, esb, nfl, smart, sleeper, ...
  external_id text not null,
  player_id   text not null references players (player_id) on delete cascade,
  primary key (source, external_id)
);
create index if not exists player_external_ids_player_idx on player_external_ids (player_id);

-- ---------------------------------------------------------------------------
-- games
-- ---------------------------------------------------------------------------
create table if not exists games (
  game_id     text primary key,            -- nflverse id, e.g. 2024_01_BAL_KC
  season      smallint not null,
  week        smallint not null,           -- postseason continues counting (18..22)
  season_type text not null check (season_type in ('REG', 'POST')),
  game_type   text not null check (game_type in ('REG', 'WC', 'DIV', 'CON', 'SB')),
  game_date   date not null,
  home_team   text not null references teams (team_abbr),
  away_team   text not null references teams (team_abbr),
  home_score  smallint,
  away_score  smallint,
  source      text not null default 'nflreadpy',
  check (home_team <> away_team)
);
create index if not exists games_season_week_idx on games (season, week);

-- ---------------------------------------------------------------------------
-- player_game_stats: one row per player per game.
-- A player cannot play for two teams in one game, so (player_id, game_id) is
-- the key; "traded mid-season" shows up as different game_ids with different
-- teams. The source's unnamed/team rows (no player id) are not loaded.
-- ---------------------------------------------------------------------------
create table if not exists player_game_stats (
  player_id   text not null references players (player_id),
  game_id     text not null references games (game_id),
  season      smallint not null,
  week        smallint not null,
  season_type text not null check (season_type in ('REG', 'POST')),
  team        text not null references teams (team_abbr),
  opponent    text not null references teams (team_abbr),
  position    text,                        -- position the source lists for that game
  -- offense
  pass_completions smallint,
  pass_attempts smallint,
  passing_yards smallint,
  passing_tds smallint,
  passing_interceptions smallint,
  sacks_suffered smallint,
  sack_yards_lost smallint,
  rushing_attempts smallint,
  rushing_yards smallint,
  rushing_tds smallint,
  targets smallint,  -- NULL = not recorded that season
  receptions smallint,
  receiving_yards smallint,
  receiving_tds smallint,
  receiving_air_yards smallint,  -- NULL = not recorded that season
  receiving_yards_after_catch smallint,  -- NULL = not recorded that season
  fumbles smallint,
  fumbles_lost smallint,
  -- defense
  def_tackles_solo smallint,
  def_tackle_assists smallint,
  def_tackles_combined smallint,  -- derived: solo + assists
  def_tackles_for_loss smallint,  -- NULL = not recorded that season
  def_qb_hits smallint,  -- NULL = not recorded that season
  def_sacks numeric(5,1),
  def_interceptions smallint,
  def_interception_yards smallint,
  def_pass_defended smallint,
  def_fumbles_forced smallint,
  fumble_recovery_own smallint,
  fumble_recovery_opp smallint,
  fumble_recovery_tds smallint,
  def_tds smallint,
  def_safeties smallint,
  -- special_teams
  special_teams_tds smallint,
  punt_returns smallint,
  punt_return_yards smallint,
  kickoff_returns smallint,
  kickoff_return_yards smallint,
  fg_made smallint,
  fg_att smallint,
  fg_missed smallint,
  fg_blocked smallint,
  fg_long smallint,  -- season value = MAX over games
  fg_made_20_29 smallint,
  fg_made_30_39 smallint,
  fg_made_40_49 smallint,
  fg_made_50_59 smallint,
  fg_made_60_plus smallint,
  pat_made smallint,
  pat_att smallint,
  pat_missed smallint,
  pat_blocked smallint,
  gwfg_made smallint,
  gwfg_att smallint,
  pt_att smallint,
  pt_yards smallint,
  pt_long smallint,  -- season value = MAX over games
  pt_inside_20 smallint,
  source      text not null default 'nflreadpy',
  primary key (player_id, game_id),
  check (team <> opponent)
);
create index if not exists player_game_stats_game_idx on player_game_stats (game_id);
create index if not exists player_game_stats_season_idx on player_game_stats (season, season_type);
create index if not exists player_game_stats_team_idx on player_game_stats (team, season);

-- ---------------------------------------------------------------------------
-- player_season_stats: the source's own season summary (one row per player,
-- season, season type). WARNING: for a traded player this is the total across
-- ALL teams. recent_team is just the last team. Use player_team_season_stats
-- for any "for <team>" question.
-- ---------------------------------------------------------------------------
create table if not exists player_season_stats (
  player_id   text not null references players (player_id),
  season      smallint not null,
  season_type text not null check (season_type in ('REG', 'POST')),
  recent_team text references teams (team_abbr),
  position    text,
  games       smallint,
  -- offense
  pass_completions smallint,
  pass_attempts smallint,
  passing_yards smallint,
  passing_tds smallint,
  passing_interceptions smallint,
  sacks_suffered smallint,
  sack_yards_lost smallint,
  rushing_attempts smallint,
  rushing_yards smallint,
  rushing_tds smallint,
  targets smallint,  -- NULL = not recorded that season
  receptions smallint,
  receiving_yards smallint,
  receiving_tds smallint,
  receiving_air_yards smallint,  -- NULL = not recorded that season
  receiving_yards_after_catch smallint,  -- NULL = not recorded that season
  fumbles smallint,
  fumbles_lost smallint,
  -- defense
  def_tackles_solo smallint,
  def_tackle_assists smallint,
  def_tackles_combined smallint,  -- derived: solo + assists
  def_tackles_for_loss smallint,  -- NULL = not recorded that season
  def_qb_hits smallint,  -- NULL = not recorded that season
  def_sacks numeric(5,1),
  def_interceptions smallint,
  def_interception_yards smallint,
  def_pass_defended smallint,
  def_fumbles_forced smallint,
  fumble_recovery_own smallint,
  fumble_recovery_opp smallint,
  fumble_recovery_tds smallint,
  def_tds smallint,
  def_safeties smallint,
  -- special_teams
  special_teams_tds smallint,
  punt_returns smallint,
  punt_return_yards smallint,
  kickoff_returns smallint,
  kickoff_return_yards smallint,
  fg_made smallint,
  fg_att smallint,
  fg_missed smallint,
  fg_blocked smallint,
  fg_long smallint,  -- season value = MAX over games
  fg_made_20_29 smallint,
  fg_made_30_39 smallint,
  fg_made_40_49 smallint,
  fg_made_50_59 smallint,
  fg_made_60_plus smallint,
  pat_made smallint,
  pat_att smallint,
  pat_missed smallint,
  pat_blocked smallint,
  gwfg_made smallint,
  gwfg_att smallint,
  pt_att smallint,
  pt_yards smallint,
  pt_long smallint,  -- season value = MAX over games
  pt_inside_20 smallint,
  source      text not null default 'nflreadpy',
  primary key (player_id, season, season_type)
);
create index if not exists player_season_stats_season_idx on player_season_stats (season, season_type);

-- ---------------------------------------------------------------------------
-- player_team_season_stats: stats attributed to ONE team in ONE season.
-- Derived by the ETL from player_game_stats (GROUP BY player, season,
-- season_type, team). This is what makes "1,000 yards for Pittsburgh" correct
-- for players who were traded mid-season.
-- ---------------------------------------------------------------------------
create table if not exists player_team_season_stats (
  player_id   text not null references players (player_id),
  season      smallint not null,
  season_type text not null check (season_type in ('REG', 'POST')),
  team        text not null references teams (team_abbr),
  position    text,                        -- most frequent position over those games
  games       smallint not null,           -- games with a stat row for this team
  -- offense
  pass_completions smallint,
  pass_attempts smallint,
  passing_yards smallint,
  passing_tds smallint,
  passing_interceptions smallint,
  sacks_suffered smallint,
  sack_yards_lost smallint,
  rushing_attempts smallint,
  rushing_yards smallint,
  rushing_tds smallint,
  targets smallint,  -- NULL = not recorded that season
  receptions smallint,
  receiving_yards smallint,
  receiving_tds smallint,
  receiving_air_yards smallint,  -- NULL = not recorded that season
  receiving_yards_after_catch smallint,  -- NULL = not recorded that season
  fumbles smallint,
  fumbles_lost smallint,
  -- defense
  def_tackles_solo smallint,
  def_tackle_assists smallint,
  def_tackles_combined smallint,  -- derived: solo + assists
  def_tackles_for_loss smallint,  -- NULL = not recorded that season
  def_qb_hits smallint,  -- NULL = not recorded that season
  def_sacks numeric(5,1),
  def_interceptions smallint,
  def_interception_yards smallint,
  def_pass_defended smallint,
  def_fumbles_forced smallint,
  fumble_recovery_own smallint,
  fumble_recovery_opp smallint,
  fumble_recovery_tds smallint,
  def_tds smallint,
  def_safeties smallint,
  -- special_teams
  special_teams_tds smallint,
  punt_returns smallint,
  punt_return_yards smallint,
  kickoff_returns smallint,
  kickoff_return_yards smallint,
  fg_made smallint,
  fg_att smallint,
  fg_missed smallint,
  fg_blocked smallint,
  fg_long smallint,  -- season value = MAX over games
  fg_made_20_29 smallint,
  fg_made_30_39 smallint,
  fg_made_40_49 smallint,
  fg_made_50_59 smallint,
  fg_made_60_plus smallint,
  pat_made smallint,
  pat_att smallint,
  pat_missed smallint,
  pat_blocked smallint,
  gwfg_made smallint,
  gwfg_att smallint,
  pt_att smallint,
  pt_yards smallint,
  pt_long smallint,  -- season value = MAX over games
  pt_inside_20 smallint,
  source      text not null default 'derived',
  primary key (player_id, season, season_type, team)
);
create index if not exists player_team_season_stats_team_idx on player_team_season_stats (team, season, season_type);

-- ---------------------------------------------------------------------------
-- player_team_seasons: team affiliation, independent of stat production.
--   games_played > 0 : the player has stat rows (REG+POST) for this team.
--                      Use this for "played for" questions.
--   on_roster        : the player appears on that team's nflreadpy roster.
-- Linemen and other players with no recorded stats only appear via on_roster.
-- ---------------------------------------------------------------------------
create table if not exists player_team_seasons (
  player_id    text not null references players (player_id),
  season       smallint not null,
  team         text not null references teams (team_abbr),
  games_played smallint not null default 0,
  on_roster    boolean not null default false,
  source       text not null default 'nflreadpy',
  primary key (player_id, season, team),
  check (games_played > 0 or on_roster)
);
create index if not exists player_team_seasons_team_idx on player_team_seasons (team, season);

-- ---------------------------------------------------------------------------
-- data_coverage: what the source actually provides, per season.
--   status 'available'    : recorded, non-zero values exist
--   status 'not_recorded' : source had only zeros; stored as NULL (not 0)
--   status 'all_zero'     : only zeros, but zero is plausible (rare stat); kept as 0
--   status 'complete' / 'partial' : dataset-level completeness (items starting '_')
-- ---------------------------------------------------------------------------
create table if not exists data_coverage (
  season       smallint not null,
  category     text not null,     -- offense | defense | special_teams | games | rosters
  item         text not null,     -- a stat column, or a dataset check like _games_with_stats
  status       text not null check (status in ('available', 'not_recorded', 'all_zero', 'complete', 'partial')),
  nonzero_rows integer,
  total_rows   integer,
  notes        text,
  checked_at   timestamptz not null default now(),
  primary key (season, category, item)
);

-- ---------------------------------------------------------------------------
-- Security: lock the tables away from the public Data API.
-- Only server-side code connecting with the database password (our ETL and Go
-- backend, role "postgres") may touch them. RLS on + no policies = anon and
-- authenticated users see nothing even if a grant were ever re-added.
-- ---------------------------------------------------------------------------
do $$
declare
  t text;
  r text;
begin
  foreach t in array array[
    'teams', 'players', 'player_external_ids', 'games', 'player_game_stats',
    'player_season_stats', 'player_team_season_stats', 'player_team_seasons',
    'data_coverage'
  ] loop
    execute format('alter table public.%I enable row level security', t);
    foreach r in array array['anon', 'authenticated'] loop
      -- the roles exist on Supabase; skip on a plain local Postgres
      if exists (select 1 from pg_roles where rolname = r) then
        execute format('revoke all on table public.%I from %I', t, r);
      end if;
    end loop;
  end loop;
end $$;

commit;

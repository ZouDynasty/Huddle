begin;

create table if not exists teams (
  team_abbr     text primary key,
  team_name     text not null,
  team_nick     text not null,
  team_conf     text,
  team_division text
);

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
  source        text not null,
  updated_at    timestamptz not null default now()
);
create index if not exists players_lower_name_idx on players (lower(display_name));

create table if not exists player_external_ids (
  source      text not null,
  external_id text not null,
  player_id   text not null references players (player_id) on delete cascade,
  primary key (source, external_id)
);
create index if not exists player_external_ids_player_idx on player_external_ids (player_id);

create table if not exists games (
  game_id     text primary key,
  season      smallint not null,
  week        smallint not null,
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

create table if not exists player_game_stats (
  player_id   text not null references players (player_id),
  game_id     text not null references games (game_id),
  season      smallint not null,
  week        smallint not null,
  season_type text not null check (season_type in ('REG', 'POST')),
  team        text not null references teams (team_abbr),
  opponent    text not null references teams (team_abbr),
  position    text,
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
  targets smallint,
  receptions smallint,
  receiving_yards smallint,
  receiving_tds smallint,
  receiving_air_yards smallint,
  receiving_yards_after_catch smallint,
  fumbles smallint,
  fumbles_lost smallint,
  def_tackles_solo smallint,
  def_tackle_assists smallint,
  def_tackles_combined smallint,
  def_tackles_for_loss smallint,
  def_qb_hits smallint,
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
  special_teams_tds smallint,
  punt_returns smallint,
  punt_return_yards smallint,
  kickoff_returns smallint,
  kickoff_return_yards smallint,
  fg_made smallint,
  fg_att smallint,
  fg_missed smallint,
  fg_blocked smallint,
  fg_long smallint,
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
  pt_long smallint,
  pt_inside_20 smallint,
  source      text not null default 'nflreadpy',
  primary key (player_id, game_id),
  check (team <> opponent)
);
create index if not exists player_game_stats_game_idx on player_game_stats (game_id);
create index if not exists player_game_stats_season_idx on player_game_stats (season, season_type);
create index if not exists player_game_stats_team_idx on player_game_stats (team, season);

create table if not exists player_season_stats (
  player_id   text not null references players (player_id),
  season      smallint not null,
  season_type text not null check (season_type in ('REG', 'POST')),
  recent_team text references teams (team_abbr),
  position    text,
  games       smallint,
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
  targets smallint,
  receptions smallint,
  receiving_yards smallint,
  receiving_tds smallint,
  receiving_air_yards smallint,
  receiving_yards_after_catch smallint,
  fumbles smallint,
  fumbles_lost smallint,
  def_tackles_solo smallint,
  def_tackle_assists smallint,
  def_tackles_combined smallint,
  def_tackles_for_loss smallint,
  def_qb_hits smallint,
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
  special_teams_tds smallint,
  punt_returns smallint,
  punt_return_yards smallint,
  kickoff_returns smallint,
  kickoff_return_yards smallint,
  fg_made smallint,
  fg_att smallint,
  fg_missed smallint,
  fg_blocked smallint,
  fg_long smallint,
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
  pt_long smallint,
  pt_inside_20 smallint,
  source      text not null default 'nflreadpy',
  primary key (player_id, season, season_type)
);
create index if not exists player_season_stats_season_idx on player_season_stats (season, season_type);

create table if not exists player_team_season_stats (
  player_id   text not null references players (player_id),
  season      smallint not null,
  season_type text not null check (season_type in ('REG', 'POST')),
  team        text not null references teams (team_abbr),
  position    text,
  games       smallint not null,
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
  targets smallint,
  receptions smallint,
  receiving_yards smallint,
  receiving_tds smallint,
  receiving_air_yards smallint,
  receiving_yards_after_catch smallint,
  fumbles smallint,
  fumbles_lost smallint,
  def_tackles_solo smallint,
  def_tackle_assists smallint,
  def_tackles_combined smallint,
  def_tackles_for_loss smallint,
  def_qb_hits smallint,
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
  special_teams_tds smallint,
  punt_returns smallint,
  punt_return_yards smallint,
  kickoff_returns smallint,
  kickoff_return_yards smallint,
  fg_made smallint,
  fg_att smallint,
  fg_missed smallint,
  fg_blocked smallint,
  fg_long smallint,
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
  pt_long smallint,
  pt_inside_20 smallint,
  source      text not null default 'derived',
  primary key (player_id, season, season_type, team)
);
create index if not exists player_team_season_stats_team_idx on player_team_season_stats (team, season, season_type);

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

create table if not exists data_coverage (
  season       smallint not null,
  category     text not null,
  item         text not null,
  status       text not null check (status in ('available', 'not_recorded', 'all_zero', 'complete', 'partial')),
  nonzero_rows integer,
  total_rows   integer,
  notes        text,
  checked_at   timestamptz not null default now(),
  primary key (season, category, item)
);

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
      if exists (select 1 from pg_roles where rolname = r) then
        execute format('revoke all on table public.%I from %I', t, r);
      end if;
    end loop;
  end loop;
end $$;

commit;

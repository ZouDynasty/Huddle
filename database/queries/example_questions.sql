-- =============================================================================
-- Example trivia queries.
--
-- Every query:
--   * returns ONE ROW PER PLAYER (grouped by canonical player_id, never by name)
--   * says what its SCOPE is: a single game, a single season, a single team's
--     season, or a career window
--   * is limited to the imported window (seasons 2000-2025). Questions about
--     "career" therefore mean "career between 2000 and 2025".
--   * returns the fields a question bank needs: player_id, player_name,
--     how many times the player qualified, which seasons / games, which teams,
--     and the relevant statistic.
--
-- Table choice (this is the part that prevents wrong answers):
--   player_season_stats       season totals over ALL teams (a traded player's
--                             combined total). Right for "in a season" questions.
--   player_team_season_stats  totals for ONE team. Right for "for <team>".
--   player_game_stats         one game. Right for "in a game".
--   player_team_seasons       team affiliation. Right for "played for N teams".
--
-- Run one in psql:  psql "$DATABASE_URL" -f database/queries/example_questions.sql
-- (validate.py runs each '-- @query' section on its own.)
-- =============================================================================


-- @query Q1 WR with 1,000+ receiving yards in a regular season  [scope: season, any team]
select
  p.player_id,
  p.display_name                         as player_name,
  count(*)                               as qualifying_seasons,
  array_agg(s.season order by s.season)  as seasons,
  max(s.receiving_yards)                 as best_receiving_yards
from player_season_stats s
join players p using (player_id)
where s.season_type = 'REG'
  and s.season between 2000 and 2025
  and s.position = 'WR'
  and s.receiving_yards >= 1000
group by p.player_id, p.display_name
order by qualifying_seasons desc, best_receiving_yards desc;


-- @query Q2 WR with 1,500+ receiving yards in a regular season  [scope: season, any team]
-- Same shape as Q1 with a higher threshold; also lists the team(s) of that season.
-- Teams come from player_team_season_stats so a traded player shows both teams.
select
  p.player_id,
  p.display_name                         as player_name,
  count(distinct s.season)               as qualifying_seasons,
  array_agg(distinct s.season order by s.season) as seasons,
  array_agg(distinct ts.team order by ts.team)   as teams_in_those_seasons,
  max(s.receiving_yards)                 as best_receiving_yards
from player_season_stats s
join players p using (player_id)
left join player_team_season_stats ts
  on ts.player_id = s.player_id and ts.season = s.season and ts.season_type = 'REG'
where s.season_type = 'REG'
  and s.season between 2000 and 2025
  and s.position = 'WR'
  and s.receiving_yards >= 1500
group by p.player_id, p.display_name
order by best_receiving_yards desc;


-- @query Q3 WR with 150+ receiving yards in a single game  [scope: game, regular season + playoffs]
select
  p.player_id,
  p.display_name                              as player_name,
  count(*)                                    as qualifying_games,
  max(g.receiving_yards)                      as best_game_receiving_yards,
  array_agg(distinct g.team order by g.team)  as teams,
  array_agg(g.game_id order by g.game_id)     as game_ids
from player_game_stats g
join players p using (player_id)
where g.season between 2000 and 2025
  and g.position = 'WR'
  and g.receiving_yards >= 150
group by p.player_id, p.display_name
order by qualifying_games desc, best_game_receiving_yards desc;


-- @query Q4 QB with 400+ passing yards in a single game  [scope: game, regular season + playoffs]
select
  p.player_id,
  p.display_name                              as player_name,
  count(*)                                    as qualifying_games,
  max(g.passing_yards)                        as best_game_passing_yards,
  array_agg(distinct g.team order by g.team)  as teams,
  array_agg(g.game_id order by g.game_id)     as game_ids
from player_game_stats g
join players p using (player_id)
where g.season between 2000 and 2025
  and g.position = 'QB'
  and g.passing_yards >= 400
group by p.player_id, p.display_name
order by qualifying_games desc, best_game_passing_yards desc;


-- @query Q5 RB with 1,500+ rushing yards in a regular season  [scope: season, any team]
select
  p.player_id,
  p.display_name                         as player_name,
  count(*)                               as qualifying_seasons,
  array_agg(s.season order by s.season) as seasons,
  max(s.rushing_yards)                   as best_rushing_yards
from player_season_stats s
join players p using (player_id)
where s.season_type = 'REG'
  and s.season between 2000 and 2025
  and s.position = 'RB'
  and s.rushing_yards >= 1500
group by p.player_id, p.display_name
order by qualifying_seasons desc, best_rushing_yards desc;


-- @query Q6 Defensive player with 2+ interceptions in a single game  [scope: game, regular season + playoffs]
-- Interceptions THROWN are passing_interceptions; this uses def_interceptions (caught).
select
  p.player_id,
  p.display_name                              as player_name,
  count(*)                                    as qualifying_games,
  max(g.def_interceptions)                    as most_interceptions_in_a_game,
  array_agg(distinct g.team order by g.team)  as teams,
  array_agg(g.game_id order by g.game_id)     as game_ids
from player_game_stats g
join players p using (player_id)
where g.season between 2000 and 2025
  and g.position in ('DE', 'DT', 'NT', 'DL', 'LB', 'OLB', 'ILB', 'MLB', 'CB', 'DB', 'S', 'FS', 'SS', 'SAF')
  and g.def_interceptions >= 2
group by p.player_id, p.display_name
order by qualifying_games desc, most_interceptions_in_a_game desc;


-- @query Q7 Steelers WR with 1,000+ receiving yards FOR PITTSBURGH in a season  [scope: team-season]
-- Uses player_team_season_stats (stats attributed to ONE team). A WR who had
-- 600 yards for PIT and 500 for another team has 1,100 in player_season_stats
-- but does NOT qualify here. season_total_all_teams shows the difference.
select
  p.player_id,
  p.display_name                         as player_name,
  count(*)                               as qualifying_seasons,
  array_agg(ts.season order by ts.season) as seasons,
  max(ts.receiving_yards)                as best_receiving_yards_for_pit
from player_team_season_stats ts
join players p using (player_id)
where ts.team = 'PIT'
  and ts.season_type = 'REG'
  and ts.season between 2000 and 2025
  and ts.position = 'WR'
  and ts.receiving_yards >= 1000
group by p.player_id, p.display_name
order by qualifying_seasons desc, best_receiving_yards_for_pit desc;


-- @query Q8 Player who played for at least four different NFL teams  [scope: career 2000-2025]
-- "Played for" = has game stat rows (regular season or playoffs) for that team.
-- Team codes are franchises (Oakland and Las Vegas Raiders are both LV).
-- Players who never recorded a stat for a team (e.g. some linemen) are not
-- counted via games; on_roster-only affiliations are shown separately.
select
  p.player_id,
  p.display_name                                              as player_name,
  count(distinct t.team) filter (where t.games_played > 0)    as teams_played_for,
  array_agg(distinct t.team order by t.team) filter (where t.games_played > 0) as teams,
  min(t.season) filter (where t.games_played > 0)             as first_season,
  max(t.season) filter (where t.games_played > 0)             as last_season,
  count(distinct t.team) filter (where t.on_roster)           as teams_on_a_roster
from player_team_seasons t
join players p using (player_id)
where t.season between 2000 and 2025
group by p.player_id, p.display_name
having count(distinct t.team) filter (where t.games_played > 0) >= 4
order by teams_played_for desc, p.display_name;


-- @query Q9 Player with 5+ regular seasons of 1,000+ receiving yards  [scope: career 2000-2025]
-- A season counts when the player's season TOTAL (all teams) is 1,000+.
-- Seasons before 2000 are outside this database, so a pre-2000 career is undercounted.
select
  p.player_id,
  p.display_name                         as player_name,
  count(*)                               as seasons_1000_plus,
  array_agg(s.season order by s.season) as seasons,
  max(s.receiving_yards)                 as best_receiving_yards,
  sum(s.receiving_yards)                 as receiving_yards_in_those_seasons
from player_season_stats s
join players p using (player_id)
where s.season_type = 'REG'
  and s.season between 2000 and 2025
  and s.receiving_yards >= 1000
group by p.player_id, p.display_name
having count(*) >= 5
order by seasons_1000_plus desc, best_receiving_yards desc;

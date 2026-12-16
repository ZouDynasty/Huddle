"""SQL for question types 6–11. Stat names come only from curated templates."""
from __future__ import annotations

from queries import ALLOWED_STATS, position_sql
from templates import Template

EXTRA_STATS = ALLOWED_STATS | {"scoring_tds", "franchises"}


def _check_stat(stat: str) -> str:
    if stat not in EXTRA_STATS:
        raise ValueError(f"Unsupported statistic: {stat}")
    return stat


def stat_expr(alias: str, stat: str) -> str:
    _check_stat(stat)
    if stat == "scoring_tds":
        return f"(coalesce({alias}.rushing_tds, 0) + coalesce({alias}.receiving_tds, 0))"
    if stat == "franchises":
        raise ValueError("franchises is not a column")
    return f"{alias}.{stat}"


def stat_known(alias: str, stat: str) -> str:
    _check_stat(stat)
    if stat == "scoring_tds":
        return f"({alias}.rushing_tds is not null or {alias}.receiving_tds is not null)"
    return f"{alias}.{stat} is not null"


def _conditions(template: Template) -> tuple[tuple[str, float], ...]:
    if template.conditions:
        for stat, _thr in template.conditions:
            _check_stat(stat)
        return template.conditions
    return ((template.statistic, float(template.threshold)),)


def _and_known(alias: str, conds: tuple[tuple[str, float], ...]) -> str:
    parts = []
    for stat, thr in conds:
        parts.append(f"{stat_known(alias, stat)} and {stat_expr(alias, stat)} >= {float(thr)}")
    return " and ".join(parts)


def _stats_json(alias: str, conds: tuple[tuple[str, float], ...]) -> str:
    bits = ", ".join(f"'{stat}', {stat_expr(alias, stat)}" for stat, _ in conds)
    return f"jsonb_build_object({bits})"


def combined_season_sql(template: Template) -> str:
    conds = _conditions(template)
    primary = conds[0][0]
    return f"""
select
  s.player_id,
  count(*)::int as qualifying_count,
  max({stat_expr('s', primary)}) as best_value,
  array_agg(s.season order by s.season)::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  array_agg(distinct s.recent_team order by s.recent_team)
    filter (where s.recent_team is not null) as teams,
  max(s.season)::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'combined_season',
    'qualifying', jsonb_agg(
      jsonb_build_object('season', s.season, 'stats', {_stats_json('s', conds)})
      order by s.season
    )
  ) as metadata
from player_season_stats s
where s.season_type = %s
  and s.season between %s and %s
  and {position_sql(template.position_mode, 's')}
  and {_and_known('s', conds)}
group by s.player_id
order by best_value desc, s.player_id
"""


def combined_game_sql(template: Template) -> str:
    conds = _conditions(template)
    primary = conds[0][0]
    return f"""
select
  g.player_id,
  count(*)::int as qualifying_count,
  max({stat_expr('g', primary)}) as best_value,
  array_agg(distinct g.season order by g.season)::int[] as qualifying_seasons,
  array_agg(g.game_id order by gm.game_date, g.game_id) as qualifying_game_ids,
  array_agg(gm.game_date order by gm.game_date, g.game_id) as qualifying_game_dates,
  array_agg(distinct g.team order by g.team) as teams,
  max(g.season)::smallint as most_recent_season,
  (array_agg(g.game_id order by gm.game_date desc, g.game_id desc))[1] as most_recent_game_id,
  (array_agg(gm.game_date order by gm.game_date desc, g.game_id desc))[1] as most_recent_game_date,
  jsonb_build_object(
    'scope', 'combined_game',
    'qualifying', jsonb_agg(
      jsonb_build_object(
        'game_id', g.game_id, 'season', g.season, 'team', g.team,
        'stats', {_stats_json('g', conds)}
      )
      order by gm.game_date, g.game_id
    )
  ) as metadata
from player_game_stats g
join games gm using (game_id)
where g.season_type = %s
  and g.season between %s and %s
  and {position_sql(template.position_mode, 'g')}
  and {_and_known('g', conds)}
group by g.player_id
order by qualifying_count desc, best_value desc, g.player_id
"""


def season_rank_sql(template: Template) -> str:
    stat = _check_stat(template.statistic)
    return f"""
with ranked as (
  select
    s.player_id,
    s.season,
    s.{stat} as value,
    s.recent_team,
    rank() over (order by s.{stat} desc) as rnk
  from player_season_stats s
  where s.season_type = 'REG'
    and s.season = %s
    and s.{stat} is not null
    and {position_sql(template.position_mode, 's')}
)
select
  player_id,
  1::int as qualifying_count,
  value as best_value,
  array[season]::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  case when recent_team is null then null else array[recent_team] end as teams,
  season::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'season_rank', 'rank', rnk, 'total', value, 'season', season,
    'rank_policy', 'RANK() desc; ties share a rank; rank <= N included'
  ) as metadata
from ranked
where rnk <= %s
order by rnk, player_id
"""


def career_rank_sql(template: Template) -> str:
    stat = _check_stat(template.statistic)
    return f"""
with totals as (
  select
    s.player_id,
    sum(s.{stat}) as value,
    max(s.season) as last_season,
    array_agg(s.season order by s.season) filter (where s.{stat} is not null)::int[] as seasons,
    array_agg(distinct s.recent_team order by s.recent_team)
      filter (where s.recent_team is not null) as teams
  from player_season_stats s
  where s.season_type = 'REG'
    and s.season between %s and %s
    and {position_sql(template.position_mode, 's')}
  group by s.player_id
  having sum(s.{stat}) is not null
),
ranked as (
  select *, rank() over (order by value desc) as rnk from totals
)
select
  player_id,
  coalesce(array_length(seasons, 1), 0)::int as qualifying_count,
  value as best_value,
  seasons as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  teams,
  last_season::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'career_rank', 'rank', rnk, 'total', value,
    'rank_policy', 'RANK() desc; ties share a rank; rank <= N included',
    'coverage', 'regular seasons only'
  ) as metadata
from ranked
where rnk <= %s
order by rnk, player_id
"""


def specific_season_sql(template: Template) -> str:
    stat = _check_stat(template.statistic)
    return f"""
select
  s.player_id,
  1::int as qualifying_count,
  s.{stat} as best_value,
  array[s.season]::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  case when s.recent_team is null then null else array[s.recent_team] end as teams,
  s.season::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'specific_season', 'season', s.season,
    'statistic', '{stat}', 'value', s.{stat}
  ) as metadata
from player_season_stats s
where s.season_type = 'REG'
  and s.season = %s
  and {position_sql(template.position_mode, 's')}
  and s.{stat} is not null
  and s.{stat} >= %s
order by s.{stat} desc, s.player_id
"""


def repeated_sql(template: Template) -> str:
    stat = _check_stat(template.statistic)
    return f"""
select
  s.player_id,
  count(distinct s.season)::int as qualifying_count,
  max(s.{stat}) as best_value,
  array_agg(distinct s.season order by s.season)::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  array_agg(distinct s.recent_team order by s.recent_team)
    filter (where s.recent_team is not null) as teams,
  max(s.season)::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'repeated',
    'qualifying_seasons', count(distinct s.season),
    'best', max(s.{stat}),
    'statistic', '{stat}'
  ) as metadata
from player_season_stats s
where s.season_type = 'REG'
  and s.season between %s and %s
  and {position_sql(template.position_mode, 's')}
  and s.{stat} is not null
  and s.{stat} >= %s
group by s.player_id
having count(distinct s.season) >= %s
order by qualifying_count desc, best_value desc, s.player_id
"""


def consecutive_sql(template: Template) -> str:
    """Islands of consecutive season years. A gap year starts a new streak."""
    stat = _check_stat(template.statistic)
    return f"""
with qualifying as (
  select s.player_id, s.season, s.{stat} as value, s.recent_team
  from player_season_stats s
  where s.season_type = 'REG'
    and s.season between %s and %s
    and {position_sql(template.position_mode, 's')}
    and s.{stat} is not null
    and s.{stat} >= %s
),
islands as (
  select
    player_id, season, value, recent_team,
    season - row_number() over (partition by player_id order by season) as grp
  from qualifying
),
streaks as (
  select player_id, grp, count(*)::int as streak_len,
         min(season) as streak_start, max(season) as streak_end, max(value) as streak_best
  from islands
  group by player_id, grp
),
longest as (
  select player_id, max(streak_len) as longest_streak
  from streaks
  group by player_id
)
select
  q.player_id,
  count(distinct q.season)::int as qualifying_count,
  max(q.value) as best_value,
  array_agg(distinct q.season order by q.season)::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  array_agg(distinct q.recent_team order by q.recent_team)
    filter (where q.recent_team is not null) as teams,
  max(q.season)::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'consecutive',
    'longest_streak', l.longest_streak,
    'required_streak', %s,
    'streaks', (
      select jsonb_agg(jsonb_build_object(
        'start', st.streak_start, 'end', st.streak_end, 'length', st.streak_len
      ) order by st.streak_start)
      from streaks st where st.player_id = q.player_id
    )
  ) as metadata
from qualifying q
join longest l using (player_id)
where l.longest_streak >= %s
group by q.player_id, l.longest_streak
order by l.longest_streak desc, best_value desc, q.player_id
"""


def team_count_sql(template: Template) -> str:
    return f"""
with played as (
  select g.player_id, g.team, g.season
  from player_game_stats g
  where g.season_type = 'REG'
    and g.season between %s and %s
    and {position_sql(template.position_mode, 'g')}
  group by g.player_id, g.team, g.season
)
select
  player_id,
  count(distinct team)::int as qualifying_count,
  count(distinct team)::numeric as best_value,
  array_agg(distinct season order by season)::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  array_agg(distinct team order by team) as teams,
  max(season)::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'team_count',
    'franchises', array_agg(distinct team order by team),
    'seasons', array_agg(distinct season order by season),
    'played_for', 'regular-season game stat row'
  ) as metadata
from played
group by player_id
having count(distinct team) >= %s
order by qualifying_count desc, player_id
"""


def team_pair_sql(template: Template) -> str:
    a, b = template.franchises
    if a == b or not a or not b:
        raise ValueError("team_pair needs two distinct franchises")
    return f"""
with played as (
  select g.player_id, g.team, g.season
  from player_game_stats g
  where g.season_type = 'REG'
    and g.season between %s and %s
    and g.team in (%s, %s)
    and {position_sql(template.position_mode, 'g')}
  group by g.player_id, g.team, g.season
)
select
  s.player_id,
  count(distinct s.team)::int as qualifying_count,
  count(distinct s.team)::numeric as best_value,
  array_agg(distinct yr order by yr)::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  array_agg(distinct s.team order by s.team) as teams,
  max(yr)::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'team_pair',
    'franchises', jsonb_agg(distinct s.team),
    'seasons_by_team', jsonb_object_agg(s.team, s.seasons)
  ) as metadata
from (
  select player_id, team, array_agg(distinct season order by season) as seasons
  from played
  group by player_id, team
) s
cross join lateral unnest(s.seasons) as yr
group by s.player_id
having count(distinct s.team) = 2
order by s.player_id
"""


def playoff_game_sql(template: Template, *, super_bowl: bool) -> str:
    stat = _check_stat(template.statistic)
    game_filter = "and gm.game_type = 'SB'" if super_bowl else "and gm.season_type = 'POST'"
    return f"""
select
  g.player_id,
  count(*)::int as qualifying_count,
  max({stat_expr('g', stat)}) as best_value,
  array_agg(distinct g.season order by g.season)::int[] as qualifying_seasons,
  array_agg(g.game_id order by gm.game_date, g.game_id) as qualifying_game_ids,
  array_agg(gm.game_date order by gm.game_date, g.game_id) as qualifying_game_dates,
  array_agg(distinct g.team order by g.team) as teams,
  max(g.season)::smallint as most_recent_season,
  (array_agg(g.game_id order by gm.game_date desc, g.game_id desc))[1] as most_recent_game_id,
  (array_agg(gm.game_date order by gm.game_date desc, g.game_id desc))[1] as most_recent_game_date,
  jsonb_build_object(
    'scope', '{"super_bowl" if super_bowl else "playoff_game"}',
    'rounds', array_agg(distinct gm.game_type order by gm.game_type),
    'qualifying', jsonb_agg(jsonb_build_object(
      'game_id', g.game_id, 'date', gm.game_date, 'season', g.season,
      'team', g.team, 'round', gm.game_type, 'value', {stat_expr('g', stat)}
    ) order by gm.game_date, g.game_id)
  ) as metadata
from player_game_stats g
join games gm using (game_id)
where g.season_type = 'POST'
  and g.season between %s and %s
  {game_filter}
  and {position_sql(template.position_mode, 'g')}
  and {stat_known('g', stat)}
  and {stat_expr('g', stat)} >= %s
group by g.player_id
order by qualifying_count desc, best_value desc, g.player_id
"""


def playoff_season_sql(template: Template) -> str:
    """Sum one postseason (all playoff games that year), then keep players who did it at least once."""
    stat = _check_stat(template.statistic)
    return f"""
with postseason as (
  select
    g.player_id,
    g.season,
    sum({stat_expr('g', stat)}) as value,
    array_agg(distinct g.team order by g.team) as teams,
    array_agg(g.game_id order by g.game_id) as game_ids
  from player_game_stats g
  where g.season_type = 'POST'
    and g.season between %s and %s
    and {position_sql(template.position_mode, 'g')}
    and {stat_known('g', stat)}
  group by g.player_id, g.season
  having sum({stat_expr('g', stat)}) >= %s
)
select
  player_id,
  count(*)::int as qualifying_count,
  max(value) as best_value,
  array_agg(season order by season)::int[] as qualifying_seasons,
  null::text[] as qualifying_game_ids,
  null::date[] as qualifying_game_dates,
  null::text[] as teams,
  max(season)::smallint as most_recent_season,
  null::text as most_recent_game_id,
  null::date as most_recent_game_date,
  jsonb_build_object(
    'scope', 'playoff_season',
    'qualifying', jsonb_agg(jsonb_build_object(
      'season', season, 'value', value, 'teams', teams, 'game_ids', game_ids
    ) order by season)
  ) as metadata
from postseason
group by player_id
order by best_value desc, player_id
"""


def playoff_career_sql(template: Template) -> str:
    stat = _check_stat(template.statistic)
    return f"""
select
  g.player_id,
  count(*)::int as qualifying_count,
  sum({stat_expr('g', stat)}) as best_value,
  array_agg(distinct g.season order by g.season)::int[] as qualifying_seasons,
  array_agg(g.game_id order by gm.game_date, g.game_id) as qualifying_game_ids,
  array_agg(gm.game_date order by gm.game_date, g.game_id) as qualifying_game_dates,
  array_agg(distinct g.team order by g.team) as teams,
  max(g.season)::smallint as most_recent_season,
  (array_agg(g.game_id order by gm.game_date desc, g.game_id desc))[1] as most_recent_game_id,
  (array_agg(gm.game_date order by gm.game_date desc, g.game_id desc))[1] as most_recent_game_date,
  jsonb_build_object(
    'scope', 'playoff_career',
    'total', sum({stat_expr('g', stat)}),
    'statistic', '{stat}'
  ) as metadata
from player_game_stats g
join games gm using (game_id)
where g.season_type = 'POST'
  and g.season between %s and %s
  and {position_sql(template.position_mode, 'g')}
  and {stat_known('g', stat)}
group by g.player_id
having sum({stat_expr('g', stat)}) >= %s
order by best_value desc, g.player_id
"""

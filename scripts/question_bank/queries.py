"""SQL builders for each question type. Statistic columns are never interpolated
from untrusted input — only from curated Template.statistic values."""
from __future__ import annotations

from templates import DEFENDER_POSITIONS, Template

ALLOWED_STATS = frozenset({
    "receiving_yards", "receptions", "receiving_tds",
    "rushing_yards", "rushing_tds",
    "passing_yards", "passing_tds",
    "def_sacks", "def_interceptions",
})


def _stat(template: Template) -> str:
    if template.statistic not in ALLOWED_STATS:
        raise ValueError(f"Unsupported statistic: {template.statistic}")
    return template.statistic


def position_sql(mode: str, alias: str = "s") -> str:
    col = f"{alias}.position"
    if mode == "WR":
        return f"{col} = 'WR'"
    if mode == "QB":
        return f"{col} = 'QB'"
    if mode == "RB":
        return f"{col} = 'RB'"
    if mode == "rusher":
        return "true"  # any position with the rushing threshold
    if mode == "defender":
        placeholders = ", ".join(f"'{p}'" for p in DEFENDER_POSITIONS)
        return f"{col} in ({placeholders})"
    if mode == "receiver":
        return f"{col} in ('WR', 'TE')"
    if mode == "any":
        return "true"
    raise ValueError(f"Unknown position_mode: {mode}")


def season_answers_sql(template: Template) -> str:
    """Single-season milestones on player_season_stats (combined team totals)."""
    stat = _stat(template)
    return f"""
select
  s.player_id,
  count(*)::int                                          as qualifying_count,
  max(s.{stat})                                          as best_value,
  array_agg(s.season order by s.season)::int[]           as qualifying_seasons,
  null::text[]                                           as qualifying_game_ids,
  null::date[]                                           as qualifying_game_dates,
  array_agg(distinct s.recent_team order by s.recent_team)
    filter (where s.recent_team is not null)             as teams,
  max(s.season)::smallint                                as most_recent_season,
  null::text                                             as most_recent_game_id,
  null::date                                             as most_recent_game_date,
  jsonb_build_object(
    'scope', 'season',
    'statistic', '{stat}',
    'threshold', {float(template.threshold)}
  )                                                      as metadata
from player_season_stats s
where s.season_type = %s
  and s.season between %s and %s
  and {position_sql(template.position_mode, 's')}
  and s.{stat} is not null
  and s.{stat} >= %s
group by s.player_id
order by qualifying_count desc, best_value desc, s.player_id
"""


def team_season_answers_sql(template: Template) -> str:
    """Team-specific season milestones on player_team_season_stats."""
    stat = _stat(template)
    return f"""
select
  ts.player_id,
  count(*)::int                                            as qualifying_count,
  max(ts.{stat})                                           as best_value,
  array_agg(ts.season order by ts.season)::int[]           as qualifying_seasons,
  null::text[]                                             as qualifying_game_ids,
  null::date[]                                             as qualifying_game_dates,
  array_agg(distinct ts.team order by ts.team)             as teams,
  max(ts.season)::smallint                                 as most_recent_season,
  null::text                                               as most_recent_game_id,
  null::date                                               as most_recent_game_date,
  jsonb_build_object(
    'scope', 'team_season',
    'team', max(ts.team),
    'statistic', '{stat}',
    'threshold', {float(template.threshold)}
  )                                                        as metadata
from player_team_season_stats ts
where ts.team = %s
  and ts.season_type = %s
  and ts.season between %s and %s
  and {position_sql(template.position_mode, 'ts')}
  and ts.{stat} is not null
  and ts.{stat} >= %s
group by ts.player_id
order by qualifying_count desc, best_value desc, ts.player_id
"""


def career_answers_sql(template: Template) -> str:
    """Career window sum on player_season_stats (REG only in this bank)."""
    stat = _stat(template)
    return f"""
select
  s.player_id,
  count(*) filter (where s.{stat} is not null)::int        as qualifying_count,
  sum(s.{stat})                                            as best_value,
  array_agg(s.season order by s.season)
    filter (where s.{stat} is not null)::int[]             as qualifying_seasons,
  null::text[]                                             as qualifying_game_ids,
  null::date[]                                             as qualifying_game_dates,
  array_agg(distinct s.recent_team order by s.recent_team)
    filter (where s.recent_team is not null)               as teams,
  max(s.season) filter (where s.{stat} is not null)::smallint as most_recent_season,
  null::text                                               as most_recent_game_id,
  null::date                                               as most_recent_game_date,
  jsonb_build_object(
    'scope', 'career',
    'statistic', '{stat}',
    'threshold', {float(template.threshold)},
    'career_total', sum(s.{stat})
  )                                                        as metadata
from player_season_stats s
where s.season_type = %s
  and s.season between %s and %s
  and {position_sql(template.position_mode, 's')}
group by s.player_id
having sum(s.{stat}) is not null
   and sum(s.{stat}) >= %s
order by best_value desc, s.player_id
"""


def game_answers_sql(template: Template) -> str:
    """Any player with at least one qualifying REG game."""
    stat = _stat(template)
    return f"""
select
  g.player_id,
  count(*)::int                                              as qualifying_count,
  max(g.{stat})                                              as best_value,
  array_agg(distinct g.season order by g.season)::int[]      as qualifying_seasons,
  array_agg(g.game_id order by gm.game_date, g.game_id)      as qualifying_game_ids,
  array_agg(gm.game_date order by gm.game_date, g.game_id)   as qualifying_game_dates,
  array_agg(distinct g.team order by g.team)                 as teams,
  max(g.season)::smallint                                    as most_recent_season,
  (array_agg(g.game_id order by gm.game_date desc, g.game_id desc))[1]
                                                             as most_recent_game_id,
  (array_agg(gm.game_date order by gm.game_date desc, g.game_id desc))[1]
                                                             as most_recent_game_date,
  jsonb_build_object(
    'scope', 'game',
    'statistic', '{stat}',
    'threshold', {float(template.threshold)}
  )                                                          as metadata
from player_game_stats g
join games gm using (game_id)
where g.season_type = %s
  and g.season between %s and %s
  and {position_sql(template.position_mode, 'g')}
  and g.{stat} is not null
  and g.{stat} >= %s
group by g.player_id
order by qualifying_count desc, best_value desc, g.player_id
"""


def recent_performances_sql(template: Template) -> str:
    """Top N most recent qualifying game performances (not yet grouped by player)."""
    stat = _stat(template)
    return f"""
select
  g.player_id,
  g.game_id,
  gm.game_date,
  g.season,
  g.team,
  g.{stat} as value
from player_game_stats g
join games gm using (game_id)
where g.season_type = %s
  and g.season between %s and %s
  and {position_sql(template.position_mode, 'g')}
  and g.{stat} is not null
  and g.{stat} >= %s
order by gm.game_date desc, g.game_id desc, g.player_id
limit %s
"""


def recent_answers_from_performances(rows: list[tuple]) -> list[dict]:
    """Collapse performance rows into one answer dict per player_id.

    rows: (player_id, game_id, game_date, season, team, value) newest-first.
    A player may occupy multiple slots; answer set is deduped by player_id.
    """
    by_player: dict[str, dict] = {}
    order: list[str] = []
    for player_id, game_id, game_date, season, team, value in rows:
        if player_id not in by_player:
            order.append(player_id)
            by_player[player_id] = {
                "player_id": player_id,
                "qualifying_count": 0,
                "best_value": None,
                "qualifying_seasons": [],
                "qualifying_game_ids": [],
                "qualifying_game_dates": [],
                "teams": [],
                "most_recent_season": season,
                "most_recent_game_id": game_id,
                "most_recent_game_date": game_date,
                "metadata": {"scope": "recent_game", "performance_slots": 0},
            }
        a = by_player[player_id]
        a["qualifying_count"] += 1
        a["metadata"]["performance_slots"] += 1
        a["qualifying_game_ids"].append(game_id)
        a["qualifying_game_dates"].append(game_date)
        if season not in a["qualifying_seasons"]:
            a["qualifying_seasons"].append(season)
        if team and team not in a["teams"]:
            a["teams"].append(team)
        if a["best_value"] is None or (value is not None and value > a["best_value"]):
            a["best_value"] = value
    return [by_player[pid] for pid in order]


def question_id_for(template: Template, team_abbr: str | None = None, season: int | None = None) -> str:
    qid = template.template_id
    if template.expand_teams:
        if not team_abbr:
            raise ValueError("team_abbr required for expand_teams templates")
        qid = f"{qid}__{team_abbr}"
    if template.seasons:
        if season is None:
            raise ValueError("season required for season-expanded templates")
        qid = f"{qid}__{season}"
    return qid

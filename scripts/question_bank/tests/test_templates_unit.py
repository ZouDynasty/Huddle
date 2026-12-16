"""Unit tests that do not need a database."""
from queries import ALLOWED_STATS, game_answers_sql, position_sql, question_id_for, recent_answers_from_performances, season_answers_sql
from queries_ext import EXTRA_STATS
from templates import DEFENDER_POSITIONS, curated_templates


def test_curated_templates_cover_all_five_types():
    types = {t.question_type for t in curated_templates()}
    assert {"season", "team_season", "career", "game", "recent_game"} <= types
    assert {
        "combined_season", "combined_game", "season_rank", "career_rank",
        "specific_season", "repeated", "consecutive", "team_count", "team_pair",
        "playoff_game", "playoff_season", "super_bowl",
    } <= types


def test_thresholds_are_fixed_and_stats_are_allowlisted():
    for t in curated_templates():
        assert t.statistic in EXTRA_STATS
        assert t.threshold > 0
        assert "{threshold" not in t.prompt_template  # no dynamic bars in prompts


def test_team_templates_expand_and_recent_has_limit():
    team = [t for t in curated_templates() if t.question_type == "team_season"]
    assert team and all(t.expand_teams for t in team)
    recent = [t for t in curated_templates() if t.question_type == "recent_game"]
    assert recent and all(t.recent_limit == 20 for t in recent)


def test_career_prompts_disclose_coverage_window():
    for t in curated_templates():
        if t.question_type != "career":
            continue
        assert "2000" in t.prompt_template and "2025" in t.prompt_template
        assert "not a complete all-time" in t.prompt_template.lower() or "all-time" in t.prompt_template


def test_question_id_for_team_expansion():
    t = next(x for x in curated_templates() if x.expand_teams)
    assert question_id_for(t, "PIT") == f"{t.template_id}__PIT"


def test_question_id_includes_curated_season():
    t = next(x for x in curated_templates() if x.template_id == "specific_season__wr_rec_yds_1000")
    assert 2015 in t.seasons
    assert question_id_for(t, season=2015) == "specific_season__wr_rec_yds_1000__2015"


def test_combined_sql_requires_same_row():
    from queries_ext import combined_season_sql
    t = next(x for x in curated_templates() if x.template_id == "combined_season__wr_1000_yds_10_td")
    sql = combined_season_sql(t)
    assert "receiving_yards >= 1000" in sql
    assert "receiving_tds >= 10" in sql
    assert " and " in sql


def test_consecutive_sql_uses_season_islands():
    from queries_ext import consecutive_sql
    t = next(x for x in curated_templates() if x.question_type == "consecutive")
    sql = consecutive_sql(t)
    assert "row_number()" in sql
    assert "season - row_number()" in sql


def test_rank_templates_document_tie_policy():
    ranks = [t for t in curated_templates() if t.rank_n]
    assert ranks
    for t in ranks:
        assert "RANK()" in (t.definition()["rank_policy"] or "")
        assert t.rank_n in (10, 20)


def test_position_sql_modes():
    assert "WR" in position_sql("WR")
    assert "QB" in position_sql("QB")
    assert position_sql("rusher") == "true"
    assert "TE" in position_sql("receiver")
    for p in ("DE", "CB", "LB"):
        assert f"'{p}'" in position_sql("defender")
    assert len(DEFENDER_POSITIONS) >= 10


def test_season_sql_rejects_null_as_zero_and_uses_reg_table():
    t = next(x for x in curated_templates() if x.template_id == "season__wr_rec_yds_1500")
    sql = season_answers_sql(t)
    assert "player_season_stats" in sql
    assert f"{t.statistic} is not null" in sql
    assert ">= %s" in sql


def test_game_sql_joins_games_for_dates():
    t = next(x for x in curated_templates() if x.question_type == "game")
    sql = game_answers_sql(t)
    assert "player_game_stats" in sql
    assert "join games" in sql.lower()


def test_recent_answers_dedupe_players_but_keep_multiple_slots():
    from datetime import date

    rows = [
        ("p1", "g3", date(2024, 12, 1), 2024, "KC", 220),
        ("p2", "g2", date(2024, 11, 1), 2024, "DAL", 210),
        ("p1", "g1", date(2024, 10, 1), 2024, "KC", 205),
    ]
    answers = recent_answers_from_performances(rows)
    assert [a["player_id"] for a in answers] == ["p1", "p2"]
    assert answers[0]["qualifying_count"] == 2
    assert answers[0]["qualifying_game_ids"] == ["g3", "g1"]
    assert answers[0]["best_value"] == 220
    assert answers[1]["qualifying_count"] == 1

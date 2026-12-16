"""Ranking unit tests. Wikimedia is mocked; nothing here needs a database."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from association import score_association
from components import QUESTION_TYPES
from config import ConfigError, load_config
from httpclient import WikiError, WikimediaSession, user_agent
from identity import (
    Identity,
    ItemProfile,
    PfrHit,
    PlayerIdentityInput,
    keep_resolved,
    parse_profiles,
    parse_search,
    parse_sparql_pfr,
    resolve_players,
)
from mathutil import log1p_normalize, median, obviousness, rarity
from names import names_match, pfr_for_wikidata
from pageviews import PageviewCache, PageviewSeries, complete_month_window, fetch_pageviews, parse_pageviews
from popularity import Popularity, popularity_for
from report import format_question
from score import AnswerInput, DuplicateAnswer, rank_answers, tier_for

ROOT = Path(__file__).resolve().parents[3]
MIGRATION = ROOT / "database" / "migrations" / "004_ranking.sql"


class Clock:
    def __init__(self):
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_shipped_config_uses_the_requested_weights():
    cfg = load_config()
    assert cfg.version == "v1"
    assert cfg.popularity_weight == pytest.approx(0.60)
    assert cfg.association_weight == pytest.approx(0.40)
    assert cfg.touchdown_manual_only is True
    assert cfg.llm_enabled is False
    assert set(cfg.association) == set(QUESTION_TYPES)


def test_config_rejects_weights_that_do_not_sum_to_one(tmp_path: Path):
    text = (ROOT / "scripts" / "question_bank" / "ranking.toml").read_text()
    broken = text.replace("popularity = 0.60", "popularity = 0.50", 1)
    path = tmp_path / "ranking.toml"
    path.write_text(broken)
    with pytest.raises(ConfigError):
        load_config(path)


def test_obviousness_and_rarity_follow_configured_weights():
    cfg = load_config()
    score = obviousness(1, 0, cfg.popularity_weight, cfg.association_weight)
    assert score == pytest.approx(0.60)
    assert rarity(score) == pytest.approx(40)


def test_tier_boundaries_are_lower_inclusive_except_the_open_upper_edge():
    cfg = load_config()
    hail, deep, slant = (cfg.tier_max[name] for name in ("hail_mary", "deep_shot", "slant"))
    assert tier_for(0, cfg) == ("hail_mary", cfg.yards["hail_mary"])
    assert tier_for(hail - 0.0001, cfg)[0] == "hail_mary"
    assert tier_for(hail, cfg)[0] == "deep_shot"
    assert tier_for(deep, cfg)[0] == "slant"
    assert tier_for(slant, cfg)[0] == "checkdown"
    assert tier_for(1, cfg) == ("checkdown", cfg.yards["checkdown"])


def test_complete_months_exclude_the_current_month():
    window = complete_month_window(date(2026, 12, 15), 60)
    assert window.start == date(2021, 12, 1)
    assert window.end == date(2026, 11, 1)


def test_median_and_log_normalization():
    assert median([10, 1, 5]) == 5
    assert median([1, 3]) == 2
    logged, score = log1p_normalize(200, 200, 400000)
    assert logged > 0
    assert score == pytest.approx(0)
    assert log1p_normalize(400000, 200, 400000)[1] == pytest.approx(1)


def test_pageview_parser_does_not_fill_missing_months_with_zero():
    payload = {"items": [
        {"timestamp": "2024010100", "views": 10},
        {"timestamp": "2024030100", "views": 30},
    ]}
    months = parse_pageviews(payload)
    assert months == {"2024-01": 10, "2024-03": 30}
    assert median(list(months.values())) == 20


def test_request_throttling_retry_and_user_agent():
    clock = Clock()
    calls = {"n": 0}

    def transport(method, url, headers, body):
        calls["n"] += 1
        assert headers["User-Agent"] == user_agent("ada@example.test")
        if calls["n"] == 1:
            return 429, {"retry-after": "0"}, b""
        if calls["n"] == 2:
            return 503, {}, b""
        return 200, {}, json.dumps({"ok": True}).encode()

    session = WikimediaSession(
        "ada@example.test", 1.0, max_retries=5, transport=transport,
        clock=clock, sleep=clock.sleep, backoff=lambda _attempt: 0,
    )
    assert session.request_json("GET", "https://example.test/views")["ok"] is True
    assert calls["n"] == 3
    assert clock.slept[0] == 0 or clock.slept  # retry-after and backoff are zero; the throttle still waits


def test_not_found_is_not_retried():
    calls = {"n": 0}

    def transport(method, url, headers, body):
        calls["n"] += 1
        return 404, {}, b""

    session = WikimediaSession("ada@example.test", 1000, 5, transport=transport, clock=Clock(), sleep=Clock().sleep)
    with pytest.raises(WikiError) as caught:
        session.request_json("GET", "https://example.test/missing")
    assert caught.value.status == 404
    assert calls["n"] == 1


def test_pageview_cache_skips_a_second_fetch(tmp_path: Path):
    cfg = load_config()
    calls = {"n": 0}

    def transport(method, url, headers, body):
        calls["n"] += 1
        body = {"items": [{"timestamp": "2024010100", "views": 12}]}
        return 200, {}, json.dumps(body).encode()

    session = WikimediaSession("ada@example.test", 1000, 1, transport=transport, clock=Clock(), sleep=lambda _s: None)
    cache = PageviewCache(tmp_path)
    window = complete_month_window(date(2026, 12, 15), 60)
    first = fetch_pageviews(session, cfg, "Patrick Mahomes", window, cache)
    second = fetch_pageviews(session, cfg, "Patrick Mahomes", window, cache)
    assert calls["n"] == 1
    assert first.months == second.months
    assert "2024-01" in first.months


def test_pfr_ids_gain_the_wikidata_directory_letter():
    assert pfr_for_wikidata("MahoPa00") == "M/MahoPa00"
    assert pfr_for_wikidata("M/MahoPa00") == "M/MahoPa00"


def test_suffix_does_not_make_a_different_name():
    suffixes = load_config().suffixes
    assert names_match("Jerry Rice Jr.", "Jerry Rice", suffixes)
    assert not names_match("Robert Griffin", "Robert Smith", suffixes)


def test_pfr_match_disambiguation_and_duplicate_articles():
    cfg = load_config()
    payload = {"results": {"bindings": [
        {"pfr": {"value": "M/MahoPa00"}, "item": {"value": "http://www.wikidata.org/entity/Q1"}, "article": {"value": "Patrick Mahomes"}},
        {"pfr": {"value": "SmitJo00"}, "item": {"value": "http://www.wikidata.org/entity/Q2"}, "article": {"value": "John Smith"}},
        {"pfr": {"value": "SmitJo00"}, "item": {"value": "http://www.wikidata.org/entity/Q3"}, "article": {"value": "John Smith (disambiguation)"}},
    ]}}
    hits = parse_sparql_pfr(payload, cfg.disambiguation_item)
    assert {(hit.pfr, hit.qid, hit.disambiguation) for hit in hits} >= {("M/MahoPa00", "Q1", False)}

    class Lookup:
        def lookup_pfr(self, pfr_ids):
            return [
                PfrHit("M/MahoPa00", "Q1", "Patrick Mahomes", False),
                PfrHit("R/RiceJe00", "Q9", "Jerry Rice", False),
                PfrHit("A/AaaaXx00", "Q8", "Shared Article", False),
                PfrHit("B/BbbbYy00", "Q7", "Shared Article", False),
            ]

        def search(self, name):
            return []

        def profiles(self, qids):
            return []

    players = [
        PlayerIdentityInput("p1", "Patrick Mahomes", date(1995, 9, 17), "MahoPa00"),
        PlayerIdentityInput("p2", "Jerry Rice", date(1962, 10, 13), "RiceJe00"),
        PlayerIdentityInput("p3", "Same One", date(1990, 1, 1), "AaaaXx00"),
        PlayerIdentityInput("p4", "Same Two", date(1991, 1, 1), "BbbbYy00"),
        PlayerIdentityInput("p5", "Nobody Known", None, None),
    ]
    # The fake returns every hit for every chunk; filter inside a tighter fake.
    class Filtering(Lookup):
        def lookup_pfr(self, pfr_ids):
            return [hit for hit in Lookup.lookup_pfr(self, pfr_ids) if hit.pfr in pfr_ids]

    found = {item.player_id: item for item in resolve_players(players, Filtering(), cfg)}
    assert found["p1"].status == "verified" and found["p1"].wikipedia_title == "Patrick Mahomes"
    assert found["p2"].method == "pfr"
    assert found["p3"].status == "ambiguous" and found["p3"].wikipedia_title is None
    assert found["p4"].status == "ambiguous"
    assert found["p5"].status == "ambiguous"
    assert found["p5"].method == "insufficient_context"


def test_biography_requires_day_precision_and_the_same_birth_date():
    cfg = load_config()
    player = PlayerIdentityInput("p", "Jerry Rice Jr.", date(1962, 10, 13), None)

    class Lookup:
        def lookup_pfr(self, pfr_ids):
            return []

        def search(self, name):
            return ["Q9", "Q10"]

        def profiles(self, qids):
            return [
                ItemProfile("Q9", "Jerry Rice", (), date(1962, 10, 13), 11, True, "Jerry Rice", False),
                ItemProfile("Q10", "Jerry Rice", (), date(1962, 10, 13), 9, True, "Jerry Rice (other)", False),
            ]

    found = resolve_players([player], Lookup(), cfg)[0]
    assert found.status == "verified"
    assert found.wikipedia_title == "Jerry Rice"
    assert found.method == "biography"


def test_search_and_profile_parsers():
    assert parse_search({"search": [{"id": "Q1"}, {"id": "nope"}]}) == ["Q1"]
    payload = {"results": {"bindings": [
        {
            "item": {"value": "http://www.wikidata.org/entity/Q1"},
            "itemLabel": {"value": "Jerry Rice"},
            "alias": {"value": "Jerry Lee Rice"},
            "birth": {"value": "1962-10-13T00:00:00Z"},
            "precision": {"value": "11"},
            "occupation": {"value": "http://www.wikidata.org/entity/Q19204627"},
            "article": {"value": "Jerry Rice"},
        }
    ]}}
    profile = parse_profiles(payload, "Q19204627", "Q4167410")[0]
    assert profile.football_player and profile.birth == date(1962, 10, 13)


def test_fetch_failure_does_not_erase_a_resolved_identity():
    previous = Identity("p", "verified", wikipedia_title="Jerry Rice", method="pfr", confidence="high")
    failed = Identity("p", "fetch_failed", method="pfr")
    assert keep_resolved(previous, failed).wikipedia_title == "Jerry Rice"
    assert keep_resolved(previous, Identity("p", "no_article", method="pfr")).status == "no_article"


def _answer(player_id: str, name: str, features_answer: dict, question: dict | None = None) -> AnswerInput:
    question = question or {
        "question_id": "season__wr_rec_yds_1500",
        "question_type": "season",
        "prompt": "Name a WR with 1,500+ receiving yards in a single regular season (2000–2025).",
        "statistic": "receiving_yards",
        "threshold": 1500,
        "team_abbr": None,
        "coverage_end": 2025,
        "params": {},
    }
    return AnswerInput(question, {"player_id": player_id, **features_answer}, name)


def _pop(player_id: str, score: float, views: float | None = 1000):
    return Popularity(
        player_id=player_id, score=score, raw_score=score, median_views=views, observed_months=60,
        log_median=None, quality="verified", provisional=False, wikipedia_title=player_id,
        wikidata_id=None, identity_status="verified", identity_method="pfr",
    )


def test_missing_wikipedia_does_not_score_as_zero_popularity():
    cfg = load_config()
    rows = rank_answers([
        _answer("a", "A Player", {"qualifying_count": 1, "best_value": 1500, "metadata": {}}),
    ], {}, cfg)
    assert rows[0].popularity == pytest.approx(cfg.fallback["not_cached"])
    assert rows[0].popularity != 0
    assert rows[0].provisional is True
    assert rows[0].tier != "touchdown"


def test_ranking_keeps_the_eligible_set_and_touchdown_is_manual():
    cfg = load_config()
    question = _answer("a", "Star", {"qualifying_count": 6, "best_value": 2000, "metadata": {}}).question
    rows_in = [
        _answer("a", "Star", {"qualifying_count": 6, "best_value": 2000, "metadata": {}}, question),
        _answer("b", "Deep", {"qualifying_count": 1, "best_value": 1500, "metadata": {}}, question),
    ]
    pops = {"a": _pop("a", 0.95, 300000), "b": _pop("b", 0.05, 50)}
    ranked = rank_answers(rows_in, pops, cfg, {("season__wr_rec_yds_1500", "nobody"): "touchdown"})
    assert {(row.player_id) for row in ranked} == {"a", "b"}
    assert all(row.tier != "touchdown" for row in ranked)
    touched = rank_answers(rows_in, pops, cfg, {("season__wr_rec_yds_1500", "b"): "touchdown"})
    deep = next(row for row in touched if row.player_id == "b")
    assert deep.tier == "touchdown" and deep.yards == 100
    assert deep.formula_tier != "touchdown"
    assert deep.formula_yards != 100
    again = rank_answers(rows_in, pops, cfg, {("season__wr_rec_yds_1500", "b"): "touchdown"})
    assert [(row.player_id, row.yards, row.obviousness) for row in touched] == [
        (row.player_id, row.yards, row.obviousness) for row in again
    ]


def test_duplicate_answer_is_rejected():
    cfg = load_config()
    row = _answer("a", "Star", {"qualifying_count": 1, "best_value": 1600, "metadata": {}})
    with pytest.raises(DuplicateAnswer):
        rank_answers([row, row], {"a": _pop("a", 0.5)}, cfg)


def test_more_qualifying_seasons_are_more_associated():
    cfg = load_config()
    once = score_association("season", {"statistic": "receiving_yards", "threshold": 1500, "qualifying_count": 1, "best_value": 1500}, cfg)
    often = score_association("season", {"statistic": "receiving_yards", "threshold": 1500, "qualifying_count": 6, "best_value": 1900}, cfg)
    assert often.score > once.score
    assert not often.provisional


def test_every_question_type_has_a_bounded_association_score():
    cfg = load_config()
    features = {
        "statistic": "receiving_yards", "threshold": 1500, "qualifying_count": 3, "best_value": 1800,
        "team_abbr": "PIT", "seasons_with_team": 6, "career_seasons": 10,
        "performance_slots": 2, "most_recent_season": 2024, "coverage_end": 2025,
        "qualifying": [{"stats": {"receiving_yards": 1600, "receiving_tds": 12}}],
        "conditions": [
            {"statistic": "receiving_yards", "threshold": 1500},
            {"statistic": "receiving_tds", "threshold": 10},
        ],
        "rank": 2, "required_seasons": 2, "longest_streak": 4, "required_streak": 2,
        "qualifying_streaks": 1,
        "seasons_by_team": {"PIT": [2020, 2021, 2022], "KC": [2023, 2024, 2025]},
        "franchises": ["PIT", "KC"], "rounds": ["DIV", "SB"],
    }
    for qtype in QUESTION_TYPES:
        scored = score_association(qtype, features, cfg)
        assert 0 <= scored.score <= 1, qtype
        assert scored.provisional is False, (qtype, scored.reason)
        assert scored.evidence


def test_team_pair_short_stint_is_less_associated_than_two_real_stints():
    cfg = load_config()
    brief = score_association("team_pair", {
        "franchises": ["NE", "TB"], "career_seasons": 16,
        "seasons_by_team": {"NE": list(range(2001, 2020)), "TB": [2020]},
    }, cfg)
    both = score_association("team_pair", {
        "franchises": ["NE", "TB"], "career_seasons": 8,
        "seasons_by_team": {"NE": [2016, 2017, 2018, 2019], "TB": [2020, 2021, 2022, 2023]},
    }, cfg)
    assert both.score > brief.score


def test_rank_one_is_more_associated_than_rank_ten():
    cfg = load_config()
    first = score_association("career_rank", {"rank": 1, "best_value": 80000}, cfg)
    tenth = score_association("career_rank", {"rank": 10, "best_value": 45000}, cfg)
    assert first.score > tenth.score


def test_missing_association_inputs_use_the_fallback():
    cfg = load_config()
    scored = score_association("recent_game", {}, cfg)
    assert scored.provisional is True
    assert scored.score == pytest.approx(cfg.association_fallback)


def test_short_pageview_history_uses_the_conservative_fallback():
    cfg = load_config()
    identity = Identity("p", "verified", wikipedia_title="Some Player", method="pfr", confidence="high")
    series = PageviewSeries("Some Player", "ok", {f"2024-{month:02d}": 5 for month in range(1, 6)})
    scored = popularity_for(identity, series, cfg, cfg.anchors)
    assert scored.quality == "limited_history"
    assert scored.score == pytest.approx(cfg.fallback["insufficient_history"])
    assert scored.median_views == 5


def test_migration_versions_rankings_and_does_not_publish_them():
    sql = MIGRATION.read_text()
    assert "primary key (question_id, player_id, scoring_version)" in sql
    assert "references question_answers (question_id, player_id)" in sql
    assert "revoke all on table" in sql
    assert "create table if not exists ranking_adjustments" in sql
    assert "anon" in sql


def test_question_report_uses_the_row_values():
    cfg = load_config()
    ranked = rank_answers([
        _answer("a", "Star Player", {"qualifying_count": 4, "best_value": 1800, "metadata": {}}),
    ], {"a": _pop("a", 0.8, 12000)}, cfg)
    text = format_question(ranked, cfg)
    assert "Star Player" in text
    assert "QUESTION:" in text
    assert "12,000" in text

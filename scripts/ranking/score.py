"""Combine popularity and association into a versioned rarity row.

Touchdown yards come only from an explicit override. The formula score is kept
beside the effective tier so a later adjustment does not erase the baseline.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from association import score_association
from config import Anchors, RankingConfig
from features import build_features, json_safe
from mathutil import obviousness, rarity
from popularity import Popularity


@dataclass(frozen=True)
class AnswerInput:
    question: dict
    answer: dict
    player_name: str
    career: dict | None = None


@dataclass
class RankingRow:
    question_id: str
    player_id: str
    player_name: str
    prompt: str
    question_type: str
    popularity: float
    association: float
    obviousness: float
    rarity: float
    tier: str
    yards: int
    formula_obviousness: float
    formula_rarity: float
    formula_tier: str
    formula_yards: int
    override_kind: str | None
    quality: str
    provisional: bool
    median_views: float | None
    evidence: str
    metadata: dict = field(default_factory=dict)


class DuplicateAnswer(ValueError):
    pass


def tier_for(obvious: float, cfg: RankingConfig) -> tuple[str, int]:
    if obvious < cfg.tier_max["hail_mary"]:
        name = "hail_mary"
    elif obvious < cfg.tier_max["deep_shot"]:
        name = "deep_shot"
    elif obvious < cfg.tier_max["slant"]:
        name = "slant"
    else:
        name = "checkdown"
    return name, cfg.yards[name]


def rank_answers(
    rows: list[AnswerInput],
    popularity_by_player: dict[str, Popularity],
    cfg: RankingConfig,
    overrides: dict[tuple[str, str], str] | None = None,
    anchors: Anchors | None = None,
) -> list[RankingRow]:
    overrides = overrides or {}
    anchors = anchors or cfg.anchors
    seen: set[tuple[str, str]] = set()
    ranked: list[RankingRow] = []
    input_pairs = {(row.question["question_id"], row.answer["player_id"]) for row in rows}
    for row in rows:
        question_id = row.question["question_id"]
        player_id = row.answer["player_id"]
        key = (question_id, player_id)
        if key in seen:
            raise DuplicateAnswer(f"{question_id} {player_id} appears twice")
        seen.add(key)
        features = build_features(row.question, row.answer, row.career)
        associated = score_association(row.question["question_type"], features, cfg)
        pop = popularity_by_player.get(player_id)
        if pop is None:
            pop = Popularity(
                player_id=player_id, score=cfg.fallback["not_cached"], raw_score=None,
                median_views=None, observed_months=0, log_median=None, quality="not_cached",
                provisional=True, wikipedia_title=None, wikidata_id=None,
                identity_status="not_cached", identity_method="unresolved",
            )
        formula_obvious = obviousness(pop.score, associated.score, cfg.popularity_weight, cfg.association_weight)
        formula_rare = rarity(formula_obvious)
        formula_tier, formula_yards = tier_for(formula_obvious, cfg)
        override = overrides.get(key)
        if override == "touchdown":
            tier, yards = "touchdown", cfg.yards["touchdown"]
        else:
            tier, yards = formula_tier, formula_yards
            override = None
        provisional = pop.provisional or associated.provisional
        ranked.append(RankingRow(
            question_id=question_id,
            player_id=player_id,
            player_name=row.player_name,
            prompt=row.question.get("prompt") or "",
            question_type=row.question["question_type"],
            popularity=pop.score,
            association=associated.score,
            obviousness=formula_obvious,
            rarity=formula_rare,
            tier=tier,
            yards=yards,
            formula_obviousness=formula_obvious,
            formula_rarity=formula_rare,
            formula_tier=formula_tier,
            formula_yards=formula_yards,
            override_kind=override,
            quality=pop.quality,
            provisional=provisional,
            median_views=pop.median_views,
            evidence=associated.evidence,
            metadata=json_safe({
                "components": associated.components,
                "association_reason": associated.reason,
                "popularity_quality": pop.quality,
                "identity_status": pop.identity_status,
                "identity_method": pop.identity_method,
                "wikipedia_title": pop.wikipedia_title,
                "observed_months": pop.observed_months,
                "log_median": pop.log_median,
                "anchor_low": anchors.low_monthly_views,
                "anchor_high": anchors.high_monthly_views,
                "anchor_source": anchors.source,
                "scoring_version": cfg.version,
                "llm_adjustment": None,
            }),
        ))
    if { (row.question_id, row.player_id) for row in ranked } != input_pairs:
        raise RuntimeError("ranking changed the eligible player set")
    ignored = [key for key in overrides if key not in input_pairs]
    if ignored:
        for row in ranked:
            row.metadata.setdefault("ignored_override_keys", [])
        # The ignored keys are not attached to a row. Callers log them.
        ranked_meta_note = ignored
        if ranked:
            ranked[0].metadata["ignored_overrides"] = [list(key) for key in ranked_meta_note]
    return ranked

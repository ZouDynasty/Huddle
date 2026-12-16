"""Map a Huddle player to one English Wikipedia article, or flag the player for review."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode

from config import RankingConfig
from httpclient import WikiError, WikimediaSession
from names import names_match, pfr_for_wikidata

PFR_RE = re.compile(r"^[A-Za-z0-9./-]+$")
QID_RE = re.compile(r"^Q[0-9]+$")
TERMINAL = {"verified", "no_article", "ambiguous"}


@dataclass(frozen=True)
class PlayerIdentityInput:
    player_id: str
    display_name: str
    birth_date: date | None
    pfr_id: str | None


@dataclass
class Identity:
    player_id: str
    status: str
    wikipedia_title: str | None = None
    wikidata_id: str | None = None
    external_source: str | None = None
    external_id: str | None = None
    confidence: str = "unresolved"
    method: str = "unresolved"
    detail: dict = field(default_factory=dict)

    def as_cache(self) -> dict:
        payload = dict(self.__dict__)
        payload["detail"] = dict(self.detail)
        return payload

    @classmethod
    def from_cache(cls, payload: dict) -> Identity:
        known = {k: payload[k] for k in (
            "player_id", "status", "wikipedia_title", "wikidata_id",
            "external_source", "external_id", "confidence", "method",
        ) if k in payload}
        item = cls(**known)
        item.detail = dict(payload.get("detail") or {})
        return item


@dataclass(frozen=True)
class PfrHit:
    pfr: str
    qid: str
    title: str | None
    disambiguation: bool


@dataclass(frozen=True)
class ItemProfile:
    qid: str
    label: str
    aliases: tuple[str, ...]
    birth: date | None
    birth_precision: int | None
    football_player: bool
    title: str | None
    disambiguation: bool


class Lookup:
    def lookup_pfr(self, pfr_ids: list[str]) -> list[PfrHit]:
        raise NotImplementedError

    def search(self, name: str) -> list[str]:
        raise NotImplementedError

    def profiles(self, qids: list[str]) -> list[ItemProfile]:
        raise NotImplementedError


def _qid(uri: str) -> str:
    return uri.rstrip("/").rsplit("/", 1)[-1]


def parse_sparql_pfr(payload: dict, disambiguation_qid: str) -> list[PfrHit]:
    grouped: dict[tuple[str, str], dict] = {}
    for row in payload.get("results", {}).get("bindings", []):
        pfr = row.get("pfr", {}).get("value")
        item = row.get("item", {}).get("value")
        if not pfr or not item:
            continue
        qid = _qid(item)
        slot = grouped.setdefault((pfr, qid), {"title": None, "disambiguation": False})
        title = row.get("article", {}).get("value") or None
        if title:
            slot["title"] = title
        instance = row.get("instance", {}).get("value", "")
        if instance.endswith(disambiguation_qid) or (title or "").endswith("(disambiguation)"):
            slot["disambiguation"] = True
    return [
        PfrHit(pfr=pfr, qid=qid, title=slot["title"], disambiguation=slot["disambiguation"])
        for (pfr, qid), slot in grouped.items()
    ]


def parse_search(payload: dict) -> list[str]:
    found = []
    for row in payload.get("search", []):
        qid = row.get("id")
        if isinstance(qid, str) and QID_RE.match(qid):
            found.append(qid)
    return found


def _birth(literal: str | None) -> date | None:
    if not literal:
        return None
    try:
        return datetime.fromisoformat(literal.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def parse_profiles(payload: dict, occupation_qid: str, disambiguation_qid: str) -> list[ItemProfile]:
    grouped: dict[str, dict] = {}
    for row in payload.get("results", {}).get("bindings", []):
        item = row.get("item", {}).get("value")
        if not item:
            continue
        qid = _qid(item)
        slot = grouped.setdefault(qid, {
            "label": row.get("itemLabel", {}).get("value", ""),
            "aliases": set(),
            "birth": None,
            "precision": None,
            "football": False,
            "title": None,
            "disambiguation": False,
        })
        alias = row.get("alias", {}).get("value")
        if alias:
            slot["aliases"].add(alias)
        if row.get("birth", {}).get("value"):
            slot["birth"] = _birth(row["birth"]["value"])
        if row.get("precision", {}).get("value"):
            slot["precision"] = int(float(row["precision"]["value"]))
        occupation = row.get("occupation", {}).get("value", "")
        if occupation.endswith(occupation_qid):
            slot["football"] = True
        if row.get("article", {}).get("value"):
            slot["title"] = row["article"]["value"]
        instance = row.get("instance", {}).get("value", "")
        if instance.endswith(disambiguation_qid):
            slot["disambiguation"] = True
    return [
        ItemProfile(
            qid=qid,
            label=slot["label"],
            aliases=tuple(sorted(slot["aliases"])),
            birth=slot["birth"],
            birth_precision=slot["precision"],
            football_player=slot["football"],
            title=slot["title"],
            disambiguation=slot["disambiguation"],
        )
        for qid, slot in grouped.items()
    ]


class HttpLookup(Lookup):
    def __init__(self, session: WikimediaSession, cfg: RankingConfig):
        self.session = session
        self.cfg = cfg

    def lookup_pfr(self, pfr_ids: list[str]) -> list[PfrHit]:
        safe = [pfr for pfr in pfr_ids if PFR_RE.match(pfr)]
        if not safe:
            return []
        values = " ".join(f'"{pfr}"' for pfr in safe)
        query = f"""
SELECT ?item ?pfr ?article ?instance WHERE {{
  VALUES ?pfr {{ {values} }}
  ?item wdt:{self.cfg.pfr_property} ?pfr .
  OPTIONAL {{
    ?articleSchema schema:about ?item ;
                    schema:isPartOf <https://en.wikipedia.org/> ;
                    schema:name ?article .
  }}
  OPTIONAL {{ ?item wdt:P31 ?instance . }}
}}
"""
        payload = self.session.request_json(
            "POST", self.cfg.sparql_endpoint,
            body=urlencode({"query": query}).encode(),
            accept="application/sparql-results+json",
        )
        return parse_sparql_pfr(payload, self.cfg.disambiguation_item)

    def search(self, name: str) -> list[str]:
        params = urlencode({
            "action": "wbsearchentities",
            "search": name,
            "language": "en",
            "format": "json",
            "type": "item",
            "limit": str(self.cfg.search_limit),
        })
        payload = self.session.request_json("GET", f"{self.cfg.search_endpoint}?{params}")
        return parse_search(payload)

    def profiles(self, qids: list[str]) -> list[ItemProfile]:
        safe = [qid for qid in qids if QID_RE.match(qid)]
        if not safe:
            return []
        values = " ".join(f"wd:{qid}" for qid in safe)
        query = f"""
SELECT ?item ?itemLabel ?alias ?birth ?precision ?occupation ?article ?instance WHERE {{
  VALUES ?item {{ {values} }}
  OPTIONAL {{ ?item skos:altLabel ?alias . FILTER (LANG(?alias) = "en") }}
  OPTIONAL {{
    ?item p:P569 ?birthStmt .
    ?birthStmt ps:P569 ?birth .
    ?birthStmt psv:P569 ?birthNode .
    ?birthNode wikibase:timePrecision ?precision .
  }}
  OPTIONAL {{ ?item wdt:P106 ?occupation . }}
  OPTIONAL {{ ?item wdt:P31 ?instance . }}
  OPTIONAL {{
    ?articleSchema schema:about ?item ;
                    schema:isPartOf <https://en.wikipedia.org/> ;
                    schema:name ?article .
  }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en" . }}
}}
"""
        payload = self.session.request_json(
            "POST", self.cfg.sparql_endpoint,
            body=urlencode({"query": query}).encode(),
            accept="application/sparql-results+json",
        )
        return parse_profiles(payload, self.cfg.football_occupation, self.cfg.disambiguation_item)


def _verified(player: PlayerIdentityInput, qid: str, title: str, method: str, confidence: str, external: str | None) -> Identity:
    if title.endswith("(disambiguation)"):
        return Identity(
            player_id=player.player_id, status="ambiguous", wikidata_id=qid,
            method=method, confidence="unresolved", detail={"rejected_title": title, "reason": "disambiguation"},
        )
    return Identity(
        player_id=player.player_id,
        status="verified",
        wikipedia_title=title,
        wikidata_id=qid,
        external_source="pfr" if external else None,
        external_id=external,
        confidence=confidence,
        method=method,
    )


def _from_pfr(player: PlayerIdentityInput, hits: list[PfrHit]) -> Identity | None:
    grouped: dict[str, PfrHit] = {}
    for hit in hits:
        grouped[hit.qid] = hit
    if len(grouped) > 1 or any(hit.disambiguation for hit in grouped.values()):
        return Identity(
            player_id=player.player_id,
            status="ambiguous",
            external_source="pfr",
            external_id=player.pfr_id,
            method="pfr",
            confidence="unresolved",
            detail={"candidate_qids": sorted(grouped), "reason": "pfr_conflict_or_disambiguation"},
        )
    if len(grouped) == 1:
        hit = next(iter(grouped.values()))
        if hit.title:
            return _verified(player, hit.qid, hit.title, "pfr", "high", player.pfr_id)
        return Identity(
            player_id=player.player_id, status="no_article", wikidata_id=hit.qid,
            external_source="pfr", external_id=player.pfr_id, method="pfr", confidence="high",
            detail={"reason": "Wikidata item has no English Wikipedia article"},
        )
    return None


def _from_biography(player: PlayerIdentityInput, profiles: list[ItemProfile], suffixes: tuple[str, ...], day_precision: int) -> Identity:
    matches: list[ItemProfile] = []
    for profile in profiles:
        if profile.disambiguation or not profile.football_player or not profile.title:
            continue
        if profile.birth is None or profile.birth_precision is None or profile.birth_precision < day_precision:
            continue
        if player.birth_date is None or profile.birth != player.birth_date:
            continue
        labels = (profile.label, *profile.aliases)
        if any(names_match(player.display_name, label, suffixes) for label in labels if label):
            matches.append(profile)
    unique = {profile.qid: profile for profile in matches}
    if len(unique) == 1:
        profile = next(iter(unique.values()))
        return _verified(player, profile.qid, profile.title or "", "biography", "medium", player.pfr_id)
    if len(unique) > 1:
        return Identity(
            player_id=player.player_id, status="ambiguous", method="biography", confidence="unresolved",
            detail={"candidate_qids": sorted(unique), "reason": "multiple_biographical_matches"},
        )
    if player.birth_date is None:
        return Identity(
            player_id=player.player_id, status="ambiguous", method="insufficient_context",
            confidence="unresolved", detail={"reason": "birth date required before a name can be matched"},
        )
    return Identity(
        player_id=player.player_id, status="no_article", method="biography", confidence="unresolved",
        external_source="pfr" if player.pfr_id else None, external_id=player.pfr_id,
        detail={"reason": "no day-precision football-player article matched the name and birth date"},
    )


def reject_shared_articles(identities: list[Identity]) -> list[Identity]:
    by_title: dict[str, list[Identity]] = {}
    for item in identities:
        if item.status == "verified" and item.wikipedia_title:
            by_title.setdefault(item.wikipedia_title, []).append(item)
    for title, group in by_title.items():
        if len(group) < 2:
            continue
        ids = [item.player_id for item in group]
        for item in group:
            item.status = "ambiguous"
            item.method = "duplicate_article"
            item.confidence = "unresolved"
            item.wikipedia_title = None
            item.detail = {**item.detail, "rejected_title": title, "conflict_player_ids": ids, "reason": "article claimed by more than one player"}
    return identities


def load_manuals(path: Path) -> dict[str, Identity]:
    """Optional reviewed mappings. Absent file means there are no manual matches."""
    if not path.exists():
        return {}
    with path.open("rb") as handle:
        raw = tomllib.load(handle)
    manuals = {}
    for row in raw.get("players", []):
        player_id = str(row.get("player_id") or "")
        title = str(row.get("wikipedia") or "")
        if not player_id or not title:
            raise ValueError(f"identity override for {player_id or '?'} needs player_id and wikipedia")
        manuals[player_id] = Identity(
            player_id=player_id,
            status="verified",
            wikipedia_title=title,
            wikidata_id=row.get("wikidata") or None,
            confidence="high",
            method="manual",
            detail={"source": "identity_overrides.toml"},
        )
    return manuals


def keep_resolved(previous: Identity | None, new: Identity) -> Identity:
    """A transient fetch failure must not erase a resolved identity."""
    if previous is not None and new.status == "fetch_failed" and previous.status in TERMINAL:
        return previous
    return new


def resolve_players(players: list[PlayerIdentityInput], lookup: Lookup, cfg: RankingConfig, manuals: dict[str, Identity] | None = None) -> list[Identity]:
    manuals = manuals or {}
    resolved: dict[str, Identity] = {}
    pending: list[PlayerIdentityInput] = []
    for player in players:
        manual = manuals.get(player.player_id)
        if manual is not None:
            resolved[player.player_id] = manual
        else:
            pending.append(player)

    pfr_players = []
    for player in pending:
        wikidata_pfr = pfr_for_wikidata(player.pfr_id) if player.pfr_id else None
        if wikidata_pfr and PFR_RE.match(wikidata_pfr):
            pfr_players.append((player, wikidata_pfr))
    try:
        for start in range(0, len(pfr_players), cfg.batch_size):
            chunk = pfr_players[start:start + cfg.batch_size]
            found_map: dict[str, list[PfrHit]] = {}
            for hit in lookup.lookup_pfr([pfr for _, pfr in chunk]):
                found_map.setdefault(hit.pfr, []).append(hit)
            for player, wikidata_pfr in chunk:
                found = _from_pfr(player, found_map.get(wikidata_pfr, []))
                if found is not None:
                    resolved[player.player_id] = found
    except WikiError as exc:
        for player, _pfr in pfr_players:
            if player.player_id in resolved:
                continue
            resolved[player.player_id] = Identity(
                player_id=player.player_id, status="fetch_failed", method="pfr",
                confidence="unresolved", external_source="pfr", external_id=player.pfr_id,
                detail={"reason": str(exc)},
            )

    for player in pending:
        current = resolved.get(player.player_id)
        if current is not None and current.status in TERMINAL | {"fetch_failed"}:
            continue
        try:
            qids = lookup.search(player.display_name)
            profiles = lookup.profiles(qids) if qids else []
        except WikiError as exc:
            resolved[player.player_id] = Identity(
                player_id=player.player_id, status="fetch_failed", method="biography",
                confidence="unresolved", detail={"reason": str(exc)},
            )
            continue
        resolved[player.player_id] = _from_biography(player, profiles, cfg.suffixes, cfg.birth_precision_day)

    ordered = [resolved[player.player_id] for player in players]
    return reject_shared_articles(ordered)

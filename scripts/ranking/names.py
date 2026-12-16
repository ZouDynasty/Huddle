"""Player name comparisons used while matching a Wikipedia article."""
from __future__ import annotations

import re
import unicodedata


def normalize_name(value: str, suffixes: tuple[str, ...]) -> list[str]:
    text = unicodedata.normalize("NFD", value)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.lower().replace(".", " ")
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    parts = [part for part in text.split() if part]
    blocked = set(suffixes)
    while len(parts) > 1 and parts[-1] in blocked:
        parts.pop()
    return parts


def names_match(player_name: str, wiki_name: str, suffixes: tuple[str, ...]) -> bool:
    player = normalize_name(player_name, suffixes)
    wiki = normalize_name(wiki_name, suffixes)
    if len(player) < 2 or len(wiki) < 2:
        return False
    if player[-1] != wiki[-1]:
        return False
    return player[0] == wiki[0] and (set(player) <= set(wiki) or set(wiki) <= set(player))


def pfr_for_wikidata(pfr_id: str) -> str | None:
    """nflverse stores BurrJo01; Wikidata P3561 stores B/BurrJo01."""
    text = pfr_id.strip()
    if not text:
        return None
    if "/" in text:
        letter, rest = text.split("/", 1)
        if len(letter) == 1 and rest:
            return f"{letter.upper()}/{rest}"
        return None
    return f"{text[0].upper()}/{text}"

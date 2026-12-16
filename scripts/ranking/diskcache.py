"""JSON caches so a rerun does not repeat a finished Wikipedia lookup."""
from __future__ import annotations

import json
from pathlib import Path

from identity import Identity


class IdentityCache:
    def __init__(self, root: Path):
        self.root = root / "identity"

    def _path(self, player_id: str) -> Path:
        safe = player_id.replace("/", "_")
        return self.root / f"{safe}.json"

    def get(self, player_id: str) -> Identity | None:
        path = self._path(player_id)
        if not path.exists():
            return None
        return Identity.from_cache(json.loads(path.read_text()))

    def put(self, identity: Identity) -> None:
        path = self._path(identity.player_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(identity.as_cache(), indent=2, sort_keys=True))

"""Database connection helpers. The password only ever comes from DATABASE_URL."""
from __future__ import annotations

import os
import re
from urllib.parse import urlsplit

import psycopg
from common import REPO_ROOT
from dotenv import load_dotenv

TABLES = [
    "teams",
    "players",
    "player_external_ids",
    "games",
    "player_game_stats",
    "player_season_stats",
    "player_team_season_stats",
    "player_team_seasons",
    "data_coverage",
]


def get_database_url() -> str:
    load_dotenv(REPO_ROOT / ".env")  # a real environment variable wins over .env
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise SystemExit(
            "DATABASE_URL is not set.\n"
            "  1. cp .env.example .env\n"
            "  2. paste your Supabase connection string into .env (see scripts/nfl_data/README.md)\n"
            "Use --dry-run to run the transform without a database."
        )
    if "[YOUR-PASSWORD]" in url or "[YOUR-DATABASE-PASSWORD]" in url or "YOUR_PASSWORD" in url:
        raise SystemExit("DATABASE_URL still contains the password placeholder.")
    # Supabase shows the password as [YOUR-PASSWORD]; the brackets are part of the
    # placeholder, not the password. (A URL parser reads [..] as an IPv6 host.)
    if re.search(r":\[[^\]]*\]@", url):
        raise SystemExit(
            "DATABASE_URL has square brackets around the password.\n"
            "  Remove the [ and ]: postgresql://postgres.<ref>:PASSWORD@host:5432/postgres"
        )
    try:
        _ = urlsplit(url).hostname  # parse check only; never echo the URL itself
    except ValueError:
        raise SystemExit(
            "DATABASE_URL could not be parsed. Percent-encode special characters in the password "
            "(@ -> %40, : -> %3A, / -> %2F, # -> %23, ? -> %3F, [ -> %5B, ] -> %5D, % -> %25)."
        ) from None
    return url


def describe_url(url: str) -> str:
    """host:port/db as user - never includes the password."""
    try:
        p = urlsplit(url)
    except ValueError:
        return "<unparseable DATABASE_URL>"
    return f"{p.hostname}:{p.port or 5432}{p.path} as {p.username}"


def connect(url: str | None = None) -> psycopg.Connection:
    url = url or get_database_url()
    host = urlsplit(url).hostname or ""
    kwargs: dict = {"connect_timeout": 15, "prepare_threshold": None}  # no server-side prepared stmts: pooler-safe
    if host not in ("localhost", "127.0.0.1", "::1") and "sslmode" not in url:
        kwargs["sslmode"] = "require"  # always encrypt traffic to a remote database
    try:
        return psycopg.connect(url, **kwargs)
    except psycopg.OperationalError as e:
        # The message from libpq never contains the password, but keep it short.
        msg = str(e).strip().splitlines()[0]
        hint = ""
        if "Tenant or user not found" in msg:
            hint = "\n  Hint: pooler usernames look like postgres.<project-ref>, not just postgres."
        elif "password authentication failed" in msg:
            hint = "\n  Hint: wrong password (reset it in Supabase: Connect dialog -> Reset database password)."
        elif "Network is unreachable" in msg or "could not translate host" in msg:
            hint = "\n  Hint: the direct connection is IPv6-only on most plans; use the Session pooler string."
        raise SystemExit(f"Could not connect to {describe_url(url)}\n  {msg}{hint}") from None

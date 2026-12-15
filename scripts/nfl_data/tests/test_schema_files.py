"""The SQL migration and the Python stat spec must describe the same columns."""
import re

from common import REPO_ROOT
from stat_columns import STATS

MIGRATION = (REPO_ROOT / "database" / "migrations" / "001_initial_schema.sql").read_text()
QUERIES = (REPO_ROOT / "database" / "queries" / "example_questions.sql").read_text()


def table_block(name: str) -> str:
    m = re.search(rf"create table if not exists {name} \((.*?)\n\);", MIGRATION, re.S)
    assert m, f"table {name} not found in migration"
    return m.group(1)


def test_every_stat_column_exists_with_right_type_in_all_three_stat_tables():
    for table in ("player_game_stats", "player_season_stats", "player_team_season_stats"):
        block = table_block(table)
        for s in STATS:
            assert re.search(rf"^\s+{s.db} {re.escape(s.sql_type)},", block, re.M), f"{table}.{s.db} {s.sql_type}"


def test_all_tables_have_rls_enabled_in_migration():
    for t in ["teams", "players", "player_external_ids", "games", "player_game_stats", "player_season_stats",
              "player_team_season_stats", "player_team_seasons", "data_coverage"]:
        assert f"'{t}'" in MIGRATION.split("enable row level security")[0].split("foreach t in array")[1]


def test_example_queries_cover_the_nine_questions_and_state_their_scope():
    sections = re.split(r"^-- @query\s+", QUERIES, flags=re.M)[1:]
    assert [s.split()[0] for s in sections] == [f"Q{i}" for i in range(1, 10)]
    for s in sections:
        assert "[scope:" in s.splitlines()[0]
        assert "between 2000 and 2025" in s            # limited to the imported window
        assert "group by p.player_id" in s             # one row per canonical player id, not per name

import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "nfl_data"))

# Allow integration tests to pick up DATABASE_URL from the repo .env when unset.
load_dotenv(REPO_ROOT / ".env")

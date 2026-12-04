"""CLI script to initialize the SQLite database and ingest all synthetic fixtures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

# Ensure backend/ is on sys.path when run as a script
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.ingestion.fixtures import load_synthetic_fixtures
from app.store.services import BuildCycleStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize BuildCycle SQLite DB and load synthetic fixtures.")
    parser.add_argument("--db", default=str(BACKEND_ROOT / "data" / "buildcycle.db"), help="SQLite DB path")
    args = parser.parse_args()

    store = BuildCycleStore(args.db)
    try:
        summary = load_synthetic_fixtures(store.conn)
        print(json.dumps(summary, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()

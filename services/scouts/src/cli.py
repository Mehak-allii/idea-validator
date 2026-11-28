"""Scout CLI used by the CronJob: python -m src.cli --source hn
Real fetching (through M5 only) is added in Phase 2."""
import argparse
import json
import sys
from datetime import datetime, timezone


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source", required=True, choices=["hn", "github", "producthunt", "reddit"])
    a = p.parse_args()
    print(json.dumps({"scout": a.source, "status": "stub", "ts": datetime.now(timezone.utc).isoformat()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

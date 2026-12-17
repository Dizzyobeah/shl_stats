"""Load (or refresh) one or more leagues' player and goalie stats into the local database, then print what was stored.

Usage (repo root, with DATABASE_URL set): .venv/bin/python .claude/skills/local-data/scripts/refresh.py sdhl hockeyallsvenskan

Runs Importer.refresh_summaries in this process, so it blocks until done. Closed stages are fetched once and then marked as
loaded; a second run only fetches what is new. A full refresh (tables, games, logos, profiles) is `python importer.py queue <league>`
instead: that only queues it for a running worker."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # the repo root, where importer.py lives

from importer import Importer  # noqa: E402

if __name__ == "__main__":
    leagues = sys.argv[1:]
    if not leagues:
        sys.exit("usage: refresh.py <league> [<league> ...]   e.g. sdhl hockeyallsvenskan")
    importer = Importer.connect()
    for league in leagues:
        print(f"refreshing {league} ...", flush=True)
        importer.refresh_summaries(league)
        print(f"done {league}", flush=True)

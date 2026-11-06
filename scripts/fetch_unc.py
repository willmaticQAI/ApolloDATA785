"""Fetch UNC rosters (men's/women's lacrosse 2024+, football 2025+) into data/unc and data/corpus.

Honors robots.txt Crawl-delay (30s), so a full run takes a few minutes. Cached pages are reused.
Usage: PYTHONPATH=src python scripts/fetch_unc.py [--refresh]
"""
import json
import sys
from pathlib import Path

from apollo.site2api import (PoliteFetcher, parse_roster, parse_schedule, roster_markdown, roster_path,
                             schedule_markdown, schedule_path)

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {"mens-lacrosse": [2024, 2025, 2026, 2027], "womens-lacrosse": [2024, 2025, 2026, 2027],
           "football": [2025, 2026]}
if "--back-to-2022" in sys.argv:  # only the earlier seasons (football 2022-2024, lacrosse 2022-2023)
    TARGETS = {"mens-lacrosse": [2022, 2023], "womens-lacrosse": [2022, 2023], "football": [2022, 2023, 2024]}


def main():
    refresh = "--refresh" in sys.argv
    fetcher = PoliteFetcher(ROOT / "data" / "unc" / "raw")
    (ROOT / "data" / "unc").mkdir(parents=True, exist_ok=True)
    for sport, seasons in TARGETS.items():
        for season in seasons:
            try:
                players = parse_roster(fetcher.get(roster_path(sport, season), refresh))
            except Exception as e:
                print(f"skip {sport} {season}: {e}")
                continue
            if not players:
                print(f"skip {sport} {season}: empty")
                continue
            (ROOT / "data" / "unc" / f"{sport}_{season}_roster.json").write_text(json.dumps(players, indent=1))
            (ROOT / "data" / "corpus" / f"UNC-{sport}-{season}-roster.md").write_text(
                roster_markdown(sport, season, players))
            print(f"{sport} {season}: {len(players)} players", flush=True)
            try:
                games = parse_schedule(fetcher.get(schedule_path(sport, season), refresh), season)
            except Exception as e:
                print(f"skip {sport} {season} schedule: {e}", flush=True)
                continue
            if games:
                (ROOT / "data" / "unc" / f"{sport}_{season}_schedule.json").write_text(json.dumps(games, indent=1))
                (ROOT / "data" / "corpus" / f"UNC-{sport}-{season}-schedule.md").write_text(
                    schedule_markdown(sport, season, games))
                print(f"{sport} {season}: {len(games)} games", flush=True)


if __name__ == "__main__":
    main()

"""Fetch real football data for the added programs (Virginia Union, N.C. A&T) for 2022-2026 from their public athletics sites:
schedule/results, roster, season stats tables, and box score pages (which contain play-by-play). Polite (robots.txt, crawl delay, cache).
Usage: PYTHONPATH=src python scripts/fetch_teams.py [vuu|ncat] [--no-boxscores]"""
import json, re, sys
from pathlib import Path
from apollo.site2api import PoliteFetcher
from apollo import sidearm_classic as sc

ROOT = Path(__file__).resolve().parents[1]
TEAMS = json.loads((ROOT / "data/teams/teams.json").read_text())
SEASONS = [2022, 2023, 2024, 2025, 2026]
args = [a for a in sys.argv[1:] if not a.startswith("--")]
boxes = "--no-boxscores" not in sys.argv


def log(*a):
    print(*a, flush=True)


for key in (args or ["ncat", "vuu"]):
    t = TEAMS[key]
    out = ROOT / t["data_dir"]
    out.mkdir(parents=True, exist_ok=True)
    f = PoliteFetcher(out / "raw", base=t["base"])
    for season in SEASONS:
        games = []
        for path in sc.season_paths("football", season):
            try:
                page = f.get(path)
            except Exception as e:
                log(key, season, "schedule path failed", path, str(e)[:60]); continue
            cand = sc.parse_schedule(page, season)
            tok = sc.boxscore_season(page)
            done = [g for g in cand if g["boxscore_url"]]
            if cand and (tok in (None, season)):
                games = cand
                break
        if not games:
            log(key, season, "no schedule found"); continue
        (out / f"football_{season}_schedule.json").write_text(json.dumps(games, indent=1))
        log(key, season, "schedule", len(games), "games,", sum(1 for g in games if g["result"]), "completed")
        for kind, paths in (("roster", [f"/sports/football/roster/{season}", f"/sports/football/roster/{season}-{str(season + 1)[2:]}"]),
                            ("stats", [f"/sports/football/stats/{season}", f"/sports/football/stats/{season}-{str(season + 1)[2:]}"])):
            for p in paths:
                try:
                    page = f.get(p)
                except Exception as e:
                    continue
                data = sc.parse_roster(page) if kind == "roster" else sc.parse_stat_tables(page)
                if data:
                    (out / f"football_{season}_{kind}.json").write_text(json.dumps(data, indent=1))
                    log(key, season, kind, len(data))
                    break
        if boxes:
            for g in games:
                if g["boxscore_url"]:
                    try:
                        f.get(g["boxscore_url"])
                    except Exception as e:
                        log(key, season, "box failed", g["boxscore_url"], str(e)[:50])
            log(key, season, "box scores cached")
log("done")

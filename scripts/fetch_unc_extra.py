"""Fetch coaches, season stats and (optionally) box scores for the focus programs.

Usage: PYTHONPATH=src python scripts/fetch_unc_extra.py [--boxscores] [--refresh]
Honors the site's 30 s crawl delay; cached pages are reused. Box scores are the slow part.
"""
import json
import sys
from pathlib import Path

from apollo.site2api import (PoliteFetcher, coaches_path, parse_boxscore, parse_coaches, parse_schedule,
                             parse_season_stats, schedule_path, stats_markdown, stats_path)

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {"mens-lacrosse": [2024, 2025, 2026, 2027], "womens-lacrosse": [2024, 2025, 2026, 2027],
           "football": [2025, 2026]}
if "--back-to-2022" in sys.argv:  # only the earlier seasons (football 2022-2024, lacrosse 2022-2023)
    TARGETS = {"mens-lacrosse": [2022, 2023], "womens-lacrosse": [2022, 2023], "football": [2022, 2023, 2024]}
OUT = ROOT / "data" / "unc"


def log(*a):
    print(*a, flush=True)


def main():
    refresh, boxes = "--refresh" in sys.argv, "--boxscores" in sys.argv
    f = PoliteFetcher(OUT / "raw")
    for sport, seasons in TARGETS.items():
        try:
            coaches = parse_coaches(f.get(coaches_path(sport), refresh))
            (OUT / f"{sport}_coaches.json").write_text(json.dumps(coaches, indent=1))
            lines = [f"id: UNC-{sport}-coaches", f"title: UNC {sport.replace('-', ' ')} coaching staff",
                     f"source: https://goheels.com{coaches_path(sport)}", "license: public staff directory", ""]
            lines += [f"{c['name']}, {c['title']}." for c in coaches]
            (ROOT / "data" / "corpus" / f"UNC-{sport}-coaches.md").write_text("\n".join(lines))
            log(sport, "coaches", len(coaches))
        except Exception as e:
            log("skip coaches", sport, e)
        for season in seasons:
            try:
                st = parse_season_stats(f.get(stats_path(sport, season), refresh))
            except Exception as e:
                log("skip stats", sport, season, e); continue
            if not st:
                log("no stats", sport, season); continue
            (OUT / f"{sport}_{season}_stats.json").write_text(json.dumps(st, indent=1))
            (ROOT / "data" / "corpus" / f"UNC-{sport}-{season}-stats.md").write_text(stats_markdown(sport, season, st))
            log(sport, season, "stats categories", list(st["individual"]))
    if boxes:
        (OUT / "boxscores").mkdir(exist_ok=True)
        for sport in ("football", "mens-lacrosse", "womens-lacrosse"):  # football first
            for season in TARGETS[sport]:
                sched = OUT / f"{sport}_{season}_schedule.json"
                if not sched.exists():
                    continue
                for g in json.loads(sched.read_text()):
                    if not (g.get("result") and g.get("boxscore_url")):
                        continue
                    dest = OUT / "boxscores" / f"{sport}_{season}_{g['id']}.json"
                    if dest.exists() and not refresh:
                        continue
                    try:
                        bs = parse_boxscore(f.get(g["boxscore_url"], refresh))
                    except Exception as e:
                        log("skip box", g["boxscore_url"], e); continue
                    bs["game"] = {k: g[k] for k in ("id", "date", "opponent", "at_vs", "result", "team_score", "opponent_score")}
                    dest.write_text(json.dumps(bs, indent=1))
                    log("box", sport, season, g["opponent"])


if __name__ == "__main__":
    main()

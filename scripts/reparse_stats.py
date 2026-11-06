"""Rebuild stats JSON/corpus docs from cached raw pages (no network)."""
import json
from pathlib import Path

from apollo.site2api import parse_season_stats, stats_markdown

ROOT = Path(__file__).resolve().parents[1]
for raw in sorted((ROOT / "data/unc/raw").glob("sports_*_stats_[0-9]*.html")):
    if "boxscore" in raw.name:
        continue
    name = raw.stem[len("sports_"):]
    sport_u, season = name.rsplit("_stats_", 1)
    sport = sport_u.replace("_", "-")
    st = parse_season_stats(raw.read_text())
    if not st or not st["individual"]:
        print("skip", raw.name); continue
    (ROOT / "data/unc" / f"{sport}_{season}_stats.json").write_text(json.dumps(st, indent=1))
    (ROOT / "data/corpus" / f"UNC-{sport}-{season}-stats.md").write_text(stats_markdown(sport, season, st))
    print(sport, season, {k: len(v) for k, v in st["individual"].items()})

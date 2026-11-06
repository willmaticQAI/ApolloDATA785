"""Download (politely, cached) any box score page referenced by data/unc/*_schedule.json that is not yet in data/unc/raw,
so play-by-play can be parsed. Usage: PYTHONPATH=src python scripts/fetch_missing_boxscore_pages.py"""
import json, re
from pathlib import Path
from apollo.site2api import PoliteFetcher

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "unc"
f = PoliteFetcher(D / "raw")
todo = []
for sf in sorted(D.glob("*_schedule.json")):
    season = sf.stem.split("_")[1]
    for g in json.loads(sf.read_text()):
        url = g.get("boxscore_url")
        if url and g.get("result") and (g.get("date") or "").startswith(season):
            if not (D / "raw" / (re.sub(r"[^A-Za-z0-9]+", "_", url.strip("/")) + ".html")).exists():
                todo.append(url)
print(len(todo), "pages to fetch", flush=True)
for i, u in enumerate(todo, 1):
    try:
        f.get(u)
    except Exception as e:
        print("skip", u, e, flush=True)
    if i % 10 == 0:
        print(i, "/", len(todo), flush=True)
print("done", flush=True)

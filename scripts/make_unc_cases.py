"""Generate checkable UNC benchmark cases from fetched data (answers come from the data, not the model).

Seasons alternate between dev and test files so the test split is never used for prompt/data tuning.
Usage: PYTHONPATH=src python scripts/make_unc_cases.py
"""
import glob
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"mens-lacrosse": "men's lacrosse", "womens-lacrosse": "women's lacrosse", "football": "football"}


def main():
    dev, test = [], []
    for f in sorted(glob.glob(str(ROOT / "data" / "unc" / "*_roster.json"))):
        sport, season, _ = Path(f).stem.rsplit("_", 2)
        season = int(season)
        out = test if season % 2 else dev
        players = json.load(open(f))
        out.append({"id": f"roster-count-{sport}-{season}", "family": "unc_roster",
                    "question": f"How many players are on the {season} UNC {NAMES[sport]} roster?",
                    "gold_tool": "unc_roster", "must_contain": [str(len(players))]})
        p = players[0]
        out.append({"id": f"roster-player-{sport}-{season}", "family": "unc_roster",
                    "question": f"What position does {p['firstName']} {p['lastName']} play on the {season} UNC {NAMES[sport]} team?",
                    "gold_tool": "unc_roster", "must_contain": [p["positionLong"]]})
    for f in sorted(glob.glob(str(ROOT / "data" / "unc" / "*_schedule.json"))):
        sport, season, _ = Path(f).stem.rsplit("_", 2)
        season = int(season)
        out = test if season % 2 else dev
        played = [g for g in json.load(open(f)) if g.get("result")]
        if played:
            g = played[0]
            out.append({"id": f"result-{sport}-{season}", "family": "unc_schedule",
                        "question": f"What was the result of UNC {NAMES[sport]} against {g['opponent']} in {season} ({g['date']})?",
                        "gold_tool": "unc_schedule",
                        "must_contain": [str(g["team_score"]), str(g["opponent_score"])]})
    for f in sorted(glob.glob(str(ROOT / "data" / "unc" / "football_*_stats.json"))):
        season = int(Path(f).stem.split("_")[1])
        out = test if season % 2 else dev
        rush = json.load(open(f))["individual"].get("Rushing", [])
        nets = [(float(r["net"]), r["playerName"]) for r in rush if r.get("net") not in (None, "")]
        if nets:
            top = max(nets)
            out.append({"id": f"analytics-top-rusher-{season}", "family": "unc_analytics",
                        "question": f"Who led UNC football in net rushing yards in {season}, and how many?",
                        "gold_tool": ["unc_analyze", "unc_stats"], "must_contain": [top[1].split(",")[0], str(int(top[0]))]})
    for sport in NAMES:
        for f in sorted(glob.glob(str(ROOT / "data" / "unc" / f"{sport}_*_schedule.json"))):
            season = int(Path(f).stem.split("_")[-2])
            games = [g for g in json.load(open(f)) if g.get("result")]
            if len(games) >= 5:
                wins = sum(g["result"] == "W" for g in games)
                (test if season % 2 else dev).append({
                    "id": f"analytics-record-{sport}-{season}", "family": "unc_analytics",
                    "question": f"What was UNC {NAMES[sport]}'s win-loss record in {season}, and what was its average scoring margin?",
                    "gold_tool": ["unc_trend", "unc_schedule"], "must_contain": [f"{wins}-{len(games) - wins}"]})
    for name, rows in (("unc_dev", dev), ("unc_test", test)):
        (ROOT / "data" / "benchmark" / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        print(name, len(rows))


if __name__ == "__main__":
    main()

"""Benchmark for the play-level questions (situational success rates, shooting percentages). Gold values are computed from the parsed
play-by-play store, using only seasons that are complete (football 2022-2024, lacrosse 2022-2023) so later downloads cannot change them.
Questions for things the public data lacks (blitz, defensive front, man-up) must be declined honestly.
Usage: PYTHONPATH=src python scripts/make_unc_plays_cases.py"""
import json, random
from pathlib import Path
from apollo import plays

ROOT = Path(__file__).resolve().parents[1]
con = plays.connect(ROOT / "data" / "plays" / "plays.db")
rng = random.Random(23)
cases = []
def add(fam, q, **kw):
    cases.append(dict({"id": f"plays-{fam}-{sum(c['family'] == fam for c in cases)}", "family": fam, "question": q, "gold_tool": "unc_query"}, **kw))

pct = lambda x: f"{x * 100:.0f}%"
for y in (2022, 2023, 2024):
    for down, dmin, dmax, words in [(3, None, None, "third down"), (3, 8, 99, "3rd and long"), (3, 4, 7, "3rd and medium"), (1, None, None, "first down"), (3, 1, 3, "3rd and short")]:
        f = {"dataset": "unc_public", "ours_offense": 1, "down": down, "year": y}
        if dmin: f["dist_min"], f["dist_max"] = dmin, dmax
        r = plays.situation_stats(con, f)[0]
        q = rng.choice([f"What was UNC football's success rate on {words} in {y}?", f"How did Carolina's offense do on {words} in {y}?",
                        f"UNC football {y}: offensive success rate on {words}?"])
        add("situational", q, must_contain=[pct(r["success_rate"]), f"{r['n']} plays"])
    f = {"dataset": "unc_public", "ours_offense": 0, "down": 3, "year": y}
    r = plays.situation_stats(con, f)[0]
    add("situational_defense", f"How did UNC football's defense do on third down in {y}?", must_contain=[pct(r["success_rate"]), f"{r['n']} plays"])
for q in ["What is UNC football's success rate against a blitz?", "How does Carolina do against a 3-4 front on third down?", "What's UNC's success rate when the defense blitzes on 3rd and long?"]:
    add("not_in_public", q, must_contain_any=["not in the public", "Upload charted"], must_not_contain=["success rate 4", "success rate 5"])
for sport, lab in (("mens-lacrosse", "men's lacrosse"), ("womens-lacrosse", "women's lacrosse")):
    for y in (2022, 2023):
        r = plays.shot_stats(con, {"sport": sport, "team": "UNC", "year": y, "dataset": "unc_public"})[0]
        add("shots", rng.choice([f"What was UNC {lab}'s shooting percentage in {y}?", f"How many shots and goals did Carolina {lab} have in {y}?"]),
            must_contain=[f"{r['shots']} shots", f"{r['goals']} goals"])
        rows = plays.shot_stats(con, {"sport": sport, "team": "UNC", "year": y, "dataset": "unc_public", "min_shots": 15}, ["shooter"])
        top = max(rows, key=lambda x: x["shooting_pct"])
        add("best_shooter", f"Who had the best shooting percentage for UNC {lab} in {y}?", must_contain=[top["shooter"].split()[-1]])
        d = plays.shot_stats(con, {"sport": sport, "opponent": "UNC", "year": y, "dataset": "unc_public"})[0]
        add("goalie", f"What was the UNC {lab} goalie's save percentage in {y}?", must_contain=[pct(d["save_pct"])])
for q in ["What is UNC women's lacrosse's man-up shooting percentage?", "How does Carolina men's lacrosse shoot at even strength?"]:
    add("not_in_public", q, must_contain_any=["not in the public", "Upload charted"])
(ROOT / "data/benchmark/unc5_plays.jsonl").write_text("\n".join(json.dumps(c) for c in cases) + "\n")
fam = {}
for c in cases: fam[c["family"]] = fam.get(c["family"], 0) + 1
print(len(cases), fam)

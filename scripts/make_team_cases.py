"""Benchmark for the added programs (Virginia Union, N.C. A&T): records, history, rosters, real-PBP success rates (gold from the stored data),
synthetic-labeled charted questions (must say SYNTHETIC), and boundary cases (their lacrosse, other schools).
Usage: PYTHONPATH=src python scripts/make_team_cases.py"""
import json, random
from pathlib import Path
from apollo import plays, teams
from apollo.predict import Predictor, display_opp

ROOT = Path(__file__).resolve().parents[1]
T = teams.added_teams()
con = plays.connect(ROOT / "data/plays/plays.db")
rng = random.Random(31)
cases = []
def add(fam, q, **kw):
    cases.append(dict({"id": f"team2-{fam}-{sum(c['family'] == fam for c in cases)}", "family": fam, "question": q, "gold_tool": "unc_query"}, **kw))
NAME = {"vuu": ["Virginia Union", "VUU"], "ncat": ["NC A&T", "North Carolina A&T"]}
pct = lambda x: f"{x * 100:.0f}%"
for key, t in T.items():
    P = Predictor(ROOT / t["data_dir"], vs_is_home=True)
    for y in (2022, 2024, 2025):
        gs = [g for g in P.done("football") if g["season"] == y]
        w = sum(g["margin"] > 0 for g in gs)
        if rng.random() < 0.5:
            add("record", f"What was {rng.choice(NAME[key])}'s football record in {y}?", must_contain=[f"{w}-{len(gs) - w}"])
        else:
            add("record", f"How many games did {rng.choice(NAME[key])} win in {y}?", must_contain=[str(w)])
        n = len(json.loads((ROOT / t["data_dir"] / f"football_{y}_roster.json").read_text()))
        add("roster", f"How many players were on the {rng.choice(NAME[key])} football roster in {y}?", must_contain=[str(n)])
    rows = [r for r in P.opponent_table("football", min_games=3)]
    for r in rng.sample(rows, min(2, len(rows))):
        add("history", f"How has {rng.choice(NAME[key])} done against {display_opp(r['opponent'])} historically?", must_contain=[f"{r['wins']}-{r['losses']}"])
    for y in (2023, 2025):
        f = {"dataset": t["real_dataset"], "ours_offense": 1, "down": 3, "year": y}
        r = plays.situation_stats(con, f)[0]
        add("situational_real", f"What was {rng.choice(NAME[key])}'s offensive success rate on third down in {y}?", must_contain=[pct(r["success_rate"]), f"{r['n']} plays"])
    add("synthetic_label", f"What is {rng.choice(NAME[key])}'s success rate against a blitz?", must_contain=["SYNTHETIC"])
    add("synthetic_label", f"How does {rng.choice(NAME[key])} do against a {rng.choice(['4-3', '3-4'])} front on third down?", must_contain=["SYNTHETIC"])
    add("predict", f"What are {rng.choice(NAME[key])}'s chances against {display_opp(rows[0]['opponent'])}?", must_contain=["% chance"])
    add("boundary", f"What is {rng.choice(NAME[key])}'s lacrosse record?", must_contain_any=["only supported for football", "no men's lacrosse", "football"], must_not_contain=["lacrosse record:"])
for q in ["What is Norfolk State's football record in 2024?", "Who is the head coach of Hampton football?", "How many players are on the Howard football roster?"]:
    add("other_school", q, must_contain_any=["only have", "don't have data"], must_not_contain=["record:", "roster has"])
(ROOT / "data/benchmark/unc6_teams.jsonl").write_text("\n".join(json.dumps(c) for c in cases) + "\n")
fam = {}
for c in cases: fam[c["family"]] = fam.get(c["family"], 0) + 1
print(len(cases), fam)

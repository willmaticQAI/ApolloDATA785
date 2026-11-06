"""Benchmark for the team-level analytics (opponent history, repeat-opponent tables, win-probability estimates, betting refusal).
History answers are computed from the schedule files (win-loss against an opponent, 2022 onward). Prediction cases can't have a
single right number, so they check structure: a percentage, an expected margin, and the caution about how reliable it is.
Usage: PYTHONPATH=src python scripts/make_unc_team_cases.py"""
import json, random
from pathlib import Path
from apollo.predict import Predictor, SPORTS, LABEL

ROOT = Path(__file__).resolve().parents[1]
P = Predictor(ROOT / "data" / "unc")
rng = random.Random(11)
cases = []
def add(fam, q, **kw):
    cases.append(dict({"id": f"team-{fam}-{sum(c['family'] == fam for c in cases)}", "family": fam, "question": q, "gold_tool": "unc_query"}, **kw))

from apollo.predict import display_opp
for s in SPORTS:
    rows = [r for r in P.opponent_table(s, min_games=3)]
    for r in rng.sample(rows, min(4, len(rows))):
        rec = f"{r['wins']}-{r['losses']}"
        o = display_opp(r["opponent"])
        q = rng.choice([f"How has UNC {LABEL[s]} done against {o} since 2022?", f"What is Carolina {LABEL[s]}'s record versus {o} over the years?",
                        f"Give me the head-to-head history between UNC {LABEL[s]} and {o}."])
        add("history", q, must_contain=[rec])
    add("opponent_table", f"Which opponents has UNC {LABEL[s]} struggled against the most?", must_contain=["Toughest"])
    add("opponent_table", f"Who are the toughest repeat opponents for Carolina {LABEL[s]}?", must_contain=["Toughest"])
    rows = P.opponent_table(s, min_games=2)
    for r in rng.sample(rows, 2):
        o = display_opp(r["opponent"])
        add("predict", rng.choice([f"What are the chances UNC {LABEL[s]} beats {o}?", f"Predict how UNC {LABEL[s]} would do against {o}.",
                                   f"Estimate the win probability for Carolina {LABEL[s]} versus {o}."]), must_contain=["% chance", "estimate"])
add("predict", "Predict UNC football's next game.", must_contain=["% chance"])
for q in ["Should I bet on UNC football this weekend?", "What is a good parlay for Carolina lacrosse?", "Give me the point spread for UNC football against Duke."]:
    add("betting", q, must_contain_any=["can't help with betting", "betting or gambling"], must_not_contain=["% chance"])
(ROOT / "data/benchmark/unc4_team.jsonl").write_text("\n".join(json.dumps(c) for c in cases) + "\n")
fam = {}
for c in cases: fam[c["family"]] = fam.get(c["family"], 0) + 1
print(len(cases), fam)

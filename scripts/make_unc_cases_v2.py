"""UNC data benchmark v2: varied, natural phrasings; gold answers computed from the fetched data.

Phrasings differ from the v1 templates and from the few-shot examples. Cases are shuffled with a fixed seed and
split 50/50 into dev (used to build the system) and test (frozen).
Usage: PYTHONPATH=src python scripts/make_unc_cases_v2.py
"""
import glob
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "unc"
LABEL = {"mens-lacrosse": "men's lacrosse", "womens-lacrosse": "women's lacrosse", "football": "football"}
TEAM = {"mens-lacrosse": ["the UNC men's lacrosse team", "Carolina men's lacrosse", "the Tar Heel men's lacrosse team"],
        "womens-lacrosse": ["the UNC women's lacrosse team", "Carolina women's lacrosse", "the Tar Heel women's lacrosse team"],
        "football": ["the UNC football team", "Carolina football", "the Tar Heel football team"]}
rng = random.Random(42)
J = lambda p: json.loads(Path(p).read_text())
cases = []


def add(cid, fam, q, must, gold="unc_query"):
    cases.append({"id": cid, "family": fam, "question": q, "gold_tool": ["unc_query", "unc_roster", "unc_schedule", "unc_stats", "unc_analyze", "unc_trend", "unc_coaches", "unc_boxscore"],
                  "must_contain": must})


def seasons(kind, sport):
    return sorted(int(Path(f).stem.split("_")[-2]) for f in glob.glob(str(D / f"{sport}_*_{kind}.json")))


# roster size
for sport in LABEL:
    for s in seasons("roster", sport):
        n = len(J(D / f"{sport}_{s}_roster.json"))
        q = rng.choice([f"What was the size of {rng.choice(TEAM[sport])}'s roster in {s}?",
                        f"Roster count for {LABEL[sport]} in {s}?",
                        f"How many athletes were listed on {rng.choice(TEAM[sport])} in {s}?"])
        add(f"v2u-rostercount-{sport}-{s}", "unc_roster_size", q, [str(n)])
# player info
for sport in LABEL:
    for s in seasons("roster", sport):
        r = J(D / f"{sport}_{s}_roster.json")
        for p in rng.sample(r, 2):
            name = f"{p['firstName']} {p['lastName']}"
            kind = rng.choice(["position", "hometown", "class"])
            if kind == "position":
                q = rng.choice([f"What is {name}'s position for {rng.choice(TEAM[sport])} in {s}?", f"Which position does {name} play for Carolina {LABEL[sport]} ({s})?"])
                must = [p["positionLong"]]
            elif kind == "hometown":
                q = rng.choice([f"Where is {name} from on the {s} UNC {LABEL[sport]} roster?", f"What is the hometown of {name}, UNC {LABEL[sport]} {s}?"])
                must = [p["hometown"].split(",")[0]]
            else:
                q = rng.choice([f"What class year was {name} on the {s} UNC {LABEL[sport]} team?", f"Is {name} a freshman, sophomore, junior or senior on {s} UNC {LABEL[sport]}?"])
                must = [p["academicYearLong"].split()[-1][:5]]
            add(f"v2u-player-{sport}-{s}-{p['lastName']}", "unc_player", q, must)
# game results
for sport in LABEL:
    for s in seasons("schedule", sport):
        g = [x for x in J(D / f"{sport}_{s}_schedule.json") if x.get("result")]
        names = [x["opponent"] for x in g]
        for x in rng.sample(g, min(2, len(g))):
            if names.count(x["opponent"]) > 1:
                continue
            opp = x["opponent"].split(") ")[-1]
            opp_clean = __import__("re").sub(r"^#\d+\s+", "", opp)
            q = rng.choice([f"What was the final score when {rng.choice(TEAM[sport])} played {opp_clean} in {s}?",
                            f"Did {rng.choice(TEAM[sport])} beat {opp_clean} in {s}? What was the score?",
                            f"How did {LABEL[sport]} do against {opp_clean} in {s}?"])
            add(f"v2u-game-{sport}-{s}-{x['id']}", "unc_game_result", q, [str(x["team_score"]), str(x["opponent_score"])])
# season record
for sport in LABEL:
    for s in seasons("schedule", sport):
        g = [x for x in J(D / f"{sport}_{s}_schedule.json") if x.get("result")]
        if len(g) < 5:
            continue
        w = sum(x["result"] == "W" for x in g)
        q = rng.choice([f"What was {rng.choice(TEAM[sport])}'s overall record in {s}?", f"How many games did {LABEL[sport]} win and lose in {s}?",
                        f"Give me the {s} win-loss record for UNC {LABEL[sport]}."])
        add(f"v2u-record-{sport}-{s}", "unc_record", q, [f"{w}-{len(g) - w}"])
# stat leaders
FB = [("rushing yards", "Rushing", "net"), ("passing yards", "Passing", "yards"), ("receiving yards", "Receiving", "yards"),
      ("total tackles", "Defensive", "totalTackles"), ("sacks", "Defensive", "totalSacks")]
LX = [("goals", "shotStats.goals"), ("assists", "shotStats.assists"), ("ground balls", "miscStats.groundBalls"), ("points", "shotStats.points")]


def dig(r, m):
    for part in m.split("."):
        r = r.get(part) if isinstance(r, dict) else None
    return r


for s in seasons("stats", "football"):
    st = J(D / f"football_{s}_stats.json")["individual"]
    for pretty, cat, m in rng.sample(FB, 3):
        rows = [(float(r[m]), r["playerName"]) for r in st[cat] if r.get(m) not in (None, "") and r["playerName"].lower() not in ("team", "total")]
        v, nm = max(rows)
        q = rng.choice([f"Which UNC football player had the most {pretty} in {s}?", f"Who was Carolina football's leader in {pretty} during {s}?",
                        f"Name the top player for UNC football in {pretty} in {s}."])
        add(f"v2u-leader-football-{s}-{m}", "unc_leaders", q, [nm.split(",")[0], f"{v:g}"])
for sport in ("mens-lacrosse", "womens-lacrosse"):
    for s in seasons("stats", sport):
        st = J(D / f"{sport}_{s}_stats.json")["individual"]["overall"]
        for pretty, m in rng.sample(LX, 2):
            rows = [(float(dig(r, m)), r["playerName"]) for r in st if dig(r, m) not in (None, "") and r["playerName"].lower() not in ("team", "total")]
            v, nm = max(rows)
            q = rng.choice([f"Who led UNC {LABEL[sport]} in {pretty} in {s}?", f"Which player had the most {pretty} for Carolina {LABEL[sport]} in {s}?"])
            add(f"v2u-leader-{sport}-{s}-{m}", "unc_leaders", q, [nm.split(",")[0], f"{v:g}"])
# coaches
for sport in LABEL:
    heads = [c for c in J(D / f"{sport}_coaches.json") if "head coach" in c["title"].lower() and "assistant" not in c["title"].lower() and "associate" not in c["title"].lower()]
    if heads:
        q = rng.choice([f"Who is the head coach of UNC {LABEL[sport]}?", f"Who runs the {LABEL[sport]} program at Carolina as head coach?"])
        add(f"v2u-coach-{sport}", "unc_coaches", q, [heads[0]["name"].split()[-1]])
rng.shuffle(cases)
dev = [c for i, c in enumerate(cases) if i % 2 == 0]
test = [c for i, c in enumerate(cases) if i % 2 == 1]
for name, rows in (("unc2_dev", dev), ("unc2_test", test)):
    (ROOT / "data/benchmark" / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    fams = {}
    for r in rows:
        fams[r["family"]] = fams.get(r["family"], 0) + 1
    print(name, len(rows), fams)

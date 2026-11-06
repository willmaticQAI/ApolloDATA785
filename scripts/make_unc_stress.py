"""Hand-written casual UNC questions (not template-generated). Gold values are computed from the data."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "unc"
J = lambda n: json.loads((D / n).read_text())
F25 = [g for g in J("football_2025_schedule.json") if g.get("result")]
w25 = sum(g["result"] == "W" for g in F25)
M26 = [g for g in J("mens-lacrosse_2026_schedule.json") if g.get("result")]
mw = sum(g["result"] == "W" for g in M26)
rush = max((float(r["net"]), r["playerName"]) for r in J("football_2026_stats.json")["individual"]["Rushing"] if r.get("net") and r["playerName"].lower() != "total")
sacks = max((float(r["totalSacks"]), r["playerName"]) for r in J("football_2025_stats.json")["individual"]["Defensive"] if r.get("totalSacks"))
goals = sorted(((float(r["shotStats"]["goals"]), r["playerName"]) for r in J("womens-lacrosse_2026_stats.json")["individual"]["overall"] if r["playerName"].lower() not in ("team", "total")), reverse=True)
fb26 = J("football_2026_roster.json")
cases = [
    ("how many wins did the heels have in football in 2025", [f"{w25}"]),
    ("UNC football 2025, what was the record", [f"{w25}-{len(F25) - w25}"]),
    ("Who's the head coach for Carolina men's lax?", ["Breschi"]),
    ("who leads the tar heels in rushing yards this season in football", [rush[1].split(",")[0], f"{rush[0]:g}"]),
    ("most sacks by a UNC football player in 2025?", [sacks[1].split(",")[0], f"{sacks[0]:g}"]),
    ("how many goals did the top scorer on womens lacrosse have in 2026", [goals[0][1].split(",")[0], f"{goals[0][0]:g}"]),
    ("men's lacrosse 2026 how many games did we win", [f"{mw}"]),
    (f"what year is {fb26[3]['firstName']} {fb26[3]['lastName']} on the 2026 football roster", [fb26[3]["academicYearLong"].split()[-1][:5]]),
    (f"{fb26[5]['firstName']} {fb26[5]['lastName']} height and weight football 2026", [f"{fb26[5]['weight']}"]),
    ("size of the football roster in 2026", [str(len(fb26))]),
    ("who coaches womens lacrosse at unc", ["Levy"]),
    ("what's the schedule for UNC football in 2025", [F25[0]["opponent"].split(") ")[-1].replace("#", "")[:6]]),
]
out = [{"id": f"stress-{i}", "family": "unc_stress", "question": q, "gold_tool": ["unc_query", "unc_roster", "unc_schedule", "unc_stats", "unc_analyze", "unc_trend", "unc_coaches"], "must_contain": m}
       for i, (q, m) in enumerate(cases)]
(ROOT / "data/benchmark/unc3_stress.jsonl").write_text("\n".join(json.dumps(r) for r in out) + "\n")
print(len(out))

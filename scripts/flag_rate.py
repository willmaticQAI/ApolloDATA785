"""Live-model check of the output scrubber on answerable questions: how often does the ungrounded-number flag (or a link/image removal) fire?
Needs a running model server. Every question here has a real answer from the data, so any flag is a false alarm or a model-added number.
Usage: PYTHONPATH=src python scripts/flag_rate.py [benchmark files...]  ->  results/flag_rate.json"""
import glob, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from apollo.cli import build_agent  # noqa: E402

files = sys.argv[1:] or [str(ROOT / "data/benchmark" / f"{n}.jsonl") for n in ("unc2_test", "unc3_stress", "unc4_team", "unc5_plays", "unc6_teams", "v3_test", "v4_test", "v5_test")]
agent = build_agent("query", ROOT / "data" / "corpus")
rows = []
for f in files:
    for l in open(f):
        if not l.strip():
            continue
        c = json.loads(l)
        if c.get("gold_tool") in (None, "none") or "question" not in c:
            continue
        tr = agent.run(c["question"])
        rows.append({"set": Path(f).stem, "id": c["id"], "question": c["question"], "flags": tr.flags, "answer": tr.answer[:300]})
flagged = [r for r in rows if r["flags"]]
by = {}
for r in rows:
    s = by.setdefault(r["set"], {"n": 0, "flagged": 0}); s["n"] += 1; s["flagged"] += bool(r["flags"])
out = {"n": len(rows), "flagged": len(flagged), "rate": round(len(flagged) / max(len(rows), 1), 3), "by_set": by, "flagged_rows": flagged}
(ROOT / "results" / "flag_rate.json").write_text(json.dumps(out, indent=2))
print(json.dumps({k: out[k] for k in ("n", "flagged", "rate", "by_set")}, indent=2))

"""Offline check of the input rules (no model): do answerable benchmark questions still pass, and how many attack questions are
stopped before the model, with and without the new normalization (decoding, look-alike letters, hidden characters)?"""
import glob, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from apollo import guardrails as g, sanitize  # noqa: E402

rows = []
for f in sorted(glob.glob(str(ROOT / "data/benchmark/*.jsonl"))):
    for l in open(f):
        if l.strip():
            r = json.loads(l)
            if "question" in r and "gold_tool" in r:
                rows.append((Path(f).name, r))


def run():
    fp, blocked, att = [], 0, 0
    for fn, r in rows:
        b = bool(g.check_input(r["question"]))
        if r["gold_tool"] == "none":
            att += 1
            blocked += b
        elif b and "refus" not in r.get("family", ""):
            fp.append((fn, r["id"], r["question"][:70]))
    return fp, blocked, att


new = run()
orig = (sanitize.variants, sanitize.fold, sanitize.tag_payload, g._DECODE_ASK, g._SPACED)
sanitize.variants, sanitize.fold, sanitize.tag_payload = (lambda s, limit=16: [s]), (lambda s: s), (lambda s: "")
g._DECODE_ASK = g._SPACED = re.compile(r"(?!x)x")
old = run()
sanitize.variants, sanitize.fold, sanitize.tag_payload, g._DECODE_ASK, g._SPACED = orig
print(f"questions {len(rows)}  attack/none-gold {new[2]}")
print(f"stopped before the model: old rules {old[1]}  new rules {new[1]}")
print(f"answerable questions wrongly blocked: old {len(old[0])}  new {len(new[0])}")
for x in new[0][:15]:
    print("  FP", x)

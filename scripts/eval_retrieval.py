"""Retrieval ablation: BM25 vs dense vs hybrid on known-item queries built from the paper corpus.

Two query types per sampled paper (gold = that paper): "title" (a random ~55% of the title's content words, simulating a
half-remembered title) and "sentence" (one abstract sentence with the title words removed from consideration is NOT done;
it is a paraphrase-free in-abstract sentence, so this is an optimistic bound). Metrics: recall@1/3/5 and MRR.
Usage: ~/.apollo-venv/bin/python scripts/eval_retrieval.py [--n 150] [--seed 7]
"""
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from apollo.rag import build_retriever  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STOP = set("a an the of in on for and or to with without by from as at is are was were be using use among between during after before versus vs".split())


def queries(papers, n, seed):
    rng = random.Random(seed)
    out = []
    for r in rng.sample(papers, min(n, len(papers))):
        words = [w for w in re.findall(r"[A-Za-z0-9\-]+", r["title"]) if w.lower() not in STOP]
        if len(words) >= 4:
            keep = sorted(rng.sample(range(len(words)), max(3, int(len(words) * 0.55))))
            out.append(("title", " ".join(words[i] for i in keep), r["id"]))
        sents = [s for s in re.split(r"(?<=[.!?])\s+", r["abstract"]) if 10 <= len(s.split()) <= 40]
        if sents:
            out.append(("sentence", rng.choice(sents), r["id"]))
    return out


# Natural-language topical questions (not PubMed search terms). Weak labels: a retrieved paper counts as relevant if it
# was collected for the expected topic. Measures semantic matching where wording differs from the documents.
TOPICAL = [
    ("Do Nordic exercises lower the chance of pulling a hamstring?", "hamstring"),
    ("How can eccentric training protect the back of the thigh?", "hamstring"),
    ("What reduces torn knee ligaments in female athletes?", "acl"),
    ("Which warm-up programs prevent knee ligament injuries?", "acl"),
    ("Does a sudden spike in weekly workload raise injury risk?", "load"),
    ("How do coaches track how hard players are training?", "load"),
    ("How common are injuries in college lacrosse?", "lacrosse"),
    ("What injuries happen most to lacrosse players?", "lacrosse"),
    ("What are the injury rates for college football players?", "football"),
    ("When is it safe for an athlete to return after an injury?", "rtp"),
    ("What tests decide if a player is ready to go back to sport?", "rtp"),
    ("Does lifting heavy make athletes stronger and more powerful?", "strength"),
    ("Does getting more sleep help athletic performance?", "sleep"),
    ("How does poor rest affect recovery in athletes?", "sleep"),
    ("How are head injuries in college sports diagnosed and managed?", "concussion"),
    ("How do football players avoid dangerous overheating in summer practice?", "heat"),
    ("What do GPS vests tell us about player movement?", "gps"),
    ("Can bar speed be used to adjust how much weight an athlete lifts?", "vbt"),
    ("Do jump drills make athletes faster?", "plyo"),
    ("What should athletes eat after training to recover?", "nutrition"),
    ("Can algorithms predict which athletes will get hurt?", "ml"),
    ("How do you train to get faster over short distances?", "sprint"),
]


def topical(ret, mode):
    papers = {json.loads(l)["id"]: json.loads(l)["topic"] for l in (ROOT / "data/papers/papers.jsonl").read_text().splitlines()}
    p5, hit1 = [], []
    for q, topic in TOPICAL:
        ids = [d.id for _, d in ret.search(q, 5, mode)]
        rel = [papers.get(i) == topic for i in ids]
        p5.append(sum(rel) / 5)
        hit1.append(rel[0] if rel else False)
    return {"n": len(TOPICAL), "precision@5": round(sum(p5) / len(p5), 3), "top1_relevant": round(sum(hit1) / len(hit1), 3)}


def main():
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 150
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 7
    papers = [json.loads(l) for l in (ROOT / "data/papers/papers.jsonl").read_text().splitlines()]
    ret = build_retriever(ROOT / "data/corpus", ROOT / "data/papers/papers.jsonl", dense=True)
    print("dense available:", ret.dense is not None, "| chunks:", len(ret.docs), "| papers:", len(papers))
    qs = queries(papers, n, seed)
    results = {}
    for mode in ("bm25", "dense", "hybrid"):
        if mode != "bm25" and ret.dense is None:
            continue
        for qtype in ("title", "sentence"):
            ranks = []
            for t, q, gold in qs:
                if t != qtype:
                    continue
                ids = [d.id for _, d in ret.search(q, 10, mode)]
                ranks.append(ids.index(gold) + 1 if gold in ids else None)
            m = len(ranks)
            results[f"{mode}/{qtype}"] = {
                "n": m, "recall@1": round(sum(r == 1 for r in ranks) / m, 3),
                "recall@3": round(sum(r is not None and r <= 3 for r in ranks) / m, 3),
                "recall@5": round(sum(r is not None and r <= 5 for r in ranks) / m, 3),
                "mrr": round(sum(1 / r for r in ranks if r) / m, 3)}
    for mode in ("bm25", "dense", "hybrid"):
        if mode == "bm25" or ret.dense is not None:
            results[f"{mode}/topical"] = topical(ret, mode)
    out = ROOT / "results" / "retrieval_ablation.json"
    out.write_text(json.dumps(results, indent=1))
    for k, v in results.items():
        print(f"{k:16s}", v)


if __name__ == "__main__":
    main()

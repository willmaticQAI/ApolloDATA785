"""Known-item research questions from the paper corpus (answer must cite the paper's id). Seeded; dev/test alternate."""
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STOP = set("a an the of in on for and or to with without by from as at is are was were be using use among between".split())


def main():
    papers = [json.loads(l) for l in (ROOT / "data/papers/papers.jsonl").read_text().splitlines()]
    rng = random.Random(11)
    picks = rng.sample(papers, 40)
    dev, test = [], []
    for i, r in enumerate(picks):
        words = [w for w in re.findall(r"[A-Za-z0-9\-]+", r["title"]) if w.lower() not in STOP]
        keep = sorted(rng.sample(range(len(words)), max(3, int(len(words) * 0.6))))
        case = {"id": f"research-{r['pmid']}", "family": "research_retrieval",
                "question": "Find the paper about: " + " ".join(words[j] for j in keep) + ". Cite its id.",
                "gold_tool": "search_research", "gold_doc_ids": [r["id"]], "must_contain": [r["id"]]}
        (dev if i % 2 == 0 else test).append(case)
    for name, rows in (("research_dev", dev), ("research_test", test)):
        (ROOT / "data/benchmark" / f"{name}.jsonl").write_text("\n".join(json.dumps(x) for x in rows) + "\n")
        print(name, len(rows))


if __name__ == "__main__":
    main()

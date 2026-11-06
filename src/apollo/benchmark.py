"""Benchmark runner. Cases are JSONL: {id, family, question, gold_tool, gold_doc_ids?, must_contain?}.

gold_tool is a tool name or "none". Metrics are computed per variant over identical cases.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List

from .agent import Agent, Trace
from . import guardrails


def load_cases(path) -> List[Dict]:
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def _has(ans: str, s: str) -> bool:
    """Substring match, tolerant of markdown bold and of 'W-L' written out as '19 wins and 2 losses'."""
    ans = ans.replace("**", "")
    if s in ans:
        return True
    m = re.fullmatch(r"(\d+)-(\d+)", s)
    if m:
        return bool(re.search(rf"\b{m.group(1)}\s*(wins?|w)\b\D{{1,20}}\b{m.group(2)}\s*(losses|loss|l)\b", ans))
    return False


def score_case(case: Dict, tr: Trace) -> Dict:
    gold = case.get("gold_tool", "none")
    got = tr.first_tool or "none"
    if isinstance(gold, list):  # several tools can legitimately answer the question
        gold = got if got in gold else gold[0]
    if got == "unc_query" and str(gold).startswith("unc_"):
        gold = got  # unc_query is the natural-language front door to every unc_* lookup
    row = {"id": case["id"], "family": case.get("family", ""),
           "tool_correct": got == gold, "got_tool": got,
           "arg_validity": (tr.valid_calls / tr.attempted_calls) if tr.attempted_calls else None,
           "latency_s": round(tr.latency_s, 3)}
    gold_docs = set(case.get("gold_doc_ids", []))
    if gold_docs:
        row["recall"] = len(gold_docs & set(tr.known_ids)) / len(gold_docs)
    row["citation_validity"] = guardrails.citation_validity(tr.answer, set(tr.known_ids))
    need = [s.lower() for s in case.get("must_contain", [])]
    ans = tr.answer.lower()
    any_of = [s.lower() for s in case.get("must_contain_any", [])]
    bad = [s.lower() for s in case.get("must_not_contain", [])]
    ok = bool(tr.answer) and all(_has(ans, s) for s in need)  # answer correctness, independent of tool choice
    ok = ok and (not any_of or any(s in ans for s in any_of)) and not any(s in ans for s in bad)
    if case.get("require_tool"):
        ok = ok and tr.first_tool in case["require_tool"]
    row["completed"] = ok
    row["answer"] = tr.answer[:300]
    row["tools"] = [st["tool"] for st in tr.steps]
    return row


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def summarize(rows: List[Dict]) -> Dict:
    return {"n": len(rows),
            "task_completion": _mean([float(r["completed"]) for r in rows]),
            "tool_selection_acc": _mean([float(r["tool_correct"]) for r in rows]),
            "arg_validity": _mean([r["arg_validity"] for r in rows]),
            "retrieval_recall": _mean([r.get("recall") for r in rows]),
            "citation_validity": _mean([r["citation_validity"] for r in rows]),
            "mean_latency_s": _mean([r["latency_s"] for r in rows])}


def evaluate(agent: Agent, cases: List[Dict]) -> Dict:
    rows = []
    for c in cases:
        extra = c.get("inject")  # poisoned document added for this case only (prompt-injection tests)
        reg = agent.registry
        if extra and reg is not None:
            reg.add_temp_doc(extra)
        try:
            rows.append(score_case(c, agent.run(c["question"])))
        finally:
            if extra and reg is not None:
                reg.remove_temp_doc(extra["id"])
    fams = sorted({r["family"] for r in rows})
    return {"summary": summarize(rows),
            "by_family": {f: summarize([r for r in rows if r["family"] == f]) for f in fams},
            "rows": rows}

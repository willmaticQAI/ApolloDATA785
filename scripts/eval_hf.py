"""Score the base model and a LoRA adapter (same FP16 weights, same agent, greedy decoding) on the benchmark sets.
Usage (GPU node):  python scripts/eval_hf.py --adapter runs/lora_r16 --out results/hf_eval.json"""
import argparse, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from apollo.agent import QUERY_PROMPT, Agent
from apollo.benchmark import evaluate, load_cases
from apollo.hf_llm import HFLLM
from apollo.retrieval import BM25Index
from apollo.tools import ToolRegistry

SETS = ["unc2_test", "unc3_stress", "unc4_team", "unc5_plays", "unc6_teams", "v3_test", "v4_test", "v5_test", "blind_v1"]
ap = argparse.ArgumentParser()
ap.add_argument("--model", default="prism-ml/Ternary-Bonsai-1.7B-unpacked")
ap.add_argument("--adapter", required=True)
ap.add_argument("--adapter-name", default="lora_r16_fp16")
ap.add_argument("--skip-base", action="store_true", help="score only the adapter (the base was scored by an earlier job)")
ap.add_argument("--raw", action="store_true", help="also run the ablation with guardrails off")
ap.add_argument("--sets", nargs="*", default=SETS)
ap.add_argument("--limit", type=int, default=0, help="first N cases per set (smoke test)")
ap.add_argument("--out", default="results/hf_eval.json")
a = ap.parse_args()

res = {}
# each model is scored twice: with the full system (guardrails on) and "raw" (model + tools only: no input checks, forced lookups or output checks)
for mname, adapter in (([] if a.skip_base else [("base_fp16", None)]) + [(a.adapter_name, a.adapter)]):
    llm = HFLLM(a.model, adapter)
    for mode, guard in (("", True), ("_raw", False)):
        if mode and not a.raw:
            continue
        name = mname + mode
        agent = Agent(llm, ToolRegistry(BM25Index([])), max_steps=3, use_guardrails=guard, prompt=QUERY_PROMPT)
        res[name] = {}
        for s in a.sets:
            path = ROOT / "data" / ("blind" if s.startswith("blind") else "benchmark") / f"{s}.jsonl"
            cases = load_cases(path)
            cases = cases[: a.limit] if a.limit else cases
            t0 = time.time()
            r = evaluate(agent, cases)
            res[name][s] = {"summary": r["summary"], "rows": r["rows"], "seconds": round(time.time() - t0)}
            print(name, s, json.dumps(r["summary"])[:300], flush=True)
    del llm, agent
    import gc, torch
    gc.collect(); torch.cuda.empty_cache()
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(res, indent=1, default=str))
print("wrote", a.out)

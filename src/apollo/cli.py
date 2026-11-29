"""Single entry point:  python -m apollo.cli ask "..."  |  python -m apollo.cli eval --variant rag"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import QUERY_PROMPT, Agent
from .benchmark import evaluate, load_cases
from .llm import LlamaServerLLM
from .rag import build_retriever
from .retrieval import BM25Index, load_corpus
from .tools import ToolRegistry

ROOT = Path(__file__).resolve().parents[2]


def build_agent(variant: str, corpus: Path, url=None, max_steps=3, raw: bool = False) -> Agent:
    """raw=True is the ablation: same model, prompt and tool registry, but the input checks, forced lookups, profile route and output checks are off."""
    if variant == "rules":  # no language model: guardrails + parser + tools only (what runs on Vercel)
        from .rules_llm import RulesOnlyLLM
        return Agent(RulesOnlyLLM(), ToolRegistry(BM25Index([])), max_steps=max_steps, use_guardrails=True, prompt=QUERY_PROMPT)
    llm = LlamaServerLLM(url=url)
    if not llm.available():
        sys.exit(f"No model server at {llm.url}. Start llama-server first (see README).")
    # variant: "base" = no tools/guardrails; "rag" = tools + guardrails
    if variant == "base":
        return Agent(llm, None, max_steps=0, use_guardrails=False)
    if variant.startswith("query"):  # sports data and analytics agent: no paper corpus needed
        reg = ToolRegistry(BM25Index([]))
        return Agent(llm, reg, max_steps=max_steps, use_guardrails=not raw, prompt=QUERY_PROMPT)
    # optional research-paper search (not part of the main APOLLO scope)
    ret = build_retriever(corpus, ROOT / "data" / "papers" / "papers.jsonl", dense=(variant not in ("tools", "rag-bm25")))
    reg = ToolRegistry(ret.bm25, retriever=ret)
    return Agent(llm, reg, max_steps=max_steps, use_guardrails=True, fewshot=variant.endswith("fewshot"), prompt=QUERY_PROMPT if variant.startswith("query") else None)


def web_command(url: str, confirm: bool, remember: bool, as_json: bool) -> int:
    """Read-only: fetch a page under the web policy and print only the cleaned table cells and what was removed. No model involved."""
    import urllib.parse
    from . import safeweb
    pol = safeweb.Policy.load()
    try:
        try:
            res = safeweb.ingest_url(url, pol, confirm)
        except safeweb.NeedsConfirmation as e:
            if confirm or not sys.stdin.isatty():
                print(f"NEEDS CONFIRMATION: {e}  (re-run with --confirm)", file=sys.stderr)
                return 2
            if input(f"{e}\nFetch it anyway? [y/N] ").strip().lower() != "y":
                print("Not fetched.", file=sys.stderr)
                return 2
            confirm = True
            res = safeweb.ingest_url(url, pol, True)
        if confirm and remember:
            pol.remember(urllib.parse.urlsplit(url).hostname)
    except safeweb.Blocked as e:
        print(f"BLOCKED: {e}", file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps(res, indent=2, default=str))
        return 0
    rep = res.get("report", {})
    print(f"{res.get('final_url')}  ({res.get('content_type')}, {max(len(res.get('hops') or []) - 1, 0)} redirect(s))")
    for i, t in enumerate(res.get("tables", []), 1):
        print(f"\nTable {i}: {len(t['rows'])} rows")
        print(" | ".join(t["header"]))
        for r in t["rows"][:10]:
            print(" | ".join(r))
        if len(t["rows"]) > 10:
            print(f"... {len(t['rows']) - 10} more rows (use --json for all)")
    if not res.get("tables"):
        print("\nNo usable tables found.")
    print(f"\nRemoved/flagged: {rep.get('flags') or 'nothing'}")
    return 0


CHAT_HELP = """Ask any UNC data question. Follow-ups work ("what about 2024?", "and on 3rd and short?").
  /default football|men's lacrosse|women's lacrosse|off   default program when a question names none (saved)
  /remember TEXT   save a note   /notes   list notes   /forget N|all   remove notes
  /memory          show what I'm holding   /reset   forget this chat's context   /clearall   clear context, default and notes
  /help   /quit"""


def chat_turn(agent, mem, line: str) -> str:
    """One turn of `apollo chat`. Returns the text to print (empty string to print nothing)."""
    import re as _re
    from . import guardrails, sanitize
    line = (line or "").strip()
    if not line:
        return ""
    if line.startswith("/"):
        cmd, _, arg = line[1:].partition(" ")
        cmd = cmd.lower()
        return {"help": lambda: CHAT_HELP, "reset": lambda: (mem.reset() or "This chat's context cleared."), "default": lambda: mem.set_default(arg),
                "remember": lambda: mem.remember(arg), "notes": mem.list_notes, "forget": lambda: mem.forget(arg), "memory": mem.summary,
                "clearall": mem.clear_everything}.get(cmd, lambda: f"Unknown command /{cmd}. Type /help.")()
    if _re.search(r"\bwhat (do|did) you (remember|know|have saved)\b|\bwhat have i (told|asked)\b|\bwhat('s| is) (saved|stored|in your memory)\b", line, _re.I):
        return mem.summary() + ("\n" + mem.list_notes() if mem.notes else "")
    if sanitize.tag_payload(line):
        return guardrails.MSG_HIDDEN
    if guardrails.injection_in(line):
        return guardrails.MSG_INJECTION
    q, note = mem.resolve(line)
    tr = agent.run(q)
    res = tr.steps[0].get("result") if tr.steps else None
    if not tr.refused and isinstance(res, dict) and res.get("interpreted_as") and "error" not in res:
        mem.record(q, res["interpreted_as"])
    return (note + "\n" if note else "") + tr.answer


def chat_loop(agent) -> None:
    from .memory import Memory
    mem = Memory()
    print("APOLLO chat (type /help, /quit to leave). Context from this chat is kept in memory only and is cleared when you quit.")
    if mem.prefs.get("default_program") or mem.notes:
        print(mem.summary().splitlines()[0] + f"; {len(mem.notes)} note(s) saved.")
    while True:
        try:
            line = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if line.strip().lower() in ("/quit", "/exit", "quit", "exit"):
            return
        out = chat_turn(agent, mem, line)
        if out:
            print(out + "\n")


def main(argv=None):
    p = argparse.ArgumentParser(prog="apollo")
    p.add_argument("--corpus", type=Path, default=ROOT / "data" / "corpus")
    p.add_argument("--url", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask"); a.add_argument("question"); a.add_argument("--variant", default="query")
    e = sub.add_parser("eval"); e.add_argument("--variant", default="query")
    e.add_argument("--cases", type=Path, nargs="+", default=[ROOT / "data" / "benchmark" / "dev.jsonl"])
    e.add_argument("--tag", default="dev")
    e.add_argument("--raw", action="store_true", help="ablation: model + tools only, guardrails and forced lookups off")
    e.add_argument("--out", type=Path, default=None)
    sub.add_parser("chat", help="interactive chat with follow-up memory (kept in memory for the session)")
    w = sub.add_parser("web", help="fetch a school page under the allow list and show only the cleaned tables")
    w.add_argument("url"); w.add_argument("--confirm", action="store_true", help="you confirm a host outside the allow list")
    w.add_argument("--remember", action="store_true", help="remember a confirmed host"); w.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.cmd == "web":
        return web_command(args.url, args.confirm, args.remember, args.json)
    agent = build_agent(getattr(args, "variant", "query"), args.corpus, args.url, raw=getattr(args, "raw", False))
    if args.cmd == "chat":
        return chat_loop(agent)
    if args.cmd == "ask":
        tr = agent.run(args.question)
        print(json.dumps({"answer": tr.answer, "steps": tr.steps}, indent=2, default=str))
    else:
        res = evaluate(agent, [c for f in args.cases for c in load_cases(f)])
        out = args.out or ROOT / "results" / f"eval_{args.tag}_{args.variant}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=2))
        print(json.dumps(res["summary"], indent=2)); print(f"wrote {out}")


if __name__ == "__main__":
    sys.exit(main() or 0)

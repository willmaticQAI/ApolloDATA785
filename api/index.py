"""Vercel entry point: serves the page and the API from one Python function, in rules-only mode (no language model).

Vercel's functions are short-lived and small, so the 1.4 GB model server cannot run there. This runs the same guardrails, parser, data
and tools with `apollo.rules_llm.RulesOnlyLLM` standing in for the model. vercel.json rewrites every path to /api/index?p=<path>.
"""
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

if not os.environ.get("APOLLO_SERVER_URL"):
    os.environ["APOLLO_NO_MODEL"] = "1"      # no remote model configured: rules-only mode
# with APOLLO_SERVER_URL (and APOLLO_SERVER_KEY) set, the full system runs and falls back to rules-only if the server is down
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from apollo import web  # noqa: E402


class handler(web.Handler):
    def _route(self):
        p = parse_qs(urlsplit(self.path).query).get("p", [""])[0]
        self.path = "/" + p.lstrip("/")

    def do_GET(self):
        self._route()
        super().do_GET()

    def do_POST(self):
        self._route()
        super().do_POST()

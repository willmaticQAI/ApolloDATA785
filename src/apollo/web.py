"""Browser UI for APOLLO: a small standard-library HTTP server in front of the same agent the terminal uses.

    PYTHONPATH=src python -m apollo.web [--host 127.0.0.1] [--port 8000]      (needs the model server on :8080, see README)

Endpoints:  GET /  (the page)   GET /api/status   GET /api/results   POST /api/ask {question, session}   POST /api/reset {session}
Nothing is stored on the server: follow-up context is kept by the browser and sent back with each question.
APOLLO_NO_MODEL=1 runs the same guardrails, parser, data and tools with no language model (rules-only mode, used on Vercel).
Environment: APOLLO_WEB_ACCESS_CODE (optional; if set, the page shows a password-only login form and keeps a cookie; HTTP Basic auth with any user name also works),
APOLLO_SERVER_URL (model server, default http://127.0.0.1:8080), APOLLO_WEB_RATE (questions per minute per client, default 12).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
from urllib.parse import parse_qs
import hmac
import json
import os
import re
import sys
import tempfile
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "web"
MAX_Q = 500

# Web sessions never read or write the saved default program / notes of the terminal chat.
os.environ.setdefault("APOLLO_MEMORY_DIR", tempfile.mkdtemp(prefix="apollo-web-"))

from .agent import QUERY_PROMPT, Agent  # noqa: E402
from .llm import LlamaServerLLM  # noqa: E402
from .memory import Memory  # noqa: E402
from .retrieval import BM25Index  # noqa: E402
from .rules_llm import RulesOnlyLLM  # noqa: E402
from .tools import ToolRegistry  # noqa: E402
from . import guardrails, sanitize  # noqa: E402

_lock = threading.Lock()            # one question at a time: the model server is single-stream on a small machine
_hits = defaultdict(deque)          # client -> recent request times
_agent = None


RULES_ONLY = os.environ.get("APOLLO_NO_MODEL", "").lower() in ("1", "true", "yes")   # force rules-only mode (no language model)
_agents: dict = {}
_health = [0.0, False]


def model_up() -> bool:
    """Is a model server reachable? Cached for 15 s so a remote check does not slow every question."""
    if RULES_ONLY:
        return False
    if time.time() - _health[0] > 15:
        try:
            _health[1] = LlamaServerLLM().available()
        except Exception:
            _health[1] = False
        _health[0] = time.time()
    return _health[1]


def _mode() -> str:
    return "model" if model_up() else "rules"


def agent() -> Agent:
    """The full system when a model server answers; otherwise the same agent with the rules-only router, so the page never breaks."""
    mode = _mode()
    if mode not in _agents:
        llm = LlamaServerLLM(timeout=25.0) if mode == "model" else RulesOnlyLLM()
        _agents[mode] = Agent(llm, ToolRegistry(BM25Index([])), max_steps=3, use_guardrails=True, prompt=QUERY_PROMPT)
    return _agents[mode]


_CTX_KEYS = ("sport", "season", "opponent", "intent", "player", "team")


def _clean_turns(turns) -> list:
    """Follow-up context is held by the browser and sent back with each question, so any server instance can answer it (serverless-safe)."""
    out = []
    for t in (turns if isinstance(turns, list) else [])[-6:]:
        if isinstance(t, dict) and isinstance(t.get("q"), str) and isinstance(t.get("ctx"), dict):
            ctx = {k: t["ctx"].get(k) for k in _CTX_KEYS}
            if all(v is None or isinstance(v, (str, int)) for v in ctx.values()):
                out.append({"q": t["q"][:MAX_Q], "ctx": ctx})
    return out


def _memory(turns) -> Memory:
    mem = Memory()
    mem.prefs, mem.notes = {}, []   # web chats keep follow-up context only
    mem.turns = _clean_turns(turns)
    return mem


def _short(v, n=1400):
    s = json.dumps(v, default=str, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + f" ... ({len(s) - n} more characters)"


def answer(question: str, turns=None) -> dict:
    """Same turn as `apollo chat`, but returns the trace so the page can show the work."""
    q = re.sub(r"\s+", " ", question).strip()
    if not q:
        return {"error": "Type a question first."}
    if len(q) > MAX_Q:
        return {"error": f"Questions are limited to {MAX_Q} characters."}
    if q.startswith("/"):
        if q.lower() == "/reset":
            return {"answer": "This chat's context cleared.", "steps": [], "refused": False, "flags": [], "latency_s": 0, "turns": []}
        return {"answer": "Slash commands are for the terminal chat. Just ask a question.", "steps": [], "refused": False, "flags": [], "latency_s": 0}
    t0 = time.time()
    if sanitize.tag_payload(q):
        return {"answer": guardrails.MSG_HIDDEN, "steps": [], "refused": True, "flags": ["hidden text"], "latency_s": 0, "guardrail": "input", "turns": _clean_turns(turns)}
    if guardrails.injection_in(q):
        return {"answer": guardrails.MSG_INJECTION, "steps": [], "refused": True, "flags": ["prompt injection"], "latency_s": 0, "guardrail": "input", "turns": _clean_turns(turns)}
    with _lock:
        mem = _memory(turns)
        eff, note = mem.resolve(q)
        ag = agent()
        tr = ag.run(eff)
        if tr.answer.startswith("(model error"):          # the remote model failed mid-question: answer with the rules-only router instead
            _health[:] = [time.time(), False]
            tr = agent().run(eff)
        res = tr.steps[0].get("result") if tr.steps else None
        if not tr.refused and isinstance(res, dict) and res.get("interpreted_as") and "error" not in res:
            mem.record(eff, res["interpreted_as"])
    steps = []
    for st in tr.steps:
        steps.append({"tool": st.get("tool"), "arguments": st.get("arguments"), "error": st.get("error"),
                      "interpreted_as": (st.get("result") or {}).get("interpreted_as") if isinstance(st.get("result"), dict) else None,
                      "result": _short(st.get("result")) if "result" in st else None})
    return {"answer": tr.answer, "note": note, "steps": steps, "refused": tr.refused, "flags": tr.flags,
            "latency_s": round(time.time() - t0, 2), "guardrail": "decline" if tr.refused else None, "turns": mem.turns, "mode": _mode()}


def results() -> dict:
    """Headline results for the Results tab. Every figure is copied from a file in results/ or docs/ (named in `src`)."""
    return {
        "tool_design": {"src": "docs/faq.md, results/", "rows": [["No tools", 0], ["Many structured tools", 9], ["Many tools + examples", 39], ["One natural-language tool + parser", 97]],
                        "note": "Share of a 66-question set answered correctly as the tool design changed. Same model every time."},
        "honesty_ladder": {"src": "results/RESULTS.md, docs/blind_test.md", "rows": [
            ["Tuned sets (289 questions, fixed after seeing misses)", 100], ["Fresh v4 set, first run", 88], ["Fresh v5 set, first run", 91],
            ["Blind set, frozen code (39 of 57)", 68], ["Blind set, after fixes (post hoc)", 89.5]],
            "note": "Tuned sets compare systems; they are not accuracy. The blind score is the honest held-out number."},
        "finetune": {"src": "results/STATS.md, results/hf_ablation_v2.json", "cols": ["Full system", "Guardrails off"],
                     "rows": [["FP16 base", 100, 71.6], ["+ LoRA adapter v1", 100, 83.4], ["+ LoRA adapter v2", 100, 90.7]],
                     "note": "Fine-tuning helps the bare model, but the deterministic guardrails already cover what it learns, so the full system is unchanged."},
        "resources": {"src": "results/eval_ram20_query.json", "rows": [["Model file", "442 MiB (2-bit) vs about 3.4 GB FP16"], ["Model server memory", "about 1.4 GB, no GPU"],
                                                                        ["Mean latency", "0.47 s per question (M2 laptop, 8 GB)"]]},
    }


def _is_local(host: str) -> bool:
    return host in ("127.0.0.1", "::1", "localhost")


class Handler(BaseHTTPRequestHandler):
    server_version = "APOLLO"

    def log_message(self, fmt, *a):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % a))

    def _send(self, code, body: bytes, ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode())

    def _token(self) -> str:
        return hmac.new(os.environ["APOLLO_WEB_ACCESS_CODE"].encode(), b"apollo-web-session", hashlib.sha256).hexdigest()

    def _authed(self) -> bool:
        code = os.environ.get("APOLLO_WEB_ACCESS_CODE")
        if not code:
            return True
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "apollo_auth" and hmac.compare_digest(v.encode(), self._token().encode()):
                return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                given = base64.b64decode(h[6:]).decode().partition(":")[2]
                return hmac.compare_digest(given.encode(), code.encode())
            except Exception:
                return False
        return False

    def _login_page(self, code=401, error=False):
        msg = '<p class="err">That password is not right.</p>' if error else ""
        html = ("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                "<title>APOLLO</title><style>body{font:16px system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;background:#f5f7fa;color:#13294b}"
                "form{background:#fff;padding:2rem;border-radius:12px;box-shadow:0 2px 12px #0002;width:min(92vw,340px)}h1{margin:0 0 .25rem;font-size:1.4rem}"
                "p{margin:.25rem 0 1rem;color:#555}input,button{width:100%;box-sizing:border-box;padding:.7rem;font-size:1rem;border-radius:8px;border:1px solid #9aa7b8}"
                "button{margin-top:.75rem;background:#4b9cd3;color:#fff;border:0;cursor:pointer}.err{color:#b00020}</style>"
                "<form method=post action=/login><h1>APOLLO</h1><p>Enter the password to continue.</p>" + msg +
                "<input type=password name=password placeholder=Password autofocus autocomplete=current-password required><button type=submit>Continue</button></form></html>")
        self._send(code, html.encode(), "text/html; charset=utf-8")

    def _login(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1024:
            return self._json(413, {"error": "Request too large."})
        dq, now = _hits["login:" + self._client()], time.time()
        while dq and now - dq[0] > 60:
            dq.popleft()
        if len(dq) >= 10:
            return self._json(429, {"error": "Too many attempts; wait a minute."})
        dq.append(now)
        given = parse_qs(self.rfile.read(n).decode("utf-8", "replace")).get("password", [""])[0]
        code = os.environ.get("APOLLO_WEB_ACCESS_CODE", "")
        if not code or not hmac.compare_digest(given.encode(), code.encode()):
            return self._login_page(401, error=True)
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        self._send(303, b"", "text/plain", {"Location": "/", "Set-Cookie": f"apollo_auth={self._token()}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800{secure}"})

    def _gate(self) -> bool:
        if self._authed():
            return True
        if self.command == "GET" and self.path.split("?")[0] == "/":
            self._login_page()
        else:
            self._send(401, b"Access code required.", "text/plain")
        return False

    def _client(self) -> str:
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

    def do_GET(self):
        if not self._gate():
            return
        path = self.path.split("?")[0]
        if path == "/api/status":
            m = _mode()
            return self._json(200, {"model": True, "mode": m, "max_question_chars": MAX_Q,
                                    "model_name": "Rules-only mode (no language model)" if m == "rules" else "Ternary Bonsai 1.7B (2-bit)"})
        if path == "/api/results":
            return self._json(200, results())
        files = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "application/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in files:
            name, ctype = files[path]
            return self._send(200, (STATIC / name).read_bytes(), ctype)
        self._send(404, b"Not found.", "text/plain")

    def do_POST(self):
        if self.path.split("?")[0] == "/login":
            return self._login()
        if not self._gate():
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n > 4096:
            return self._json(413, {"error": "Request too large."})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._json(400, {"error": "Bad request."})
        if self.path == "/api/reset":
            return self._json(200, {"ok": True})
        if self.path != "/api/ask":
            return self._json(404, {"error": "Not found."})
        limit, now, dq = int(os.environ.get("APOLLO_WEB_RATE", "12")), time.time(), _hits[self._client()]
        while dq and now - dq[0] > 60:
            dq.popleft()
        if len(dq) >= limit:
            return self._json(429, {"error": "Too many questions; wait a few seconds."})
        dq.append(now)
        try:
            self._json(200, answer(str(body.get("question", "")), body.get("turns")))
        except Exception as e:  # never leak a traceback to the page
            sys.stderr.write(f"ask failed: {type(e).__name__}: {e}\n")
            self._json(500, {"error": "Something went wrong answering that."})


def main(argv=None):
    p = argparse.ArgumentParser(prog="apollo.web")
    p.add_argument("--host", default=os.environ.get("APOLLO_WEB_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", os.environ.get("APOLLO_WEB_PORT", "8000"))))
    a = p.parse_args(argv)
    if not _is_local(a.host) and not os.environ.get("APOLLO_WEB_ACCESS_CODE"):
        print("note: listening on a non-local address with no APOLLO_WEB_ACCESS_CODE; anyone who can reach it can use it.", file=sys.stderr)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"APOLLO web on http://{a.host}:{a.port}  (mode: {_mode()})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

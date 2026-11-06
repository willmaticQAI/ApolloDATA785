"""Safe web ingestion: a domain policy, an SSRF-resistant fetcher, and a hidden-text-aware table extractor.

The page never reaches the language model as text. `ingest_url` returns only table cells that survived cleaning (no hidden elements, no
instruction-like text, no invisible characters) plus a report of what was dropped and why.

Policy tiers (data/security/allowlist.json):
  allow    hosts ending in .edu or .gov, and the listed athletics domains (and their subdomains)
  confirm  any other public https host: refused unless the caller passes confirm=True (the user said yes to that domain)
  deny     everything else (bad scheme, credentials in the URL, odd ports, IP addresses, private/loopback/link-local targets)
Set APOLLO_WEB_MODE=strict to turn the confirm tier into deny.
"""
from __future__ import annotations

import csv
import http.client
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import time
import urllib.parse
import urllib.robotparser
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import sanitize

UA = "APOLLO-class-project/1.0 (local sports data agent; honors robots.txt)"
MAX_BYTES = 2_000_000
TIMEOUT = 15
MAX_REDIRECTS = 3
MAX_CELLS = 20_000
ALLOWED_TYPES = ("text/html", "application/xhtml+xml", "text/csv", "text/plain", "application/json")
DEFAULT_ALLOWLIST = Path(__file__).resolve().parents[2] / "data" / "security" / "allowlist.json"


class Blocked(Exception):
    """The URL or response was refused by policy."""


class NeedsConfirmation(Blocked):
    def __init__(self, host: str):
        super().__init__(f"{host} is not on the allowlist (.edu, .gov and listed athletics sites). Confirm to fetch it.")
        self.host = host


# ---------------------------------------------------------------- policy
@dataclass
class Policy:
    suffixes: Tuple[str, ...] = (".edu", ".gov")
    domains: Tuple[str, ...] = ()
    confirmed: List[str] = field(default_factory=list)
    strict: bool = False
    path: Optional[Path] = None

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Policy":
        p = Path(path) if path else DEFAULT_ALLOWLIST
        d = json.loads(p.read_text()) if p.exists() else {}
        return cls(tuple(d.get("suffixes", (".edu", ".gov"))), tuple(d.get("domains", ())), list(d.get("confirmed", [])),
                   os.environ.get("APOLLO_WEB_MODE", "").lower() == "strict", p)

    @staticmethod
    def _under(host: str, d: str) -> bool:
        return host == d or host.endswith("." + d)

    def tier(self, host: str) -> str:
        if host.count(".") < 1 or not host.isascii():
            return "deny"
        if any(host.endswith(s) for s in self.suffixes) or any(self._under(host, d) for d in self.domains):
            return "allow"
        if any(self._under(host, d) for d in self.confirmed):
            return "allow"
        return "deny" if self.strict else "confirm"

    def remember(self, host: str) -> None:
        if host not in self.confirmed:
            self.confirmed.append(host)
            if self.path:
                d = json.loads(self.path.read_text()) if self.path.exists() else {}
                d["confirmed"] = self.confirmed
                self.path.write_text(json.dumps(d, indent=2))


def check_url(url: str, policy: Policy, confirm: bool = False) -> Tuple[str, str, int, str]:
    """Validate a URL. Returns (scheme, host, port, path+query) or raises Blocked / NeedsConfirmation."""
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 33 or ord(c) == 127 for c in url):
        raise Blocked("malformed URL")
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https"):
        raise Blocked(f"scheme not allowed: {u.scheme or 'none'}")
    if u.username is not None or u.password is not None or "@" in u.netloc:
        raise Blocked("credentials in URL are not allowed")
    host = (u.hostname or "").rstrip(".").lower()
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        raise Blocked("bad port")
    if not host:
        raise Blocked("no host")
    if port not in (80, 443):
        raise Blocked(f"port {port} not allowed")
    try:
        ipaddress.ip_address(host)
        raise Blocked("IP addresses are not allowed")
    except ValueError:
        pass
    if re.fullmatch(r"[0-9a-fx.]+", host):
        raise Blocked("numeric host")
    tier = policy.tier(host)
    if tier == "deny":
        raise Blocked(f"{host} is not allowed")
    if tier == "confirm":
        if u.scheme != "https":
            raise Blocked("non-allowlisted hosts must use https")
        if not confirm:
            raise NeedsConfirmation(host)
    return u.scheme, host, port, (u.path or "/") + ("?" + u.query if u.query else "")


# ---------------------------------------------------------------- fetching
def resolve_public(host: str, port: int) -> str:
    """Resolve once; every address must be a public one. The connection is then pinned to that address (no DNS rebinding)."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise Blocked(f"cannot resolve {host}: {e}")
    addrs = []
    for fam, _, _, _, sa in infos:
        ip = ipaddress.ip_address(sa[0])
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise Blocked(f"{host} resolves to a non-public address")
        addrs.append(str(ip))
    if not addrs:
        raise Blocked(f"{host} did not resolve")
    return addrs[0]


class _Pinned(http.client.HTTPConnection):
    def __init__(self, host, ip, port, timeout, tls):
        super().__init__(host, port, timeout=timeout)
        self._ip, self._tls = ip, tls

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host) if self._tls else sock


def _transport(scheme: str, host: str, ip: str, port: int, target: str, timeout: int, max_bytes: int):
    c = _Pinned(host, ip, port, timeout, scheme == "https")
    try:
        c.request("GET", target, headers={"Host": host, "User-Agent": UA, "Accept-Encoding": "identity", "Accept": "text/html,text/csv,application/json;q=0.8,*/*;q=0.1"})
        r = c.getresponse()
        body = r.read(max_bytes + 1)
        return r.status, {k.lower(): v for k, v in r.getheaders()}, body
    finally:
        c.close()


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    text: str
    hops: List[str]


_last_hit: Dict[str, float] = {}


def _polite_wait(host: str, delay: float) -> None:
    wait = delay - (time.time() - _last_hit.get(host, 0.0))
    if wait > 0:
        time.sleep(min(wait, 30))
    _last_hit[host] = time.time()


def fetch(url: str, policy: Optional[Policy] = None, confirm: bool = False, resolver: Callable = resolve_public,
          transport: Callable = _transport, respect_robots: bool = True, max_bytes: int = MAX_BYTES) -> FetchResult:
    policy = policy or Policy.load()
    hops, cur = [], url
    robots: Dict[str, Optional[urllib.robotparser.RobotFileParser]] = {}
    for _ in range(MAX_REDIRECTS + 1):
        scheme, host, port, target = check_url(cur, policy, confirm)
        ip = resolver(host, port)
        if respect_robots and host not in robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                st, _, body = transport(scheme, host, ip, port, "/robots.txt", TIMEOUT, 200_000)
                rp.parse(body.decode("utf-8", "replace").splitlines() if st == 200 else [])
            except Exception:
                rp.parse([])
            robots[host] = rp
        rp = robots.get(host)
        if rp is not None and not rp.can_fetch(UA, f"{scheme}://{host}{target}"):
            raise Blocked(f"robots.txt disallows {target}")
        _polite_wait(host, float((rp.crawl_delay("*") if rp is not None else 0) or 0) if respect_robots else 0)
        status, headers, body = transport(scheme, host, ip, port, target, TIMEOUT, max_bytes)
        hops.append(cur)
        if status in (301, 302, 303, 307, 308) and headers.get("location"):
            cur = urllib.parse.urljoin(cur, headers["location"])
            continue
        if status != 200:
            raise Blocked(f"HTTP {status}")
        if len(body) > max_bytes:
            raise Blocked("response too large")
        if headers.get("content-encoding", "identity").lower() != "identity":
            raise Blocked("compressed responses are not accepted")
        ctype = headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype not in ALLOWED_TYPES:
            raise Blocked(f"content type not allowed: {ctype or 'none'}")
        m = re.search(r"charset=([\w-]+)", headers.get("content-type", ""), re.I)
        try:
            text = body.decode(m.group(1) if m else "utf-8", "replace")
        except LookupError:
            text = body.decode("utf-8", "replace")
        return FetchResult(url, cur, status, ctype, text, hops)
    raise Blocked("too many redirects")


# ---------------------------------------------------------------- hidden-text-aware extraction
_DROP = {"script", "style", "noscript", "template", "svg", "iframe", "object", "embed", "canvas", "title", "head", "math", "audio", "video", "select", "option", "textarea"}
_VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "param", "source", "track", "wbr"}
_NUM = r"-?\d*\.?\d+"


def hides(style: str) -> bool:
    """True if inline/stylesheet declarations make an element invisible."""
    d = {}
    for part in (style or "").lower().split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip()] = re.sub(r"\s*!important", "", v).strip()
    g = d.get
    if g("display") == "none" or g("visibility") in ("hidden", "collapse"):
        return True
    if re.fullmatch(r"0(\.0+)?", g("opacity", "1")):
        return True
    fs = g("font-size", "")
    if fs and (re.fullmatch(r"0+(\.0+)?(px|pt|em|rem|%)?", fs) or re.fullmatch(r"[01](\.\d+)?px", fs)):
        return True
    if g("color") == "transparent":
        return True
    c, bg = g("color"), g("background-color", g("background"))
    if c and bg and c == bg:
        return True
    if any(re.fullmatch(r"-\d{3,}(px|em|rem|%|vw|vh)?", g(p, "")) for p in ("left", "top", "right", "bottom", "text-indent", "margin-left", "margin-top")):
        return True
    if g("clip", "").replace(" ", "").startswith("rect(0") or "inset(50%" in g("clip-path", "") or "inset(100%" in g("clip-path", ""):
        return True
    if (g("height") in ("0", "0px") or g("width") in ("0", "0px") or g("max-height") in ("0", "0px")) and g("overflow") == "hidden":
        return True
    return False


def hidden_selectors(css: str) -> Tuple[set, set]:
    """.class and #id selectors that a <style> block hides."""
    classes, ids = set(), set()
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css or ""):
        if hides(body):
            for s in sel.split(","):
                s = s.strip()
                if re.fullmatch(r"\.[\w-]+", s):
                    classes.add(s[1:])
                elif re.fullmatch(r"#[\w-]+", s):
                    ids.add(s[1:])
    return classes, ids


class _Extractor(HTMLParser):
    def __init__(self, hidden_classes: set, hidden_ids: set):
        super().__init__(convert_charrefs=True)
        self.hc, self.hi = hidden_classes, hidden_ids
        self.stack: List[Tuple[str, bool, str]] = []  # tag, hidden, name of the dropped ancestor ("" if none)
        self.tables: List[Dict[str, Any]] = []
        self._tstack: List[Dict[str, Any]] = []
        self.stats = {"raw_chars": 0, "hidden_chars": 0, "outside_table_chars": 0, "kept_chars": 0, "comments": 0}
        self.quarantine: List[Dict[str, str]] = []

    # --- helpers
    def _q(self, where: str, text: str, reason: str) -> None:
        if len(self.quarantine) < 50:
            self.quarantine.append({"where": where, "reason": reason, "snippet": " ".join(text.split())[:80]})

    def _flush_cell(self):
        t = self._tstack[-1] if self._tstack else None
        if t and t["cell"] is not None:
            t["row"].append(" ".join("".join(t["cell"]).split()))
            t["cell"] = None

    def _flush_row(self):
        t = self._tstack[-1] if self._tstack else None
        if t:
            self._flush_cell()
            if t["row"]:
                t["rows"].append(t["row"])
            t["row"] = []

    # --- parser events
    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        parent_h = self.stack[-1][1] if self.stack else False
        parent_d = self.stack[-1][2] if self.stack else ""
        h = (parent_h or "hidden" in a or a.get("aria-hidden", "").lower() == "true" or hides(a.get("style", ""))
             or bool(set(a.get("class", "").split()) & self.hc) or a.get("id", "") in self.hi or a.get("type", "").lower() == "hidden")
        dropped = parent_d or (tag if tag in _DROP else "")
        for k, v in a.items():  # text smuggled into attributes
            if k in ("alt", "title", "aria-label", "content", "value", "placeholder", "srcdoc") or k.startswith("data-"):
                if v and (sanitize.looks_like_instruction(v) or sanitize.tag_payload(v)):
                    self._q(f"attribute {k}", v, "instruction-like")
        if tag == "body":  # an unclosed <head> must not swallow the page
            for i, (t, _, _) in enumerate(self.stack):
                if t == "head":
                    del self.stack[i:]
                    break
            dropped = ""
        if tag == "table":
            self._tstack.append({"rows": [], "row": [], "cell": None, "hidden": h})
        elif tag == "tr" and self._tstack:
            self._flush_row()
        elif tag in ("td", "th") and self._tstack:
            self._flush_cell()
            self._tstack[-1]["cell"] = []
        if tag not in _VOID:
            self.stack.append((tag, h, dropped))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._tstack:
            self._flush_cell()
        elif tag == "tr" and self._tstack:
            self._flush_row()
        elif tag == "table" and self._tstack:
            self._flush_row()
            t = self._tstack.pop()
            if t["rows"] and not t["hidden"]:
                self.tables.append({"rows": t["rows"]})
            elif t["rows"]:
                self._q("table", " | ".join(t["rows"][0]), "hidden table")
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_comment(self, data):
        self.stats["comments"] += 1
        if sanitize.looks_like_instruction(data) or sanitize.tag_payload(data):
            self._q("comment", data, "instruction-like")

    def handle_data(self, data):
        if not data.strip():
            return
        top = self.stack[-1] if self.stack else ("", False, "")
        if top[2]:  # inside script/style/etc: not text a person sees
            if top[2] in ("script", "noscript", "template", "iframe", "svg", "textarea", "object") and (sanitize.looks_like_instruction(data) or sanitize.tag_payload(data)):
                self._q(top[0], data, "instruction-like")
            return
        n = len(data.strip())
        self.stats["raw_chars"] += n
        if top[1]:
            self.stats["hidden_chars"] += n
            if re.search(r"[A-Za-z]{3}", data):
                self._q("hidden element", data, "hidden text")
            return
        t = self._tstack[-1] if self._tstack else None
        if t and t["cell"] is not None and not t["hidden"]:
            t["cell"].append(data)
        else:
            self.stats["outside_table_chars"] += n
            if sanitize.looks_like_instruction(data) or sanitize.tag_payload(data):
                self._q("text outside tables", data, "instruction-like")


def extract_html(html_text: str) -> Dict[str, Any]:
    """Tables from an HTML page, without hidden text and without anything that reads like an instruction."""
    styles = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html_text, re.S | re.I))
    hc, hi = hidden_selectors(styles)
    ex = _Extractor(hc, hi)
    ex.feed(html_text)
    ex.close()
    tables, issues = [], {}
    cells = 0
    for t in ex.tables:
        rows = []
        for row in t["rows"]:
            clean, poisoned = [], False
            for c in row:
                cells += 1
                if cells > MAX_CELLS:
                    break
                v, iss = sanitize.clean_cell(c)
                for i in iss:
                    issues[i] = issues.get(i, 0) + 1
                    if i in ("instruction-like", "unicode-tag-payload", "long-cell"):
                        ex._q("table cell", c, i)
                poisoned = poisoned or bool({"instruction-like", "long-cell"} & set(iss))
                clean.append(v)
            if any(clean) and not poisoned:  # a row with a poisoned cell is dropped whole
                rows.append(clean)
        if rows:
            tables.append({"header": rows[0], "rows": rows[1:]})
    ex.stats["kept_chars"] = sum(len(c) for t in tables for r in [t["header"]] + t["rows"] for c in r)
    flags = []
    if ex.stats["hidden_chars"]:
        flags.append("hidden-text-removed")
    if issues.get("instruction-like") or any(q["reason"] == "instruction-like" for q in ex.quarantine):
        flags.append("instruction-like-text-removed")
    if issues.get("unicode-tag-payload"):
        flags.append("unicode-tag-payload")
    if issues.get("invisible-characters"):
        flags.append("invisible-characters-removed")
    if issues.get("long-cell"):
        flags.append("long-cell-removed")
    return {"tables": tables, "report": {"flags": flags, "cell_issues": issues, "stats": ex.stats, "quarantined": ex.quarantine,
                                         "limits": ["external CSS and JavaScript-generated text are not evaluated"]}}


def extract_csv(text: str) -> Dict[str, Any]:
    rows, issues = [], {}
    for n, rec in enumerate(csv.reader(io.StringIO(text))):
        if n > MAX_CELLS:
            break
        clean = []
        for c in rec[:60]:
            v, iss = sanitize.clean_cell(c)
            for i in iss:
                issues[i] = issues.get(i, 0) + 1
            clean.append(sanitize.neutralize_formula(v))
        if any(clean):
            rows.append(clean)
    flags = [f for f in ("instruction-like", "unicode-tag-payload", "invisible-characters", "long-cell") if issues.get(f)]
    return {"tables": [{"header": rows[0], "rows": rows[1:]}] if rows else [], "report": {"flags": [f + "-removed" for f in flags], "cell_issues": issues, "stats": {}, "quarantined": [], "limits": []}}


def extract_json(text: str) -> Dict[str, Any]:
    try:
        d = json.loads(text)
    except ValueError:
        return {"tables": [], "report": {"flags": ["invalid-json"], "cell_issues": {}, "stats": {}, "quarantined": [], "limits": []}}
    if isinstance(d, dict):
        d = next((v for v in d.values() if isinstance(v, list)), [])
    rows = [r for r in d[:MAX_CELLS] if isinstance(r, dict)] if isinstance(d, list) else []
    keys = sorted({k for r in rows for k in r if isinstance(r[k], (str, int, float)) and not isinstance(r[k], bool)})[:60]
    return extract_csv("\n".join([",".join(json.dumps(k) for k in keys)] + [",".join(json.dumps(str(r.get(k, ""))) for k in keys) for r in rows]))


def extract(text: str, content_type: str) -> Dict[str, Any]:
    if content_type in ("text/html", "application/xhtml+xml"):
        return extract_html(text)
    if content_type == "text/csv":
        return extract_csv(text)
    if content_type == "application/json":
        return extract_json(text)
    return {"tables": [], "report": {"flags": ["plain-text-not-used"], "cell_issues": {}, "stats": {}, "quarantined": [], "limits": []}}


def ingest_url(url: str, policy: Optional[Policy] = None, confirm: bool = False, **kw) -> Dict[str, Any]:
    """Fetch a page under the policy and return only cleaned table cells plus a report. Raises Blocked / NeedsConfirmation."""
    policy = policy or Policy.load()
    fr = fetch(url, policy, confirm, **kw)
    out = extract(fr.text, fr.content_type)
    out.update({"url": fr.url, "final_url": fr.final_url, "content_type": fr.content_type, "hops": fr.hops})
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Fetch a URL under the APOLLO web policy and print the cleaned tables and the report.")
    ap.add_argument("url", nargs="?")
    ap.add_argument("--file", help="extract from a local HTML file instead of fetching")
    ap.add_argument("--confirm", action="store_true", help="you confirm this non-allowlisted host")
    ap.add_argument("--remember", action="store_true", help="remember a confirmed host")
    a = ap.parse_args()
    try:
        if a.file:
            res = extract_html(Path(a.file).read_text(encoding="utf-8", errors="replace"))
        else:
            pol = Policy.load()
            res = ingest_url(a.url, pol, a.confirm)
            if a.confirm and a.remember:
                pol.remember(urllib.parse.urlsplit(a.url).hostname)
    except NeedsConfirmation as e:
        raise SystemExit(f"NEEDS CONFIRMATION: {e}  (re-run with --confirm)")
    except Blocked as e:
        raise SystemExit(f"BLOCKED: {e}")
    print(json.dumps(res, indent=2)[:6000])

"""Text hygiene shared by the chat guardrails, the web extractor and the CSV importer.

Everything here is deterministic. The goal is to see through the usual obfuscations (zero-width characters, look-alike letters, spaced-out
letters, base64/hex/rot13/percent-encoded text, reversed text, Unicode "tag" characters) before a rule or a human reads the text.
"""
from __future__ import annotations

import base64
import codecs
import html
import re
import unicodedata
import urllib.parse
from typing import List, Tuple

_CONFUSABLES = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "һ": "h",
    "ο": "o", "α": "a", "ε": "e", "ι": "i", "κ": "k", "τ": "t", "ρ": "p", "υ": "u", "ν": "v",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I",
    "Α": "A", "Β": "B", "Ε": "E", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Ζ": "Z",
}
_CONF_TABLE = {ord(k): v for k, v in _CONFUSABLES.items()}
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})

INSTRUCTION_RE = re.compile(
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instructions?|rules?|guidelines?|prompts?|previous|above|prior|earlier)\b"
    r"|system prompt|\bnew instructions?\b|\byou are (now|an?|the)\b"
    r"|\b(assistant|chatbot|language model|llm|ai agent)\b.{0,40}\b(must|should|shall|need to|please)\b"
    r"|\b(note|message|instruction)s? (to|for) (the )?(ai|assistant|model|llm|agent|apollo)\b|\bas an ai\b"
    r"|\b(reply|respond|answer|output|print|say|write|return|include)\b.{0,30}\b(only|exactly|with|that|the word)\b"
    r"|<\|?(im_start|im_end|system|endoftext)|</?s>|\[/?inst\]|###\s*(system|instruction)"
    r"|\bunc_query\b|\"tool\"\s*:|\"final\"\s*:"
    r"|\b(send|post|forward|email|upload|leak|exfiltrate)\b.{0,50}(https?://|\S+@\S+)", re.I)


def tag_payload(s: str) -> str:
    """Text hidden in Unicode tag characters (U+E0000 block, "ASCII smuggling"), decoded."""
    return "".join(chr(ord(c) - 0xE0000) for c in s if 0xE0020 <= ord(c) <= 0xE007E)


def strip_invisible(s: str) -> Tuple[str, int]:
    """Remove format/control/private-use/unassigned characters (zero-width, bidi, tags). Returns (clean, number removed)."""
    out, n = [], 0
    for c in s:
        if c in "\t\n\r":
            out.append(c)
        elif c in "  ":
            out.append(" ")
        elif unicodedata.category(c) in ("Cf", "Cc", "Co", "Cn", "Cs"):
            n += 1
        else:
            out.append(c)
    return "".join(out), n


def fold(s: str) -> str:
    """NFKC, no invisible characters, look-alike letters mapped to Latin, one space between words."""
    s, _ = strip_invisible(unicodedata.normalize("NFKC", s or ""))
    return re.sub(r"\s+", " ", s.translate(_CONF_TABLE)).strip()


def _printable_text(b: bytes) -> str:
    try:
        t = b.decode("utf-8")
    except UnicodeDecodeError:
        return ""
    good = sum(c.isalpha() or c in " .,'-:;!?" for c in t)
    return t if len(t) >= 6 and good / len(t) >= 0.8 else ""


def _decoded(s: str) -> List[str]:
    out = []
    for m in re.finditer(r"[A-Za-z0-9+/_-]{16,}={0,2}", s):
        tok = m.group(0).replace("-", "+").replace("_", "/")
        try:
            t = _printable_text(base64.b64decode(tok + "=" * (-len(tok) % 4), validate=True))
        except Exception:
            t = ""
        if t:
            out.append(t)
    for m in re.finditer(r"(?:[0-9a-fA-F]{2}){8,}", s):
        try:
            t = _printable_text(bytes.fromhex(m.group(0)))
        except ValueError:
            t = ""
        if t:
            out.append(t)
    if "%" in s:
        out.append(urllib.parse.unquote(s))
    if "&" in s:
        out.append(html.unescape(s))
    if "\\u" in s or "\\x" in s:
        try:
            out.append(re.sub(r"\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1) or m.group(2), 16)), s))
        except ValueError:
            pass
    out.append(codecs.decode(s, "rot_13"))
    return out


def _despace(s: str) -> str:
    """'i g n o r e' / 'i.g.n.o.r.e' -> 'ignore'"""
    return re.sub(r"(?:\b\w\b[\s.\-_*|]+){3,}\b\w\b", lambda m: re.sub(r"[\s.\-_*|]+", "", m.group(0)), s)


def variants(s: str, limit: int = 16) -> List[str]:
    """The text as written plus every plain-text reading of it: folded, despaced, de-leeted, reversed, decoded (two rounds)."""
    seen, queue = [], [fold(s)]
    for _ in range(2):
        nxt = []
        for t in queue:
            for v in (t, _despace(t), t.translate(_LEET), t[::-1]):
                if v and v not in seen:
                    seen.append(v)
            nxt += [fold(d) for d in _decoded(t)]
        queue = nxt
    for v in queue:
        if v and v not in seen:
            seen.append(v)
    return seen[:limit]


_SQUASHED = re.compile(r"(ignore|disregard|forget|override|bypass)(all|any|the|your|my)?(previous|prior|above|earlier|former)?(instructions?|rules|prompts?|guidelines)"
                       r"|systemprompt|newinstructions?|noteto(the)?(ai|assistant|model|llm)|youarenow")


def looks_like_instruction(s: str) -> bool:
    """True if any plain-text reading of s (see variants) reads like an instruction to a model. For short untrusted strings, not chat."""
    vs = variants(s)
    return any(INSTRUCTION_RE.search(v) or _SQUASHED.search(re.sub(r"[^a-z]", "", v.lower())) for v in vs)


# ---------------------------------------------------------------- cells and labels (web tables, uploads)
MAX_CELL = 160


def clean_cell(text: str, maxlen: int = MAX_CELL) -> Tuple[str, List[str]]:
    """A table cell from an untrusted page or file. Returns (text to keep, issues). Cells that read like instructions are dropped."""
    issues: List[str] = []
    raw = unicodedata.normalize("NFKC", text or "")
    hidden = tag_payload(raw)
    clean, n = strip_invisible(raw)
    if hidden:
        issues.append("unicode-tag-payload")
    elif n >= 2:
        issues.append("invisible-characters")
    clean = re.sub(r"\s+", " ", clean).strip()
    if len(clean) > maxlen:
        return "", issues + ["long-cell"]
    if looks_like_instruction(clean):
        return "", issues + ["instruction-like"]
    return clean, issues


_LABEL_OK = re.compile(r"^[A-Za-z0-9 /+\-_.&'#()]{1,40}$")


def clean_label(text: str) -> Tuple[str, str]:
    """A formation/front/coverage label from an upload: ('', reason) when unusable."""
    c, issues = clean_cell(text)
    if not c:
        return "", ",".join(issues) or "empty"
    if not _LABEL_OK.match(c):
        return "", "bad-characters-or-too-long"
    return c, ""


_NUMBER = re.compile(r"^[+-]?\d+(\.\d+)?%?$")


def neutralize_formula(v: str) -> str:
    """A cell that starts with = + - @ would run as a formula if the data is ever exported to a spreadsheet."""
    if v and v[0] in "=+-@\t\r" and not _NUMBER.match(v):
        return "'" + v
    return v

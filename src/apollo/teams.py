"""Team registry: UNC Chapel Hill (home program) plus added programs (Virginia Union, N.C. A&T; football only).
Resolves which program a question is about and routes it to the matching data directory and play datasets."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[2]
_REG: Optional[Dict[str, Dict[str, Any]]] = None


def registry() -> Dict[str, Dict[str, Any]]:
    global _REG
    if _REG is None:
        f = ROOT / "data" / "teams" / "teams.json"
        _REG = json.loads(f.read_text()) if f.exists() else {}
    return _REG


def added_teams() -> Dict[str, Dict[str, Any]]:
    return {k: v for k, v in registry().items() if v.get("kind") == "added"}


def _alias_re(alias: str):
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])", re.I)


def _aliases():
    pairs = [(a, k) for k, t in added_teams().items() for a in t["aliases"]]
    return sorted(pairs, key=lambda p: -len(p[0]))


def resolve(question: str) -> str:
    """Key of the added team named in the question (longest alias wins), else 'unc'."""
    for alias, key in _aliases():
        if _alias_re(alias).search(question):
            return key
    return "unc"


def mask_registered(question: str) -> str:
    """Replace registered added-team names with a neutral known subject ('Carolina football') so the other-school guard does not flag them
    (or the opponents named next to them)."""
    q = question
    for alias, _ in _aliases():
        q = _alias_re(alias).sub("Carolina football", q)
    return q


def coverage_text() -> str:
    added = [t["name"] for t in added_teams().values()]
    base = "UNC Chapel Hill football, men's lacrosse and women's lacrosse"
    return base + (", plus " + " and ".join(added) + " football" if added else "")


class MultiTeamQuery:
    """Holds one UncQuery per registered team and sends each question to the right one."""

    def __init__(self, unc_dir=None):
        from .unc_query import UncQuery, default_dir
        self._make = lambda team: UncQuery(ROOT / team["data_dir"], team=team) if team["kind"] == "added" else UncQuery(unc_dir or default_dir())
        self._by: Dict[str, Any] = {}

    def get(self, key: str):
        if key not in self._by:
            self._by[key] = self._make(registry().get(key, {"kind": "home", "short": "UNC"})) if registry() else self._make({"kind": "home", "short": "UNC"})
        return self._by[key]

    def answer(self, question: str) -> Dict[str, Any]:
        key = resolve(question)
        out = self.get(key).answer(question)
        out.setdefault("interpreted_as", {})["team"] = key
        return out

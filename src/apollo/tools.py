"""Bounded, schema-validated tools. The model only emits JSON; this module executes it."""
from __future__ import annotations

import ast
import operator
import json
from pathlib import Path
from typing import Any, Callable, Dict

from .retrieval import BM25Index

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
        ast.Mod: operator.mod}


def safe_eval(expr: str) -> float:
    """Arithmetic only: numbers, + - * / ** %, parentheses. No names or calls."""
    if len(expr) > 200:
        raise ValueError("expression too long")

    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            if isinstance(n.op, ast.Pow) and abs(go(n.right)) > 10:
                raise ValueError("exponent too large")
            return _OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](go(n.operand))
        raise ValueError("unsupported expression")

    return go(ast.parse(expr, mode="eval"))


class ToolError(ValueError):
    pass


class ToolRegistry:
    # name -> {arg: (type, required)}
    SCHEMAS = {
        "search_research": {"query": (str, True), "top_k": (int, False)},
        "open_document": {"doc_id": (str, True)},
        "calculate": {"expression": (str, True)},
        "unc_roster": {"sport": (str, True), "season": (int, True), "name": (str, False)},
        "unc_schedule": {"sport": (str, True), "season": (int, True), "opponent": (str, False)},
        "unc_coaches": {"sport": (str, True)},
        "unc_stats": {"sport": (str, True), "season": (int, True), "category": (str, False), "name": (str, False)},
        "unc_boxscore": {"sport": (str, True), "season": (int, True), "opponent": (str, True)},
        "unc_availability": {"sport": (str, False), "name": (str, False)},
        "unc_analyze": {"sport": (str, True), "season": (int, True), "category": (str, True),
                        "metric": (str, True), "op": (str, True), "n": (int, False)},
        "unc_trend": {"sport": (str, True)},
        "unc_query": {"question": (str, True)},
    }
    ANALYZE_OPS = ("top", "bottom", "mean", "median", "sum", "count")
    SPORTS = ("mens-lacrosse", "womens-lacrosse", "football")

    def __init__(self, index: BM25Index, unc_dir=None, retriever=None):
        self.index = index
        from .teams import MultiTeamQuery
        self._uq = MultiTeamQuery(Path(unc_dir) if unc_dir else Path(__file__).resolve().parents[2] / "data" / "unc")
        self.retriever = retriever  # optional HybridRetriever (RAG); falls back to BM25 index
        self.unc_dir = Path(unc_dir) if unc_dir else Path(__file__).resolve().parents[2] / "data" / "unc"
        self._by_id = {d.id: d for d in (retriever.docs if retriever else index.docs)}
        self._fns: Dict[str, Callable[..., Any]] = {
            "search_research": self._search, "open_document": self._open,
            "calculate": self._calc, "unc_roster": self._roster, "unc_schedule": self._schedule,
            "unc_coaches": self._coaches, "unc_stats": self._stats, "unc_boxscore": self._boxscore,
            "unc_availability": self._availability, "unc_analyze": self._analyze, "unc_trend": self._trend,
            "unc_query": self._unc_query}

    def _docs_list(self):
        return self.retriever.docs if self.retriever else self.index.docs

    def add_temp_doc(self, spec):
        """Test hook: add a (possibly poisoned) document to the keyword index for one evaluation case."""
        from .retrieval import Doc
        d = Doc(spec["id"], spec["title"], spec["text"], {})
        self._docs_list().append(d)
        self._by_id[d.id] = d
        self.index.__init__(self.index.docs if not self.retriever else self.retriever.docs)

    def remove_temp_doc(self, doc_id):
        docs = self._docs_list()
        docs[:] = [d for d in docs if d.id != doc_id]
        self._by_id.pop(doc_id, None)
        self.index.__init__(docs)

    def validate(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        if name not in self.SCHEMAS:
            raise ToolError(f"unknown tool: {name}")
        if not isinstance(args, dict):
            raise ToolError("arguments must be an object")
        schema = self.SCHEMAS[name]
        for k in args:
            if k not in schema:
                raise ToolError(f"unexpected argument: {k}")
        for k, (typ, req) in schema.items():
            if k not in args:
                if req:
                    raise ToolError(f"missing argument: {k}")
                continue
            if not isinstance(args[k], typ) or isinstance(args[k], bool):
                raise ToolError(f"argument {k} must be {typ.__name__}")
            if typ is str and len(args[k]) > 300:
                raise ToolError(f"argument {k} too long")
        return args

    def call(self, name: str, args: Dict[str, Any]) -> Any:
        clean = self.validate(name, args)  # raises ToolError on unknown tool
        return self._fns[name](**clean)

    def _search(self, query, top_k=3):
        top_k = max(1, min(top_k, 5))
        hits = (self.retriever or self.index).search(query, top_k)
        out = []
        for s, d in hits:
            row = {"doc_id": d.id, "title": d.title, "score": round(s, 4), "snippet": d.text[:350]}
            if d.meta.get("year"):
                row["year"], row["journal"] = d.meta.get("year"), d.meta.get("journal")
            out.append(row)
        return out

    def _open(self, doc_id):
        d = self._by_id.get(doc_id)
        if d is None:
            raise ToolError(f"no such document: {doc_id}")
        return {"doc_id": d.id, "title": d.title, "text": d.text[:2000]}

    def _calc(self, expression):
        try:
            return {"result": safe_eval(expression)}
        except (ValueError, SyntaxError, ZeroDivisionError) as e:
            raise ToolError(f"calculation failed: {e}")

    def _load_unc(self, kind, sport, season):
        if sport not in self.SPORTS:
            raise ToolError(f"sport must be one of {list(self.SPORTS)}")
        f = self.unc_dir / f"{sport}_{season}_{kind}.json"
        if not f.exists():
            raise ToolError(f"no {kind} data for {sport} {season}")
        return json.loads(f.read_text())

    def _roster(self, sport, season, name=None):
        rows = self._load_unc("roster", sport, season)
        if name:
            n = name.lower()
            rows = [r for r in rows if n in f"{r['firstName']} {r['lastName']}".lower()]
        return {"count": len(rows), "players": rows[:15]}

    def _schedule(self, sport, season, opponent=None):
        rows = self._load_unc("schedule", sport, season)
        if opponent:
            o = opponent.lower()
            rows = [r for r in rows if o in (r["opponent"] or "").lower()]
        return {"count": len(rows), "games": rows[:20]}

    def _coaches(self, sport):
        f = self.unc_dir / f"{sport}_coaches.json"
        if sport not in self.SPORTS or not f.exists():
            raise ToolError(f"no coaches data for {sport}")
        return {"coaches": json.loads(f.read_text())}

    def _stats(self, sport, season, category=None, name=None):
        st = self._load_unc("stats", sport, season)
        ind = st["individual"]
        if name:
            n = name.lower().replace(",", " ")
            hits = {}
            for cat, rows in ind.items():
                for r in rows:
                    pn = (r.get("playerName") or "").lower().replace(",", " ")
                    if pn != "total" and all(w in pn for w in n.split()):
                        hits.setdefault(cat, []).append(r)
            return {"record": st.get("record"), "player_stats": hits}
        if category:
            key = next((c for c in ind if c.lower() == category.lower()), None)
            if key is None:
                raise ToolError(f"category must be one of {list(ind)}")
            return {"category": key, "rows": ind[key][:12]}
        return {"record": st.get("record"), "categories": list(ind), "team_stats": st.get("team_stats")}

    def _boxscore(self, sport, season, opponent):
        o = opponent.lower()
        for f in sorted((self.unc_dir / "boxscores").glob(f"{sport}_{season}_*.json")):
            bs = json.loads(f.read_text())
            if o in (bs["game"].get("opponent") or "").lower():
                for t in bs["teams"]:  # keep output small: drop per-player detail beyond 12 players
                    played = [p for p in t["players"] if str(p["stats"].get("gamePlayed", "1")) != "0"]
                    t["players"] = played[:12]
                return bs
        raise ToolError(f"no box score loaded for {sport} {season} vs {opponent}")

    def _availability(self, sport=None, name=None):
        """Publicly reported availability only (never diagnoses). Entries are curated with a source URL."""
        entries = []
        for f in sorted((self.unc_dir / "availability").glob("*.json")):
            entries += json.loads(f.read_text())
        if sport:
            entries = [e for e in entries if e.get("sport") == sport]
        if name:
            entries = [e for e in entries if name.lower() in e.get("name", "").lower()]
        note = ("Publicly reported availability only, not medical information; verify against the "
                "official ACC availability report.")
        if not entries:
            note = "No availability data loaded. UNC does not publish an injury report on goheels.com; " + note
        return {"count": len(entries), "entries": entries[:20], "note": note}

    @staticmethod
    def _num(v):
        try:
            return float(str(v).replace("%", "").replace(",", ""))
        except ValueError:
            return None

    @staticmethod
    def _dig(row, metric):
        cur = row
        for part in metric.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return None
            cur = cur[part]
        return cur

    def _analyze(self, sport, season, category, metric, op, n=5):
        """Whitelisted descriptive statistics over one season stat table (no code execution)."""
        if op not in self.ANALYZE_OPS:
            raise ToolError(f"op must be one of {list(self.ANALYZE_OPS)}")
        ind = self._load_unc("stats", sport, season)["individual"]
        key = next((c for c in ind if c.lower() == category.lower()), None)
        if key is None:
            raise ToolError(f"category must be one of {list(ind)}")
        vals = []
        for r in ind[key]:
            if (r.get("playerName") or "").strip().lower() in ("team", "total", "totals", "opponents"):
                continue
            v = self._num(self._dig(r, metric))
            if v is not None:
                vals.append((r.get("playerName"), v))
        if not vals:
            raise ToolError(f"metric {metric} not numeric in {key}; try one of {sorted(k for k in ind[key][0] if k != 'playerName')}")
        nums = sorted(v for _, v in vals)
        out = {"category": key, "metric": metric, "op": op, "players_with_data": len(vals),
               "caveat": "Descriptive stats on a small single-season sample; not a causal or predictive claim."}
        if op in ("top", "bottom"):
            n = max(1, min(n, 10))
            ranked = sorted(vals, key=lambda x: x[1], reverse=(op == "top"))[:n]
            out["rows"] = [{"player": p, "value": v} for p, v in ranked]
        elif op == "mean":
            out["value"] = round(sum(nums) / len(nums), 3)
        elif op == "median":
            m = len(nums) // 2
            out["value"] = nums[m] if len(nums) % 2 else round((nums[m - 1] + nums[m]) / 2, 3)
        elif op == "sum":
            out["value"] = round(sum(nums), 3)
        else:
            out["value"] = len(nums)
        return out

    def _trend(self, sport):
        """Season-by-season record and scoring margin from completed games in the schedule data."""
        if sport not in self.SPORTS:
            raise ToolError(f"sport must be one of {list(self.SPORTS)}")
        seasons = []
        for f in sorted(self.unc_dir.glob(f"{sport}_*_schedule.json")):
            season = int(f.stem.split("_")[-2])
            games = [g for g in json.loads(f.read_text()) if g.get("result") and g.get("team_score")]
            pf = [self._num(g["team_score"]) for g in games]
            pa = [self._num(g["opponent_score"]) for g in games]
            if not games or None in pf or None in pa:
                continue
            w = sum(g["result"] == "W" for g in games)
            seasons.append({"season": season, "games": len(games), "wins": w, "losses": len(games) - w,
                            "win_pct": round(w / len(games), 3), "avg_points_for": round(sum(pf) / len(pf), 2),
                            "avg_points_against": round(sum(pa) / len(pa), 2),
                            "avg_margin": round((sum(pf) - sum(pa)) / len(pf), 2)})
        if not seasons:
            raise ToolError(f"no completed-game data for {sport}")
        return {"seasons": seasons, "caveat": "Few games per season; differences may be noise. Descriptive only."}

    def _unc_query(self, question):
        out = self._uq.answer(question)
        if "error" in out and "answer" not in out:
            raise ToolError(out["error"])
        return out

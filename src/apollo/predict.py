"""Team-level performance prediction and opponent history for the UNC programs. Standard library only.

The model is deliberately small because the data is small (a few dozen games per program):
  predicted margin (UNC points minus opponent points) = ridge regression on
    form        recency-weighted average margin of UNC's previous games
    home        +1 home, 0 neutral, -1 away
    head_to_head  shrunk average margin in earlier meetings with this opponent
    conference  1 if a conference game
  win probability = normal CDF(predicted margin / residual spread).
Every prediction is made only from games played BEFORE the game (walk-forward), so the backtest is honest.
It is an estimate with wide uncertainty, not a guarantee, and not betting advice.
"""
from __future__ import annotations

import glob
import json
import math
import random
import re
from datetime import date as _date
from pathlib import Path
from statistics import pstdev
from typing import Any, Dict, List, Optional

SPORTS = ("football", "mens-lacrosse", "womens-lacrosse")
LABEL = {"football": "football", "mens-lacrosse": "men's lacrosse", "womens-lacrosse": "women's lacrosse"}
FEATURES = ["form", "home", "head_to_head", "conference"]
MIN_FIT = 12      # games needed before the regression is used (otherwise: average margin only)
MIN_EVAL = 15     # games of history needed before a game counts in the backtest
LAMBDA = 5.0      # ridge strength
H2H_SHRINK = 2.0  # pseudo-meetings that pull head-to-head toward zero
DECAY = 0.8       # weight of each older game in "form"
FORM_GAMES = 8


def norm_opp(name: str) -> str:
    n = re.sub(r"^(#|no\.?\s*)\d+\s*", "", (name or "").strip(), flags=re.I)
    n = re.sub(r"\s*\(.*?\)\s*", " ", n)
    n = re.sub(r"[^a-z0-9& ]+", " ", n.lower())
    n = re.sub(r"\b(university|college|of|the)\b", " ", n)  # 'University of Delaware' and 'Delaware' are one opponent
    return re.sub(r"\s+", " ", n).strip()


def display_opp(name: str) -> str:
    """'#19 Duke (Quarterfinal)' -> 'Duke'."""
    n = re.sub(r"^(#|no\.?\s*)\d+\s*", "", (name or "").strip(), flags=re.I)
    return re.sub(r"\s*\(.*?\)\s*", " ", n).strip()


def _cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _solve(a: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        d = m[i][i] or 1e-9
        for j in range(i, n + 1):
            m[i][j] /= d
        for r in range(n):
            if r != i:
                f = m[r][i]
                for j in range(i, n + 1):
                    m[r][j] -= f * m[i][j]
    return [m[i][n] for i in range(n)]


def _ridge(x: List[List[float]], y: List[float], lam: float):
    """Intercept + one weight per feature; the intercept is not penalised. Returns (weights incl. intercept first)."""
    k = len(x[0]) + 1
    xt = [[1.0] + r for r in x]
    a = [[sum(r[i] * r[j] for r in xt) + (lam if i == j and i > 0 else 0.0) for j in range(k)] for i in range(k)]
    b = [sum(r[i] * yy for r, yy in zip(xt, y)) for i in range(k)]
    return _solve(a, b)


class Predictor:
    def __init__(self, unc_dir, vs_is_home: bool = False):
        self.dir = Path(unc_dir)
        self.vs_is_home = vs_is_home
        self._games: Dict[str, List[Dict[str, Any]]] = {}

    # ---------------- data ----------------
    def games(self, sport: str) -> List[Dict[str, Any]]:
        if sport in self._games:
            return self._games[sport]
        seen, out = set(), []
        for f in sorted(glob.glob(str(self.dir / f"{sport}_*_schedule.json"))):
            season = int(Path(f).stem.split("_")[-2])
            for g in json.loads(Path(f).read_text()):
                date = g.get("date") or ""
                if not date.startswith(str(season)):  # schedule pages carry other seasons' games
                    continue
                key = norm_opp(g.get("opponent", ""))
                if sport == "football" and 2 <= int(date[5:7] or 0) <= 7:  # spring games are not part of the season
                    continue
                if not key or (date, key) in seen or re.search(r"exhibition|scrimmage|alumni", g.get("opponent", ""), re.I):
                    continue
                seen.add((date, key))
                try:
                    us, them = int(g["team_score"]), int(g["opponent_score"])
                    done = g.get("result") in ("W", "L", "T")
                except (KeyError, TypeError, ValueError):
                    us = them = 0
                    done = False
                loc = (g.get("location") or "").lower()
                home = -1 if g.get("at_vs") == "at" else (1 if (self.vs_is_home or "chapel hill" in loc) else 0)
                out.append({"sport": sport, "season": season, "date": date, "opponent": g.get("opponent", ""), "key": key, "home": home,
                            "conference": 1 if g.get("conference") else 0, "done": done,
                            "us": us if done else None, "them": them if done else None, "margin": (us - them) if done else None})
        out.sort(key=lambda g: g["date"])
        self._games[sport] = out
        return out

    def done(self, sport: str) -> List[Dict[str, Any]]:
        return [g for g in self.games(sport) if g["done"]]

    # ---------------- features and model ----------------
    @staticmethod
    def _features(history: List[Dict[str, Any]], g: Dict[str, Any], sd: float) -> List[float]:
        recent = [h["margin"] for h in history[-FORM_GAMES:]][::-1]  # newest first
        w = [DECAY ** i for i in range(len(recent))]
        form = sum(wi * m for wi, m in zip(w, recent)) / sum(w) if recent else 0.0
        meet = [h["margin"] for h in history if h["key"] == g["key"]]
        h2h = sum(meet) / (len(meet) + H2H_SHRINK) if meet else 0.0
        return [form / sd, float(g["home"]), h2h / sd, float(g["conference"])]

    @staticmethod
    def _sd(history: List[Dict[str, Any]]) -> float:
        return max(pstdev([h["margin"] for h in history]), 1.0) if len(history) > 1 else 1.0

    def _fit(self, history: List[Dict[str, Any]]) -> Dict[str, Any]:
        sd = self._sd(history)
        rows, ys = [], []
        for i in range(3, len(history)):
            rows.append(self._features(history[:i], history[i], sd))
            ys.append(history[i]["margin"] / sd)
        if len(rows) < MIN_FIT:
            mean = sum(h["margin"] for h in history) / len(history) / sd if history else 0.0
            return {"sd": sd, "w": [mean] + [0.0] * len(FEATURES), "resid": 1.0, "n_fit": len(rows), "regression": False}
        w = _ridge(rows, ys, LAMBDA)
        res = [y - (w[0] + sum(wi * xi for wi, xi in zip(w[1:], r))) for r, y in zip(rows, ys)]
        resid = max(math.sqrt(sum(e * e for e in res) / len(res)), 0.5)
        return {"sd": sd, "w": w, "resid": resid, "n_fit": len(rows), "regression": True}

    def _predict_from(self, model: Dict[str, Any], history: List[Dict[str, Any]], g: Dict[str, Any]) -> Dict[str, Any]:
        x = self._features(history, g, model["sd"])
        w = model["w"]
        yhat = w[0] + sum(wi * xi for wi, xi in zip(w[1:], x))
        sd = model["sd"]
        drivers = {"baseline": w[0] * sd}
        for name, wi, xi in zip(FEATURES, w[1:], x):
            drivers[name] = wi * xi * sd
        return {"win_prob": _cdf(yhat / model["resid"]), "expected_margin": yhat * sd, "drivers": drivers}

    # ---------------- public: prediction ----------------
    def predict(self, sport: str, opponent: Optional[str] = None, game: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Predict an upcoming (scheduled) game: pass `game` or an opponent name that appears on the schedule."""
        hist = self.done(sport)
        if len(hist) < 4:
            raise LookupError(f"not enough completed {LABEL[sport]} games to estimate anything")
        if game is None:
            key = norm_opp(opponent or "")
            today = _date.today().isoformat()
            upcoming = [g for g in self.games(sport) if not g["done"] and g["key"] == key and g["date"] >= today]
            if upcoming:
                game = upcoming[0]
            else:  # opponent not on the schedule: neutral-site, non-conference assumption
                game = {"sport": sport, "season": None, "date": None, "opponent": opponent, "key": key, "home": 0, "conference": 0, "done": False}
        model = self._fit(hist)
        out = self._predict_from(model, hist, game)
        meet = [h for h in hist if h["key"] == game["key"]]
        bt = self.backtest(sport)
        out.update({"sport": sport, "opponent": display_opp(game["opponent"]), "date": game.get("date"), "home": game["home"], "conference": game["conference"],
                    "n_history": len(hist), "n_meetings": len(meet), "seasons": f"{hist[0]['season']}-{hist[-1]['season']}",
                    "regression": model["regression"], "backtest": {k: bt.get(k) for k in ("n", "accuracy", "baseline_accuracy", "brier", "baseline_brier")}})
        return out

    def upcoming(self, sport: str) -> List[Dict[str, Any]]:
        today = _date.today().isoformat()
        return [self.predict(sport, game=g) for g in self.games(sport) if not g["done"] and g["date"] >= today
                and not re.search(r"championship|bowl|tbd|playoff|tba", g["opponent"], re.I)]

    # ---------------- public: opponent history ----------------
    def history(self, sport: str, opponent: str) -> Dict[str, Any]:
        key = norm_opp(opponent)
        meet = [g for g in self.done(sport) if g["key"] == key]
        if not meet:
            raise LookupError(f"no completed {LABEL[sport]} games against {opponent} in the data ({self._span(sport)})")
        w = sum(g["margin"] > 0 for g in meet)
        l = sum(g["margin"] < 0 for g in meet)
        t = len(meet) - w - l
        return {"sport": sport, "opponent": display_opp(meet[-1]["opponent"]), "wins": w, "losses": l, "ties": t, "games": len(meet),
                "avg_margin": sum(g["margin"] for g in meet) / len(meet), "points_for": sum(g["us"] for g in meet), "points_against": sum(g["them"] for g in meet),
                "meetings": [{"date": g["date"], "score": f"{g['us']}-{g['them']}", "result": "W" if g["margin"] > 0 else ("L" if g["margin"] < 0 else "T"),
                              "site": {1: "home", -1: "away", 0: "neutral"}[g["home"]]} for g in meet], "span": self._span(sport)}

    def opponent_table(self, sport: str, min_games: int = 2) -> List[Dict[str, Any]]:
        by: Dict[str, List[Dict[str, Any]]] = {}
        for g in self.done(sport):
            by.setdefault(g["key"], []).append(g)
        rows = []
        for k, gs in by.items():
            if len(gs) >= min_games:
                rows.append({"opponent": display_opp(gs[-1]["opponent"]), "games": len(gs), "wins": sum(g["margin"] > 0 for g in gs), "losses": sum(g["margin"] < 0 for g in gs),
                             "avg_margin": sum(g["margin"] for g in gs) / len(gs)})
        return sorted(rows, key=lambda r: (-r["games"], -r["avg_margin"]))

    def _span(self, sport: str) -> str:
        d = self.done(sport)
        return f"{d[0]['season']}-{d[-1]['season']}" if d else "no games"

    # ---------------- public: honest walk-forward backtest ----------------
    def backtest(self, sport: str, seed: int = 7) -> Dict[str, Any]:
        cache = getattr(self, "_bt", {})
        if sport in cache:
            return cache[sport]
        hist = self.done(sport)
        rows = []
        for i in range(MIN_EVAL, len(hist)):
            past, g = hist[:i], hist[i]
            model = self._fit(past)
            p = self._predict_from(model, past, g)["win_prob"]
            wins = sum(h["margin"] > 0 for h in past)
            base = (wins + 1) / (len(past) + 2)
            sd = self._sd(past)
            form = self._features(past, g, sd)[0] * sd
            p_form = _cdf(form / sd / 1.0)
            y = 1.0 if g["margin"] > 0 else (0.5 if g["margin"] == 0 else 0.0)
            rows.append((y, p, base, p_form))
        if not rows:
            return {"sport": sport, "n": 0}

        def metrics(idx):
            ys = [r[0] for r in rows]
            ps = [r[idx] for r in rows]
            acc = sum((p > 0.5) == (y > 0.5) for p, y in zip(ps, ys)) / len(ys)
            brier = sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ys)
            ll = -sum(y * math.log(min(max(p, .01), .99)) + (1 - y) * math.log(1 - min(max(p, .01), .99)) for p, y in zip(ps, ys)) / len(ys)
            return acc, brier, ll
        a, b, l = metrics(1)
        ba, bb, bl = metrics(2)
        fa, fb, fl = metrics(3)
        rng = random.Random(seed)
        diffs = []
        for _ in range(2000):
            s = [rows[rng.randrange(len(rows))] for _ in rows]
            diffs.append(sum((r[1] - r[0]) ** 2 for r in s) / len(s) - sum((r[2] - r[0]) ** 2 for r in s) / len(s))
        diffs.sort()
        out = {"sport": sport, "n": len(rows), "first_season_evaluated": hist[MIN_EVAL]["season"],
               "accuracy": a, "brier": b, "log_loss": l, "baseline_accuracy": ba, "baseline_brier": bb, "baseline_log_loss": bl,
               "form_only_accuracy": fa, "form_only_brier": fb, "form_only_log_loss": fl,
               "brier_diff_vs_baseline": sum(diffs) / len(diffs), "brier_diff_ci90": [diffs[100], diffs[1899]],
               "note": "baseline = UNC's win rate so far; negative brier_diff means the model beat the baseline"}
        cache[sport] = out
        self._bt = cache
        return out

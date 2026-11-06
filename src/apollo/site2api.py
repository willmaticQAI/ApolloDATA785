"""Turn a Sidearm/Nuxt athletics site (goheels.com) into a structured API.

Pages embed their data in a `__NUXT_DATA__` payload (a flat "devalue" array where object
values are indices). We resolve it into plain dicts, so no brittle HTML scraping is needed.
Fetching is polite: honors robots.txt Disallow + Crawl-delay, identifies itself, caches to disk.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
import urllib.robotparser
from pathlib import Path
from typing import Any, Dict, List

BASE = "https://goheels.com"
UA = "APOLLO-DATA785-research/0.1 (UNC course project; polite crawler)"
_WRAPPERS = {"Reactive", "ShallowReactive", "Ref", "ShallowRef", "EmptyRef"}


class PoliteFetcher:
    def __init__(self, cache_dir: Path, base: str = BASE):
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.base = base
        self.rp = urllib.robotparser.RobotFileParser(base + "/robots.txt")
        self.rp.read()
        self.delay = float(self.rp.crawl_delay("*") or 5)
        self._last = 0.0

    def get(self, path: str, refresh: bool = False) -> str:
        f = self.cache / (re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_") + ".html")
        if f.exists() and not refresh:
            return f.read_text(encoding="utf-8")
        if not self.rp.can_fetch(UA, self.base + path):
            raise PermissionError(f"robots.txt disallows {path}")
        wait = self.delay - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(self.base + path, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            html = r.read().decode("utf-8", "replace")
        self._last = time.time()
        f.write_text(html, encoding="utf-8")
        return html


def nuxt_array(html: str) -> List[Any]:
    m = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise ValueError("no __NUXT_DATA__ payload found")
    return json.loads(m.group(1))


def records_with_key(html: str, key: str) -> List[Dict[str, Any]]:
    arr = nuxt_array(html)

    def res(i, depth=0):
        if depth > 40:
            return None
        v = arr[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in _WRAPPERS:
                return res(v[1], depth + 1) if len(v) > 1 else None
            return [res(x, depth + 1) if isinstance(x, int) else x for x in v]
        if isinstance(v, dict):
            return {k: (res(x, depth + 1) if isinstance(x, int) else x) for k, x in v.items()}
        return v

    return [res(i) for i, v in enumerate(arr) if isinstance(v, dict) and key in v]


ROSTER_FIELDS = ["firstName", "lastName", "jerseyNumber", "positionLong", "academicYearLong",
                 "heightFeet", "heightInches", "weight", "hometown", "highSchool", "previousSchool"]


def parse_roster(html: str) -> List[Dict[str, Any]]:
    seen, out = set(), []
    for r in records_with_key(html, "jerseyNumber"):
        key = r.get("rosterPlayerId") or (r.get("firstName"), r.get("lastName"))
        if key in seen:
            continue
        seen.add(key)
        out.append({k: r.get(k) for k in ROSTER_FIELDS})
    return out


def roster_path(sport: str, season: int = None) -> str:
    return f"/sports/{sport}/roster" + (f"/{season}" if season else "")


def roster_markdown(sport: str, season, players: List[Dict[str, Any]]) -> str:
    """Corpus document so the same data is searchable through search_research."""
    doc_id = f"UNC-{sport}-{season}-roster"
    lines = [f"id: {doc_id}", f"title: UNC {sport.replace('-', ' ')} roster {season}",
             f"source: {BASE}{roster_path(sport, season)}", "license: public roster facts; cite goheels.com",
             ""]
    for p in players:
        ht = f"{p['heightFeet']}'{p['heightInches']}\"" if p.get("heightFeet") else "n/a"
        lines.append(f"#{p['jerseyNumber']} {p['firstName']} {p['lastName']}, {p['positionLong']}, "
                     f"{p['academicYearLong']}, {ht}, {p['weight']} lbs, {p['hometown']}.")
    return "\n".join(lines)


def schedule_path(sport: str, season: int = None) -> str:
    return f"/sports/{sport}/schedule" + (f"/{season}" if season else "")


def parse_schedule(html: str, season: int = None) -> List[Dict[str, Any]]:
    """If season is given, keep only games dated in that calendar year (pages embed unrelated seasons)."""
    seen, out = set(), []
    for g in records_with_key(html, "game_state"):
        if not isinstance(g.get("opponent"), dict) or g.get("id") in seen:
            continue
        if season and not (g.get("date") or "").startswith(str(season)):
            continue
        seen.add(g.get("id"))
        res = g.get("result") if isinstance(g.get("result"), dict) else {}
        out.append({"id": g.get("id"), "date": (g.get("date") or "")[:10], "time": g.get("time"),
                    "opponent": g["opponent"].get("title"), "at_vs": g.get("at_vs"),
                    "location": g.get("location"), "conference": bool(g.get("conference")),
                    "state": g.get("game_state_display"), "result": res.get("status") or None,
                    "team_score": res.get("team_score") or None,
                    "opponent_score": res.get("opponent_score") or None,
                    "boxscore_url": (res.get("boxscore") or {}).get("url") if isinstance(res.get("boxscore"), dict) else None})
    return sorted(out, key=lambda x: x["date"])


def schedule_markdown(sport: str, season, games: List[Dict[str, Any]]) -> str:
    doc_id = f"UNC-{sport}-{season}-schedule"
    lines = [f"id: {doc_id}", f"title: UNC {sport.replace('-', ' ')} schedule and results {season}",
             f"source: {BASE}{schedule_path(sport, season)}", "license: public schedule facts; cite goheels.com", ""]
    for g in games:
        score = f" {g['result']} {g['team_score']}-{g['opponent_score']}" if g.get("result") else " (no result)"
        lines.append(f"{g['date']} {g['at_vs']} {g['opponent']} at {g['location']}{score}.")
    return "\n".join(lines)


# ---- coaches -----------------------------------------------------------------
def coaches_path(sport: str) -> str:
    return f"/sports/{sport}/coaches"


def parse_coaches(html: str) -> List[Dict[str, Any]]:
    """Staff directory: name + title only (no email/phone, to keep personal contact data out)."""
    seen, out = set(), []
    for r in records_with_key(html, "staffId"):
        title, key = r.get("title"), (r.get("firstName"), r.get("lastName"))
        if not title or key in seen or not r.get("firstName"):
            continue
        seen.add(key)
        out.append({"name": f"{r['firstName']} {r['lastName']}".strip(), "title": title})
    return out


# ---- season stats ------------------------------------------------------------
def stats_path(sport: str, season: int) -> str:
    return f"/sports/{sport}/stats/{season}"


def parse_season_stats(html: str) -> Dict[str, Any]:
    """Season team stats, per-player stat tables and game-by-game stats from the cumulative-stats payload."""
    holders = records_with_key(html, "cumulativeStats")
    if not holders or not isinstance(holders[0].get("cumulativeStats"), dict) or not holders[0]["cumulativeStats"]:
        return {}
    cs = list(holders[0]["cumulativeStats"].values())[0]
    if not isinstance(cs, dict):
        return {}
    oi = cs.get("overallIndividualStats") or {}
    ind = oi.get("individualStats") if isinstance(oi.get("individualStats"), dict) else {"overall": oi.get("stats")}
    drop = ("playerImage", "playerUrl", "isAFooter", "playerRoster", "nameFromStats")
    categories = {}
    for name, rows in ind.items():
        if isinstance(rows, list):
            cat = name.replace("individual", "").replace("Stats", "") or name
            categories[cat] = [{k: v for k, v in r.items() if v is not None and not k.startswith(drop)}
                               for r in rows if isinstance(r, dict) and not r.get("isAFooterStat")]
    for cat, rows in categories.items():
        # Sidearm fills irrelevant columns with a sentinel ("2016"): drop columns that are sentinel in every row
        keep = {k for r in rows for k, v in r.items() if v != "2016"}
        for r in rows:
            nested = [k for k, v in r.items() if isinstance(v, dict)]
            for k in list(r):
                if k not in keep or any(k.startswith(n) and k != n for n in nested):
                    del r[k]
    return {"record": cs.get("record"),
            "team_stats": (cs.get("overallTeamStats") or {}).get("teamStats"),
            "individual": categories,
            "game_by_game": cs.get("gameByGameStats")}


def stats_markdown(sport: str, season, st: Dict[str, Any]) -> str:
    lines = [f"id: UNC-{sport}-{season}-stats", f"title: UNC {sport.replace('-', ' ')} season stats {season}",
             f"source: {BASE}{stats_path(sport, season)}", "license: public stats; cite goheels.com", "",
             f"Season record: {st.get('record')}."]
    for cat, rows in st["individual"].items():
        for r in rows[:5]:
            nums = ", ".join(f"{k}={v}" for k, v in r.items() if k != "playerName" and v not in ("", None))
            lines.append(f"{cat}: {r.get('playerName')} ({nums}).")
    return "\n".join(lines)


# ---- box scores ----------------------------------------------------------------
_NOISE = ("Image", "Url", "checkName", "playerFirstLastName", "rosterPlayerId", "rosterPlayerNumber", "uniformNumber", "shortName")


def _clean(d: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in d.items() if v not in (None, "") and not k.endswith(_NOISE) and k not in _NOISE}


def parse_boxscore(html: str) -> Dict[str, Any]:
    """Per-team line score, totals, leaders and player lines (football: plays by type; others: scalar stats)."""
    teams = []
    for t in records_with_key(html, "totals"):
        if not (t.get("name") and "players" in t):
            continue
        players = []
        for p in t.get("players") or []:
            if not isinstance(p, dict):
                continue
            plays = {}
            for pl in p.get("plays") or []:
                if isinstance(pl, dict):
                    plays[pl.get("typeOf", "play")] = _clean({k: v for k, v in pl.items() if k not in ("typeOf", "playerName")})
            line = {"name": p.get("name") or p.get("playerName"), "position": p.get("position")}
            line["stats"] = plays or _clean({k: v for k, v in p.items() if k not in ("name", "playerName", "position", "plays")})
            if line["stats"]:
                players.append(line)
        teams.append({"name": t.get("name"), "score": t.get("score"), "line_scores": t.get("lineScores") or t.get("line"),
                      "record": t.get("record"), "leaders": t.get("leaders"), "totals": t.get("totals"),
                      "scoring_summary": t.get("scoringSummary"), "date": t.get("gameDate"),
                      "attendance": t.get("attendance"), "players": players})
    return {"teams": teams}

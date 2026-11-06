"""Play-level data: parsers for the public play-by-play on goheels.com box scores, an upload (ingest) engine for charted data,
and situational statistics with honest uncertainty. Standard library only (sqlite3 for storage).

Football rows are offensive plays: who had the ball, down, distance, formation/defense tags (if known), yards and result.
Lacrosse rows are shots: shooter, outcome (goal / save / wide / high / blocked / post), period and clock.
Public pages give situation + result but NOT formation, defensive front, coverage or blitz; those come from charting or uploads.
"""
from __future__ import annotations

import collections
import html as _html
import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import sanitize

# ---------------------------------------------------------------- public football play-by-play
_DOWN_LINE = re.compile(r"^(1st|2nd|3rd|4th) and (\d+|Goal) at ([A-Z&]{2,6})(\d{1,2})(?: -)?$")
_DRIVE_START = re.compile(r"^(.+?) drive start at \d")
_ORD = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4}


def text_lines(page_html: str) -> List[str]:
    t = _html.unescape(re.sub(r"<[^>]+>", "\n", page_html))
    return [l.strip() for l in t.splitlines() if l.strip()]


def classify_football(text: str) -> Dict[str, Any]:
    """Pull play type, yards, tags and result out of one play description."""
    t = text.strip()
    low = t.lower()
    tags = {"shotgun": int("shotgun" in low[:40]), "no_huddle": int("no huddle" in low[:40])}
    if re.search(r"kickoff|onside kick", low):
        ptype = "kick"
    elif re.search(r"\bpunt", low):
        ptype = "kick"
    elif re.search(r"field goal|extra point|kick attempt", low):
        ptype = "kick"
    elif low.startswith("penalty") or re.search(r"\bpenalty\b", low) and not re.search(r"\b(rush|pass)\b", low):
        ptype = "penalty"
    elif re.search(r"\bsacked\b|\bsack\b", low):
        ptype = "sack"
    elif re.search(r"\bpass\b", low):
        ptype = "pass"
    elif re.search(r"\brush\b|\bkneel|\bscramble", low):
        ptype = "run"
    elif re.search(r"timeout|end of (quarter|half)|no play", low):
        ptype = "other"
    else:
        ptype = "other"
    yards = None
    m = re.search(r"for (?:a )?(?:loss of )?(\d+) yards?( gain| loss)?", low)
    if m:
        yards = int(m.group(1))
        if (m.group(2) or "").strip() == "loss" or "loss of" in low[max(0, m.start() - 12):m.end()]:
            yards = -yards
    elif re.search(r"for no gain|no gain", low):
        yards = 0
    elif ptype == "pass" and "incomplete" in low:
        yards = 0
    if ptype == "sack" and yards is not None and yards > 0:
        yards = -yards
    result = "other"
    if ptype in ("run", "pass", "sack"):
        if "intercept" in low:
            result = "interception"
        elif "fumble" in low and re.search(r"recovered by (?!unc|north carolina)", low) and False:
            result = "fumble_lost"
        elif "incomplete" in low:
            result = "incomplete"
        elif "touchdown" in low:
            result = "touchdown"
        elif ptype == "sack":
            result = "sack"
        else:
            result = "gain" if (yards or 0) > 0 else ("no_gain" if yards == 0 else "loss")
    first_down = int("1st down" in low)
    return {"play_type": ptype, "yards": yards, "result": result, "first_down": first_down, "touchdown": int("touchdown" in low),
            "turnover": int("intercept" in low), **tags}


def parse_football_pbp(page_html: str) -> List[Dict[str, Any]]:
    """Return offensive plays in order: offense name, down, distance, spot, text and parsed result. De-duplicates repeated page sections."""
    lines = text_lines(page_html)
    plays, offense, seen = [], None, set()
    for i, l in enumerate(lines):
        d = _DRIVE_START.match(l)
        if d and len(l) < 80:
            offense = d.group(1).strip()
            continue
        m = _DOWN_LINE.match(l)
        if not m or i + 1 >= len(lines):
            continue
        text = lines[i + 1]
        if _DOWN_LINE.match(text) or _DRIVE_START.match(text):
            continue
        key = (l, text)
        # the same play can occur twice in one game only if the text matches exactly; treat exact consecutive repeats of a section as duplicates
        plays.append({"offense": offense, "down": _ORD[m.group(1)], "distance": (None if m.group(2) == "Goal" else int(m.group(2))),
                      "goal_to_go": int(m.group(2) == "Goal"), "spot_side": m.group(3), "spot_yd": int(m.group(4)), "text": text, **classify_football(text)})
    # drop an exact repeated block (mobile + desktop render): if the second half equals the first, keep one
    n = len(plays)
    if n % 2 == 0 and n and [p["text"] for p in plays[: n // 2]] == [p["text"] for p in plays[n // 2:]]:
        plays = plays[: n // 2]
    return plays


# ---------------------------------------------------------------- public lacrosse shots
_SHOT = re.compile(r"^(?:Shot|GOAL) by ([A-Z]{2,6}) (.+)$")
_CLOCK = re.compile(r"^\d{1,2}:\d{2}$")
_PERIOD = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4}


def parse_lacrosse_shots(page_html: str) -> List[Dict[str, Any]]:
    """Shots and goals from the play-by-play. The page renders every event twice (desktop and mobile layouts), so identical
    lines within a period are halved rather than collapsed: two genuinely identical shots survive as two."""
    lines = text_lines(page_html)
    start = next((i for i, l in enumerate(lines) if l == "Play-by-play"), 0)
    period, events = 1, []
    for i in range(start, len(lines)):
        l = lines[i]
        if l in _PERIOD:
            period = _PERIOD[l]
            continue
        if l in ("OT", "1OT", "2OT"):
            period = 5
            continue
        m = _SHOT.match(l)
        if not m:
            continue
        clock = next((lines[j] for j in range(i + 1, min(i + 4, len(lines))) if _CLOCK.match(lines[j])), None)
        events.append((period, clock, l, m.group(1), m.group(2)))
    total = collections.Counter((p, l) for p, _, l, _, _ in events)
    seen: Dict[Tuple[int, str], int] = collections.defaultdict(int)
    out = []
    for period, clock, l, team, rest in events:
        key = (period, l)
        seen[key] += 1
        if seen[key] > (total[key] + 1) // 2:
            continue
        if l.startswith("GOAL by"):
            outcome = "goal"
            a = re.search(r"Assist by ([^,.]+?)(?:,|\.|$)", rest)
            shooter = re.split(r",|\(", rest)[0].strip()
            assist = a.group(1).strip() if a else None
            goalie = None
        else:
            up = rest.upper()
            outcome = ("save" if "SAVE" in up else "blocked" if "BLOCKED" in up else "post" if "POST" in up else "high" if re.search(r"\bHIGH\b", up)
                       else "wide" if "WIDE" in up else "other")
            shooter = re.split(r",| SAVE| WIDE| HIGH| BLOCKED| HIT", rest)[0].strip()
            g = re.search(r"SAVE ([^.]+)\.?", rest)
            goalie, assist = (g.group(1).strip() if g else None), None
        out.append({"team_code": team, "period": period, "clock": clock, "shooter": shooter, "outcome": outcome, "assist": assist, "goalie": goalie, "text": l})
    return out


# ---------------------------------------------------------------- storage and ingest
SCHEMA = """
CREATE TABLE IF NOT EXISTS plays (
  dataset TEXT, sport TEXT, source TEXT, game_id TEXT, date TEXT, offense TEXT, defense TEXT, ours_offense INTEGER,
  quarter INTEGER, clock TEXT, down INTEGER, distance INTEGER, yards_to_goal INTEGER,
  play_type TEXT, off_formation TEXT, personnel TEXT, off_play TEXT, shotgun INTEGER, no_huddle INTEGER,
  def_front TEXT, coverage TEXT, blitz INTEGER, rushers INTEGER,
  yards INTEGER, result TEXT, first_down INTEGER, touchdown INTEGER, turnover INTEGER, success INTEGER, explosive INTEGER, raw_text TEXT);
CREATE INDEX IF NOT EXISTS plays_ds ON plays(dataset);
CREATE TABLE IF NOT EXISTS shots (
  dataset TEXT, sport TEXT, source TEXT, game_id TEXT, date TEXT, team TEXT, opponent TEXT, period INTEGER, clock TEXT, shooter TEXT, outcome TEXT,
  assist TEXT, goalie TEXT, situation TEXT, shot_type TEXT, location TEXT, raw_text TEXT);
CREATE INDEX IF NOT EXISTS shots_ds ON shots(dataset);
"""
PLAY_COLS = ["dataset", "sport", "source", "game_id", "date", "offense", "defense", "ours_offense", "quarter", "clock", "down", "distance", "yards_to_goal",
             "play_type", "off_formation", "personnel", "off_play", "shotgun", "no_huddle", "def_front", "coverage", "blitz", "rushers",
             "yards", "result", "first_down", "touchdown", "turnover", "success", "explosive", "raw_text"]
SHOT_COLS = ["dataset", "sport", "source", "game_id", "date", "team", "opponent", "period", "clock", "shooter", "outcome", "assist", "goalie", "situation",
             "shot_type", "location", "raw_text"]


def connect(path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def is_success(down: Optional[int], distance: Optional[int], yards: Optional[int], touchdown=0, turnover=0) -> Optional[int]:
    """Standard 'success' definition: gain >= 50% of yards to go on 1st down, 70% on 2nd, 100% on 3rd/4th. Turnovers are failures; touchdowns successes."""
    if down is None or distance is None or yards is None:
        return None
    if turnover:
        return 0
    if touchdown:
        return 1
    need = {1: 0.5, 2: 0.7}.get(down, 1.0)
    return int(yards >= need * distance)


def insert_rows(con: sqlite3.Connection, table: str, cols: List[str], rows: Iterable[Dict[str, Any]]) -> int:
    q = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
    n = 0
    for r in rows:
        con.execute(q, [r.get(c) for c in cols])
        n += 1
    con.commit()
    return n


def build_public(unc_dir, db_path, dataset="unc_public") -> Dict[str, Any]:
    """Parse every cached goheels.com box score (football plays, lacrosse shots) into the store. Replaces the same dataset."""
    unc_dir = Path(unc_dir)
    con = connect(db_path)
    con.execute("DELETE FROM plays WHERE dataset=?", (dataset,))
    con.execute("DELETE FROM shots WHERE dataset=?", (dataset,))
    report = {"football_games": 0, "football_plays": 0, "lacrosse_games": 0, "lacrosse_shots": 0, "validation": []}
    sched = {}
    for f in unc_dir.glob("*_schedule.json"):
        sport, season = f.stem.split("_")[0], int(f.stem.split("_")[1])
        for g in json.loads(f.read_text()):
            sched[(sport, str(g.get("id")))] = dict(g, _season=season)
    for f in sorted((unc_dir / "boxscores").glob("*.json")):
        sport, season, gid = f.stem.rsplit("_", 2)[0], f.stem.rsplit("_", 2)[1], f.stem.rsplit("_", 2)[2]
        g = sched.get((sport, gid))
        if not g:
            continue
        raw = None
        url = g.get("boxscore_url") or ""
        cand = unc_dir / "raw" / (re.sub(r"[^A-Za-z0-9]+", "_", url.strip("/")) + ".html")
        if cand.exists():
            raw = cand.read_text()
        if raw is None:
            continue
        if sport == "football":
            plays = parse_football_pbp(raw)
            names = {p["offense"] for p in plays if p["offense"]}
            unc_name = next((n for n in names if "north carolina" in n.lower() or n.lower() in ("unc", "carolina")), None)
            rows = []
            for p in plays:
                if p["offense"] is None:
                    continue
                ours = int(p["offense"] == unc_name)
                opp = g["opponent"]
                scrim = p["play_type"] in ("run", "pass", "sack")
                suc = is_success(p["down"], p["distance"], p["yards"], p["touchdown"], p["turnover"]) if scrim else None
                rows.append({"dataset": dataset, "sport": "football", "source": "goheels_pbp", "game_id": gid, "date": g.get("date"), "offense": "UNC" if ours else opp,
                             "defense": opp if ours else "UNC", "ours_offense": ours, "down": p["down"], "distance": p["distance"],
                             "play_type": p["play_type"], "shotgun": p["shotgun"], "no_huddle": p["no_huddle"], "yards": p["yards"], "result": p["result"],
                             "first_down": p["first_down"], "touchdown": p["touchdown"], "turnover": p["turnover"], "success": suc,
                             "explosive": (int((p["yards"] or 0) >= (20 if p["play_type"] == "pass" else 10)) if scrim and p["yards"] is not None else None),
                             "raw_text": p["text"]})
            insert_rows(con, "plays", PLAY_COLS, rows)
            report["football_games"] += 1
            report["football_plays"] += len(rows)
        else:
            shots = parse_lacrosse_shots(raw)
            try:
                total_goals = int(g["team_score"]) + int(g["opponent_score"])
            except (KeyError, TypeError, ValueError):
                total_goals = None
            if total_goals is not None and sum(x["outcome"] == "goal" for x in shots) != total_goals:
                report.setdefault("excluded_lacrosse_games", []).append(f"{sport} {g.get('date')} {g['opponent']}: parsed {sum(x['outcome'] == 'goal' for x in shots)} goals, final {total_goals}")
                continue
            unc_codes = {s["team_code"] for s in shots if s["team_code"] in ("NC", "UNC")}
            rows = []
            for s in shots:
                ours = s["team_code"] in ("NC", "UNC")
                rows.append({"dataset": dataset, "sport": sport, "source": "goheels_pbp", "game_id": gid, "date": g.get("date"), "team": "UNC" if ours else g["opponent"],
                             "opponent": g["opponent"] if ours else "UNC", "period": s["period"], "clock": s["clock"], "shooter": s["shooter"],
                             "outcome": s["outcome"], "assist": s["assist"], "goalie": s["goalie"], "raw_text": s["text"]})
            insert_rows(con, "shots", SHOT_COLS, rows)
            goals = sum(r["outcome"] == "goal" for r in rows)
            try:
                total = int(g["team_score"]) + int(g["opponent_score"])
                report["validation"].append({"game": f"{sport} {g.get('date')} {g['opponent']}", "parsed_goals": goals, "final_total": total})
            except (KeyError, TypeError, ValueError):
                pass
            report["lacrosse_games"] += 1
            report["lacrosse_shots"] += len(rows)
    return report


# ---------------------------------------------------------------- upload (ingest) engine
def _key(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (h or "").lower())


# Header names seen in Hudl-style exports and spreadsheets -> canonical column. Extend this table for a new export format.
ALIASES = {
    "game_id": ["gameid", "game", "gamenumber", "opponentgame"], "date": ["date", "gamedate"], "offense": ["offense", "offteam", "team"],
    "defense": ["defense", "defteam", "opponent", "opp", "vs"], "quarter": ["qtr", "quarter", "period", "q"], "clock": ["clock", "time"],
    "down": ["dn", "down"], "distance": ["dist", "distance", "ydstogo", "togo"], "yards_to_goal": ["yardln", "yardline", "ydln", "fieldposition", "yardstogoal", "yardstoendzone"],
    "play_type": ["playtype", "type", "runpass", "rp", "action"], "off_formation": ["offform", "offformation", "formation", "offensiveformation"],
    "personnel": ["personnel", "offpersonnel", "pers"], "off_play": ["offplay", "playname", "playcall", "play"],
    "def_front": ["deffront", "front", "defensivefront", "deffmn", "defform", "defformation"], "coverage": ["coverage", "cov", "defcoverage", "secondary"],
    "blitz": ["blitz", "blitzed", "pressure"], "rushers": ["rushers", "numrushers", "passrushers"],
    "yards": ["gnls", "gainloss", "yards", "yds", "gain", "result_yards", "resultyards"], "result": ["result", "outcome", "playresult"],
    "odk": ["odk"], "shotgun": ["shotgun"], "no_huddle": ["nohuddle", "hurry"], "raw_text": ["notes", "description", "playdescription", "comment"],
}
_ALIAS_LOOKUP = {k: canon for canon, ks in ALIASES.items() for k in ks}
SHOT_ALIASES = {"game_id": ["gameid", "game"], "date": ["date"], "team": ["team", "shootingteam"], "opponent": ["opponent", "opp"], "period": ["period", "quarter", "qtr"],
                "clock": ["clock", "time"], "shooter": ["shooter", "player"], "outcome": ["outcome", "result", "shotresult"], "assist": ["assist", "assistedby"],
                "goalie": ["goalie", "goalkeeper"], "situation": ["situation", "manup", "strength", "evenup"], "shot_type": ["shottype", "type"],
                "location": ["location", "zone", "shotzone"], "raw_text": ["notes", "description"], "sport": ["sport", "program"]}
_SHOT_LOOKUP = {k: canon for canon, ks in SHOT_ALIASES.items() for k in ks}
_TRUE = {"1", "y", "yes", "true", "t", "x", "blitz", "zone blitz", "man blitz", "fire zone", "pressure"}
_FALSE = {"0", "n", "no", "false", "f", "", "none", "no blitz", "base"}
_PTYPE = {"run": "run", "rush": "run", "r": "run", "inside run": "run", "outside run": "run", "draw": "run", "qb run": "run", "scramble": "run",
          "pass": "pass", "p": "pass", "screen": "pass", "play action": "pass", "pa": "pass", "rpo": "pass", "sack": "sack",
          "punt": "kick", "kickoff": "kick", "field goal": "kick", "fg": "kick", "penalty": "penalty"}
_OUTCOME = {"goal": "goal", "g": "goal", "score": "goal", "save": "save", "saved": "save", "sv": "save", "wide": "wide", "miss": "wide", "high": "high",
            "blocked": "blocked", "block": "blocked", "post": "post", "pipe": "post", "off post": "post"}


def _int(v) -> Optional[int]:
    try:
        return int(float(str(v).strip().replace("+", "")))
    except (TypeError, ValueError):
        return None


def _down(v) -> Optional[int]:
    m = re.match(r"\s*(\d)", str(v or ""))
    return int(m.group(1)) if m and 1 <= int(m.group(1)) <= 4 else None


def norm_front(v: str) -> Optional[str]:
    t = (v or "").strip().lower()
    if not t:
        return None
    m = re.match(r"^(\d)[\s\-–/]*(\d)(?:[\s\-–/]*(\d))?(?:\b|$)", t)
    if m and len(t) <= 8:
        return "-".join(x for x in m.groups() if x)
    return t.title().replace("Okie", "Okie")


def norm_label(v: str) -> Optional[str]:
    t = re.sub(r"\s+", " ", (v or "").strip())
    return t.title() if t else None


MAX_UPLOAD_BYTES = 25_000_000
MAX_UPLOAD_ROWS = 300_000


def _read_upload(path):
    """Read an uploaded CSV defensively: size and row caps, text only, UTF-8 only. Returns (fieldnames, rows)."""
    import csv, io
    p = Path(path)
    if p.stat().st_size > MAX_UPLOAD_BYTES:
        raise ValueError(f"file too large (limit {MAX_UPLOAD_BYTES // 1_000_000} MB)")
    raw = p.read_bytes()
    if b"\x00" in raw:
        raise ValueError("not a text CSV (binary data found)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("file is not UTF-8 text; export it as CSV (UTF-8)")
    rd = csv.DictReader(io.StringIO(text, newline=""))
    rows = []
    for row in rd:
        rows.append(row)
        if len(rows) > MAX_UPLOAD_ROWS:
            raise ValueError(f"too many rows (limit {MAX_UPLOAD_ROWS})")
    return rd.fieldnames, rows


def _safe(v, report, maxlen: int = 400) -> str:
    """One uploaded value: invisible characters removed, instruction-like or oversize text blanked, formulas neutralized."""
    c, issues = sanitize.clean_cell(v or "", maxlen)
    for i in issues:
        d = report.setdefault("sanitized", {})
        d[i] = d.get(i, 0) + 1
    return sanitize.neutralize_formula(c)


def ingest_football_csv(con: sqlite3.Connection, path, dataset: str, ours: Optional[str] = None, source: str = "upload") -> Dict[str, Any]:
    fieldnames, rows_in = _read_upload(path)
    header_map = {h: _ALIAS_LOOKUP.get(_key(h)) for h in (fieldnames or [])}
    mapped = {c for c in header_map.values() if c}
    report: Dict[str, Any] = {"dataset": dataset, "rows_read": len(rows_in), "accepted": 0, "rejected": 0, "reasons": {}, "unmapped_columns": [h for h, c in header_map.items() if not c],
                              "columns_found": sorted(mapped), "warnings": []}
    for need in ("down", "distance", "yards"):
        if need not in mapped:
            raise ValueError(f"required column missing: {need} (accepted header names: {ALIASES[need]})")
    for opt in ("off_formation", "def_front", "blitz", "coverage"):
        if opt not in mapped:
            report["warnings"].append(f"no {opt} column: analysis by {opt} will not be possible with this file")
    out = []
    for n, raw in enumerate(rows_in, start=2):
        r = {header_map[h]: _safe(v, report) for h, v in raw.items() if header_map.get(h)}
        why = None
        down, dist, yds = _down(r.get("down")), _int(r.get("distance")), _int(r.get("yards"))
        if down is None:
            why = "bad or missing down"
        elif dist is None or dist < 0 or dist > 99:
            why = "bad or missing distance"
        elif yds is None or abs(yds) > 100:
            why = "bad or missing yards"
        if why:
            report["rejected"] += 1
            report["reasons"][why] = report["reasons"].get(why, 0) + 1
            continue
        pt = _PTYPE.get(r.get("play_type", "").lower(), r.get("play_type", "").lower() or "run")
        res = (r.get("result") or "").lower()
        td = int("touchdown" in res or res == "td")
        to = int(any(w in res for w in ("interception", "intercept", "fumble lost", "int")) and "incomplete" not in res)
        odk = r.get("odk", "").upper()[:1]
        ours_off = 0 if odk == "D" else (0 if odk == "K" else 1)
        if odk == "K":
            pt = "kick"
        blitz_v = r.get("blitz", "").strip().lower()
        blitz = 1 if blitz_v in _TRUE else (0 if blitz_v in _FALSE else None)
        scrim = pt in ("run", "pass", "sack")
        out.append({"dataset": dataset, "sport": "football", "source": source, "game_id": r.get("game_id"), "date": r.get("date"), "offense": (ours or "OURS") if ours_off else (r.get("defense") or "OPP"),
                    "defense": (r.get("defense") or "OPP") if ours_off else (ours or "OURS"), "ours_offense": ours_off, "quarter": _int(r.get("quarter")), "clock": r.get("clock"),
                    "down": down, "distance": dist, "yards_to_goal": _int(r.get("yards_to_goal")), "play_type": pt, "off_formation": norm_label(r.get("off_formation")),
                    "personnel": norm_label(r.get("personnel")), "off_play": norm_label(r.get("off_play")),
                    "shotgun": int(_TRUE.__contains__(r.get("shotgun", "").lower()) or "shotgun" in (r.get("off_formation", "").lower())),
                    "no_huddle": int(r.get("no_huddle", "").lower() in _TRUE), "def_front": norm_front(r.get("def_front")), "coverage": norm_label(r.get("coverage")),
                    "blitz": blitz, "rushers": _int(r.get("rushers")), "yards": yds, "result": res or None, "first_down": int(yds >= dist and scrim), "touchdown": td, "turnover": to,
                    "success": is_success(down, dist, yds, td, to) if scrim else None,
                    "explosive": (int(yds >= (20 if pt == "pass" else 10)) if scrim else None), "raw_text": r.get("raw_text")})
        report["accepted"] += 1
    con.execute("DELETE FROM plays WHERE dataset=?", (dataset,))
    insert_rows(con, "plays", PLAY_COLS, out)
    for col in ("off_formation", "def_front", "blitz", "coverage", "personnel"):
        vals = {}
        for r in out:
            if r.get(col) is not None:
                vals[r[col]] = vals.get(r[col], 0) + 1
        if vals:
            report.setdefault("labels", {})[col] = dict(sorted(vals.items(), key=lambda kv: -kv[1])[:15])
    return report


def ingest_lacrosse_csv(con: sqlite3.Connection, path, dataset: str, source: str = "upload", sport: str = "lacrosse") -> Dict[str, Any]:
    fieldnames, rows_in = _read_upload(path)
    header_map = {h: _SHOT_LOOKUP.get(_key(h)) for h in (fieldnames or [])}
    mapped = {c for c in header_map.values() if c}
    if "outcome" not in mapped:
        raise ValueError(f"required column missing: outcome (accepted header names: {SHOT_ALIASES['outcome']})")
    report: Dict[str, Any] = {"dataset": dataset, "rows_read": len(rows_in), "accepted": 0, "rejected": 0, "reasons": {}, "columns_found": sorted(mapped),
                              "unmapped_columns": [h for h, c in header_map.items() if not c], "warnings": []}
    out = []
    for raw in rows_in:
        r = {header_map[h]: _safe(v, report) for h, v in raw.items() if header_map.get(h)}
        oc = _OUTCOME.get(r.get("outcome", "").lower())
        if oc is None:
            report["rejected"] += 1
            report["reasons"]["unknown outcome"] = report["reasons"].get("unknown outcome", 0) + 1
            continue
        sit = (r.get("situation") or "").lower()
        sit = "man-up" if sit in ("manup", "man-up", "man up", "eman", "extra man", "up", "1") else ("man-down" if sit in ("mandown", "man-down", "man down", "down") else ("even" if sit in ("even", "6v6", "5v5", "0") else (norm_label(sit) or None)))
        out.append({"dataset": dataset, "sport": (r.get("sport") or sport), "source": source, "game_id": r.get("game_id"), "date": r.get("date"), "team": r.get("team"), "opponent": r.get("opponent"),
                    "period": _int(r.get("period")), "clock": r.get("clock"), "shooter": r.get("shooter"), "outcome": oc, "assist": r.get("assist"),
                    "goalie": r.get("goalie"), "situation": sit, "shot_type": norm_label(r.get("shot_type")), "location": norm_label(r.get("location")), "raw_text": r.get("raw_text")})
        report["accepted"] += 1
    con.execute("DELETE FROM shots WHERE dataset=?", (dataset,))
    insert_rows(con, "shots", SHOT_COLS, out)
    return report


# ---------------------------------------------------------------- situational statistics
def wilson(s: int, n: int, z: float = 1.645) -> Tuple[float, float]:
    """90% Wilson interval for a proportion."""
    if n == 0:
        return (0.0, 1.0)
    p = s / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _confidence(n: int) -> str:
    return "very low (n<20)" if n < 20 else ("low (n<50)" if n < 50 else ("moderate (n<150)" if n < 150 else "good (n>=150)"))


def situation_stats(con: sqlite3.Connection, filters: Optional[Dict[str, Any]] = None, group_by: Optional[List[str]] = None, k: float = 20.0) -> List[Dict[str, Any]]:
    """Success rate for scrimmage plays. `filters`: dataset, ours_offense, down, dist_min, dist_max, play_type, shotgun, blitz, and any exact-match column
    (off_formation, def_front, coverage, personnel). Each group's rate is also shrunk toward the overall rate of the filtered set with
    k pseudo-plays, so tiny groups do not look extreme. Intervals are 90% Wilson intervals."""
    f = dict(filters or {})
    where, args = ["success IS NOT NULL"], []
    for col in ("dataset", "ours_offense", "down", "shotgun", "blitz", "play_type", "off_formation", "def_front", "coverage", "personnel", "game_id", "offense", "defense"):
        if f.get(col) is not None:
            where.append(f"{col} = ?")
            args.append(f[col])
    if f.get("off_formation_in"):
        where.append(f"off_formation IN ({','.join('?' * len(f['off_formation_in']))})"); args.extend(f["off_formation_in"])
    if f.get("year") is not None:
        where.append("substr(date,1,4) = ?"); args.append(str(f["year"]))
    if f.get("not_dataset") is not None:
        where.append("dataset != ?"); args.append(f["not_dataset"])
    if f.get("datasets"):
        where.append(f"dataset IN ({','.join('?' * len(f['datasets']))})"); args.extend(f["datasets"])
    if f.get("dist_min") is not None:
        where.append("distance >= ?"); args.append(f["dist_min"])
    if f.get("dist_max") is not None:
        where.append("distance <= ?"); args.append(f["dist_max"])
    ws = " AND ".join(where)
    tot = con.execute(f"SELECT COUNT(*), SUM(success) FROM plays WHERE {ws}", args).fetchone()
    if not tot[0]:
        return []
    p0 = tot[1] / tot[0]
    cols = group_by or []
    sel = ", ".join(cols + ["COUNT(*) AS n", "SUM(success) AS s", "AVG(yards) AS avg_yards", "AVG(explosive) AS explosive"])
    q = f"SELECT {sel} FROM plays WHERE {ws}" + (f" GROUP BY {', '.join(cols)}" if cols else "") + " ORDER BY n DESC"
    rows = []
    for r in con.execute(q, args):
        n, s = r["n"], r["s"] or 0
        lo, hi = wilson(s, n)
        d = {c: r[c] for c in cols}
        d.update({"n": n, "success_rate": s / n, "shrunk_rate": (s + k * p0) / (n + k), "ci90": [lo, hi], "avg_yards": r["avg_yards"],
                  "explosive_rate": r["explosive"], "confidence": _confidence(n), "overall_rate": p0})
        rows.append(d)
    return rows


def shot_stats(con: sqlite3.Connection, filters: Optional[Dict[str, Any]] = None, group_by: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Shot-to-goal outcomes: shooting % (goals / shots), on-goal % ((goals + saves) / shots), save % (saves / on-goal shots)."""
    f = dict(filters or {})
    where, args = ["1=1"], []
    for col in ("dataset", "sport", "team", "opponent", "period", "shooter", "situation", "goalie"):
        if f.get(col) is not None:
            where.append(f"{col} = ?"); args.append(f[col])
    if f.get("year") is not None:
        where.append("substr(date,1,4) = ?"); args.append(str(f["year"]))
    if f.get("shooter_like"):
        where.append("shooter LIKE ?"); args.append(f"%{f['shooter_like']}%")
    if f.get("situation_known"):
        where.append("situation IS NOT NULL")
    if f.get("not_dataset") is not None:
        where.append("dataset != ?"); args.append(f["not_dataset"])
    having = f" HAVING COUNT(*) >= {int(f['min_shots'])}" if f.get("min_shots") else ""
    cols = group_by or []
    sel = ", ".join(cols + ["COUNT(*) AS shots", "SUM(outcome='goal') AS goals", "SUM(outcome='save') AS saves", "SUM(outcome IN ('wide','high','blocked','post','other')) AS off"])
    q = f"SELECT {sel} FROM shots WHERE {' AND '.join(where)}" + (f" GROUP BY {', '.join(cols)}" if cols else "") + having + " ORDER BY shots DESC"
    out = []
    for r in con.execute(q, args):
        sh, g, sv = r["shots"], r["goals"] or 0, r["saves"] or 0
        if not sh:
            continue
        lo, hi = wilson(g, sh)
        d = {c: r[c] for c in cols}
        d.update({"shots": sh, "goals": g, "saves": sv, "shooting_pct": g / sh, "on_goal_pct": (g + sv) / sh, "save_pct": (sv / (g + sv)) if (g + sv) else None,
                  "ci90": [lo, hi], "confidence": _confidence(sh)})
        out.append(d)
    return out


def precision_curve(con: sqlite3.Connection, filters: Dict[str, Any], sizes: List[int], trials: int = 200, seed: int = 7) -> List[Dict[str, Any]]:
    """How the uncertainty of one situational success rate shrinks as more games are available: sample `g` games at random, many times."""
    import random
    f = dict(filters)
    games = [r[0] for r in con.execute("SELECT DISTINCT game_id FROM plays WHERE success IS NOT NULL" + (" AND dataset=?" if f.get("dataset") else ""), [f["dataset"]] if f.get("dataset") else [])]
    rng = random.Random(seed)
    out = []
    for g in sizes:
        if g > len(games):
            continue
        widths, ns, ests = [], [], []
        for _ in range(trials):
            pick = rng.sample(games, g)
            where, args = ["success IS NOT NULL", f"game_id IN ({','.join('?' * len(pick))})"], list(pick)
            for col in ("dataset", "ours_offense", "down", "shotgun", "play_type", "off_formation", "def_front"):
                if f.get(col) is not None:
                    where.append(f"{col}=?"); args.append(f[col])
            if f.get("dist_min") is not None:
                where.append("distance>=?"); args.append(f["dist_min"])
            if f.get("dist_max") is not None:
                where.append("distance<=?"); args.append(f["dist_max"])
            n, s = con.execute(f"SELECT COUNT(*), SUM(success) FROM plays WHERE {' AND '.join(where)}", args).fetchone()
            if n:
                lo, hi = wilson(s or 0, n)
                widths.append(hi - lo); ns.append(n); ests.append((s or 0) / n)
        if widths:
            mean = sum(ests) / len(ests)
            sd = math.sqrt(sum((e - mean) ** 2 for e in ests) / len(ests))
            out.append({"games": g, "avg_plays_in_situation": sum(ns) / len(ns), "avg_ci_width": sum(widths) / len(widths), "spread_of_estimates_sd": sd})
    return out


def build_team_public(team_key: str, db_path, root=None) -> Dict[str, Any]:
    """Parse cached box-score play-by-play for an added program (data/teams/<key>) into dataset <real_dataset>."""
    from . import teams as _teams
    t = _teams.registry()[team_key]
    root = Path(root) if root else _teams.ROOT
    d = root / t["data_dir"]
    con = connect(db_path)
    ds = t["real_dataset"]
    con.execute("DELETE FROM plays WHERE dataset=?", (ds,))
    report = {"team": team_key, "games": 0, "plays": 0, "games_without_pbp": []}
    aliases = [a.lower() for a in t["aliases"]] + [t["name"].lower()]
    for sf in sorted(d.glob("football_*_schedule.json")):
        for g in json.loads(sf.read_text()):
            url = g.get("boxscore_url")
            if not (url and g.get("result")):
                continue
            cand = d / "raw" / (re.sub(r"[^A-Za-z0-9]+", "_", url.strip("/")) + ".html")
            if not cand.exists():
                continue
            pl = parse_football_pbp(cand.read_text())
            names = {p["offense"] for p in pl if p["offense"]}
            ours_name = next((n for n in names if any(a in n.lower() or n.lower() in a for a in aliases)), None)
            if not pl or ours_name is None:
                report["games_without_pbp"].append(f"{g.get('date')} {g['opponent']}")
                continue
            rows = []
            for p in pl:
                if p["offense"] is None:
                    continue
                ours = int(p["offense"] == ours_name)
                scrim = p["play_type"] in ("run", "pass", "sack")
                rows.append({"dataset": ds, "sport": "football", "source": "athletics_site_pbp", "game_id": str(g.get("id")), "date": g.get("date"),
                             "offense": t["short"] if ours else g["opponent"], "defense": g["opponent"] if ours else t["short"], "ours_offense": ours,
                             "down": p["down"], "distance": p["distance"], "play_type": p["play_type"], "shotgun": p["shotgun"], "no_huddle": p["no_huddle"],
                             "yards": p["yards"], "result": p["result"], "first_down": p["first_down"], "touchdown": p["touchdown"], "turnover": p["turnover"],
                             "success": is_success(p["down"], p["distance"], p["yards"], p["touchdown"], p["turnover"]) if scrim else None,
                             "explosive": (int((p["yards"] or 0) >= (20 if p["play_type"] == "pass" else 10)) if scrim and p["yards"] is not None else None),
                             "raw_text": p["text"]})
            insert_rows(con, "plays", PLAY_COLS, rows)
            report["games"] += 1
            report["plays"] += len(rows)
    return report

"""Parsers for the older, server-rendered Sidearm Sports sites (e.g. ncataggies.com, vuusports.com). goheels.com uses a newer
data-payload format handled in site2api.py; these sites put the data in HTML (schedule list items, roster list items, stat tables), so this
module reads the HTML. Box scores use the same play-by-play text as goheels, parsed by plays.parse_football_pbp.
Fetching is polite (robots.txt, crawl delay, cache) via site2api.PoliteFetcher."""
from __future__ import annotations

import html as _html
import re
from typing import Any, Dict, List, Optional

_MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def season_paths(sport: str, year: int) -> List[str]:
    """Sidearm uses /schedule/2025 for recent seasons but /schedule/2024-25 for older ones on some sites; try both."""
    return [f"/sports/{sport}/schedule/{year}", f"/sports/{sport}/schedule/{year}-{str(year + 1)[2:]}"]


def boxscore_season(html: str) -> Optional[int]:
    m = re.search(r"/stats/(\d{4})(?:-\d{2})?/", html)
    return int(m.group(1)) if m else None


def parse_schedule(page: str, season: int) -> List[Dict[str, Any]]:
    """Games in the same shape as the goheels.com schedule JSON (id, date, opponent, at_vs, location, conference, state, result, scores, boxscore_url)."""
    out = []
    page = page.replace("\r\n", "\n").replace("\r", "\n")  # live responses use CRLF; cached files are read with newlines normalized
    for b in re.split(r'(?=<li[^>]+class="sidearm-schedule-game )', page)[1:]:
        b = b[: b.find("</li>\n", b.find("game-details")) + 6] if "game-details" in b else b
        head = re.search(r'<li[^>]+class="([^"]*)"[^>]*', b)
        cls = head.group(1) if head else ""
        gid = re.search(r'data-game-id="(\d+)"', b)
        date_txt = _txt(" ".join(re.findall(r"<span>([^<]*)</span>", b[b.find("opponent-date"):b.find("opponent-date") + 400])))
        dm = re.search(r"([A-Z][a-z]{2}) (\d{1,2})", date_txt)
        if not dm or dm.group(1) not in _MONTHS:
            continue
        month, day = _MONTHS[dm.group(1)], int(dm.group(2))
        year = season + 1 if month <= 3 else season  # football: Aug-Dec in the season year, playoffs/bowls in Jan-Mar
        tm = re.search(r"(\d{1,2}(?::\d{2})? ?[AP]\.?M\.?|TBA|TBD|Noon)", date_txt, re.I)
        opp = re.search(r'sidearm-schedule-game-opponent-name">(.*?)</div>', b, re.S)
        opponent = re.sub(r"\s*\((?:[^)]*)\)\s*$", "", _txt(opp.group(1))) if opp else ""
        opponent = re.sub(r"^(?:No\.|#)\s*\d+\s+", "", opponent)
        vs = re.search(r'sidearm-schedule-game-(away|home|neutral)"?>\s*([^<]*)<', b)
        at_vs = "at" if "sidearm-schedule-away-game" in cls else ("vs" if "sidearm-schedule-home-game" in cls else ("vs" if vs and vs.group(1) == "home" else "vs"))
        loc = re.search(r'sidearm-schedule-game-location">(.*?)</div>', b, re.S)
        location = _txt(loc.group(1)) if loc else ""
        spans = [s.strip() for s in re.findall(r"<span>([^<]*)</span>", b[b.find("game-result"):b.find("game-result") + 400])] if "game-result" in b else []
        res = next((s.rstrip(",") for s in spans if re.fullmatch(r"[WLT],?", s)), None)
        sc = next((s for s in spans if re.fullmatch(r"\d+-\d+", s)), None)
        done = "sidearm-schedule-game-completed" in cls and res is not None and sc is not None
        team_score = opponent_score = None
        if done:
            a, c = (int(x) for x in sc.split("-"))
            team_score, opponent_score = (a, c) if res != "L" else (c, a) if a < c else (a, c)
            team_score, opponent_score = (max(a, c), min(a, c)) if res == "W" else ((min(a, c), max(a, c)) if res == "L" else (a, c))
        box = re.search(r'href="(/sports/[a-z\-]+/stats/[^"]+/boxscore/\d+)"', b)
        cm = re.search(r'sidearm-schedule-game-conference show-on-medium[^>]*>\s*([A-Za-z0-9&\-]+)', b)
        conf = bool(cm)
        out.append({"id": int(gid.group(1)) if gid else None, "date": f"{year:04d}-{month:02d}-{day:02d}", "time": tm.group(1) if tm else "", "opponent": opponent,
                    "at_vs": at_vs, "location": location, "conference": conf, "state": "GAMECOMPLETE" if done else "SCHEDULED", "result": res if done else None,
                    "team_score": str(team_score) if done else None, "opponent_score": str(opponent_score) if done else None,
                    "boxscore_url": box.group(1) if (box and done) else None})
    return out


def parse_roster(page: str) -> List[Dict[str, Any]]:
    players = []
    page = page.replace("\r\n", "\n").replace("\r", "\n")
    for b in re.split(r'(?=<li class="sidearm-roster-player")', page)[1:]:
        b = b[: b.find("</li>\n") + 6] if "</li>\n" in b else b[:6000]
        name = re.search(r'sidearm-roster-player-name">.*?<a[^>]*>(.*?)</a>', b, re.S)
        if not name:
            name = re.search(r'aria-label="([^"]+?) - View Profile"', b)
        num = re.search(r'sidearm-roster-player-jersey-number">\s*([^<\s]+)', b)
        pos = re.search(r'sidearm-roster-player-position-long-short[^>]*>\s*([^<]+)<', b)
        short = re.search(r'sidearm-roster-player-position">\s*<span[^>]*>\s*<span[^>]*>[^<]*</span>\s*<span[^>]*>\s*([^<]+)<', b)
        cl = re.search(r'sidearm-roster-player-academic-year[^>]*>\s*([^<]+)<', b)
        home = re.search(r'sidearm-roster-player-hometown[^>]*>\s*([^<]+)<', b)
        nm = _txt(name.group(1)) if name else None
        if not nm:
            continue
        parts = nm.split()
        players.append({"firstName": parts[0], "lastName": " ".join(parts[1:]), "jerseyNumber": num.group(1) if num else None,
                        "positionLong": _txt(pos.group(1)) if pos else (_txt(short.group(1)) if short else None),
                        "academicYearLong": _txt(cl.group(1)) if cl else None, "hometown": _txt(home.group(1)) if home else None})
    return players


def parse_stat_tables(page: str) -> Dict[str, List[Dict[str, str]]]:
    """Every captioned table on a season stats page -> list of row dicts (generic; names kept as printed)."""
    out = {}
    for t in re.findall(r"<table.*?</table>", page, re.S):
        cap = re.search(r"<caption[^>]*>(.*?)</caption>", t, re.S)
        heads = [_txt(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", t.split("<tbody")[0], re.S)]
        if not cap or not heads:
            continue
        rows = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t.split("<tbody", 1)[-1], re.S):
            cells = [_txt(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
            if cells and len(cells) <= len(heads) + 1:
                rows.append(dict(zip(heads, cells)))
        if rows:
            out[_txt(cap.group(1))] = rows
    return out

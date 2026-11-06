"""Natural-language UNC data lookup: resolves sport / season / opponent / player / stat from a question, runs the
matching structured lookup, and returns an answer-ready sentence plus compact data and how it was interpreted.

This is a rule-based semantic parser. It gives a small model one easy tool (copy the user's question) instead of
asking it to fill in many structured arguments correctly.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import plays as _plays, spell as _spell
from .predict import Predictor

SPORTS = ("mens-lacrosse", "womens-lacrosse", "football")
LABEL = {"mens-lacrosse": "men's lacrosse", "womens-lacrosse": "women's lacrosse", "football": "football"}
SKIP_ROWS = {"team", "total", "totals", "opponents", "opponent"}

# word pattern -> (category, metric, pretty name) per sport
FB_STATS = [
    (r"tackles? for (a )?loss|\btfl", "Defensive", "totalTacklesForLoss", "tackles for loss"),
    (r"\bsacks?", "Defensive", "totalSacks", "sacks"),
    (r"passes? (broken up|breakups?)|breakups?", "Defensive", "passBreakups", "pass breakups"),
    (r"(thrown|passing|quarterback|qb).*interceptions?|interceptions? thrown", "Passing", "interceptions", "interceptions thrown"),
    (r"interceptions?|\bpicks?\b", "Defensive", "passesIntercepted", "interceptions"),
    (r"\btackles?", "Defensive", "totalTackles", "tackles"),
    (r"passing touchdowns?|touchdown passes|passing tds?", "Passing", "touchdowns", "passing touchdowns"),
    (r"completions?", "Passing", "completions", "completions"),
    (r"passing|passer|passes|throw", "Passing", "yards", "passing yards"),
    (r"receiving touchdowns?|receiving tds?", "Receiving", "touchdowns", "receiving touchdowns"),
    (r"receptions?|catches|caught", "Receiving", "number", "receptions"),
    (r"receiving|receiver|yards receiving", "Receiving", "yards", "receiving yards"),
    (r"rushing touchdowns?|rushing tds?", "Rushing", "touchdowns", "rushing touchdowns"),
    (r"rush|ground|running back|carries", "Rushing", "net", "net rushing yards"),
    (r"field goals?", "FieldGoal", "made", "field goals made"),
    (r"punt", "Punting", "average", "punting average"),
    (r"points?|scor(ed|ing|er)|touchdowns?", "Scoring", "points", "points"),
]
LAX_STATS = [
    (r"ground balls?", "overall", "miscStats.groundBalls", "ground balls"),
    (r"caused turnovers?", "overall", "miscStats.causedTurnovers", "caused turnovers"),
    (r"draw controls?", "overall", "miscStats.drawControls", "draw controls"),
    (r"face-?offs? won|face-?offs?", "overall", "miscStats.faceoffsWon", "faceoffs won"),
    (r"saves?", "overall", "goalieStatsSaves", "saves"),
    (r"assists?", "overall", "shotStats.assists", "assists"),
    (r"shots on goal", "overall", "shotStats.shotsOnGoal", "shots on goal"),
    (r"shots?", "overall", "shotStats.shots", "shots"),
    (r"goals?|scor(ed|ing|er)", "overall", "shotStats.goals", "goals"),
    (r"points?", "overall", "shotStats.points", "points"),
    (r"turnovers?", "overall", "miscStats.turnovers", "turnovers"),
]


# formation words a coach uses: 2x2, 3x1, trips, empty, bunch, pistol, ace, i-form, pro set, ... (matched against the labels in charted data)
FORM_TERMS = re.compile(r"(?<![a-z0-9])(\d ?x ?\d|trips|empty|bunch|pistol|ace|i-?form(?:ation)?|pro set|singleback|wing|doubles|quads|twins|spread|slot|wishbone|flexbone|jumbo|heavy|wildcat|trey|deuce|goal ?line|full ?house|diamond)(?![a-z0-9])", re.I)

# team-level season totals from the stats files: (question pattern, key after "our"/"opponent", pretty name, kind)
FB_TEAM = [
    (r"(third|3rd)[- ]down (conversion|percentage|rate|pct|conversions)", "ThirdDown", "third-down conversions", "conv"),
    (r"(fourth|4th)[- ]down (conversion|percentage|rate|pct|conversions)", "FourthDown", "fourth-down conversions", "conv"),
    (r"(?<!on )(?<!in )\bfirst downs\b", "FirstDowns", "first downs", "num"),
    (r"total offense|total yards|offensive yards|yards of offense", "TotalOffense", "total offense (yards)", "num"),
    (r"points per game|scoring offense|points a game", "PointsPerGame", "points per game", "num"),
    (r"penalty yards|penalties", "PenaltiesYards", "penalties (number-yards)", "num"),
    (r"time of possession|possession time", "TimeOfPosession", "time of possession", "num"),
    (r"red ?zone", "RedzoneScores", "red-zone scores (scores-attempts)", "num"),
    (r"passing yards per game", "PassingAveragePerGame", "passing yards per game", "num"),
    (r"rushing yards per game", "RushingYardsAveragePerGame", "rushing yards per game", "num"),
    (r"yards per play", "TotalAveragePerPlay", "yards per play", "num"),
    (r"total plays|offensive plays", "TotalPlays", "total plays", "num"),
    (r"fumbles", "FumblesNumAndLost", "fumbles (number-lost)", "num"),
]
LAX_TEAM = [
    (r"face-?off (percentage|pct|%|rate)", "FaceoffPercentage", "faceoff percentage", "num"),
    (r"clear(ing)? (percentage|pct|%|rate)", "ClearsPercentage", "clear percentage", "num"),
    (r"free[- ]position (percentage|pct|%|rate)", "FreePositionPercentage", "free-position percentage", "num"),
    (r"goals per game|scoring offense", "GoalsScoredPerGame", "goals per game", "num"),
    (r"team (ground balls|caused turnovers|draw controls|goals|assists)", None, None, "lax"),
]
_POS_WORDS = ("offensive line", "defensive line", "defensive back", "wide receiver", "running back", "tight end", "quarterback",
              "linebacker", "kicker", "punter", "long snapper", "attacker", "attack", "midfielder", "midfield", "defender", "defense", "goalie", "goalkeeper")


def _num(v) -> Optional[float]:
    try:
        return float(str(v).replace("%", "").replace(",", ""))
    except (TypeError, ValueError):
        return None


def _norm(s: str) -> str:
    s = re.sub(r"^#\d+\s+", "", s or "")
    s = re.sub(r"\(.*?\)", "", s)
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).strip()


def _disp(name: str) -> str:
    """'Humphrey, Chloe' -> 'Chloe Humphrey' so a small model does not read it as two people."""
    if "," in (name or ""):
        last, first = [x.strip() for x in name.split(",", 1)]
        return f"{first} {last}".strip()
    return name or ""


def _dig(row: Dict[str, Any], metric: str):
    cur: Any = row
    for part in metric.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


class UncData:
    def __init__(self, unc_dir):
        self.dir = Path(unc_dir)
        self._cache: Dict[Tuple[str, str, Optional[int]], Any] = {}

    def seasons(self, kind: str, sport: str) -> List[int]:
        out = []
        for f in self.dir.glob(f"{sport}_*_{kind}.json"):
            out.append(int(f.stem.split("_")[-2]))
        return sorted(out)

    def load(self, kind: str, sport: str, season: Optional[int] = None):
        key = (kind, sport, season)
        if key not in self._cache:
            f = self.dir / (f"{sport}_{season}_{kind}.json" if season else f"{sport}_{kind}.json")
            self._cache[key] = json.loads(f.read_text()) if f.exists() else None
        return self._cache[key]


class UncQuery:
    def __init__(self, unc_dir, team: Optional[Dict[str, Any]] = None):
        self.data = UncData(unc_dir)
        self.pred = Predictor(unc_dir, vs_is_home=bool(team and team.get('kind') == 'added'))
        self.plays_db = default_dir().parent / "plays" / "plays.db"
        self.team = team if (team and team.get("kind") == "added") else None
        self.short = self.team["short"] if self.team else "UNC"
        self.real_dataset = self.team["real_dataset"] if self.team else "unc_public"

    # ---------------- interpretation ----------------
    def sport_of(self, q: str) -> Optional[str]:
        ql = q.lower()
        if re.search(r"women'?s? lacrosse|womens lacrosse|wlax|women lacrosse|girls lacrosse", ql):
            return "womens-lacrosse"
        if re.search(r"men'?s? lacrosse|mens lacrosse|mlax|men lacrosse", ql):
            return "mens-lacrosse"
        if "football" in ql or re.search(r"\bfb\b|tar heel football|special teams|quarterbacks? coach|offensive (line )?coach|\bnfl\b", ql):
            return "football"
        if "lacrosse" in ql or "lax" in ql:
            return "womens-lacrosse" if re.search(r"\bwomen|\bgirls|\bher\b|\bshe\b", ql) else "mens-lacrosse"
        return None

    def season_of(self, q: str, sport: str, kind: str) -> Optional[int]:
        if re.search(r"\bsince 20[0-3]\d\b|all[- ]time|over the years|historically", q, re.I):
            return None  # a span of seasons, not one season
        years = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", q)]
        have = self.data.seasons(kind, sport)
        if years:
            return years[0]
        ql = q.lower()
        if have and re.search(r"this season|current|latest|right now|so far|this year", ql):
            return have[-1] if kind != "roster" else have[-1]
        if have and re.search(r"last season|last year|previous season", ql):
            return have[-2] if len(have) > 1 else have[-1]
        return None

    def find_opponent(self, q: str, games: List[Dict[str, Any]]) -> Optional[str]:
        from .predict import norm_opp as _core
        ql = " " + _core(q) + " "
        best, best_len = None, 0
        for g in games:
            o = _core(g.get("opponent") or "")
            if o and f" {o} " in ql and len(o) > best_len:
                best, best_len = g.get("opponent"), len(o)
        return best

    def find_player(self, q: str, sport: str, season: Optional[int]) -> Optional[Dict[str, Any]]:
        ql = " " + _norm(q) + " "
        seasons = [season] if season else list(reversed(self.data.seasons("roster", sport)))
        cands = []
        for s in seasons:
            for p in self.data.load("roster", sport, s) or []:
                full = _norm(f"{p['firstName']} {p['lastName']}")
                if full and f" {full} " in ql:
                    cands.append((len(full), s, p))
        if cands:
            cands.sort(key=lambda x: (-x[0], -x[1]))
            return dict(cands[0][2], _season=cands[0][1])
        return None

    def stat_of(self, q: str, sport: str):
        ql = q.lower()
        for pat, cat, metric, pretty in (FB_STATS if sport == "football" else LAX_STATS):
            if re.search(pat, ql):
                return cat, metric, pretty
        return None

    def intent_of(self, q: str, has_opp: bool, has_player: bool, stat, sport_hint: Optional[str] = None) -> str:
        ql = q.lower()
        if re.search(r"head coach|coach(es)?\b|coordinator|staff|who runs|in charge of|oversees", ql) and not has_player:
            return "coaches"
        if re.search(r"box ?score", ql):
            return "boxscore"
        if re.search(r"\b(defin(e|ed|ition)|meaning of|explain|what does .{0,30} mean|what counts as)\b.{0,60}(success|explosive)|how (is|are|do you|does).{0,30}(success rate|explosive|successful).{0,25}(calculated|computed|measured|defined|decided)|(success rate|explosive plays?).{0,30}(mean|defined|calculated|computed)", ql) and not re.search(r"\b(19|20)\d\d\b", ql):
            return "definition"
        if has_player is False and re.search(r"\b(heaviest|lightest|tallest|shortest|biggest|largest|smallest) (player|guy|athlete|quarterback|lineman|linebacker|receiver|kicker|punter|goalie|midfielder|attacker|defender|back)s?\b|\b(heaviest|lightest|tallest|shortest)\b|who (is|are) the (biggest|smallest)", ql):
            return "roster_extreme"
        if re.search(r"(biggest|largest|worst|closest|narrowest|smallest|highest|lowest|best)\b.{0,25}\b(win|victory|loss|defeat|margin|game|score|scoring)\b|\bblowouts?\b|highest[- ]scoring|lowest[- ]scoring|\b(game|match)\b.{0,40}\b(closest|narrowest|smallest margin|biggest win|worst loss|highest[- ]scoring)\b|how many (home|away|road|neutral|conference|ranked) (games|matches|contests)|home games|away games|road games|(home|away) (record|schedule)", ql) and (not stat or re.search(r"highest[- ]scoring|lowest[- ]scoring|\bgame\b.{0,40}\b(closest|biggest win|worst loss)", ql)):
            return "game_extreme"
        if self._team_stat_of(ql, sport_hint) and not has_player and not re.search(r"success rate|\b(and|&) (short|medium|long|\d+)\b|\bblitz|explosive", ql):
            return "team_stat"
        sits = self._situations(ql)
        if len(sits) >= 2 or re.search(r"which down|best down|worst down|what down|each down|by down", ql):
            return "compare_situations"
        if re.search(r"success rate|conversion rate|third[- ]down|fourth[- ]down|\b(1st|2nd|3rd|4th|first|second|third|fourth) (and|&|down)\b|\bblitz|explosive plays?", ql) and not re.search(r"predict|forecast", ql):
            return "situational"
        if re.search(r"shooting (percentage|pct|%)|shot (percentage|accuracy)|save (percentage|pct|%)|on[- ]goal (percentage|rate|%)|shots? on goal (percentage|rate)|shot[- ]to[- ]goal|goal percentage|shooting accuracy|best shooters?|shots and goals|how many shots (did|has|have) (unc|carolina|the tar heels?)|how (does|do|did) .{0,30}\\bshoot\\b|even[- ]strength|(man-?up|extra[- ]man).*(shot|goal)", ql):
            return "shots"
        if re.search(r"predict|forecast|chances?\b|probab|likel(y|ihood)|will (unc|carolina|the tar heels?|[a-z' ]{0,25}) (win|beat)|who (will|is going to) win|win probability|expected to (win|beat)|\bodds\b", ql):
            return "predict"
        if has_opp and re.search(r"all[- ]time|history|series|over the years|every (time|meeting)|head[- ]to[- ]head|meetings|record (against|vs\.?|versus|in games against)|how (has|have) .* (done|fared|performed)( against)?|since 20\d\d|between .* and|historically", ql):
            return "history"
        if re.search(r"which (opponents?|teams)|toughest|struggl|best record against|most often|repeat opponents|common opponents|nemesis", ql):
            return "opponent_table"
        if re.search(r"how many (players|athletes|people|guys|girls|student)|roster size|size of .*roster|roster (count|total|number)|players? (are )?on the roster|how big|head ?count|carried|how deep|(count|number of) (the )?(players|guys|athletes|girls)", ql):
            return "roster_count"
        if has_player and not re.search(r"who (led|has|had)|most|top\b", ql):
            if stat and re.search(r"how many|how much|total|stats?|did .* (score|have|record|throw|catch|rush)|yards|goals|assists|points|tackles|sacks", ql):
                return "player_stat"
            return "player_info"
        explicit_record = re.search(r"win[- /]?loss|\bw-l\b|\bwl\b|record\b|how many wins|wins? did|win count|games did .* win|wins?\b.*losses|win percentage|win rate|winning percentage|scoring margin|point differential|season summary", ql)
        if has_opp and not explicit_record:
            return "game_result"
        if re.search(r"win[- /]?loss|\bw-l\b|tally|record\b|how many wins|wins? did|win count|games did .* win|wins?\b.*losses|how many (games|matches) (did|have|has).*(win|won|lose|lost)|win percentage|win rate|winning percentage|average scoring margin|scoring margin|point differential|season summary|how (did|'?d) .* (do|finish|fare)", ql):
            return "record"
        if has_opp and re.search(r"score|result|against|vs\.?|versus|beat|beaten|lose|lost|win|won|game|match|play", ql):
            return "game_result"
        if stat and re.search(r"who|which player|led|leader|leads|most|top|best|highest|lowest|fewest|average|total|team", ql):
            return "leaders"
        if re.search(r"schedule|upcoming|next game|when do|who (does|did|will) .* play|opponents?|games? (are|were|is)", ql):
            return "schedule"
        if stat:
            return "leaders"
        if re.search(r"how (good|bad|strong|weak|well|successful)|how (is|are|has|have) .{0,30}(doing|done|been|looked|performed)|tell me about|overview|summary|profile|state of|what do you know about|\bstrengths?\b|\bweakness", ql):
            return "overview"
        return "unknown"

    # ---------------- execution ----------------
    # ---------------- compound questions, typo retry
    _SPLIT = re.compile(r"\s*(?:\?\s+(?=[A-Za-z])|;\s+|\s+(?:and|also|plus|then)\s+(?=(?:who|what|how|which|when|where|is|are|did|does|do|has|have)\b))", re.I)

    def _known_words(self) -> set:
        if not hasattr(self, "_known"):
            words = set()
            for sp in SPORTS:
                for sn in self.data.seasons("roster", sp):
                    for p in self.data.load("roster", sp, sn) or []:
                        words |= set(re.findall(r"[a-z']+", f"{p.get('firstName', '')} {p.get('lastName', '')} {p.get('hometown', '')} {p.get('highSchool', '')}".lower()))
                for sn in self.data.seasons("schedule", sp):
                    for g in self.data.load("schedule", sp, sn) or []:
                        words |= set(re.findall(r"[a-z']+", (g.get("opponent") or "").lower()))
                for c in self.data.load("coaches", sp) or []:
                    words |= set(re.findall(r"[a-z']+", c["name"].lower()))
            self._known = words
        return self._known

    def answer(self, question: str) -> Dict[str, Any]:
        parts = [p.strip(" ?") for p in self._SPLIT.split(question) if p and p.strip(" ?")]
        if len(parts) < 2 or len(parts) > 3 or any(len(p.split()) < 3 for p in parts):
            return self._answer_one(question)
        prog_re = re.compile(r"women'?s lacrosse|men'?s lacrosse|lacrosse|football", re.I)
        year_re = re.compile(r"\b20[12]\d\b")
        prog = prog_re.search(parts[0])
        yr = year_re.search(parts[0])
        outs, lines, ok = [], [], 0
        for i, part in enumerate(parts):
            q_i = part + "?"
            if i:  # a later part that names no program or season shares the first part's
                if prog and not self.sport_of(part) and self._team_key(part) == "unc":
                    q_i = f"{part} for {prog.group(0)}?"
                if yr and not year_re.search(part):
                    q_i = q_i.rstrip("?") + f" in {yr.group(0)}?"
            r = self._answer_one(q_i)
            outs.append(r)
            if isinstance(r.get("answer"), str):
                ok += 1
                lines.append(f"{i + 1}. {r['answer']}")
            else:
                lines.append(f"{i + 1}. (could not answer \"{part}\": {r.get('error', 'no answer')})")
        if not ok:
            return outs[0]
        first = next(o for o in outs if isinstance(o.get("answer"), str))
        return {"answer": f"Your question has {len(parts)} parts:\n" + "\n".join(lines), "data": [o.get("data") for o in outs], "verbatim": True,
                "interpreted_as": first.get("interpreted_as")}

    def _sport_from_roster(self, q: str) -> Optional[str]:
        """No program named, but a player is: the one program whose roster has that name."""
        ql = " " + _norm(q) + " "
        found = set()
        for sp in SPORTS:
            for sn in self.data.seasons("roster", sp):
                for p in self.data.load("roster", sp, sn) or []:
                    full = _norm(f"{p['firstName']} {p['lastName']}")
                    if len(full) > 5 and f" {full} " in ql:
                        found.add(sp)
        return found.pop() if len(found) == 1 else None

    @staticmethod
    def _team_key(q: str) -> str:
        from . import teams as _t
        return _t.resolve(q)

    def _multi_stat(self, question: str) -> Optional[List[str]]:
        """'who led in rushing yards and passing yards' -> one question per statistic, when two or three different statistics are joined by and / & / a comma."""
        sport = self.sport_of(question) or ("football" if re.search(r"\bunc\b|carolina|tar heels?", question, re.I) else None)
        if sport is None or self.find_player(question, sport, None):
            return None
        spans: List[Tuple[int, int, str]] = []
        for pat, cat, metric, pretty in (FB_STATS if sport == "football" else LAX_STATS):
            for m in re.finditer(pat, question, re.I):
                st, en = m.start(), m.end()
                while st > 0 and question[st - 1].isalpha():
                    st -= 1
                while en < len(question) and question[en].isalpha():
                    en += 1
                if not any(st < e2 and en > s2 for s2, e2, _ in spans) and not any(pretty == pr for _, _, pr in spans):
                    spans.append((st, en, pretty))
        spans.sort()
        if not 2 <= len(spans) <= 3:
            return None
        for (s1, e1, _), (s2, e2, _) in zip(spans, spans[1:]):
            gap = question[e1:s2]
            if not re.fullmatch(r"(\s+(yards|touchdowns|tds|per game))?\s*(,|&|and|,\s*and)\s*", gap, re.I):
                return None
        outs = []
        for k in range(len(spans)):
            q = question
            for j in sorted((j for j in range(len(spans)) if j != k), reverse=True):
                st, en, _ = spans[j]
                tail = re.match(r"\s+(yards|touchdowns|tds|per game)\b", question[en:], re.I)
                if tail:
                    en += tail.end()
                lead = re.search(r"(\s*(,|&|\band\b)\s*)$", question[:st], re.I)
                q = q[:(lead.start() if lead else st)] + q[en:] if lead else q[:st] + re.sub(r"^\s*(,|&|and)\s*", " ", q[en:], flags=re.I)
            outs.append(re.sub(r"\s+", " ", q).strip())
        return outs

    def _answer_one(self, question: str) -> Dict[str, Any]:
        ms = self._multi_stat(question)
        if ms:
            rs = [self._answer_typed(x) for x in ms]
            if all(isinstance(r.get("answer"), str) for r in rs):
                return {"answer": f"{len(rs)} statistics, answered separately:\n" + "\n".join(f"{i + 1}. {r['answer']}" for i, r in enumerate(rs)), "data": [r.get("data") for r in rs],
                        "verbatim": True, "interpreted_as": rs[0].get("interpreted_as")}
        out = self._answer_typed(question)
        if "error" in out:  # second try with repaired spelling
            fixed, changes = _spell.correct(question, self._known_words())
            if changes:
                out2 = self._answer_typed(fixed)
                if "error" not in out2 and isinstance(out2.get("answer"), str):
                    out2["answer"] = "(spelling corrected: " + ", ".join(f"{a} -> {b}" for a, b in changes) + ")\n" + out2["answer"]
                    out2["spelling"] = changes
                    return out2
        return out

    def _answer_typed(self, question: str) -> Dict[str, Any]:
        out = self._answer(question)
        if isinstance(out.get("answer"), str):
            out["verbatim"] = True  # the model never rewrites a data answer: it can only copy what the lookup returned
        if self.team and isinstance(out.get("answer"), str):
            out["answer"] = re.sub(r"\bUNC\b(?! Athletics)", self.short, out["answer"])
        if self.team and isinstance(out.get("error"), str):
            out["error"] = out["error"].replace("UNC", self.short)
        return out

    def _answer(self, question: str) -> Dict[str, Any]:
        sport = self.sport_of(question)
        if self.team:
            if sport is not None and sport not in self.team["sports"]:
                return {"error": f"{self.team['name']} is only supported for football in this data (no {LABEL[sport]} data)."}
            if sport is None:
                sport = "football"
        if sport is None and re.search(r"\b(1st|2nd|3rd|4th|first|second|third|fourth) (and|&|down)\b|third[- ]down|fourth[- ]down|\bblitz", question.lower()):
            sport = "football"
        if sport is None and re.search(r"success rate|successful play|explosive|which down|best down|worst down|each down|by down", question.lower()):
            sport = "football"
        if sport is None:
            sport = self._sport_from_staff(question) or self._sport_from_roster(question) or self._sport_from_stat(question)
        if sport is None and not re.search(r"\bunc\b|carolina|tar ?heels?|chapel hill|virginia union|vuu|a&t|aggies|coach|belichick", question.lower()):
            return {"error": "I only have data for UNC Chapel Hill football, men's lacrosse and women's lacrosse, plus Virginia Union University and North Carolina A&T "
                             "State University football. I don't have data for that."}
        if sport is None:
            return {"error": "Which UNC program? Say football, men's lacrosse or women's lacrosse.",
                    "available": {s: {"roster": self.data.seasons("roster", s), "schedule": self.data.seasons("schedule", s),
                                      "stats": self.data.seasons("stats", s)} for s in SPORTS}}
        label = LABEL[sport]
        interp: Dict[str, Any] = {"sport": sport}
        kind_for_season = "schedule"
        season = self.season_of(question, sport, kind_for_season)
        stat = self.stat_of(question, sport)
        player = self.find_player(question, sport, season)
        sched_seasons = [season] if season else self.data.seasons("schedule", sport)
        games_all = [dict(g, _season=s) for s in sched_seasons for g in (self.data.load("schedule", sport, s) or [])]
        opp = self.find_opponent(question, games_all)
        intent = self.intent_of(question, bool(opp), bool(player), stat, sport)
        interp.update({"season": season, "intent": intent, "opponent": opp,
                       "player": f"{player['firstName']} {player['lastName']}" if player else None,
                       "stat": stat[2] if stat else None})
        try:
            fn = getattr(self, f"_do_{intent}", None)
            if fn is None:
                nm = re.search(r"\b(?:does|did|is|was|has|about|for) ((?:[A-Z][a-z'.-]+ ){1,2}[A-Z][a-z'.-]+)\b", question)
                if nm and not re.search(r"UNC|Carolina|Tar Heel|Chapel|Lacrosse|Football|Women|Men", nm.group(1)):
                    return {"error": f"I couldn't find anyone named {nm.group(1)} in the {label} rosters or coaching staff.", "interpreted_as": interp}
                eg = (f"'What was UNC {label}'s record in {season or (self.data.seasons('schedule', sport) or ['2025'])[-1]}?', "
                      f"'Who is the head coach of UNC {label}?', "
                      + ("'Who had the most sacks in 2025?'" if sport == "football" else "'Who scored the most goals in 2025?'"))
                return {"error": "I could not interpret that UNC question. Try something like " + eg + " Rosters, schedules and results, records, stat leaders and coaches are covered; "
                                 "name the program and season.", "interpreted_as": interp}
            out = fn(question, sport, label, season, opp, player, stat, games_all)
        except LookupError as e:
            return {"error": str(e), "interpreted_as": interp,
                    "available": {"roster": self.data.seasons("roster", sport), "schedule": self.data.seasons("schedule", sport),
                                  "stats": self.data.seasons("stats", sport)}}
        out["interpreted_as"] = interp
        return out


    # ---------------- helpers for the added intents ----------------
    @staticmethod
    def _sport_from_stat(q: str) -> Optional[str]:
        """A statistic that only exists in one sport names the sport: 'rushing yards' or 'sacks' mean football; 'goals' or 'ground balls' mean lacrosse (which one is still asked)."""
        ql = q.lower()
        if re.search(r"rushing|passing|\bsacks?\b|tackles?|receptions?|interceptions?|quarterback|receiving|touchdown|field goals?|punt|\bsnaps?\b", ql) and not re.search(r"\bgoals?\b|assists?|ground balls?|saves?|face-?offs?|caused turnovers?|shots?\b|lacrosse|\blax\b", ql):
            return "football"
        return None

    def _sport_from_staff(self, q: str) -> Optional[str]:
        """No sport named, but a coach is: 'Is Belichick still the coach?' -> football."""
        ql = " " + _norm(q) + " "
        found = set()
        for sp in SPORTS:
            for c in self.data.load("coaches", sp) or []:
                last = _norm(c["name"]).split()[-1:] or [""]
                if len(last[0]) > 3 and f" {last[0]} " in ql:
                    found.add(sp)
        return found.pop() if len(found) == 1 else None

    def _team_stat_of(self, ql: str, sport: Optional[str]):
        table = FB_TEAM if sport == "football" else LAX_TEAM if sport else FB_TEAM
        for pat, key, pretty, kind in table:
            if re.search(pat, ql):
                return key, pretty, kind, pat
        return None

    def _situations(self, ql: str) -> List[str]:
        out = []
        for m in re.finditer(r"\b(1st|2nd|3rd|4th|first|second|third|fourth)[- ](?:and|&) ?(short|medium|long|\d+)\b", ql):
            t = f"{m.group(1)} and {m.group(2)}"
            if t not in out:
                out.append(t)
        if len(out) < 2:
            bare = []
            for m in re.finditer(r"\b(1st|2nd|3rd|4th|first|second|third|fourth) down\b", ql):
                t = f"{m.group(1)} down"
                if t not in bare:
                    bare.append(t)
            if len(bare) >= 2 and re.search(r"compar|versus|\bvs\.?|\bto\b|better|worse|differen|\band\b", ql):
                return bare
        return out

    def _do_definition(self, q, sport, label, season, opp, player, stat, games):
        txt = ("Success rate is the share of plays that were 'successful': a gain of at least 50% of the yards to go on 1st down, 70% on 2nd down, and 100% "
               "(a conversion) on 3rd and 4th down. Explosive plays are runs of 10+ yards and passes of 20+ yards. Every rate comes with a 90% interval and a "
               "confidence label based on how many plays it rests on (under 20 plays is an anecdote, under 50 is fairly small, 150+ is good). Plays without a "
               "scored result (penalties, special teams) are left out of the rates.")
        return {"answer": txt, "data": {"definition": "success"}, "verbatim": True}

    def _do_team_stat(self, q, sport, label, season, opp, player, stat, games):
        hit = self._team_stat_of(q.lower(), sport)
        if not hit:
            raise LookupError("Which team statistic? For example first downs, third-down conversion percentage or points per game.")
        key, pretty, kind, pat = hit
        have = self.data.seasons("stats", sport)
        season = season or (have[-1] if have else None)
        st = self.data.load("stats", sport, season) if season else None
        if not st:
            raise LookupError(f"No season stats for {label} {season}.")
        ts = st.get("team_stats")
        if not ts:  # added programs have play-by-play but no official season team-stat table: send down questions to the play-level answer
            if re.search(r"\b(1st|2nd|3rd|4th|first|second|third|fourth)[- ]down|conversion", q.lower()):
                return self._do_situational(q, sport, label, season, opp, player, stat, games)
            raise LookupError(f"There is no official season team-stat table for {label} in this program's data. Down-and-distance success rates from the play-by-play are available.")
        if kind == "lax":
            raise LookupError("Name the team statistic, e.g. 'team goals per game' or 'faceoff percentage'.")
        ours, theirs = ts.get("our" + key + ("Conversions" if kind == "conv" else "")), ts.get("opponent" + key + ("Conversions" if kind == "conv" else ""))
        if ours in (None, ""):
            raise LookupError(f"No {pretty} in the {season} {label} team stats.")
        if ours in (".000", "0", "0.0", "0.000") and theirs in (None, "", ".000", "0", "0.0", "0.000"):
            raise LookupError(f"{pretty} is not recorded for {label} {season} (it is zero for both teams, which means the stat isn't tracked for that sport).")
        if kind == "conv":
            pc = ts.get(f"our{key}Percentage")
            conv = ts.get(f"our{key}Conversions")
            ans = f"UNC {label} {season} {pretty}: {conv} ({pc}) by the team over the season"
            if ts.get(f"opponent{key}Percentage"):
                ans += f"; opponents {ts.get(f'opponent{key}Conversions')} ({ts.get(f'opponent{key}Percentage')})"
            ans += ". This is the official season total; the play-by-play 'success rate' on that down is a different measure."
        else:
            ans = f"UNC {label} {season} {pretty}: {ours}" + (f" (opponents: {theirs})" if theirs not in (None, "") else "") + "."
        return {"answer": ans, "data": {"season": season, "stat": pretty, "ours": ours, "opponents": theirs}, "verbatim": True}

    def _do_roster_extreme(self, q, sport, label, season, opp, player, stat, games):
        ql = q.lower()
        season = season or (self.data.seasons("roster", sport) or [None])[-1]
        roster = self.data.load("roster", sport, season) if season else None
        if not roster:
            raise LookupError(f"No {label} roster for {season}.")
        pos = next((w for w in _POS_WORDS if re.search(r"\b" + w + r"s?\b", ql)), None)
        pool = [p for p in roster if not pos or pos.split()[0].rstrip("e")[:5] in (p.get("positionLong") or "").lower() or pos in (p.get("positionLong") or "").lower()]
        if re.search(r"heaviest|lightest|biggest|smallest|largest", ql) and not re.search(r"tallest|shortest", ql):
            key, unit, rev = (lambda p: p.get("weight")), "lbs", bool(re.search(r"heaviest|biggest|largest", ql))
            word = "heaviest" if rev else "lightest"
        else:
            key, unit, rev = (lambda p: (p["heightFeet"] * 12 + (p.get("heightInches") or 0)) if p.get("heightFeet") else None), "in", bool(re.search(r"tallest|biggest|largest", ql))
            word = "tallest" if rev else "shortest"
        known = [p for p in pool if key(p)]
        if not known:
            raise LookupError(f"The {season} {label} roster has no {'weight' if unit == 'lbs' else 'height'} data" + (f" for {pos}s." if pos else "."))
        known.sort(key=key, reverse=rev)
        def fmt(p):
            v = key(p)
            return f"{p['firstName']} {p['lastName']} ({p.get('positionLong')}, " + (f"{v} lbs" if unit == "lbs" else f"{v // 12}'{v % 12}\"") + ")"
        miss = len(pool) - len(known)
        ans = (f"{season} UNC {label} {word}{' ' + pos if pos else ' player'}: {fmt(known[0])}. Next: " + "; ".join(fmt(p) for p in known[1:3]) + "."
               + (f" ({miss} of {len(pool)} players have no {'weight' if unit == 'lbs' else 'height'} listed.)" if miss else ""))
        return {"answer": ans, "data": {"season": season, "top": [fmt(p) for p in known[:3]], "missing": miss}, "verbatim": True}

    def _do_overview(self, q, sport, label, season, opp, player, stat, games):
        """A vague 'how good is X' question: the numbers behind it for the last three seasons, and what 'good' would need."""
        rows = []
        for s_ in reversed(self.data.seasons("schedule", sport)):
            allg = self.data.load("schedule", sport, s_) or []
            gs = [g for g in allg if g.get("result") in ("W", "L", "T") and _num(g.get("team_score")) is not None and _num(g.get("opponent_score")) is not None]
            if gs:
                w = sum(g["result"] == "W" for g in gs)
                marg = sum(_num(g["team_score"]) - _num(g["opponent_score"]) for g in gs) / len(gs)
                rows.append((s_, w, len(gs) - w, marg, len(gs) < len(allg)))
            if len(rows) == 3:
                break
        if not rows:
            raise LookupError(f"No completed {label} games on file.")
        coaches = self.data.load("coaches", sport) or []
        head = next((c["name"] for c in coaches if "head coach" in c["title"].lower() and "assistant" not in c["title"].lower() and "associate" not in c["title"].lower()), None)
        txt = "; ".join(f"{s_}: {w}-{l} (average margin {m:+.1f}{', season in progress' if prog else ''})" for s_, w, l, m, prog in rows)
        ans = (f"I can't call a team 'good' from one number, but here is what the data shows. UNC {label}, last {len(rows)} seasons: {txt}."
               + (f" Head coach: {head}." if head else "") + " Ask for a specific measure (stat leaders, success rate on a down, record against an opponent) to go deeper.")
        return {"answer": ans, "data": [{"season": a, "wins": b, "losses": c, "avg_margin": d, "in_progress": e} for a, b, c, d, e in rows]}

    def _do_game_extreme(self, q, sport, label, season, opp, player, stat, games):
        ql = q.lower()
        seasons = [season] if season else self.data.seasons("schedule", sport)
        gs = []
        for s_ in seasons:
            for g in self.data.load("schedule", sport, s_) or []:
                gs.append(dict(g, _season=s_))
        span = str(season) if season else f"{seasons[0]}-{seasons[-1]}"
        m = re.search(r"how many (home|away|road|neutral|conference)", ql) or re.search(r"\b(home|away|road) (games|record|schedule)", ql)
        if m:
            kind = m.group(1)
            def site(g):
                if g.get("at_vs") == "at": return "away"
                return "home" if "chapel hill" in (g.get("location") or "").lower() else "neutral"
            if kind == "conference":
                sel = [g for g in gs if g.get("conference")]
            else:
                want = "away" if kind == "road" else kind
                sel = [g for g in gs if site(g) == want]
            done = [g for g in sel if g.get("result") in ("W", "L", "T")]
            rec = f" Record in those: {sum(g['result'] == 'W' for g in done)}-{sum(g['result'] == 'L' for g in done)}." if done and re.search(r"record", ql) else ""
            return {"answer": f"UNC {label} {span}: {len(sel)} {kind} games on the schedule ({len(done)} played).{rec}", "data": {"count": len(sel), "played": len(done)}, "verbatim": True}
        done = [g for g in gs if g.get("result") in ("W", "L", "T") and _num(g.get("team_score")) is not None and _num(g.get("opponent_score")) is not None]
        if not done:
            raise LookupError(f"No completed {label} games" + (f" in {season}." if season else "."))
        mar = lambda g: _num(g["team_score"]) - _num(g["opponent_score"])
        if re.search(r"worst loss|biggest loss|largest loss|worst defeat|biggest defeat", ql):
            pick, word = min([g for g in done if mar(g) < 0] or done, key=mar), "worst loss"
        elif re.search(r"closest|narrowest|smallest (score )?margin|smallest (point )?(gap|differential)|nail-?biter|decided by the fewest", ql):
            pick, word = min(done, key=lambda g: abs(mar(g))), "closest game"
        elif re.search(r"highest[- ]scoring|most points|highest score|most goals", ql):
            pick, word = max(done, key=lambda g: _num(g["team_score"]) + _num(g["opponent_score"])), "highest-scoring game"
        elif re.search(r"fewest|lowest[- ]scoring|lowest score", ql):
            pick, word = min(done, key=lambda g: _num(g["team_score"]) + _num(g["opponent_score"])), "lowest-scoring game"
        else:
            pick, word = max([g for g in done if mar(g) > 0] or done, key=mar), "biggest win"
        return {"answer": (f"UNC {label} {word}, {span}: {pick['result']} {pick['team_score']}-{pick['opponent_score']} "
                           f"{pick['at_vs']} {pick['opponent']} on {pick['date']} (margin {mar(pick):+.0f})."),
                "data": pick, "verbatim": True}

    def _do_compare_situations(self, q, sport, label, season, opp, player, stat, games):
        ql = q.lower()
        sits = self._situations(ql)
        ranked = False
        if len(sits) < 2:
            sits, ranked = ["1st down", "2nd down", "3rd down", "4th down"], True
        side = " defense" if re.search(r"defen[cs]e|allow", ql) and not re.search(r"offen[cs]e", ql) else " offense"
        rows, lines = [], []
        for t in sits:
            sub = f"{t}{side}" + (f" {season}" if season else "") + " football success rate"
            try:
                r = self._do_situational(sub, sport, label, season, None, None, None, games)
                d = r["data"]
                rows.append((t, d["success_rate"], d["n"], r["answer"]))
            except LookupError as e:
                lines.append(f"{t}: {e}")
        if not rows:
            raise LookupError("; ".join(lines))
        span = str(season) if season else "all seasons in the play-by-play"
        if ranked:
            rows.sort(key=lambda x: -x[1])
        out = "; ".join(f"{t}: {sr * 100:.0f}% on {n} plays" for t, sr, n, _ in rows)
        big = [r for r in rows if r[2] >= 50]
        best = (f" Highest with at least 50 plays: {big[0][0]}." if big else " None of these has 50 plays.") if (ranked or len(rows) > 1) else ""
        ans = f"UNC football{side}, {span} (public play-by-play, success rate): {out}.{best} " + ("; ".join(lines) + " " if lines else "") + \
              "Small samples (under 50 plays) are noisy; ask for one situation to see its interval."
        return {"answer": ans, "data": [{"situation": t, "success_rate": sr, "n": n} for t, sr, n, _ in rows], "verbatim": True}

    # each handler returns {"answer": sentence, "data": compact}
    def _do_coaches(self, q, sport, label, season, opp, player, stat, games):
        coaches = self.data.load("coaches", sport)
        if not coaches:
            raise LookupError(f"No coaching staff data for {label}.")
        if re.search(r"head coach", q.lower()):
            heads = [c for c in coaches if "head coach" in c["title"].lower() and "assistant" not in c["title"].lower()
                     and "associate" not in c["title"].lower()]
            if heads:
                return {"answer": f"UNC {label} head coach: {heads[0]['name']} ({heads[0]['title']}).", "data": heads}
        ql_ = q.lower()
        role = re.search(r"(offensive|defensive) coordinator|special teams|quarterbacks? coach|recruiting|strength", ql_)
        if not role and "coordinator" in ql_:
            role = re.search(r"coordinator", ql_)
            kind_ = "offensive coordinator" if re.search(r"offen[cs]e|calls? the (plays|offense)", ql_) else "defensive coordinator" if re.search(r"defen[cs]e", ql_) else None
            if kind_:
                role = re.search(kind_, kind_)
        if role:
            words = [w for w in re.split(r"\W+", role.group(0)) if len(w) > 3]
            hit = [c for c in coaches if all(w in c["title"].lower() for w in words[:2])]
            if hit:
                return {"answer": "UNC " + label + " " + "; ".join(f"{c['title']}: {c['name']}" for c in hit) + ".", "data": hit}
            names = "; ".join(f"{c['name']} ({c['title']})" for c in coaches[:20])
            return {"answer": f"The {label} staff data has no '{role.group(0)}' listed. Staff on file: {names}.", "data": coaches[:20]}
        listing = "; ".join(f"{c['name']} ({c['title']})" for c in coaches[:20])
        return {"answer": f"UNC {label} coaching staff: {listing}.", "data": coaches[:20]}

    def _do_roster_count(self, q, sport, label, season, opp, player, stat, games):
        season = season or (self.data.seasons("roster", sport) or [None])[-1]
        roster = self.data.load("roster", sport, season) if season else None
        if not roster:
            raise LookupError(f"No {label} roster for {season}.")
        pos = next((w for w in _POS_WORDS if re.search(r"\b" + w + r"s?\b", q.lower())), None)
        if pos:
            hit = [p for p in roster if pos in (p.get("positionLong") or "").lower() or pos.split()[0].rstrip("e")[:5] in (p.get("positionLong") or "").lower()]
            if hit:
                return {"answer": f"The {season} UNC {label} roster lists {len(hit)} {pos}{'s' if not pos.endswith('s') else ''} (of {len(roster)} players).", "data": {"season": season, "count": len(hit), "position": pos}, "verbatim": True}
        return {"answer": f"The {season} UNC {label} roster has {len(roster)} players.", "data": {"season": season, "count": len(roster)}}

    def _do_player_info(self, q, sport, label, season, opp, player, stat, games):
        p = player
        ql = q.lower()
        ht = f"{p['heightFeet']}'{p['heightInches']}\"" if p.get("heightFeet") else "height n/a"
        facts = {"position": p.get("positionLong"), "class": p.get("academicYearLong"), "height": ht,
                 "weight": f"{p.get('weight')} lbs" if p.get("weight") else None, "hometown": p.get("hometown"),
                 "jersey": p.get("jerseyNumber"), "high_school": p.get("highSchool"), "previous_school": p.get("previousSchool")}
        want = []
        for key, pat in (("position", r"position|play\b|plays"), ("class", r"class|year|freshman|sophomore|junior|senior|grade"),
                         ("hometown", r"hometown|from|where"), ("height", r"tall|height"), ("weight", r"weigh|weight"),
                         ("jersey", r"number|jersey"), ("high_school", r"high school")):
            if re.search(pat, ql):
                want.append(key)
        want = want or ["position", "class", "height", "weight", "hometown"]
        s = p["_season"]
        name = f"{p['firstName']} {p['lastName']}"
        text = "; ".join(f"{k.replace('_', ' ')}: {facts[k]}" for k in want if facts.get(k))
        return {"answer": f"{name} (UNC {label}, {s} roster, #{p.get('jerseyNumber')}): {text}.", "data": facts}

    def _stat_rows(self, sport, season, cat):
        st = self.data.load("stats", sport, season)
        if not st:
            raise LookupError(f"No season stats for {LABEL[sport]} {season}.")
        ind = st["individual"]
        key = next((c for c in ind if c.lower() == cat.lower()), None)
        if key is None:
            raise LookupError(f"No {cat} stat table for {LABEL[sport]} {season}.")
        return [r for r in ind[key] if (r.get("playerName") or "").strip().lower() not in SKIP_ROWS]

    def _do_leaders(self, q, sport, label, season, opp, player, stat, games):
        if not stat:
            raise LookupError("Which statistic? For example rushing yards, tackles, goals or assists.")
        cat, metric, pretty = stat
        have = self.data.seasons("stats", sport)
        season = season or (have[-1] if have else None)
        if not season:
            raise LookupError(f"No stat tables for {label}.")
        rows = self._stat_rows(sport, season, cat)
        vals = [(r["playerName"], _num(_dig(r, metric))) for r in rows]
        vals = [(n, v) for n, v in vals if v is not None]
        if not vals:
            raise LookupError(f"No {pretty} values for {label} {season}.")
        ql = q.lower()
        n = 1
        m = re.search(r"top (\d+)|(\d+) (best|top|leading)", ql)
        if m:
            n = int(m.group(1) or m.group(2))
        elif re.search(r"\btop (three|3)\b", ql):
            n = 3
        low = bool(re.search(r"lowest|fewest|least|worst", ql))
        if re.search(r"\baverage\b|\bmean\b", ql) and not re.search(r"per game", ql) and not re.search(r"who|led|most|top", ql):
            avg = sum(v for _, v in vals) / len(vals)
            return {"answer": f"UNC {label} {season}: average {pretty} per player (n={len(vals)}) is {avg:.2f}.", "data": {"mean": round(avg, 3), "n": len(vals)}}
        if re.search(r"\btotal\b|combined|altogether", ql) and not re.search(r"who|led|most", ql):
            tot = sum(v for _, v in vals)
            return {"answer": f"UNC {label} {season}: total {pretty} across players is {tot:g}.", "data": {"sum": tot, "n": len(vals)}}
        ranked = sorted(vals, key=lambda x: x[1], reverse=not low)[:max(1, min(n, 10))]
        if n == 1:  # list everyone tied for the lead
            ranked = [x for x in sorted(vals, key=lambda x: x[1], reverse=not low) if x[1] == ranked[0][1]][:5]
        txt = "; ".join(f"{_disp(nm)} {v:g}" for nm, v in ranked)
        return {"answer": f"UNC {label} {season}, {'lowest' if low else 'most'} {pretty}: {txt}. (Based on {len(vals)} players with data; single-season descriptive stats.)",
                "data": [{"player": _disp(nm), "value": v} for nm, v in ranked]}

    def _do_player_stat(self, q, sport, label, season, opp, player, stat, games):
        cat, metric, pretty = stat
        s = season or player["_season"]
        have = self.data.seasons("stats", sport)
        if s not in have and have:
            s = have[-1]
        last = _norm(player["lastName"])
        first = _norm(player["firstName"])
        rows = self._stat_rows(sport, s, cat)
        hit = None
        for r in rows:
            nm = _norm(r["playerName"].replace(",", " "))
            toks = nm.split()
            if toks and all(t in toks for t in last.split()) and (first in toks or toks[-1] == first or first[:1] == toks[-1][:1]):  # last names can have two words ("Abou Jaoude")
                hit = r
                break
        if hit is None:
            raise LookupError(f"No {pretty} line for {player['firstName']} {player['lastName']} in {s}.")
        v = _num(_dig(hit, metric))
        return {"answer": f"{player['firstName']} {player['lastName']} ({label}, {s}): {pretty} = {v:g}.", "data": {"stat": pretty, "value": v}}

    def _do_record(self, q, sport, label, season, opp, player, stat, games):
        seasons = [season] if season else self.data.seasons("schedule", sport)
        outs, lines = [], []
        for s in seasons:
            gs = [g for g in (self.data.load("schedule", sport, s) or []) if g.get("result") and g.get("team_score")]
            if not gs:
                continue
            pf = [_num(g["team_score"]) for g in gs]
            pa = [_num(g["opponent_score"]) for g in gs]
            if None in pf or None in pa:
                continue
            w = sum(g["result"] == "W" for g in gs)
            marg = (sum(pf) - sum(pa)) / len(gs)
            outs.append({"season": s, "wins": w, "losses": len(gs) - w, "games": len(gs), "avg_for": round(sum(pf) / len(pf), 2),
                         "avg_against": round(sum(pa) / len(pa), 2), "avg_margin": round(marg, 2)})
            lines.append(f"{s}: {w}-{len(gs) - w} ({len(gs)} games), average scoring margin {marg:+.2f}")
        if not outs:
            have_ = self.data.seasons("schedule", sport)
            raise LookupError(f"I don't have any completed {label} games" + (f" for {season}" if season else "") + (f". My {label} data covers {have_[0]}-{have_[-1]}." if have_ else "."))
        return {"answer": f"UNC {label} record: " + "; ".join(lines) + ". (Completed games only.)", "data": outs}

    def _do_game_result(self, q, sport, label, season, opp, player, stat, games):
        hits = [g for g in games if _norm(g.get("opponent") or "") == _norm(opp)]
        if not hits:
            raise LookupError(f"No game vs {opp} found.")
        lines = []
        for g in hits[:6]:
            res = f"{g['result']} {g['team_score']}-{g['opponent_score']}" if g.get("result") else "no result yet"
            lines.append(f"{g['date']} {g['at_vs']} {g['opponent']} at {g['location']}: {res}")
        return {"answer": f"UNC {label}: " + " | ".join(lines) + ".", "data": hits[:6]}

    # ---- team-level analytics (predict.py): opponent history, repeat-opponent table, win-probability estimates
    def _do_history(self, q, sport, label, season, opp, player, stat, games):
        h = self.pred.history(sport, opp)
        rec = f"{h['wins']}-{h['losses']}" + (f"-{h['ties']}" if h["ties"] else "")
        meet = "; ".join(f"{m['date']} {m['site']} {m['result']} {m['score']}" for m in h["meetings"][-8:])
        return {"answer": (f"UNC {label} vs {h['opponent']}, {h['span']}: {rec} in {h['games']} games, average margin {h['avg_margin']:+.1f}. "
                           f"Meetings: {meet}."), "data": h, "verbatim": True}

    def _do_opponent_table(self, q, sport, label, season, opp, player, stat, games):
        rows = self.pred.opponent_table(sport, min_games=2)
        if not rows:
            raise LookupError(f"No opponent has played UNC {label} twice or more in the data ({self.pred._span(sport)}).")
        best = sorted(rows, key=lambda r: -r["avg_margin"])[:3]
        worst = sorted(rows, key=lambda r: r["avg_margin"])[:3]
        fmt = lambda r: f"{r['opponent']} {r['wins']}-{r['losses']} (avg margin {r['avg_margin']:+.1f})"
        return {"answer": (f"UNC {label} against repeat opponents, {self.pred._span(sport)}. Best: " + "; ".join(fmt(r) for r in best)
                           + ". Toughest: " + "; ".join(fmt(r) for r in worst) + ". (Opponents with 2+ games; small samples.)"), "data": rows[:12], "verbatim": True}

    def _do_predict(self, q, sport, label, season, opp, player, stat, games):
        ql = q.lower()
        if opp:
            preds = [self.pred.predict(sport, opponent=opp)]
        else:
            preds = self.pred.upcoming(sport)[:3]
            if not preds:
                raise LookupError(f"No upcoming UNC {label} games are on the schedule. Name an opponent to estimate a hypothetical matchup.")
        lines = []
        for p in preds:
            site = {1: "home", -1: "away", 0: "neutral site"}[p["home"]]
            when = f" on {p['date']}" if p.get("date") else ""
            d = p["drivers"]
            top = max(("form", "home", "head_to_head", "conference"), key=lambda k: abs(d[k]))
            lines.append(f"vs {p['opponent']}{when} ({site}): {p['win_prob'] * 100:.0f}% chance of a UNC win, expected margin {p['expected_margin']:+.1f}"
                         f" (biggest factor: {top.replace('_', ' ')}; {p['n_meetings']} earlier meetings)")
        b = preds[0]["backtest"]
        tail = ""
        if b.get("n"):
            tail = (f" Estimate from {preds[0]['n_history']} UNC {label} games ({preds[0]['seasons']}). In a walk-forward test on {b['n']} past games it picked the winner "
                    f"{b['accuracy'] * 100:.0f}% of the time vs {b['baseline_accuracy'] * 100:.0f}% for just using UNC's win rate; treat it as a rough estimate, not a guarantee.")
        return {"answer": f"UNC {label} " + " | ".join(lines) + "." + tail, "data": [{k: v for k, v in p.items() if k != "backtest"} for p in preds], "verbatim": True}

    # ---- play-level analytics (plays.py): situational success rates and shot outcomes
    _DOWNS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}

    def _plays_con(self):
        if not self.plays_db.exists():
            raise LookupError("Play-level data has not been built yet (python -m apollo.plays_cli build-public).")
        return _plays.connect(self.plays_db)

    def _do_situational(self, q, sport, label, season, opp, player, stat, games):
        if sport != "football":
            raise LookupError(f"Situational success rates (down, distance, blitz, formation) are only available for football, not {label}.")
        ql = q.lower()
        con = self._plays_con()
        exact = None
        f: Dict[str, Any] = {"ours_offense": 0 if (re.search(r"defen[cs]e|allow(ed|s)?|opponents?'? (offense|success)", ql) and not re.search(r"offen[cs]e", ql)) else 1}
        parts = []
        m = re.search(r"\b(1st|2nd|3rd|4th|first|second|third|fourth)\b[- ]?(?:and|&|down)?", ql)
        if m and re.search(r"(1st|2nd|3rd|4th|first|second|third|fourth)[- ](and|&|down)", ql):
            f["down"] = self._DOWNS[m.group(1)]
            parts.append(f"{m.group(1)} down")
        dm = re.search(r"(?:and|&) (short|medium|long|\d+)", ql)
        orm = re.search(r"(?:and|&) (\d+)(?: yards?)?(?: or (more|longer|greater)|\+)", ql) or re.search(r"(?:and|&) (?:at least|more than|over) (\d+)", ql)
        orl = re.search(r"(?:and|&) (\d+)(?: yards?)? or (less|fewer|shorter)", ql)
        if orm:
            f["dist_min"], f["dist_max"] = int(orm.group(1)), 99
            parts.append(f"{f['dist_min']}+ yards to go")
        elif orl:
            f["dist_min"], f["dist_max"] = 1, int(orl.group(1))
            parts.append(f"1-{f['dist_max']} yards to go")
        elif dm:
            w = dm.group(1)
            if w == "short": f["dist_min"], f["dist_max"] = 1, 3
            elif w == "medium": f["dist_min"], f["dist_max"] = 4, 7
            elif w == "long": f["dist_min"], f["dist_max"] = 8, 99
            else: f["dist_min"], f["dist_max"] = int(w), int(w); exact = int(w)
            parts.append(f"{f['dist_min']}-{f['dist_max']} yards to go" if w != "long" else "8+ yards to go")
        if re.search(r"(no|without|not) (a |the )?blitz|not blitz", ql):
            f["blitz"] = 0; parts.append("no blitz")
        elif re.search(r"blitz|pressure", ql):
            f["blitz"] = 1; parts.append("against a blitz")
        fm = re.search(r"\b(3-4|4-3|3-3-5|4-2-5|nickel|dime|46)\b", ql)
        if fm:
            f["def_front"] = _plays.norm_front(fm.group(1)); parts.append(f"vs a {fm.group(1)} front")
        if season:
            f["year"] = season
        charted = ("blitz" in f) or ("def_front" in f)
        terms = [m.group(1).lower().replace(" ", "") if "x" in m.group(1).lower() and re.fullmatch(r"\d ?x ?\d", m.group(1).lower()) else m.group(1).lower() for m in FORM_TERMS.finditer(ql)]
        family: List[str] = []
        if not charted:  # a formation / coverage / personnel label that appears in charted data (uploaded, or the team's SYNTHETIC set)
            cds = self._charted_datasets(con)
            for col in ("off_formation", "personnel", "coverage"):
                labs = [lab for (lab,) in (con.execute(f"SELECT DISTINCT {col} FROM plays WHERE dataset IN ({','.join('?' * len(cds))}) AND {col} IS NOT NULL", cds) if cds else []) if lab]
                for lab in labs:  # an exact label in the question ("2x2 spread", "Cover 3") wins
                    pat = r"(?<![a-z0-9])" + re.escape(lab.lower()) + r"(?![a-z0-9])"
                    if col == "personnel":  # labels like "10" or "11" must be said as personnel, not match a distance
                        pat = r"(?<![a-z0-9])" + re.escape(lab.lower()) + r" personnel|personnel " + re.escape(lab.lower()) + r"(?![a-z0-9])"
                    if re.search(pat, ql):
                        f[col] = lab; parts.append(f"{col.replace('_', ' ')} {lab}"); charted = True
                if col == "off_formation" and "off_formation" not in f and terms:  # a family: every label containing the word ("2x2" -> 2X2 Doubles, Ace 2X2, ...)
                    fam = [lab for lab in labs if all(tm in lab.lower().replace(" ", "") for tm in terms)] or [lab for lab in labs if any(tm in lab.lower().replace(" ", "") for tm in terms)]
                    if fam:
                        family = fam; f["off_formation_in"] = fam; charted = True
                        parts.append("formation " + "/".join(terms) + f" ({len(fam)} label{'s' if len(fam) > 1 else ''}: {', '.join(fam[:4])}{'...' if len(fam) > 4 else ''})")
        if charted:
            f["datasets"] = self._charted_datasets(con)
            ph = ",".join("?" * len(f["datasets"])) if f["datasets"] else "''"
            have = con.execute(f"SELECT COUNT(*) FROM plays WHERE dataset IN ({ph}) AND (blitz IS NOT NULL OR def_front IS NOT NULL OR off_formation IS NOT NULL OR coverage IS NOT NULL)", f["datasets"]).fetchone()[0] if f["datasets"] else 0
            if not have:
                raise LookupError("Blitz, defensive front and formation are not in the public play-by-play. Upload charted plays (docs/charting_guide.md) to answer this.")
        else:
            f["dataset"] = self.real_dataset
        cds = self._charted_datasets(con)
        if terms and cds and not family and "off_formation" not in f:
            have = [r_[0] for r_ in con.execute(f"SELECT off_formation FROM plays WHERE dataset IN ({','.join('?' * len(cds))}) AND off_formation IS NOT NULL GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 8", cds)] if cds else []
            raise LookupError(f"'{' / '.join(terms)}' isn't a formation in the charted data I have." + (f" Formations in it: {', '.join(have)}." if have else ""))
        if (re.search(r"\bformations?\b|personnel|\bcoverages?\b|\bcover[- ]?(0|1|2|3|4|6|zero|one|two|three|four|six)\b|man[- ]to[- ]man|\bman coverage|\bzone (coverage|defen[cs]e)|quarters coverage", ql) or terms) and not charted:
            raise LookupError("Formation, personnel and coverage are not in the public play-by-play, so I can't tell you how often a formation is used or how well it works. "
                              "I can give down-and-distance success rates (for example '3rd and long in 2024'), or you can upload charted plays (docs/charting_guide.md).")
        rows = _plays.situation_stats(con, f)
        if exact and (not rows or rows[0]["n"] < 30):  # too few plays at that exact distance: widen by one yard each way and say so
            f["dist_min"], f["dist_max"] = max(1, exact - 1), exact + 1
            wide = _plays.situation_stats(con, f)
            if wide and wide[0]["n"] > (rows[0]["n"] if rows else 0):
                rows = wide
                parts = [x for x in parts if "yards to go" not in x] + [f"{f['dist_min']}-{f['dist_max']} yards to go (widened from exactly {exact} because that had under 30 plays)"]
            else:
                f["dist_min"], f["dist_max"] = exact, exact
        who = "offense" if f["ours_offense"] else "defense (opponent offense against UNC)"
        where = ", ".join(parts) or "all plays"
        if not rows:
            yrs = con.execute("SELECT MIN(substr(date,1,4)), MAX(substr(date,1,4)) FROM plays WHERE dataset = ?", (f.get("dataset", self.real_dataset),)).fetchone()
            raise LookupError(f"No matching plays for UNC football {who}, {where}" + (f" in {season}" if season else "") + f". Play-level data covers {yrs[0]}-{yrs[1]}.")
        r = rows[0]
        dsl = f["datasets"] if charted else [self.real_dataset]
        yrs = con.execute(f"SELECT MIN(substr(date,1,4)), MAX(substr(date,1,4)), COUNT(DISTINCT game_id) FROM plays WHERE success IS NOT NULL AND dataset IN ({','.join('?' * len(dsl))})", dsl).fetchone()
        span = str(season) if season else f"{yrs[0]}-{yrs[1]}"
        note = " Small sample: treat as an anecdote, not a pattern." if r["n"] < 20 else (" Fairly small sample." if r["n"] < 50 else "")
        base = _plays.situation_stats(con, {k: v for k, v in f.items() if k in ("ours_offense", "dataset", "datasets", "year")})
        overall = f" Overall for the same side and period: {base[0]['success_rate'] * 100:.0f}% on {base[0]['n']} plays." if base and base[0]["n"] != r["n"] else ""
        synthetic = bool(self.team) and charted
        src = ("SYNTHETIC simulated plays, not real game data" if synthetic else "uploaded charted data") if charted else "public play-by-play"
        if re.search(r"how often|how many times|how much (do|did|have|does)|what (percent|percentage|share|fraction)|how frequent|tendenc|usage|use (of|rate)|lean on|rely on", ql) and (family or "off_formation" in f or "def_front" in f or "coverage" in f):
            base = _plays.situation_stats(con, {k: v for k, v in f.items() if k not in ("off_formation", "off_formation_in", "def_front", "coverage", "personnel", "blitz")})
            tot = base[0]["n"] if base else r["n"]
            lab_rows = _plays.situation_stats(con, f, group_by=["off_formation"]) if (family or "off_formation" in f) else []
            split = ("; ".join(f"{x['off_formation']} {x['n']}" for x in lab_rows[:5]) + ".") if len(lab_rows) > 1 else ""
            use = (f"UNC football {who}, {where}, {span} ({src}): {r['n']} of {tot} scored plays ({r['n'] / tot * 100:.0f}%) used it. " + (f"By label: {split} " if split else "") +
                   f"Success rate on those plays {r['success_rate'] * 100:.0f}% (90% interval {r['ci90'][0] * 100:.0f}-{r['ci90'][1] * 100:.0f}%); confidence: {r['confidence']}. "
                   f"Counts are scored plays only (penalties, kicks and unscored plays are left out).")
            if synthetic:
                use = "SYNTHETIC DATA (simulated for testing, not real games): " + use
            return {"answer": use, "data": {"filters": {k: v for k, v in f.items()}, "n": r["n"], "total": tot, "share": r["n"] / tot}, "verbatim": True}
        if re.search(r"how often|how many times|how much|what (percent|percentage|share)|split|ratio|\bvs\.?\b|versus|\bor\b|rate", ql) and re.search(r"\b(run|ran|running|rush(ed|ing)?|pass|passed|passing|throw|threw)\b", ql) and not re.search(r"success|explosive|yards", ql):
            sp_ = _plays.situation_stats(con, {k: v for k, v in dict(f, dist_min=exact or f.get("dist_min"), dist_max=exact or f.get("dist_max")).items() if v is not None}, group_by=["play_type"])
            if len(sp_) > 1 and not charted:
                tot_ = sum(x["n"] for x in sp_)
                bits = [f"{x['play_type']} {x['n'] / tot_ * 100:.0f}% ({x['n']})" for x in sorted(sp_, key=lambda x: -x["n"])]
                ans_ = f"UNC football {who}, {where}, {span} ({src}): of {tot_} scored plays, " + ", ".join(bits) + ". Sacks are counted as their own type; penalties, kicks and unscored plays are left out."
                return {"answer": ans_, "data": {"filters": {k: v for k, v in f.items()}, "split": {x["play_type"]: x["n"] for x in sp_}}, "verbatim": True}
        if re.search(r"how many (plays|snaps|[a-z0-9 ]{0,20} plays)|number of\b.{0,30}\b(plays|snaps)|play count|\bcount\b.{0,30}\b(plays|snaps)", ql):
            if exact and parts and any("widened" in x for x in parts):  # a count must be exact: rerun at the exact distance and say so
                ex = _plays.situation_stats(con, dict(f, dist_min=exact, dist_max=exact))
                r = ex[0] if ex else {"n": 0}
                parts = [x for x in parts if "widened" not in x] + [f"exactly {exact} yards to go"]
                where = ", ".join(parts)
            cnt = f"UNC football {who}, {where}, {span} ({src}): {r['n']} plays with a scored result. Penalties, kicks and plays without a success rating are not counted."
            return {"answer": cnt, "data": {"filters": {k: v for k, v in f.items()}, "n": r["n"]}, "verbatim": True}
        ans = (f"UNC football {who}, {where}, {span} ({src}, {yrs[2]} games): success rate {r['success_rate'] * 100:.0f}% on {r['n']} plays "
               f"(90% interval {r['ci90'][0] * 100:.0f}-{r['ci90'][1] * 100:.0f}%), average {r['avg_yards']:.1f} yards, explosive plays {(r['explosive_rate'] or 0) * 100:.0f}%. "
               f"Confidence: {r['confidence']}.{note}{overall} (Success = gain at least 50% of yards to go on 1st down, 70% on 2nd, 100% on 3rd/4th.)")
        if synthetic:
            ans = "SYNTHETIC DATA (simulated for testing, not real games): " + ans
        return {"answer": ans, "data": {"filters": {k: v for k, v in f.items()}, **{k: v for k, v in r.items()}}, "verbatim": True}

    def _charted_datasets(self, con) -> List[str]:
        """Datasets that carry formation / front / blitz labels for this program."""
        if self.team:
            return [self.team["synthetic_dataset"]]
        from . import teams as _teams
        own = {"unc_public"} | {t["real_dataset"] for t in _teams.added_teams().values()} | {t["synthetic_dataset"] for t in _teams.added_teams().values()}
        return [r[0] for r in con.execute("SELECT DISTINCT dataset FROM plays") if r[0] not in own]

    def _do_shots(self, q, sport, label, season, opp, player, stat, games):
        if sport not in ("mens-lacrosse", "womens-lacrosse"):
            raise LookupError("Shot-to-goal data is available for men's and women's lacrosse.")
        ql = q.lower()
        con = self._plays_con()
        if re.search(r"man-?up|extra[- ]man|man-?down|even[- ]strength|even strength", ql):
            n = con.execute("SELECT COUNT(*) FROM shots WHERE sport = ? AND situation IS NOT NULL", (sport,)).fetchone()[0]
            if not n:
                raise LookupError("Man-up and even-strength splits are not in the public play-by-play. Upload charted shots (docs/charting_guide.md) to answer this.")
        f: Dict[str, Any] = {"sport": sport, "dataset": "unc_public"}
        defense = bool(re.search(r"goalies?|goalkeepers?|defen[cs]e|allow(ed|s)?|against (our|unc|carolina)|opponents?'? shoot", ql)) and not re.search(r"opposing goalie|opponent'?s? goalie", ql)
        if defense:
            f["opponent"] = "UNC"
        else:
            f["team"] = "UNC"
        if season:
            f["year"] = season
        who = ""
        pl = player
        if pl:
            f["shooter_like"] = pl["lastName"]
            who = f"{pl['firstName']} {pl['lastName']}, "
        group = ["shooter"] if re.search(r"\bwho\b|best|top|leader|highest|most accurate", ql) and not pl else []
        if group:
            f["min_shots"] = 15
        rows = _plays.shot_stats(con, f, group)
        if not rows:
            yrs = con.execute("SELECT MIN(substr(date,1,4)), MAX(substr(date,1,4)) FROM shots WHERE dataset = 'unc_public' AND sport = ?", (sport,)).fetchone()
            raise LookupError(f"No shot data for UNC {label}" + (f" in {season}" if season else "") + f" matching that question. Parsed play-by-play covers {yrs[0]}-{yrs[1]} so far.")
        span = str(season) if season else "2022 onward (games with complete play-by-play)"
        if group:
            top = sorted(rows, key=lambda r: -r["shooting_pct"])[:5]
            lines = "; ".join(f"{r['shooter']} {r['shooting_pct'] * 100:.0f}% ({r['goals']} goals on {r['shots']} shots)" for r in top)
            return {"answer": f"UNC {label} best shooting percentage, {span}, minimum 15 shots: {lines}. Shooting % = goals / shots.", "data": top, "verbatim": True}
        r = rows[0]
        side = "shots against the UNC goalie" if defense else "shots"
        sp = f"{r['save_pct'] * 100:.0f}%" if r["save_pct"] is not None else "n/a"
        extra = f", opposing goalie save percentage {sp} on shots on goal" if not defense else f", UNC goalie save percentage {sp} on shots on goal"
        ans = (f"UNC {label} {who}{side}, {span}: {r['shots']} shots, {r['goals']} goals (shooting {r['shooting_pct'] * 100:.0f}%, 90% interval "
               f"{r['ci90'][0] * 100:.0f}-{r['ci90'][1] * 100:.0f}%), on goal {r['on_goal_pct'] * 100:.0f}%{extra}. "
               f"Confidence: {r['confidence']}. Shooting % = goals / shots; on goal = (goals + saves) / shots.")
        return {"answer": ans, "data": r, "verbatim": True}

    def _do_schedule(self, q, sport, label, season, opp, player, stat, games):
        if not games:
            raise LookupError(f"No schedule for {label}.")
        ql = q.lower()
        if re.search(r"next game|upcoming|remaining", ql):
            nxt = [g for g in games if not g.get("result")]
            games = nxt[:5] or games[-3:]
        lines = [f"{g['date']} {g['at_vs']} {g['opponent']}" + (f" ({g['result']} {g['team_score']}-{g['opponent_score']})" if g.get("result") else "") for g in games[:15]]
        return {"answer": f"UNC {label} schedule: " + "; ".join(lines) + ".", "data": games[:15]}

    def _do_boxscore(self, q, sport, label, season, opp, player, stat, games):
        if not opp:
            raise LookupError("Name the opponent for a box score.")
        g = next((g for g in games if g.get("opponent") == opp and g.get("result")), None)
        if not g:
            raise LookupError(f"No completed game vs {opp}.")
        f = self.data.dir / "boxscores" / f"{sport}_{g['_season']}_{g['id']}.json"
        head = f"UNC {label} vs {opp} ({g['date']}): {g['result']} {g['team_score']}-{g['opponent_score']}."
        if not f.exists():
            return {"answer": head + " Detailed box score not loaded.", "data": {}}
        bs = json.loads(f.read_text())
        tm = [{"team": t["name"], "score": t.get("score"), "leaders": t.get("leaders")} for t in bs["teams"]]
        return {"answer": head, "data": tm}


def default_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "unc"

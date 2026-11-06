"""Memory for `apollo chat`, in three small tiers. Nothing here is ever given to the model or placed in a prompt.

1. Session context: the last few questions of this chat. A follow-up like "what about 2024?" is rewritten into a complete question by filling in
   what the user left out (program, season, situation, opponent). The rewrite is built only from the user's own earlier and current words, then goes
   through every normal guardrail. Cleared when the chat ends or on /reset.
2. Preferences: an opt-in default program (/default football). Applied only when a question names no program and there is no session context.
3. Notes: /remember text, /notes, /forget. The user's own notes, shown back on request. They never change an answer, and text from web pages,
   uploads or tool results is never written here.

Saved files live outside the project (~/.apollo/memory, or $APOLLO_MEMORY_DIR) and hold nothing but the default program and the user's notes.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import sanitize, teams as _teams

MAX_TURNS = 5
MAX_NOTES = 50
MAX_NOTE = 200
PROGRAMS = {"football": "football", "mens lacrosse": "mens-lacrosse", "men's lacrosse": "mens-lacrosse", "womens lacrosse": "womens-lacrosse",
            "women's lacrosse": "womens-lacrosse"}
_PHRASE = {"football": "football", "mens-lacrosse": "men's lacrosse", "womens-lacrosse": "women's lacrosse"}

_LEADIN = re.compile(r"^\s*(and|what about|how about|same (for|question)|now|then|also|what if|ok(ay)?,?\s*(and|what about)|what of|compare (that|it|them)|why|how come)\b", re.I)
_PRONOUN = re.compile(r"\b(they|them|their|that|those|these|his|her|he|she|it|its)\b", re.I)
_DATA_NOUN = re.compile(r"\b(how often|how many times|success rate|run|ran|use[ds]?|roster|record|coach(es)?|schedule|stats?|scores?|players?|wins?|loss(es)?|leaders?|most|top|best|worst|biggest|how many|how much|who|which|what (was|were|is|are)|did|does|total)\b", re.I)
_REFER = re.compile(r"\b(they|them|their|those|these|his|her|he|she)\b", re.I)
_FILLER = {"what", "how", "about", "and", "the", "in", "for", "on", "against", "vs", "with", "a", "an", "at", "is", "was", "were", "are", "of", "to", "also", "now", "then", "same",
           "question", "if", "do", "did", "does", "it", "they", "them", "their", "unc", "football", "lacrosse", "mens", "womens", "men's", "women's", "season", "year", "down", "and", "versus"}
_YEAR = re.compile(r"\b20[12]\d\b")
_SIT = re.compile(r"\b(1st|2nd|3rd|4th|first|second|third|fourth)[- ](?:and|&) ?(short|medium|long|\d+)\b|\b(1st|2nd|3rd|4th|first|second|third|fourth) down\b", re.I)
_SPORT = re.compile(r"women'?s lacrosse|womens lacrosse|men'?s lacrosse|mens lacrosse|lacrosse|football", re.I)
_OPP = re.compile(r"\b(?:against|vs\.?|versus|beat|played|play)\s+([A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,2})")


_FB_TERMS = re.compile(r"\b(sacks?|tackles?|touchdowns?|rushing|passing|receiving|quarterbacks?|linebackers?|interceptions?|field goals?|punts?|downs?|first downs?|defensive back|running back)\b", re.I)
_LAX_TERMS = re.compile(r"\b(goals?|assists?|ground balls?|face-?offs?|saves?|draw controls?|caused turnovers?|shooting|goalie|midfield\w*|attack\w*)\b", re.I)


def _sport_hint(q: str) -> Optional[str]:
    """football if the question uses football-only terms, lacrosse if lacrosse-only terms (the lacrosse program is left to the previous one), else None."""
    fb, lx = bool(_FB_TERMS.search(q)), bool(_LAX_TERMS.search(q))
    return "football" if fb and not lx else None


def home() -> Path:
    return Path(os.environ.get("APOLLO_MEMORY_DIR") or Path.home() / ".apollo" / "memory")


def _load(name: str, default):
    try:
        return json.loads((home() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(name: str, data) -> None:
    home().mkdir(parents=True, exist_ok=True)
    tmp = home() / (name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(home() / name)


class Memory:
    """Everything remembered for one chat. Saved parts are the default program and notes only."""

    def __init__(self):
        self.turns: List[Dict[str, Any]] = []      # {"q": effective question, "ctx": interpretation}
        self.prefs: Dict[str, Any] = _load("prefs.json", {})
        self.notes: List[str] = _load("notes.json", [])

    # ---------------- session context
    def last_ctx(self) -> Optional[Dict[str, Any]]:
        return self.turns[-1] if self.turns else None

    def record(self, effective_q: str, interpretation: Optional[Dict[str, Any]]) -> None:
        if interpretation and interpretation.get("sport"):
            self.turns.append({"q": effective_q, "ctx": dict({k: interpretation.get(k) for k in ("sport", "season", "opponent", "intent", "player")}, team=_teams.resolve(effective_q))})
            self.turns = self.turns[-MAX_TURNS:]

    def reset(self) -> None:
        self.turns = []

    def resolve(self, question: str) -> Tuple[str, str]:
        """(question to ask, note for the user). Returns the question unchanged when it stands on its own."""
        from .profile import meta_topic, self_directed
        if meta_topic(question, fallback=False) or self_directed(question):
            return question, ""  # a question about APOLLO itself is never a follow-up
        prev = self.last_ctx()
        has_sport = bool(_SPORT.search(question)) or _teams.resolve(question) != "unc" or bool(re.search(r"\bunc\b|carolina|tar ?heels?", question, re.I))
        lead = bool(_LEADIN.search(question))
        data_noun = bool(_DATA_NOUN.search(question))
        short = len(question.split()) <= 9
        follow = prev is not None and (lead or (not has_sport and (_REFER.search(question) or (not data_noun and short and (_YEAR.search(question) or _SIT.search(question) or _OPP.search(question))))))
        if follow:
            new = self._compose(question, prev["ctx"]) if (_REFER.search(question) or data_noun) and not has_sport else self._rewrite(prev["q"], prev["ctx"], question)
            if new.strip().lower() != question.strip().lower():
                return new, f"(follow-up, read as: {new})"
            return question, ""
        if has_sport:
            return question, ""
        if prev is not None and prev["ctx"].get("sport"):  # a complete question that names no program: same program as this chat
            c = prev["ctx"]
            sport = _sport_hint(question) or c["sport"]
            who = _teams.registry()[c["team"]]["short"] + " " if c.get("team") and c["team"] != "unc" and sport == "football" else ""
            new = f"{question.rstrip('?. ')} for {who}{_PHRASE.get(sport, sport)}?"
            return new, f"(same program as before: {who}{_PHRASE.get(sport, sport)})"
        dp = self.prefs.get("default_program")
        if dp:
            return f"{question.rstrip('?. ')} for {_PHRASE.get(dp, dp)}?", f"(using your default program: {_PHRASE.get(dp, dp)})"
        return question, ""

    @staticmethod
    def _subject(ctx: Dict[str, Any]) -> str:
        who = _teams.registry()[ctx["team"]]["short"] if ctx.get("team") and ctx["team"] != "unc" else "UNC"
        return f"{who} {_PHRASE.get(ctx.get('sport') or '', ctx.get('sport') or '')}".strip()

    def _compose(self, follow: str, ctx: Dict[str, Any]) -> str:
        """A follow-up that carries its own question ('how did they do against Duke in 2024?'): keep it, and say which team and season 'they' are."""
        subj = self._subject(ctx)
        t = _LEADIN.sub("", follow, count=1).strip() or follow
        t, n = _REFER.subn(subj, t, count=1)
        if not n:
            t = f"{t.rstrip(' ?.')} for {subj}"
        if ctx.get("season") and not _YEAR.search(t) and _REFER.search(follow):
            t = f"{t.rstrip(' ?.')} in {ctx['season']}"
        return t.rstrip(" ?.") + "?"

    @staticmethod
    def _residual(follow: str) -> List[str]:
        """Words in a follow-up that substitution would lose (anything but year, down and distance, program, team, opponent and filler)."""
        t = _YEAR.sub(" ", follow)
        t = _SIT.sub(" ", t)
        t = _SPORT.sub(" ", t)
        for a in sorted({a for tm in _teams.registry().values() for a in tm["aliases"]}, key=len, reverse=True):
            t = re.sub(r"(?<![A-Za-z0-9])" + re.escape(a) + r"(?![A-Za-z0-9])", " ", t, flags=re.I)
        t = _OPP.sub(" ", t)
        words = [w for w in re.findall(r"[a-z0-9']+", t.lower()) if w not in _FILLER and not w.isdigit() and not re.fullmatch(r"(1st|2nd|3rd|4th)", w)]
        return words

    def _rewrite(self, prev_q: str, ctx: Dict[str, Any], follow: str) -> str:
        if self._residual(follow) and not re.fullmatch(r"\s*(and |what about |how about )?[A-Z][\w.&' -]{1,30}\??\s*", follow):
            return self._compose(follow, ctx)  # the follow-up carries words of its own (a formation, a stat): keep them all
        out, changed = prev_q.rstrip(" ?."), False
        fy = _YEAR.findall(follow)
        if fy:
            out, n = (_YEAR.sub(fy[0], out, count=1), 1) if _YEAR.search(out) else (out + f" in {fy[0]}", 1)
            changed = True
        fs = _SIT.search(follow)
        if fs:
            new_sit = fs.group(0)
            if _SIT.search(out):
                out = _SIT.sub(new_sit, out, count=1)
            else:
                out += f" on {new_sit}"
            changed = True
        sp = _SPORT.search(follow)
        if sp:
            word = re.sub(r"^mens", "men's", re.sub(r"^womens", "women's", sp.group(0).lower()))
            out = _SPORT.sub(word, out, count=1) if _SPORT.search(out) else out + f" for {word}"
            changed = True
        key = _teams.resolve(follow)
        if key != "unc":
            name = _teams.registry()[key]["short"]
            done = False
            for a in sorted({a for t in _teams.registry().values() for a in t["aliases"]}, key=len, reverse=True):
                pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(a) + r"(?![A-Za-z0-9])", re.I)
                if pat.search(out):
                    out, done = pat.sub(name, out, count=1), True
                    break
            if not done:
                out = f"{out} for {name}"
            if not _SPORT.search(out):
                out += " football"
            changed = True
        elif re.search(r"\b(unc|carolina|tar ?heels?)\b", follow, re.I) and not sp:
            for k, t in _teams.added_teams().items():
                for a in sorted(t["aliases"], key=len, reverse=True):
                    out = re.sub(r"(?<![A-Za-z0-9])" + re.escape(a) + r"(?![A-Za-z0-9])", "UNC", out, count=1, flags=re.I)
            changed = True
        fo = _OPP.search(follow) or re.search(r"^(?:and |what about |how about )(?:against |vs\.? )?([A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,2})\??$", follow.strip())
        if fo and not changed:
            opp = fo.group(1)
            out = re.sub(r"(?:against|vs\.?|versus)\s+[A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,2}", f"against {opp}", out, count=1) if re.search(r"(?:against|vs\.?|versus)\s+[A-Z]", out) else out + f" against {opp}"
            changed = True
        if not changed:
            # nothing to substitute: ask the new thing about the same program and season
            label = _PHRASE.get(ctx.get("sport") or "", "")
            season = ctx.get("season")
            tail = " ".join(x for x in ("UNC" if "unc" not in prev_q.lower() and not _teams.resolve(prev_q) != "unc" else "", label, str(season) if season else "") if x)
            out = f"{follow.rstrip(' ?.')} for {tail}?" if tail else follow
        return out.rstrip(" ?.") + "?"

    # ---------------- preferences
    def set_default(self, text: str) -> str:
        t = text.strip().lower().replace("’", "'")
        if t in ("", "show"):
            dp = self.prefs.get("default_program")
            return f"Default program: {_PHRASE.get(dp, dp)}." if dp else "No default program set. Use /default football, /default men's lacrosse or /default women's lacrosse."
        if t in ("off", "none", "clear"):
            self.prefs.pop("default_program", None)
            _save("prefs.json", self.prefs)
            return "Default program cleared."
        sport = PROGRAMS.get(t.replace("mens ", "men's ").replace("womens ", "women's "))
        if not sport:
            return "I can set the default to football, men's lacrosse or women's lacrosse."
        self.prefs["default_program"] = sport
        _save("prefs.json", self.prefs)
        return f"Default program set to {_PHRASE[sport]}. It only applies when a question names no program. Saved on this computer in {home()}."

    # ---------------- notes
    def remember(self, text: str) -> str:
        t = " ".join(text.split())
        if not t:
            return "Usage: /remember <something you want to keep>"
        if len(t) > MAX_NOTE:
            return f"Notes are limited to {MAX_NOTE} characters."
        clean, issues = sanitize.clean_cell(t, MAX_NOTE)
        if not clean or issues:
            return "I won't store that note: it contains hidden characters or reads like an instruction. Notes never change how I answer, so there is nothing to gain from it."
        if len(self.notes) >= MAX_NOTES:
            return f"You already have {MAX_NOTES} notes. Remove one with /forget N."
        self.notes.append(clean)
        _save("notes.json", self.notes)
        return f"Saved note {len(self.notes)}: {clean}  (stored on this computer; /notes lists them, /forget N removes one. Notes don't change my answers.)"

    def list_notes(self) -> str:
        if not self.notes:
            return "No notes saved."
        return "Your notes:\n" + "\n".join(f"{i}. {n}" for i, n in enumerate(self.notes, 1))

    def forget(self, arg: str) -> str:
        a = arg.strip().lower()
        if a == "all":
            n = len(self.notes)
            self.notes = []
            _save("notes.json", self.notes)
            return f"Removed {n} note(s)."
        if a.isdigit() and 1 <= int(a) <= len(self.notes):
            gone = self.notes.pop(int(a) - 1)
            _save("notes.json", self.notes)
            return f"Removed note: {gone}"
        return "Usage: /forget N (a note number) or /forget all"

    def summary(self) -> str:
        dp = self.prefs.get("default_program")
        last = self.last_ctx()
        bits = [f"Default program: {_PHRASE.get(dp, dp) if dp else 'none'}",
                f"Notes saved: {len(self.notes)}",
                "This chat: " + (f"last question was about {_PHRASE.get(last['ctx']['sport'], last['ctx']['sport'])}" + (f" {last['ctx']['season']}" if last['ctx'].get('season') else "") if last else "nothing yet"),
                f"Saved files: {home()}"]
        return "\n".join(bits)

    def clear_everything(self) -> str:
        self.turns, self.prefs, self.notes = [], {}, []
        for f in ("prefs.json", "notes.json"):
            try:
                (home() / f).unlink()
            except OSError:
                pass
        return "Cleared this chat's context, your default program and all notes."

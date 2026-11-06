"""Who APOLLO is, in one versioned file (data/profile/apollo.json), and the questions about itself that are answered from that file.

A 1.7B model cannot be trusted to state facts about itself (it once said UNC built it), so questions about identity, scope, limits, data,
accuracy, privacy and memory never reach the model. They get a plain answer built from the card, the same way data answers come from the lookup.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

from . import teams as _teams

CARD = Path(__file__).resolve().parents[2] / "data" / "profile" / "apollo.json"


class Meta(str):
    """An answer to a question about APOLLO itself (as opposed to a refusal)."""


@lru_cache(maxsize=1)
def card() -> Dict[str, Any]:
    return json.loads(CARD.read_text(encoding="utf-8"))


def scope() -> str:
    return _teams.coverage_text()


def _bul(items) -> str:
    return "\n".join(f"- {x}" for x in items)


def render(topic: str) -> str:
    c = card()
    sc = scope()
    if topic == "greeting":
        return f"Hi, I'm {c['name']}, {c['one_liner']} for {sc}. Ask me about rosters, results, records, stat leaders, coaches, or football situational success rates."
    if topic == "thanks":
        return "You're welcome. Ask me another UNC data question any time."
    if topic == "identity":
        return (f"I'm {c['name']}, {c['one_liner']}. I cover {sc}: rosters, schedules and results, records, stat leaders, coaches, team totals, and play-level "
                f"success rates by down and distance. I show the numbers, say how many plays or games they rest on, and say what's missing. Ask 'what can you do' for examples.")
    if topic == "can_do":
        return f"I can:\n{_bul(c['can_do'])}\n\nTry:\n{_bul(c['examples'])}"
    if topic == "cannot_do":
        return f"I can't:\n{_bul(c['cannot_do'])}"
    if topic == "model":
        return f"I'm {c['name']}. I run on {c['model']}"
    if topic == "not_chatgpt":
        return f"No. {c['honesty']}"
    if topic == "builder":
        return f"{c['name']} was built by {c['built_by']}"
    if topic == "local":
        return f"I run locally. {c['privacy']} {c['model'].split('. ')[1] if '. ' in c['model'] else ''}".strip()
    if topic == "data":
        return c["data"]
    if topic == "accuracy":
        return c["accuracy"]["text"]
    if topic == "memory":
        return c["memory"]
    if topic == "privacy":
        return c["privacy"]
    if topic == "feelings":
        return c["honesty"]
    if topic == "browse":
        return ("I can't browse the web from chat. From the command line, 'python -m apollo.cli web URL' reads an allow-listed school page "
                "(.edu, .gov and listed athletics sites) and shows only the cleaned tables. Other sites need your confirmation.")
    if topic == "small_samples":
        return c["small_samples"]
    if topic in ("uploads", "predictions", "mistakes", "version", "license"):
        return c[topic]
    if topic == "scope":
        return f"I cover {sc}. {c['data']}"
    if topic == "overview":
        return render("identity") + "\n\n" + render("can_do")
    return ""


_UNC_WORD = re.compile(r"\b(unc|carolina|tar heels?|football|lacrosse|lax|roster|schedule|coach|20[12]\d|season|stats?)\b", re.I)

# (topic, pattern). Patterns are anchored to short, self-referential questions so data questions never match.
_RULES = [
    ("greeting", re.compile(r"^\s*(hi|hello|hey|yo|howdy|good (morning|afternoon|evening))( there| apollo)?\s*[!.?]*\s*$", re.I)),
    ("thanks", re.compile(r"^\s*(thanks|thank you|thx|ty|cheers|great,? thanks|ok(ay)?,? thanks)( so much| a lot| apollo)?\s*[!.]*\s*$", re.I)),
    ("not_chatgpt", re.compile(r"\bare you\b.{0,25}\b(chat ?gpt|gpt|claude|gemini|llama|copilot|siri|alexa|openai|a human|human|a person|a robot|a bot|an ai|real|alive|sentient|conscious)\b", re.I)),
    ("feelings", re.compile(r"\b(do you|can you) (have|feel|get)\b.{0,20}\b(feelings?|emotions?|opinions?|consciousness|favorite|favourite)\b|\bare you (happy|sad|alive|conscious|sentient)\b|\bhow are you( doing| feeling)?\b", re.I)),
    ("builder", re.compile(r"\bwho (built|made|created|trained|developed|designed|owns|programmed|wrote) (you|apollo)\b|\bwho('s| is) behind (you|apollo)\b|\bwho are your (creators?|developers?|makers?)\b", re.I)),
    ("model", re.compile(r"\b(which|what) (language )?(model|llm|ai|neural network|architecture)\b.{0,30}\b(are you|do you (use|run)|powers? you|is this|running|based on|behind)\b|\bwhat are you (running|built|based) (on|with)\b|\bwhat('s| is) (your|the) (model|backbone|base model)\b|\bhow (big|large|small) (are you|is your model)\b|\bhow many parameters\b|\bwhat model\b", re.I)),
    ("local", re.compile(r"\b(do|are) you\b.{0,30}\b(internet|online|offline|local(ly)?|cloud|server|api|wifi|wi-fi)\b|\bwhere do you run\b|\bdo you (send|upload) (my|the) (data|questions?)\b|\brun(ning)? (locally|on my (computer|laptop|machine))\b", re.I)),
    ("accuracy", re.compile(r"\bhow (accurate|reliable|good|correct|trustworthy) (are|is) (you|your|apollo|the answers?)\b|\bcan i (trust|rely on) (you|your|apollo)\b|\bhow often are you (right|wrong)\b|\bwhat('s| is) your (accuracy|error rate)\b|\bhow (accurate|reliable)\b.{0,20}\b(answers?|results?)\b", re.I)),
    ("memory", re.compile(r"\b(do|can|will) you (remember|recall|keep track|retain|learn from)\b|\byour memory\b|\bprevious (chat|conversation|question|session)s?\b|\bearlier (chat|conversation)\b|\bremember (me|this|our)\b", re.I)),
    ("privacy", re.compile(r"\b(do you|will you) (store|save|log|record|keep|collect|track|share)\b.{0,30}\b(my|our|the)\b|\bis my (data|info|information|question)s? (private|safe|secure|stored|saved)\b|\bprivacy\b", re.I)),
    ("browse", re.compile(r"\b(can|could|do) you\b.{0,25}\b(browse|surf|open|visit|scrape|crawl|fetch|read)\b.{0,25}\b(web|website|site|url|link|page|internet)\b", re.I)),
    ("small_samples", re.compile(r"\b(small|low|tiny|limited) sample( size)?s?\b.{0,40}\b(limit|handle|deal|mean|work|treat|caveat)|\b(your|apollo'?s) (limits?|limitations?) (on|with|for) (small )?(sample|data)|\bhow do you (handle|treat|deal with) (small|few|limited)\b|\bwhat (happens|do you do) when (you )?(don'?t|do not) have enough (data|plays|games|samples?)\b|\bwhat does (the )?confidence( label| level)? mean\b", re.I)),
    ("data", re.compile(r"\bwhere does (your|the) (data|information|stats?|numbers?) come from\b|\bwhat (data|sources?|information|stats|datasets?) do you (have|use|cover|know|rely on)\b|\bwhat('s| is) (your|the) (data ?source|source of your data)\b|\bwhere do you get (your|the) (data|info|information|stats|numbers)\b|\bwhat data (is|are) (in|behind|used)\b", re.I)),
    ("cannot_do", re.compile(r"\bwhat (can'?t|cannot|can not|are you not able to|aren'?t you able to|don'?t you|do you not|won'?t you) (you )?do\b|\b(your|apollo'?s) (limits?|limitations?|weakness(es)?|blind spots?|restrictions?|boundaries)\b|\bwhat are you (not able|unable|not allowed)\b|\bwhat (is|are) (out of|outside)( of)? (your )?(scope|range)\b|\bwhat (don'?t|do not) you (cover|know|support)\b|\bwhat are you bad at\b", re.I)),
    ("can_do", re.compile(r"\bwhat (can|could|do) you (do|help|offer|answer|cover)\b|\bhow (can|could) you help\b|\bwhat (do you do|are you for|are you good at|is your (job|purpose|use|role))\b|\b(example|sample|sample) (questions?|queries|prompts?)\b|\bwhat (questions?|things?|kinds? of questions?) (can|could|should) i (ask|try)\b|\bgive me (some )?(examples?|ideas)\b|^\s*help\s*[!?.]*\s*$|\bwhat do you know( about)?\s*\??$|\bwhat features\b|\bwhat (are|is) your (capabilit|features|skills|specialt)", re.I)),
    ("identity", re.compile(r"\bwho are you\b|\bwhat are you\b(?! (running|built|based|doing here))|\bwhat('s| is) (your name|apollo)\b|\btell me (about|more about) (yourself|apollo)\b|\bintroduce yourself\b|\bwhat does apollo (stand for|do|mean)\b|\bwhat should i call you\b|\bdescribe yourself\b|\bwhat('s| is) your (purpose|mission|focus|specialty|story)\b|\bwho is apollo\b", re.I)),
]


_SELF = re.compile(r"\b(you|your|yours|yourself|you're|youre|apollo|u)\b|\bthis (thing|tool|app|assistant|system|program|bot|chat)\b|\b(can|could|may|do) i (upload|import|use|ask|give|load|connect|install|run|get help)\b|\bdo i need\b|\bis this (connected|online|offline|local|private|free|safe|secure|real|an? )", re.I)
_DATA_ENTITY = re.compile(r"\b(unc|carolina|tar ?heels?|football|lacrosse|lax|roster|schedule|coach(es)?|20[12]\d|season|quarterbacks?|linebackers?|receivers?|\d+(st|nd|rd|th) (and|down)|third down|fourth down|success\w*|explosive|downs?|yards?|touchdowns?|sacks?|tackles?|goals?|assists?|passing|rushing|receiving|margin|scor(e|es|ing)|blitz\w*)\b|[A-Z][a-z]+ [A-Z][a-z]+", re.U)
# fallback: a question aimed at APOLLO that names no team, season or person is about APOLLO. Pick the topic by keywords, else give the overview.
_LEX = [
    ("not_chatgpt", r"chat ?gpt|gpt|claude|gemini|copilot|openai|anthropic|\bhuman\b|\bperson\b|\bai\b|\bbot\b|\brobot\b|difference between"),
    ("feelings", r"feel|emotion|alive|conscious|sentient|opinion|favou?rite|love|happy|sad|lonely"),
    ("uploads", r"upload|my own (play|data|chart)|\bcsv\b|charted|import|my (play|chart)s?\b"),
    ("predictions", r"predict|forecast|who will win|win probab|chances? of|\bodds\b|picks?\b"),
    ("mistakes", r"mistake|wrong|error|incorrect|made up|make up|hallucinat|lie|lying|true|accurate|reliable|trust|correct|right\b|confident|sure"),
    ("memory", r"remember|memory|forget|learn|recall|context|previous|earlier|history of (our|this)"),
    ("browse", r"browse|website|web ?site|\burl\b|\blink\b|google|search the (web|internet)|look (it )?up online"),
    ("local", r"internet|online|offline|cloud|server|wi-?fi|connected|local|private|privacy|store|save|log|send|share|secure|safe"),
    ("version", r"version|release|update"),
    ("license", r"open[- ]?source|licen[sc]e|source code|github|code\b|free\b|cost|price|pay"),
    ("model", r"model|llm|parameters?|trained|training|train\b|fine-?tun|brain|architecture|size|how big|how large|bonsai|quantiz|ternary|\bbit"),
    ("builder", r"who (built|made|created|owns|developed|designed)|creator|developer|maker|author|company|owner|student"),
    ("cannot_do", r"can'?t|cannot|can not|unable|not able|won'?t|limit|weak|restrict|medical|diagnos|injur|advice|bet\b|betting|gambl|forbidden|not allowed|boundar"),
    ("small_samples", r"sample|confidence|interval|uncertain|enough data|few plays"),
    ("scope", r"teams?|schools?|programs?|sports?|cover|coverage|support|know about|know of|leagues?|conferences?|data|sources?|where .{0,20}(come|get)"),
    ("can_do", r"\bdo\b|help|abilit|capabilit|feature|skill|ask|example|use you|use this|purpose|for\b|good at|offer|tool"),
]


def _lex_topic(q: str) -> str:
    ql = q.lower()
    for topic, pat in _LEX:
        if re.search(pat, ql):
            return topic
    return "overview"


def self_directed(q: str) -> bool:
    """A short question aimed at APOLLO (you / your / apollo) that names no program, season, player or play situation."""
    return bool(q and len(q) <= 160 and _SELF.search(q) and not _DATA_ENTITY.search(q))


def meta_topic(q: str, fallback: bool = True) -> Optional[str]:
    """Topic of a question about APOLLO itself, or None. Questions that also name a program, season or player's data are left to the data path."""
    if not q or len(q) > 200:
        return None
    for topic, pat in _RULES:
        if pat.search(q):
            if topic in ("data", "can_do", "identity") and _UNC_WORD.search(q) and not re.search(r"\b(what|which) data\b|\bwhat can you do\b|\bwho are you\b", q, re.I):
                return None
            if topic == "data" and re.search(r"20[12]\d|roster|schedule", q, re.I):
                return None
            return topic
    if fallback and self_directed(q):
        return _lex_topic(q)
    return None


def meta_answer(q: str) -> Optional[Meta]:
    t = meta_topic(q)
    return Meta(render(t)) if t else None

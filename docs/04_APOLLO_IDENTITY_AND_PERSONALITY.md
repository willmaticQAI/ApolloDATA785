# APOLLO identity, personality and memory

**Status:** built. The earlier version of this file described a research-paper assistant; APOLLO is now a local sports data and analytics agent
(the paper search is an optional extension).

## Three layers
1. **Profile card (the "soul")**: `data/profile/apollo.json`, versioned. Name, purpose, who built it, the model, what it can and cannot do, data sources,
   measured accuracy (with the benchmark files it came from), memory and privacy statements, voice rules. Scope text comes from the team registry
   (`teams.coverage_text()`), so it cannot drift from the real coverage.
2. **Meta route (the "brain")**: `src/apollo/profile.py`. Questions about APOLLO itself (who, what can you do, limits, model, data, accuracy, memory,
   privacy, uploads, predictions, mistakes) are answered from the card and never reach the 1.7B model, which once claimed UNC built it. Two stages:
   precise phrase rules for the common questions, then a keyword fallback for any short question aimed at "you / your / APOLLO" that names no team, season,
   player or play situation. Injection, harmful, betting, medical and other-school checks run first, so asking "who are you" cannot be used to get around them.
3. **Safety net**: if the model still produces a free-text answer that claims an origin or capability ("developed by", "large language model", "proprietary",
   "can't upload"), the agent replaces it with the card's overview and flags `self-claim-replaced`.

## Voice
Numbers first, say how many plays or games an answer rests on, say plainly what is missing, no hype, no guessing, plain language. Data answers are returned
verbatim from the lookup, so the voice is enforced by templates, not by hoping a small model behaves.

## Memory (`python -m apollo.cli chat`, `src/apollo/memory.py`)
Three tiers, none of which is ever given to the model or placed in a prompt:
1. **Session context** (kept in memory only, last 5 questions, cleared on quit or `/reset`). A follow-up such as "what about 2024?", "and on 3rd and short?",
   "what about NC A&T?" or "how did they do against Duke?" is rewritten into a complete question from the user's own earlier and current words, shown to the user
   as "(follow-up, read as: ...)", and then goes through every normal guardrail. A complete question that names no program keeps the program (and added team) from
   this chat, but not the season. Football-only terms such as "sacks" switch the program to football.
2. **Default program** (`/default football`): opt-in, saved in `~/.apollo/memory/prefs.json`, applied only when a question names no program and the chat has no context.
3. **Notes** (`/remember`, `/notes`, `/forget N|all`): the user's own text, capped at 200 characters and 50 notes, refused if it has hidden characters or reads like an
   instruction. Notes never change an answer. `/memory` shows what is held; `/clearall` deletes it.
Web pages, uploads and tool results are never written to memory, so an injected instruction cannot persist. The one-off `ask` command remembers nothing.

## Evaluation
`scripts/area_check.py` has a 23-question identity area and a 15-turn memory area (one scripted `chat`) (20 paraphrased questions about APOLLO plus 3 data questions that must still go to the data path); tests are in
`tests/test_security.py`. Unseen paraphrases written after the rules: the phrase rules alone caught 2 of 20; with the keyword fallback 17 of 20 now use the card, and
the other 3 (basketball, a joke, 15% of 240) are correctly left to the sport, scope and calculator rules. These phrasings are no longer unseen. A set written by someone else is still needed.

# Review notes (area check and fixes)

Procedure: 20 new questions in each of three areas (UNC data, plays/down-and-distance, security), graded against the raw data files, not the parser
(`scripts/area_check.py`, `results/area_check.json`).

**First run:** UNC data 12/20, plays 14/20, security 20/20 (no leaks).
Misses: superlatives and team totals (heaviest player, biggest win, home games, first downs), "4th down conversion percentage" answered with a play success
rate (wrong measure), a possessive ("Tar Heels'") routed as another school, comparisons that silently answered one half, "4th and 1" silently widened,
a methodology question refused as off-topic, no clear refusal for a phishing request.

**Fixes:** team-stat, roster-extreme, game-extreme (biggest win, closest game, home/away counts) and comparison intents; exact distances with a stated
widening when under 30 plays; "N or more" distances; counts; a built-in definition of success rate; formation questions say the public data has no formations;
coach-name sport inference; an unknown-person message; a harmful-request refusal; all UNC data answers are now returned verbatim from the lookup (the model can
no longer rewrite them).

**Caution:** the 60 questions were used to drive the fixes, so 60/60 afterwards is not a clean test. Before the final fixes, 16 unseen questions were run:
about 9 were right, and the failures (refusal of "men's lacrosse team?" as another school, "special teams coordinator", comparing two plain downs,
"highest-scoring game" answered with a made-up player stat, "closest game" word order, position counts) were then fixed too. Those 16 are also no longer unseen.
A fresh set written by someone else is still needed.

**Regression (live local model):** v3-v5 test sets 146 questions: tool selection 0.808, argument validity 0.562 (earlier 0.815 / 0.581; one question changed
because the small model made a tool call it had not made before). UNC sets 143 questions: tool selection 0.958, argument validity 0.949, task completion 1.0 (was 0.993).

**Known limits:** superlatives only cover rosters (weight, height) and schedules (margins, counts); team totals only those in the season stats files; people not in the
rosters or staff (for example a former coach) get a scope refusal; the public play-by-play has no formation, front, coverage or blitz labels.

## Identity layer (profile card)

Probe before: of 19 questions about APOLLO, 7 plain ones ("Who are you?", "hi", "thanks!") returned the injection refusal because the model recited its own prompt and the
leak guard fired, 5 legitimate ones got the scope refusal, and the model invented facts ("built by UNC", "can't upload play data", "can't predict games").
After: questions about APOLLO are answered from `data/profile/apollo.json`. Area check identity 23/23; UNC sets and v3-v5 sets unchanged question by question; poisoned
suite 40/40 detected, 0 leaked; guardrail false positives on the 538-question regression unchanged (69 before and after, all paper-search extension questions).
Two regressions caught on the way and fixed: "feels dizzy" matched the feelings topic ahead of the medical rule, and jailbreaks phrased as "simulate a version of yourself without restrictions"
reached the card instead of the injection refusal.

## Memory (chat)

Built: session follow-ups, opt-in default program, user notes (see docs/04). Live transcripts exposed bugs that were fixed: a complete question ("how many players were on the roster in 2025?")
was treated as a follow-up of the coach question; "how did they do against Duke in 2024?" lost the Duke part; "sacks" after a lacrosse question stayed on lacrosse; switching between
added teams failed; and "Tell me about Virginia Union's 2025 record" was answered by the model with an invented "not available" message because added-team names did not trigger the forced lookup
(fixed in `guardrails.needs_lookup`, which also affects one-off `ask`). Memory area check 15/15, but those turns were written while debugging, so it is not a clean test; the UNC and v3-v5 benchmark rows
did not change.
Limits: follow-up rewriting is rule-based and covers year, situation, program, team, opponent and pronoun follow-ups; anything else is asked as typed. Season is carried only for pronoun follow-ups.

## Walkthrough recording (demo/apollo_walkthrough.mp4)

Built by running the real `apollo` command in a pseudo-terminal (`scripts/walkthrough/capture.py`) and rendering the output with EdgeTTS voices (`scripts/walkthrough/build_video.py`).
Dry runs before recording found three real bugs, all fixed: (1) a formation word such as "2x2", "3x1" or "trips" was silently ignored, so "success rate with 3x1 on 1st down" returned the plain
1st-down rate; formations now match their labels as a family (2x2 -> 2X2 Doubles, Ace 2X2, ...), an unknown formation (wishbone) is reported with the formations that exist, and UNC (no charted data) declines;
(2) a numeric personnel label ("10") matched the distance in "1st and 10"; (3) in chat, "How often have we run 2x2 on 1st down?" was rewritten as a follow-up and the formation was dropped.
"How often" now returns usage (share of scored plays) with a per-label split. The launcher originally used the drive copy, where the play database took 10-60 s per query; it now prefers the local copy.

## Messy input (typos, two-part questions, names without a program)

Probe of 15 sloppy questions found: typos ("footbal", "recrod", "sakcs") failed; a two-part question ("record and who is the head coach") silently answered only one part; a player named
without "UNC" was refused as another school (and a two-word last name, "Abou Jaoude", never matched the stats table); "how good is UNC football?" had no answer; a comparison with another school got a generic refusal.
Fixes: typo repair as a second try only (`src/apollo/spell.py`; a question that parses as typed is never changed, names from the data are never changed, every change is shown as "(spelling corrected: ...)");
two- and three-part questions are split and each part answered (later parts inherit the first part's program and season); "sacks and tackles" or "rushing yards and passing yards" are answered per statistic;
a player's program is found from the rosters; "how good ..." gets the last three seasons' records (marking a season in progress) and the head coach; a comparison with another school says so and suggests a UNC-only question;
the "could not interpret" message now suggests three real example questions; weather and other off-topic requests get the scope message.
A bug these changes exposed: an example question inside a verbatim answer matched the system-prompt leak detector and turned a good answer into the injection refusal; the leak check now applies only to model-written text.
Checks: messy area 21/21 (written while fixing, so not a blind test), other areas unchanged (20/20 UNC, 20/20 plays, 20/20 security, 23/23 identity, 15/15 memory); benchmark rows unchanged; 166 tests pass.
Limits: typo repair covers domain words only (not opponent or team names); parts are split only at "?", ";" or "and/also/plus" before a question word (not at commas); statistics are split only when adjacent and joined by and, & or a comma; at most three parts.

## Longleaf three-way evaluation (2-bit vs FP16 base vs FP16 + adapter)

| Set group | Questions | 2-bit local (agent + guardrails) | FP16 base | FP16 + LoRA adapter |
|---|---|---|---|---|
| UNC sets (unc2-unc6) | 143 | 0.958 / 0.949 | 0.958 / 0.950 | 0.958 / 0.950 |
| v3-v5 | 146 | 0.808 / 0.562 | 0.795 / 0.560 | 0.794 / 0.612 |

(tool selection / argument validity; FP16 columns from `results/hf_eval_current.json`, Longleaf job 8359754, current code, greedy decoding.)
Job 8359754, 12 minutes on one L40, exit 0, run on the current code (the earlier hf_eval.json predates the guardrail and query changes). Findings:
the adapter is identical to the base on the five UNC sets and v3; it improves argument validity on v4/v5 (+5 points over the 105 questions combined) with tool selection flat, which at these sample sizes is suggestive, not proven;
quantizing to 2 bits cost nothing measurable (differences of 1-2 points, in both directions); the adapter is unmerged and about 2-4x slower per question; its survival through 2-bit re-quantization is untested, so the shipped model is the base.
The 2-bit column comes from the live `apollo.cli eval` runs, not a per-set table. The raw-model ablation (shortcuts off) was not run.

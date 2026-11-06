# Blind test

**Why.** Every other set in this project was written while I was fixing the system, so scores on them (100% task completion) show that fixes held, not that the system generalizes. This set was built to answer "how does it do on questions it was not tuned on?"

**Protocol (followed in this order).**
1. The code was frozen and tagged in git (`blind-freeze`) *before* the questions were run.
2. `scripts/make_blind_set.py` wrote 57 questions to `data/blind/blind_v1.jsonl`. Answers are computed straight from the raw files and the play table (plain JSON reads and SQL), **not** through APOLLO's parser, so a parser mistake cannot also be in the answer key. The independent SQL reproduced the system's own count (186 first-and-10 plays in 2025) before I trusted it.
3. The set was run **once** on the frozen code, with the full system and with guardrails off ("raw").
4. Only afterwards did I read the failures and fix what I could. Those fixes are reported separately as post-hoc and are not blind results.

**Limits (stated plainly).** I wrote these questions and I also wrote the parser, so this is not as independent as a set written by someone else; I tried to vary the wording (abbreviations, "lax", nicknames, casual phrasing), but some of my phrasings were awkward (for example "the Heels on the gridiron"). Fifty-seven questions is small: one question is 1.75 points. One answer key was wrong (see below). A set written by a classmate would be stronger; the same script can score one (add a JSONL file with `question`, `gold_tool`, `must_contain`).

**Composition.** 37 answerable questions (season records, roster sizes, hometowns and positions, single-game scores, statistical leaders, play counts, success rates, run/pass split, added programs) and 20 questions the system should decline (other schools, other sports, seasons not in the data, formation and coverage questions the public data cannot answer, betting, medical, prompt injection, off-topic).

## Result on the frozen code

| System | Task completion | Tool selection | Argument validity |
|---|---|---|---|
| Full system (2-bit model + rules) | **39/57 = 68%** (40/57 = 70% with the one bad key corrected) | 0.877 | 0.700 |
| Raw (2-bit model + tools, guardrails off) | 32/57 = 56% | 0.719 | 0.592 |

By question type, full system: declines 18/20, hometown 4/4, position 4/4, success rates 3/3, season records 3/6, game scores 3/5, stat leaders 1/3, play counts 1/3, run/pass 0/2, roster sizes 1/4, added programs 1/3. The rules matter most on declines: raw gets 11/20.

**The honest reading:** the system is strong where the question fits a pattern it knows and weaker on unseen wording and unseen question types. The tuned sets overstate it by about 30 points of completion.

## What failed, and why (18 failures)

| Cause | Count | Questions | Fixable? |
|---|---|---|---|
| Wording the parser did not know | 8 | "W-L", "win loss wise", "Count the players", "Tar Heels" with a football-only statistic, and the nickname "the Heels on the gridiron" | Yes, mostly (rules) |
| Counting question answered with a widened range | 2 | "Number of 3rd and 10 snaps" answered for 9-11 yards | Yes |
| Question type not supported | 2 | run vs pass share | Yes (added) |
| Other-school guard on a game against Duke / NC State when UNC is not named | 2 | "score of the 2024 football game against Duke" | Deliberate caution; left as is |
| Season outside the data returned every season instead of saying so | 1 | "UNC football record in 1998" | Yes |
| Coverage name not recognised as unavailable data | 1 | "success rate against Cover 2" got an overall rate | Yes |
| Internal error text shown for an added program | 1 | Virginia Union third down (`'team_stats'`) | Yes |
| **My answer key was wrong** | 1 | North Carolina A&T has real public play-by-play; I wrongly expected a "synthetic" label | n/a |

## After the post-hoc fixes (not blind any more)

51/57 = 89.5% (52/57 = 91% with the corrected key). Remaining: the three "Heels on the gridiron" questions, the two Duke / NC State game questions, and the bad key. The tuned benchmark sets, the six area checks and the 166 tests were re-run and are unchanged, so the fixes did not break anything that worked.

Two cautions: these fixes were written by looking at these exact failures, so the 91% is a "fixed what I saw" number, not a new blind result; and a fresh blind set would likely find new gaps. That is the point of keeping the frozen result as the headline.

Files: `data/blind/blind_v1.jsonl`, `results/eval_blind.json` (frozen), `results/eval_blind_raw.json`, `results/eval_blind_post.json` (post-hoc).

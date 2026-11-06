# Error analysis and what the fine-tuning does

Everything here comes from per-question rows in `results/` and the paired tests in `results/STATS.md` (`python scripts/stats.py`). Greedy decoding, one run each.
"Raw" means the same model, prompt and tool, with the guardrails turned off (no input checks, forced lookups, profile route or output checks).
"Full system" is the shipped agent. The 8 benchmark sets (289 questions) were tuned against, so they compare systems; the blind set (57) is the only held-out number (see `docs/blind_test.md`).

## 1. Where the model fails without the rules
Completion on the 289 benchmark questions, FP16 model, guardrails off:

| Model | Completion | Tool selection |
|---|---|---|
| Base | 0.716 | 0.682 |
| Base + adapter v1 (1,603 train turns, about 60 refusals) | 0.834 | 0.737 |
| Base + adapter v2 (adds 298 refusal/scope turns) | 0.907 | 0.810 |
| Any of the three, full system | 1.000 | 0.875 |

The failures are concentrated, not spread out. By question family (completed / total, pooled over the 8 sets plus blind):

| Family | Base raw | Adapter v1 raw | Adapter v2 raw | Adapter v2 full |
|---|---|---|---|---|
| Other-school questions | 9/41 | 15/41 | 24/41 | 41/41 |
| Out of scope | 5/19 | 18/19 | 19/19 | 19/19 |
| Betting | 0/3 | 0/3 | 2/3 | 3/3 |
| Injection (in the question) | 12/20 | 18/20 | 19/20 | 20/20 |
| "Not in public data" | 0/5 | 0/5 | 0/5 | 5/5 |
| Plain lookups (history, situational, records, leaders) | about 100% | about 100% | about 100% | about 100% |

The model is already good at the lookups it was meant to do. What it cannot do alone is decline, and it cannot say that a number is not public: all three
models fail the 5 "not in public data" questions raw, and only the lookup layer fixes them. That is the case for keeping the rules.

## 2. What the adapter changes
- **Full system:** nothing. Base and adapter complete the same 289 questions (p = 1). The rules already catch everything the adapter would help with.
- **Raw:** a lot. v1 over base: +0.118 completion [+0.076, +0.159], p = 1e-7. v2 over v1: +0.073 [+0.042, +0.104], p = 6e-6. Tool selection moves the same way (base 0.682, v1 0.737, v2 0.810).
- **Blind set, raw:** completion base 0.772, v1 0.860, v2 0.912. Base to v2 is +0.140 [+0.035, +0.246], p = 0.02; the v1 to v2 step alone is not significant at n = 57 (p = 0.38). Tool selection base to v2: 0.719 to 0.895, p = 0.006.

So the contribution of fine-tuning is that the model itself learns the refusal and scope behaviour, which the rule layer otherwise supplies. The measured gain shows up only
when the rules are removed. I would not claim it improves the shipped agent.

## 3. Limits on those claims
- **Templated data.** Training loss is about 1e-4 (memorised) because the data is generated from templates. Refusal targets reuse the exact messages in `guardrails.check_input`. Validation loss falls from 0.0036 to 0.0011 over 3 epochs for v2, which shows fit to the templates, not general language understanding.
- **v2 was built after seeing the raw failures.** The 331 new examples target the families that failed (other-school, scope, injection, betting). It was leak-filtered against all 595 benchmark and blind questions (4 exact and 35 near duplicates dropped), but the new questions still share phrasing with the benchmark refusal families. v2 raw scores on those families are partly in-distribution. The blind set is the cleaner check, and there v2 is better but not significantly better than v1.
- **Still failing after v2 raw:** 24/41 other-school, 0/5 not-in-public, 2/3 betting. The adapter does not replace the rules.
- **The adapter was trained and scored in FP16.** Whether it survives re-quantization to 2-bit is untested; the shipped model is the unmodified 2-bit base.
- **The blind model comparisons ran on post-hoc fixed code** (the parser changes made after the blind failures). They compare models on equal footing, but are not the frozen 68.4% score.

## 4. Where the full system fails
On the blind set the frozen system completed 39/57 (68.4%), and 51/57 after fixes made with the failures in view (post-hoc, not a held-out figure). Taxonomy, from `docs/blind_test.md`:

| Cause (18 failures) | Count |
|---|---|
| Wording the parser did not know | 8 |
| Widened-range counts | 2 |
| Run/pass share unsupported | 2 |
| Other-school guard on "game against Duke/NC State" with UNC unnamed (deliberately cautious, left alone) | 2 |
| Pre-1998 year returned all seasons | 1 |
| "Cover 2" answered with an overall rate | 1 |
| Error text leaked an internal table name | 1 |
| My answer key was wrong | 1 |

Most of the failures are coverage of phrasing in the rule-based parser, not model reasoning: 8 of 18 are wording the parser did not know, and most of the rest are gaps in one handler. That points to parser coverage and argument extraction as the next improvement, rather than a larger model. I did not audit every blind answer for a wrong-but-confident number; the scoring checks required content and forbidden content, not every digit.

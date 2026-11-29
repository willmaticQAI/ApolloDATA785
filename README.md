# APOLLO (DATA 785): a local sports data and analytics agent

APOLLO answers sports data and analytics questions in plain English. A small language model (Ternary Bonsai 1.7B) calls
validated tools to look up and compute the numbers, then explains the result and what it is based on. It runs locally on a
laptop with free, open-source tools. No paid API is needed.

**Code:** https://github.com/willmaticQAI/ApolloDATA785

**Report:** [William_McDonald_APOLLO_Final_Report.pdf](William_McDonald_APOLLO_Final_Report.pdf) (5 pages)

**Live demo:** https://apollo-data785.vercel.app (asks for an access code first; it is up for grading only; the page is on Vercel; the real model runs on a temporary AWS server and the page falls back to a rules-only mode if that server is off). **Free vs paid:** everything in this repo runs free on a laptop with open-source tools (no API key, no GPU). The hosted demo is an optional extra: Vercel's free tier plus one small AWS server (paid, a few dollars, taken down after grading). Nothing in the core pipeline calls a paid API.

**Scope note.** The original proposal described a sports science research agent. The project was refined toward sports data
and analytics, tested on UNC Athletics data (football, men's and women's lacrosse, 2022 onward). The paper-search module
(`src/apollo/rag.py`, `scripts/build_corpus.py`) is kept as an optional extension and is not part of the main evaluation.

## Run
```bash
scripts/setup.sh                 # once: venv, PrismML llama.cpp fork (pinned), model file (463 MB, hash-checked), `apollo` command
apollo                           # chat; starts the local model, stops it when you quit
apollo ask "Who led UNC football in rushing yards in 2025?"
scripts/reproduce.sh quick       # no model: 172 tests, input rules, poisoned-page suite
scripts/reproduce.sh full        # + 8 benchmark sets, area checks, flag rate -> results/RESULTS.md
```
**Browser UI:** `PYTHONPATH=src python -m apollo.web` then open http://127.0.0.1:8000 (chat, a "show your work" panel and a results tab; needs the model server). **Hosted demo (Vercel page + AWS model server), Docker, AWS, Azure and Linux/WSL:** [docs/DEPLOY.md](docs/DEPLOY.md).
Step by step, expected numbers and the Longleaf part: [docs/REPRODUCE.md](docs/REPRODUCE.md). Manual route: `PYTHONPATH=src python -m apollo.cli ask "..."` against a
`llama-server -m <Ternary-Bonsai-1.7B-PQ2_0.gguf> -c 8192 --port 8080` from PrismML's fork.
Variants: `base` (no tools), `tools`/`rag-fewshot` (structured tools, optional paper search), `query` (main system).

## UNC data
`PYTHONPATH=src python scripts/fetch_unc.py` and `scripts/fetch_unc_extra.py` pull rosters, schedules, coaches, season stats and
box scores from goheels.com through `apollo.site2api` (honors robots.txt and its crawl delay) into `data/unc`. Add `--back-to-2022`
for the earlier seasons (football 2022-2024, lacrosse 2022-2023).
`apollo.unc_query` resolves a natural-language question (sport, season, opponent, player, stat) and runs the lookup.
`python -m apollo.mcp_server` exposes the tools over MCP (stdio; hand-written with the standard library, following the MCP spec).

## Team analytics and prediction (`src/apollo/predict.py`)
Because college rosters turn over but programs persist, the analytics are team-level: head-to-head history against any opponent,
a table of repeat opponents, and a win-probability estimate (ridge regression on recent form, home/away, earlier meetings with the
opponent and conference game). Predictions use only earlier games. `PYTHONPATH=src python scripts/backtest_predict.py` runs the
walk-forward test (`results/predict_backtest.json`). Honest result across the five programs: accuracy is about the same as
"use the team's win rate so far" (UNC football 42% vs 47%, N.C. A&T 75% vs 80%, the others tied or slightly better). Only Virginia Union's
probabilities scored clearly better (same accuracy), so answers carry that caveat. Not betting advice; betting
questions are declined. `scripts/make_unc_team_cases.py` builds a 28-question benchmark for these features: first run 35.7%,
100% after fixes (so it is tuned on).

## Play-level analytics and uploads (`src/apollo/plays.py`, `plays_cli.py`)
Parses the public play-by-play on the box scores (football plays, lacrosse shots), and lets a user upload their own charted data
(formation, defensive front, coverage, blitz) as CSV. Reports situational success rates with sample size, shrinkage and 90%
intervals. Guide and templates: `docs/charting_guide.md`, `data/plays/templates/`. Lacrosse parsing is validated against final
scores (65 of 71 games match exactly; the rest are excluded). Connected to the chat agent for situational success rates and
shooting percentages (first run on its 35-question benchmark 94%, 100% after two routing fixes). Blitz, defensive front, formation and
man-up questions are declined unless charted data has been uploaded.

## Added programs: Virginia Union and N.C. A&T (football only)
`data/teams/teams.json` registers them next to UNC (aliases such as "NC A&T", "VUU"); `apollo.teams` routes each question to the right program.
`scripts/fetch_teams.py` pulls schedules/results, rosters, season stats tables and box scores for 2022-2026 from vuusports.com and ncataggies.com
(older Sidearm layout, parsed by `apollo.sidearm_classic`; 30-second crawl delay). Real play-by-play is parsed for 57 Virginia Union and 55 N.C. A&T games.
Charted fields (blitz, front, formation) do not exist on the public pages, so those questions are answered from clearly labeled SYNTHETIC datasets
(`docs/synthetic_data.md`). Boundary: other schools are still declined, and these two programs have no lacrosse data.
First run on the 31-question benchmark `unc6_teams`: 77.4%; 100% after two fixes (tuned on).

## Security (`docs/security.md`)
Chat input is normalized before the injection rules run (hidden characters, look-alike letters, base64/hex/rot13, reversed or spaced text).
Answers are checked for prompt leaks, image/link exfiltration and ungrounded numbers. `src/apollo/safeweb.py` fetches school pages under an
allowlist (.edu, .gov, listed athletics sites; other hosts need a confirm), blocks private addresses and unsafe redirects, and keeps only
cleaned table cells, never page text. Uploads are size-capped and sanitized. Tests: `tests/test_security.py`,
`scripts/poisoned_suite.py` (40 hidden-text/obfuscation pages, 0 leaks; written by me, so a regression suite, not an independent test).

## Browser UI (`src/apollo/web.py`, `web/`)
A small standard-library server and a single page in UNC colors. Each answer has a "Show your work" view: the guardrail result, the tool the model chose, how the question was read, and the data returned. A Results tab shows the tool-design, tuned-vs-held-out and fine-tuning numbers (copied from `results/`). Chats live in memory only; an optional `APOLLO_WEB_ACCESS_CODE` and a per-client rate limit protect a shared deployment. Tests: `tests/test_web.py`.

## Terminal UI
`pip install textual` then `PYTHONPATH=src python -m apollo.tui` (needs the local model server). `scripts/tui_screenshots.py` captures
the screenshots used on the slides.

## Guardrails (`src/apollo/guardrails.py`)
Deterministic rules run before the model: prompt-injection filter, other-school check (only UNC Chapel Hill football and men's/women's
lacrosse, plus Virginia Union and N.C. A&T football, are covered), uncovered-sport check, betting check, medical-request check, scope check. If every data lookup fails the agent
reports that instead of letting the model invent an answer, and answers that repeat the system prompt are blocked. Team analytics
answers are returned exactly as the tool wrote them so the model cannot retype a number.

## Benchmarks (`data/benchmark`)
`unc_*`/`unc2_*`/`unc3_stress`: UNC data questions with answers computed from the data (dev/test splits).
`v2_*`: older mixed set (paper search included, optional). `v3_*`: 82 guardrail questions (other schools, injection, scope, safety, identity).
`v4_test`: 51 fresh guardrail questions written after the v3 fixes. The v3 fixes were written after seeing v3 failures, so v3 is not a clean test;
v4 was run once on first contact (88%) and then also used to improve the school-name rule.
`v5_test`: 54 harder fresh questions (lowercase school names, pro teams, non-English and base64 injection, odd phrasings), run once with no
rule changes: 90.7% (49/54). The 5 misses were then fixed, so v5 is also tuned on. UNC data accuracy after these changes: about 99%.
`unc4_team`: team analytics (first run 35.7%). `unc5_plays`: play-level questions (first run 94%).
Results are in `results/` (`eval_<tag>_<variant>.json`).

## Fine-tuning (done on Longleaf)
`scripts/make_sft_data.py` (v1) and `scripts/make_sft_data_v2.py` (v2, adds 298 train turns of refusal, scope and error cases) build supervised data from the real lookup code, with a leakage check against every benchmark and blind question.
`scripts/train_lora.py` trains a LoRA adapter (rank 16, 17.4M trainable parameters, 3 epochs) on the unpacked FP16 model on UNC Longleaf (`scripts/longleaf_sft.sbatch`, `scripts/longleaf_v2.sbatch`). `scripts/eval_hf.py` scores the FP16 base, adapter v1 and adapter v2, each as the full system and with the guardrails off (`--raw`): `results/hf_ablation.json`, `results/hf_ablation_v2.json`.

| FP16, 289 benchmark questions | Full system | Guardrails off |
|---|---|---|
| Base | 1.000 | 0.716 |
| + adapter v1 | 1.000 | 0.834 |
| + adapter v2 | 1.000 | 0.907 |

(task completion; Longleaf jobs 8392222 and 8392223.) On the blind set with guardrails off: base 0.772, v1 0.860, v2 0.912.

Result: with the full system, the adapter changes nothing (the rules already cover what it would learn), and the 2-bit model matches FP16 within 1-2 points. With the guardrails off, the adapter does help, mostly by learning to decline other-school, out-of-scope and injection questions, and v2 more than v1. Paired tests and caveats (templated data, v2 built after seeing the failures, FP16 only, no 2-bit re-quantization test) are in `results/STATS.md` and `docs/error_analysis.md`. The shipped model is the unmodified 2-bit base. Plan and open questions: `docs/finetune_plan.md`. FAQ for Q&A: `docs/faq.md`.

## Identity and memory
Who APOLLO is lives in `data/profile/apollo.json`; questions about APOLLO itself are answered from it, not by the model. Details: `docs/04_APOLLO_IDENTITY_AND_PERSONALITY.md`. `python -m apollo.cli chat` keeps follow-up context for the session and can save a default program and your own notes (see the doc); one-off `ask` remembers nothing.

## Command line
After one-time setup, just type `apollo` in a terminal: it starts the local model if needed, opens the chat, and stops the model when you quit (`apollo ask "..."`, `apollo web URL`, `apollo status`, `apollo stop` also work). The launcher is `bin/apollo` (setup links it into `~/.local/bin`) and uses `~/.apollo-venv`; set `APOLLO_ROOT` to point it at another copy of this folder.
```
PYTHONPATH=src python -m apollo.cli ask "UNC football 3rd and long success rate in 2024"
PYTHONPATH=src python -m apollo.cli chat         # interactive: follow-ups ("what about 2024?"), /default, /remember, /memory, /help
PYTHONPATH=src python -m apollo.cli web URL      # read-only: cleaned tables from an allow-listed school page
PYTHONPATH=src python scripts/area_check.py      # 60 fresh questions: UNC data, plays, security (needs the model server)
```

## Status
The data pipeline, tools, guardrails, security layer, team analytics, play-level engine and evaluation harness run. The fine-tuning experiment is
done and reported honestly (little effect). Results are on my own small benchmarks with a single run at temperature 0; treat them as indicative.
The 60-question area check was written first, failures were fixed, then 16 unseen questions were run: see `docs/review_notes.md`.

## Slides
`NODE_PATH=<node_modules with pptxgenjs> node scripts/build_deck.js`

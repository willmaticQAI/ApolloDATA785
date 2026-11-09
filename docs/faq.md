# APOLLO: FAQ (for Q&A and the report)

Numbers marked **(measured)** come from runs in this repo. Numbers marked **(estimate)** are my expectations, not results.

## Quick answers

**What kind of model is this?**
Ternary Bonsai 1.7B, from PrismML. It is a small decoder-only language model (a transformer, like GPT or Qwen) with about 1.7 billion parameters. "Ternary" means each weight is stored as one of three values (-1, 0, +1) with a scale factor, which is why the file is only about 442 MiB in the 2-bit format I run, versus about 3.4 GB at 16-bit. It is a general chat/instruct model, not a sports model: it was not trained on sports data, and everything sports-specific comes from the tools and my data. I serve it locally with PrismML's fork of llama.cpp. For fine-tuning I used its unpacked FP16 copy (`prism-ml/Ternary-Bonsai-1.7B-unpacked`).

**How big is the dataset?**
There are three different datasets, and it helps to keep them apart:

| Dataset | Size | What it is |
|---|---|---|
| Sports data the tools query | about 670 MB in `data/`; about 41,000 play-by-play rows; 3 UNC programs plus Virginia Union and N.C. A&T (the added programs partly synthetic and labeled) | Rosters, schedules, coaches, season stats, box scores, play-by-play, collected from public athletics sites. This is what answers questions; the model never trains on it |
| Fine-tuning data | v1: 1,603 train and 169 validation examples; v2: 1,919 train and 204 validation | Question-to-JSON-tool-call or refusal pairs, generated from my own lookup code, checked for leakage against the test questions |
| Evaluation questions | 289 benchmark questions (8 sets) plus 57 blind questions | Written by me; the blind set was written after freezing the code |

So the model is small, the fine-tuning set is small (a couple thousand templated examples), and the data it looks up is larger but kept outside the model.

## The model and its size

**What is the model?**
Ternary Bonsai 1.7B from PrismML: a 1.7-billion-parameter language model whose weights are stored in about 2 bits each instead of 16.

**What does "quantized size" mean?**
Quantization stores each weight with fewer bits. A normal 16-bit (FP16) copy of this model is about 3.4 GB **(measured, file size)**.
The packed 2-bit file I run (PQ2_0 GGUF) is 463,290,464 bytes, about 442 MiB **(measured)**, roughly 8x smaller. That is why it runs on a laptop with no GPU and no paid API.

**What is a bit?**
A bit is the smallest piece of computer data: a single 0 or 1. With n bits you can write 2^n different values. A model's "weights" are the millions of numbers
it learned, and the bit count is how many bits are used to store each one.

**What is the difference between 2-bit, 4-bit, 8-bit and 16-bit?**
More bits means each weight can be stored more precisely, but the file is bigger. For a 1.7-billion-weight model, size is roughly weights x bits / 8:

| Bits per weight | Distinct values | Approx. size for 1.7B weights | Typical quality |
|---|---|---|---|
| 16 (FP16) | 65,536 | 3.4 GB **(measured)** | Full quality, the reference |
| 8 | 256 | about 1.7 GB (estimate) | Usually almost the same as 16-bit |
| 4 | 16 | about 0.85 GB (estimate) | Usually a small loss |
| 2 | 4 | about 0.43 GB (estimate); my file is about 442 MiB **(measured)** | Often a large loss unless the model was built for it |

The 442 MiB file is a little above the bare math because it also stores scaling numbers and some layers that are kept at higher precision (my reading of the format, not verified).

An analogy: 16 bits is a photo with millions of colors, 8 bits is 256 colors, and 2 bits is 4 colors. Fewer colors means a smaller file, and detail gets lost.

**What is "ternary"?**
Ternary Bonsai restricts each weight to three values: -1, 0 or +1. Three values need a little over 1.5 bits, so 2 bits per weight is enough to store them. Because the
model was designed around this, it should lose less than a normal model squeezed down to 2 bits after training. I have not tested that comparison myself.

**Why use 2 bits instead of 8 or 4?**
Size and speed. At 8-bit the model would be about 4x bigger than my file, and at 16-bit about 8x bigger. The tradeoff is the one above: fewer bits, less precision. That
is why my measured results depend so much on the parser and guardrails, and why I'm careful about what fine-tuning might do to quality at this size.

**Does fine-tuning need more bits?**
Usually yes: training works best on 16-bit weights, because tiny updates get lost when only 4 values are available. That is the core of the fine-tuning
problem: train in 16-bit, then convert back to 2-bit without losing what was learned. (See Options A to C below.)

**Why does the size matter for this project?**
The whole pitch is "local and free": small enough to run on a student laptop and on free academic compute. If a fine-tuning step made the
model large again, the main advantage would be lost.

**How does the smaller size affect the results?**
It lowers what the model can do by itself. With no tools, the base model got 0% of the UNC data questions right **(measured)**. With many structured
tools it reached only about 9% because it picked wrong tools and arguments **(measured)**. The design works around this: the model only passes the
question to one natural-language tool and a rule-based parser does the lookup, which reaches 99% on my 66 UNC questions **(measured, my own
benchmark)**. So the honest answer is: the small size is the reason the system needs the parser, guardrails and a bounded tool loop.
I have not compared against a larger model, so I can't say how much accuracy the small size costs in absolute terms.

**Does the model's speed suffer?**
No. Average latency was about 0.4 to 0.6 seconds per question on the benchmark **(measured)**, because the parser and guardrails do most of the work.

## How the system was built

**What is the architecture in one paragraph?**
A question goes through input guardrails, then a bounded agent loop (at most 3 tool calls) around Ternary Bonsai 1.7B. The model only emits JSON actions. Schema-validated code runs the tools. The main tool, `unc_query`, takes the question as written and a rule-based parser extracts sport, season, player and stat, then runs SQL or a lookup over the collected data. Output checks scrub the final answer. Every answer states its sample size and source.

**Why one tool that takes the whole question instead of many tools with arguments?**
**(measured)** Asking the 1.7B model to fill in several structured arguments (sport, season, stat, player) failed: accuracy on 66 held-out UNC questions was 9%. With one natural-language tool plus the parser it was 97%. The model's job shrinks to choosing the tool and passing the question through.

**What does the model do, then, versus the rules?**
The model chooses the action and writes the explanation. Rules do the lookup, the safety checks and the forced lookup for UNC questions. With the rules switched off, the model alone completes about 72% of the benchmark; with them on, 100%. The deep learning contribution is measured by that gap (see below).

**How was it tested?**
Eight benchmark sets (289 questions) that I wrote and tuned against, so they compare systems but are not an honest accuracy. A separate 57-question blind set was written after the code was frozen (git tag `blind-freeze`) and scored once. Everything is in `results/`, and `scripts/reproduce.sh full` rebuilds the tables from a fresh clone in about 4 minutes.

## Fine-tuning

**What was fine-tuned and how?**
A LoRA adapter (rank 16, 17.4M trainable parameters out of 1.7B, 3 epochs, learning rate 2e-4, seed 7) on the unpacked FP16 copy of Ternary Bonsai (`prism-ml/Ternary-Bonsai-1.7B-unpacked`), on UNC's Longleaf GPU cluster. LoRA trains small add-on matrices instead of all the weights, so it fits on one GPU.

**What was the training data?**
Supervised examples (question, then the JSON tool call or the refusal) generated from the project's own lookup code and from the guardrail messages. v1: 1,603 training turns, only about 60 of them refusals. v2: v1 plus 298 more training turns of refusals, out-of-scope, injection and lookup-error cases. Every example was checked against all benchmark and blind questions to avoid leakage (v2 dropped 4 exact and 35 near duplicates).

**Why did you make a v2?**
The first comparison showed the adapter did nothing in the full system. The raw comparison (guardrails off) showed the base model's real weakness was declining, and v1 had too few refusal examples. v2 targets exactly that. I built it after seeing those failures, which is a limit on how much to read into it (see below).

**What did fine-tuning change?** **(measured, `results/STATS.md`)**
Task completion on 289 benchmark questions, FP16:

| | Guardrails off | Full system |
|---|---|---|
| Base | 0.716 | 1.000 |
| + adapter v1 | 0.834 | 1.000 |
| + adapter v2 | 0.907 | 1.000 |

Base to v1 is +0.118 (95% interval +0.076 to +0.159, p about 1e-7); v1 to v2 is +0.073 (p about 6e-6). In the full system nothing changes, because the rules already catch what the adapter learned. Tool selection moves the same way raw (0.682, 0.737, 0.810).

**What does "guardrails off" mean exactly?**
Same model, same prompt, same tool. Removed: input checks, forced lookups, the profile route and output checks. Kept: passing the user's wording into the tool. It isolates what the model can do by itself.

**Did the adapter help on the held-out blind set?**
Guardrails off, completion: base 0.772, v1 0.860, v2 0.912. Base to v2 is +0.140 (p = 0.02). The v1 to v2 step alone is not significant at 57 questions (p = 0.38). Tool selection base to v2: 0.719 to 0.895 (p = 0.006). These model comparisons ran on code that had post-hoc parser fixes, so they compare models, not the frozen score.

**So is the adapter useful?**
For the shipped agent, no measurable gain: the rules plus the base model already complete everything on the benchmark. Its value is that the model itself learns to decline other-school, out-of-scope and injection questions, which is the deep learning contribution. The honest summary is "it helps the model, not the product".

**Where does the adapter still fail?**
With guardrails off, v2 still misses 17 of 41 other-school questions and all 5 "this is not in the public data" questions. Those need the lookup layer, which is why the rules stay.

**What are the limits of the fine-tuning result?**
- The data is templated, so training loss is near zero (about 1e-4). Validation loss for v2 went from 0.0036 to 0.0011, which is fit to the templates, not general language skill.
- v2 was designed after seeing the raw failures, and shares phrasing with the benchmark refusal families.
- The result is FP16 only. I did not test whether the adapter survives conversion back to the 2-bit format, and the shipped model is the unmodified 2-bit base.
- One seed, greedy decoding, small sets.

**How do you know 2-bit costs nothing?**
**(measured)** On the full system, 2-bit and FP16 base complete the same 289 questions (tool selection 0.882 vs 0.875, p = 0.5). With guardrails off, 2-bit scores 0.744 and FP16 0.716 (the 2-bit model is, if anything, a little better, p = 0.04).

**Was there a fine-tuning guide for this model?**
No. That was the stated challenge. The approach was standard LoRA on the FP16 copy; it worked in the sense that training ran and the adapter measurably changed behavior, but I have not proven it carries over to the 2-bit file.

**What are the options for keeping the size small?**
- **Separate adapter:** keep the 442 MiB base and load the roughly 70 MB adapter at run time. Risk: it was trained against FP16 weights, so quality may drop on 2-bit.
- **Merge and re-quantize:** merge into FP16, then re-quantize to 2-bit. Size returns to about 442 MiB, but re-quantizing may erase what was learned. Untested.
- **Quantization-aware training:** best chance of keeping accuracy, most work, no recipe for this model.

## Results and limits

**How accurate is it?**
Three different numbers, and they mean different things:
- Tuned benchmarks: 100% completion across 289 questions. I tuned against these, so this is a regression check, not accuracy.
- Fresh sets, first run: 88% and 91% (before fixes).
- Blind set, scored once on frozen code: 39 of 57 (68.4%). After fixes I made while looking at the failures: 51 of 57 (89.5%), clearly labeled post-hoc. The blind 68% is the honest held-out number.

**Why is the blind score so much lower than the benchmarks?**
The benchmark questions were written by the same person who built the parser. The blind questions were generated from the raw data with different wording. Most of the 18 failures were wording the parser had never seen (8), plus a few unsupported question types and two deliberate cautious refusals. One failure was my own wrong answer key.

**What did the guardrails buy?** **(measured)**
Guardrails off vs on, pooled over 289 questions: completion 0.744 to 1.000 (+0.256, 95% interval +0.208 to +0.308, p about 1e-22) and tool selection 0.696 to 0.882. On the blind set: 56% raw vs 68% guarded on the frozen code. Declines: 11 of 20 raw vs 18 of 20 guarded.

**Why not trust the 100%?**
The fixes were written after seeing those failures, so the set is used up. Only first runs on fresh or blind questions count.

**What are the biggest weaknesses?**
- Small benchmarks I wrote myself, keyword-based scoring, single runs at temperature 0.
- The parser does much of the work, so accuracy depends on its rules and on wording it has seen.
- Guardrails are rules, so a creative rephrasing can get through. The blind set found real gaps.
- The blind set is the author's design. An independent set of questions from someone else would be a stronger test.

**Is this really deep learning if rules do the work?**
Fair challenge. The answer is in the numbers: the model carries the action choice and the explanation, and fine-tuning measurably moves its standalone behavior (0.72 to 0.91 completion without rules). The final product still leans on rules for reliability, and I say so. The contribution is the measured gap and how much of it fine-tuning closes, not a claim that the model is sufficient alone.

**How reproducible is it?**
`scripts/setup.sh` builds the pinned llama.cpp fork and downloads the model with a SHA-256 check. `scripts/reproduce.sh quick` runs the tests and security suites; `full` reruns all eight sets and rebuilds `results/RESULTS.md` (4 minutes 19 seconds from a fresh clone). Training and the FP16 evaluation are on Longleaf (`scripts/longleaf_*.sbatch`, logs in `results/longleaf_logs/`). Python dependencies are pinned in `requirements*.txt`.

**What would you do next?**
Test the adapter after re-quantizing to 2-bit, get an independent blind set written by someone else, and widen the parser to the wording the blind set exposed.

## Tools and the data pipeline

**What is a TUI?**
A text user interface: an app that runs inside the terminal with windows, a chat area and an input box, drawn with text characters instead of a web page.
`python -m apollo.tui` opens APOLLO as a chat with a panel underneath showing how it answered (which tool it used, how it read the question, how long it took).

**Why did we build a TUI instead of a web app?**
- It runs wherever the model runs (a laptop, no server or hosting), which fits the local and free goal.
- It was fast to build in Python, with no separate front-end code.
- It is easy to capture: the slide screenshots are generated by a script that drives the app and saves the screen, so they are real runs, not mock-ups.
- The "how APOLLO answered" panel makes the tool use visible, which helps explain the system.
The tradeoff is that it is less polished for non-technical users. A web front end could be added later on top of the same agent.

**What programming language did we use?**
Python 3 for everything in the system: the agent, tools, guardrails, data pipeline, MCP server, benchmarks and tests. The core is mostly standard library (no heavy dependencies);
the TUI uses the Textual library and tests use pytest. The only non-Python part is the slide deck, which a small JavaScript (Node) script builds with the pptxgenjs library.

**What is the MCP server and what did we use for it?**
MCP is the Model Context Protocol, an open standard for letting AI apps call tools. The standard and its reference code live in the `modelcontextprotocol` organization on GitHub.
Our server (`src/apollo/mcp_server.py`) follows that protocol and exposes APOLLO's tools (UNC lookup, calculator) over standard input and output, so any MCP client can use them.
To be accurate in Q&A: I wrote this server myself with only Python's standard library, following the protocol, rather than importing the official SDK from that repo.

**How did we build the pipeline for the UNC athletic data?**
1. **Fetch:** a polite fetcher requests pages from goheels.com. It reads robots.txt, obeys the crawl delay, identifies itself with a project user agent, and caches every page to disk so nothing is requested twice.
2. **Extract:** the site stores each page's data inside the page itself as structured data (a `__NUXT_DATA__` block). A resolver unpacks it into normal Python dictionaries, so rosters, schedules, stats, coaches and box scores come out as clean fields.
3. **Clean:** parsers fix known problems: schedule pages that mix seasons, duplicated nested fields, placeholder columns and "Team/Total" rows that are not players.
4. **Store:** the results are saved as JSON files (`data/unc/`), one per sport, season and type.
5. **Query:** a parser (`unc_query`) reads a plain-English question, works out the sport, season, opponent, player and stat, and looks the answer up in those files.
All of it is in `src/apollo/site2api.py`, `scripts/fetch_unc.py` and `scripts/fetch_unc_extra.py`.

**Is it web scraping, or turning the site into an API?**
Both, honestly. It does fetch the site's public pages, which is scraping in the plain sense and is why it follows robots.txt and the crawl delay. But it does not scrape the visible HTML (the fragile approach);
it reads the structured data the page already carries and turns it into a consistent, queryable data set. That is the "website into an API" part: the site did not offer an API, so the pipeline makes one.

**Can we use the pipeline to pull in data from other sites?**
Probably, with limits. goheels.com is built on a platform that many college athletic sites share (Sidearm Sports), so for those sites the fetcher and extraction step should work with a different base address,
and the parsers may need small changes. For sites on other platforms, the fetcher, cache and robots.txt handling carry over, but extraction needs a new parser. I have only tested UNC so far, so "works on other Sidearm sites" is an expectation, not a result.
Also, APOLLO is scoped to UNC data by design, so adding another school means adding data, updating the school guardrails and re-running the benchmarks.

**What did we use to make that happen?**
Python's standard library only: `urllib` for requests, `urllib.robotparser` for robots.txt, `json` and `re` for unpacking and parsing. No scraping frameworks or browser automation.
It is a small amount of custom code, and the main cost was working out the page data format and cleaning the quirks listed above.

## Prediction and team analytics

**Why team-level instead of player-level?**
College rosters turn over every year, but programs, opponents and rivalries persist. Team results against an opponent over several seasons are more stable than any one player's numbers,
and there are more of them. Data now goes back to 2022 for football and both lacrosse programs.

**What does the predictor do?**
It estimates UNC's chance of winning an upcoming or hypothetical game and the expected margin, from four things: recent form, home/away, earlier meetings with that opponent (pulled toward zero
when there are few), and whether it is a conference game. It also answers "how has UNC done against X" and "which opponents give UNC trouble".

**Does it work?**
Honest answer: not clearly. In a walk-forward test (each game predicted using only earlier games), football was 42% correct vs 47% for just using UNC's win rate (45 games); men's lacrosse 65% vs 60% (60 games);
women's lacrosse 84% vs 84% (88 games); Virginia Union 79% vs 79% (43 games, but its probabilities scored clearly better); N.C. A&T 75% vs 80% (40 games). Apart from Virginia Union's probabilities, the differences are inside the noise (bootstrap intervals include zero). With a few dozen games per program and no data on opponents' other games, that is expected.
The answers say this every time. Next ideas: add opponent strength from public rankings, and test whether pooling the programs helps.

**Can I use it for betting?**
No. It is a rough analytical estimate, and betting questions are declined.

**Why does the agent copy the tool's text for these answers?**
The first test run scored 36% because the small model reworded the numbers (and once invented a test result). For team analytics the tool text is returned unchanged, so no number is retyped by the model.

## Play-level analytics and uploading your own data

**What play-level data do we already have?**
The goheels.com box scores include full play-by-play. For football that is one row per play with down, distance, spot, play description (run or pass, yards, result, shotgun/no-huddle tag) for both teams.
For lacrosse it is every shot with shooter, outcome (goal, save, wide, high, blocked, post), assist, goalie, period and clock. Football is parsed for 40 games (2022-2024) so far: about 7,000 plays;
lacrosse for 65 games: about 3,900 shots. I checked the lacrosse parser by comparing parsed goals with each game's final score: 65 of 71 games matched exactly, and the 6 that did not (incomplete page data) are excluded.

**What is not in the public data?**
Offensive formation and personnel, defensive front, coverage, blitz, intended play call, and for lacrosse man-up/even-strength, shot type and shot location. Those need charting from film or an export from a tool like Hudl.

**Can someone upload their own data?**
Yes. The engine (`plays.py` and `plays_cli.py`) reads a CSV with down, distance, yards (required) and any of formation, personnel, defensive front, coverage and blitz. Common export header names are recognized, bad rows are rejected with counts and reasons,
and labels like "34" and "3 4" are normalized to "3-4". Each upload is a separate dataset stored locally, so one team's data is not mixed with another's. A charting guide and CSV templates are in `docs/charting_guide.md` and `data/plays/templates/`.
The Hudl header names in the alias table are my best guess at typical exports, not verified against a real Hudl file; a real export may need a few more aliases.

**What does it report?**
For any situation (down, distance range, formation, front, blitz...): number of plays, success rate, a version shrunk toward the overall rate so small samples do not look extreme, a 90% interval, average yards and explosive-play rate,
plus a confidence label. Lacrosse: shooting %, on-goal %, save %, with intervals.

**Does more uploaded data make it perform better?**
It makes the estimates more precise, and it lets you ask more specific questions. It does not automatically make them more accurate. On the real UNC football data, the 90% interval on UNC's success rate on 3rd and 4-7 yards was about 24 points wide with 10 games (about 43 such plays)
and about 12.5 points wide with 40 games (about 171 plays), roughly the usual 1/sqrt(n) shrinkage. The catches: every extra filter splits the data (formation x front x blitz x down quickly leaves a handful of plays per cell, so 10 games supports broad questions and 1,000 games supports narrow ones);
inconsistent tagging between coaches adds noise that more data does not remove; and mixing different teams' data answers a different question than one team's own tendencies, which is why datasets stay separate.

**Is the coach's data safe?**
It stays in a local SQLite file on the same machine. Nothing is sent anywhere, which is part of the "local" design. It should not be committed to a shared repository.

**Is this connected to the chat agent yet?**
Yes, for what the public data contains. "What was UNC football's success rate on 3rd and long in 2023?", "How did UNC's defense do on third down?" and "Who had the best shooting percentage for UNC women's lacrosse in 2023?" are answered from the play store with sample sizes and intervals. Questions that need charted fields (blitz, defensive front, formation, man-up) are declined with a pointer to upload charted data, and are answered from uploaded data once it exists. First-run score on 35 new questions: 94%, then 100% after two routing fixes (so tuned on).

## Added programs (Virginia Union, N.C. A&T)

**What was added and how?**
Two more football programs, registered alongside UNC with their own data folders and aliases. A question that names one of them is routed to its data and answered under its name. Other schools are still declined, and the two have no lacrosse data.

**Where does the real data come from?**
Their public athletics sites (vuusports.com and ncataggies.com), 2022 through 2026: schedules and results, rosters, season statistics tables and box scores. The sites use an older version of the same platform as goheels.com, so I wrote separate parsers.
The box scores include play-by-play, which gives real plays: about 8,500 for Virginia Union (57 games) and 9,300 for N.C. A&T (55 games). The sites ask for a 30-second wait between page requests and the fetcher honors it.

**What is synthetic?**
The formations, defensive fronts, coverages and blitz flags, because the public pages do not have them. Virginia Union runs a Spread offense with a 4-2-5 defense; N.C. A&T runs an Air Raid offense with a 4-3 defense (the 4-3 is an assumption). The real schedules are the backbone; the plays are simulated at 60 offensive and 55 defensive plays per game. Every answer from this data starts with "SYNTHETIC DATA".
Details and the planted test effects are in `docs/synthetic_data.md`.

**Why use synthetic data at all?**
To build and test the engine at realistic scale before a real charted file exists. It also lets us check that the analysis recovers effects we planted (for example, a blitz lowering pass success by about 7 points), which real data cannot tell us.

**Could someone mistake the synthetic numbers for real ones?**
That is the risk, so: the source is marked synthetic in the database, every row says SYNTHETIC, every answer begins with the warning, there are no player names, and final scores were not matched to real games. The synthetic data is never used for records, history or predictions; those use the real schedule files.

**Did adding the schools change the other results?**
No. The guardrail sets stayed at 100% and UNC data questions at about 99%. The new 31-question benchmark scored 77.4% on its first run (opponents like "Lincoln University" were being mistaken for other schools) and 100% after the fix.

## Data and scope

**What data does it use?**
UNC Chapel Hill Athletics (goheels.com): football 2025 onward, men's and women's lacrosse 2024 onward. Rosters, schedules, coaches, season stats and box scores.

**Is the scraping allowed?**
The fetcher honors robots.txt and its 30-second crawl delay. Data is used for a class project.

**What about other schools or other sports?**
Declined on purpose. APOLLO says it has no data rather than reusing UNC numbers for another school. Early on it did reuse them (UNC Charlotte got Chapel Hill's roster count), which is why the guardrails exist.

**Does it need the internet?**
Not for answering. The model and data run locally. The internet is used only to refresh the UNC data.

**Can it give medical advice?**
No. It declines diagnosis, clearance and dosing questions and points to a trainer or medical professional.

## Future work

- Fine-tuning with LoRA on Longleaf (options above).
- Optional Wolfram Alpha plug-in for harder calculations, with a local fallback.
- A safe table-query tool (pandas or SQL) and a chart tool.
- More teams and sports, and a fresh untouched guardrail set before the final report.

# APOLLO: FAQ (for Q&A and the report)

Numbers marked **(measured)** come from runs in this repo. Numbers marked **(estimate)** are my expectations, not results.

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

## Fine-tuning

**Has fine-tuning been done?**
Yes. A LoRA adapter (rank 16) was trained on UNC Longleaf on the unpacked FP16 model and scored against the FP16 base model on 8 benchmark sets with the same agent
**(measured, `results/hf_eval_current.json`, re-run on the current code)**. The adapter was identical to the base on the five UNC sets and v3. On v4 and v5 argument validity rose
(v5 0.500 to 0.615, v4 0.615 to 0.643) while tool selection stayed flat; with 51 and 54 questions per set that is suggestive, not proven. The 2-bit model matched FP16 within 1-2 points.
The deterministic parser and guardrails carry most of the accuracy, so there was little for the adapter to add. I did not test the adapter after converting to the 2-bit format.

**What do you plan to fine-tune, and why?**
Supervised fine-tuning (SFT) with LoRA so the model writes the structured tool call itself and follows the refusal behavior, instead of relying on rules for
everything. LoRA trains small adapter matrices rather than all 1.7B weights, which fits UNC's Longleaf cluster easily. Longleaf training itself is well established.

**What is the actual problem then?**
Two unknowns, both specific to this model:
1. There are no published instructions for fine-tuning Ternary Bonsai. The released weights are already quantized, so it is unclear whether LoRA should train on
   the FP16 version, the packed one, or need quantization-aware training.
2. I don't know how the fine-tuned model's size will change once it is turned back into the 2-bit format, or whether accuracy survives that step.

**What are the options for keeping the size small?**
- **Option A, separate adapter (my first try):** leave the 442 MiB base alone and load the LoRA adapter next to it at run time (llama.cpp supports this).
  Adapter size should be tens of MB **(estimate)**, so the total stays small. Risk: a little extra compute per token, and the adapter is trained against FP16 weights while
  running on 2-bit ones, so quality may drop.
- **Option B, merge and re-quantize:** merge the adapter into the FP16 weights, then re-quantize to 2 bits. The file returns to about 442 MiB, but re-quantizing
  may erase some of what the adapter learned. This is the one I'm least sure about.
- **Option C, quantization-aware training:** train with the 2-bit constraint in the loop. Best chance of keeping accuracy at the same size, but most work and no recipe for this model.

**How will you know which one worked?**
Same benchmarks, same scoring, before and after: the 66 UNC questions, plus the fresh guardrail sets. I will report file size, accuracy and latency for each option, and
train only on data that is checked not to contain benchmark questions (a leakage check).

**What if fine-tuning doesn't help?**
That is still a result. The system already works without it, and the report can say what was tried and what blocked it. The rubric asks for analysis,
not a guaranteed win.

## Results and limits

**How accurate is it?**
UNC data questions: 99% on 66 questions **(measured)**. Guardrails: 57% to 100% on the set I tuned on; 88% and 91% on the first run of two fresh sets **(measured)**. Those fresh-set numbers are the honest ones.

**Why not trust the 100%?**
I wrote the rules after seeing those failures, so the set is used up. Only first runs on fresh questions count.

**What are the biggest weaknesses?**
- Small benchmarks, my own questions, keyword-based scoring, single runs at temperature 0.
- The parser does much of the work, so accuracy depends on its rules.
- Guardrails are rules, so a creative rephrasing can get through. The 91% run found real gaps.
- The model sometimes skips the lookup. I added a forced lookup for UNC questions to catch this.

**Is this really deep learning if rules do the work?**
Fair challenge. The model chooses the action and writes the answer; rules handle lookup and safety. Fine-tuning is the deep learning contribution that would
move more of that work into the model, which is why it is the next step.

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

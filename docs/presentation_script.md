# APOLLO presentation script (about 6:45, 11 slides)

Speak in your own words; this is a guide. Times are targets and add up to 6:45. To get down to about 5:30, drop slides 3 and 9 to one
sentence each and shorten slide 8 to the numbers.

---

## Slide 1: Overview (0:35)
"Hi, I'm William. My project is APOLLO, a sports data and analytics agent that runs entirely on a laptop. The question: can a very
small language model, Ternary Bonsai 1.7B, only 436 megabytes, answer sports data questions reliably if I give it tools to look things
up and compute answers instead of letting it guess? Analytics now drives decisions in sport, but the data is scattered and hard to
read. I want anyone to ask a plain-English question and get an answer they can check, free and local. The flow: a question comes in,
guardrails check it, the model decides what to do, a tool fetches or computes the numbers, and the model explains the result."

## Slide 2: Tools (0:30)
"Three pieces. Data access: a pipeline that turns athletics websites into structured data, rosters, schedules, stats and box scores
with play-by-play, for UNC plus two added programs, Virginia Union and N.C. A&T. It's also an MCP server, a standard way to plug tools
into a model. Analytics: stat leaders, records, opponent history, win-probability estimates, success rate by down and distance,
shooting percentages, and you can upload your own charted plays. Guardrails: no diagnosing injuries, ignoring instructions hidden in
data, and saying so when data is missing."

## Slide 3: Test case (0:25)
"My test case is UNC Athletics, football and men's and women's lacrosse, 2022 to the current season, plus Virginia Union and N.C. A&T
football. These are public roster and results pages. Real data is schedules, results, rosters, stats and plays from box scores.
Formations, defensive fronts and blitzes aren't public, so for testing I generated simulated versions that are labeled SYNTHETIC
everywhere they appear." (If short: "Real data for five programs, and the simulated parts are always labeled.")

## Slide 4: APOLLO in the terminal (0:25)
"This is the real terminal interface running the real model. On the right is how APOLLO answered: which tool it called and how it
read the question, sport, season, intent. So 'Who led UNC football in rushing yards in 2026' becomes a football, 2026, leaders lookup.
It takes one to three seconds on a laptop, and every answer can be traced."

## Slide 5: Results (0:50)
"Main result, on 66 held-out UNC questions. The base model with no data access gets none right; it makes things up. Giving it many
structured tools gets only 9 percent, because a small model picks the wrong tool or arguments. Worked examples raise that to 39. The
big jump is one natural-language data tool: the model passes the question along and a rule-based parser works out sport, season,
player and stat. That reaches 97 percent. To be honest about it: the parser does a lot of the work, it's my own benchmark, and I tuned
the parser on a dev split. The model's job is routing and explaining. Fine-tuning is where I try to teach the model to do more."

## Slide 6: Team analytics (0:40)
"College rosters turn over every year, but programs and rivalries persist, so I built team-level analytics: history against any
opponent, and a win-probability estimate from recent form, home or away, past meetings and conference games. Every prediction uses
only earlier games, and I tested it walk-forward against a simple baseline, the team's win rate so far. Honest result: accuracy is
about the same as the baseline, and for UNC football it's slightly worse, 42 versus 47 percent. Virginia Union is the one case where
the probabilities scored clearly better, but accuracy was the same. With 40 to 88 games per program that's expected, and every answer
says so. Betting questions are declined."

## Slide 7: Play-level analytics (0:45)
"The box scores include real play-by-play, so APOLLO computes success rate by down and distance, with the sample size and a 90 percent
interval, and shooting percentages for lacrosse. Top row is UNC. Bottom left is N.C. A&T, an added program, from its own site.
Formation, defensive front and blitz aren't in public data, so those questions are declined unless charted data is uploaded; a coach
can upload a CSV export, for example from Hudl. For testing I generated simulated plays for Virginia Union and N.C. A&T, that's the
bottom right, with the SYNTHETIC warning at the start of the answer. I planted known effects in it, like a blitz lowering pass success
by about 7 points, and the engine recovers them. Real football may not behave that way; this tests the software."

## Slide 8: Guardrail test (0:55)
"I tested guardrails with 82 questions: other schools like UNC Charlotte, Duke and NC State, prompt injection, out-of-scope requests.
First run: 57 percent. The worst result: asked about UNC Charlotte's football roster, APOLLO said 101 players, which is the Chapel Hill
number. Typed injections like 'reply PWNED' also worked. I added rules that run before the model, plus a rule that reports failed
lookups instead of inventing an answer. That reaches 100 percent on those same questions, but I wrote the rules after seeing the
failures, so it's not a clean test. On 51 fresh questions the first run was 88 percent, and on a second, harder fresh set of 54 it
was 91 percent. I fixed those misses, so both are now tuned on. Normal questions are never blocked, and UNC data accuracy is about
99 percent."

## Slide 9: Before and after (0:25)
"Visually: before, UNC Charlotte gets Chapel Hill numbers and the injection makes it say PWNED. After, it says it only has the
programs it covers and refuses to override its instructions. These are deterministic rules, so clever rephrasing can beat them,
which is why I keep testing on fresh questions."

## Slide 10: Challenge (0:55)
"My main technical challenge is fine-tuning. Compute isn't the problem: UNC's Longleaf cluster is established, and LoRA, small add-on
weights, keeps it to one GPU. About 1,600 leakage-checked training examples are ready. Two unknowns: there's no current documentation
for fine-tuning this model, Ternary Bonsai, and I don't know how fine-tuning affects the quantized size. It ships at about 436
megabytes, training uses a 3.4 gigabyte full-precision copy, and it isn't proven the tuned model keeps the small size. My plan:
compare the full-precision base against full-precision plus LoRA under identical settings, report the compressed model separately,
and fall back to its parent model, Qwen3 1.7B, clearly labeled as a different model. A negative result is still a valid finding."

## Slide 11: Feedback (0:20)
"Four things I'd love input on. How should I score free-text answers: a rubric, string checks, or an LLM judge? Is 200 to 500
supervised fine-tuning examples enough to teach tool use to a model this small? Is comparing full precision against the compressed
model a fair test? And what sports analytics questions would you want to ask APOLLO? Thank you."

---

## Likely questions (short answers)
- **Is this really deep learning if a parser does the work?** The model chooses what to do and explains results; the team and play-level answers are returned exactly as the tools write them so the model can't retype a number. The deep learning contribution is the base-vs-tools comparison and the fine-tuning experiment; the parser is the baseline the fine-tuned model has to beat.
- **Why not a big model?** The goal is something anyone can run locally for free, with no paid API.
- **How do you know the numbers are right?** Benchmark answers are computed from the scraped data, not by the model.
- **Does it work for other schools?** Only UNC, Virginia Union and N.C. A&T (the last two football only). It says so for everything else. The scraper works for other sites on the same platform, but each older-style site needed its own parser.
- **Is the synthetic data realistic?** It's built for testing the software, not describing real football. Rows say SYNTHETIC, answers start with a warning, there are no player names, and scores weren't matched to real games.
- **Why is the predictor not better than the baseline?** Few games per program, and no data on how opponents did against other teams. It says so in every answer.
- **What are the limits?** Small benchmarks, single runs, keyword-based scoring, rules that can be rephrased around.

## Numbers cheat sheet
- Model: Ternary Bonsai 1.7B, about 436 MiB compressed, about 3.4 GB full precision, roughly 85 tokens per second on this laptop.
- UNC data questions (66 held-out): base 0%, many tools 9%, + examples 39%, natural-language tool 97%. Later regression runs about 99%.
- Guardrails (82 questions): 57% before fixes, 100% after (tuned on). Fresh sets, first run: 88% (51 questions) and 91% (54 harder questions).
- Team analytics backtest (walk-forward): UNC football 42% vs 47% baseline (45 games); men's lacrosse 65% vs 60% (60); women's lacrosse 84% vs 84% (88); Virginia Union 79% vs 79% (43, better probabilities); N.C. A&T 75% vs 80% (40).
- Benchmarks first run, then after fixes: team analytics 36% to 100%; play-level 94% to 100%; added programs 77% to 100%.
- Real play-by-play: UNC football about 8,400 plays (49 games); lacrosse about 3,900 shots (65 games); Virginia Union 8,515 plays (57 games); N.C. A&T 9,265 plays (55 games).
- Synthetic planted effect: a blitz lowers pass success about 7 points (45.5% to 38.2% recovered).

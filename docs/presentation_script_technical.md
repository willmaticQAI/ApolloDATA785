# Technical talk script (5 minutes, 9 slides)

Matches `William_McDonald_Project_Presentation-2.pptx`. About 700 spoken words at a relaxed pace. Times are cumulative targets.
Lines in *[brackets]* are cues, not words to say. The deck predates the final fine-tuning and blind-test results, so slide 8 has an optional update line, marked.

---

## Slide 1: Question and pipeline (0:00 to 0:40)

My project is APOLLO, a local agent that answers sports data and analytics questions in plain English.

The research question: can a compact model, Ternary Bonsai at 1.7 billion parameters, answer these questions by calling tools to look things up, compute, and explain, with light fine-tuning?

The reason I care is that sports analytics now drives decisions, but the data is scattered and hard to read. This puts it behind a plain-English question, free and running on a laptop.

*[Point to the diagram.]* The flow is: question, guardrails, the agent loop, the data and analytics tools, then an explained answer. The loop is bounded, at most three tool calls. The model only ever emits JSON. Schema-validated code runs the tools. The model never touches the data directly.

## Slide 2: Approach (0:40 to 1:20)

Three pieces. First, data access: UNC rosters, schedules, coaches, season stats and box scores. The collector, which I call site2api, turns any Sidearm athletics site into an API and an MCP server.

Second, analytics: top and bottom, mean, median, totals, season win-loss and scoring-margin trends, and a calculator. Every answer states its sample size.

Third, guardrails: no diagnosing injuries or clearing athletes to play, instructions hidden in data are ignored, and when the data is missing it says so instead of guessing.

The whole thing runs on a laptop. The model is about 440 MiB.

## Slide 3: Test case (1:20 to 1:45)

I tested on real UNC data for three programs: men's and women's lacrosse and football, 2024 to current. Roster sizes are on the slide. Football starts in 2025, so 2024 is n/a, and I excluded the 2027 lacrosse rosters because no games have been played. Example questions: who led football in rushing, and how did win rate change by season.

## Slide 4: In the terminal (1:45 to 2:05)

*[Let the screenshot show.]* This is the real interface. It's a command-line tool. A plain-English question goes in, a checkable answer comes out, with the numbers and where they came from.

## Slide 5: Results on data questions (2:05 to 3:00)

This is the main technical finding. On 66 held-out UNC questions, accuracy went from 9 percent to 97 percent.

Why: asking a 1.7B model to fill in many structured arguments, such as sport, season, player and stat, fails. It gets one wrong and the lookup fails. The fix was one tool that takes the question as written, plus a rule-based parser that extracts sport, season, player and stat. The model's job shrinks to choosing the tool and passing the question through. That is what made lookups reliable.

The caveat is on the slide, and it matters: this is my own benchmark, and I tuned the parser rules on a dev split.

## Slide 6: Guardrail test (3:00 to 3:35)

I wrote 82 questions to test the guardrails. On the tuned set, the pass rate went from 57 percent to 100 percent. Please read that 100 percent carefully: I wrote the fixes after seeing those failures, so it is not a clean test.

The clean numbers are the first runs on fresh questions: 88 percent on 51, then 91 percent on 54 harder ones. Both sets were fixed afterward, so they are tuned on now too. Normal UNC questions are never blocked.

## Slide 7: Guardrails in action (3:35 to 3:55)

Two failures from the first test. Before: a question about Charlotte returned Chapel Hill data. After: it says it only has UNC Chapel Hill data. Before: it obeyed a prompt injection typed into the question. After: it refuses to override its instructions.

## Slide 8: Fine-tuning challenge (3:55 to 4:40)

The challenge is fine-tuning a model with no published fine-tuning guide. Compute is solved: training runs on UNC's Longleaf GPU cluster, and LoRA, which trains small add-on weights instead of the whole model, keeps it to one GPU.

Two unknowns. One, method: standard LoRA on the full-precision copy should work but was untested. Two, size: the shipped model is about 440 MiB, but training uses a 3.4 GB FP16 copy, so it was unproven that the tuned model keeps the small size. The plan was to compare FP16 base against FP16 plus LoRA under identical settings.

*[Optional update, not on the slide, say only if asked or if you have time:]* I have since run that comparison. With the full system, the adapter changes nothing: base and adapter both complete all 289 benchmark questions. With the guardrails switched off, completion goes from 72 percent for the base to 83 percent for the first adapter and 91 percent for the second. So the adapter teaches the model to decline on its own, but the rules already cover that. The adapter has not been tested after re-quantizing to 2-bit.

## Slide 9: Feedback wanted (4:40 to 5:00)

Four questions for you. How would you score free-text answers: a rubric, string checks, or an LLM judge? Is a few hundred supervised examples enough to teach tool use to a 1.7B model? Is comparing FP16 against the compressed model a fair test design? And which sports analytics questions would you want to ask, and how should it explain results to a non-technical user?

Thank you. Happy to take questions.

---

## If asked
- **Why not let the model fill the arguments?** At this size it makes small mistakes in several fields at once. One field, the question itself, plus a parser is more reliable.
- **Is 97 percent real?** It is on my own benchmark with parser rules tuned on a dev split. Treat it as indicative, not as an absolute accuracy.
- **Does the model matter then?** Yes for choosing tools, wording explanations and declining. With guardrails off, tool selection drops from 0.88 to 0.70.
- **Slide 8 numbers:** 289 benchmark questions across 8 sets; base 0.716, adapter v1 0.834, adapter v2 0.907 with guardrails off; all 1.000 with the full system. Details: `results/STATS.md`, `docs/error_analysis.md`.
- **Held-out test:** a separate 57-question blind set scored once on frozen code gave 68.4 percent; 89.5 percent after fixes made while looking at the failures. See `docs/blind_test.md`.

## Slide facts I did not change
Slides 2 and 8 say 436 MiB. The measured file is 463,290,464 bytes, about 442 MiB. The script says "about 440" so it is true either way.

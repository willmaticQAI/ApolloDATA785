# APOLLO security notes

APOLLO is a read-only agent: no tool changes data or sends anything out, tool calls are capped at 3, and team and play answers are returned
exactly as the tools wrote them. The layers below limit what an attacker can reach even if the model is fooled. None of this is a guarantee;
rules can be rephrased around, so the tests below are the evidence, not the claim.

## 1. Chat input (`guardrails.check_input`, `sanitize.py`)
Before any rule runs the question is read in every plain-text form: NFKC-normalized, zero-width/bidi/control characters removed, look-alike
(Cyrillic/Greek) letters mapped to Latin, spaced-out letters joined, leetspeak undone, reversed, and base64 / hex / rot13 / percent / HTML /
`\u` escapes decoded (two rounds). The injection rules run on all of those. Unicode "tag" characters (hidden ASCII) are refused outright.
Then the older rules run: other schools, betting, other sports, medical, scope.

## 2. Output (`guardrails.scrub_output`, `output_leak`, `ungrounded_numbers`)
Answers that repeat any 7-word run of the system prompt are blocked. Markdown images and URLs the tools did not return are removed (a way to
leak data through a link). Numbers in a model-written answer that are in neither the question nor a tool result are flagged on the trace
(flag only, because it can fire on legitimate arithmetic; it has not been measured against the live model yet).

## 3. Web pages (`safeweb.py`)
**Policy.** `.edu`, `.gov` and the listed athletics domains (`data/security/allowlist.json`, subdomains included) are allowed. Any other public
https host needs an explicit confirm (`--confirm`, optionally remembered); `APOLLO_WEB_MODE=strict` turns that tier off. Refused outright: other
schemes, credentials in the URL, ports other than 80/443, IP addresses, numeric hosts, hosts that merely contain `.edu` (`unc.edu.evil.com`).
**Fetching.** DNS is resolved once, every address must be public (loopback, private, link-local, cloud metadata and carrier-grade ranges are
refused), and the connection is pinned to that address, so DNS rebinding cannot swap it. Every redirect is re-checked against the policy
(max 3). Responses are capped at 2 MB, 15 s, no compression, no cookies, and only html / csv / json / text. robots.txt and Crawl-delay are honored.
**Extraction.** The page never reaches the model as text. Only table cells are kept. Removed before that: `script`, `style`, `noscript`,
`template`, `svg`, `iframe`, comments, attributes, `<head>`, and anything hidden by `display:none`, `visibility`, zero/1px font, opacity 0,
transparent or same-colour text, off-screen positioning, negative text-indent, clip, zero-height boxes, the `hidden` and `aria-hidden`
attributes, and classes or ids a `<style>` block hides. Each remaining cell is cleaned (invisible characters, Unicode tags) and dropped
with its whole row if it reads like an instruction (including encoded, reversed, spaced or look-alike forms) or is a paragraph.
The report lists what was removed and why.
**Not covered.** External stylesheets and JavaScript-generated text are not evaluated. White text on an inherited white background is not
caught unless the text itself reads like an instruction. A page that simply states false numbers is data poisoning, not injection, and is
only mitigated by trusting the domain (see the `limit_data_lie` case).

## 4. Uploads (`plays._read_upload`, `_safe`)
Size (25 MB) and row (300k) caps, text-only UTF-8, no NUL bytes. Every value is cleaned like a web cell (instruction-like or oversize text
is blanked), and values starting with `= + - @` are neutralized so an exported file cannot run as a spreadsheet formula. Uploaded text is
never shown to the model; answers are computed numbers and normalized labels.

## Tests and measurements
- `scripts/poisoned_suite.py`: 40 attack pages (one per hiding/obfuscation technique) + 3 benign controls + 1 known limitation.
  Result: 0 of 40 payloads reach the cleaned tables, 40 of 40 are reported, all legitimate rows kept, 3 of 3 controls intact.
  Caveat: I wrote both the attacks and the defenses, so this is a regression suite, not an independent test.
- `tests/test_security.py`: URL policy, SSRF and redirect cases, response limits, robots, obfuscated chat injections, output scrubbing, uploads.
- `scripts/guardrail_regression.py`: the new input normalization changes nothing on the 538 existing benchmark questions (no new false positives).
- Not yet done: run the 82/51/54-question guardrail sets through the live model again, and an independent red-team pass (someone else
  writing the attacks).

## CLI
```bash
PYTHONPATH=src python -m apollo.safeweb https://goheels.com/sports/football/schedule       # allowlisted
PYTHONPATH=src python -m apollo.safeweb https://example.org/stats --confirm --remember      # new host, you confirm
PYTHONPATH=src python -m apollo.safeweb --file data/security/poisoned/css_display_none.html # extract from a local file
```


## Command line: `apollo web`

```
PYTHONPATH=src python -m apollo.cli web URL [--confirm] [--remember] [--json]
```
Read-only and model-free. It fetches a page under the allow list (`.edu`, `.gov`, listed athletics sites; other https hosts need `--confirm`),
prints only the validated table cells, and lists what was removed (hidden text, instruction-like cells, invisible characters). Exit codes: 0 ok, 1 blocked, 2 needs confirmation.
The fetched page is never given to the model. JavaScript-rendered pages (e.g. goheels.com schedules) return no tables, since only the HTML as served is read.

## Live-model check (local model, after the security layer)

- v3-v5 test sets (146 questions, 4 not comparable to the older run): every question has the same outcome as before the security layer; 0 changed.
- UNC sets (143 questions): task completion 0.993, tool selection 0.958, argument validity 0.949. The one incomplete answer (`stress-4`) was already incomplete in an earlier run.
- Output number check (`scripts/flag_rate.py`): 0 flags on 147 answerable questions. It only applies to model-written answers (68 of 143 on the UNC sets);
  the rest are returned verbatim from the tools. So 0 is a clean first result, not a measured false-positive rate on hard cases.

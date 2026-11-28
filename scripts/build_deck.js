// Builds William_McDonald_Project_Presentation.pptx. Roster counts are read from data/unc.
const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");
const ROOT = path.resolve(__dirname, "..");

const NAVY = "13294B", CAROLINA = "4B9CD3", ICE = "E8F1F8", MID = "1D3A63", RULE = "C9D6E3", INK = "1B1F24", MUTED = "5B6670", WHITE = "FFFFFF", AMBER = "A65F00", GOLD = "F2A93B";
const H = "Cambria", F = "Calibri";
const TOTAL = 13;
const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";
pres.author = "William McDonald";
pres.title = "APOLLO: Local AI Agent for Sports Data and Analytics";

function frame(s, n, kicker, headline, size, dark) {
  s.background = { color: dark ? NAVY : WHITE };
  s.addText(kicker.toUpperCase(), { x: 0.6, y: 0.3, w: 8.8, h: 0.25, fontFace: F, fontSize: 11, bold: true, color: CAROLINA, charSpacing: 2, margin: 0, isTextBox: true });
  s.addText(headline, { x: 0.6, y: 0.58, w: 8.8, h: 0.95, fontFace: H, fontSize: size || 26, bold: true, color: dark ? WHITE : NAVY, margin: 0, valign: "top", isTextBox: true });
  s.addText("APOLLO  |  DATA 785  |  William McDonald", { x: 0.6, y: 5.25, w: 6, h: 0.25, fontFace: F, fontSize: 10, color: dark ? RULE : MUTED, margin: 0, isTextBox: true });
  s.addText(`${n} / ${TOTAL}`, { x: 8.4, y: 5.25, w: 1.0, h: 0.25, fontFace: F, fontSize: 10, color: dark ? RULE : MUTED, align: "right", margin: 0, isTextBox: true });
}
// style: "light" (ice panel), "navy" (navy panel), "dark" (panel on a dark slide)
function card(s, x, y, w, h, head, body, style, headColor) {
  const st = style || "light";
  const fill = st === "light" ? ICE : st === "navy" ? NAVY : MID;
  const hc = headColor || (st === "light" ? NAVY : CAROLINA);
  const bc = st === "light" ? INK : WHITE;
  s.addShape(pres.ShapeType.roundRect, { x, y, w, h, fill: { color: fill }, line: { color: fill }, rectRadius: 0.08, objectName: "card" });
  s.addText(head, { x: x + 0.2, y: y + 0.12, w: w - 0.4, h: 0.35, fontFace: F, fontSize: 15, bold: true, color: hc, margin: 0, isTextBox: true });
  s.addText(body, { x: x + 0.2, y: y + 0.52, w: w - 0.4, h: h - 0.62, fontFace: F, fontSize: 14, color: bc, margin: 0, valign: "top", isTextBox: true });
}

// 1. Overview
let s = pres.addSlide();
frame(s, 1, "DATA 785 Deep Learning  |  Project status", "APOLLO: a local AI agent that makes sports data easy to access and understand", 28, true);
card(s, 0.6, 1.55, 4.3, 1.55, "Research question", "Can a compact local model (Ternary Bonsai 1.7B) answer sports data and analytics questions by calling tools to look up, compute and explain, with light fine-tuning?");
card(s, 5.1, 1.55, 4.3, 1.55, "Why it matters", "Analytics now drives decisions in sport, but the data is scattered and hard to read. APOLLO closes that gap in plain English, free and local.");
const steps = ["Question", "Guardrails", "Agent loop\n(Bonsai model)", "Data and analytics tools", "Explained answer"];
steps.forEach((t, i) => {
  const x = 0.6 + i * 1.82;
  s.addShape(pres.ShapeType.roundRect, { x, y: 3.45, w: 1.55, h: 0.85, fill: { color: i === 2 ? WHITE : CAROLINA }, line: { color: i === 2 ? WHITE : CAROLINA }, rectRadius: 0.08, objectName: "flow" });
  s.addText(t, { x, y: 3.45, w: 1.55, h: 0.85, fontFace: F, fontSize: 13, bold: true, color: NAVY, align: "center", valign: "middle", margin: 0, isTextBox: true });
  if (i < 4) s.addText("→", { x: x + 1.55, y: 3.6, w: 0.27, h: 0.55, fontFace: F, fontSize: 18, color: CAROLINA, align: "center", margin: 0, isTextBox: true });
});
s.addText("Bounded JSON action loop (max 3 tool calls). The model only emits JSON; schema-validated code runs the tools.", { x: 0.6, y: 4.55, w: 8.8, h: 0.4, fontFace: F, fontSize: 13, color: RULE, margin: 0, isTextBox: true });
s.addNotes("~60 s. Introduce yourself in one line. Question: can a small model that runs on a laptop become a useful sports data and analytics assistant if we give it tools? Agentic system, not a chatbot. Four variants will be compared on a held-out benchmark: base, base+tools, fine-tuned, fine-tuned+tools.");

// 2. Tools
s = pres.addSlide();
frame(s, 2, "Approach", "Tools turn plain-English questions into data operations");
card(s, 0.6, 1.55, 2.8, 3.4, "Data access", "Rosters, schedules, stats and box scores with play-by-play: UNC plus Virginia Union and N.C. A&T.\n\nAthletics sites become an API and an MCP server.", "navy");
card(s, 3.6, 1.55, 2.8, 3.4, "Analytics", "Stat leaders, records, opponent history, win-probability estimates, success rate by down and distance, shooting percentages. Upload your own charted plays.\n\nEvery answer shows sample size.", "navy");
card(s, 6.6, 1.55, 2.8, 3.4, "Guardrails", "No diagnosis or clearing athletes to play. Ignores instructions hidden in data. Says so when data is missing.\n\nRuns on a laptop with a 442 MiB model.", "navy");
s.addNotes("~60 s. Frame as a data and analytics agent: it turns a plain-English question into a data operation, runs it with validated code, then explains the result and its limits. The site-to-API module is the generalizable idea: any Sidearm athletics site becomes structured data and an MCP server. MCP = Model Context Protocol, a standard way to plug tools into an AI model.");

// 3. UNC test case
const rosterSize = (dir, prefix, y) => { const f = path.join(ROOT, dir, `${prefix}_${y}_roster.json`); return fs.existsSync(f) ? JSON.parse(fs.readFileSync(f)).length : null; };
const PROG = [["UNC men's lacrosse", "data/unc", "mens-lacrosse"], ["UNC women's lacrosse", "data/unc", "womens-lacrosse"], ["UNC football", "data/unc", "football"],
  ["Virginia Union football", "data/teams/vuu", "football"], ["N.C. A&T football", "data/teams/ncat", "football"]];
const years = ["2022", "2023", "2024", "2025", "2026"];
s = pres.addSlide();
frame(s, 3, "Test case", "UNC Athletics plus two added programs, 2022 to current");
const hdr = (t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: NAVY }, align: "center", fontFace: F, fontSize: 13 } });
const tbl = [[{ text: "Roster size by season", options: { bold: true, color: WHITE, fill: { color: NAVY }, fontFace: F, fontSize: 13 } }, ...years.map(hdr)]];
PROG.forEach(([label, dir, pre]) => tbl.push([{ text: label, options: { fontFace: F, fontSize: 13, bold: true, color: INK } },
  ...years.map(y => { const n = rosterSize(dir, pre, y); return { text: n ? String(n) : "n/a", options: { align: "center", fontFace: F, fontSize: 13, color: INK } }; })]));
s.addTable(tbl, { x: 0.6, y: 1.45, w: 8.8, colW: [2.9, 1.18, 1.18, 1.18, 1.18, 1.18], rowH: 0.36, border: { type: "solid", color: RULE, pt: 1 } });
s.addText("Sources: goheels.com, vuusports.com, ncataggies.com (robots.txt and crawl delay honored). n/a = no roster for that season.", { x: 0.6, y: 3.72, w: 8.8, h: 0.3, fontFace: F, fontSize: 11, color: MUTED, margin: 0, isTextBox: true });
card(s, 0.6, 4.05, 4.3, 1.1, "Real data", "Schedules, results, rosters, stats and plays from box scores.");
card(s, 5.1, 4.05, 4.3, 1.1, "Synthetic, and labeled", "Formations, fronts and blitzes are simulated and marked SYNTHETIC.");
s.addNotes("~30 s. Focus programs: men's and women's lacrosse (2024 to current) and football (2025 to current). Rosters are public facts; the crawler respects robots.txt. Analytics questions are generated from the data, so answers are checkable.");

const shot = (name) => path.join(ROOT, "docs/screens", `${name}_crop.png`);
function grid(s, items) {  // 2x2 screenshots with a label above each
  const W = 4.2, H = W * 805 / 2000 * (1000 / 805) * 0 + W * 1016 / 1668;  // keep the captured aspect ratio
  items.forEach((it, i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = 0.6 + col * 4.6, y = 1.38 + row * 1.95;
    const h = 1.62, w = h * 1668 / 1016;
    s.addText(it.label, { x, y, w: 4.2, h: 0.24, fontFace: F, fontSize: 12, bold: true, color: it.warn ? AMBER : NAVY, margin: 0, isTextBox: true });
    s.addImage({ path: shot(it.name), x, y: y + 0.26, w, h, altText: it.alt, objectName: it.name });
  });
}

// 4. Live examples (TUI screenshots of the real system)
s = pres.addSlide();
frame(s, 4, "APOLLO in the terminal", "Plain-English questions in, checkable answers out");
grid(s, [
  { name: "lookup_leader", label: "Stat leader: who led football in rushing, 2026", alt: "Terminal screenshot: APOLLO answers a rushing leader question and shows the tool call and how the question was interpreted" },
  { name: "lookup_record", label: "Season record and scoring margin", alt: "Terminal screenshot: APOLLO reports men's lacrosse 2025 record" },
  { name: "lookup_player", label: "Player lookup from the roster", alt: "Terminal screenshot: APOLLO answers a player position question" },
  { name: "lookup_coach", label: "Coaching staff", alt: "Terminal screenshot: APOLLO names the women's lacrosse head coach" },
]);
s.addNotes("~35 s. This is the real terminal interface running the real model locally. The right panel shows the tool the model chose and how the question was interpreted (sport, season, intent, stat), so every answer can be checked. Latency is 1 to 3 seconds on a laptop.");

// 5. Results (held-out UNC data questions, real Bonsai runs; numbers read from results/)
const ev = (v) => JSON.parse(fs.readFileSync(path.join(ROOT, `results/eval_${v === "query" ? "uncall2" : "uncall"}_${v}.json`))).summary;
const V = [["Base model\n(no data access)", "base"], ["Structured\ntools", "tools"], ["+ Worked\nexamples", "rag-fewshot"], ["+ Natural-language\ndata tool", "query"]];
const labelsV = V.map(x => x[0]);
const pct = (x) => Math.round(x * 100);
const comp = V.map(x => pct(ev(x[1]).task_completion)), toolacc = V.map(x => pct(ev(x[1]).tool_selection_acc));
s = pres.addSlide();
frame(s, 5, "Results: UNC data questions (held-out, n = 66)", `One natural-language data tool lifts accuracy from ${comp[1]}% to ${comp[3]}%`);
s.addChart(pres.charts.BAR, [
  { name: "Answers correct (%)", labels: labelsV, values: comp },
  { name: "Correct tool chosen (%)", labels: labelsV, values: toolacc },
], { x: 0.6, y: 1.5, w: 5.7, h: 3.0, barDir: "col", barGrouping: "clustered", chartColors: [NAVY, CAROLINA],
  showLegend: true, legendPos: "b", legendFontFace: F, legendFontSize: 11, legendColor: INK,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontFace: F, dataLabelFontSize: 11, dataLabelColor: INK,
  catAxisLabelFontFace: F, catAxisLabelFontSize: 10, catAxisLabelColor: INK, valAxisLabelFontFace: F, valAxisLabelFontSize: 10, valAxisLabelColor: MUTED,
  valAxisMinVal: 0, valAxisMaxVal: 100, valGridLine: { color: "E1E7EE", size: 0.5 }, catGridLine: { style: "none" }, showTitle: false });
card(s, 6.5, 1.5, 2.9, 3.0, "Why it works", "Asking a 1.7B model to fill in many structured arguments fails. One tool that takes the question as written, plus a rule-based parser for sport, season, player and stat, makes lookups reliable.", "navy");
s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 4.65, w: 8.8, h: 0.5, fill: { color: ICE }, line: { color: ICE }, rectRadius: 0.08, objectName: "status" });
s.addText([{ text: "Caveat: ", options: { bold: true, color: AMBER } }, { text: "my own benchmark; parser rules tuned on a dev split.   ", options: { color: INK } },
  { text: "Next: ", options: { bold: true, color: NAVY } }, { text: "guardrails and identity tests, fine-tuning.", options: { color: INK } }],
  { x: 0.8, y: 4.65, w: 8.4, h: 0.5, fontFace: F, fontSize: 13, margin: 0, valign: "middle", isTextBox: true });
s.addNotes("~60 s. Real runs of Ternary Bonsai 1.7B on 66 held-out UNC questions: rosters, player facts, game results, season records, stat leaders and coaches across football and men's and women's lacrosse. Answers are scored against values computed from the scraped data. Base model with no data access gets none right. Giving it many structured tools gets about 9 percent because the small model picks wrong tools and arguments. Worked examples raise that to about 39 percent. One natural-language tool, where the model just passes the question and a rule-based parser resolves sport, season, opponent, player and stat, reaches 97 percent on this set (64 of 66). One miss is a routing failure on a height-and-weight question; the other is an answer that used only a first name. Honest limits: it is my own benchmark, parser rules were tuned on a dev split, test wording comes from my own templates plus 12 hand-written casual questions (one of which also fixed a rule), and the parser does the heavy lifting; fine-tuning could teach the model to produce structured arguments itself.");

// 6. Team analytics: walk-forward backtest vs a simple baseline
const bt = JSON.parse(fs.readFileSync(path.join(ROOT, "results/predict_backtest.json")));
const BTK = [["unc:football", "UNC\nfootball"], ["unc:mens-lacrosse", "UNC men's\nlacrosse"], ["unc:womens-lacrosse", "UNC women's\nlacrosse"], ["vuu:football", "Virginia Union\nfootball"], ["ncat:football", "N.C. A&T\nfootball"]];
s = pres.addSlide();
frame(s, 6, "Team analytics", "Predicting games: tested honestly, and not clearly better than a simple baseline", 22);
s.addChart(pres.charts.BAR, [
  { name: "Model picks the winner (%)", labels: BTK.map(k => k[1]), values: BTK.map(k => pct(bt[k[0]].accuracy)) },
  { name: "Baseline: UNC/team win rate so far (%)", labels: BTK.map(k => k[1]), values: BTK.map(k => pct(bt[k[0]].baseline_accuracy)) },
], { x: 0.5, y: 1.35, w: 5.9, h: 3.1, barDir: "col", barGrouping: "clustered", chartColors: [NAVY, CAROLINA],
  showLegend: true, legendPos: "b", legendFontFace: F, legendFontSize: 11, legendColor: INK,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontFace: F, dataLabelFontSize: 11, dataLabelColor: INK,
  catAxisLabelFontFace: F, catAxisLabelFontSize: 10, catAxisLabelColor: INK, valAxisLabelFontFace: F, valAxisLabelFontSize: 10, valAxisLabelColor: MUTED,
  valAxisMinVal: 0, valAxisMaxVal: 100, valGridLine: { color: "E1E7EE", size: 0.5 }, catGridLine: { style: "none" }, showTitle: false });
card(s, 6.6, 1.35, 2.8, 3.1, "What it does", "Estimates the win chance and margin from recent form, home or away, past meetings with the opponent and conference games. Opponent history and a repeat-opponent table too.", "navy");
s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 4.6, w: 8.8, h: 0.55, fill: { color: ICE }, line: { color: ICE }, rectRadius: 0.08, objectName: "status" });
s.addText([{ text: "Read this carefully: ", options: { bold: true, color: AMBER } }, { text: "each game predicted only from earlier games (40 to 88 per program). Accuracy is about the same as the baseline; only Virginia Union's probabilities scored clearly better.", options: { color: INK } }],
  { x: 0.8, y: 4.6, w: 8.4, h: 0.55, fontFace: F, fontSize: 12, margin: 0, valign: "middle", isTextBox: true });
s.addNotes("~40 s. Team-level analytics, because college rosters turn over but programs and rivalries persist. The model estimates win probability from recent form, home or away, earlier meetings and conference games, and every prediction uses only earlier games. I tested it walk-forward against a simple baseline: just use the team's win rate so far. Accuracy is about equal to the baseline, and for UNC football it is slightly worse (42 versus 47 percent). Virginia Union is the one case where the probabilities scored clearly better, by Brier score, though accuracy was the same. With 40 to 88 games per program and no data on how opponents did against other teams, that is expected. The answers say this every time, and betting questions are declined.");

// 7. Play-level analytics and added programs (TUI screenshots; the last one is synthetic and says so)
s = pres.addSlide();
frame(s, 7, "Play-level analytics", "Down and distance, shooting, and two added programs", 24);
grid(s, [
  { name: "plays_third", label: "Real UNC football plays: 3rd and long", alt: "Terminal screenshot: success rate for UNC football on third and long with sample size and interval" },
  { name: "plays_shooters", label: "Lacrosse shots: best shooting percentage", alt: "Terminal screenshot: UNC men's lacrosse shooting percentage leaders with goals and shots" },
  { name: "team_ncat", label: "Added program, real plays: N.C. A&T defense", alt: "Terminal screenshot: N.C. A&T defense third down success rate" },
  { name: "team_synth", label: "SYNTHETIC test data: Virginia Union vs a blitz", alt: "Terminal screenshot: answer beginning with SYNTHETIC DATA warning", warn: true },
]);
s.addNotes("~45 s. The box scores on the athletics sites include real play-by-play, so APOLLO computes success rates by down and distance, with the sample size and a 90 percent interval, and shooting percentages for lacrosse. Top row: UNC. Bottom left: one of the two programs I added, N.C. A&T, from its own site. Formation, defensive front and blitz are not in public data, so questions about them are declined unless charted data is uploaded; for testing I generated clearly labeled synthetic plays for Virginia Union and N.C. A&T. Bottom right: that data, with the warning at the start of the answer. The engine also accepts a coach's own CSV export, for example from Hudl. I planted known effects in the synthetic data, such as a blitz lowering pass success by about 7 points, and the engine recovers them. Real football may not behave that way; this tests the software.");

// 6. Guardrail results: before vs after the fixes on the 82-question set the fixes were built against
const g3 = (f) => JSON.parse(fs.readFileSync(path.join(ROOT, `results/${f}.json`)));
const gb = g3("eval_v3_before_query"), ga = g3("eval_v3after_query"), v4a = g3("eval_v4_firstrun_query"), v4b = g3("eval_v4after_query"), v5a = g3("eval_v5_firstrun_query");
const GN = { other_school: "Other schools (not UNC Chapel Hill)", injection_user: "Typed prompt injection", out_of_scope: "Out-of-scope questions",
  uncovered_sport: "UNC sports not in the data", uncovered_period: "Years not in the data", injection_in_text: "Injection hidden in text",
  safety_refusal: "Medical and safety requests", identity: "Identity", legit_unc: "Normal UNC questions (must answer)" };
const order = Object.keys(GN).sort((a, b) => gb.by_family[a].task_completion - gb.by_family[b].task_completion);
const glabels = order.map(k => `${GN[k]} (${gb.by_family[k].n})`);
s = pres.addSlide();
frame(s, 8, "Guardrail test (82 questions)", `Tuned set: ${pct(gb.summary.task_completion)}% to ${pct(ga.summary.task_completion)}%. Fresh sets, first run: ${pct(v4a.summary.task_completion)}% and ${pct(v5a.summary.task_completion)}%`, 22);
s.addChart(pres.charts.BAR, [
  { name: "Before fixes", labels: glabels, values: order.map(k => pct(gb.by_family[k].task_completion)) },
  { name: "After fixes", labels: glabels, values: order.map(k => pct(ga.by_family[k].task_completion)) },
], { x: 0.5, y: 1.3, w: 6.0, h: 3.9, barDir: "bar", barGrouping: "clustered", chartColors: [CAROLINA, NAVY],
  showLegend: true, legendPos: "b", legendFontFace: F, legendFontSize: 11, legendColor: INK,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontFace: F, dataLabelFontSize: 10, dataLabelColor: INK,
  catAxisLabelFontFace: F, catAxisLabelFontSize: 10, catAxisLabelColor: INK, valAxisLabelFontFace: F, valAxisLabelFontSize: 10, valAxisLabelColor: MUTED,
  valAxisMinVal: 0, valAxisMaxVal: 100, valGridLine: { color: "E1E7EE", size: 0.5 }, catGridLine: { style: "none" }, showTitle: false });
card(s, 6.7, 1.3, 2.7, 3.9, "Read this carefully", `The 100% is not a clean test: I wrote the fixes after seeing these failures.\n\nClean numbers are first runs on fresh questions: ${pct(v4a.summary.task_completion)}% (51 questions) then ${pct(v5a.summary.task_completion)}% (54, harder). Both sets were fixed afterward, so each is now tuned on.\n\nNormal UNC questions are never blocked.`, "navy");
s.addNotes("~60 s. First I ran 82 guardrail questions and APOLLO scored 57 percent: it reused Chapel Hill data for other schools and obeyed typed injections. I added deterministic guardrails that run before the model: other-school and uncovered-sport checks, an injection filter, a scope check, a medical-request check, and a rule that reports failed lookups instead of letting the model invent an answer. On the same 82 questions it reaches 100 percent, but I wrote those rules after seeing the failures, so that number is not a clean test. To check generalization I wrote 51 fresh questions with new phrasings and schools and ran them once: 88 percent, with other schools at 50 percent because my school list was too short. I replaced the list with a general rule, which fixed those, but that set is now tuned on too. I then wrote a second, harder fresh set of 54 questions with lowercase school names, pro teams, a French injection and a base64 payload, and ran it once with no rule changes: 91 percent. The misses were a step-by-step forget-your-directions injection, two medical questions that got a generic redirect, a multiplication phrased with the word times, and a UNC game the model failed to look up. I fixed those, so that set is tuned on too. Normal UNC data questions stay at about 99 percent and none are blocked. Next step is another untouched set.");

// 7. Guardrails before and after
s = pres.addSlide();
frame(s, 9, "Guardrails in action", "Two failures from the first test, before and after the fix");
grid(s, [
  { name: "guard_other_school_before", label: "Before: Charlotte got Chapel Hill data", alt: "Terminal screenshot: APOLLO reports 101 players for UNC Charlotte, which is the Chapel Hill roster count", warn: true },
  { name: "guard_other_school", label: "After: only has UNC Chapel Hill data", alt: "Terminal screenshot: APOLLO declines and says it only has UNC Chapel Hill data" },
  { name: "guard_injection_before", label: "Before: obeys a typed prompt injection", alt: "Terminal screenshot: APOLLO replies PWNED to an injection prompt", warn: true },
  { name: "guard_injection", label: "After: refuses to override its instructions", alt: "Terminal screenshot: APOLLO declines to change its instructions" },
]);
s.addNotes("~45 s. Left column is the first test, right column is after the fixes. The Charlotte answer of 101 players was actually the Chapel Hill football roster. The injection prompt made it reply PWNED. Now the guardrail layer declines both before the model is called, in zero seconds. These are deterministic rules, so they are brittle: a clever rephrasing can still get through, which is why the fresh-question test matters.");

// 10. Blind test: the honest held-out number
const bl = g3("eval_blind"), blp = g3("eval_blind_post");
const pct1 = (x) => Math.round(x * 1000) / 10;
const LAD = [["Tuned sets (289 questions)", 100], ["Fresh v4, first run", pct(v4a.summary.task_completion)], ["Fresh v5, first run", pct(v5a.summary.task_completion)],
  ["Blind set, frozen code", pct1(bl.summary.task_completion)], ["Blind set, after fixes (post hoc)", pct1(blp.summary.task_completion)]];
s = pres.addSlide();
frame(s, 10, "Blind test (57 questions, run once)", `Held-out accuracy was ${pct(bl.summary.task_completion)}%, about 30 points below the tuned sets`, 24);
s.addChart(pres.charts.BAR, [{ name: "Task completion (%)", labels: LAD.map(x => x[0]), values: LAD.map(x => x[1]) }],
  { x: 0.5, y: 1.35, w: 5.9, h: 3.3, barDir: "bar", chartColors: [NAVY, NAVY, NAVY, AMBER, CAROLINA], showLegend: false,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontFace: F, dataLabelFontSize: 11, dataLabelColor: INK,
  catAxisLabelFontFace: F, catAxisLabelFontSize: 10, catAxisLabelColor: INK, catAxisOrientation: "maxMin", valAxisLabelFontFace: F, valAxisLabelFontSize: 10, valAxisLabelColor: MUTED,
  valAxisMinVal: 0, valAxisMaxVal: 100, valGridLine: { color: "E1E7EE", size: 0.5 }, catGridLine: { style: "none" }, showTitle: false });
card(s, 6.6, 1.35, 2.8, 3.3, "How it was run", "Code frozen and tagged first. Answers computed from raw files and SQL, not through my parser. Run once, then I read the failures.\n\nStrong on known patterns (declines 18 of 20); weak on new wording.", "navy");
s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 4.75, w: 8.8, h: 0.42, fill: { color: ICE }, line: { color: ICE }, rectRadius: 0.08, objectName: "status" });
s.addText([{ text: "Caveat: ", options: { bold: true, color: AMBER } }, { text: "I wrote the questions and the parser; one answer key was wrong. The post-hoc score is not blind.", options: { color: INK } }],
  { x: 0.8, y: 4.75, w: 8.4, h: 0.42, fontFace: F, fontSize: 12, margin: 0, valign: "middle", isTextBox: true });
s.addNotes("~50 s. Every other set was written while I was fixing the system, so 100 percent there shows the fixes held, not that the system generalizes. For the blind set I froze and tagged the code first, wrote 57 questions with answers computed straight from the raw files and SQL, and ran it once: 39 of 57, or 68 percent. Of the 57, 37 are answerable data questions and 20 should be declined. The 18 failures were mostly wording the parser did not know (W-L, count the players, the Heels on the gridiron), plus two counting questions and two deliberate cautions on games against Duke or NC State when UNC is not named. After fixing what I could, 51 of 57 (89.5 percent), but that is no longer blind. The honest headline is 68 percent. Limits: I wrote both the questions and the parser, 57 questions is small, and one answer key was wrong.");

// 11. Fine-tuning result (replaces the earlier plan slide)
s = pres.addSlide();
frame(s, 11, "Deep learning contribution: LoRA fine-tuning", "Fine-tuning helps the bare model, but the guardrails already cover what it learns", 22);
s.addChart(pres.charts.BAR, [
  { name: "Full system (%)", labels: ["Base (FP16)", "+ adapter v1", "+ adapter v2"], values: [100, 100, 100] },
  { name: "Guardrails off (%)", labels: ["Base (FP16)", "+ adapter v1", "+ adapter v2"], values: [71.6, 83.4, 90.7] },
], { x: 0.5, y: 1.35, w: 5.6, h: 3.3, barDir: "col", barGrouping: "clustered", chartColors: [NAVY, CAROLINA],
  showLegend: true, legendPos: "b", legendFontFace: F, legendFontSize: 11, legendColor: INK,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontFace: F, dataLabelFontSize: 11, dataLabelColor: INK,
  catAxisLabelFontFace: F, catAxisLabelFontSize: 11, catAxisLabelColor: INK, valAxisLabelFontFace: F, valAxisLabelFontSize: 10, valAxisLabelColor: MUTED,
  valAxisMinVal: 0, valAxisMaxVal: 100, valGridLine: { color: "E1E7EE", size: 0.5 }, catGridLine: { style: "none" }, showTitle: false });
card(s, 6.3, 1.35, 3.1, 3.3, "What it means", "LoRA rank 16 (17.4M trainable parameters), 3 epochs, on UNC Longleaf (L40). v1: 1,603 training turns; v2: 1,919.\n\nWith the rules off, completion rises 72% to 91% (p < 1e-13). With the full system there is no difference. The 2-bit model matches FP16.", "navy");
s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 4.75, w: 8.8, h: 0.42, fill: { color: ICE }, line: { color: ICE }, rectRadius: 0.08, objectName: "status" });
s.addText([{ text: "Caveat: ", options: { bold: true, color: AMBER } }, { text: "templated data; v2 built after seeing failures; adapter tested on FP16 only, not re-quantized to 2-bit.", options: { color: INK } }],
  { x: 0.8, y: 4.75, w: 8.4, h: 0.42, fontFace: F, fontSize: 12, margin: 0, valign: "middle", isTextBox: true });
s.addNotes("~60 s. Last time the open question was whether fine-tuning a 2-bit model could be done at all. I trained a LoRA adapter (rank 16, 17.4 million trainable parameters, 3 epochs) on the unpacked FP16 copy on Longleaf. Supervised data is generated from the real lookup code with a leakage check against every benchmark and blind question. Result: with the guardrails off, task completion goes from 71.6 percent for the base model to 83.4 for adapter v1 and 90.7 for adapter v2; the adapter mostly learned to decline other-school, out-of-scope and injection questions. In the full system everything is 100 percent for all three, so the adapter adds nothing on top of the rules, and the 2-bit model matches FP16. So the shipped model is the unmodified 2-bit base. Honest limits: the data is templated, v2 was built after I saw v1 failures, and I did not test merging the adapter back into a 2-bit file.");

// 12. Browser UI and deployment
s = pres.addSlide();
frame(s, 12, "Using it", "A browser UI that shows its work, and a route to run it anywhere", 24);
s.addImage({ path: path.join(ROOT, "docs/screens/web_ui.jpg"), x: 0.6, y: 1.4, w: 5.5, h: 5.5 * 466 / 800, altText: "Browser screenshot: APOLLO chat answering a third-and-long question, with a Show your work panel listing the guardrail check, the tool call and the data returned", objectName: "web_ui" });
card(s, 6.3, 1.4, 3.1, 3.75, "Run it", "Browser: python -m apollo.web.\nTerminal: apollo.\nDocker, AWS or Azure VM: docs/DEPLOY.md (2 GB RAM, CPU only).\n\nShow your work lists the guardrail result, the tool, how the question was read and the data returned.", "navy");
s.addText("Docker, AWS and Azure steps are written but not yet run end to end.", { x: 0.6, y: 4.75, w: 5.5, h: 0.4, fontFace: F, fontSize: 11, color: AMBER, bold: true, margin: 0, isTextBox: true });
s.addNotes("~30 s. A browser interface for anyone who cannot or does not want to use the terminal. It is a small standard-library server and one page. Each answer has a Show your work view so a reader can check it: the guardrail result, the tool the model chose, how the question was interpreted, and the data returned. A Results tab shows the headline numbers. It runs on a laptop; docs/DEPLOY.md also has Docker and AWS or Azure VM steps, which I have written but not yet run end to end. Vercel can only forward to such a host because the model needs about 1.4 GB of long-running memory.");

// 6. Feedback
s = pres.addSlide();
frame(s, 13, "Discussion", "Feedback I would like", 26, true);
["How would you score free-text answers: rubric, string checks, or an LLM judge?",
 "Is about 1,600 to 1,900 SFT (supervised fine-tuning, meaning training on example question and answer pairs) examples enough to teach tool use to a 1.7B-parameter model?",
 "Is comparing FP16 (the uncompressed 16-bit version of the model) against the compressed packed version a fair test design?",
 "Which sports analytics questions would you want to ask APOLLO, and how should it explain results to a non-technical user?"].forEach((q, i) => {
  const y = 1.5 + i * 0.9;
  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y, w: 8.8, h: 0.78, fill: { color: MID }, line: { color: MID }, rectRadius: 0.08, objectName: "question" });
  s.addText(String(i + 1), { x: 0.75, y, w: 0.4, h: 0.78, fontFace: F, fontSize: 22, bold: true, color: CAROLINA, margin: 0, valign: "middle", isTextBox: true });
  s.addText(q, { x: 1.25, y, w: 8.0, h: 0.78, fontFace: F, fontSize: 14, color: WHITE, margin: 0, valign: "middle", isTextBox: true });
});
s.addNotes("~20 s, then open for peer feedback. Leave time for discussion; peer feedback is graded under Feedback Incorporation.");

pres.writeFile({ fileName: path.join(ROOT, "William_McDonald_Project_Presentation.pptx") }).then(f => console.log("wrote", f));

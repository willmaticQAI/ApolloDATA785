"""Turn scripts/walkthrough/session.json (a real `apollo` session) into demo/apollo_walkthrough.mp4.
Voices: Microsoft Edge TTS (edge-tts) for the narrator, the person asking, and APOLLO's spoken answers. The text on screen is exactly what apollo printed.
Needs: edge-tts, ffmpeg, Pillow."""
import json, re, subprocess, sys, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "demo"
WORK = HERE / "build"
WORK.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
EDGE = str(Path.home() / "Library/Python/3.9/bin/edge-tts")
VOICES = {"narrator": "en-US-AriaNeural", "you": "en-US-GuyNeural", "apollo": "en-US-AndrewNeural"}
W, H, FPS = 1280, 720, 24
NAVY, PANEL, BLUE, TEXT, DIM, GOLD = (7, 21, 45), (11, 30, 62), (75, 156, 211), (230, 238, 247), (130, 160, 195), (242, 193, 78)
FONT = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 17)
SMALL = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 15)
BIG = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 40)
CW = int(FONT.getlength("M"))
COLS, LINE_H, TOP, ROWS = 104, 25, 66, 21

session = json.loads((HERE / "session.json").read_text())
turns = session["turns"]

SPOKEN_OVERRIDE = {
    "Who are you?": "I'm APOLLO, a local sports data and analytics assistant. I cover UNC football and lacrosse, plus Virginia Union and N.C. A and T football.",
    "What can you do?": "It lists what I can do, the things I can't do, and example questions to try.",
}


def speakable(q: str, ans: str) -> str:
    if q in SPOKEN_OVERRIDE:
        return SPOKEN_OVERRIDE[q]
    lines = [l for l in ans.split("\n") if l.strip()]
    pre = ""
    if lines and lines[0].startswith("(follow-up"):
        pre = "Reading that as: " + re.sub(r"^\(follow-up, read as: |\)$", "", lines[0]) + " "
        lines = lines[1:]
    if lines and lines[0].startswith("(same program"):
        lines = lines[1:]
    t = " ".join(lines)
    t = t.replace("SYNTHETIC DATA (simulated for testing, not real games):", "Synthetic data, simulated for testing, not real games.")
    t = re.sub(r"\(SYNTHETIC simulated plays[^)]*\)", "", t)
    t = re.sub(r"\(public play-by-play, \d+ games\)", "", t)
    t = t.split(" Overall for the same side")[0].split(" (Success =")[0].split(" Counts are scored")[0]
    t = re.sub(r"\(90% interval [^)]*\)", "", t)
    t = t.replace("NC A&T", "N.C. A and T").replace("%", " percent").replace("&", " and ").replace("n>=150", "good").replace("(n<150)", "").replace("(n<50)", "").replace("(n<20)", "")
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    t = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: f"{months[int(m.group(2)) - 1]} {int(m.group(3))}, {m.group(1)}", t)
    t = re.sub(r"(?<![\w.])-(\d)", r"minus \1", t); t = re.sub(r"(?<![\w.])\+(\d)", r"plus \1", t)
    t = t.replace("8+ yards", "8 or more yards").replace("NC Central", "N.C. Central").replace(" vs ", " against ")
    t = re.sub(r"(\d+)-(\d+)", r"\1 to \2", t)
    t = re.sub(r"\([^)]*\)", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 330:
        t = t[:330].rsplit(". ", 1)[0] + "."
    return pre + t


def tts(key: str, text: str) -> Path:
    f = WORK / f"{key}.mp3"
    if not f.exists():
        subprocess.run([EDGE, "--voice", VOICES[key.split("_")[0]], "--text", text, "--write-media", str(f)], check=True, capture_output=True)
    return f


def dur(f: Path) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)]).decode())


class Screen:
    """The terminal as a list of (text, kind) lines, redrawn into frames."""
    def __init__(self):
        self.lines = []
        self.caption = ("", "")  # (speaker, text)

    def add(self, text, kind="out"):
        for i, raw in enumerate(text.split("\n")):
            for w in (textwrap.wrap(raw, COLS, replace_whitespace=False, drop_whitespace=False) or [""]):
                self.lines.append((w.rstrip(), kind))

    def draw(self, typing: str = None, cursor=True, title=None):
        im = Image.new("RGB", (W, H), NAVY)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W, 48], fill=BLUE)
        d.text((24, 12), "APOLLO", font=ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 22), fill=NAVY)
        d.text((150, 17), "local sports data & analytics  |  live walkthrough of the real command-line tool", font=SMALL, fill=NAVY)
        d.rectangle([14, TOP - 8, W - 14, TOP - 8 + ROWS * LINE_H + 14], fill=PANEL)
        shown = list(self.lines)
        if typing is not None:
            shown.append(("you> " + typing + ("▌" if cursor else ""), "prompt"))
        shown = shown[-ROWS:]
        for i, (txt, kind) in enumerate(shown):
            y = TOP + i * LINE_H
            if kind == "prompt":
                d.text((30, y), txt[:5], font=FONT, fill=BLUE)
                d.text((30 + 5 * CW, y), txt[5:], font=FONT, fill=TEXT)
            elif kind == "dim":
                d.text((30, y), txt, font=FONT, fill=DIM)
            else:
                col = GOLD if txt.startswith("SYNTHETIC") else TEXT
                if txt.startswith("SYNTHETIC DATA (simulated for testing, not real games):"):
                    cut = len("SYNTHETIC DATA (simulated for testing, not real games):")
                    d.text((30, y), txt[:cut], font=FONT, fill=GOLD)
                    d.text((30 + cut * CW, y), txt[cut:], font=FONT, fill=TEXT)
                else:
                    d.text((30, y), txt, font=FONT, fill=col if kind == "out" else TEXT)
        y0 = TOP + ROWS * LINE_H + 22
        d.rectangle([0, y0, W, H], fill=(4, 12, 28))
        spk, cap = self.caption
        if cap:
            who = {"narrator": ("NARRATOR", DIM), "you": ("YOU (voice)", BLUE), "apollo": ("APOLLO (voice)", GOLD)}[spk]
            d.text((24, y0 + 8), who[0], font=SMALL, fill=who[1])
            for j, l in enumerate(textwrap.wrap(cap, 118)[:2]):
                d.text((24, y0 + 30 + j * 21), l, font=SMALL, fill=TEXT)
        if title:
            d.rectangle([0, 0, W, H], fill=NAVY)
            for j, (txt, f, c) in enumerate(title):
                d.text((W // 2 - d.textlength(txt, font=f) // 2, 230 + j * 70), txt, font=f, fill=c)
        return im


frames = []   # (png path, seconds)
audio = []    # (mp3 path, start seconds)
t = 0.0
n = 0


def emit(img, secs):
    global n, t
    p = WORK / f"f{n:05d}.png"
    img.save(p)
    frames.append((p, secs)); n += 1; t += secs


scr = Screen()

# ---- title
nar0 = "This is a recorded walkthrough of APOLLO, a local sports data and analytics agent. Everything on screen is the real output of the command line tool. The voices are Edge T T S."
f = tts("narrator_00", nar0); audio.append((f, t + 0.3)); d0 = dur(f)
scr.caption = ("narrator", nar0)
emit(scr.draw(title=[("APOLLO", BIG, BLUE), ("local sports data & analytics", ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 24), TEXT), ("recorded walkthrough", ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 20), DIM)]), d0 + 0.9)

# ---- launching: the user types `apollo` in the shell
nar1 = "Typing the word apollo starts the local model and opens the chat."
f = tts("narrator_01", nar1); audio.append((f, t + 0.2)); d1 = dur(f)
scr.caption = ("narrator", nar1)
cmd = "apollo"
prompt = "macbook@techlab-air apollo-data785 % "
scr.lines = []
for i in range(len(cmd) + 1):
    im = scr.draw()
    ImageDraw.Draw(im).text((30, TOP), prompt + cmd[:i] + "▌", font=FONT, fill=TEXT)
    emit(im, 0.18 if i < len(cmd) else 0.6)
scr.add(prompt + cmd, "dim")
for dots in range(1, 4):
    s2 = Screen(); s2.lines = list(scr.lines); s2.caption = scr.caption
    s2.add("Starting the local model" + "." * dots, "dim")
    emit(s2.draw(cursor=False), 0.7)
scr.add("Starting the local model..", "dim")
scr.add("APOLLO chat (type /help, /quit to leave). Context from this chat is kept in memory only and is cleared when you quit.", "dim")
emit(scr.draw(typing=""), max(0.5, d1 - 3.5))

sections = {
    "intro": "First, a couple of questions about APOLLO itself. These are answered from its profile card, not by the model.",
    "unc": "Now five questions about UNC data. The second one is a follow-up, so it uses the memory in the chat.",
    "plays": "Now play and down and distance questions. The public play by play has no formations, so watch what APOLLO does with the two by two question about UNC, and then the same kind of question for N.C. A and T, whose charted data is synthetic.",
}
seen = set()
for i, tr in enumerate(turns):
    if tr["area"] not in seen:
        seen.add(tr["area"])
        key = f"narrator_s{tr['area']}"
        f = tts(key, sections[tr["area"]]); dd = dur(f)
        scr.caption = ("narrator", sections[tr["area"]])
        audio.append((f, t + 0.2))
        emit(scr.draw(typing="", cursor=True), dd + 0.6)
    # the person asks (voice) while the question types
    fq = tts(f"you_{i:02d}", tr["q"]); dq = dur(fq)
    scr.caption = ("you", tr["q"])
    audio.append((fq, t + 0.25))
    steps = max(len(tr["q"]), 1)
    emit(scr.draw(typing=""), 0.25)
    for k in range(1, steps + 1):
        emit(scr.draw(typing=tr["q"][:k]), max(0.04, (dq - 0.2) / steps))
    emit(scr.draw(typing=tr["q"], cursor=False), 0.35)
    scr.add("you> " + tr["q"], "prompt")
    emit(scr.draw(cursor=False), 0.5)   # the model working
    # APOLLO answers
    ans = tr["answer"]
    for line in ans.split("\n"):
        kind = "dim" if line.startswith("(follow-up") or line.startswith("(same program") else "out"
        scr.add(line, kind)
    scr.add("", "out")
    sp = speakable(tr["q"], ans)
    fa = tts(f"apollo_{i:02d}", sp); da = dur(fa)
    scr.caption = ("apollo", sp)
    audio.append((fa, t + 0.2))
    print(f"{i:02d} SPOKEN: {sp}")
    emit(scr.draw(typing=""), da + 0.9)

# ---- close
out = ("That was twelve questions in a real session. The follow-up used chat memory. The UNC formation question was declined honestly, because the public data has no formations. "
       "The formation answers for N.C. A and T come from synthetic data and say so. Typing quit closes the chat and stops the model.")
f = tts("narrator_99", out); dd = dur(f)
scr.caption = ("narrator", out)
audio.append((f, t + 0.2))
emit(scr.draw(typing="/quit"), 1.0)
scr.add("you> /quit", "prompt")
emit(scr.draw(), dd + 0.5)

# ---- assemble
lst = WORK / "frames.txt"
with open(lst, "w") as fh:
    for p, s in frames:
        fh.write(f"file '{p}'\nduration {s:.3f}\n")
    fh.write(f"file '{frames[-1][0]}'\n")
silent = WORK / "silent.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-crf", "20", str(silent)], check=True)
inputs, filt = [], []
for k, (f, st) in enumerate(audio):
    inputs += ["-i", str(f)]
    filt.append(f"[{k + 1}:a]adelay={int(st * 1000)}|{int(st * 1000)},volume=1.0[a{k}]")
mix = ";".join(filt) + ";" + "".join(f"[a{k}]" for k in range(len(audio))) + f"amix=inputs={len(audio)}:normalize=0[aout]"
final = OUT / "apollo_walkthrough.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent)] + inputs + ["-filter_complex", mix, "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", str(final)], check=True)
print("wrote", final, f"{t:.1f}s")

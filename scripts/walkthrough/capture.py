"""Run the real `apollo` command in a pseudo-terminal, ask it a scripted list of questions, and save what it printed (scripts/walkthrough/session.json).
Uses a throw-away memory folder so the walkthrough never touches the user's saved default program or notes."""
import json, os, pty, re, select, subprocess, sys, tempfile, time
from pathlib import Path

QUESTIONS = [
    ("intro", "Who are you?"),
    ("intro", "What can you do?"),
    ("unc", "What was UNC football's record in 2025?"),
    ("unc", "What about 2024?"),
    ("unc", "Who had the most sacks for UNC football in 2025?"),
    ("unc", "What was UNC football's biggest win in 2024?"),
    ("unc", "Who is the offensive coordinator for UNC football?"),
    ("plays", "What is UNC football's success rate on 3rd and long in 2024?"),
    ("plays", "How often have we run 2x2 on 1st down?"),
    ("plays", "How often has NC A&T run 2x2 on 1st down?"),
    ("plays", "What is NC A&T's success rate with 3x1 on 1st down?"),
    ("plays", "What's NC A&T's success rate in trips on 3rd and long?"),
]
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r")

env = dict(os.environ, APOLLO_MEMORY_DIR=tempfile.mkdtemp(), TERM="xterm", PATH=os.path.expanduser("~/.local/bin") + ":" + os.environ["PATH"])
master, slave = pty.openpty()
t0 = time.time()
proc = subprocess.Popen(["/bin/zsh", "-c", "apollo"], stdin=slave, stdout=slave, stderr=slave, env=env, close_fds=True)
os.close(slave)


def read_until(token: str, timeout: float) -> str:
    buf, end = "", time.time() + timeout
    while time.time() < end:
        r, _, _ = select.select([master], [], [], 0.2)
        if r:
            try:
                buf += os.read(master, 65536).decode("utf-8", "replace")
            except OSError:
                break
            if token in ANSI.sub("", buf):
                return ANSI.sub("", buf)
        elif proc.poll() is not None:
            break
    return ANSI.sub("", buf)


boot = read_until("you> ", 120)
session = {"boot": boot.strip(), "boot_seconds": round(time.time() - t0, 1), "turns": []}
for area, q in QUESTIONS:
    t1 = time.time()
    os.write(master, (q + "\n").encode())
    out = read_until("you> ", 120)
    lat = round(time.time() - t1, 2)
    lines = out.split("\n")
    # drop the echoed question and the trailing prompt
    body = "\n".join(l for l in lines if l.strip() != q and not l.strip().startswith("you>")).strip()
    session["turns"].append({"area": area, "q": q, "answer": body, "latency_s": lat})
    print(f"[{lat:>5}s] {q}\n        {body[:200]!r}", flush=True)
os.write(master, b"/quit\n")
time.sleep(1.5)
session["server_stopped_after_quit"] = subprocess.run(["pgrep", "-f", "llama-server -m"], capture_output=True).returncode != 0
Path(__file__).with_name("session.json").write_text(json.dumps(session, indent=2))
print("server stopped after quit:", session["server_stopped_after_quit"])

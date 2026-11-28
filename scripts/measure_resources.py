"""Resource usage: model file size, server memory (idle and peak, resident set size) and per-question latency over 20 UNC questions.
Starts its own llama-server on a spare port and stops it afterwards. Usage: python scripts/measure_resources.py"""
import json, os, subprocess, sys, threading, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
SERVER = os.environ.get("APOLLO_SERVER", str(HOME / ".apollo/runtime/prism-llama/build/bin/llama-server"))
MODEL = os.environ.get("APOLLO_MODEL", str(HOME / ".apollo/models/Ternary-Bonsai-1.7B-PQ2_0.gguf"))
PORT = 8099


def rss_mib(pid):
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return int(out) / 1024 if out else 0.0


def up():
    try:
        return b'"ok"' in urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2).read()
    except Exception:
        return False


cases = [json.loads(l) for l in (ROOT / "data/benchmark/unc2_test.jsonl").read_text().splitlines()][:20]
sub = ROOT / "results" / "resource_questions.jsonl"
sub.write_text("\n".join(json.dumps(c) for c in cases) + "\n")
t0 = time.time()
p = subprocess.Popen([SERVER, "-m", MODEL, "-c", "8192", "--port", str(PORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    while not up():
        if time.time() - t0 > 120:
            sys.exit("server did not start")
        time.sleep(0.5)
    load_s = time.time() - t0
    idle = rss_mib(p.pid)
    peak = [idle]
    stop = threading.Event()

    def poll():
        while not stop.is_set():
            peak[0] = max(peak[0], rss_mib(p.pid))
            time.sleep(0.1)
    th = threading.Thread(target=poll); th.start()
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    subprocess.run([sys.executable, "-m", "apollo.cli", "--url", f"http://127.0.0.1:{PORT}", "eval", "--variant", "query", "--tag", "resources",
                    "--cases", str(sub)], cwd=ROOT, env=env, capture_output=True, text=True)
    stop.set(); th.join()
finally:
    p.terminate(); p.wait()
res = json.loads((ROOT / "results/eval_resources_query.json").read_text())
lat = sorted(r["latency_s"] for r in res["rows"])
out = {"n_questions": len(lat), "model_file_mib": round(os.path.getsize(MODEL) / 2**20, 1), "server_start_to_ready_s": round(load_s, 1),
       "server_rss_idle_mib": round(idle), "server_rss_peak_mib": round(peak[0]),
       "latency_mean_s": round(sum(lat) / len(lat), 2), "latency_median_s": round(lat[len(lat) // 2], 2), "latency_max_s": round(lat[-1], 2),
       "completion": res["summary"]["task_completion"], "machine": subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()}
(ROOT / "results/resources.json").write_text(json.dumps(out, indent=2) + "\n")
print(json.dumps(out, indent=2))

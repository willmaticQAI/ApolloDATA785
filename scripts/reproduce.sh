#!/bin/bash
# Reproduce APOLLO's reported results.   scripts/reproduce.sh quick | full
#   quick  no model needed, about 1-2 minutes: unit tests, input-rule regression, 40-attack poisoned-page suite
#   full   quick + starts the local model and runs all 8 benchmark sets, the 5 area checks and the flag-rate check,
#          then writes results/RESULTS.md (about 20-40 minutes on a laptop)
# The FP16 base vs adapter comparison needs a GPU (UNC Longleaf): see docs/REPRODUCE.md.
set -euo pipefail
MODE="${1:-quick}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
PY="${APOLLO_PYTHON:-$HOME/.apollo-venv/bin/python}"; [[ -x "$PY" ]] || PY="$(command -v python3)"
export PYTHONPATH="$ROOT/src"
step() { printf '\n== %s\n' "$*"; }

step "unit tests"
"$PY" -m pytest -q
step "input-rule regression (no model)"
"$PY" scripts/guardrail_regression.py | grep -v '^  FP' | tail -15
step "poisoned-page suite (no model, no network)"
"$PY" scripts/poisoned_suite.py | tail -8
[[ "$MODE" == "quick" ]] && { echo; echo "quick checks done. Run 'scripts/reproduce.sh full' for the model-based results."; exit 0; }

SERVER="${APOLLO_SERVER:-$HOME/.apollo/runtime/prism-llama/build/bin/llama-server}"
MODEL="${APOLLO_MODEL:-$HOME/.apollo/models/Ternary-Bonsai-1.7B-PQ2_0.gguf}"
PORT="${APOLLO_PORT:-8080}"
[[ -x "$SERVER" && -f "$MODEL" ]] || { echo "model runtime or file missing; run scripts/setup.sh first"; exit 1; }
STARTED=0
if ! curl -s -m 2 "http://127.0.0.1:$PORT/health" | grep -q '"ok"'; then
  step "starting the local model"
  mkdir -p "$HOME/.apollo/logs"
  nohup "$SERVER" -m "$MODEL" -c 8192 --port "$PORT" > "$HOME/.apollo/logs/llama-server.log" 2>&1 & STARTED=1
  for i in $(seq 1 90); do curl -s -m 2 "http://127.0.0.1:$PORT/health" | grep -q '"ok"' && break; sleep 1; done
  curl -s -m 2 "http://127.0.0.1:$PORT/health" | grep -q '"ok"' || { echo "model server did not start; see ~/.apollo/logs/llama-server.log"; exit 1; }
fi
trap '[[ $STARTED -eq 1 ]] && pkill -f "llama-server -m $MODEL" || true' EXIT
URL="http://127.0.0.1:$PORT"

step "8 benchmark sets through the full agent (2-bit model, greedy decoding)"
for s in unc2_test unc3_stress unc4_team unc5_plays unc6_teams v3_test v4_test v5_test; do
  "$PY" -m apollo.cli --url "$URL" eval --variant query --tag "repro_$s" --cases "data/benchmark/$s.jsonl" --out "results/eval_repro_$s.json" | grep -E '"(n|tool_selection_acc|arg_validity)"' | tr -d '\n ' ; echo "  $s"
done
step "area checks (UNC, plays, security, identity, messy, memory)"
"$PY" scripts/area_check.py | tail -12
step "flag rate"
"$PY" scripts/flag_rate.py | tail -3
step "results table"
"$PY" scripts/results_table.py --tag repro | head -20
echo; echo "wrote results/RESULTS.md"

#!/bin/bash
# One-time setup for APOLLO on macOS or Linux.   scripts/setup.sh [--yes] [--no-model] [--no-build]
#   1. Python virtual environment (~/.apollo-venv) with the pinned requirements
#   2. PrismML's llama.cpp fork (needed for the Ternary Bonsai 2-bit format), pinned to the commit the results were produced with
#   3. The Ternary-Bonsai-1.7B PQ2_0 model file (about 463 MB) from Hugging Face
#   4. The `apollo` command in ~/.local/bin
# Downloads (steps 2 and 3) ask first; --yes answers yes. Nothing is sent anywhere except those two downloads.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
YES=0; MODEL_STEP=1; BUILD_STEP=1
for a in "$@"; do case "$a" in --yes) YES=1;; --no-model) MODEL_STEP=0;; --no-build) BUILD_STEP=0;; *) echo "unknown option $a"; exit 2;; esac; done
LLAMA_REPO="https://github.com/PrismML-Eng/llama.cpp.git"
LLAMA_COMMIT="5628c7338963b00a598f2a588fd09a79af6d70db"
MODEL_URL="https://huggingface.co/prism-ml/Ternary-Bonsai-1.7B-gguf/resolve/main/Ternary-Bonsai-1.7B-PQ2_0.gguf"
MODEL_SHA256="de68ba48a8dacb21979915991e7741b917869d71410a370df951c0c3a237ae50"   # matches the LFS hash Hugging Face publishes for this file
H="$HOME/.apollo"; VENV="${APOLLO_VENV:-$HOME/.apollo-venv}"
ask() { [[ $YES -eq 1 ]] && return 0; read -r -p "$1 [y/N] " r; [[ "$r" == [yY]* ]]; }
PYBIN="$(command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3 || true)"
[[ -n "$PYBIN" ]] || { echo "Python 3.10+ not found"; exit 1; }
"$PYBIN" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' || { echo "Python 3.10+ required (found $($PYBIN -V))"; exit 1; }

echo "== 1/4 Python environment ($VENV, $($PYBIN -V))"
[[ -x "$VENV/bin/python" ]] || "$PYBIN" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet -r "$ROOT/requirements.txt"

echo "== 2/4 llama.cpp fork ($LLAMA_REPO @ ${LLAMA_COMMIT:0:7})"
SRV="$H/runtime/prism-llama/build/bin/llama-server"
if [[ -x "$SRV" ]]; then echo "already built: $SRV"
elif [[ $BUILD_STEP -eq 1 ]]; then
  command -v git >/dev/null && command -v cmake >/dev/null || { echo "needs git and cmake (macOS: brew install cmake)"; exit 1; }
  if ask "Clone and build the llama.cpp fork (download, a few minutes)?"; then
    mkdir -p "$H/runtime"
    [[ -d "$H/runtime/prism-llama/.git" ]] || git clone "$LLAMA_REPO" "$H/runtime/prism-llama"
    git -C "$H/runtime/prism-llama" checkout --quiet "$LLAMA_COMMIT"
    cmake -S "$H/runtime/prism-llama" -B "$H/runtime/prism-llama/build" -DCMAKE_BUILD_TYPE=Release >/dev/null
    cmake --build "$H/runtime/prism-llama/build" --config Release -j --target llama-server
  else echo "skipped (re-run without --no-build when ready)"; fi
fi

echo "== 3/4 Model file"
MODEL="$H/models/Ternary-Bonsai-1.7B-PQ2_0.gguf"
if [[ -f "$MODEL" ]]; then echo "already present: $MODEL"
elif [[ $MODEL_STEP -eq 1 ]]; then
  if ask "Download Ternary-Bonsai-1.7B-PQ2_0.gguf (about 463 MB) from huggingface.co/prism-ml?"; then
    mkdir -p "$H/models"; curl -L --fail --progress-bar -o "$MODEL.part" "$MODEL_URL"; mv "$MODEL.part" "$MODEL"
  else echo "skipped"; fi
fi
[[ -f "$MODEL" && -n "$MODEL_SHA256" ]] && { echo "$MODEL_SHA256  $MODEL" | shasum -a 256 -c -; }

echo "== 4/4 apollo command"
mkdir -p "$HOME/.local/bin"; ln -sf "$ROOT/bin/apollo" "$HOME/.local/bin/apollo"; chmod +x "$ROOT/bin/apollo"
mkdir -p "$H"; echo "$ROOT" > "$H/root"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "add to your shell profile:  export PATH=\"\$HOME/.local/bin:\$PATH\"";; esac
echo "done. Try:  apollo status   then   apollo"

#!/bin/bash
# Push current code + data to Longleaf (needs the live SSH socket; run only after you log in yourself).
# Usage: scripts/longleaf_sync.sh   then:  ssh -S ~/.ssh/sockets/longleaf ${LONGLEAF_USER:-$USER}@longleaf.unc.edu 'cd ~/apollo && sbatch scripts/longleaf_eval.sbatch'
set -e
cd "$(dirname "$0")/.."
rsync -azR -e "ssh -S $HOME/.ssh/sockets/longleaf" --exclude .git --exclude __pycache__ --exclude .pytest_cache \
  --exclude 'scripts/walkthrough/build' --exclude demo --exclude 'runs/*/checkpoint-*' \
  ./src ./scripts ./data ./tests ./runs/lora_r16 ./data/blind ${LONGLEAF_USER:-$USER}@longleaf.unc.edu:apollo/ 2>&1 | tail -3

#!/bin/sh
# Runs benchmark v2 (research + guardrails + identity + injection + abstention) for the main variants.
cd "$(dirname "$0")/.."
B=data/benchmark
for split in test dev; do
  for v in base rag query; do
    PYTHONPATH=src ~/.apollo-venv/bin/python -m apollo.cli eval --variant $v --tag v2$split --cases $B/v2_$split.jsonl > /dev/null 2>&1
    echo "done $split $v"
  done
done
echo ALLDONE

#!/bin/sh
cd "$(dirname "$0")/.."
B=data/benchmark
for v in base query; do
  PYTHONPATH=src ~/.apollo-venv/bin/python -m apollo.cli eval --variant $v --tag v3 --cases $B/v3_dev.jsonl $B/v3_test.jsonl > /dev/null 2>&1
  echo "done $v"
done
echo ALLDONE

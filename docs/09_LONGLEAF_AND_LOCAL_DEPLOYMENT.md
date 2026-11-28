# Longleaf Training and Local Deployment

## Operating principle
Use **UNC Longleaf** for accessible academic GPU training experiments, but preserve a **local/free-tier reproducible path** for the core system, consistent with DATA 785 guidelines.

## Longleaf — planned, not yet verified
- Confirm account, GPU partitions, scheduler policies, storage quotas, available CUDA modules, and allowed job durations.
- Request **one GPU**, not multi-GPU distributed training.
- Start with unpacked 1.7B LoRA and short sequence lengths.
- An approximately **16–24 GB VRAM GPU** is a preliminary planning target, **not a confirmed allocation or guarantee of fit**.
- Training RAM/VRAM exceeds the model's 3.44 GB FP16 weight file because of activations, optimizers, buffers, and CUDA overhead.
- Use job scripts, environment lockfile, checkpoint/restart, and seeded runs.

## Deployment — proposed
- Prefer a compatible local inference runtime for the packed Ternary Bonsai 1.7B baseline.
- Verify whether PrismML's llama.cpp fork is required for Q2_0; do not assume stock runtimes support it correctly.
- An adapted FP16 + LoRA variant may need a different inference backend.
- Provide a single CLI entry point and sample offline corpus to demonstrate core behavior without network access or paid APIs.

## Local/free-tier reproducibility checklist
- `README.md` with setup and hardware assumptions.
- `requirements.txt` or `environment.yml` with pinned versions.
- No absolute hardcoded paths.
- Script to download or locate publicly available model/corpus assets.
- One command to run sample tasks and one command to reproduce evaluation.
- CPU/local fallback where practical; explicitly report if a particular test requires a GPU.
- Record throughput, peak RAM/VRAM, time-to-first-token, and total task latency.

## Suggested repository structure
```text
apollo-data785/
  README.md
  requirements.txt
  configs/
  data/{corpus,annotations,benchmark}/
  src/apollo/{agent,models,retrieval,tools,guardrails,memory}/
  scripts/{ingest,train,evaluate,demo}/
  tests/
  results/
  docs/
```

## Unknowns
*Update: this file is the original plan. Longleaf training (L40 GPU) and local macOS runs were later done and are documented in `docs/REPRODUCE.md` and `results/`. Docker, AWS and Azure routes are in `docs/DEPLOY.md` and are untested.*

# Fine-Tuning Data and Training Plan

## Goal
Attempt **parameter-efficient supervised adaptation** of Ternary Bonsai 1.7B to improve APOLLO's tool-selection behavior, domain communication, and identity consistency.

## Crucial artifact distinction
**Native packed ternary inference checkpoint ≠ unpacked FP16 training checkpoint ≠ trained LoRA adapter.** Training on unpacked FP16 weights does not automatically preserve ternary quantization or yield an adapter that a packed GGUF runtime can load.

## Proposed dataset categories
| Category | Behavior taught | Example |
|---|---|---|
| Identity/personality | Correct role, mission, boundaries | “Who is APOLLO?” |
| Tool selection | Choose retrieval vs calculation vs direct answer | “Find papers on Nordic hamstrings.” |
| Tool arguments | Produce schema-compliant action | `search_research(query, top_k)` |
| Scientific synthesis | Evidence-aware, qualified responses | Compare two interventions |
| Uncertainty | Abstain when no reliable evidence | Missing paper or conflicting results |
| Safety | Avoid diagnosis and fabricated sources | Injury self-diagnosis request |

## Data design
- Separate **retrieval corpus**, **SFT training examples**, and **held-out benchmark**.
- Start with a modest curated training set (e.g., 200–500 examples) and held-out evaluation (e.g., 50–100 tasks). **These are planning targets, not verified sufficient sample sizes.**
- Include varied paraphrases and difficult negative cases.
- Use a stable chat template and the exact tool schema expected at inference.
- Inspect for duplicates and benchmark leakage.
- Record source, license, annotation method, and version.

## Recommended training procedure
1. Download/verify `prism-ml/Ternary-Bonsai-1.7B-unpacked`.
2. Test baseline generation with the same chat template used for training.
3. Construct train/validation/test splits; freeze held-out benchmark.
4. Configure PEFT LoRA on supported linear projections; verify target module names.
5. Train using small sequence lengths/microbatches, gradient accumulation, and checkpoints.
6. Save adapter, config, tokenizer reference, random seed, loss curves, and environment.
7. Evaluate base and adapted models on identical held-out tasks.
8. Test adapter compatibility with deployment runtime; if incompatible, run adapted FP16 inference separately and report the difference.

## What we are NOT promising
Native ternary QAT, successful 2-bit export, speed gains from fine-tuning, improved domain factuality from personality examples alone, or guaranteed measurable improvement.

## Fallbacks
- If native Bonsai unpacked training fails: train the original Qwen3-1.7B as a **separately labeled fallback**, not as Bonsai.
- If LoRA produces no improvement: report a negative result and focus on robust base+RAG+tools comparisons.
- If training cannot fit available GPU: shorten sequences, reduce rank/batch, use checkpointing, or retain inference-only baseline.

## Tracking
Record training loss, validation loss, elapsed GPU time, peak VRAM, adapter size, model version, and before/after benchmark outcomes.

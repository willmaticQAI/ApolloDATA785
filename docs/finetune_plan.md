# Fine-tuning plan (LoRA, prepared but not run)

## Goal
Teach the 1.7B model, from examples, to (1) emit the structured `unc_query` / `calculate` call itself, (2) turn the tool result into the final answer
without altering numbers, (3) say "I don't have that" when the lookup fails, and (4) decline other schools, injections, out-of-scope and medical requests.
Today rules and a forced lookup do part of this; the model sometimes skips the lookup. Success = better first-run results on the fresh sets with the same scoring.

## Data (built, `scripts/make_sft_data.py` -> `data/sft/`; now about 940 questions / 1,530 training turns including team-analytics tool calls)
- Answers come from the real lookup code on the scraped UNC files, not from a model.
- Kinds: lookups, lookup errors (seasons not in the data), arithmetic, identity, and declines. Counts are in `data/sft/leakage_report.json`.
- New question templates, written separately from the benchmark ones.
- Leakage check: each training question is compared with all 444 benchmark questions; exact or near matches (token overlap >= 0.6) are dropped (18 dropped).
- Limits: templated and small (about 500 questions, about 800 training turns), so it teaches format more than new knowledge. Numbers in training answers are the same UNC data the
  benchmark is scored on, so the benchmark tests whether the model passes questions correctly, not whether it memorized numbers. Keep it that way: the model should never be asked to recall numbers itself.

## Plan
1. (Model id checked on Hugging Face: it exists, is public, Apache-2.0, Qwen3 architecture, ChatML-style template with `<|im_end|>` as end token. Still to check: that llama-server's template produces the same prompt text.) Verify the model id (`prism-ml/Ternary-Bonsai-1.7B-unpacked`, from my research notes), the tokenizer chat template, and that the template matches what llama-server uses. A mismatch would silently hurt results.
2. Train LoRA (rank 16, 3 epochs) on Longleaf: `scripts/train_lora.py`, `scripts/longleaf_sft.sbatch`.
3. Evaluate the adapted FP16 model on the same benchmarks before any size claims.
4. Size question (open): the adapter is separate and small; merging into FP16 and re-quantizing to the 2-bit file is not an established path for this model. Report what happens either way.
5. Compare on the 66 UNC questions and the fresh guardrail sets, and write a new untouched set for the final number.

## Out of scope
Quantization-aware training and custom low-bit export (per the project charter).

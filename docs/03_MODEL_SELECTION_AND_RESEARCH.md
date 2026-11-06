# Model Selection and Fine-Tuning Research

## Decision for DATA 785
**Recommended initial model: PrismML Ternary Bonsai 1.7B.** Rationale: smallest practical training experiment, modest packed inference footprint, and lower Longleaf resource burden than 4B/8B. **Future QAI Lab candidate:** Ternary Bonsai 4B, not a class deliverable.

## Six models considered
The research dossier compares 1-bit Bonsai and Ternary Bonsai at 1.7B, 4B, and 8B. All are Qwen3-derived architectures. These are vendor/model-card figures in the supplied research, **not APOLLO benchmark results**.

| Model | Shipped low-bit GGUF size | Unpacked FP16 approx. | Research-dossier benchmark average |
|---|---:|---:|---:|
| Bonsai 1.7B (binary) | 0.24 GB | 3.44 GB | 49.60 |
| Ternary Bonsai 1.7B | 436 MiB | 3.44 GB | 58.47* |
| Bonsai 4B (binary) | 0.57 GB | 8.04 GB | 62.72 |
| Ternary Bonsai 4B | 1,020 MiB | 8.04 GB | 70.7 |
| Bonsai 8B (binary) | 1.15 GB | 16.38 GB | 70.5 |
| Ternary Bonsai 8B | 2.03 GiB | 16.38 GB | 75.5 |

*Dossier flags a discrepancy: 57.5 in a whitepaper summary vs 58.47 in a current model card. Scores are means of a vendor benchmark suite, not sports science scores and not necessarily directly comparable with other evaluations.*

## Quantization distinction
- Binary Bonsai: signed binary weight codes, shared group scales; GGUF Q1_0.
- Ternary Bonsai: {-scale, 0, +scale}; GGUF Q2_0 as shipped.
- Theoretical information content is not equal to shipped file size, total RAM, or actual tokens/sec.
- Native kernel/runtime support must be tested; a model loading successfully does not prove correct inference.

## Critical fine-tuning finding
The supplied research dossier reports **no official PrismML fine-tuning recipes** for these six generation-1 models. The **unpacked FP16** safetensors can be loaded by ordinary Hugging Face tooling and adapted using LoRA. However, adapting dequantized weights does **not** automatically preserve binary/ternary weights or yield a deployable native low-bit checkpoint. Re-quantization to the original format at comparable quality is not established.

## Viable routes
1. **Preferred class experiment:** LoRA on Ternary Bonsai 1.7B *unpacked* FP16; evaluate adapted model + adapter through a compatible runtime.
2. **Fallback if training unstable:** LoRA on parent Qwen3-1.7B, clearly labeled as a **different backbone**; compare cautiously and do not describe it as fine-tuned Bonsai.
3. **Baseline deployment:** Native packed Ternary Bonsai 1.7B through a confirmed compatible runtime; treat it as a distinct artifact from the adapted FP16 variant.
4. **Out of scope:** custom quantization-aware training, STE, bit-flip training, or a native low-bit export pipeline.

## Model links listed in supplied research
- https://huggingface.co/prism-ml/Ternary-Bonsai-1.7B-gguf
- https://huggingface.co/prism-ml/Ternary-Bonsai-1.7B-unpacked
- https://huggingface.co/prism-ml/Bonsai-1.7B-gguf

## Validation gates
Confirm tokenizer/chat template, generation sanity on domain prompts, tool-call syntax reliability, supported runtime/format, VRAM/RAM, and license terms before implementation claims.

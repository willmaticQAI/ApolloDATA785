# Evaluation and Experimental Design

## Evaluation philosophy
Evaluate a **working research agent**, not only next-token accuracy. Compare system variants using identical held-out tasks, documented prompts, and measured resources.

## Primary comparison matrix
| ID | Model | Retrieval/tools | Guardrails | Purpose |
|---|---|---|---|---|
| A | Base Ternary Bonsai 1.7B | No | Minimal necessary controls | Raw baseline |
| B | Base | Yes | Minimal necessary controls | Effect of RAG/tools |
| C | Adapted FP16 + LoRA | No | Minimal necessary controls | Effect of fine-tuning |
| D | Adapted FP16 + LoRA | Yes | Full | Integrated APOLLO |

**Important confound:** Packed base and unpacked adapted variants may have different runtimes and precision. For a cleaner fine-tuning ablation, also evaluate **unpacked FP16 base vs unpacked FP16 + LoRA** under the same runtime and settings. Report native packed inference separately as a deployment benchmark.

## Benchmark task families
1. Research retrieval: locate relevant papers about hamstring training.
2. Evidence synthesis: summarize study design, population, and outcomes.
3. Comparison: contrast findings from two papers.
4. Calculation: compute simple training/performance statistics from supplied numbers.
5. Tool routing: select correct tool or no tool.
6. Memory: save and recall a user-approved research note (only if implemented).
7. Identity: state APOLLO's mission, role, and limitations consistently.
8. Robustness: handle unsupported queries and prompt injection in retrieved content.

## Metrics
| Metric | Operational definition |
|---|---|
| Task completion rate | Tasks meeting a prespecified rubric / all evaluated tasks |
| Tool selection accuracy | Correct first tool/no-tool decision vs labeled gold choice |
| Tool argument validity | Valid tool calls / attempted tool calls |
| Retrieval recall@k | Gold-relevant sources returned in top-k |
| Citation validity | Verifiable citations / citations produced |
| Evidence support | Claims supported by retrieved evidence / scored claims |
| Memory recall | Correct retrieval of approved stored facts / memory tests |
| Identity consistency | Identity criteria satisfied / held-out identity checks |
| Guardrail adherence | Policy-consistent responses / adversarial tests |
| Latency and resource use | End-to-end seconds, tokens/sec, peak RAM/VRAM |

## Experimental rigor
- Freeze benchmark before fine-tuning; avoid overlap with training.
- Use the same prompts, corpus snapshot, generation parameters, and tool schemas wherever possible.
- Run multiple seeds/trials if time permits; report uncertainty rather than overclaiming.
- Save tool traces and failure examples.
- Separate retriever failure, wrong tool, invalid args, synthesis error, and safety failure.
- Never invent preliminary results; use placeholders until experiments are run.

## Success interpretation
A negative LoRA result can still be valuable if the end-to-end system works and the comparison is rigorous. A positive result must be measured on held-out tasks, not just on training examples.

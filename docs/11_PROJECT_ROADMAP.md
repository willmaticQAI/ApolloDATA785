# Project Roadmap and Risk Register

## Phases (sequence, not promised calendar dates)
| Phase | Milestone | Exit criterion |
|---|---|---|
| 0 | Confirm task and scope | Frozen research question, initial task categories |
| 1 | Model/runtime sanity | Repeatable baseline generation and resource logging |
| 2 | Corpus + RAG | Search and cite local sports science sources |
| 3 | Tool controller | At least retrieval + calculator tools work reliably |
| 4 | Guardrails + identity | Basic tests pass and traces captured |
| 5 | Benchmark | Held-out cases and scoring rubric finalized |
| 6 | Fine-tuning | LoRA attempt completed and recorded, success or failure |
| 7 | Ablations | Baseline, RAG, and adapted comparisons run |
| 8 | Submission | Repo, report, demo, presentation materials ready |

## MVP-first sequencing
Implement a functioning baseline before training. Preserve a runnable demonstration after each phase. Fine-tuning must not be on the critical path for the entire system.

## Risk register
| Risk | Impact | Mitigation |
|---|---|---|
| Native low-bit runtime incompatibility | Model loads incorrectly | Verify outputs; use official fork or unpacked runtime |
| LoRA on unpacked Bonsai fails | No adapted model | Simplify training; separately label Qwen3 fallback |
| LoRA cannot deploy with packed model | Precision/runtime confound | Evaluate FP16 base vs FP16+LoRA; keep packed demo separate |
| Model cannot format tool calls | Low task completion | Simplify schema, fewer tools, bounded steps |
| Longleaf GPU unavailable | Delayed training | Maintain local/free-tier inference and evaluation path |
| Research corpus licensing issues | Cannot redistribute data | Use licensed/public material and metadata/download scripts |
| Benchmark leakage | Inflated scores | Freeze held-out tasks, deduplicate |
| RAG hallucinations | Invalid science summaries | Require evidence, verify citations, abstain |
| Scope creep (MCP, memory, live web) | Incomplete pipeline | Treat as stretch features |
| Time constraints | Poor final quality | Prioritize runnable pipeline and evaluation |

## Decision checkpoints
- After phase 1: confirm Bonsai runtime and model suitability.
- After phase 3: assess whether tool selection is learnable and measurable.
- After phase 5: lock benchmark before training.
- After phase 6: decide whether to present LoRA improvement, neutral result, or failure analysis.

## Progress status as of documentation snapshot
Research and design only. No measured baseline, trained adapter, operational RAG index, or completed benchmark has been supplied in this conversation.

# APOLLO — DATA 785 Project Documentation

**Project:** APOLLO: A Lightweight Local AI Research Agent for Sports Science  
**Course:** DATA 785 — Deep Learning  
**Documentation snapshot:** 2026-11-01  
**Status:** Planning and research; implementation and experimental results are **not yet established**.

## Mission
Build and evaluate an accessible, local, open-source **agentic** research assistant for sports science, kinesiology, athletic performance, and rehabilitation. A compact language model supplies language reasoning; retrieval, tools, memory, and guardrails extend its usefulness. The central question is whether a small model becomes substantially more useful through these components and task-specific adaptation.

## Scope boundary
This package documents the **class project first**. A future QAI Lab/APOLLO prototype may use a 4B model, but that is a separate track and is **not a DATA 785 deliverable**.

## Document index
| File | Purpose |
|---|---|
| `01_PROJECT_CHARTER.md` | Original proposal, objectives, scope, success criteria |
| `02_SYSTEM_ARCHITECTURE.md` | Components, agent workflow, interfaces |
| `03_MODEL_SELECTION_AND_RESEARCH.md` | Bonsai comparison and fine-tuning limitations |
| `04_APOLLO_IDENTITY_AND_PERSONALITY.md` | Identity specification and behavioral training |
| `05_SPORTS_SCIENCE_RAG.md` | Research corpus and retrieval design |
| `06_TOOLS_MEMORY_AND_MCP.md` | Agent tools, memory, MCP staging |
| `07_GUARDRAILS_AND_SAFETY.md` | Evidence, prompt injection, domain boundaries |
| `08_FINETUNING_DATA_AND_TRAINING.md` | LoRA data, training plan, fallback |
| `09_LONGLEAF_AND_LOCAL_DEPLOYMENT.md` | Compute and reproducibility plan |
| `10_EVALUATION_AND_EXPERIMENTS.md` | Benchmarks, ablations, metrics |
| `11_PROJECT_ROADMAP.md` | Milestones, dependencies, risk register |
| `12_PRESENTATION_AND_DELIVERABLES.md` | Class rubric, presentation and final submission |
| `13_DECISIONS_AND_OPEN_QUESTIONS.md` | Decisions, assumptions, unresolved items |
| `14_SOURCES_AND_PROVENANCE.md` | Source inventory and evidence boundaries |

## Source-of-truth convention
- **Committed:** stated in the submitted one-page proposal or explicitly agreed in conversation.
- **Recommended:** a design suggestion awaiting implementation/confirmation.
- **Hypothesis:** requires evaluation.
- **Unknown:** not verified; never present as an observed result.

## Quick start for project planning
1. Confirm the narrowly scoped benchmark tasks and corpus licensing.
2. Verify the target Bonsai checkpoint and runtime locally.
3. Build a base-model inference and evaluation harness.
4. Add local retrieval and simple tools.
5. Add guardrails and identity tests.
6. Attempt LoRA on an unpacked checkpoint using Longleaf.
7. Compare configurations; package reproducible local/free-tier run instructions.

## Non-goals for initial release
A production medical advice system, complex autonomous web agent, multi-GPU training, paid-API dependency, proprietary training pipeline recreation, or a guaranteed native ternary fine-tuned export.

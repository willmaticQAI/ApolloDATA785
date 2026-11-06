# Decisions, Assumptions, and Open Questions

## Committed by submitted proposal
- APOLLO is a local, lightweight **agentic sports science research assistant**.
- Domains include sports science, kinesiology, athletic performance, rehabilitation.
- Bonsai backbone; tools, retrieval, persistent memory and MCP are intended capabilities.
- Separate research corpus and tool-use instruction dataset.
- Held-out custom benchmark and before/after adaptation comparison.
- Open-source, reproducible, no paid-API requirement.

## Agreed direction in discussion
- Focus **only on DATA 785 class project** at present.
- Keep class model small and training inexpensive/free where possible.
- Use **Ternary Bonsai 1.7B** as the initial class recommendation.
- Build RAG and guardrails; **attempt** fine-tuning.
- Include APOLLO identity/personality behavior in supervised examples.
- Use Longleaf for training if feasible; maintain local/free-tier core path.
- Future QAI Lab may test Ternary Bonsai 4B; not current scope.

## Recommended but not locked
- Exact number of corpus papers and annotation examples.
- Tool API schemas, vector database, embedding model.
- LoRA rank, learning rate, context length, epochs.
- Identity tone beyond professional evidence-based assistance.
- Memory implementation and whether MCP is in MVP.
- Evaluation scoring thresholds and number of trials.

## Open questions requiring answers
1. Which specific papers/open datasets will seed the corpus, and can they be redistributed?
2. What Longleaf GPU partitions, quotas, and time limits are actually available?
3. Which runtime reliably supports native Ternary Bonsai 1.7B Q2_0?
4. Can the unpacked Bonsai checkpoint be adapted with standard PEFT on the allocated GPU?
5. How will we compare FP16+LoRA with the packed native model without confounding precision/runtime?
6. What exact personality traits should APOLLO express beyond identity, clarity, and scientific caution?
7. Is persistent memory part of the class MVP or a stretch goal?
8. Is MCP a demonstrated extension or only documented architecture?
9. What minimum success thresholds are realistic for the benchmark?
10. What are the actual class deadlines and presentation date? Not supplied here.

## Research hypothesis, not a claim
RAG/tools may improve task completion and evidence grounding; fine-tuning may improve structured tool use and identity consistency. Both must be tested rather than assumed.

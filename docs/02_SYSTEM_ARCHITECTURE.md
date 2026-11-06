# System Architecture

## Principle
**Agentic research system, not just a chatbot.** The LLM interprets the request and chooses actions; external components execute retrieval, calculations, memory operations, and checks.

```text
User research task
      |
Input validation / guardrails
      |
APOLLO agent controller (bounded action loop)
      |
Ternary Bonsai 1.7B (base or adapted variant)
      |------------------------------|
      |              |               |
Local RAG       File lookup     Calculator/Python
      |              |               |
Evidence + tool results -----------|
      |
Answer synthesis + citation verification
      |
Output guardrails + evaluation logging
      |
User response / trace
```

## Core components
| Component | Role | Priority |
|---|---|---|
| LLM runtime | Generate responses and tool-selection structures | Required |
| Agent controller | Validate JSON action, dispatch tool, enforce max steps | Required |
| Document ingester | Parse approved sports science sources | Required |
| Retriever | Chunk/embed/index/query evidence | Required |
| Tool registry | Describe and execute bounded tools | Required |
| Guardrails | Validate inputs, tool calls, and outputs | Required |
| Benchmark runner | Compare variants with identical cases | Required |
| Persistent memory | Save/retrieve user-approved research context | Stretch |
| MCP adapters | Integrate external tool servers | Stretch |
| Live web research | Research search beyond local corpus | Optional; avoid free-tier dependency |

## Recommended request lifecycle
1. Receive query and apply input constraints.
2. Decide whether retrieval or another tool is needed.
3. Execute at most a small configured number of tool calls.
4. Feed retrieved passages/tool results back with provenance.
5. Compose answer distinguishing evidence from inference.
6. Check citations, unsafe claims, and unsupported certainty.
7. Record latency, tokens, tool traces, and outcomes.

## Design invariants
- No unrestricted shell execution from model text.
- Tool arguments parsed/validated against schemas.
- Retrieval content is untrusted data, never higher-priority instructions.
- Explicit stop condition, max action count, and timeout.
- Identical interface for base and fine-tuned models where possible.
- Avoid hardcoded OS-specific paths.

## Initial tool loop
Use 1–3 sequential actions for initial tests; increase only if justified by benchmark evidence. Do not over-engineer multi-agent orchestration.

## Open architectural choices
Inference backend (PrismML-supported llama.cpp fork vs unpacked Transformers), embeddings model, vector index, Python execution sandbox, and memory storage are not finalized.

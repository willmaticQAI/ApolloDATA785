# Tools, Memory, and MCP Plan

## Original proposal scope
The one-pager names file retrieval, research search, calculation, Python analysis, persistent memory, and MCP integrations. These are **planned capabilities**, not confirmed working features.

## Prioritized tools
| Tool | Initial implementation | Priority |
|---|---|---|
| `search_research` | Search local indexed corpus | Required |
| `open_document` | Fetch identified excerpt/section | Required |
| `calculate` | Safe bounded arithmetic/statistical formulas | Required |
| `analyze_table` | Whitelisted Python/pandas operations on local approved data | Recommended |
| `search_files` | Find local corpus filenames/metadata | Recommended |
| `memory_write` / `memory_search` | User-approved notes in local store | Stretch |
| MCP integration | Adapter for an external MCP server | Stretch |
| Live research search | Optional; must not be required for free-mode demo | Stretch |

## Example structured action
```json
{
  "tool": "search_research",
  "arguments": {"query": "eccentric hamstring strength intervention", "top_k": 3}
}
```

## Tool selection supervision
Create examples where the right response is **tool invocation**, **direct response**, **request for clarification**, or **abstention**. Include negative examples that should *not* call tools.

## Controller requirements
- Strict JSON schema, bounded argument lengths and types.
- Tool whitelist and maximum number of steps.
- Timeouts, structured errors, and trace logging.
- Explicit prevention of arbitrary file writes and unrestricted code execution.
- Tools execute in a controlled application process, not through unvalidated LLM text.

## Memory policy
Memory should store user-approved project notes or references, not unconsented sensitive athlete/medical information. Make it inspectable, correctable, and deletable. Benchmark memory recall separately from research retrieval. A simple SQLite/JSON store may suffice.

## MCP staging
MCP is part of the original ambition but should be added only after a working local tool registry. It is not necessary to claim MCP support to satisfy the core agentic hypothesis.

## Failure fallback
Reduce tool count, simplify schemas, use one-step tasks, or pre-route certain requests if model reliability is poor. These fallbacks are consistent with the submitted proposal.

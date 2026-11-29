"""Rules-only stand-in for the language model, used where the model server cannot run (for example Vercel's short-lived functions).

The real model's job in APOLLO is routing: for a UNC question it emits {"tool": "unc_query", ...} and then repeats the tool's answer.
This stand-in does exactly that with no model, so the guardrails, the rule-based parser, the data and the verbatim answers are the
same code as in the full system. What it cannot do: handle a question the parser does not understand (it reports that the data
doesn't cover it instead of improvising) or answer anything free-form. It is labeled "rules-only mode" wherever it is used.
"""
from __future__ import annotations

import json
import re


class RulesOnlyLLM:
    name = "rules-only (no language model)"

    def available(self) -> bool:
        return True

    def chat(self, messages):
        last = messages[-1]["content"]
        if any(m["role"] == "assistant" for m in messages):          # a tool result came back
            m = re.search(r"<evidence[^>]*>(.*)</evidence>", last, re.S)
            if m:
                try:
                    res = json.loads(m.group(1))
                    if isinstance(res, dict) and res.get("answer"):
                        return json.dumps({"final": str(res["answer"])})
                except ValueError:
                    pass
            return json.dumps({"final": "I don't have that in the UNC data."})
        return json.dumps({"tool": "unc_query", "arguments": {"question": last}})

"""LLM backends. Anything exposing `chat(messages) -> str` works.

`LlamaServerLLM` talks to a llama.cpp-style OpenAI-compatible server (free, local).
`ScriptedLLM` replays canned replies so the pipeline can be tested without a model.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Dict, List


class LlamaServerLLM:
    def __init__(self, url: str = None, temperature: float = 0.0,
                 max_tokens: int = 400, timeout: float = 120.0):
        self.url = url or os.environ.get("APOLLO_SERVER_URL", "http://127.0.0.1:8080")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.last_latency_s = 0.0
        key = os.environ.get("APOLLO_SERVER_KEY")      # for a model server started with --api-key (a remote host)
        self._auth = {"Authorization": f"Bearer {key}"} if key else {}

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{self.url}/health", headers=self._auth), timeout=4) as r:
                return r.status == 200
        except Exception:
            return False

    def chat(self, messages: List[Dict[str, str]]) -> str:
        payload = {"messages": messages, "temperature": self.temperature,
                   "max_tokens": self.max_tokens}
        req = urllib.request.Request(
            f"{self.url}/v1/chat/completions", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", **self._auth}, method="POST")
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            body = json.loads(r.read())
        self.last_latency_s = time.time() - t0
        return body["choices"][0]["message"]["content"].strip()


class ScriptedLLM:
    def __init__(self, replies: List[str]):
        self.replies = list(replies)
        self.calls: List[List[Dict[str, str]]] = []

    def chat(self, messages: List[Dict[str, str]]) -> str:
        self.calls.append(messages)
        return self.replies.pop(0) if self.replies else '{"final": "(no scripted reply)"}'

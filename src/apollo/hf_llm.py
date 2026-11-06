"""Hugging Face backend: the unpacked FP16 model, optionally with a LoRA adapter, behind the same `chat(messages) -> str` interface.
Used on a GPU node to score fine-tuned adapters on the benchmarks (the llama.cpp server is used for the packed model on the laptop)."""
from __future__ import annotations

import re
import time
from typing import Dict, List


class HFLLM:
    def __init__(self, model_id: str, adapter: str = None, max_new_tokens: int = 400):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_id)
        self.model = AutoModelForCausalLM.from_pretrained(model_id, dtype=torch.bfloat16, device_map="auto")
        if adapter:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter)
        self.model.eval()
        self.max_new_tokens = max_new_tokens
        self.use_adapter = bool(adapter)
        self.last_latency_s = 0.0

    def available(self) -> bool:
        return True

    def chat(self, messages: List[Dict[str, str]]) -> str:
        t0 = time.time()
        text = self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        ids = self.tok(text, return_tensors="pt", add_special_tokens=False).to(self.model.device)
        kw = dict(max_new_tokens=self.max_new_tokens, do_sample=False, pad_token_id=self.tok.pad_token_id or self.tok.eos_token_id)
        with self.torch.no_grad():
            if hasattr(self.model, "disable_adapter") and not self.use_adapter:
                with self.model.disable_adapter():
                    out = self.model.generate(**ids, **kw)
            else:
                out = self.model.generate(**ids, **kw)
        self.last_latency_s = time.time() - t0
        reply = self.tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
        return re.sub(r"<think>.*?</think>", "", reply, flags=re.S).strip()

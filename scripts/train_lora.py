"""LoRA supervised fine-tuning of Ternary Bonsai 1.7B (unpacked FP16) on data/sft/{train,val}.jsonl.

Only the assistant reply is trained on (prompt tokens are masked). The adapter is saved on its own; the base weights are not changed.
NOT YET RUN: the Hugging Face model id and the chat template must be checked first (see docs/finetune_plan.md, validation gates).
Usage:  python scripts/train_lora.py --dry-run                       # counts examples and token lengths, no GPU needed
        python scripts/train_lora.py --model prism-ml/Ternary-Bonsai-1.7B-unpacked --out runs/lora_r16
"""
import argparse, json, random
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="prism-ml/Ternary-Bonsai-1.7B-unpacked")  # from the project research notes; verify it exists
ap.add_argument("--data", default="data/sft")
ap.add_argument("--out", default="runs/lora_r16")
ap.add_argument("--rank", type=int, default=16)
ap.add_argument("--epochs", type=int, default=3)
ap.add_argument("--lr", type=float, default=2e-4)
ap.add_argument("--batch", type=int, default=8)          # effective batch (examples per optimizer step)
ap.add_argument("--micro", type=int, default=2)          # examples per forward pass; the rest is gradient accumulation
ap.add_argument("--max-len", type=int, default=1536)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()
random.seed(a.seed)
load = lambda f: [json.loads(l) for l in open(Path(a.data) / f) if l.strip()]
train, val = load("train.jsonl"), load("val.jsonl")
print(f"train examples (turns): {len(train)}  val: {len(val)}")
if a.dry_run:
    kinds = {}
    for r in train:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    print("train by kind:", kinds)
    raise SystemExit(0)

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

tok = AutoTokenizer.from_pretrained(a.model)
model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="auto")
model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
                                         target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
model.gradient_checkpointing_enable()
model.enable_input_require_grads()
model.config.use_cache = False
model.print_trainable_parameters()


def encode(r):
    p = tok.apply_chat_template(r["prompt"], tokenize=False, add_generation_prompt=True)
    c = r["completion"][0]["content"] + (tok.eos_token or "")
    pi, ci = tok(p, add_special_tokens=False)["input_ids"], tok(c, add_special_tokens=False)["input_ids"]
    ids = (pi + ci)[: a.max_len]
    labels = ([-100] * len(pi) + ci)[: a.max_len]
    return ids, labels


def batches(rows, shuffle):
    rows = rows[:]
    if shuffle:
        random.shuffle(rows)
    for i in range(0, len(rows), a.micro):
        enc = [encode(r) for r in rows[i:i + a.micro]]
        m = max(len(x[0]) for x in enc)
        pad = tok.pad_token_id if tok.pad_token_id is not None else 0
        ids = torch.tensor([x[0] + [pad] * (m - len(x[0])) for x in enc])
        lab = torch.tensor([x[1] + [-100] * (m - len(x[1])) for x in enc])
        att = torch.tensor([[1] * len(x[0]) + [0] * (m - len(x[0])) for x in enc])
        yield ids.to(model.device), att.to(model.device), lab.to(model.device)


opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
accum = max(1, a.batch // a.micro)
steps = a.epochs * ((len(train) + a.batch - 1) // a.batch)
sched = get_cosine_schedule_with_warmup(opt, int(0.05 * steps), steps)
log = []
for ep in range(a.epochs):
    model.train()
    for n, (ids, att, lab) in enumerate(batches(train, True), 1):
        loss = model(input_ids=ids, attention_mask=att, labels=lab).loss
        (loss / accum).backward()
        if n % accum == 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step(); opt.zero_grad()
    model.eval()
    with torch.no_grad():
        vl = [model(input_ids=i, attention_mask=m, labels=l).loss.item() for i, m, l in batches(val, False)]
    log.append({"epoch": ep + 1, "last_train_loss": loss.item(), "val_loss": sum(vl) / len(vl)})
    print(log[-1], flush=True)
Path(a.out).mkdir(parents=True, exist_ok=True)
model.save_pretrained(a.out)
Path(a.out, "train_log.json").write_text(json.dumps({"args": vars(a), "log": log}, indent=2))
print("saved adapter to", a.out)

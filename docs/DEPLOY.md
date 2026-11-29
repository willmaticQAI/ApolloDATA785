# Running APOLLO: terminal, browser, Docker, AWS, Azure, Vercel

APOLLO needs about **2 GB of RAM** (the model server uses ~1.4 GB), a CPU only, and **no API key or GPU**. Pick the route that fits.

> Status of each route: macOS terminal and browser UI, and the rules-only Vercel handler (tested through a local copy of the same function), were run on the author's laptop. The **Dockerfile, AWS and Azure steps below were written but not yet run end to end** (Docker was not available when they were written); treat them as untested until you see the health check pass.

## A. Local, terminal (macOS or Linux)
```bash
scripts/setup.sh && apollo          # see docs/REPRODUCE.md
```
`scripts/setup.sh` also works on Linux (needs `git`, `cmake`, a C++ compiler, Python 3.10+). On Windows use WSL2 (Ubuntu) and the same commands.

## B. Local, browser UI (when a terminal chat is not an option)
```bash
scripts/setup.sh                                  # once
apollo status || nohup apollo >/dev/null 2>&1 &   # or just start the model server: llama-server -m <model.gguf> -c 8192 --port 8080
PYTHONPATH=src python -m apollo.web               # open http://127.0.0.1:8000
```
The page has the chat, a **Show your work** panel (guardrail result, the tool the model chose, the data returned), a **Results** tab (blind-test and ablation numbers) and an **About** tab. Chats are kept in memory only.
Options: `APOLLO_WEB_ACCESS_CODE=...` (asks for it, any user name), `APOLLO_WEB_RATE` (questions per minute per client, default 12), `--host 0.0.0.0 --port N`.

## C. Docker (any machine with Docker)
```bash
docker build -t apollo .          # ~5 min: compiles the pinned llama.cpp fork, downloads and hash-checks the 463 MB model
docker run --rm -p 8000:8000 -e APOLLO_WEB_ACCESS_CODE=choose-a-code apollo     # http://localhost:8000
```
The image holds the model, the server and the parsed data (not the 488 MB of raw scraped pages). Give the container at least 2 GB of memory.

## D. AWS (one small VM, no managed services)
1. EC2 > Launch instance: Ubuntu 24.04, **t3.large** (2 vCPU, 8 GB) or t3.medium (4 GB), 20 GB disk. Security group: allow TCP 22 from your IP and TCP 8000 (or 80/443 behind your own proxy).
2. SSH in, then:
```bash
sudo apt-get update && sudo apt-get install -y docker.io git
git clone <repo-url> apollo && cd apollo
sudo docker build -t apollo .
sudo docker run -d --restart unless-stopped -p 8000:8000 -e APOLLO_WEB_ACCESS_CODE=choose-a-code --name apollo apollo
```
3. Open `http://<public-ip>:8000`. Stop the instance when you are done; a t3.large is a few cents per hour, so delete it after grading.
Alternative without Docker: the same VM with `scripts/setup.sh --yes && PYTHONPATH=src python -m apollo.web --host 0.0.0.0`.

## E. Azure (one small VM)
```bash
az group create -n apollo-rg -l eastus
az vm create -g apollo-rg -n apollo-vm --image Ubuntu2404 --size Standard_B2ms --admin-username azureuser --generate-ssh-keys --public-ip-sku Standard
az vm open-port -g apollo-rg -n apollo-vm --port 8000
ssh azureuser@<public-ip>        # then run the same Docker commands as in D
```
Standard_B2ms is 2 vCPU and 8 GB. Delete everything afterwards: `az group delete -n apollo-rg`. (Azure Container Apps also works with the same image; give it 2 vCPU and 4 GiB.)

## F. Vercel (hosted demo: full model, with a rules-only fallback)
Vercel's functions are short-lived and small, so the model server (about 1.4 GB, always on) cannot run there. With no model server configured the repo deploys to Vercel in **rules-only mode**; with `APOLLO_SERVER_URL` and `APOLLO_SERVER_KEY` set (see the hybrid paragraph below) it runs the **full system** and uses rules-only mode only as a fallback when the server is down. Rules-only mode: `api/index.py` serves the page and the API, and `apollo.rules_llm.RulesOnlyLLM` stands in for the language model by sending every question to `unc_query`. The guardrails, rule-based parser, UNC data (about 37 MB without the raw scraped pages) and verbatim answers are the same code as the full system. A banner on the page says which mode it is in.

What this mode scores, with the model removed (`--variant rules`, no model needed): blind set 89.5% after the post-hoc fixes, the same as the full system on those fixes (51/57); unc2_test 100%; plays 100%; v5_test 96.3% (those sets were tuned on). The frozen-code blind score (68%) is for the model system. So on these sets the model is not what drives accuracy: the parser and the guardrails are. Details in `results/eval_rules_*.json`.

Deploy (needs a Vercel login, `npx vercel login`):
```bash
npx vercel --prod          # from the repo root; vercel.json, api/index.py and .vercelignore are already set up
```
**Full model behind Vercel (hybrid).** Run `llama-server` with `--api-key` on a small VM (about 4 vCPU, 8 GB; c6i.xlarge was ~2 s per question, t3.medium ~10 s) and set `APOLLO_SERVER_URL` and `APOLLO_SERVER_KEY` as Vercel environment variables. The function then runs the full system and falls back to rules-only mode if the server is down or slow. Tear the VM down after grading.

Follow-up context is kept in the browser and sent with each request, so it works across serverless instances. For the full model on the web, use route C, D or E and (optionally) put a Vercel rewrite in front of it.

## No-browser, no-Docker fallback
`apollo ask "..."` in any terminal, or `PYTHONPATH=src python -m apollo.cli ask "..."` against a running `llama-server`.

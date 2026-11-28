# Running APOLLO: terminal, browser, Docker, AWS, Azure, Vercel

APOLLO needs about **2 GB of RAM** (the model server uses ~1.4 GB), a CPU only, and **no API key or GPU**. Pick the route that fits.

> Status of each route: macOS terminal and browser UI were run on the author's laptop. The **Dockerfile, AWS and Azure steps below were written but not yet run end to end** (Docker was not available when they were written); treat them as untested until you see the health check pass.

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

## F. Vercel (front door only)
Vercel cannot run the model: its functions are short-lived and the model server needs ~1.4 GB of long-running memory. What works is a Vercel URL that forwards to one of the hosts above.
1. Deploy route C, D or E first and note its address.
2. Put that address in `deploy/vercel/vercel.json` (replace `REPLACE-WITH-YOUR-APOLLO-HOST`; use `https://` if you put TLS in front, since Vercel will not forward to a plain-http host over TLS for you).
3. `cd deploy/vercel && npx vercel --prod`.
The Vercel project holds no code or data, only the rewrite. The access code (if set) is still enforced by the APOLLO host.

## No-browser, no-Docker fallback
`apollo ask "..."` in any terminal, or `PYTHONPATH=src python -m apollo.cli ask "..."` against a running `llama-server`.

#!/bin/bash
#SBATCH --job-name=apollo-eval
#SBATCH --partition=l40-gpu
#SBATCH --qos=gpu_access
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=01:00:00
#SBATCH --output=logs/eval_%j.out
set -euo pipefail
cd ~/apollo
mkdir -p logs results
module load anaconda/2024.02
source ~/venvs/apollo/bin/activate
export PYTHONPATH=src
python scripts/eval_hf.py --adapter runs/lora_r16 --out results/hf_eval_current.json

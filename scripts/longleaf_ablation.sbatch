#!/bin/bash
#SBATCH --job-name=apollo-ablation
#SBATCH --partition=l40-gpu
#SBATCH --qos=gpu_access
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=01:30:00
#SBATCH --output=logs/ablation_%j.out
# Base FP16 vs FP16 + LoRA, each scored with the full system and "raw" (model + tools only), on 8 benchmark sets + the blind set.
set -euo pipefail
cd ~/apollo
mkdir -p logs results
module load anaconda/2024.02
source ~/venvs/apollo/bin/activate
export PYTHONPATH=src
python scripts/eval_hf.py --adapter runs/lora_r16 --raw --out results/hf_ablation.json

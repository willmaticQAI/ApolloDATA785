#!/bin/bash
# Train adapter v2 (v1 data + targeted refusal/scope examples) and score it raw and full-system on 8 benchmark sets + the blind set.
#SBATCH --job-name=apollo-lora-v2
#SBATCH --partition=l40-gpu
#SBATCH --qos=gpu_access
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=logs/lora_v2_%j.out
set -euo pipefail
cd ~/apollo
mkdir -p logs runs results
module load anaconda/2024.02
source ~/venvs/apollo/bin/activate
export PYTHONPATH=src
python scripts/train_lora.py --data data/sft_v2 --dry-run
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True python scripts/train_lora.py --model prism-ml/Ternary-Bonsai-1.7B-unpacked --data data/sft_v2 --out runs/lora_v2 --rank 16 --epochs 3
python scripts/eval_hf.py --adapter runs/lora_v2 --adapter-name lora_v2_fp16 --skip-base --raw --out results/hf_ablation_v2.json

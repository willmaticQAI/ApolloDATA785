#!/bin/bash
# LoRA fine-tune of Ternary Bonsai 1.7B (unpacked FP16) on UNC Longleaf. Partition/qos/module names checked against Longleaf on 2026-11-02.
#SBATCH --job-name=apollo-lora
#SBATCH --partition=l40-gpu
#SBATCH --qos=gpu_access
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=logs/lora_%j.out
set -euo pipefail
cd ~/apollo
mkdir -p logs runs
module load anaconda/2024.02
source ~/venvs/apollo/bin/activate
nvidia-smi --query-gpu=name,memory.total --format=csv
python scripts/train_lora.py --dry-run
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True python scripts/train_lora.py --model prism-ml/Ternary-Bonsai-1.7B-unpacked --out runs/lora_r16 --rank 16 --epochs 3

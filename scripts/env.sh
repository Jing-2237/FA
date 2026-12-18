#!/usr/bin/env bash
# Sourced by each command. Keep all generated files outside the checkout.
set -euo pipefail
umask 077
export CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
export FA_PAYLOAD="$(realpath -e "${FA_PAYLOAD:-$CODE/../payload}")"
export FA_WORK="$(realpath -m "${FA_WORK:-$CODE/../work}")"
export FA_VENV="$(realpath -m "${FA_VENV:-$CODE/../env}")"
export C="$FA_PAYLOAD/dataset" MODEL="$FA_PAYLOAD/checkpoints/Emu3.5"
export O="$FA_PAYLOAD/official" VQ="$FA_PAYLOAD/checkpoints/Emu3.5-VisionTokenizer"
export TOKEN="$O/Emu3.5/src/tokenizer_emu3_ibq" S="$O/SFT"
export PYTHONPATH="$S:$O/Emu3.5" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export HF_HOME="$FA_WORK/hf" HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}" CUDA_DEVICE_ORDER=PCI_BUS_ID
unset PYTHONOPTIMIZE
export PATH="$FA_VENV/bin:$PATH"
mkdir -p "$FA_WORK"/{logs,reports,data,tmp,outputs}
cd "$FA_WORK"
[[ "$(cat "$O/REVISION")" == c4a122136a2621070e58cec7ae4ce574f79b7381 ]] || { echo "Wrong upstream revision"; exit 1; }
require_env() {
    test -x "$FA_VENV/bin/python" || { echo "Run bash scripts/setup.sh first"; exit 2; }
}
lock_work() {
    exec 9>data/task.lock
    flock -n 9 || { echo "Another task is using $FA_WORK"; exit 3; }
}
check_cards() {
    local ids="$1" uuid free util id
    [[ "$ids" =~ ^[0-9]+(,[0-9]+)*$ ]] || { echo "Expected comma-separated nvidia-smi indices"; exit 2; }
    IFS=, read -ra cards <<< "$ids"
    uuids=()
    for id in "${cards[@]}"; do
        read -r uuid free util < <(nvidia-smi -i "$id" --query-gpu=uuid,memory.free,utilization.gpu --format=csv,noheader,nounits | tr -d ',')
        if [[ "$uuid" != GPU-* || " ${uuids[*]} " == *" $uuid "* || ! "$free" =~ ^[0-9]+$ || ! "$util" =~ ^[0-9]+$ ]] || (( free < $2 || util > 10 )); then
            echo "Check availability or duplicate GPU $id"; exit 3
        fi
        uuids+=("$uuid")
    done
}

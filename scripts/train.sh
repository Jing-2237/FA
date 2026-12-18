#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
if [[ $# != 2 || ! "$1" =~ ^(one-step|full)$ || ! "$2" =~ ^(all|train|longest)$ || "$1-$2" == full-longest ]]; then
    echo "Expected one-step train|all|longest or full train|all"; exit 2
fi
require_env
lock_work
test -s reports/preflight.json
sha256sum -c "data/$2.sha256"
case "$2" in all) expected=7108;; train) expected=6970;; longest) expected=64;; esac
test "$(wc -l < data/$2.jsonl)" -eq "$expected"
check_cards "${FA_GPUS:?Set FA_GPUS to eight allocated GPU indices}" "${FA_MIN_FREE_MIB:-78000}"
[[ ${#uuids[@]} == 8 ]] || { echo "Need 8 assigned GPUs"; exit 3; }
export CUDA_VISIBLE_DEVICES="$(IFS=,; echo "${uuids[*]}")"
(( $(awk '/MemAvailable:/{print $2}' /proc/meminfo)>300*1024*1024 )) || { echo "Insufficient host RAM for activation offload"; exit 4; }
(( $(df -Pk .|awk 'END{print $4}')>180*1024*1024 )) || { echo "Check checkpoint space"; exit 4; }
python -c 'import torch,flash_attn,bitsandbytes,json;assert torch.cuda.device_count()==8 and torch.cuda.is_bf16_supported() and json.load(open("reports/preflight.json"))["versions"]["flash-attn"]==flash_attn.__version__'
steps=-1
if [[ "$1" == one-step ]]; then steps=1; fi
out="$FA_WORK/outputs/$1-$2-$(date +%Y%m%d-%H%M%S)"
mkdir "$out"
export SFT_EXPLICIT=yes TORCH_NCCL_ASYNC_ERROR_HANDLING=1 TORCH_NCCL_TRACE_BUFFER_SIZE=20000
python -m torch.distributed.run --standalone --nproc_per_node 8 "$CODE/train_full.py" \
  --model-path "$MODEL" --tokenizer-path "$TOKEN" --train-data "$FA_WORK/data/$2.jsonl" \
  --output-dir "$out" --deepspeed "$CODE/zero3.json" --attn-implementation flash_attention_2 \
  --per-device-train-batch-size 1 --gradient-accumulation-steps 8 --learning-rate 1e-5 \
  --num-train-epochs 1 --max-steps "$steps" --max-seq-length 32768 --dataloader-num-workers 1 \
  --save-steps 1000000 --bf16 --tf32 --optim adamw_bnb_8bit --report-to none 2>&1 | tee "$out/job.log"

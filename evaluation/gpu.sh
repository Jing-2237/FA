#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
: "$EMU_OFFICIAL" "$FA_PAYLOAD" "$GPU_PY"
test "$(git -C "$EMU_OFFICIAL" rev-parse HEAD)" = c4a122136a2621070e58cec7ae4ce574f79b7381
export EMU_ROOT="$EMU_OFFICIAL/Emu3.5"
export EMU_TOKENIZER_PATH="$EMU_ROOT/src/tokenizer_emu3_ibq"
export EMU_VQ_PATH="$FA_PAYLOAD/checkpoints/Emu3.5-VisionTokenizer"
export EMU_MODEL_PATH="${EMU_MODEL_PATH:-$FA_PAYLOAD/checkpoints/Emu3.5}"
test -r "$EMU_MODEL_PATH/model.safetensors.index.json"
test -r "$EMU_VQ_PATH/model.ckpt"
export PYTHONPATH="$EMU_OFFICIAL/Agentic_Image_Gen:$EMU_ROOT:$EMU_OFFICIAL/DataRoller"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 VLLM_USE_V1=1
export TOKENIZERS_PARALLELISM=false VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 HF_HUB_OFFLINE=1
export EMU_HOST=127.0.0.1 EMU_PORT=23333 EMU_MAX_PROMPT_TOKENS=32768 EMU_SEED=6666
export EMU_MAX_NEW_TOKENS=8192 EMU_MAX_LLM_CALL_PER_RUN=8 FORCE_DRAW_ROUND=6
export EMU_IMAGE_AREA=1048576 EMU_IMAGE_CFG=3 EMU_TEXT_CFG=1 EMU_MAX_IMAGE_TOKENS=8192
export EMU_VQ_DEVICE=cpu EMU_GPU_MEM_UTIL=0.94 EMU_IMAGE_SAVE_DIR="$PWD/private/decoded"
export VLLM_HOST_IP=127.0.0.1 GLOO_SOCKET_IFNAME=lo NCCL_SOCKET_IFNAME=lo
unset JUDGE_API_KEY JUDGE_URL HF_TOKEN ARK_API_KEY OPENAI_API_KEY
if [[ "${1:-}" == --check ]]; then
    CUDA_VISIBLE_DEVICES="" WISE_CHECK_UPSTREAM=1 "$GPU_PY" -m unittest -v test_upstream
    CUDA_VISIBLE_DEVICES="" "$GPU_PY" -c 'import generate,emu; emu.preflight()'
    exit
fi
: "${CUDA_VISIBLE_DEVICES:?Set assigned GPUs only}"
export EMU_TP_SIZE=$(awk -F, '{print NF}' <<< "$CUDA_VISIBLE_DEVICES")
exec 9>private/generate.lock
flock -n 9 || exit 3
exec "$GPU_PY" generate.py "$@"

#!/usr/bin/env bash
# Dedicated disposable vLLM inference environment. Do not use the SFT venv.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export EMU_OFFICIAL="${EMU_OFFICIAL:-$PWD/private/official}"
rev=c4a122136a2621070e58cec7ae4ce574f79b7381
if [[ ! -e "$EMU_OFFICIAL" ]]; then
    git clone https://github.com/bubble65/EMU-Agentic-PostTrain.git "$EMU_OFFICIAL"
    git -C "$EMU_OFFICIAL" checkout --detach "$rev"
fi
test "$(git -C "$EMU_OFFICIAL" rev-parse HEAD)" = "$rev"
if [[ -e .gpu ]];then echo "Existing .gpu, refusing to patch it";exit 2;fi
export CUDA_VISIBLE_DEVICES="" VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1
uv venv --python "${PYTHON_VERSION:-3.12}" .gpu
export GPU_PY="$PWD/.gpu/bin/python"
uv pip install --python "$GPU_PY" -r requirements-gpu.txt
uv pip check --python "$GPU_PY"
(cd "$EMU_OFFICIAL/Emu3.5" && HF_HUB_OFFLINE=1 "$GPU_PY" src/patch/apply.py)
bash gpu.sh --check

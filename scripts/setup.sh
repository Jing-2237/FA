#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
lock_work
export CUDA_VISIBLE_DEVICES=""
command -v uv >/dev/null || { echo "Install uv and Python 3.12"; exit 1; }
if [[ ! -x "$FA_VENV/bin/python" ]]; then
    uv venv --python python3.12 "$FA_VENV"
fi
"$FA_VENV/bin/python" -c 'import sys,platform; assert sys.version_info[:2]==(3,12) and platform.machine()=="x86_64"'
uv pip install --python "$FA_VENV/bin/python" -r "$CODE/requirements.txt"
wheel="$FA_PAYLOAD/wheels/flash_attn-2.8.3+cu12torch2.8cxx11abiTRUE-cp312-cp312-linux_x86_64.whl"
printf '%s  %s\n' f25da18657a87fc83dc1bfb8b7751b82246e9db355510226b674fd437c34b5fb "$wheel" | sha256sum -c -
uv pip install --python "$FA_VENV/bin/python" --no-deps "$wheel"
uv pip check --python "$FA_VENV/bin/python"

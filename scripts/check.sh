#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
require_env
lock_work
export CUDA_VISIBLE_DEVICES=""
python "$CODE/audit.py"
python "$CODE/scripts/verify_paths.py"
python -u "$CODE/preflight.py" --require-flash 2>&1 | tee logs/preflight.log

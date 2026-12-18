#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
[[ $# == 1 ]] || { echo "bash scripts/encode.sh 0,1,2,3"; exit 2; }
require_env
lock_work
check_cards "$1" 40000
python "$CODE/audit.py"
python "$CODE/scripts/verify_paths.py"
n=${#uuids[@]}
out="$FA_WORK/data/vq-$n"
mkdir -p "$out"
pids=()
for i in "${!uuids[@]}"; do
    file="$out/$i.jsonl"
    expected=$(( (7108+n-1-i)/n ))
    if [[ -f "$file" && -f "$file.sha256" ]] && sha256sum --quiet -c "$file.sha256"; then
        echo "Reusing shard $i"; continue
    fi
    (
        export CUDA_VISIBLE_DEVICES="${uuids[$i]}"
        cd "$FA_PAYLOAD"
        python -u "$S/convert_v2.py" --input "$C/AB.jsonl" --output "$file.partial" \
          --tokenizer-path "$TOKEN" --vq-path "$VQ" --vq-device cuda:0 \
          --tool-resp-dir "$FA_PAYLOAD/media/targets" --image-area 1048576 \
          --max-length 32768 --truncate skip --download-workers 2 --quiet-progress \
          --num-shards "$n" --shard-id "$i" --progress-file "$out/$i.progress.json" \
          > "$FA_WORK/logs/vq-$n-$i.log" 2>&1
        test "$(wc -l < "$file.partial")" -eq "$expected"
        mv "$file.partial" "$file"
        sha256sum "$file" > "$file.sha256"
    ) &
    pids+=("$!")
done
fail=0
for pid in "${pids[@]}"; do wait "$pid" || fail=1; done
((fail==0)) || { echo "One or more shards failed. Check logs/vq-*"; exit 4; }
python "$CODE/verify.py" "$out"
echo "Verified all 7108 samples"

#!/usr/bin/env bash
source "$(dirname "$0")/env.sh"
cd "$FA_PAYLOAD"
echo '7d1f89040799fa55cdc3c44cd5e15d34f1005295ed794dc35efac9c9a4821d0a  SHA256SUMS' | sha256sum -c -
sha256sum --strict --quiet -c SHA256SUMS
echo "Verified $(wc -l < SHA256SUMS) private assets"

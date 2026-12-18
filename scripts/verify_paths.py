"""Verify every path as seen by the pinned converter, without downloading or encoding."""

import json
import os
from pathlib import Path

from convert_v2 import _collect_external_refs

root = Path(os.environ["FA_PAYLOAD"])
os.chdir(root)
refs = set()
with (root / "dataset/AB.jsonl").open(encoding="utf-8") as f:
    for i, line in enumerate(f, 1):
        for ref in _collect_external_refs(json.loads(line)):
            p = Path(ref)
            if (
                p.is_absolute()
                or not p.is_file()
                or not p.resolve().is_relative_to(root / "media/refs")
            ):
                raise ValueError(f"Invalid reference at row {i}")
            refs.add(ref)
if len(refs) != 15384 or i != 7108:
    raise RuntimeError(f"Unexpected rows/refs: {i}/{len(refs)}")
print(f"Upstream converter found {len(refs)} local references across {i} records")

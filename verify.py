import contextlib
import csv
import hashlib
import json
import os
import sys
from pathlib import Path


def check(v):
    ids, labs, att = v["input_ids"], v["labels"], v["attention_mask"]
    assert 0 < len(ids) == len(labs) == len(att) <= 32768 and all(x == 1 for x in att)
    assert all(0 <= x < 282926 and y in (-100, x) for x, y in zip(ids, labs))
    assert ids[-1] == labs[-1] == 151850
    starts = [i for i, x in enumerate(ids) if x == 151852]
    assert starts
    visuals = targets = 0
    for i, x in enumerate(ids):
        if x >= 151854:
            visuals += 1
            assert (labs[i] == x) == (i > starts[-1])
            targets += labs[i] == x
    assert targets > 0
    return len(ids), sum(y != -100 for y in labs), visuals - targets, targets


def merge(folder):
    c = Path(os.environ["C"])
    n = int(folder.name.split("-")[-1])
    with (c / "index.csv").open(encoding="utf-8-sig") as f:
        idx = list(csv.reader(f))[1:]
    digests = {part: hashlib.sha256() for part in ["train", "dev", "all", "longest"]}
    with contextlib.ExitStack() as ctx:
        shards = [ctx.enter_context((folder / f"{i}.jsonl").open()) for i in range(n)]
        outs = {k: ctx.enter_context(Path("data/" + k + ".partial").open("wb")) for k in digests}
        dev = set(map(int, Path("data/dev.ids").read_text().split()))
        longest = set(
            sorted(
                (i for i in range(1, len(idx) + 1) if i not in dev),
                key=lambda i: -int(idx[i - 1][8]),
            )[:64]
        )
        Path("data/longest.ids").write_text("".join(f"{i}\n" for i in sorted(longest)))
        for i, row in enumerate(idx, 1):
            v = json.loads(next(shards[(i - 1) % n]))
            assert (
                v["meta"]["line_no"] == i
                and hashlib.sha256(v["meta"]["question"].encode()).hexdigest() == row[3]
            ), i
            assert check(v)[:2] == tuple(map(int, row[8:10])), i
            data = (
                json.dumps(
                    {k: v[k] for k in ("input_ids", "attention_mask", "labels")},
                    separators=(",", ":"),
                )
                + "\n"
            ).encode()
            for part in ["all", "dev" if i in dev else "train"] + (
                ["longest"] if i in longest else []
            ):
                outs[part].write(data)
                digests[part].update(data)
        assert all(not s.readline() for s in shards) and len(idx) == 7108
    for part, h in digests.items():
        dest = Path("data/" + part + ".jsonl")
        Path("data/" + part + ".partial").replace(dest)
        dest.with_suffix(".sha256").write_text(h.hexdigest() + "  " + str(dest) + "\n")


if __name__ == "__main__":
    merge(Path(sys.argv[1]))

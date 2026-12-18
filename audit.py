"""Build stable split indices, validate references and count requests. Never modify source."""

import collections
import csv
import hashlib
import html
import json
import os
import re
import subprocess
import unicodedata
from pathlib import Path

C = Path(os.environ["C"])
media = Path(os.environ["FA_PAYLOAD"]) / "media/targets"
subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=C, check=True)


def sha(x):
    return hashlib.sha256(x.encode()).hexdigest()


def norm(q):
    return " ".join(unicodedata.normalize("NFKC", html.unescape(q)).split()).casefold()


def text(m):
    x = m["content"]
    return x if isinstance(x, str) else "".join(i.get("text", "") for i in x)


with (C / "index.csv").open(encoding="utf-8-sig") as f:
    idx = list(csv.reader(f))[1:]
assert len(idx) == 7108
refs = set()
widths = collections.defaultdict(collections.Counter)
groups = []


def lines():
    with (C / "AB.jsonl").open(encoding="utf-8") as f:
        yield from f


for i, (row, raw) in enumerate(zip(idx, lines(), strict=True), 1):
    r = json.loads(raw)
    assert int(row[0]) == i and sha(r["question"]) == row[3], i
    groups.append(sha(norm(r["question"])))
    target = media / row[10]
    assert target.is_file() and target.name in text(r["messages"][-1]), i
    assert 0 < int(row[9]) <= int(row[8]) <= 32768
    n = 0
    for m in r["messages"][2:]:
        t = text(m)
        for ref in re.findall(
            r"\[external image \d+\](.*?)\[/external image \d+\]", t, re.S | re.I
        ):
            path = Path(ref.strip())
            assert (
                path.parts == ("media", "refs", path.name[:2], path.name)
                and (media.parent.parent / path).is_file()
            ), (i, path)
            refs.add(str(path))
            n += 1
        if m["role"] == "assistant" and "<tool_call>" in t:
            a = json.loads(re.search(r"<tool_call>(.*?)</tool_call>", t, re.S)[1])
            if a["name"] in ("image_search", "text_search"):
                q = a["arguments"]["query"]
                widths[a["name"]][len(q) if isinstance(q, list) else 1] += 1
    assert n == int(row[6]), (i, n, row[6])
assert len(refs) == 15384
unique = sorted(set(groups), key=lambda g: sha("42:" + g))
dev = set(unique[: round(len(unique) * 0.02)])
stats = {
    "unique_references": len(refs),
    "unique_normalized_questions": len(unique),
    "queries_per_call": widths,
}
for part in ("all", "train", "dev"):
    ids = [i for i, q in enumerate(groups) if part == "all" or (q in dev) == (part == "dev")]
    Path("data/" + part + ".ids").write_text("".join(str(i + 1) + "\n" for i in ids))
    sizes = sorted(int(idx[i][8]) for i in ids)
    stats[part] = dict(
        rows=len(ids),
        grades=collections.Counter(idx[i][2] for i in ids),
        questions=len(set(groups[i] for i in ids)),
        max_length=max(sizes),
        median=sizes[len(ids) // 2],
        p95=sizes[int(0.95 * len(ids))],
        tokens_estimate=sum(sizes),
        supervised_estimate=sum(int(idx[i][9]) for i in ids),
    )
assert stats["train"]["questions"] + stats["dev"]["questions"] == len(unique)
assert [stats[k]["rows"] for k in ("train", "dev")] == [6970, 138]
s = json.dumps(stats, indent=2)
Path("reports/audit.json").write_text(s + "\n")
print(s)

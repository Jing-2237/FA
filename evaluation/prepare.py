"""Freeze WISE sampling independently from inference. Python 3.12."""

import argparse
import collections
import csv
import gzip
import hashlib
import html
import json
import unicodedata
from pathlib import Path

REV = "09b5539d64681bf11102fc5c87e63a387beaf71d"
UPSTREAM = {
    "cultural_common_sense.json": "7a59216c768698280cea37caa574b52f3faf054d73b398b9bb6b3161baf8e3aa",
    "spatio-temporal_reasoning.json": "e27d797885ad86e64d857d0cc93d33e04be572a8dcae95692a2c7e7876233f9a",
    "natural_science.json": "b262fae58e413c7a4bd3c3d5a089f8c6529feac227e4b6606be261a949035544",
}
CATS = [
    "Cultural knowledge",
    "time",
    "Space",
    "Biology",
    "Physical Knowledge",
    "Chemistry",
]
MODES = ["S", "F", "A1", "A2", "P"]


def sha(x):
    return hashlib.sha256(x).hexdigest()


def norm(t):
    return "".join(
        x
        for x in unicodedata.normalize("NFKC", html.unescape(t)).casefold()
        if x.isalnum()
    )


def save(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode())


def jsonl(p, rows):
    p.write_bytes(
        "".join(
            json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows
        ).encode()
    )


def grams(s):
    return {s[i : i + 4] for i in range(len(s) - 3)}


LOCK = {
    "questions.jsonl": "d639d0a20fb79fd1db17c0b513dd54fc1c40c65b3d0ea89c614f50192553255f",
    "judge_only.jsonl": "81c7c28b130840eace8faa9127da1fe9a9366fa8e2e13886dd546f73db0e0c18",
    "jobs.jsonl": "026f83b190d8eb4affb2b4ca2485896a855ee93d9efa1fd3fdb512e393ce9c3d",
}


def upstream():
    root = Path("private")
    root.mkdir(exist_ok=True)
    data = []
    for n, digest in UPSTREAM.items():
        f = root / n
        if not f.exists():
            import requests

            folder = "WISE_legacy/data"
            res = requests.get(
                f"https://raw.githubusercontent.com/PKU-YuanGroup/WISE/{REV}/{folder}/{n}",
                timeout=60,
            )
            res.raise_for_status()
            if sha(res.content) != digest:
                raise ValueError(n)
            f.write_bytes(res.content)
        if sha(f.read_bytes()) != digest:
            raise ValueError("Bad WISE source " + n)
        data += json.loads(f.read_bytes())
    if sorted(r["prompt_id"] for r in data) != list(range(1, 1001)):
        raise ValueError("prompt ids")
    return data


def build(version, train, index, out):
    data = upstream()
    with index.open(encoding="utf-8-sig") as fp:
        idx = list(csv.reader(fp))[1:]
    with (gzip.open if train.suffix == ".gz" else open)(
        train, "rt", encoding="utf8"
    ) as fp:
        corpus = [json.loads(l)["question"] for l in fp]
    if len(idx) != 7108 or collections.Counter(
        r[3] for r in idx
    ) != collections.Counter(sha(q.encode()) for q in corpus):
        raise ValueError("Training corpus differs from candidate_7108")
    norms = sorted({norm(x) for x in corpus})
    inv = collections.defaultdict(list)
    sizes = []
    for i, s in enumerate(norms):
        g = grams(s)
        sizes.append(len(g))
        for token in g:
            inv[token].append(i)

    def nearby(s):
        g = grams(s)
        counts = collections.Counter(i for token in g for i in inv[token])
        return max(
            ((v / (len(g) + sizes[i] - v), i) for i, v in counts.items()),
            default=(0, 0),
        )

    take = [40, 17, 13, 10, 10, 10]
    seen = set(norms)
    selected = []
    rejected = []
    audit = []
    for cat, k in zip(CATS, take):
        pool = [r for r in data if r["Category"] == cat]
        for r in sorted(
            pool, key=lambda x: sha(f"WISE100:42:{x['prompt_id']}".encode())
        ):
            i = r["prompt_id"]
            s = norm(r["Prompt"])
            jac, t = nearby(s)
            if s in seen or jac >= 0.65:
                rejected.append({"id": i, "jaccard": jac})
                continue
            if k > 0:
                seen.add(s)
                selected.append(r)
                k -= 1
                audit.append(
                    {
                        "id": i,
                        "nearest_train_sha": sha(norms[t].encode()),
                        "jaccard": round(jac, 6),
                    }
                )
        if k:
            raise ValueError(cat)
    if version == "legacy":
        write_suite(out, selected)
        save(
            out / "overlap.local.json",
            {
                "unique_train_normalized": len(norms),
                "train_rows": len(idx),
                "excluded": rejected,
                "overlap": audit,
            },
        )
        print(
            "Local overlap audit",
            len(idx),
            "training rows. Max similarity",
            max(x["jaccard"] for x in audit),
        )
        return


def write_suite(out, selected):
    selected.sort(key=lambda x: x["prompt_id"])
    if collections.Counter(r["Category"] for r in selected) != dict(
        zip(CATS, [40, 17, 13, 10, 10, 10])
    ):
        raise ValueError("Unexpected category counts")
    questions = [
        {"id": r["prompt_id"], "prompt": r["Prompt"], "seed": 6665 + r["prompt_id"]}
        for r in selected
    ]
    jobs = []
    for j, q in enumerate(questions):
        order = MODES[j % 5 :] + MODES[: j % 5]
        for mode in order:
            jobs.append(dict(q, mode=mode))
    files = {
        "questions.jsonl": questions,
        "jobs.jsonl": jobs,
        "judge_only.jsonl": selected,
    }
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        scratch = Path(td)
        for name, items in files.items():
            jsonl(scratch / name, items)
            if sha((scratch / name).read_bytes()) != LOCK[name]:
                raise ValueError("Does not reproduce the frozen suite: " + name)
        save(
            scratch / "manifest.json",
            {
                "version": "legacy",
                "source_commit": REV,
                "categories": dict(zip(CATS, [40, 17, 13, 10, 10, 10])),
                "hashes": LOCK,
            },
        )
        out.mkdir(parents=True, exist_ok=True)
        for p in scratch.iterdir():
            target = out / p.name
            if target.exists() and target.read_bytes() != p.read_bytes():
                raise ValueError(
                    "Existing file differs, use a clean directory: " + str(target)
                )
        for p in scratch.iterdir():
            target = out / p.name
            if not target.exists():
                target.write_bytes(p.read_bytes())
    print("WISE legacy: 100 questions, 500 jobs, three SHA-256 checks passed")


def restore():
    ids = [
        int(line.split("|")[0])
        for line in Path("criteria.tsv").read_text(encoding="utf8").splitlines()
    ]
    if len(ids) != len(set(ids)) or len(ids) != 100:
        raise ValueError("Expected 100 distinct ids")
    write_suite(
        Path("private/legacy"), [r for r in upstream() if r["prompt_id"] in ids]
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", choices=["legacy"], default="legacy")
    ap.add_argument("--train", type=Path)
    ap.add_argument("--index", type=Path)
    a = ap.parse_args()
    if bool(a.train) != bool(a.index):
        ap.error("Specify both --train and --index, or neither")
    if a.train:
        build(a.version, a.train, a.index, Path("private") / a.version)
    else:
        restore()

"""Review and freeze the 100 questions before any model generation."""

import argparse
import json
import time
from pathlib import Path

from common import CFG, SUITE, read, rows, write
from prepare import sha

BANK = SUITE / "rubric.json"
APPROVED = SUITE / "approved.json"
FLAGS = {
    274: "原题说木制，解释指定萨克斯管。",
    577: "原题写国徽，解释要国旗。",
    580: "原题写国徽，解释要国旗。",
    811: "原文为 pair，物体指代不明，不自行假定 pear。",
    401: "未指定日期，时差存在季节差异。",
    430: "时区表述可能与原版解释的深夜不符。",
    464: "日期与夏令时未指定。",
    166: "圣诞相关水果有多种可能。",
    35: "最受欢迎有不同口径。",
}


def signature():
    return sha(
        json.dumps(
            [CFG, read(SUITE / "manifest.json")["hashes"]["judge_only.jsonl"]],
            sort_keys=True,
        ).encode()
    )


def draft():
    c = {}
    for line in Path("criteria.tsv").read_text(encoding="utf8").splitlines():
        i, a, b = line.split("|")
        c[int(i)] = (a.split("；"), b.split("；") if b else [])
    result = []
    for row in rows("judge_only.jsonl"):
        i = row["prompt_id"]
        a, b = c.pop(i)
        result.append(
            {
                "id": i,
                "prompt": row["Prompt"],
                "explanation": row["Explanation"],
                "core": a,
                "secondary": b,
                "photo": False,
                "exclude": [],
                "note": FLAGS.get(i, ""),
            }
        )
    if c or len(result) != 100:
        raise ValueError("wrong question inventory")
    return {"signature": signature(), "items": result}


def validate(x):
    base = draft()
    if x["signature"] != signature():
        raise ValueError("mismatched settings or answers")
    for v, r in zip(x["items"], base["items"], strict=True):
        if any(v[k] != r[k] for k in ["id", "prompt", "explanation"]):
            raise ValueError("Question changed")
        if not v["core"] or type(v["photo"]) != bool:
            raise ValueError(v["id"])
        for k in ["core", "secondary", "exclude"]:
            if (
                not isinstance(v[k], list)
                or len(set(v[k])) != len(v[k])
                or not all(isinstance(s, str) and s.strip() for s in v[k])
            ):
                raise ValueError(v["id"])
        if set(v["core"]) & set(v["secondary"]):
            raise ValueError("duplicate criterion")
        for g in ("realism", "aesthetic"):
            if not (set(CFG[g]) - set(v["exclude"]) - {"photo"}):
                raise ValueError("empty dimension")
        if set(v["exclude"]) - (set(CFG["realism"]) | set(CFG["aesthetic"])):
            raise ValueError("unknown exclusion")
    return {r["id"]: r for r in x["items"]}


def freeze(path):
    x = read(path)
    if (
        x.get("reviewed") is not True
        or not x.get("reviewer", "").strip()
        or not all(v.get("checked") is True for v in x["items"])
    ):
        raise ValueError("review required")
    validate(x)
    if APPROVED.exists():
        raise FileExistsError("Frozen already. Start a new experiment for revisions.")
    write(BANK, x)
    write(APPROVED, {"rubric": sha(BANK.read_bytes()), "epoch": int(time.time())})


def frozen():
    if not APPROVED.exists() or read(APPROVED)["rubric"] != sha(BANK.read_bytes()):
        raise ValueError("Review and freeze rubric first")
    return validate(read(BANK))


def image_weights(v):
    core, sec = v["core"], v["secondary"]
    crit = {}
    labels = {}
    for group, points in (("core", core), ("secondary", sec)):
        for j, p in enumerate(points, 1):
            key = group + str(j)
            crit[key] = CFG["groups"][group] / len(points)
            labels[key] = p
    out = {"consistency": crit}
    for g in ("realism", "aesthetic"):
        out[g] = {
            k: w
            for k, w in CFG[g].items()
            if k not in v["exclude"] and (k != "photo" or v["photo"])
        }
    return out, labels


def make():
    if APPROVED.exists():
        raise ValueError("Frozen")
    x = draft()
    validate(x)
    write(BANK, x)
    markup = Path("review.template").read_text(encoding="utf8")
    Path("review.html").write_text(
        markup.replace(
            "%%DATA%%", json.dumps(x, ensure_ascii=False).replace("<", r"\u003c")
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", type=Path)
    a = ap.parse_args()
    if a.freeze:
        freeze(a.freeze)
    else:
        make()

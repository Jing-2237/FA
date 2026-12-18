"""Export the curated candidate_7108 from its original Linux host. No network."""

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

REF = re.compile(r"\[external image (\d+)\](.*?)\[/external image \1\]", re.S | re.I)
SOURCE_SHA = "910a03b9feb3943a75fa3576ed97ad028a09735dc74d9143da083e79bfd51c14"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copy_image(src, dest, expected=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".partial")
    shutil.copyfile(src, tmp)
    if expected is not None and digest(tmp) != expected:
        raise ValueError(f"Wrong target hash: {dest.name}")
    tmp.replace(dest)


def export(source, images, root):
    os.umask(0o077)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=source, check=True)
    if digest(source / "AB.jsonl") != SOURCE_SHA:
        raise ValueError("This exporter is pinned to candidate_7108")
    out = root / "dataset"
    out.mkdir(parents=True, exist_ok=True)
    if (out / "AB.jsonl").exists():
        raise FileExistsError("Use a fresh export directory")
    with (source / "index.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))[1:]
    refs = {}
    targets = set()
    with (
        (source / "AB.jsonl").open(encoding="utf-8") as src,
        (out / "AB.partial").open("w", encoding="utf-8") as dest,
    ):
        for i, (line, row) in enumerate(zip(src, rows, strict=True), 1):
            name = row[10]
            if name != Path(name).name or name in targets or int(row[0]) != i:
                raise ValueError(f"Invalid target at row {i}")
            targets.add(name)
            copy_image(images / name, root / "media/targets" / name, row[11])
            matches = REF.findall(line)
            if len(matches) != int(row[6]):
                raise ValueError(f"Unexpected reference count at row {i}")
            for _, old in matches:
                p = Path(old)
                if not p.is_absolute() or not re.fullmatch("[0-9a-f]{64}", p.name):
                    raise ValueError(f"Unexpected reference path at row {i}")
                relative = Path("media/refs") / p.name[:2] / p.name
                if p.name not in refs:
                    copy_image(p, root / relative)
                    refs[p.name] = old
                if refs[p.name] != old:
                    raise ValueError("Duplicate reference basename")
                # Replace both the returned image and any nested draw arguments.
                line = line.replace(old, relative.as_posix())
            if hashlib.sha256(json.loads(line)["question"].encode()).hexdigest() != row[3]:
                raise ValueError(f"Question mismatch at row {i}")
            dest.write(line)
            if not i % 500:
                print(i, len(refs), flush=True)
    if (len(targets), len(refs)) != (7108, 15384):
        raise ValueError("Incomplete dataset")
    shutil.copyfile(source / "index.csv", out / "index.csv")
    (out / "AB.partial").replace(out / "AB.jsonl")
    with (out / "SHA256SUMS").open("w") as f:
        for name in ["index.csv", "AB.jsonl"]:
            print(f"{digest(out / name)}  {name}", file=f)
    print(f"Exported {len(targets)} targets and {len(refs)} references")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("source", "images", "root"):
        parser.add_argument("--" + name, type=Path, required=True)
    export(**vars(parser.parse_args()))

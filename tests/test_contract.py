"""No accelerator, dataset or third-party dependencies required."""

import csv
import hashlib
import json
import os
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from verify import check, merge


def sample():
    ids = [151849, 151852, 151860, 151853, 200, 151852, 151900, 151853, 151850]
    return dict(input_ids=ids, labels=[-100] * 4 + ids[4:], attention_mask=[1] * len(ids))


class Contract(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check(sample()), (9, 5, 1, 1))

    def test_invalid_mask(self):
        for k, i, value in [
            ("labels", 2, 151860),
            ("labels", 6, -100),
            ("labels", 8, -100),
            ("attention_mask", 0, 0),
            ("input_ids", 3, 282926),
        ]:
            v = sample()
            v[k][i] = value
            with self.assertRaises(AssertionError):
                check(v)

    def test_round_robin(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            chdir(folder),
            patch.dict(os.environ, C=folder),
        ):
            out = Path("data")
            out.mkdir()
            (out / "dev.ids").write_text("".join(f"{i}\n" for i in range(1, 139)))
            shards = out / "vq-3"
            shards.mkdir()
            buffers = [[], [], []]
            with open("index.csv", "w", newline="") as f:
                csvout = csv.writer(f)
                csvout.writerow(list(range(10)))
                for i in range(1, 7109):
                    q = str(i)
                    v = sample()
                    v["meta"] = {"line_no": i, "question": q}
                    v["input_ids"][4] = v["labels"][4] = i
                    csvout.writerow(
                        [i, i, "A", hashlib.sha256(q.encode()).hexdigest(), 0, 0, 1, 1, 9, 5]
                    )
                    buffers[(i - 1) % 3].append(json.dumps(v) + "\n")
            for i, lines in enumerate(buffers):
                (shards / f"{i}.jsonl").write_text("".join(lines))
            merge(shards)
            for name, n in [("all", 7108), ("train", 6970), ("dev", 138), ("longest", 64)]:
                path = out / (name + ".jsonl")
                rows = path.read_text().splitlines()
                self.assertEqual(len(rows), n)
                self.assertEqual(
                    hashlib.sha256(path.read_bytes()).hexdigest(),
                    path.with_suffix(".sha256").read_text().split()[0],
                )
            self.assertEqual(json.loads(rows[0])["input_ids"][4], 139)
            with (shards / "2.jsonl").open("a") as f:
                f.write("{}\n")
            with self.assertRaises(AssertionError):
                merge(shards)

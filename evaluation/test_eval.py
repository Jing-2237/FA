import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import emu
import generate as g
import judge as j
import metrics
import report as r
import rubric
import tools_io as t
from common import CFG, SUITE, read, rows, seal, service_url
from prepare import save, sha


def tool(name):
    return (
        "<tool_call>"
        + json.dumps({"name": name, "arguments": {"query": ["find a bird"]}})
        + "</tool_call>"
    )


def png(path):
    Image.new("RGB", (16, 16)).save(path)


class Fake:
    system = "system"
    prefix = "prefix"

    def __init__(self, mode):
        self.calls = []
        self.output = iter(
            [
                tool("text_search"),
                tool("image_search"),
                g.CAP + "bird [IMAGE 1]" + g.CLOSE + emu.BOI,
            ]
            if mode.startswith("A")
            else ["a bird"]
        )

    def assemble(self, h, open_assistant=True):
        return "\n".join(x["content"] for x in h)

    token_count = staticmethod(len)
    rewrite_think = staticmethod(lambda body: body)

    def sample(self, p, seed, limit=1024):
        self.calls.append(p)
        return next(self.output), "stop"

    def encode(self, p):
        return emu.BOI + "fake" + emu.END

    def draw(self, prompt, seed, folder, uncond=None):
        self.prompt = prompt
        self.seed = seed
        png(folder / "output.png")


def lookup(name, q, mode, folder, num):
    e = {
        "query": q,
        "tool": name,
        "picture": None,
        "text": "fact",
        "before": "original",
    }
    if name == "image_search":
        png(folder / "ref.png")
        e.update(
            picture="ref.png",
            image_url=f"https://example.invalid/{q}",
            png_sha256=sha((folder / "ref.png").read_bytes()),
        )
    return e


def point(s):
    return {"score": s, "why": "mock"}


def mockjudge(role, ins, payload, pics):
    if ins == j.IMAGE:
        assert (
            set(payload) == {"Prompt", "Explanation", "dimensions"} and len(pics) == 1
        )
        return json.dumps(
            {
                k: {p: point(x) for p in pts}
                for (k, pts), x in zip(payload["dimensions"].items(), [1, 0.5, 0])
            }
        ), {}
    if ins == j.AGENT:
        assert len(pics) == 1 and "image" not in payload and "mode" not in payload
        return json.dumps(
            {
                "trajectory": {k: point(1) for k in CFG["trajectory"]},
                "no_search": None,
                "queries": [
                    {"id": i, "points": {k: point(i * 0.5) for k in CFG["query"]}}
                    for i in [1, 2]
                ],
            }
        ), {}
    assert ins == j.AUDIT and len(pics) == int(payload["has_picture"])
    return json.dumps(
        {
            "picture": point(0.5) if pics else None,
            "texts": {
                phase: [
                    {
                        "index": 1,
                        "waste": bool(pics),
                        "why": "mock",
                        "claims": [
                            {
                                "claim": "mock",
                                "status": "correct",
                                "source": "WISE",
                                "why": "mock",
                                "quote": payload["evidence"]["WISE"]["text"]
                                if not pics
                                else "unknown",
                            }
                        ],
                    }
                ]
                for phase in payload["texts"]
            },
        }
    ), {}


class Tests(unittest.TestCase):
    def setUp(self):
        tdir = tempfile.TemporaryDirectory()
        self.addCleanup(tdir.cleanup)
        self.root = Path(tdir.name)
        p = patch.object(
            socket.socket, "connect", side_effect=AssertionError("Network blocked")
        )
        p.start()
        self.addCleanup(p.stop)

    def test_all_jobs(self):
        seal(self.root)
        jobs = rows("jobs.jsonl")
        self.assertEqual(len(jobs), 500)
        refs = {x["prompt_id"]: x for x in rows("judge_only.jsonl")}
        self.assertEqual(len(refs), 100)
        bank = rubric.validate(read(rubric.BANK))
        with (
            patch.object(j, "chat", side_effect=mockjudge) as api,
            patch.object(
                j,
                "verify_sources",
                side_effect=lambda ref, e, b: {"WISE": {"text": ref["Explanation"]}},
            ),
        ):
            for job in jobs:
                self.assertEqual(set(job), {"mode", "prompt", "id", "seed"})
                mode = job["mode"]
                m = Fake(mode)
                folder = self.root / str(job["id"]) / mode
                tr = g.run(job, m, folder, lookup)
                self.assertEqual(tr["errors"], [])
                self.assertEqual(m.seed, 6665 + job["id"])
                self.assertEqual(
                    len(m.calls), {"S": 0, "F": 1, "P": 1, "A1": 3, "A2": 3}[mode]
                )
                if mode == "P":
                    self.assertEqual(
                        [e["query"] for e in tr["observations"]], [job["prompt"]] * 2
                    )
                    self.assertIn("fake", m.prompt)
                if mode == "F":
                    self.assertEqual(m.prompt, g.T2I.format("a bird") + emu.BOI)
                for kind in j.targets(tr):
                    j.rate(folder, job, refs[job["id"]], bank[job["id"]], kind, True)
                j.rate(folder, job, refs[job["id"]], bank[job["id"]], "image", True)
            self.assertEqual(sum(t.args[1] == j.IMAGE for t in api.call_args_list), 500)
            self.assertEqual(api.call_count, 1300)
        table, err = r.export(self.root, bank)
        with (self.root / "returns.csv").open(encoding="utf-8-sig") as fp:
            audits = list(r.csv.DictReader(fp))
        self.assertEqual(len(audits), 4)
        self.assertTrue(
            all(
                a["weighted_relevance"] == "0.5"
                and a["fully_relevant"] == "0.0"
                and a["coverage"] == "0.5"
                and a["waste_rate"] == "0.5"
                for a in audits
            )
        )
        self.assertEqual(len(r.compare([self.root])), 5)
        self.assertEqual(len((self.root / "review.csv").read_text().splitlines()), 551)
        self.assertFalse(err)
        for row in table:
            if row["category"] != "overall":
                continue
            self.assertEqual(row["weighted_overall"], 55)
            if row["mode"] in ("A1", "A2"):
                self.assertEqual(row["request_logic"], 75)
                self.assertEqual(row["multi_round_logic"], 100)

    def test_official_search_rounds(self):
        batch = (
            "<tool_call>"
            + json.dumps(
                {
                    "name": "image_search",
                    "arguments": {"query": [f"bird {i}" for i in range(13)]},
                }
            )
            + "</tool_call>"
        )
        for mode in ("A1", "A2"):
            folder = self.root / mode
            job = {"id": 10, "prompt": "bird", "seed": 1, "mode": mode}
            m = Fake(mode)
            m.output = iter(
                [
                    batch,
                    tool("image_search"),
                    tool("image_search"),
                    tool("text_search"),
                    tool("text_search"),
                ]
            )
            with patch.object(m, "sample", wraps=m.sample) as sample:
                tr = g.run(job, m, folder, lookup)
                self.assertEqual([c.args[2] for c in sample.call_args_list], [8192] * 5)
            self.assertEqual(tr["errors"], [])
            self.assertTrue(tr["image"] and tr["fallback"])
            self.assertEqual(tr["force_draw_turn"], 6)
            self.assertEqual(tr["fallback_reason"], "force_draw_round")
            self.assertIn("[IMAGE 14]", m.prompt)
            self.assertNotIn("[IMAGE 15]", m.prompt)
            events = tr["observations"]
            self.assertEqual(
                [e["label"] for e in events if e["picture"]], list(range(1, 15)) + [14]
            )
            self.assertEqual(len(list(j.targets(tr))), 19)
            payload, pictures = j.agent_payload(job, tr, folder)
            self.assertEqual(len(pictures), 15)
            self.assertEqual(len(payload["requests"]), 17)
            stats = r.stats([(tr, None, None)])
            self.assertEqual(stats["mean_rounds"], 5)
            self.assertEqual(stats["reference_images"], 15)
            self.assertEqual(stats["query_count"], 17)

    def test_official_token_guards(self):
        for history, primer, reason, compact in [
            (32768, 31744, "no_tool", False),
            (32768, 31745, "no_tool", True),
            (32769, 32780, "context_limit", True),
        ]:
            m = Fake("A1")
            m.output = iter([tool("image_search"), "plain"])
            m.token_count = lambda p, h=history, f=primer: (
                f if p.endswith(emu.BOI) else h
            )
            tr = g.run(
                {"id": 1, "prompt": "p", "seed": 1, "mode": "A1"}, m, self.root, lookup
            )
            self.assertEqual(tr["fallback_reason"], reason)
            self.assertEqual(tr["context_compacted"], compact)
            self.assertEqual("fake" in m.prompt, not compact)

    def test_official_intercept_draw(self):
        m = Fake("A2")
        m.output = iter(
            [
                tool("image_search"),
                '<tool_call>{"name":"draw","arguments":{"prompt":"bird [IMAGE 1]"}}</tool_call>',
            ]
        )
        tr = g.run(
            {"id": 1, "prompt": "p", "seed": 1, "mode": "A2"}, m, self.root, lookup
        )
        self.assertFalse(tr["fallback"])
        self.assertEqual(tr["caption"], "bird [IMAGE 1]")
        self.assertEqual(tr["errors"], [])

    def test_all_pending_returns(self):
        seal(self.root)
        job = next(x for x in rows("jobs.jsonl") if x["mode"] == "A2")
        folder = self.root / str(job["id"]) / job["mode"]
        save(
            folder / "result.json",
            {"job": job, "image": None, "observations": [{}] * 2601},
        )
        args = [
            "judge.py",
            "--live",
            "--run",
            "qa",
            "--kind",
            "returns",
            "--all-pending",
        ]
        with (
            patch("sys.argv", args),
            patch("builtins.print"),
            patch.dict(os.environ, SERPER_API_KEY="mock"),
            patch.object(j, "service_url"),
            patch.object(j, "endpoint"),
            patch.object(j, "frozen", return_value={job["id"]: {}}),
            patch.object(j, "runroot", return_value=self.root),
            patch.object(j, "rate") as rate,
        ):
            j.main()
        self.assertEqual(rate.call_count, 2601)
        self.assertEqual(rate.call_args.args[-1], "return-2601")

    def test_context_force_draw(self):
        m = Fake("A1")
        with patch.object(
            m, "sample", side_effect=[(tool("image_search"), "stop"), emu.Budget()]
        ):
            tr = g.run(
                {"id": 1, "prompt": "original", "seed": 1, "mode": "A1"},
                m,
                self.root,
                lookup,
            )
        self.assertEqual(tr["errors"], [])
        self.assertEqual(tr["fallback_reason"], "context_limit")
        self.assertTrue(tr["context_compacted"] and tr["fallback"] and tr["image"])
        self.assertIn("original", m.prompt)
        self.assertNotIn("fake", m.prompt)
        self.assertEqual(len(tr["observations"]), 1)
        self.assertEqual(r.stats([(tr, None, None)])["format_error_rate"], 0)

    def test_format(self):
        for x in ["", "<tool_call>oops</tool_call>", tool("not_a_tool")]:
            with self.assertRaises(g.BadFormat):
                g.parse(x)
        with self.assertRaises(g.BadFormat):
            g.check_ref("[IMAGE 2]", 1)
        m = Fake("F")
        m.output = iter(["<tool_call>"])
        tr = g.run({"id": 1, "prompt": "p", "seed": 1, "mode": "F"}, m, self.root)
        self.assertEqual(r.stats([(tr, None, None)])["score"], 0)
        self.assertEqual(r.stats([(tr, None, None)])["format_error_rate"], 1)

    def test_fallback_and_skip(self):
        for output, bad in [
            ("plain", True),
            (g.CAP + "bird" + g.CLOSE + emu.BOI, False),
        ]:
            m = Fake("A2")
            m.output = iter([output])
            k = g.run({"id": 1, "prompt": "p", "seed": 1, "mode": "A2"}, m, self.root)
            self.assertTrue(k["image"])
            self.assertEqual(k["fallback"], bad)
            self.assertIsNone(r.stats([(k, None, None)])["score"])
            self.assertIsNone(r.stats([(k, None, None)])["multi_round_logic"])

    def test_raw(self):
        with (
            patch.object(
                t,
                "candidates",
                return_value=(
                    {"candidates": [{"title": "one", "snippet": "two"}]},
                    self.root,
                ),
            ),
            patch.object(
                t, "_select", return_value=([{"title": "one", "snippet": "two"}], None)
            ),
            patch.object(t.Reader, "read", side_effect=AssertionError),
        ):
            self.assertEqual(
                t.search("text_search", "q", "A2", self.root, 1)["text"], "one two"
            )

    def test_quality(self):
        with self.assertRaises(ValueError):
            metrics.quality(
                {"consistency": 6, "realism": 1, "aesthetic": 2, "why": "test"}
            )
        from emu import grid

        self.assertEqual(grid([16, 9, 16, 151851, 151855, 151853]), (16, 16))
        with self.assertRaises(g.BadFormat):
            grid([16, 9, 16, 151851, 151855])

    def test_points(self):
        row = rubric.draft()["items"][0]
        w, _ = rubric.image_weights(row)
        self.assertNotIn("photo", w["realism"])
        points = {k: {p: point(1) for p in vals} for k, vals in w.items()}
        points["consistency"]["secondary2"] = point(0)
        points["consistency"]["secondary3"] = point(0.5)
        score = metrics.image_score(points, row)
        self.assertAlmostEqual(score["consistency"], 4.25)
        self.assertAlmostEqual(score["score"], 94)
        row["photo"] = True
        self.assertIn("photo", rubric.image_weights(row)[0]["realism"])
        with self.assertRaises(ValueError):
            metrics.image_score(points, row)
        with self.assertRaises(ValueError):
            metrics.mark(point(True))
        with self.assertRaises(ValueError):
            metrics.mark(point(0.75))
        self.assertEqual(metrics.weighted({"core": point(1)}, {"core": 70}, 5), 5)

    def test_no_search(self):
        x = {"queries": [], "trajectory": None, "no_search": point(0.5)}
        val = metrics.agent_score(x, {"requests": [], "direct": True})
        self.assertEqual(val["no_search"], 50)
        self.assertIsNone(val["trajectory"])

    def test_ambiguous_timeout(self):
        args = (self.root, "image", "judge", {}, [], lambda v: v, True)
        with patch.object(j, "chat", side_effect=TimeoutError) as api:
            with self.assertRaises(TimeoutError):
                j.verdict(*args)
            with self.assertRaises(RuntimeError):
                j.verdict(*args)
            self.assertEqual(api.call_count, 1)

    def test_review_board(self):
        import json

        import review_server

        view = rubric.render()
        payload = json.loads(
            view.split('<script type="application/json" id="data">', 1)[1].split(
                "</script>", 1
            )[0]
        )
        self.assertEqual(len(payload["info"]), 100)
        self.assertIsNone(payload["session"])
        self.assertNotIn("%%SCRIPT%%", view)
        for row in payload["items"]:
            self.assertTrue(all(payload["info"][str(row["id"])]))
            row.update(checked=False, flag=False, memo="")
        payload["reviewed"] = False
        review_server.check_draft(payload)
        payload["items"][0]["prompt"] += "!"
        with self.assertRaises(ValueError):
            review_server.check_draft(payload)

    def test_freeze(self):
        with (
            patch.object(rubric, "BANK", self.root / "bank.json"),
            patch.object(rubric, "APPROVED", self.root / "approval.json"),
        ):
            p = self.root / "example.json"
            x = rubric.draft()
            save(p, x)
            with self.assertRaises(ValueError):
                rubric.freeze(p)
            for item in x["items"]:
                item["checked"] = True
            x["items"][0]["flag"] = True
            with self.assertRaises(ValueError):
                rubric.check_review(dict(x, reviewed=True, reviewer="unit-test"))
            x["items"][0]["flag"] = False
            save(p, dict(x, reviewed=True, reviewer="unit-test"))
            rubric.freeze(p)
            self.assertEqual(len(rubric.frozen()), 100)
            save(rubric.BANK, x)
            with self.assertRaises(ValueError):
                rubric.frozen()

    def test_nonpublic(self):
        with self.assertRaises(ValueError):
            t.public("https://127.0.0.1/ref")

    def test_service_urls(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                service_url("READER")
            for invalid in (
                "http://example.invalid",
                "https://example.invalid/?q=test",
                "https://user@example.invalid",
            ):
                os.environ["READER_URL"] = invalid
                with self.assertRaises(ValueError):
                    service_url("READER")

    def test_fixed_suite(self):
        from prepare import LOCK

        self.assertEqual(read(SUITE / "manifest.json")["hashes"], LOCK)
        ids = [q["id"] for q in rows("questions.jsonl")]
        self.assertEqual(ids, sorted(rubric.validate(rubric.draft())))
        self.assertEqual(len(set(ids)), 100)


if __name__ == "__main__":
    unittest.main()

"""Offline parity tests for the pinned official checkout (gpu.sh --check)."""

import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import generate as g
import tools_io as t
from common import CFG
from test_eval import Fake, lookup, tool


@unittest.skipUnless(
    os.environ.get("WISE_CHECK_UPSTREAM") == "1", "requires pinned upstream modules"
)
class OfficialTests(unittest.TestCase):
    def setUp(self):
        import run

        self.up = run
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        net = patch.object(
            socket.socket, "connect", side_effect=AssertionError("offline")
        )
        net.start()
        self.addCleanup(net.stop)

    def test_prompt_parity(self):
        up = self.up

        class Tokenizer:
            def encode(self, s, add_special_tokens=False):
                return s

        t.check_upstream()
        cfg = CFG["rollout"]
        self.assertEqual(
            (up.MAX_LLM_CALL_PER_RUN, up.MAX_PROMPT_TOKENS),
            (cfg["max_rounds"], cfg["max_prompt_tokens"]),
        )
        agent = up.EmuAgent(force_draw_round=cfg["force_draw_round"])
        observed = []
        calls = [
            tool("text_search"),
            tool("image_search"),
            tool("image_search"),
            tool("text_search"),
            tool("image_search"),
        ]
        calls[0] = "<think> check the bird </think>" + calls[0]

        def mock_llm(prompt, **kw):
            observed.append(prompt)
            if kw.get("force_image_first"):
                return {"saved_images": ["ok.png"]}
            return {"text": calls[len(observed) - 1]}

        def dispatch(raw, labels):
            call = json.loads(raw)
            item = {"ok": True, "query": call["arguments"]["query"][0]}
            if call["name"] == "text_search":
                item["rank1"] = {"content": "fact"}
            else:
                item["results"] = [
                    {"url": "https://example.invalid/find a bird", "summary": "fact"}
                ]
            return json.dumps([item])

        model = Fake("A1")
        model.assemble = up.assemble_prompt
        model.system, model.prefix = up.SYSTEM_PROMPT, up.USER_PREFIX
        model.rewrite_think = up.rewrite_think_to_bog_eog
        model.output = iter(calls)
        with (
            patch.object(up, "_get_emu_tokenizer", return_value=Tokenizer()),
            patch.object(agent, "_llm", side_effect=mock_llm),
            patch.object(agent, "_dispatch_tool", side_effect=dispatch),
            patch.object(
                agent.server,
                "encode_images",
                return_value={"ok": [True], "tokens": [model.encode(None)]},
            ),
        ):
            agent.run("bird")
        tr = g.run(
            {"id": 10, "prompt": "bird", "seed": 1, "mode": "A1"},
            model,
            self.folder,
            lookup,
        )
        self.assertEqual(tr["force_draw_turn"], 6)
        self.assertEqual(len(observed), 6)
        for actual, expected in zip(
            [*model.calls, model.prompt], observed, strict=True
        ):
            self.assertEqual(actual, expected)

    def test_serper_defaults(self):
        from tool_imagesearch import ImageSearch
        from tool_textsearch import TextSearch

        for name, cls in [("text_search", TextSearch), ("image_search", ImageSearch)]:
            with (
                self.subTest(name=name),
                patch.object(t, "CACHE", self.folder),
                patch.dict(
                    os.environ,
                    {
                        "SERPER_API_KEY": "mock",
                        "SERPER_URL": "https://example.invalid/text",
                        "SERPER_IMAGES_URL": "https://example.invalid/images",
                    },
                ),
                patch.object(t.requests, "post") as post,
            ):
                post.return_value.status_code = 200
                post.return_value.json.return_value = {"images": [], "organic": []}
                cls({"serper_api_key": "mock", "reader": object()}).call(
                    {"query": ["bird"]}
                )
                expected = post.call_args.kwargs["json"]
                t.candidates(name, "bird")
                self.assertEqual(post.call_args.kwargs["json"], expected)
                self.assertEqual(post.call_count, 2)

    def test_reader_and_no_reader(self):
        q = "bird"
        raw = [
            {
                "title": str(n),
                "link": f"https://example.invalid/p{n}",
                "imageUrl": f"https://example.invalid/{n}.png",
                "snippet": "short",
            }
            for n in [1, 2]
        ]
        with (
            patch.object(t, "_page", return_value="body " * 100),
            patch.object(t, "download", return_value=b"png"),
            patch.object(
                t.Reader,
                "read",
                side_effect=[
                    "NO_RELEVANT_INFO",
                    "match",
                    "NO_RELEVANT_INFO",
                    "a" * 1500,
                ],
            ) as reader,
        ):
            found, _ = t._select("image_search", q, raw, self.folder, True)
            self.assertEqual(found[0]["title"], "2")
            _, rank = t._select("text_search", q, raw, self.folder, True)
            self.assertEqual(rank["picked_rank"], 2)
            self.assertEqual(len(rank["content"]), 1000)
            self.assertEqual(reader.call_count, 4)
            first, _ = t._select("image_search", q, raw, self.folder, False)
            self.assertEqual(first[0]["title"], "1")
            self.assertEqual(reader.call_count, 4)

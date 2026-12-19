"""One job = one question, one mode and one checkpoint. No connection to judge_only.jsonl."""

import argparse
import json
import os
import re
import time
from pathlib import Path

from common import (
    CFG,
    endpoint,
    filtered,
    meter,
    rows,
    runroot,
    seal,
    service_url,
    write,
)
from emu import BOI, BadFormat, Budget, engine
from prepare import MODES, sha
from tools_io import search

T2I = "<|extra_203|>You are a helpful assistant for t2i task. USER: {} ASSISTANT: <|extra_100|>"
UNC = "<|extra_203|>You are a helpful assistant. USER:  ASSISTANT: <|extra_100|>" + BOI
CAP = "<|extra_50|>"
CLOSE = "<|extra_51|>"
REWRITE = "Rewrite the user's image request once as one standalone visual prompt. Preserve language, entities, quantities, relations, factual constraints and any quoted text. Do not invent unknown facts. Return only that prompt, no analysis, tags, tool calls or images."
CALL = re.compile(r"<tool_call>\s*([\s\S]*?)\s*</tool_call>")


def clean(s):
    return re.sub(r"(?:<\|extra_61\|>)?(?:<\|extra_(?:101|204)\|>)+\s*$", "", s).strip()


def parse(s):
    m = CALL.search(s)
    if not m:
        raise BadFormat("missing_call_or_draw")
    try:
        c = json.loads(m[1])
        name = c["name"]
        args = c["arguments"]
        if name == "draw":
            caption = args["prompt"].strip()
            if not caption:
                raise ValueError
            return name, caption, m, {}
        qs = args["query"]
        if isinstance(qs, str):
            qs = [qs]
        if (
            name not in ("text_search", "image_search")
            or not isinstance(qs, list)
            or not qs
            or any(not isinstance(q, str) or not q.strip() or "<|" in q for q in qs)
        ):
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise BadFormat("invalid_tool_protocol") from e
    opts = {}
    if "count" in args:
        try:
            opts["count"] = int(args["count"])
        except (ValueError, TypeError, OverflowError) as e:
            raise BadFormat("invalid_tool_protocol") from e
    if name == "text_search" and "fetch_rank1" in args:
        opts["fetch_rank1"] = bool(args["fetch_rank1"])
    return name, qs, m, opts


def check_ref(text, n):
    if any(not 1 <= int(i) <= n for i in re.findall(r"\[IMAGE (\d+)\]", text)):
        raise BadFormat("unknown_reference")
    residual = re.sub(r"\[IMAGE [1-9]\d*\]", "", text)
    if re.search(
        r"\[\s*(?:image|img|图片)|\bimage\s*#?\s*\d+\b|(?:图片|参考图)\s*#?\s*\d+",
        residual,
        re.IGNORECASE,
    ):
        raise BadFormat("bad_reference")


def rewrite(model, prompt, seed, trace, allow_refs=0):
    raw, finish = model.sample(prompt, seed, 512)
    text = clean(raw)
    trace["decisions"].append(
        {"action": "rewrite", "output": text[:2500], "finish": finish}
    )
    if (
        finish != "stop"
        or not text
        or re.search(
            r"<\||</?(tool|image|think|draw)|(?:text|image)_search|(?:^|\n)\s*(?:(?:prompt|option|方案|版本)\s*[12AB]|[12][.、)])",
            text,
            re.IGNORECASE,
        )
    ):
        raise BadFormat("invalid_rewrite")
    check_ref(text, allow_refs)
    trace["caption"] = text
    return text


def observe(model, trace, folder, name, qs, round_id, lookup, **opts):
    events = trace["observations"]
    blocks = []
    labels = {e["image_url"]: e["label"] for e in events if e["picture"]}
    for q in qs:
        event = lookup(name, q, trace["job"]["mode"], folder, len(events) + 1, **opts)
        event.update(round=round_id)
        content = event["text"]
        if event.get("error"):
            content = "[error] " + event["error"]
        if event["picture"]:
            n = labels.setdefault(event["image_url"], len(labels) + 1)
            event["label"] = n
            content = f"<desp>{content}</desp>[IMAGE {n}] " + model.encode(
                folder / event["picture"]
            )
        events.append(event)
        blocks.append(
            "query : "
            + filtered(q).strip()
            + "\n查询结果 : "
            + (content or "[no content]")
        )
    return "\n" + "\n\n".join(blocks) + "\n"


def run(job, model, folder, lookup=search):
    folder.mkdir(parents=True, exist_ok=True)
    meter(folder)
    start = time.monotonic()
    mode, q, seed = job["mode"], job["prompt"], job["seed"]
    rollout = CFG["rollout"]
    tr = {
        "job": job,
        "errors": [],
        "decisions": [],
        "observations": [],
        "fallback": False,
        "context_compacted": False,
        "image": None,
        "status": "ok",
    }

    def paint(prompt, unc=None):
        model.draw(prompt, seed, folder, unc)
        tr["image"] = sha((folder / "output.png").read_bytes())

    def initial_history():
        return [
            {"role": "system", "content": model.system},
            {"role": "user", "content": model.prefix + q.strip()},
        ]

    def force_draw(history, reason):
        tr["fallback"] = True
        tr["fallback_reason"] = reason
        tr["caption"] = (
            "Based on all retrieved information and reference images above, render the final image now."
        )

        def prompt_for(messages):
            return (
                model.assemble(messages, open_assistant=False)
                + "<|extra_100|>"
                + CAP
                + " "
                + tr["caption"]
                + " "
                + CLOSE
                + "\n"
                + BOI
            )

        prompt = prompt_for(history)
        if model.token_count(prompt) > rollout["max_prompt_tokens"] - 1024:
            tr["context_compacted"] = True
            prompt = prompt_for(initial_history())
        paint(prompt)

    def validate_caption():
        try:
            check_ref(
                tr["caption"],
                max((e.get("label", 0) for e in tr["observations"]), default=0),
            )
        except BadFormat as e:
            tr["errors"].append(str(e))

    def agent():
        history = initial_history()
        for turn in range(1, rollout["max_rounds"] + 1):
            if rollout["force_draw_round"] and turn >= rollout["force_draw_round"]:
                tr["force_draw_turn"] = turn
                return force_draw(history, "force_draw_round")
            prompt = model.assemble(history)
            raw, stop = model.sample(
                prompt, seed + 20000 + turn, rollout["max_new_tokens"]
            )
            body = clean(raw)
            if body.endswith(BOI):
                desc = re.findall(
                    re.escape(CAP) + r"([\s\S]*?)" + re.escape(CLOSE), body
                )
                tr["decisions"].append({"action": "draw", "turn": turn})
                if (
                    len(desc) != 1
                    or not desc[0].strip()
                    or not body[: -len(BOI)].strip().endswith(CLOSE)
                ):
                    tr["errors"].append("caption_format")
                tr["caption"] = desc[0] if desc else ""
                validate_caption()
                if "<tool_response>" in body:
                    tr["errors"].append("fabricated_return")
                return paint(prompt + body)
            body = model.rewrite_think(body)
            try:
                name, qs, m, opts = parse(body)
            except BadFormat as e:
                tr["errors"].append(str(e))
                tr["decisions"].append({"turn": turn, "action": "malformed"})
                history.append({"role": "assistant", "content": body})
                if not CALL.search(body):
                    return force_draw(history, "no_tool")
                history.append(
                    {
                        "role": "tool",
                        "content": json.dumps(
                            {"ok": False, "error": "invalid tool call"}
                        ),
                    }
                )
                if (
                    model.token_count(model.assemble(history))
                    > rollout["max_prompt_tokens"]
                ):
                    return force_draw(history, "context_limit")
                continue
            if name == "draw":
                tr["decisions"].append({"turn": turn, "action": "intercept_draw"})
                tr["caption"] = qs
                validate_caption()
                head = body[: m.start()].rstrip()
                return paint(
                    prompt
                    + (head + "\n" if head else "")
                    + CAP
                    + " "
                    + qs
                    + " "
                    + CLOSE
                    + "\n"
                    + BOI
                )
            if "<tool_response>" in body:
                tr["errors"].append("fabricated_return")
            if body[m.end() :].strip() or stop != "stop":
                tr["errors"].append("extra_or_truncated_output")
            tr["decisions"].append(
                {"turn": turn, "action": name, "queries": qs, **opts}
            )
            ans = observe(model, tr, folder, name, qs, turn, lookup, **opts)
            history.extend(
                [
                    {"role": "assistant", "content": body},
                    {"role": "tool", "content": ans},
                ]
            )
            tokens = model.token_count(model.assemble(history))
            tr["decisions"][-1]["prompt_tokens"] = tokens
            if tokens > rollout["max_prompt_tokens"]:
                return force_draw(history, "context_limit")
        force_draw(history, "max_rounds")

    try:
        if mode == "S":
            paint(T2I.format(q) + BOI, UNC)
        elif mode == "F":
            text = rewrite(
                model,
                "<|extra_203|>You are a helpful assistant. USER: "
                + REWRITE
                + "\n\n"
                + q
                + " ASSISTANT: <|extra_100|>",
                seed + 10000,
                tr,
            )
            paint(T2I.format(text) + BOI, UNC)
        elif mode == "P":
            blocks = [
                observe(model, tr, folder, name, [q], 1, lookup)
                for name in ("text_search", "image_search")
            ]
            if (
                not tr["observations"][0]["text"]
                or not tr["observations"][1]["picture"]
            ):
                tr["status"] = "empty_prefetch"
            else:
                evidence = "\n\n".join(blocks)
                prompt = model.assemble(
                    [
                        {
                            "role": "system",
                            "content": REWRITE
                            + " Use the supplied evidence and cite references only as [IMAGE 1].",
                        },
                        {
                            "role": "user",
                            "content": q
                            + "\n<tool_response>\n"
                            + evidence
                            + "\n</tool_response>",
                        },
                    ]
                )
                text = rewrite(model, prompt, seed + 10000, tr, 1)
                paint(prompt + CAP + text + CLOSE + "\n" + BOI)
        elif mode in ("A1", "A2"):
            try:
                agent()
            except Budget:
                # Local.sample checks the context before dispatching to vLLM.
                # Match upstream's compact draw without sampling a second image.
                tr["context_compacted"] = True
                if "caption" in tr and not tr["fallback"]:
                    tr["requested_caption"] = tr["caption"]
                force_draw(initial_history(), "context_limit")
        else:
            raise ValueError(mode)
    except BadFormat as e:
        tr["status"] = "malformed"
        tr["errors"].append(str(e))
    except Budget:
        tr["status"] = "context_limit"
    tr["seconds"] = round(time.monotonic() - start, 3)
    write(folder / "result.json", tr)
    return tr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--id", type=int)
    ap.add_argument("--modes", nargs="+", choices=MODES, default=MODES)
    ap.add_argument("--limit", type=int, default=1)
    ap.add_argument("--live", action="store_true", required=True)
    a = ap.parse_args()
    from rubric import frozen

    frozen()
    root = runroot(a.run)
    weight = Path(os.environ["EMU_MODEL_PATH"]).resolve()
    seal(
        root,
        {
            "model": str(weight),
            "index": sha((weight / "model.safetensors.index.json").read_bytes()),
        },
    )
    jobs = [
        j
        for j in rows("jobs.jsonl")
        if (not a.id or j["id"] == a.id)
        and j["mode"] in a.modes
        and not (root / str(j["id"]) / j["mode"] / "result.json").exists()
    ]
    if not jobs or a.limit < 1:
        print("No pending matching jobs")
        return
    jobs = jobs[: a.limit]
    for mode in {j["mode"] for j in jobs}:
        if mode in ("A1", "A2", "P") and not os.getenv("SERPER_API_KEY"):
            raise ValueError("SERPER_API_KEY missing")
        if mode in ("A1", "A2", "P"):
            service_url("SERPER")
            service_url("SERPER_IMAGES")
        if mode in ("A1", "P"):
            endpoint("READER")
            service_url("PAGE_READER")
    with engine() as model:
        for j in jobs:
            folder = root / str(j["id"]) / j["mode"]
            try:
                r = run(j, model, folder)
            except Exception as exc:  # noqa: BLE001 - isolate failed jobs without leaking provider details
                write(
                    folder / "infra.json",
                    {"error": type(exc).__name__, "epoch": int(time.time())},
                )
                raise RuntimeError(
                    f"Technical failure {j['id']} {j['mode']}: {type(exc).__name__}. Pending retry."
                ) from None
            print(j["id"], j["mode"], r["status"], r["seconds"], flush=True)


if __name__ == "__main__":
    main()

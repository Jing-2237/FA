"""Local adapter for the pinned official Emu3.5 patched vLLM installation."""

from contextlib import contextmanager
from pathlib import Path

from PIL import Image

from common import CFG, rows
from prepare import save

BOI = "<|image start|>"
END = "<|image end|>"


class BadFormat(Exception):
    pass


class Budget(Exception):
    pass


def preflight():
    import server
    import vllm
    from prompt import SYSTEM_PROMPT, USER_PREFIX
    from template import assemble_prompt
    from transformers import AutoTokenizer

    from tools_io import check_upstream

    check_upstream()

    if vllm.__version__ != "0.11.0":
        raise RuntimeError("unexpected vLLM")
    path = Path(server.TOKENIZER_PATH)
    tok = AutoTokenizer.from_pretrained(
        str(path),
        special_tokens_file=str(path / "emu3_vision_tokens.txt"),
        local_files_only=True,
        trust_remote_code=True,
    )
    cfg = server._build_cfg(tok)
    if tok.encode(BOI) != [151852] or tok.encode(END) != [151853]:
        raise ValueError("tokenizer")
    server.STATE["eoi_id"] = 151853
    q = rows("questions.jsonl")
    lengths = [
        len(
            tok.encode(
                assemble_prompt(
                    [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": USER_PREFIX + x["prompt"]},
                    ]
                )
            )
        )
        for x in q
    ]
    req = server.GenerateRequest(prompt="check")
    a = server._make_image_sp(req, cfg)
    b = server._make_text_sp(req, cfg, [151852], 512)
    if (
        a.max_tokens != 8192
        or b.max_tokens != 512
        or a.extra_args["area"] != CFG["area"]
    ):
        raise ValueError("sampling")
    print(
        "CPU preflight OK",
        len(q),
        "prompt lengths",
        min(lengths),
        max(lengths),
        "no GPU or paid calls",
    )


def grid(ids):
    try:
        if ids[-1] != 151853 or ids.count(151853) != 1 or ids.count(151851) != 1:
            raise ValueError
        k = ids.index(151851)
        if not all(i == 9 or 15 <= i <= 24 for i in ids[:k]):
            raise ValueError
        h, w = map(
            int, "".join("*" if i == 9 else str(i - 15) for i in ids[:k]).split("*")
        )
        seq = ids[k + 1 :]
        if (
            h <= 0
            or w <= 0
            or len(seq) != h * (w + 1)
            or seq[w :: w + 1] != [151846] * (h - 1) + [151853]
        ):
            raise ValueError
        if any(
            not 151854 <= v <= 282925 for k, v in enumerate(seq) if k % (w + 1) != w
        ):
            raise ValueError
        return w * 16, h * 16
    except (ValueError, IndexError) as e:
        raise BadFormat("invalid_image_tokens") from e


class Local:
    def __init__(self, s):
        self.s = s
        self.st = s.STATE
        self.tok = self.st["tokenizer"]
        from prompt import SYSTEM_PROMPT, USER_PREFIX
        from template import assemble_prompt
        from tool_response_format import rewrite_think_to_bog_eog

        self.rewrite_think = rewrite_think_to_bog_eog

        self.system, self.prefix, self.assemble = (
            SYSTEM_PROMPT,
            USER_PREFIX,
            assemble_prompt,
        )

    def encode(self, p):
        r = self.s.encode_images(self.s.EncodeImagesRequest(refs=[str(p.resolve())]))
        if not r["ok"][0] or BOI not in r["tokens"][0]:
            raise RuntimeError("IBQ encode failed")
        return r["tokens"][0]

    def token_count(self, prompt):
        return len(self.tok.encode(prompt, add_special_tokens=False))

    def sample(self, prompt, seed, limit=8192, image=False, uncond=None):
        s = self.s
        st = self.st
        req = s.GenerateRequest(
            prompt=prompt,
            force_image_first=image,
            allow_native_image=True,
            skip_post_image=True,
            text_temperature=CFG["temperature"],
            text_top_k=CFG["text_top_k"],
            text_top_p=CFG["text_top_p"],
            image_temperature=CFG["temperature"],
            image_top_k=CFG["image_top_k"],
            image_top_p=CFG["image_top_p"],
        )
        sp = (
            s._make_image_sp(req, st["cfg"])
            if image
            else s._make_text_sp(req, st["cfg"], st["text_stop"], limit)
        )
        sp.seed = seed

        def encode(text):
            ids = self.tok.encode(text, add_special_tokens=False)
            if not ids or ids[0] != st["bos_id"]:
                ids.insert(0, st["bos_id"])
            return ids

        ids = encode(prompt)
        args = {
            "prompt_token_ids": ids,
            "uncond_prompt_token_ids": encode(uncond) if uncond else ids,
        }
        # The agent's 32768-token input guard is separate from the engine's
        # checkpoint-dependent window. Do not reserve 8192 inside the former.
        if (
            max(map(len, args.values()))
            >= st["model"].llm_engine.model_config.max_model_len
        ):
            raise Budget
        r = st["model"].generate(args, sampling_params=sp, use_tqdm=False)[0].outputs[0]
        ids = list(r.token_ids)
        if image:
            return ids
        return self.tok.decode(ids, skip_special_tokens=False), r.finish_reason

    def draw(self, prompt, seed, folder, uncond=None):
        from decode_utils import _decode_one_image

        ids = self.sample(prompt, seed, image=True, uncond=uncond)
        save(folder / "image_ids.json", ids)
        size = grid(ids)
        path = _decode_one_image(
            BOI + self.tok.decode(ids, skip_special_tokens=False),
            self.st["vq_model"],
            str(folder),
        )
        if not path:
            raise RuntimeError("VQ decode")
        with Image.open(path) as im:
            if im.size != size:
                raise RuntimeError("VQ shape mismatch")
            im.convert("RGB").save(folder / "output.png")


@contextmanager
def engine():
    import server
    import torch
    import vllm
    from fastapi.testclient import TestClient

    if vllm.__version__ != "0.11.0":
        raise RuntimeError("Wrong vLLM version")
    with TestClient(server.app), torch.inference_mode():
        yield Local(server)

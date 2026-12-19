"""Check existing setup offline, or run ONE opt-in visual judge capability probe."""

import argparse
import json
import os
import secrets
import tempfile
from pathlib import Path

from PIL import Image

from common import CFG, chat, endpoint, rows, service_url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-judge", action="store_true")
    args = parser.parse_args()
    if not args.live_judge:
        for role in ("JUDGE", "READER"):
            try:
                endpoint(role)
                ok = True
            except (KeyError, ValueError):
                ok = False
            print(role, CFG[role.lower()], "credentials present", ok)
        print("Serper key present", bool(os.getenv("SERPER_API_KEY")))
        for role in ("SERPER", "SERPER_IMAGES", "PAGE_READER"):
            try:
                service_url(role)
                ok = True
            except ValueError:
                ok = False
            print(role, "URL present", ok)
        print(len(rows("jobs.jsonl")), "jobs. No external model called.")
        return
    colors = ["red", "green", "blue", "yellow", "black", "white"]
    expected = secrets.SystemRandom().sample(colors, 4)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "blind.png"
        im = Image.new("RGB", (384, 384))
        for i, c in enumerate(expected):
            im.paste(
                c,
                ((i % 2) * 192, (i // 2) * 192, (i % 2 + 1) * 192, (i // 2 + 1) * 192),
            )
        im.save(p)
        raw, meta = chat(
            "JUDGE",
            "Identify the four color quadrants, row-major top left to bottom right. Return only JSON with a colors array of four names in lowercase.",
            {"choices": colors},
            [p],
        )
        if json.loads(raw)["colors"] != expected:
            raise ValueError("Vision probe failed")
        print("Vision input and JSON OK", meta["requested"], meta["served"])


if __name__ == "__main__":
    main()

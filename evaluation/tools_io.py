"""Matched Serper candidates. Immutable first successful response is reused for identical queries."""

import io
import ipaddress
import json
import os
import socket
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import requests
import urllib3
from PIL import Image, ImageOps

from common import CFG, chat, cost_event, filtered, read, service_url, write
from prepare import sha

CACHE = Path("private/search")


def public(url):
    u = urlsplit(url)
    if u.scheme != "https" or u.port not in (None, 443) or u.username or not u.hostname:
        raise ValueError("Non-public URL")
    addresses = [
        x[4][0] for x in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    ]
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError("Non-public IP")
    return u, addresses[0]


def download(url):
    u, ip = public(url)
    with urllib3.HTTPSConnectionPool(
        ip,
        port=443,
        server_hostname=u.hostname,
        assert_hostname=u.hostname,
        timeout=urllib3.Timeout(connect=5, read=15),
        retries=False,
    ) as pool:
        res = pool.urlopen(
            "GET",
            urlunsplit(("", "", u.path or "/", u.query, "")),
            headers={"Host": u.hostname},
            preload_content=False,
            redirect=False,
            retries=False,
        )
        if res.status != 200 or not res.headers.get("Content-Type", "").startswith(
            "image/"
        ):
            raise ValueError("Bad image")
        raw = res.read(12_000_001, decode_content=False)
        if len(raw) > 12_000_000:
            raise ValueError("Image too large")
    with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as im:
        if im.width * im.height > 24000000 or min(im.size) < 80:
            raise ValueError("Image size")
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1024, 1024))
        out = io.BytesIO()
        im.save(out, format="PNG")
        return out.getvalue()


def candidates(tool, q):
    key = sha(json.dumps([tool, q, "serper-v1"], ensure_ascii=False).encode())
    d = CACHE / key
    p = d / "data.json"
    if p.exists():
        return read(p), d
    is_img = tool == "image_search"
    url = service_url("SERPER_IMAGES" if is_img else "SERPER")
    resp = requests.post(
        url,
        json={"q": q, "num": 10},
        headers={"X-API-KEY": os.environ["SERPER_API_KEY"]},
        timeout=45,
        allow_redirects=False,
    )
    if resp.status_code != 200:
        raise RuntimeError("Search HTTP " + str(resp.status_code))
    ans = resp.json()
    cost_event("SEARCH", {"credits": ans.get("credits")})
    results = ans["images" if is_img else "organic"]
    if not isinstance(results, list):
        raise TypeError("Serper schema")
    picked = []
    if is_img:
        for item in results[:10]:
            try:
                png = download(item["imageUrl"])
            except (
                ValueError,
                KeyError,
                TypeError,
                urllib3.exceptions.HTTPError,
                OSError,
                Image.DecompressionBombError,
            ):
                continue
            d.mkdir(parents=True, exist_ok=True)
            (d / "ref.png").write_bytes(png)
            picked = [
                {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "image": item["imageUrl"],
                    "sha": sha(png),
                }
            ]
            break
        if results and not picked:
            raise RuntimeError("All candidate image downloads failed")
    else:
        picked = [
            {k: r.get(k, "") for k in ("title", "snippet", "link")}
            for r in results[: CFG["top_text"]]
        ]
    data = {
        "query": q,
        "candidates": results,
        "selected": picked,
        "epoch": int(time.time()),
    }
    write(p, data)
    return data, d


def summarize(q, items, d):
    p = d / (
        "reader-"
        + sha(json.dumps([CFG["reader"], CFG["max_chars"], "v1"]).encode())
        + ".json"
    )
    if not p.exists():
        page = ""
        link = items[0].get("link")
        if link:
            try:
                public(link)
                with requests.get(
                    service_url("PAGE_READER") + "/" + link,
                    timeout=35,
                    stream=True,
                    allow_redirects=False,
                ) as r:
                    if r.status_code == 200:
                        page = r.raw.read(50000, decode_content=True).decode(
                            "utf8", "replace"
                        )[:18000]
            except (ValueError, OSError, urllib3.exceptions.HTTPError):
                pass
        summary, meta = chat(
            "READER",
            "Extract relevant facts from these sources only, in the query language. Never invent details. If insufficient, say what is unknown. Do not write an image prompt. Max 160 words.",
            {"query": q, "results": items, "source_text": page},
        )
        write(p, {"summary": summary, "source_text": page, "meta": meta})
    return read(p)


def search(tool, q, mode, folder, num):
    data, d = candidates(tool, q)
    items = data["selected"]
    event = {
        "tool": tool,
        "query": q,
        "snapshot": d.name,
        "text": "",
        "picture": None,
        "kind": "empty",
    }
    if not items:
        return event
    raw = "\n".join(
        " ".join(str(r.get(k) or "") for k in ("title", "snippet")).strip()
        for r in items
    )
    event["before"] = filtered(raw)[: CFG["max_chars"]]
    event["links"] = [r["link"] for r in items if r.get("link")]
    if mode == "A2":
        value = raw
        event["kind"] = "raw"
    else:
        result = summarize(q, items, d)
        value = result["summary"]
        event["kind"] = "gpt_page" if result["source_text"] else "gpt_snippet"
    event["text"] = filtered(value)[: CFG["max_chars"]]
    if tool == "image_search":
        pic = (d / "ref.png").read_bytes()
        if sha(pic) != items[0]["sha"]:
            raise ValueError("Cache mismatch")
        dest = folder / f"ref-{num}.png"
        dest.write_bytes(pic)
        event.update(picture=dest.name, png_sha256=sha(pic))
    return event

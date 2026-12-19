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


def candidates(tool, q, count=None):
    """Cache the same raw Serper response across the reader and no-reader arms."""
    is_img = tool == "image_search"
    params = (
        {"q": q, "num": 1, "gl": "us", "hl": "en"} if is_img else {"q": q, "num": 10}
    )
    if count is not None:
        params["num"] = count
    key = sha(
        json.dumps([tool, params, "official-serper-v4"], ensure_ascii=False).encode()
    )
    d = CACHE / key
    p = d / "data.json"
    if p.exists():
        return read(p), d
    url = service_url("SERPER_IMAGES" if is_img else "SERPER")
    resp = requests.post(
        url,
        json=params,
        headers={"X-API-KEY": os.environ["SERPER_API_KEY"]},
        timeout=100,
        allow_redirects=False,
    )
    if resp.status_code != 200:
        raise RuntimeError("Search HTTP " + str(resp.status_code))
    ans = resp.json()
    cost_event("SEARCH", {"credits": ans.get("credits")})
    results = ans["images" if is_img else "organic"]
    if not isinstance(results, list):
        raise TypeError("Serper schema")
    data = {"query": q, "candidates": results, "epoch": int(time.time())}
    write(p, data)
    return data, d


def check_upstream():
    """Use the actual pinned DataRoller selectors; no calls to any provider."""
    from tool_imagesearch import ImageSearch
    from tool_reader import PROMPT_TEMPLATE
    from tool_textsearch import TextSearch

    for cls in (ImageSearch, TextSearch):
        tool = cls({"reader": object()})
        if tool.page_max_chars != 128000 or tool.rank_fallback_max != 4:
            raise RuntimeError("Unexpected DataRoller reader settings")
    if not tool.rank1_max_chars == 1000 or not PROMPT_TEMPLATE:
        raise RuntimeError("Unexpected DataRoller text settings")


def _page(url):
    # Keep the local HTTPS/public-host policy while using upstream page processing.
    public(url)
    with requests.get(
        service_url("PAGE_READER") + "/" + url.lstrip("/"),
        timeout=110,
        stream=True,
        allow_redirects=False,
    ) as response:
        if response.status_code != 200:
            response.raise_for_status()
            return ""
        return response.raw.read(640000, decode_content=True).decode("utf8", "replace")


class Reader:
    def __init__(self, d):
        self.d = d
        self.failed = False

    def read(self, query, doc):
        from tool_reader import PROMPT_TEMPLATE

        prompt = PROMPT_TEMPLATE.format(query=query.strip(), doc=doc.strip())
        p = self.d / (
            "reader-" + sha(json.dumps([CFG["reader"], prompt]).encode()) + ".json"
        )
        if not p.exists():
            try:
                answer, meta = chat(
                    "READER",
                    "Apply the extraction instructions to the supplied document.",
                    prompt,
                )
                write(p, {"summary": answer.strip(), "source_text": doc, "meta": meta})
            except Exception:
                # Upstream interprets reader failures as no evidence. Keep a billing
                # or transport failure pending so it does not affect model scores.
                self.failed = True
                raise
        return read(p)["summary"]


def _select(tool, q, raw, d, use_reader, count=None):
    from unittest.mock import patch

    import tool_imagesearch as image_tool
    from tool_textsearch import TextSearch

    reader = Reader(d)
    config = {"reader": reader, "verify_page_relevance": use_reader}
    if tool == "text_search":
        text = TextSearch(config)
        items = text._normalize_results(raw, 10 if count is None else count)
        if not use_reader:
            return items[: CFG["top_text"]], None
        text._jina_request = _page
        rank = text._rank1_from_results(q, items)
        if reader.failed:
            raise RuntimeError("Reader failed")
        if rank:
            evidence = (
                [items[rank["picked_rank"] - 1]] if rank["picked_rank"] else items[:5]
            )
            return evidence, rank
        return [], None

    # Upstream probes URLs directly. Probe through our validated public-only
    # downloader and reuse the same bytes for the audit and the IBQ input.
    pictures = {}

    def probe(url, timeout):
        try:
            pictures[url] = download(url)
            return True
        except (
            ValueError,
            TypeError,
            urllib3.exceptions.HTTPError,
            OSError,
            Image.DecompressionBombError,
        ):
            return False

    images = image_tool.ImageSearch(config)
    images._jina_request = _page
    with patch.object(image_tool, "_url_downloadable", probe):
        chosen = images._normalize_results(raw, 1 if count is None else count, query=q)
    if reader.failed:
        raise RuntimeError("Reader failed")
    if not chosen:
        return [], None
    item = chosen[0]
    png = pictures[item["url"]]
    (d / "ref.png").write_bytes(png)
    item["sha"] = sha(png)
    return [item], None


def search(tool, q, mode, folder, num, count=None, fetch_rank1=True):
    data, snapshot = candidates(tool, q, count)
    use_reader = mode != "A2"
    # Raw results are shared. The official relevance filter can change the
    # selected URL relative to A2, so do not share selected-image files.
    d = snapshot / (("reader-" + sha(CFG["reader"].encode())) if use_reader else "raw")
    if not fetch_rank1:
        d = d / "no-rank1"
    d.mkdir(parents=True, exist_ok=True)
    selection = d / "selection.json"
    if not selection.exists():
        selected, rank = (
            _select(tool, q, data["candidates"], d, use_reader, count)
            if fetch_rank1
            else ([], None)
        )
        write(selection, {"items": selected, "rank": rank})
    result = read(selection)
    items, rank = result["items"], result["rank"]
    event = {
        "tool": tool,
        "query": q,
        "snapshot": snapshot.name,
        "selection": d.name,
        "text": "",
        "picture": None,
        "kind": "empty",
    }
    if not items:
        if tool == "image_search":
            event["error"] = f"No image results found for query: {filtered(q)}"
        elif not data["candidates"]:
            event["error"] = "Google search returned no results."
        return event
    raw = "\n".join(
        " ".join(str(r.get(k) or "") for k in ("title", "snippet")).strip()
        for r in items
    )
    event["before"] = filtered(raw)
    event["links"] = [
        s for r in items if (s := r.get("source_page_url") or r.get("url"))
    ]
    if not use_reader:
        value = raw[: CFG["max_chars"]]
        event["kind"] = "raw"
    elif tool == "text_search":
        value = (rank["title"] + " | " if rank.get("title") else "") + rank["content"]
        event["kind"] = rank["summary_mode"]
        event["picked_rank"] = rank["picked_rank"]
    else:
        value = items[0]["summary"]
        event["kind"] = "reader"
    event["text"] = filtered(value)
    if tool == "image_search":
        pic = (d / "ref.png").read_bytes()
        if sha(pic) != items[0]["sha"]:
            raise ValueError("Cache mismatch")
        dest = folder / f"ref-{num}.png"
        dest.write_bytes(pic)
        event.update(picture=dest.name, png_sha256=sha(pic), image_url=items[0]["url"])
    return event

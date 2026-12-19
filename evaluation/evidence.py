"""Independent retrieval for the auditor only. Never inject into generation."""

import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

from common import SUITE, cost_event, read, service_url, write
from prepare import sha


def domain(url):
    host = (urlsplit(url).hostname or "").lower().strip(".")
    parts = host.split(".")
    n = (
        3
        if len(parts) > 2
        and len(parts[-1]) == 2
        and parts[-2] in ("ac", "gov", "com", "org", "co", "edu", "net")
        else 2
    )
    return ".".join(parts[-n:])


def verify_sources(ref, event, blocked):
    sources = {"WISE": {"source": "WISE Explanation", "text": ref["Explanation"]}}
    bank = SUITE / "verified_facts.json"
    if bank.exists():
        for f in read(bank).get(str(ref["prompt_id"]), []):
            if (
                f["source"].startswith("https://")
                and domain(f["source"]) not in blocked
            ):
                sources["manual" + str(len(sources))] = {
                    "source": f["source"],
                    "text": f["quote"],
                }
    if not event["text"] and not event.get("before"):
        return sources
    q = (
        " ".join(event["query"].split())[:230]
        + " reference facts "
        + ref["Prompt"][:125]
    )
    q += "".join(" -site:" + s for s in sorted(blocked)[:6] if s)
    key = sha(json.dumps([q, sorted(blocked)], ensure_ascii=False).encode())
    p = Path("private/independent") / (key + ".json")
    if not p.exists():
        r = requests.post(
            service_url("SERPER"),
            json={"q": q, "num": 10},
            headers={"X-API-KEY": os.environ["SERPER_API_KEY"]},
            timeout=45,
            allow_redirects=False,
        )
        if r.status_code != 200:
            raise RuntimeError("Independent search HTTP " + str(r.status_code))
        result = r.json()
        cost_event("VERIFY", {"credits": result.get("credits")})
        found = []
        used = set(blocked)
        for v in result["organic"]:
            link = v.get("link") or ""
            host = domain(link)
            excerpt = v.get("snippet") or ""
            if (
                not link.startswith("https://")
                or not host
                or host in used
                or not excerpt
            ):
                continue
            used.add(host)
            found.append({"source": link, "text": excerpt[:1200]})
            if len(found) == 4:
                break
        write(p, {"query": q, "results": found, "epoch": int(time.time())})
    for i, it in enumerate(read(p)["results"]):
        if domain(it["source"]) not in blocked:
            sources["ext" + str(i)] = it
    return sources

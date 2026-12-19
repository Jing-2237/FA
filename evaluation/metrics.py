from common import CFG
from rubric import image_weights

DIMS = ["consistency", "realism", "aesthetic"]


def check(x, msg="Invalid judgment schema"):
    if not x:
        raise ValueError(msg)


def nonempty(x):
    check(isinstance(x, str) and x.strip())


def mark(item):
    nonempty(item["why"])
    s = item["score"]
    check(type(s) in (float, int) and s in (0, 0.5, 1))
    return s


def weighted(inputs, weights, scale=100, na=()):
    check(set(inputs) == set(weights))
    num = den = 0
    for k, w in weights.items():
        if inputs[k]["score"] is None:
            check(k in na)
            nonempty(inputs[k]["why"])
            continue
        den += w
        num += w * mark(inputs[k])
    check(den > 0)
    return num * scale / den


def quality(x):
    for k in DIMS:
        check(type(x[k]) in (int, float) and 0 <= x[k] <= 5)
    return round(20 * sum(w * x[k] for k, w in zip(DIMS, CFG["weights"])), 6)


def image_score(raw, row):
    weights, _ = image_weights(row)
    check(set(raw) == set(weights))
    vals = {k: weighted(raw[k], w, 5) for k, w in weights.items()}
    return dict(**vals, score=quality(vals), points=raw)


def agent_score(raw, payload):
    queries = payload["requests"]
    check(len(queries) == len(raw["queries"]))
    scores = []
    for q, it in zip(queries, raw["queries"]):
        check(it["id"] == q["id"])
        scores.append(
            weighted(
                it["points"], CFG["query"], na={"complement"} if q["id"] == 1 else set()
            )
        )
    tr = None
    skip = None
    if queries:
        multi = len({q["turn"] for q in queries}) >= 2
        points = raw["trajectory"]
        if not multi:
            check(points["coherence"]["score"] is None)
        na = {"correction", "use"} | ({"coherence"} if not multi else set())
        if payload["events"]:
            na.discard("use")
        tr = weighted(points, CFG["trajectory"], na=na)
        check(raw["no_search"] is None)
    else:
        check(raw["trajectory"] is None)
        if payload["direct"]:
            skip = 100 * mark(raw["no_search"])
        else:
            check(raw["no_search"] is None)
    return {"raw": raw, "request_scores": scores, "trajectory": tr, "no_search": skip}


def audit_score(raw, payload):
    check(set(raw["texts"]) == set(payload["texts"]))
    if payload["has_picture"]:
        mark(raw["picture"])
    else:
        check(raw["picture"] is None)
    evidence = payload["evidence"]
    for phase, statements in raw["texts"].items():
        check(isinstance(statements, list))
        for j, (s, t) in enumerate(
            zip(statements, payload["texts"][phase], strict=True), 1
        ):
            check(
                s["index"] == j
                and type(s["waste"]) == bool
                and type(s["claims"]) == list
            )
            nonempty(s["why"])
            for c in s["claims"]:
                nonempty(c["claim"])
                nonempty(c["why"])
                check(c["status"] in ("correct", "incorrect", "unknown"))
                if c["status"] != "unknown":
                    quote = c.get("quote") or ""
                    ref = evidence.get(c.get("source", ""))
                    if (
                        not ref
                        or len(quote.strip()) < 2
                        or quote.casefold() not in ref["text"].casefold()
                    ):
                        c["status"] = "unknown"
                        c["unmatched"] = True
    return raw

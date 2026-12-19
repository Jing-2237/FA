import argparse
import csv
import math
import random
from collections import Counter

from common import CFG, read, rows, runroot, seal
from judge import rate, targets
from metrics import DIMS, check
from prepare import CATS, MODES, save
from rubric import frozen


def div(a, b):
    return round(a / b, 6) if b else None


def avg(values):
    v = [n for n in values if n is not None]
    return div(sum(v), len(v))


def stats(coll):
    c = Counter()
    logic = []
    trajectory = []
    multi = []
    skip = []
    for tr, img, proc in coll:
        c["n"] += 1
        c["error"] += bool(tr["errors"])
        c["events"] += len(tr["errors"])
        c["fallback"] += tr["fallback"]
        c["compacted"] += tr["context_compacted"]
        c["refs"] += sum(bool(e["picture"]) for e in tr["observations"])
        c["images"] += bool(tr["image"])
        c["searched"] += bool(tr["observations"])
        c["seconds"] += tr["seconds"]
        turns = len({e["round"] for e in tr["observations"]})
        c["rounds"] += turns
        c["queries"] += len(tr["observations"])
        c["requested"] += any(d.get("queries") for d in tr["decisions"])
        if not tr["image"] or img:
            c["scored"] += 1
            if img:
                c["score"] += img["score"]
                for k in DIMS:
                    c[k] += img[k]
        if proc:
            c["audited"] += 1
            logic.extend(proc["request_scores"])
            if proc["no_search"] is not None:
                skip.append(proc["no_search"])
            if proc["trajectory"] is not None:
                trajectory.append(proc["trajectory"])
                if turns >= 2:
                    multi.append(proc["trajectory"])
    agent = bool(coll and coll[0][0]["job"]["mode"] in ("A1", "A2"))
    return dict(
        completed=c["n"],
        scored=c["scored"],
        images=c["images"],
        **{k: div(c[k], c["scored"]) for k in DIMS},
        score=div(c["score"], c["scored"]),
        format_error_rate=div(c["error"], c["n"]),
        error_jobs=c["error"],
        error_count=c["events"],
        valid_image_rate=div(c["images"], c["n"]),
        fallback_rate=div(c["fallback"], c["n"]),
        context_compacted_jobs=c["compacted"],
        reference_images=c["refs"],
        mean_seconds=div(c["seconds"], c["n"]),
        query_count=c["queries"],
        mean_rounds=div(c["rounds"], c["n"]),
        active_search=div(c["requested"], c["n"]) if agent else None,
        searched_jobs=c["searched"],
        audited=c["audited"],
        request_logic=avg(logic),
        trajectory_logic=avg(trajectory),
        multi_jobs=len(multi),
        multi_round_logic=avg(multi),
        no_search_logic=avg(skip),
        no_search_n=len(skip),
    )


def tool_stats(audits, phase):
    c = Counter()
    refs = []
    for a in audits:
        if a["picture"] is not None:
            refs.append(a["picture"]["score"])
        for s in a["texts"][phase]:
            c["sentences"] += 1
            c["waste"] += s["waste"]
            for claim in s["claims"]:
                c[claim["status"]] += 1
    n = c["correct"] + c["incorrect"]
    return {
        "evaluated_returns": len(audits),
        "knowledge_accuracy": div(c["correct"], n),
        "coverage": div(n, n + c["unknown"]),
        "verified_claims": n,
        "incorrect_claims": c["incorrect"],
        "unknown_claims": c["unknown"],
        "pictures": len(refs),
        "fully_relevant": div(refs.count(1), len(refs)),
        "weighted_relevance": avg(refs),
        "waste_rate": div(c["waste"], c["sentences"]),
        "sentences": c["sentences"],
    }


def costs(folder):
    c = Counter()
    rates = CFG["rates"]
    incomplete = False
    bill = 0.0
    for p in (folder / "usage").glob("*.json"):
        rec = read(p)
        role = rec["role"].lower()
        u = rec["usage"]
        c[role] += 1
        if role in ("judge", "reader"):
            for k, label in (("prompt_tokens", "in"), ("completion_tokens", "out")):
                v = u.get(k)
                price = rates[f"{role}_per_million_{label}"]
                c[label] += v or 0
                if v is None or price is None:
                    incomplete = True
                else:
                    bill += v * price / 1e6
        else:
            v = u.get("credits")
            c["credits"] += v or 0
            if v is None or rates["serper_per_credit"] is None:
                incomplete = True
            else:
                bill += v * rates["serper_per_credit"]
    return {
        "judge_calls": c["judge"],
        "reader_calls": c["reader"],
        "search_calls": c["search"],
        "verify_calls": c["verify"],
        "input_tokens": c["in"],
        "output_tokens": c["out"],
        "reported_credits": c["credits"],
        "estimated_cost": None if incomplete else round(bill, 8),
        "currency": rates["currency"],
    }


def csvout(root, name, arr):
    with (root / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
        if arr:
            w = csv.DictWriter(f, fieldnames=list(arr[0]))
            w.writeheader()
            w.writerows(arr)


def export(root, bank=None):
    seal(root)
    bank = bank or frozen()
    table = []
    detail = []
    errors = []
    review = []
    agents = []
    tools = []
    flags = []
    bills = []
    answers = {r["prompt_id"]: r for r in rows("judge_only.jsonl")}
    for mode in MODES:
        subset = {c: [] for c in CATS}
        audits = []
        returns = 0
        valid = []
        for j in rows("jobs.jsonl"):
            if j["mode"] != mode:
                continue
            i = j["id"]
            folder = root / str(i) / mode
            bills.append(dict(id=i, mode=mode, **costs(folder)))
            if not (folder / "result.json").exists():
                errors.append(
                    {
                        "id": i,
                        "mode": mode,
                        "stage": "infrastructure"
                        if (folder / "infra.json").exists()
                        else "generation",
                    }
                )
                continue
            tr = read(folder / "result.json")
            check(tr["job"] == j)
            img = proc = None
            returns += len(tr["observations"])
            for k in targets(tr):
                if not (folder / (k + ".json")).exists():
                    errors.append({"id": i, "mode": mode, "stage": k})
                    continue
                v = rate(folder, j, answers[i], bank[i], k)
                if k == "image":
                    img = v
                    valid.append(i)
                    if (
                        tr["errors"]
                        or max(img[d] for d in DIMS) - min(img[d] for d in DIMS) >= 3
                    ):
                        flags.append(
                            {"id": i, "mode": mode, "reason": "format_or_dimension_gap"}
                        )
                elif k == "agent":
                    proc = v
                else:
                    audits.append(v)
                    for phase, statements in v["texts"].items():
                        for s in statements:
                            for claim in s["claims"]:
                                if claim["status"] == "unknown":
                                    review.append(
                                        dict(
                                            id=i,
                                            mode=mode,
                                            query=k,
                                            phase=phase,
                                            sentence=s["index"],
                                            **claim,
                                        )
                                    )
            cat = answers[i]["Category"]
            record = (tr, img, proc)
            subset[cat].append(record)
            detail.append(
                dict(
                    id=i,
                    mode=mode,
                    category=cat,
                    status=tr["status"],
                    errors=",".join(tr["errors"]),
                    **stats([record]),
                )
            )
        if mode in ("A1", "A2", "P"):
            for phase in ["before", "after"] if mode == "A1" else ["after"]:
                tools.append(
                    dict(
                        run=root.name,
                        mode=mode,
                        phase=phase,
                        expected_returns=returns,
                        **tool_stats(audits, phase),
                    )
                )
        for i in random.Random(42).sample(
            valid, math.ceil(CFG["review_fraction"] * len(valid))
        ):
            flags.append({"id": i, "mode": mode, "reason": "blind_random"})
        overall = stats([item for group in subset.values() for item in group])
        groups = {c: stats(coll) for c, coll in subset.items()}
        weights = [0.4, 0.167, 0.133, 0.1, 0.1, 0.1]
        total = (
            round(sum(groups[c]["score"] * w for c, w in zip(CATS, weights)), 6)
            if overall["scored"] == 100
            else None
        )
        for c, st in [("overall", overall), *groups.items()]:
            table.append(
                dict(
                    run=root.name,
                    mode=mode,
                    category=c,
                    weighted_overall=total if c == "overall" else None,
                    **st,
                )
            )
        if mode in ("A1", "A2"):
            agents.append(dict(run=root.name, mode=mode, **overall))
        print(
            mode,
            overall["scored"],
            "/100",
            "weighted",
            total,
            "errors",
            overall["error_jobs"],
        )
    for name, arr in (
        ("summary", table),
        ("per_question", detail),
        ("agents", agents),
        ("returns", tools),
        ("costs", bills),
        ("review", flags),
    ):
        csvout(root, name, arr)
    save(root / "pending.json", errors)
    save(root / "unknown_facts.json", review)
    return table, errors


def compare(roots):
    groups = {}
    results = []
    for root in roots:
        with (root / "per_question.csv").open(encoding="utf-8-sig") as f:
            groups[root.name] = {
                (int(x["id"]), x["mode"]): float(x["score"])
                for x in csv.DictReader(f)
                if x["score"]
            }

    def diff(label, terms):
        ids = sorted(x["id"] for x in rows("questions.jsonl"))
        if any((i, m) not in groups[n] for n, m, w in terms for i in ids):
            return
        d = [sum(w * groups[n][i, m] for n, m, w in terms) for i in ids]
        rng = random.Random(42)
        n = CFG["bootstrap"]
        vals = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(n))
        results.append(
            {
                "contrast": label,
                "n": len(d),
                "mean_delta": avg(d),
                "low95": round(vals[int(0.025 * n)], 6),
                "high95": round(vals[int(0.975 * n) - 1], 6),
            }
        )

    for n in groups:
        for a, b in [("F", "S"), ("A1", "P"), ("A1", "A2"), ("A1", "F"), ("P", "F")]:
            diff(n + " " + a + " - " + b, [(n, a, 1), (n, b, -1)])
    if len(roots) == 2:
        a, b = [p.name for p in roots]
        for m in MODES:
            diff(f"{b} - {a} {m}", [(b, m, 1), (a, m, -1)])
        diff(
            "rewrite gain change",
            [(b, "F", 1), (b, "S", -1), (a, "F", -1), (a, "S", 1)],
        )
    csvout(roots[-1], "paired", results)
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--compare")
    a = ap.parse_args()
    roots = [runroot(a.run)] + ([runroot(a.compare)] if a.compare else [])
    for root in roots:
        if not (root / "protocol.json").exists():
            raise SystemExit("No such run")
        export(root)
    compare(roots)

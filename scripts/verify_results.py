"""Recompute the published aggregates from saved per-query parent IDs and timings."""

import json
import math
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "docs" / "results"


def read(key):
    return json.loads((root / (key + ".json")).read_text())


def p95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


def verify_lexical():
    data = read("lexical")
    assert len(data["rows"]) == 25
    for split, group in data["summary"].items():
        rows = [r for r in data["rows"] if r["split"] == split]
        assert len(rows) == group["questions"]
        assert sum(len(r["target"]) for r in rows) == group["targets"]
        for mode in ("literal", "expanded"):
            observed = []
            for k in range(1, 6):
                selected = matched = complete = 0
                for r in rows:
                    parents = r[mode]["parents"]
                    assert len(set(parents)) == len(parents) <= 5
                    top = parents[:k]
                    selected += len(top)
                    matched += sum(i in top for i in r["target"])
                    complete += all(i in top for i in r["target"])
                observed.append(
                    dict(k=k, selected=selected, matched=matched, complete=complete)
                )
            assert observed == group[mode]["budgets"]
            assert observed[-1]["complete"] == group[mode]["complete"]
            assert observed[-1]["matched"] == group[mode]["found"]


def verify_lifecycle():
    data = read("policy-lifecycle")
    rows = data["rows"]
    assert len(rows) == data["total"] == data["passed"] == 20
    assert [row["phase"] for row in rows] == (
        ["原版生效"] * 5 + ["审核未发布"] * 2 + ["换版后"] * 7 + ["撤回后"] * 6
    )
    for row in rows:
        assert row["passed"] is True and row["expected"] == row["observed"]
    assert [r["observed"]["status"] for r in rows if "status" in r["observed"]] == [
        404,
        200,
        200,
        409,
        200,
        200,
        409,
        409,
        200,
    ]
    assert rows[-1]["observed"]["route"] == "人工"


def check():
    verify_lifecycle()
    verify_lexical()
    ret = read("retrieval")
    assert ret["config"]["indexed"] == ret["config"]["children"]
    for split in ("dev", "test", "challenge"):
        baseline = None
        for run in ret[split]:
            rows = run["rows"]
            keys = [
                (r["question"], r["order"], r["filter_expr"], r["target"]) for r in rows
            ]
            if baseline is None:
                baseline = keys
            assert keys == baseline and len(rows) == run["n"]
            assert run["p95_ms"] == p95([r["ms"]["检索"] for r in rows])
            sums = dict(hit=0, rr=0, recall=0)
            for r in rows:
                assert len(r["rerank"]) <= ret["config"]["budget"]
                ids = list(dict.fromkeys(k.split("#")[0] for k, v in r["rerank"]))
                assert ids == r["parents"]
                target = set(r["target"])
                matched = target.intersection(ids[:5])
                sums["hit"] += bool(matched)
                sums["recall"] += len(matched) / len(target)
                sums["rr"] += max(
                    [1 / (1 + ids.index(i)) for i in target if i in ids] or [0]
                )
            for k, total in sums.items():
                assert round(total / len(rows), 5) == run[k]
            print(
                split,
                run["mode"],
                len(rows),
                run["recall"],
                run["hit"],
                run["rr"],
                run["p95_ms"],
            )
    routing = read("routing")
    faq = [x for x in routing["rows"] if x["answer"]["route"] == "FAQ"]
    summary = routing["summary"]
    assert len(faq) == summary["direct"] and summary["n"] == len(routing["rows"])
    assert not any(sum(x["answer"]["trace"]["calls"].values()) for x in faq)
    assert (
        sum(
            [v["id"] for v in r["answer"]["refs"]] != r["target"]
            or r["answer"]["refs"][0]["body"] != r["answer"]["text"]
            for r in faq
        )
        == summary["wrong"]
    )
    assert p95([x["answer"]["trace"]["ms"]["总计"] for x in faq]) == summary["p95"]
    assert p95([x["ms"] for x in routing["asgi"]]) == summary["asgi_p95"]
    assert all(x in (403, 404) for x in read("access")["checks"].values())
    wd = read("withdraw")
    assert wd["before"] == wd["during"] > 0 and wd["after"] == 0
    assert all(x[1] == "人工" and not x[2] for x in wd["checks"][-2:])
    request = read("request")
    assert all(x["response"]["trace"] == x["audit"]["trace"] for x in request["turns"])
    assert request["turns"][-1]["response"]["trace"]["verified"] == [
        request["policy"]["id"]
    ]
    print("OK", summary)


if __name__ == "__main__":
    check()

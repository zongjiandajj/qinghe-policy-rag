"""Paired BM25 retrieval on a disposable dataset, independent of the final answer."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def budgets(rows, mode):
    result = []
    for k in range(1, 6):
        choices = [row[mode]["parents"][:k] for row in rows]
        covered = [
            len(set(ids) & set(r["target"]))
            for ids, r in zip(choices, rows, strict=True)
        ]
        result.append(
            dict(
                k=k,
                selected=sum(map(len, choices)),
                matched=sum(covered),
                complete=sum(
                    count == len(row["target"])
                    for count, row in zip(covered, rows, strict=True)
                ),
            )
        )
    return result


def run(client):
    from app.eval import CASES, gold

    rows = []
    for split, family, q, oid, codes in CASES:
        pair = (
            client.post("/api/compare", json={"q": q, "order": oid})
            .raise_for_status()
            .json()
        )
        assert pair[0]["snapshot"] == pair[1]["snapshot"]
        target = sorted(gold(oid, codes))
        assert all(t["benchmark"] == {"split": split, "target": target} for t in pair)
        row = {
            "split": split,
            "family": family,
            "order": oid,
            "question": q,
            "target": target,
            "terms": pair[1].get("lexical_terms", []),
        }
        for trace in pair:
            hits = trace["candidates"]
            ids = [p["id"] for p in hits]
            assert len(ids) == len(set(ids)) <= 5
            assert all(p["score"] > 0 for p in hits)
            row[trace["mode"]] = {
                "parents": ids,
                "found": len(set(target) & set(ids)),
                "complete": set(target) <= set(ids),
            }
        rows.append(row)
    summary = {}
    for split in sorted({r["split"] for r in rows}):
        group = [r for r in rows if r["split"] == split]
        summary[split] = {
            "questions": len(group),
            "targets": sum(len(r["target"]) for r in group),
        }
        for mode in ("literal", "expanded"):
            summary[split][mode] = {
                k: sum(r[mode][k] for r in group) for k in ("found", "complete")
            }
            summary[split][mode]["budgets"] = budgets(group, mode)
    return {"summary": summary, "rows": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        for k in ("QH_MODE", "QH_ENDPOINT", "QH_API_KEY", "QH_REDIS"):
            os.environ.pop(k, None)
        os.environ.update(QH_DB=f"sqlite:///{tmp}/compare.db", QH_WORKER="0")
        from fastapi.testclient import TestClient

        from app.main import app

        with TestClient(app) as client:
            client.headers["authorization"] = client.post("/api/login/ops").json()[
                "token"
            ]
            report = run(client)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(report["summary"])


if __name__ == "__main__":
    main()

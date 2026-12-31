"""Exercise the full offline API on the retrieval set, without production state."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory


def run(client):
    from app.data import ORDERS
    from app.eval import CASES, gold

    rows = []
    for split, family, q, oid, codes in CASES:
        sample = ORDERS[oid]
        response = client.post(
            "/api/ask",
            json=dict(
                q=q,
                order=oid,
                shop=sample["shop"],
                cat=sample["cat"],
                fresh=True,
                session="replay-" + str(len(rows)),
            ),
        )
        response.raise_for_status()
        answer = response.json()
        target = sorted(gold(oid, codes))
        actual = sorted(ref["id"] for ref in answer["refs"])
        matched = answer["route"] in ("FAQ", "RAG") and target == actual
        rows.append(
            dict(
                split=split,
                family=family,
                order=oid,
                question=q,
                route=answer["route"],
                reason=answer["reason"],
                topics=answer["trace"]["topics"],
                target=target,
                actual=actual,
                text=answer["text"],
                matched=matched,
            )
        )
    summary = {}
    for group in sorted({r["split"] for r in rows}):
        subset = [r for r in rows if r["split"] == group]
        summary[group] = {
            "matched": sum(r["matched"] for r in subset),
            "n": len(subset),
            "routes": dict(Counter(r["route"] for r in subset)),
        }
    return dict(
        scope="已知合成回归集 · FastAPI / SQLite / 内存缓存 / BM25 / 离线提取",
        summary=summary,
        rows=rows,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--progress", action="store_true", help="区分本单实际进度与政策时效"
    )
    mode.add_argument(
        "--dialogues", action="store_true", help="逐轮核对订单、追问和政策证据"
    )
    mode.add_argument(
        "--paired-progress", action="store_true", help="两项进度和一项政策的连续追问"
    )
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        # Configure storage *before* importing the application.
        for name in ("QH_MODE", "QH_REDIS", "QH_API_KEY", "QH_ENDPOINT"):
            os.environ.pop(name, None)
        os.environ.update(QH_DB=f"sqlite:///{tmp}/qa.db", QH_WORKER="0")
        from fastapi.testclient import TestClient

        from app.main import app

        with TestClient(app) as client:
            client.headers["authorization"] = client.post("/api/login/ops").json()[
                "token"
            ]
            if args.progress:
                from scripts import progress_cases

                report = progress_cases.run(client)
            elif args.paired_progress:
                from scripts import paired_progress

                report = paired_progress.run(client)
            elif args.dialogues:
                from scripts import dialogues

                report = dialogues.run(client)
            else:
                report = run(client)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(report["summary"])
    if (args.dialogues or args.progress or args.paired_progress) and report["summary"][
        "errors"
    ]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

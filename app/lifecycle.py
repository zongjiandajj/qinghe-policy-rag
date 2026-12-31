"""Read a fixed, synthetic trace. Never run the mutating fixture from the web app."""

import json
from collections import Counter
from pathlib import Path

from fastapi import HTTPException

ARCHIVE = Path(__file__).resolve().parents[1] / "docs/results/policy-lifecycle.json"
PHASES = {"原版生效": 5, "审核未发布": 2, "换版后": 7, "撤回后": 6}


def example():
    try:
        data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        rows = data["rows"]
        if (
            data["question"] != "优惠券可以叠加吗"
            or data["total"] != len(rows)
            or data["passed"] != len(rows)
            or [r["phase"] for r in rows] != list(Counter(PHASES).elements())
        ):
            raise ValueError
        for row in rows:
            result = row["observed"]
            if (
                row["passed"] is not True
                or not row["step"]
                or not isinstance(result, dict)
                or not ("route" in result or "status" in result)
                or result != row["expected"]
            ):
                raise ValueError
        return data
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "换版示例缺失或不完整，仍可回放自己的记录") from exc

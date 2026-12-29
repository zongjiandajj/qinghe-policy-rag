"""Check or refresh GitHub source links in the three code walkthroughs."""

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\[([^\]\n]+)\]\(\.\./app/(\w+)\.py#L(\d+)\)")
# Use an exact line prefix for steps inside a function. Refuse ambiguous matches.
STEPS = {
    "会话键": 'sess = "session:"',
    "保存会话": "context_q = shared",
    "追问订单号": 'return done("追问", "请提供订单号',
    "恢复上下文": "if follow:",
    "适用政策快照": "docs = db.snapshot(u, o)",
    "父条款去重": 't["parents"] = list(',
    "权威复查": "latest = db.snapshot(current, o)",
    "记录审计": "db.put(c, db.audit,",
    "读取缓存": "hit = None if (replaying",
}


def refresh(text, root=ROOT):
    def replace(match):
        label, module, _ = match.groups()
        prefix = STEPS.get(label)
        if not prefix:
            name = label.removeprefix(module + ".")
            if not name.isidentifier() or name == label:
                raise ValueError(f"未识别源码位置 {label}")
            prefix = (f"def {name}(", f"class {name}:")
        source = (root / "app" / f"{module}.py").read_text().splitlines()
        hits = [
            i for i, line in enumerate(source, 1) if line.lstrip().startswith(prefix)
        ]
        if len(hits) != 1:
            raise ValueError(f"{module}.py 中 {label} 定位到 {len(hits)} 行")
        return f"[{label}](../app/{module}.py#L{hits[0]})"

    return LINK.sub(replace, text)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    changes = {}
    for page in ("learn", "run", "demo"):
        path = ROOT / "docs" / f"{page}.md"
        text = path.read_text()
        updated = refresh(text)
        if text != updated:
            changes[path] = updated
    if changes and not args.write:
        cli.error("源码行号已变化，请运行 python scripts/doc_links.py --write")
    for path, updated in changes.items():
        path.write_text(updated)


if __name__ == "__main__":
    main()

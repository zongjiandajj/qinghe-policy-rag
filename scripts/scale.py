"""Generate an independent *synthetic* fixture. Never update the serving corpus."""

import argparse
import json
import random
from pathlib import Path

from app.data import seed
from app.search import chunks

cli = argparse.ArgumentParser()
cli.add_argument("--n", type=int, default=120)
cli.add_argument("--seed", type=int, default=17)
args = cli.parse_args()
out = Path(".local") / f"synthetic-{args.n}-{args.seed}.jsonl"
out.parent.mkdir(exist_ok=True)
rng = random.Random(args.seed)
docs = list(seed())
total = 0
with out.open("x") as f:
    for i in range(args.n):
        p = dict(rng.choice(docs))
        p.update(
            id=f"SIM-{i}", source="合成负载样本", body=f"模拟系列 {i}。" + p["body"]
        )
        children = chunks(p)
        total += len(children)
        f.write(
            json.dumps(dict(policy=p, children=children), ensure_ascii=False) + "\n"
        )
print(out, args.n, total)

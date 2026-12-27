import logging
import os
import re

import jieba
from rank_bm25 import BM25Okapi

jieba.setLogLevel(logging.ERROR)


def norm(s):
    return re.sub(r"[\s?？。！!，,]", "", s.lower())


def tokens(s):
    return list(jieba.cut_for_search(norm(s)))


def bm25(q, pairs):
    if not pairs:
        return []
    scores = BM25Okapi([tokens(x) for _, x in pairs]).get_scores(tokens(q))
    return sorted(
        [[k, round(float(s), 5)] for (k, _), s in zip(pairs, scores)],
        key=lambda x: -x[1],
    )


def faq(q, docs, t):
    from .store import cache

    pairs = []
    for p in docs:
        if not p["faq"]:
            continue
        candidate = cache.read("faq:" + p["id"])
        pairs.append((p["id"], candidate if candidate == p["faq"] else p["faq"]))
    t["faq"] = bm25(q, pairs)
    # Conservative equality check retains numerals, entities, size and negation.
    return [k for k, _ in t["faq"][:5] if norm(q) == norm(dict(pairs)[k])]


def chunks(p):
    lines = re.findall(r"[^。！？\n]+[。！？]?[^\S\n]*", p["body"])
    return {
        p["id"] + "#" + str(i + 1): p["title"] + " " + line[j : j + 180]
        for i, (line, j) in enumerate(
            (s, j) for s in lines for j in range(0, len(s), 180)
        )
    }


# Expand only lexical rankings. Exact FAQ and vector scoring keep the original query.
LEXICAL_TERMS = {
    "freight": "运费",
    "promo": "优惠券",
    "replace": "换货",
    "dispatch": "发货",
    "address": "地址",
    "refund": "退款",
    "return": "退货",
    "product": "规格",
    "invoice": "发票",
}


def retrieve(q, docs, t, mode="hybrid", weight=0.6):
    if os.getenv("QH_MODE") == "BGE-M3":
        from .vector import rank

        return rank(q, docs, t, mode, weight)
    pairs = [(k, v) for p in docs for k, v in chunks(p).items()]
    extra = [
        LEXICAL_TERMS[k]
        for k in t.get("topics", [])
        if k in LEXICAL_TERMS and LEXICAL_TERMS[k] not in q
    ]
    if extra:
        t["lexical_terms"] = extra
    ranking = bm25("。".join([q, *extra]), pairs)
    # Stable input order is not evidence. Do not pad a short result with zero scores.
    t["lexical"] = [row for row in ranking if row[1] > 0]
    t["excluded_chunks"] = len(ranking) - len(t["lexical"])
    return t["lexical"]

"""Local INT8 inference. Only opaque authorized chunk IDs leave the SQL snapshot."""

import json
import os
import threading
import time
from functools import lru_cache

import numpy as np
from pymilvus import AnnSearchRequest, DataType, MilvusClient, WeightedRanker

from .search import chunks

COL = os.getenv("QH_COLLECTION", "qinghe_bgem3_v1")
BUDGET = int(os.getenv("QH_K", "10"))
LOCK = threading.RLock()


@lru_cache
def client():
    c = MilvusClient(uri=os.environ["QH_MILVUS"], timeout=12)
    if not c.has_collection(COL):
        schema = c.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field("id", DataType.VARCHAR, max_length=160, is_primary=True)
        schema.add_field("parent", DataType.VARCHAR, max_length=120)
        schema.add_field("dense", DataType.FLOAT_VECTOR, dim=1024)
        schema.add_field("sparse", DataType.SPARSE_FLOAT_VECTOR)
        params = c.prepare_index_params()
        params.add_index("dense", index_type="FLAT", metric_type="IP")
        params.add_index("sparse", index_type="SPARSE_INVERTED_INDEX", metric_type="IP")
        c.create_collection(
            COL, schema=schema, index_params=params, consistency_level="Strong"
        )
    c.load_collection(COL, timeout=45)
    return c


@lru_cache
def model(kind):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file("models/" + kind + ".json")
    tok.enable_truncation(max_length=512)
    tok.enable_padding(pad_id=1, pad_token="<pad>")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = int(os.getenv("QH_THREADS", "4"))
    opts.inter_op_num_threads = 1
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return tok, ort.InferenceSession(
        "models/" + kind + ".onnx", opts, providers=["CPUExecutionProvider"]
    )


def infer(kind, texts):
    tok, net = model(kind)
    batch = tok.encode_batch(texts)
    inputs = {
        "input_ids": np.array([s.ids for s in batch], dtype=np.int64),
        "attention_mask": np.array([s.attention_mask for s in batch], dtype=np.int64),
        "token_type_ids": np.array([s.type_ids for s in batch], dtype=np.int64),
    }
    out = net.run(None, {k.name: inputs[k.name] for k in net.get_inputs()})
    return inputs["input_ids"], out


def encode(texts):
    ids, (dense, sparse, *_) = infer("enc", texts)
    for toks, d, weights in zip(ids, dense, sparse):
        terms = {}
        for i, v in zip(toks, weights.flatten()):
            if int(i) > 3 and v > 0:
                terms[int(i)] = max(terms.get(int(i), 0.0), float(v))
        if not terms:
            raise ValueError("无可用稀疏词项")
        yield d.tolist(), terms


def sync(p):
    with LOCK:
        c = client()
        if p["status"] != "live":
            c.delete(COL, filter="parent == " + json.dumps(p["id"]))
            return
        pairs = list(chunks(p).items())
        for i in range(0, len(pairs), 12):
            batch = pairs[i : i + 12]
            vectors = encode([v for k, v in batch])
            c.upsert(
                COL,
                [
                    dict(id=k, parent=p["id"], dense=d, sparse=s)
                    for (k, _), (d, s) in zip(batch, vectors)
                ],
            )


def rank(q, docs, t, mode, weight):
    pairs = {k: v for p in docs for k, v in chunks(p).items()}
    if not pairs:
        return []
    with LOCK:
        c = client()

        def measured(label, f):
            start = time.perf_counter()
            try:
                return f()
            finally:
                t["ms"][label] = round(1000 * (time.perf_counter() - start), 2)

        d, s = measured("编码", lambda: next(encode([q])))
        # SQL has already applied ACL, scope, specification and event-time windows.
        expr = "parent in " + json.dumps([p["id"] for p in docs])
        t["filter_expr"] = expr

        def unpack(res):
            return [
                [h["id"], round(float(h["distance"]), 6)]
                for h in res[0]
                if h["id"] in pairs
            ]

        req = []
        for field, vec in [("dense", d), ("sparse", s)]:
            if field == "sparse" and mode == "dense":
                break
            param = {"metric_type": "IP", "params": {}}
            t["calls"]["vector"] += 1
            t[field] = measured(
                field,
                lambda: unpack(
                    c.search(
                        COL,
                        data=[vec],
                        anns_field=field,
                        filter=expr,
                        limit=BUDGET,
                        search_params=param,
                        timeout=10,
                    )
                ),
            )
            req.append(AnnSearchRequest([vec], field, param, BUDGET, expr=expr))
        if mode == "dense":
            pool = t["dense"]
        else:
            t["calls"]["vector"] += 1
            t["weight"] = weight
            pool = t["fusion"] = measured(
                "融合含双路",
                lambda: unpack(
                    c.hybrid_search(
                        COL,
                        req,
                        WeightedRanker(weight, 1 - weight),
                        limit=BUDGET,
                        timeout=12,
                    )
                ),
            )
        if not pool:
            return []
        t["calls"]["cross"] += 1
        scores = measured(
            "重排",
            lambda: infer("rank", [(q, pairs[k]) for k, _ in pool])[1][0].flatten(),
        )
        t["rerank"] = sorted(
            [[k, round(float(v), 6)] for (k, _), v in zip(pool, scores)],
            key=lambda a: -a[1],
        )
        return t["rerank"]

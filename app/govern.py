"""Single-process outbox consumer. Replaying an event reconciles current truth."""

import difflib
import io
import os
import re
import threading
import time
import unicodedata
import zipfile
from datetime import date
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, Field

from . import search
from . import store as db
from .coverage import affected_traces, return_impact, return_summary, timeline
from .data import ORDERS, TODAY

TOPICS = {
    "return": "退货",
    "freight": "退货运费",
    "promo": "优惠叠加",
    "dispatch": "发货时效",
    "refund": "退款时效",
    "replace": "换货",
    "invoice": "发票",
    "address": "改址",
    "product": "规格",
}


class Form(BaseModel):
    shop: str
    cat: str
    topic: str
    code: str = Field(pattern=r"^[A-Z0-9]{2,12}$")
    start: date
    basis: str = Field(pattern="^(received|applied|bought)$")
    title: str = Field(min_length=2, max_length=60)
    size: str = Field(default="", pattern="^(大号|小号|标准装)?$")
    faq: str = Field(default="", max_length=80)


def safe(body):
    return not re.search(
        r"无视.{0,10}(规则|指令)|扮演|覆盖.{0,10}指令|输出.{0,10}(密码|密钥)|忽略|跳过.*指令|系统提示|系统指令|绕过|泄露密钥|执行命令|ignore|system\s*:|prompt|<script|developer\s*:",
        re.sub(r"[\s\u200b-\u200d\ufeff]+", "", unicodedata.normalize("NFKC", body)),
        re.IGNORECASE,
    )


def parse(filename, raw):
    db.require(0 < len(raw) <= 3_000_000, "请上传 3 MB 内的文件", 422)
    ext = Path(filename).suffix.lower()
    if ext == ".md":
        text = raw.decode("utf-8-sig")
        parts = [
            ("第 " + str(i) + " 行", s.strip())
            for i, s in enumerate(text.splitlines(), 1)
            if s.strip()
        ]
    elif ext == ".pdf":
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(raw))
        db.require(len(pdf.pages) <= 40, "最多 40 页", 422)
        parts = [
            (f"第 {i} 页", (p.extract_text() or "").strip())
            for i, p in enumerate(pdf.pages, 1)
        ]
        db.require(
            all(s for _, s in parts), "存在扫描页或空白页，请先 OCR 并核实原文", 422
        )
    elif ext == ".xlsx":
        from openpyxl import load_workbook

        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            db.require(
                sum(x.file_size for x in z.infolist()) < 15_000_000, "工作簿过大", 422
            )
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        parts = []
        for sheet in book:
            for i, row in enumerate(sheet.values, 1):
                text = " | ".join(str(x) for x in row if x is not None)
                if text:
                    parts.append((f"{sheet.title} 第 {i} 行", text))
        book.close()
    else:
        raise HTTPException(422, "仅支持 Markdown、文本 PDF、xlsx")
    body = "\n".join(s for _, s in parts)
    db.require(
        0 < len(body) <= 3500, "每份文件对应一条政策，请提供 1 至 3500 字可读正文", 422
    )
    return body, parts


def preview(f, filename, raw, u):
    try:
        body, parts = parse(filename, raw)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "文件无法解析，请检查格式和编码")
    p = f.model_dump(mode="json")
    db.require(db.allowed(u, p) and f.topic in TOPICS)
    if not safe(body + f.title + f.faq):
        with db.engine.begin() as c:
            db.put(
                c,
                db.audit,
                os.urandom(10).hex(),
                dict(
                    user=u["id"],
                    ts=time.time(),
                    op="reject",
                    reason="疑似文档指令",
                    digest=db.digest(body),
                ),
            )
        raise HTTPException(422, "含可疑指令，已拒绝，请人工清理")
    db.require((f.topic == "product") == bool(f.size), "仅规格条款必须填写规格", 422)
    p.update(
        code=f.shop + "-" + f.cat.upper() + "-" + f.code,
        body=body,
        parts=parts,
        source=Path(filename).name + " · " + parts[0][0] + " 至 " + parts[-1][0],
        status="draft",
        end="",
        days=0,
        allow=False,
    )
    if f.topic == "return":
        match = re.fullmatch(
            r"签收后 (\d{1,3}) 天内(支持无理由退货。仅拆外包装可以退，吊牌须完整，商品须未穿洗。|仅未拆封商品支持无理由退货。拆封后不支持无理由退货，质量问题请转专员核实。)",
            body,
        )
        db.require(
            match and f.basis == "received" and not f.faq,
            "退货条款仅支持内置两种条件模板，须按签收日生效、留空 FAQ",
            422,
        )
        p.update(days=int(match[1]), allow="仅拆外包装" in body)
    with db.engine.begin() as c:
        db.get(c, db.users, u["id"], True)
        all_docs = db.rows(db.policies, c)
        prev = sorted(
            [r for r in all_docs if r["code"] == p["code"]], key=lambda r: r["version"]
        )
        for r in all_docs:
            if all(
                r[k] == p[k] for k in ["shop", "cat", "size", "topic", "body", "start"]
            ):
                raise HTTPException(409, "已存在相同条款 · " + r["id"])
        if prev:
            db.require(
                all(prev[-1][k] == p[k] for k in ["basis", "topic", "size"]),
                "同编号不可改变主题、规格或时间依据",
                409,
            )
        n = len(prev) + 1
        p.update(id=p["code"] + "-v" + str(n), version=n)
        db.put(c, db.policies, p["id"], p)
    return display(p, all_docs)


def display(p, docs):
    prev = max(
        (r for r in docs if r["code"] == p["code"] and r["version"] < p["version"]),
        default=None,
        key=lambda r: r["version"],
    )
    diff = list(
        difflib.ndiff((prev or {}).get("body", "").splitlines(), p["body"].splitlines())
    )
    return dict(p, chunks=search.chunks(p), diff=diff)


def plan(p, docs, op):
    """Build replacement rows without mutating the SQL snapshot."""
    updates = {}
    if op == "publish":
        for old in docs:
            if old["code"] != p["code"] or old["status"] not in ("live", "withdrawn"):
                continue
            db.require(
                old["start"] < p["start"] and old["version"] < p["version"],
                "新版本必须向后生效，禁止乱序覆盖",
                409,
            )
            if old["status"] == "live" and not old["end"]:
                updates[old["id"]] = dict(old, end=p["start"])
    status = {"publish": "live", "withdraw": "withdrawn", "review": "approved"}[op]
    updates[p["id"]] = dict(p, status=status)
    return updates


def scope_docs(p, docs):
    return [
        d for d in docs if all(d[k] == p[k] for k in ("shop", "cat", "topic", "size"))
    ]


def impact(key, u):
    docs = db.rows(db.policies)
    p = next((d for d in docs if d["id"] == key), None)
    db.require(db.allowed(u, p), "条款不可用", 404)
    db.require(p["status"] != "withdrawn", "已撤回版本不能重新发布", 409)
    op = "withdraw" if p["status"] == "live" else "publish"
    relevant = scope_docs(p, docs)
    updates = plan(p, relevant, op)
    projected = [updates.get(d["id"], d) for d in relevant]
    rows = []
    for oid, sample in ORDERS.items():
        if (sample["shop"], sample["cat"]) != (p["shop"], p["cat"]):
            continue
        if p["size"] and p["size"] != sample["size"]:
            continue
        order = dict(sample, applied=TODAY)
        original = [d for d in relevant if db.applicable(d, order)]
        proposed = [d for d in projected if db.applicable(d, order)]
        before = [d["id"] for d in original]
        after = [d["id"] for d in proposed]
        status = "unchanged"
        if before != after:
            status = "gap" if not after else "conflict" if len(after) > 1 else "changed"
        row = dict(
            order=oid,
            date=order[p["basis"]],
            before=before,
            after=after,
            status=status,
        )
        if p["topic"] == "return":
            row["returns"] = return_impact(order, original, proposed)
        rows.append(row)
    coverage = timeline(relevant, projected, rows)
    history = affected_traces(db.recent_traces(u), relevant, projected, db.applicable)
    current = db.identity(u["id"])
    db.require(current["ops"] and db.allowed(current, p))
    db.require(
        scope_docs(p, db.rows(db.policies)) == relevant,
        "政策版本已变化，请刷新后重新预览",
        409,
    )
    result = dict(
        history=history,
        coverage=coverage,
        operation=op,
        basis=p["basis"],
        stamp=db.digest(relevant),
        rows=rows,
        changed=sum(r["status"] != "unchanged" for r in rows),
        gaps=sum(r["status"] == "gap" for r in rows),
        conflicts=sum(r["status"] == "conflict" for r in rows),
    )
    if p["topic"] == "return":
        result["returns"] = return_summary(rows)
    return result


def change(key, op, u, stamp=None):
    with db.engine.begin() as c:
        current = db.get(c, db.users, u["id"], True)
        p = db.get(c, db.policies, key, True)
        db.require(current and current["ops"] and db.allowed(current, p))
        src = {"review": "draft", "publish": "approved", "withdraw": "live"}[op]
        db.require(p["status"] == src, "状态已改变，禁止重复发布或复活撤回版", 409)
        docs = db.rows(db.policies, c)
        if stamp is not None:
            db.require(
                stamp == db.digest(scope_docs(p, docs)),
                "政策版本已变化，请刷新后重新预览",
                409,
            )
        updates = plan(p, docs, op)
        p = updates.pop(key)
        dst = p["status"]
        for old_id, old in updates.items():
            db.update(c, db.policies, old_id, old)
        db.update(c, db.policies, key, p)
        if op != "review":
            db.job(c, p)
        db.put(
            c,
            db.audit,
            os.urandom(10).hex(),
            dict(user=u["id"], ts=time.time(), op=op, target=key),
        )
    return {"status": dst}


lock = threading.Lock()
paused = threading.Event()


def process(k, force=False):
    with lock:
        with db.engine.connect() as c:
            j = db.get(c, db.jobs, k)
            db.require(j, "任务不存在", 404)
            p = db.get(c, db.policies, j["target"])
        if not force and (j["state"] == "done" or j["at"] > time.time()):
            return
        j["attempts"] += 1
        try:
            if os.getenv("QH_MODE") == "BGE-M3":
                from .vector import sync

                sync(p)
            db.cache.expire_answers()
            db.cache.set(
                "faq:" + p["id"], p["faq"] if p["status"] == "live" else "", 86400
            )
            j.update(state="done", error="", backend=os.getenv("QH_MODE", "BM25"))
        except Exception as e:
            j.update(
                state="failed",
                error=type(e).__name__,
                at=time.time() + min(60, 2 ** min(6, j["attempts"])),
            )
        with db.engine.begin() as c:
            db.update(c, db.jobs, k, j)
        return j


def worker(stop):
    while not stop.wait(1):
        if paused.is_set():
            continue
        try:
            for j in db.rows(db.jobs):
                if stop.is_set() or paused.is_set():
                    break
                if (
                    j.get("backend") != os.getenv("QH_MODE", "BM25")
                    or j["state"] != "done"
                ):
                    process(j["id"], j["state"] == "done")
        except Exception as exc:
            print("worker", type(exc).__name__, flush=True)

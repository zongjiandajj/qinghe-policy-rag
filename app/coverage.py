"""Project policy availability between effective dates, independently of order samples."""

from collections import defaultdict
from datetime import date, timedelta


def timeline(before, after, orders):
    # A purchase date and a receipt date cannot be placed on a single axis.
    bases = {
        row["basis"]
        for rows in (before, after)
        for row in rows
        if row["status"] == "live"
    }
    if len(bases) != 1:
        return {"state": "mixed", "periods": []}

    # Process all changes on a boundary together. End dates are exclusive.
    events = defaultdict(list)
    for side, rows in enumerate((before, after)):
        for doc in rows:
            if doc["status"] != "live":
                continue
            events[doc["start"]].append((side, doc["id"], True))
            if doc["end"]:
                events[doc["end"]].append((side, doc["id"], False))

    dates = sorted(events)
    active = [set(), set()]
    periods = []
    for index, start in enumerate(dates):
        end = dates[index + 1] if index + 1 < len(dates) else ""
        for side, key, added in events[start]:
            if added:
                active[side].add(key)
            else:
                active[side].discard(key)
        old, new = active
        periods.append(
            {
                "start": start,
                "end": end,
                "before": sorted(old),
                "after": sorted(new),
                "changed": old != new,
                "state": "gap"
                if not new
                else "conflict"
                if len(new) > 1
                else "covered",
                "sample_count": sum(
                    start <= order["date"] and (not end or order["date"] < end)
                    for order in orders
                ),
            }
        )
    return {
        "state": "ok",
        "periods": periods,
        "gaps": sum(p["state"] == "gap" for p in periods),
        "conflicts": sum(p["state"] == "conflict" for p in periods),
        "unsampled_changes": sum(
            p["changed"] and not p["sample_count"] for p in periods
        ),
    }


def return_window(order, policy):
    """The demo counts calendar days from receipt, including the last day."""
    received = date.fromisoformat(order["received"])
    today = date.fromisoformat(order["applied"])
    deadline = received + timedelta(days=policy["days"])
    return dict(
        policy=policy["id"],
        received=received.isoformat(),
        as_of=today.isoformat(),
        deadline=deadline.isoformat(),
        days=policy["days"],
        elapsed=(today - received).days,
        remaining=(deadline - today).days,
    )


def return_impact(order, before, after):
    """A missing or ambiguous version cannot support a deadline comparison."""

    def unique(docs):
        if len(docs) != 1:
            return None
        policy = docs[0]
        return dict(return_window(order, policy), allow=policy["allow"])

    old, new = unique(before), unique(after)
    result = dict(before=old, after=new, transition="unknown", delta_days=None)
    if not old or not new:
        return result
    delta = new["remaining"] - old["remaining"]
    if old["remaining"] >= 0 > new["remaining"]:
        transition = "expired"
    elif old["remaining"] < 0 <= new["remaining"]:
        transition = "restored"
    else:
        transition = "longer" if delta > 0 else "shorter" if delta < 0 else "unchanged"
    return dict(result, transition=transition, delta_days=delta)


def return_summary(rows):
    changes = [r["returns"] for r in rows]
    return dict(
        expired=sum(c["transition"] == "expired" for c in changes),
        restored=sum(c["transition"] == "restored" for c in changes),
        unknown=sum(c["transition"] == "unknown" for c in changes),
        packaging_changed=sum(
            c["before"]["allow"] != c["after"]["allow"]
            for c in changes
            if c["before"] and c["after"]
        ),
    )


def affected_traces(traces, before, after, applies):
    """Compare one topic at the dates recorded in each answer, without re-running it."""
    rows = []
    for t in traces:
        if t.get("route") not in ("RAG", "FAQ", "缓存"):
            continue
        filters = t["filters"]
        current = [p["id"] for p in before if applies(p, filters)]
        if len(current) != 1 or current[0] not in t.get("verified", []):
            continue
        proposed = [p["id"] for p in after if applies(p, filters)]
        if current == proposed:
            continue
        rows.append(
            dict(id=t["id"], route=t["route"], before=current[0], after=proposed)
        )
    return dict(scanned=len(traces), rows=rows)

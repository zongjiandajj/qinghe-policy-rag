"""Project policy availability between effective dates, independently of order samples."""

from collections import defaultdict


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

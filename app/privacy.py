"""Mask common contact formats without normalizing surrounding order text."""

import re

WIDTH = str.maketrans({i + 0xFEE0: i for i in range(33, 127)} | {0x3000: " "})
CONTACT = re.compile(
    r"(?<![0-9])(?:\+?86[ -]?)?1[3-9][0-9][ -]?[0-9]{4}[ -]?[0-9]{4}(?![0-9])"
    r"|[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+"
    r"|(?P<label>(?:微信号?|联系号)[为是: ]*)[a-z0-9][a-z0-9_-]{2,}",
    re.I | re.ASCII,
)


def mask_contacts(text):
    folded = text.translate(WIDTH)
    parts, cursor = [], 0
    for match in CONTACT.finditer(folded):
        begin = match.end("label") if match["label"] else match.start()
        parts.extend((text[cursor:begin], "※"))
        cursor = match.end()
    return "".join([*parts, text[cursor:]])


def public_trace(trace):
    # Read-time protection for pre-existing history, without migrating it.
    if trace and isinstance(trace.get("question"), str):
        return dict(trace, question=mask_contacts(trace["question"]))
    return trace

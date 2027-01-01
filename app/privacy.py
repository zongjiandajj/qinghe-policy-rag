"""Mask common contact formats without normalizing surrounding order text."""

import re

WIDTH = str.maketrans({i + 0xFEE0: i for i in range(33, 127)} | {0x3000: " "})
# Consume a complete address or phone number before interpreting an account
# label. Otherwise "微信 139 0000 0000" would stop after the first three digits.
EMAIL = r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+"
SEP = r"[ \t\u00a0\u200b-]?"
MOBILE = rf"(?<![0-9])(?:\+?86{SEP})?1[3-9][0-9]{SEP}[0-9]{{4}}{SEP}[0-9]{{4}}(?![0-9])"
EXTENSION = r"(?: *(?:转|分机|#|-) *[0-9]{1,6})?(?![0-9])"
LANDLINE = rf"(?<![0-9])(?:\(0[1-9][0-9]{{1,2}}\)|0[1-9][0-9]{{1,2}}){SEP}[0-9]{{7,8}}{EXTENSION}"
CONTACT = re.compile(rf"{EMAIL}|{MOBILE}|{LANDLINE}", re.I | re.ASCII)
LABELED = re.compile(
    rf"(?P<account>(?:微信号?|联系号)[为是: ]*)[a-z0-9][a-z0-9_-]{{2,}}"
    rf"|(?P<phone>(?:座机|固定电话|联系电话|电话)[为是: ]*)[0-9]{{7,8}}{EXTENSION}",
    re.I | re.ASCII,
)


def mask_contacts(text):
    for pattern in (CONTACT, LABELED):
        folded = text.translate(WIDTH)
        parts, cursor = [], 0
        for match in pattern.finditer(folded):
            begin = match.start()
            if pattern is LABELED:
                begin = match.end("account" if match["account"] else "phone")
            parts.extend((text[cursor:begin], "※"))
            cursor = match.end()
        text = "".join([*parts, text[cursor:]])
    return text


def public_trace(trace):
    # Read-time protection for pre-existing history, without migrating it.
    if trace and isinstance(trace.get("question"), str):
        return dict(trace, question=mask_contacts(trace["question"]))
    return trace

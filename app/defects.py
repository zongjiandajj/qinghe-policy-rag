"""Route concrete buyer reports to inspection. Labels are checks, never findings."""

import re

REASON = "商品质量待核查"
PARTS = {
    "缝线和面料": ("wear", re.compile("开线|脱线|开缝|破洞|破了个洞")),
    "纽扣和拉链": ("wear", re.compile(
        "(?:纽扣|扣子)(?:也)?(?:掉|少|缺|脱落|坏)|(?:少|掉|缺)了?(?:一颗|一个)?(?:纽扣|扣子)|"
        "拉链(?:坏|断|卡住|拉不上|拉不开)"
    )),
    "容器和密封": ("care", re.compile("漏液|漏出来了|(?:瓶身|瓶盖|瓶子|泵头)(?:破|裂|坏|漏|断)")),
    "商品外观": ("", re.compile("瑕疵")),
}
NEGATED = re.compile(r"(?:没(?:有)?|未|并非|不是|无|不会)(?:发现|看到|出现|任何|明显的?|再)*$")
POSSIBLE = re.compile("担心|如果|万一|假如|会不会|是否会")


def checks(question):
    found = []
    for clause in re.split(r"[，,；;。！？?!]|但是?|不过|却", question):
        for label, (_, pattern) in PARTS.items():
            if label in found:
                continue
            for match in pattern.finditer(clause):
                prefix = clause[:match.start()]
                if not NEGATED.search(prefix) and not POSSIBLE.search(prefix):
                    found.append(label)
                    break
    return found


def compatible(labels, category):
    return all(PARTS[label][0] in ("", category) for label in labels)

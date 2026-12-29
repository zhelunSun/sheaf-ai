"""One local analogy from a stream of scoped, verified passages.

Literal lookup belongs to the caller. No text is generated from user input:
the reason and the caveat describe a shared relation, never an endorsement.
"""
from __future__ import annotations

from collections.abc import Iterable
import re

from .discovery import _DENIAL, _PATTERNS, _Pattern, _contexts, _matches, _terms, normalize


# Never lift a statement out of a nearby correction.
_CORRECTION = re.compile(
    r"不属实|误传|(?:数据|说法|结论|上文|引述|记录|推断|原文|前文|表述|统计|上述).{0,10}"
    r"(?:有误|错误|不准确|不成立|作废|更正|不实|已被推翻)|撤回|撤稿|勘误|更正[:：]|"
    r"\b(?:retracted|withdrawn claim|disproved|misquoted|correction:|erratum|false claim|"
    r"(?:claim|statement|figure|report|conclusion|data).{0,18}(?:incorrect|wrong|withdrawn))\b"
)


# A denial anywhere in the supplied passage can qualify an earlier claim.
_RETRACTION = re.compile(
    r"不(?:认同|同意)|没有证据|并非|否认|各自独立|相互独立|各用各|"
    r"(?:不|没有|没|未)(?:再)?(?:会|出现|变得)?(?:变慢|更慢|更晚|更久|更长|变差|更差|恶化|"
    r"变长|延长|增加|上升|缩短|改善|变快|加快|下降|降低|共用|共享|依赖|需要提示|恶化)|"
    r"(?:不再|不必|不用).{0,4}(?:共用|共享|同一)|"
    r"\b(?:disagree|no evidence|not true|remained the same|denied|rose together|"
    r"both improved|independent of each other|still held|nothing (?:had )?changed)\b|"
    r"\b(?:no faster|no slower|no worse|no later|no longer (?:than|shares?|shared|sharing))\b|"
    r"(?:\b(?:not|never)|n['’]t) (?:get |got |become |any )?(?:worse|slower|later|longer|"
    r"increased?|doubled?|faster|lower|improved?|decreased?|changed?|shared?)\b"
)


def unsafe_context(text: str) -> bool:
    text = normalize(text)
    return bool(_DENIAL.search(text) or _CORRECTION.search(text) or _RETRACTION.search(text))


# The desk reuses the three existing patterns and adds only the explicitly
# requested contrast between improving averages and worsening tail latency.
# Broad relation expansion and learned-from-fixture cues stay in evals/.
_TAIL = _Pattern(
    r"(?:平均|均值)[^,]{0,16}(?:缩短|减少|下降|降低|变快|加快|更快|改善)|"
    r"\bfaster average\b|\b(?:average|mean)\b[^,]{0,34}\b(?:improved|dropped|fell|decreased|faster|shorter|lower)\b",
    r"(?:最慢|尾延迟|高分位|长尾|p9[59](?!\d))[^,]{0,25}(?:更慢|变慢|更晚|更久|更长|增加|上升|翻倍|恶化)|"
    r"\b(?:slowest|p9[59]|tail)\b[^,]{0,48}\b(?:worse|later|slower|longer|rose|increased|doubled|twice as long)\b|"
    r"\bworse delays\b.{0,24}\bslowest\b",
    "平均用时变短，等待最久的人却等得更久。可以单独看看这一组人的经历。",
    "两边的样本和统计时段可能不同。相似的变化不能证明延误原因相同。",
)


_CHANGE = re.compile(
    r"涨|上升|下降|翻倍|降了|增加|减少|提高|没变|不变|改善|变差|更多|代表|意味着|说明|等于|背离|"
    r"\b(?:rose|fell|up|down|doubled|improved|unchanged|higher|worse|better|increased|represents?)\b"
)


def _supported(rule, text):
    if rule is _PATTERNS[1]:
        # A metric and an outcome can just be labels on adjacent buttons.
        return any(_CHANGE.search(span) and re.search(rule.first, span)
                   and re.search(rule.second, span) for span in _contexts(text))
    return _matches(rule, text)


def select(query: str, quotes: Iterable[dict]) -> dict | None:
    """Offer only a shared pattern, never lexical overlap on its own."""
    query = normalize(query)
    if not query or unsafe_context(query):
        return None
    rules = [r for r in (_TAIL, *_PATTERNS) if _supported(r, query)]
    if not rules:
        return None
    terms = _terms(query)
    best = -1
    result = None
    for quote in quotes:
        text = normalize(quote["text"])
        if text == query or unsafe_context(text):
            continue
        rule = next((r for r in rules if _supported(r, text)), None)
        if rule is None:
            continue
        score = len(terms & _terms(text))
        if score > best:
            best = score
            result = dict(quote=quote, reason=rule.reason, limitation=rule.limitation, method="pattern")
        elif score == best:
            result = None
    return result

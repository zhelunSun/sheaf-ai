"""Offline retrieval trial over an already scoped list of synthetic quotations.

Scores only order material for review. No score is an endorsement or a decision
to show a suggestion. All channels read the same id/text pairs and share a cap.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, defaultdict

from sheaf_ai.threads.discovery import _DENIAL, _PATTERNS, _candidates, _terms, normalize


# Give first place a small advantage over fifth when fusing two short lists.
RRF_OFFSET = 10

# Broaden each production relation from concrete nouns to the two roles in
# a comparison. Keep these hints separate from the product's decision rules.
_ROLES = (
    (
        r"参照|辅助|依靠|模仿|临摹|解析|看着|跟随|按着|有指导|有人带|"
        r"\b(?:aided|assistance|sample|template|copying|demonstration|guide|guided|manual)\b",
        r"拿走|去掉|撤去|移除|离开|换一?个?新|想不起|靠自己|一个人|单靠|凭记忆|"
        r"\b(?:without|alone|unseen|unfamiliar|remove|removed|unprompted|by heart)\b",
    ),
    (
        r"数量|次数|频次|速度|比例|比率|总数|多少|多[了少]|更多|越多|越快|增长|涨了|翻倍|"
        r"\b(?:count|counts|rate|volume|more|higher|faster|increase|increased|doubled)\b",
        r"代表|意味着|说明|未必|证明|反映|等于|换来|真正|实际|质量|效果|改善|成功|"
        r"\b(?:represent|reflect|measure|meaningful|guarantee|actually|quality|success|impact)\b",
    ),
    (
        r"原本|原先|原来|当时|当初|过去|以前|基于|取决于|之所以|因为|"
        r"\b(?:initially|originally|previously|used to|relied on|given that|provided that)\b",
        r"后来|如今|而今|到现在|改了|要改|换了|得换|得改|要不要改|重做|重新|是否还|还能|"
        r"\b(?:now|since then|today|rethink|reassess|rework|revise|still apply)\b",
    ),
)
_CONTRAST = re.compile(
    r"但是|然而|反而|未必|仍然|一旦|却|并非|原本|后来|如今|不再|"
    r"\b(?:but|yet|however|despite|although|while|without|instead|no longer)\b"
)


def _relations(text: str) -> dict[int, int]:
    """Score paired roles in a short passage, allowing a sentence boundary."""
    roles = {}
    sentences = re.split(r"[。！？.!?;；\n]+", text)
    for i, sentence in enumerate(sentences):
        span = sentence + " " + (sentences[i + 1] if i + 1 < len(sentences) else "")
        if len(span) > 240:
            span = sentence
        for idx, (pattern, extra) in enumerate(zip(_PATTERNS, _ROLES, strict=True)):
            first = re.search(pattern.first, span) or re.search(extra[0], span)
            second = re.search(pattern.second, span) or re.search(extra[1], span)
            if first and second and abs(first.start() - second.start()) <= 180:
                weight = 1 + bool(_CONTRAST.search(span))
                roles[idx] = max(roles.get(idx, 0), weight)
    return roles


def _order(scores: dict) -> list[str]:
    # Arbitrary tie resolution is for measuring the candidate budget only.
    # Never use dataset IDs (which can encode the expected answer) as scores.
    return sorted(scores, key=lambda t: (scores[t], hashlib.sha256(t.encode()).digest()),
                  reverse=True)


def _take(order, groups, k):
    ids = []
    for text in order:
        # Identical text can represent distinct speakers. Do not pick one of
        # them by its ID at the cutoff. Sort only for stable serialization.
        group = groups[text]
        if len(ids) + len(group) > k:
            break
        ids.extend(sorted(group))
    return ids


def rank(query: str, quotes: list[dict], *, k: int = 5) -> dict[str, list[str]]:
    """Run production candidate order, corpus IDF, role matching and two-way RRF."""
    if k < 0:
        raise ValueError("Candidate budget must be nonnegative")
    groups = defaultdict(set)
    seen = {}
    for row in quotes:
        key, text = row["id"], row["text"]
        if seen.setdefault(key, text) != text:
            raise ValueError("Conflicting text for one expression ID")
        groups[text].add(key)

    query = normalize(query)
    terms = _terms(query)
    baseline = {
        row["text"]: (bool(pattern), len(overlap))
        for row, pattern, overlap in _candidates(query, terms, quotes)
    }
    eligible = {t: n for t in groups if (n := normalize(t)) and n != query and not _DENIAL.search(n)}
    documents = {t: _terms(n) for t, n in eligible.items()}
    df = Counter(term for tokens in documents.values() for term in tokens)
    lexical = {}
    relation = {}
    query_roles = _relations(query)
    for text, tokens in documents.items():
        shared = terms & tokens
        if shared:
            lexical[text] = math.fsum(
                math.log((len(documents) + 1) / (df[word] + 0.5)) for word in shared
            )
        if query_roles:
            roles = _relations(eligible[text])
            overlap = query_roles.keys() & roles.keys()
            if overlap:
                relation[text] = sum(query_roles[i] * roles[i] for i in overlap)

    orders = {"baseline": _order(baseline), "lexical": _order(lexical), "relation": _order(relation)}
    fused = Counter()
    for channel in ("lexical", "relation"):
        for position, text in enumerate(orders[channel], start=1):
            fused[text] += 1 / (RRF_OFFSET + position)
    orders["fusion"] = _order(fused)
    return {channel: _take(order, groups, k) for channel, order in orders.items()}

"""Offline candidate generation for an already scoped set of expressions.

A shared pattern suggests a question to revisit. It makes no claim about
agreement, causality, or whether the original situation still holds.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class _Pattern:
    first: str
    second: str
    reason: str
    limitation: str


_PATTERNS = (
    _Pattern(
        r"提示(?!音|框|灯|词|信息|符|语)|照着|跟着|对照|教程|示范|范例|样例|看懂|照抄|"
        r"参考答案|开卷|有辅助|借助|看着.{0,6}(谱|图|答案|步骤)|"
        r"\b(?:hints?|tutorials?|prompts?|instructions|(?:worked )?examples?|guidance|"
        r"step.by.step|follow(?:ed|ing)? along|cheat sheet|scaffolding|copilot|with(?:out)? help)\b",
        r"独立|自己(动手|从头|做|写|算|解|完成|操作)|单独完成|掌握|学会|闭卷|合上|卡住|"
        r"忘了|不会(写|做|算|解|操作)|做不出|从零|脱稿|默写|复现|举一反三|"
        r"\b(?:independent(?:ly)?|on (?:my|your|their|our) own|by myself|unaided|master(?:y|ed)?|"
        r"from (?:scratch|memory)|without (?:any )?(?:help|guidance|hints?|notes?)|unassisted|stuck)\b",
        "两处都涉及学习时的辅助，可以对照撤掉帮助后能否独立完成。",
        "若两次任务的难度或工具也变了，就很难把差异归因于提示。",
    ),
    _Pattern(
        r"指标|分数|得分|点击[率量]|通过率|准确率|排名|评分|播放量|浏览量|曝光量|"
        r"下载量|注册量|覆盖率|跑分|点赞|"
        r"\b(?:metrics?|scores?|clicks?|accuracy|rankings?|benchmarks?|views|downloads|"
        r"impressions|test coverage|kpis?)\b",
        r"目标|(?:实际|真实|最终)(?:效果|表现|收益|体验|结果|价值|需求|质量)|"
        r"报名人数|留存|转化|满意度|复购|成交|付费|收益|用户体验|不等于|不能代表|"
        r"\b(?:goals?|outcomes?|retention|conversions?|signups?|satisfaction|sales|"
        r"revenue|real.world (?:performance|impact|results?)|user experience|proxy|"
        r"without (?:any )?improvement)\b",
        "两处都把一个指标和期望的结果放在一起，可以追问它们是否同步变化。",
        "若指标直接衡量目标，或观察周期不同，这个类比可能不适用。",
    ),
    _Pattern(
        r"前提|依赖|条件|假设|约束|适用范围|只有.{1,18}才|"
        r"\b(?:assumptions?|assum(?:e|ed|ing)|prerequisites?|conditions?|constraints?|"
        r"depends? on|relies on|based on|only if)\b",
        r"变了|改变|变化|变更|失效|不再|取消|缺失|不成立|不满足|还成立|还能沿用|仍然适用|"
        r"改为|重新评估|重新考虑|不能再|"
        r"\b(?:changed?|changes|missing|withdrawn|no longer|invalidated|violated|still valid|revisit|reconsider)\b",
        "两处都提到前提和变化，可以回看当初的判断依赖了哪些条件。",
        "若变化的因素不影响原来的推理，就没有理由据此推翻结论。",
    ),
)

# Split out common question scaffolding before generating Chinese bigrams.
_FILLERS = re.compile(
    r"为什么|怎么样|怎么|如何|是否|这个|那个|什么|我们|你们|可以|能否|"
    r"问题|方法|情况|觉得|应该|需要|之前|现在|有关|关于|一下|已经|哪些|判断"
)
_STOP = frozenset(
    "the and how who why where what which when these those that this with from for "
    "are was were can should could would does did have has had about you your our "
    "way question answer problem method help into more using need".split()
)


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(folded.split()).strip(" 。.!?")


def _terms(text: str) -> set[str]:
    terms = set()
    for run in re.findall(r"[\u3400-\u9fff]+|[a-z0-9_]+", _FILLERS.sub(" ", text)):
        if run.isascii():
            if len(run) > 2 and run not in _STOP and not run.isdigit():
                terms.add(run)
        else:
            terms.update(run[i:i + 2] for i in range(len(run) - 1))
    return terms


_BRIDGE = re.compile(
    r"^(?:但|然而|可惜|可是|反而|所以|因此|现在|如今|.{0,10}却|一旦|否则|"
    r"(?:but|yet|however|instead|therefore|because|consequently|once|without|unless|now|since)\b)"
)
_DENIAL = re.compile(
    r"否认.{0,24}(?:指标|依赖|假设|联系)|(?:不|未)依赖(?:任何)?提示|"
    r"\b(?:do|does|did) (?:not|never) (?:rely|depend) on\b|"
    r"\b(?:don|doesn|didn)['’]t (?:rely|depend) on\b|"
    r"毫无关联|没有(?:任何)?(?:关联|联系|关系)|互不相关|并无关联|两者无关|"
    r"(?:与|和).{1,16}无关|(?:两者|二者|表现|结果|目标).{0,6}(?:完全一致|没有差别|并无差异)|"
    r"(?:前提|依赖|条件|假设|约束).{0,8}(?:未变|不变|未改变|没变|没[有]?改[变]?|没有变化|未发生变化|仍然成立)|"
    r"\b(?:unrelated|no (?:connection|relationship|correlation)|nothing to do with|"
    r"(?:both|results?|outcomes?).{0,12}(?:identical|the same)|"
    r"(?:assumptions?|conditions?|constraints?).{0,16}(?:unchanged|not (?:been )?changed|still hold))\b"
)


def _contexts(text: str):
    # Only join adjacent sentences when the second signals a contrast or cause.
    previous = ""
    for sentence in re.split(r"[。！？.!?;；]+", text):
        sentence = sentence.strip()
        if previous and _BRIDGE.match(sentence) and len(previous) + len(sentence) <= 180:
            yield previous + " " + sentence
        yield sentence
        previous = sentence


def _matches(pattern: _Pattern, text: str) -> bool:
    return any(re.search(pattern.first, part) and re.search(pattern.second, part)
               for part in _contexts(text))


def _shared_word(query: str, text: str, overlap: set[str]) -> str:
    """Prefer a readable phrase over listing overlapping character pairs."""
    for run in re.findall(r"[\u3400-\u9fff]+", _FILLERS.sub(" ", query)):
        if 3 <= len(run) <= 12 and run in text:
            return run
    return min(overlap, key=lambda word: (-len(word), word))[:32]


def _candidates(query: str, terms: set[str], quotes: list[dict]):
    patterns = [rule for rule in _PATTERNS if _matches(rule, query)]
    for quote in quotes:
        text = normalize(quote["text"])
        if not text or text == query or _DENIAL.search(text):
            continue
        pattern = next((rule for rule in patterns if _matches(rule, text)), None)
        overlap = terms & _terms(text)
        if pattern or overlap:
            yield quote, pattern, overlap


def suggest(query: str, quotes: list[dict]) -> dict | None:
    """Return at most one traceable connection, abstaining on a weak or tied match."""
    query = normalize(query)
    if not query or _DENIAL.search(query):
        return None
    terms = _terms(query)
    best = None
    best_rank = None
    for quote, pattern, overlap in _candidates(query, terms, quotes):
        if not pattern and (len(overlap) < 2 or len(overlap) < 0.6 * len(terms)):
            continue
        rank = (bool(pattern), len(overlap))
        if best_rank == rank:
            best = None
        elif best_rank is None or rank > best_rank:
            best_rank = rank
            if pattern:
                best = dict(quote=quote, reason=pattern.reason, limitation=pattern.limitation,
                            method="pattern")
            else:
                word = _shared_word(query, normalize(quote["text"]), overlap)
                best = dict(quote=quote, reason=f"两处都提到了「{word}」，可以回看原来的讨论。",
                            limitation="相同用词可能指向不同对象，请核对原话的语境与时间。",
                            method="lexical")
    return best

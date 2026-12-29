"""One local analogy from a stream of scoped, verified passages.

Literal lookup belongs to the caller. No text is generated from user input:
the reason and the caveat describe a shared relation, never an endorsement.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re

from sheaf_ai.threads.discovery import _BRIDGE, _DENIAL, _PATTERNS, _terms, normalize


BUDGET = 5

# Only explicit corrections can invalidate a neighbouring passage.
_CORRECTION = re.compile(
    r"不属实|误传|(?:数据|说法|结论|上文|引述|记录|推断|原文|前文|表述|统计|上述).{0,10}"
    r"(?:有误|错误|不准确|不成立|作废|更正|不实|已被推翻)|撤回|撤稿|勘误|更正[:：]|"
    r"\b(?:retracted|withdrawn claim|disproved|misquoted|correction:|erratum|false claim|"
    r"(?:claim|statement|figure|report|conclusion|data).{0,18}(?:incorrect|wrong|withdrawn))\b"
)


def retracted(text: str) -> bool:
    """Whether a passage contains an explicit retraction or correction cue."""
    return bool(_CORRECTION.search(normalize(text)))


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

# Adjacent sentences can describe a before/after change. Avoid matching
# disconnected statements, e.g. a tutorial followed by a hardware failure.
_CHANGE = re.compile(
    r"^(?:两|都|现在|如今|再|之后|随后|换|要|下次|这次|是.+还是|光看|以前|后来|"
    r"原来|之前|这时|那|一旦|怎么|怎样|如果|能否|可|从此|.{0,8}(?:一断|坏了|一停|反倒)|"
    r"(?:both|all|most|this time|they now|put|have|ask|people who|can|what|why|how|"
    r"would|will|who|try|does|did|if|after|then|later|today|previously|when|the slowest)\b)"
)


def _spans(text):
    previous = ""
    for span in re.split(r"[。！？.!?;；]+", text):
        span = span.strip()
        if previous and len(previous) + len(span) < 240 and (_BRIDGE.match(span) or _CHANGE.match(span)):
            yield previous + " " + span
        yield span
        previous = span


@dataclass(frozen=True)
class _Rule:
    first: re.Pattern
    second: re.Pattern
    evidence: re.Pattern
    reason: str
    limitation: str


def _rule(first, second, evidence, reason, limitation):
    return _Rule(re.compile(first), re.compile(second), re.compile(evidence), reason, limitation)


_help, _metric, _premise = _PATTERNS
# Shared role words describe changes, not the subjects of the passages.
_AVERAGE = r"(?:平均|均值|人均|中位|均耗时|大多数|\b(?:average|mean|typical|median)\b)"
_TAIL = (r"(?:最慢|最后|最长|最差|最久|最迟|极端|长尾|尾部|尾延迟|高分位|分位|少数|"
         r"p9[59](?!\d)|\b(?:tail|slowest|longest|worst|outliers?|percentile|last few|very few)\b)")
_DECREASE = (r"(?:缩短|减少|下降|降低|降了|少了|降至|降到|减半|一半|更省|少用|省了|"
             r"\b(?:less|lower|cut|down|dropped|fell|decreased|shorter|half|reduced|cheaper)\b)")
_BETTER = rf"(?:{_DECREASE}|变快|加快|更快|快了|改善|\b(?:improved|faster|better)\b)"
_INCREASE = (r"(?:增长|增加|上升|升至|翻.{0,3}[倍番]|激增|多了|更多|涨了|变多|"
             r"\b(?:more|rose|increased|doubled|tripled|grew|rising|up|jumped)\b)")
_WORSE = (rf"(?:{_INCREASE}|更慢|变慢|更晚|更久|更长|更差|变长|延长|恶化|变差|等得久|多等|慢了|更糟|"
          r"\b(?:worse|worsened|later|slower|longer|adding|twice as long)\b)")
_MULTIPLE = r"(?:两|三|几种|多条|多套|都|全部|共同|一起|\b(?:both|all|two|three|multiple)\b)"
_SHARED = (r"(?:共用|共享|同一|唯一|都(?:要|得|靠|经|用|接|过).{0,8}(?:这|那|同|一)|"
           r"\b(?:shares?|shared|sharing|same|single|common|through one|rely on one|depend on one)\b)")
_UNIT = r"(?:每|单位|单[次件台张个车笔价人份位]|一件|\b(?:each|every|per|unit)\b)"
_CHANGE_OF_SCALE = (rf"(?:量|数|次数|使用|频率|用量|\b(?:volume|distance|frequency|usage|count|orders|trips)\b)"
                    rf"[^,]{{0,18}}{_INCREASE}|多接|用得更多|用掉更多|更满|"
                    r"\bmore (?:trips|orders|units|items|often|miles|people)\b")
_GUIDE = (_help.first + r"|参照|临摹|模仿|照搬|有指导|带解析|陪练|指导|教练|带教|"
          r"师傅|扶着|带着|范字|字帖|手把手|\b(?:coach|mentor|teacher|template|copying|sample|guided|tutor)\b")
_REMOVE = (r"拿走|去掉|撤去|离开|换新题|一个人|想不起|收走|没了|收起|松开|放手|关掉|"
           r"空白|记不清|不看|\b(?:alone|unseen|unprompted|empty|blank|solo|without|away)\b")
_CHECK = (r"估算|换算|校准|推算|预测|估计|估出|估温|公式|刻度|标定|推断|推测|"
          r"就知道|\b(?:predict\w*|forecast\w*|estimate\w*|formula|calibrat\w*|model)\b")
_SHIFT = r"(?:变了|换了|换成|失灵|改变|改成|不再|暴发|增加|后来|如今|现在|最近|\b(?:now|changed?|since|after|new)\b)"
_RECHECK = r"旧|以前|过去|原来|之前|从前|当时|重新|还能|靠得住|依然|\b(?:still|old|keep|used to|before|revisit)\b"
_RULES = (
    # Separate average and tail directions. A shared word like "delay", two
    # percentiles or an improvement on both measures is insufficient.
    _rule(
        rf"{_AVERAGE}[^,]{{0,30}}{_BETTER}|{_BETTER} (?:the )?{_AVERAGE}",
        _TAIL,
        rf"{_TAIL}[^,]{{0,48}}{_WORSE}|{_WORSE}[^,]{{0,50}}{_TAIL}",
        "两处都涉及整体表现和较慢的一部分。可以分开看，检查整体的改善是否掩盖了更长的等待。",
        "两处的样本、时段和统计口径可能不同，一个场景的延误不能证明另一个也有同样的原因。",
    ),
    _rule(
        r"备份|备用|备选|后备|冗余|互为保障|分散风险|故障|失效|停摆|一断|一起停|坏了|中断|"
        r"\b(?:backups?|redundant|redundancy|fallback|failure|fails?|failover|outage|down|breaks?)\b",
        _SHARED,
        rf"{_MULTIPLE}.{{0,52}}{_SHARED}|(?:共用|共享).{{0,10}}(?:一|同)",
        "两处都涉及多条路径依赖同一环节。可以追问这个环节出错时，其他路径能否继续工作。",
        "共享的环节也可能有独立保障。要核对实际依赖，才能判断哪些故障会同时发生。",
    ),
    _rule(
        rf"{_UNIT}[^,]{{0,26}}{_DECREASE}|{_DECREASE} [a-z]+ (?:per|each)\b",
        rf"{_INCREASE}|多接|更满",
        _CHANGE_OF_SCALE,
        "两处都要区分单位消耗和总消耗。单次用得更少，如果次数变多，总量仍可能上升。",
        "还要按相同时间范围核对使用量与单位消耗，不能仅凭方向判断总量。",
    ),
    _rule(
        r"错开|错峰|轮流|不撞|不重叠|交替|总有.{0,5}停|"
        r"\b(?:alternat(?:e|ed|ing)|staggered|never overlap|different shifts)\b",
        r"同一时|同时|(?<!不)重叠|都改在|一起用|集中在|"
        r"\b(?:now overlap|simultaneously|same time|at once)\b",
        r"共用|共担|兼顾|调度|排班|安排|共享|\b(?:capacity|share|schedule|cover)\b",
        "两处都把错开时间当成共用资源的条件。当需求同时出现，要重新检查容量是否足够。",
        "同时使用的时长和所需容量可能不同，还要核对实际峰值。",
    ),
    _rule(
        r"举报|报修|上报|报告数|反馈量|\b(?:reports?|complaints|filings)\b",
        r"简化|新增|新开|方便|降低门槛|更便捷|\b(?:easier|simplified|new channel|new form)\b",
        r"(?:愿意|主动|积极|方便).{0,6}(?:报|反馈)|(?:报|反馈).{0,5}(?:意愿|积极性)|"
        r"\b(?:more willing|more likely|willingness|propensity)\b",
        "两处都涉及上报方式改变。记录增多时，可以分开检查事件本身和人们上报的意愿。",
        "上报更方便和事件变多可能同时发生，还需要独立观察。",
    ),
    _rule(
        r"选项|备选答案|菜单|选择题|\b(?:options|multiple choice|choices)\b",
        r"认出|认得|选对|识别|\b(?:recognize|recognise|recognition|pick out)\b",
        r"空白|自己|默写|想不起|凭记忆|回忆|拿走|说出|写出|"
        r"\b(?:blank|memory|recall|unaided|unprompted|own)\b",
        "两处都区分看到选项时能认出答案，和没有选项时能否自己想出来。",
        "自己作答还依赖表达或操作技能，需要区分记忆和执行困难。",
    ),
    _rule(
        r"警告|提醒|纠错|提示|叫停|\b(?:warning|feedback|correction|stop|alert)\b",
        r"错误|失误|出错|犯错|偏差|\b(?:mistake|wrong|missed|error|slip)\b",
        r"自己.{0,6}(?:发现|纠正|改正)|不提醒|保持沉默|"
        r"\b(?:stayed silent|on (?:their|my|his|her) own|before anyone|unprompted)\b",
        "两处都涉及出错时的外部提醒，可以观察当事人能否先自己发现问题并纠正。",
        "错误的后果不同。只能在允许试错的场景中撤掉提醒。",
    ),
    _rule(
        r"评分|好评|满意度|问卷|评价|\b(?:ratings?|reviews?|survey|feedback)\b",
        r"只有|只让|仅限|才有|才会|\bonly\b",
        r"离开|中途|退出|流失|没留下|"
        r"\b(?:left|leave|walked out|dropped out|abandoned|quit|didn't finish)\b",
        "两处都可能只收到了留下来的人的反馈。可以检查提前离开的人是否也有机会评价。",
        "未参与反馈的人可能有不同原因，需要另外了解，不能替他们推断感受。",
    ),
    _rule(
        _CHECK, _SHIFT, _RECHECK,
        "两处都涉及用过去的经验推算结果。可以检查条件改变后，原来的对应关系是否仍然成立。",
        "变化未必影响推算。需在新条件下核对实际结果。",
    ),
    _rule(
        r"带教|老师|教练|导师|师傅|前辈|帮忙|\b(?:guide|coach|teacher|mentor|instructor)\b",
        r"开头|起了?个?头|第一|开局|起步|\b(?:first|opening|initial)\b",
        r"自己|独立|从哪|完整的|从头|\b(?:start|learner|blank|empty|own|alone)\b",
        "两处都有人代做第一步。可以观察没有人开头时，学习者会怎样自己起步。",
        "能独立开头只说明起步这一环，还要看后续能否完成。",
    ),
    _rule(
        _GUIDE,
        _help.second + "|" + _REMOVE,
        r"没有|撤|拿走|关掉|独立|自己|一个人|卡住|合上|忘了|换新题|想不起|闭卷|"
        r"\b(?:without|independently|unaided|alone|stuck|own|scratch|unseen|unprompted)\b|" + _REMOVE,
        _help.reason, _help.limitation,
    ),
    _rule(
        _metric.first + r"|报表|统计表|结案率|结单|考核|工单|全勤|算作|就算|\b(?:graph|opens|chart|report)\b",
        _metric.second + r"|解决|修复|照旧|仍然|反复|却.{0,6}(?:没|不|还|常)|毫无起色|"
        r"\b(?:actual|actually|really|effective|usable|real)\b",
        r"涨|上升|下降|翻.{0,2}[倍番]|降了|增加|减少|提高|没变|没有变|变差|更多|很少|很多|好看|却|"
        r"意味着|代表|反映|说明|不等于|背离|忽略|一定|"
        r"\b(?:rose|fell|up|down|doubled|higher|worse|better|increased|predict|represent|reflect|rewarding)\b",
        _metric.reason, _metric.limitation,
    ),
    _rule(
        _premise.first, _premise.second,
        r"变了|改变|变化|变更|失效|不再|取消|缺失|不成立|不满足|改为|不能再|"
        r"\b(?:changed?|changes|missing|withdrawn|no longer|invalidated|violated)\b",
        _premise.reason, _premise.limitation,
    ),
)


def _relations(text, rules, *, verify):
    for rule in rules:
        for context in _spans(text):
            if (len(context) <= 240 and rule.first.search(context) and rule.second.search(context)
                    and (not verify or rule.evidence.search(context))):
                yield rule
                break


def _allowed(text):
    return bool(text) and not (_DENIAL.search(text) or _RETRACTION.search(text) or _CORRECTION.search(text))


# Shared sub-roles distinguish, for example, testing a familiar skill without
# help from trying a new task with the same skill. A facet alone never qualifies.
_FACETS = tuple(map(re.compile, (
    r"照着|跟着|看着|教程|示范|临摹|带解析|样例|指导|\b(?:tutorial|instructions|sample|example|copying)\b",
    r"导师|师傅|教练|带教|有人|扶着|陪练|\b(?:coach|mentor|teacher|guide|tutor|instructor)\b",
    r"中途|收走|拿走|撤|关掉|合上|离开|松开|收起|\b(?:remove|withdraw|away|close)\b",
    r"突然|中途|一收|半途|一拿|临时|\b(?:halfway|suddenly|unexpectedly)\b",
    r"记不清|记不起|忘了|想不起|卡住|不会|做不出|\b(?:stuck|forget|forgot|cannot|can't)\b",
    r"翻.{0,2}[倍番]|几倍|\b(?:doubled|tripled|twice|double|triple)\b",
    r"反复|仍然|还是|照旧|不变|未变|没变|没.{0,3}改善|毫无起色|\b(?:still|flat|unchanged|again|repeat)\b",
    r"完成|结案|修复|解决|结单|办结|\b(?:resolution|closed|finished|solved|completed)\b",
    r"统计|表格|报表|指标|数字|\b(?:metric|graph|chart|report|score|statistics)\b",
    r"改|更换|搬|换了|\b(?:changed|moved|replaced)\b",
    r"过去|以前|一度|曾经|以往|\b(?:previously|used to|before|past)\b",
    r"最近|现在|如今|后来|目前|\b(?:now|today|currently|recently)\b",
    r"[天分秒时]间|小时|等待|等了|等得|排队|\b(?:wait|waiting|time|duration|queue)\b",
    r"人数|顾客|人群|用户|人均|\b(?:people|person|customer|users?)\b",
    r"单价|费用|月|成本|开支|电量|用量|用电|耗电|用水|耗水|\b(?:costs?|spend|monthly|bill|fuel|energy)\b",
)))


def _facets(text):
    return {feature for feature in _FACETS if feature.search(text)}


def shortlist(query: str, quotes: Iterable[dict]) -> list[dict]:
    """Shortlist structural matches first, with lexical matches for comparison.

    Carry at most five passages across iterations. If an equal-score group
    straddles the cutoff, exclude the entire group rather than pick by input
    order or attribute identical text to an arbitrary speaker.
    """
    query = normalize(query)
    rules = tuple(_relations(query, _RULES, verify=True)) if _allowed(query) else ()
    terms = _terms(query)
    leaders = []
    excluded = None
    for quote in quotes:
        if not rules:
            continue
        text = normalize(quote["text"])
        if text == query or not _allowed(text):
            continue
        overlap = len(terms & _terms(text))
        paired = any(_relations(text, rules, verify=False))
        if not paired and not overlap:
            continue
        score = (paired, overlap)
        if excluded is not None and score <= excluded:
            continue
        leaders.append((score, quote))
        leaders.sort(key=lambda item: item[0], reverse=True)
        if len(leaders) > BUDGET:
            excluded = leaders.pop()[0]
            leaders = [item for item in leaders if item[0] > excluded]
    return [quote for _, quote in leaders]


def review(query: str, candidates: list[dict]) -> dict | None:
    """Require relation evidence in both passages. Abstain on tied leaders."""
    query = normalize(query)
    if not _allowed(query):
        return None
    rules = tuple(_relations(query, _RULES, verify=True))
    terms = _terms(query)
    facets = _facets(query)
    winner = None
    best = (-1, -1)
    for quote in candidates:
        text = normalize(quote["text"])
        if text == query or not _allowed(text):
            continue
        rule = next(_relations(text, rules, verify=True), None)
        if rule is None:
            continue
        score = (len(facets & _facets(text)), len(terms & _terms(text)))
        if score > best:
            best = score
            winner = dict(quote=quote, reason=rule.reason, limitation=rule.limitation, method="pattern")
        elif score == best:
            winner = None
    return winner


def select(query: str, quotes: Iterable[dict]) -> dict | None:
    """Consume owner-filtered quotes once and return at most one suggestion."""
    return review(query, shortlist(query, quotes))

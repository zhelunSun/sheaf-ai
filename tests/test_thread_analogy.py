"""Owner analogy fallback is evaluated separately from literal search."""
from copy import deepcopy
from pathlib import Path
import json
import runpy

import pytest

from sheaf_ai.threads.analogy import select as desk_select
from sheaf_ai.threads.desk import _EXAMPLES
from sheaf_ai.threads.discovery import _terms, normalize

rules = runpy.run_path(str(Path(__file__).resolve().parents[1] / "evals/idea-threads/experimental_rules.py"))
BUDGET, retracted, review, select, shortlist = (
    rules[k] for k in ("BUDGET", "retracted", "review", "select", "shortlist")
)


DELIVERY = "快递平均配送时间缩短，但最慢的订单却更晚了？"
WEB = "网页平均加载速度变快了，但最慢的那 1% 用户反而等得更久。"


def passage(text, ref="a"):
    return {"id": ref, "text": text, "source": "meeting", "speaker": "unknown",
            "kind": "quote", "revision": 3, "origin": "collection"}


@pytest.mark.parametrize(("query", "target"), [(q, t) for q, _, t in _EXAMPLES] + [
    (DELIVERY, WEB),
    ("Average wait fell, but the slowest trains took longer.", WEB),
    ("The typical commute is down. Why are the longest trips getting worse?",
     "人均办理时间缩短，但最后一批人多等了半个钟头。"),
    ("原先的经验公式还能用吗？现在的设备刚换了。", "We used a forecast before. Now the inputs are different."),
    ("The mentor solves the first problem. Who can start on a blank sheet?",
     "老师每次都领着做第一步，今天看看学生自己怎么开头。"),
    ("Each task needs less energy but there are more orders.",
     "每次成本降低了，用量却增长了。"),
    ("平均延迟下降，P99 却上升。", "Mean response time dropped but tail latency increased."),
    ("两套备用系统共用一台电源，能放心吗？", "Both backups share a single network switch."),
    ("如果每公里耗电下降，运行次数却翻番呢？",
     "Energy per trip fell but the volume of traffic doubled."),
    ("只有好评用户能填问卷，退出的人怎么办？",
     "The survey was only for members who stayed. People who left could not respond."),
    ("如果看选项能认出单词，还能凭记忆写出吗？",
     "I recognize this name in multiple choice, but recall fails without cues."),
])
def test_mechanism_without_rewriting_the_source(query, target):
    chosen = passage(target)
    data = [passage("We met on Tuesday.", "b"), chosen]
    before = deepcopy(data)
    result = select(query, iter(data))
    assert result["quote"] is chosen and data == before
    assert result["method"] == "pattern" and result["reason"] and result["limitation"]
    assert "stance" not in result


@pytest.mark.parametrize(("query", "target"), [
    (DELIVERY, DELIVERY),
    (DELIVERY, "快递平均配送时间缩短，但最慢的订单也更快了。"),
    (DELIVERY, "平均耗时下降，最慢的一批并没有更晚。"),
    (DELIVERY, "Average wait fell, but the slowest group didn't get worse."),
    (DELIVERY, "Average wait fell, but the slowest decile got no slower."),
    (DELIVERY, "Average wait worsened, but the slowest group got faster."),
    (DELIVERY, "Average page time improved. The slowest device got a new name."),
    (DELIVERY, "网页平均加载速度变快了，但最慢的用户反而等得更久。这个说法有误。"),
    ("撤掉提示之后能独立完成吗？", "我不依赖提示，能够独立完成。"),
    ("假设变了以后，还要重新计算吗？", "The assumptions remained the same."),
    ("两台设备都共用一台备用电源", "Both backup systems no longer share a switch."),
    ("这批青花瓷的釉色为何发灰？", "青花瓷乐谱的打印件底色发灰。"),
    ("点击量提高代表更多人付费吗？", "点击量和付费按钮都放在同一行。"),
    ("How can I tune the pitch of a violin?", "We should tune the pitch for our investors."),
    ("随便说点什么", WEB),
])
def test_rejects_direction_mismatch_denials_homonyms_and_echoes(query, target):
    assert select(query, [passage(target)]) is None
    assert select(target, [passage(query)]) is None
    assert desk_select(query, [passage(target)]) is None
    assert desk_select(target, [passage(query)]) is None


@pytest.mark.parametrize(("query", "target"), [(q, t) for q, _, t in _EXAMPLES] + [(DELIVERY, WEB)])
def test_packaged_matcher_returns_each_demonstrated_relation(query, target):
    assert desk_select(query, [passage(target)])["quote"]["text"] == target


def test_parallel_structure_across_languages_without_shared_terms():
    old = "The schedules were staggered to share a bus. Now both routes run at the same time."
    question = "以前两班轮流共用会议室，现在要同时开会，怎么安排？"
    assert not _terms(normalize(old)) & _terms(normalize(question))
    assert select(question, [passage(old)])["quote"]["text"] == old


@pytest.mark.parametrize("correction", [
    "这条说法有误，数据已撤回。", "更正：前文统计有误。", "The figures were INCORRECT.",
    "This report has been retracted.",
])
def test_explicit_correction_overrides_relation_in_a_passage(correction):
    assert retracted(correction)
    assert not retracted(WEB)
    assert select(DELIVERY, [passage(WEB + correction)]) is None


def test_review_uses_the_same_candidates_and_rejects_a_stronger_word_overlap():
    decoy = passage("快递平均配送时间缩短，最慢的订单也缩短了。")
    target = passage(WEB, "b")
    candidates = shortlist(DELIVERY, iter((decoy, target)))
    assert candidates == [decoy, target]
    assert review(DELIVERY, candidates)["quote"] == target
    assert select(DELIVERY, [target, decoy])["quote"] == target


def test_equal_evidence_does_not_choose_a_speaker_or_cross_the_five_passage_cutoff():
    copies = [dict(passage(WEB, str(i)), speaker=str(i)) for i in range(BUDGET + 1)]
    assert select(DELIVERY, copies[:2]) is None
    assert not shortlist(DELIVERY, copies)
    better = passage("快递平均配送时间缩短，但最慢的订单更晚了。", "unique")
    for stream in (copies + [better], [better] + copies[::-1]):
        assert shortlist(DELIVERY, iter(stream)) == [better]
        assert select(DELIVERY, iter(stream))["quote"] == better


def test_companion_scan_consumes_the_whole_stream_even_for_unrecognized_questions():
    notes = [passage(WEB, str(i)) for i in range(8)]
    for q in (DELIVERY, "no relation here", " "):
        stream = iter(notes)
        assert select(q, stream) is None
        assert next(stream, None) is None


def test_replay_distinguishes_literal_search_analogy_and_empty(tmp_path):
    path = Path(__file__).resolve().parents[1] / "evals/idea-threads/review_analogies.py"
    run = runpy.run_path(str(path))["compare"]
    cases = [
        ["a", "proxy", DELIVERY, WEB, "Ordinary note", "a"],
        ["b", "direct", "陶艺课", "陶艺课在周五", "周六合唱课", "a"],
        ["c", "negative", "More?", "Other note", "A quote", None],
    ]
    fixture = tmp_path / "test.json"
    fixture.write_text(json.dumps(cases), encoding="utf-8")
    result = run(fixture, details=True)
    assert result["verbatim"] == {"found": 1}
    assert result["alpha_display"] == {"hit": 1, "negative_empty": 1, "direct_empty": 1}
    assert result["results"][0]["alpha_display"] == "aa"
    assert not result["results"][0]["verbatim"]

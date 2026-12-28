"""Synthetic fixtures only. Semantic quality on real tasks needs separate evaluation."""
from copy import deepcopy

import pytest

from sheaf_ai.threads.discovery import suggest


def expression(text, ref="a", speaker="author"):
    return {"id": ref, "text": text, "source": "demo", "message": "1",
            "speaker": speaker, "kind": "note", "revision": 1}


@pytest.mark.parametrize(("old", "query"), [
    ("照着菜谱，我能做出这道菜；合上书却忘了下一步。", "没有提示时，怎么验证自己已经独立掌握这套算法？"),
    ("点击量上升了，但报名人数没变。", "测试分数提高后，实际效果也一定更好吗？"),
    ("如果实验依赖的样本分布变了呢？", "当初预算的前提失效，报价还能用吗？"),
    ("I followed a tutorial, then started again on my own.", "撤掉提示后能独立完成吗？"),
    ("The scores went up but retention fell.", "Do benchmark scores predict real outcomes?"),
    ("早上跟着师傅打好了绳结。可是自己动手就卡住了。", "Can I repeat the worked example from scratch?"),
    ("I practised with a cheat sheet. Yet I got stuck on my own.", "看懂了程序，自己写得出吗？"),
    ("下载量周周涨。但付费人数没增加。", "Can clicks predict sales?"),
    ("Test coverage doubled. However, user experience got worse.", "跑分能代表真实体验吗？"),
    ("The budget depends on a subsidy. But that changed.", "必要条件不再满足怎么办？"),
    ("原计划有一个空间约束。因此约束变化后要重算。", "What if our assumption is violated?"),
])
def test_match_across_vocabularies(old, query):
    quote = expression(old)
    decoy = expression("昨天的提示框弹了两次。", "other")
    result = suggest(query, [decoy, quote])
    assert result["quote"] == quote
    assert result["method"] == "pattern"
    assert result["reason"] and result["limitation"]


@pytest.mark.parametrize(("old", "query"), [
    ("已测量塔吊底座承载力。", "塔吊底座"),
    ("Testing the turbine bearing after shutdown.", "Turbine bearing"),
])
def test_lexical_match_without_preexisting_link(old, query):
    result = suggest(query, [expression(old)])
    assert result["method"] == "lexical"
    assert result["quote"]["text"] == old


@pytest.mark.parametrize(("old", "query"), [
    ("给我一个提示，明天几点到？", "没有提示能否独立完成组装？"),
    ("the previous question about a method", "What is the question about?"),
    ("这个问题我需要再想一下。", "这个问题我们应该如何判断？"),
    ("周三讨论过概率密度。", "概率论和算法之间有什么关系？"),
    ("Look at the scores. What are the project goals?", "排名真的反映实际效果吗？"),
    ("为什么提示很重要？", "为什么提示很重要？"),
    ("边看示范边独立操作。", "如何关掉提示音？"),
    ("如何梳理历史证据", "如何梳理历史证据？"),
    ("照着工艺卡操作。天气变冷后机械臂卡住了。", "撤掉提示能独立完成吗？"),
    ("下载量和付费人数没有任何关联。", "下载量和付费人数有关系吗？"),
    ("点击率与留存毫无关联。", "播放量影响转化吗？"),
    ("如果假设改变，结论就得更新。不过我们的假设没变。", "条件不再满足，计划怎么调整？"),
    ("The assumptions have not changed.", "What if a prerequisite is missing?"),
    ("The scores and outcomes are identical.", "Are clicks related to sales?"),
    ("试题有提示，独立做了一遍，两者完全一致。", "跟着练能学会吗？"),
    ("hello", "   "),
])
def test_weak_evidence_or_echo_can_abstain(old, query):
    assert suggest(query, [expression(old)]) is None


def test_source_negation_and_attribution_survive_a_possible_analogy():
    quote = expression("我不认为播放量一定能带来转化。", speaker="assistant")
    original = deepcopy(quote)
    result = suggest("Can scores predict outcomes?", [quote])
    assert result["quote"] == original
    assert result["method"] == "pattern"
    assert "stance" not in result
    assert "你认为" not in result["reason"]


def test_equal_evidence_from_different_speakers_does_not_pick_an_author():
    first = expression("先关闭教程再独立操作。")
    second = expression(first["text"], "b", "assistant")
    assert suggest("没有提示能否自己写出解析器？", [first, second]) is None

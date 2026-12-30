"""Synthetic histories covering authority, version changes and restricted handoff."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from sheaf_ai.threads.store import ThreadStore


@pytest.fixture
def store(tmp_path):
    return ThreadStore(tmp_path / "库 space #1")


def test_exact_retry_distinguishes_attribution_and_tail_revision(store):
    quote = "a" * 2001 + "so reuse is fine"
    args = (quote, "meeting", "m1", "author")
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(lambda _: store.save(*args), range(6)))
    assert sum(r["saved"] for r in results) == 1
    original = results[0]["id"]
    other = store.save(quote, "meeting", "m2", "assistant")["id"]
    assert original != other
    link = store.link("Reuse?", [original, other], "repeated", "pending")["id"]
    grant = store.grant(link)["token"]
    revised = store.save(quote + " only for drafts", *args[1:])
    assert revised["revision"] == 2
    assert not store.save(*args)["current"]
    assert store.read(link, token=grant) is None
    assert [q["text"] for q in store.history("meeting") if q["current"]] == [
        quote, quote + " only for drafts",
    ]
    restored = store.save(*args, replaces=revised["id"])
    assert restored["revision"] == 3
    with pytest.raises(ValueError, match="conflict"):
        store.save("late", *args[1:], replaces=revised["id"])
    with pytest.raises(ValueError, match="attribution"):
        store.save(quote, "meeting", "m1", "assistant")
    store.save(quote, "meeting", "m1", "assistant", replaces=restored["id"])
    assert all(q["speaker"] == "assistant" for q in store.history("meeting") if q["current"])


def example(store):
    idea = store.save("Try an open book exam.", "study", "1", "assistant", "proposal")["id"]
    repeat = store.save("Try an open book exam.", "review", "2", "author", "quote")["id"]
    link = store.link("Exam rules", [idea, repeat], "Both test recall.", "Check for hints.")["id"]
    return link, idea, repeat


def test_attribution_withdrawal_and_deletion(store):
    link, suggestion, quote = example(store)
    assert store.read(link)["stance"]["action"] == "unknown"
    for invalid in (suggestion, quote):
        with pytest.raises(ValueError):
            store.stance(link, invalid, "accept", "all")
    first = store.save("With notes for practice", "learning", "3", "author")["id"]
    store.stance(link, first, "accept", "practice")
    old = store.grant(link)["token"]
    second = store.save("Only with blank paper", "followup", "4", "author")["id"]
    store.stance(link, second, "correct", "blank paper only")
    assert store.read(link, token=old) is None
    result = store.recall("exam rules")
    assert result["stance"]["action"] == "correct"
    assert result["proposer"] == "assistant"
    assert store.recall("unrelated volcanoes") is None
    new = store.grant(link)["token"]
    assert store.preview(link) == store.read(link, token=new)
    with pytest.raises(ValueError, match="Stale"):
        store.stance(link, first, "accept", "practice")
    assert "With notes" not in json.dumps(store.read(link, token=new))
    store.forget("followup")
    assert store.read(link, token=new) is None
    assert store.read(link)["stance"]["action"] == "unknown"
    assert "blank paper" not in json.dumps(store.export())
    store.unlink(link)
    assert store.history("study")[0]["id"] == suggestion
    assert store.recall("Exam rules") is None


def test_entry_excerpt_rechecks_original(store):
    key = "2026-01_x"
    metadata = store.root / "entries" / "2026-01" / (key + ".json")
    raw = store.root / "raw" / (key + ".txt")
    for p in (raw, metadata):
        p.parent.mkdir(parents=True)
    metadata.write_text(json.dumps({"id": key}), encoding="utf-8")
    raw.write_text("clock private tail", encoding="utf-8")
    with pytest.raises(ValueError):
        store.save("invention", "e", "1", entry=key)
    fragment = store.save("clock", "e", "1", entry=key)["id"]
    link = store.link("Clock drift", [fragment], "timing", "hardware")["id"]
    token = store.grant(link)["token"]
    assert "private tail" not in json.dumps(store.read(link, token=token))
    moved = raw.with_suffix(".moved")
    raw.rename(moved)
    assert store.read(link, token=token) is None
    moved.rename(raw)
    assert store.read(link, token=token) is None
    assert store.preview(link)
    token = store.grant(link)["token"]
    raw.write_text("clock changed", encoding="utf-8")
    assert store.read(link, token=token) is None
    assert store.history("e") == []
    raw.unlink()
    assert store.read(link) is None
    assert store.export() == []


@pytest.mark.parametrize("state", ["deleted", "source_unavailable"])
def test_entry_tombstone_and_exact_line_endings(store, state):
    key = "2026-01_a"
    metadata = store.root / "entries" / "2026-01" / (key + ".json")
    raw = store.root / "raw" / (key + ".txt")
    for path in (raw, metadata):
        path.parent.mkdir(parents=True)
    metadata.write_text(json.dumps({"id": key}), encoding="utf-8")
    raw.write_bytes(b"one\r\ntwo")
    expr = store.save("one\r\ntwo", "docs", "a", entry=key)["id"]
    expr = store.save("one\r\ntwo", "docs", "a", kind="quote", entry=key, replaces=expr)["id"]
    assert [row["revision"] for row in store.history("docs")] == [1, 2]
    ref = store.link("A question", [expr], "why", "where")["id"]
    token = store.grant(ref)["token"]
    metadata.write_text(json.dumps({"id": key, "status": state}), encoding="utf-8")
    assert store.read(ref, token=token) is None
    assert store.preview(ref) is None
    with pytest.raises(ValueError):
        store.grant(ref)


def test_two_clients_read_different_views_and_recheck_live_revocation(store):
    first, _, _ = example(store)
    private = store.save("confidential", "private meeting", "1")["id"]
    second = store.link("Exam rules", [private], "private reason", "private condition")["id"]
    processes = []

    def connect(ref):
        env = dict(os.environ, SHEAF_DATA_DIR=str(store.root),
                   SHEAF_THREAD_TOKEN=store.grant(ref)["token"], SHEAF_MCP_TOOLS="all")
        proc = subprocess.Popen([sys.executable, "-m", "sheaf_ai.threads.server"], env=env,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        processes.append(proc)

        def request(method, **params):
            data = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
            proc.stdin.write(json.dumps(data) + "\n")
            proc.stdin.flush()
            reply = json.loads(proc.stdout.readline())
            return reply["result"]

        request("initialize", protocolVersion="2025-06-18", capabilities={},
                clientInfo={"name": "same-client", "version": "1"})
        assert len(request("tools/list")["tools"]) == 2

        def call(tool, **arguments):
            reply = request("tools/call", name="sheaf_thread_" + tool, arguments=arguments)
            return json.loads(reply["content"][0]["text"])

        return call

    try:
        work, personal = connect(first), connect(second)
        assert personal("recall", query="Exam rules")["quote"]["text"] == "confidential"
        assert work("recall", query="Exam rules")["id"] == first
        assert "private" not in json.dumps(work("read", ref=first))
        assert work("read", ref=second) is None
        assert work("read", ref="missing") is None
        assert work("recall", query="confidential") is None
        store.revoke(first)
        assert work("read", ref=first) is None
        store.forget("private meeting")
        assert personal("recall", query="Exam rules") is None
        assert personal("read", ref=second) is None
    finally:
        for proc in processes:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0

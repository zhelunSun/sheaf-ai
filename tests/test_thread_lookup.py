"""Owner lookup, exact evidence, fallback and second-session behavior."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from sheaf_ai.threads import desk
from sheaf_ai.threads.lookup import lookup, capture
from sheaf_ai.threads.store import ThreadStore


QUESTION = desk._DELIVERY
PHRASE = "最慢的那 1%"


@pytest.fixture
def collection(tmp_path):
    desk.seed_collection(tmp_path)
    return ThreadStore(tmp_path)


def test_unlinked_quote_survives_reopen_and_respects_revisions(tmp_path):
    store = ThreadStore(tmp_path)
    text = "纸上写的是「暂不发表」。"
    first = store.save(text, "meeting", "1", speaker="other")
    owner = ThreadStore(tmp_path)
    assert owner.recall(text) is None
    for query in (text, "暂不发表"):
        result = desk._action(owner, False, "lookup", {"query": query, "scope": "personal"})
        quote, = result["matches"]
        assert (quote["text"], quote["speaker"], quote["id"]) == (text, "other", first["id"])
        assert result["suggestion"] is None
    owner.save("改为下周再看", "meeting", "1", speaker="other")
    assert not lookup(owner, text, "personal")["matches"]
    assert lookup(owner, "下周", "personal")["matches"][0]["revision"] == 2
    assert desk._action(owner, False, "init", {})["library"] == str(tmp_path.resolve())
    assert not desk._action(owner, True, "init", {})["library"]


def test_direct_hit_selects_actual_member_and_distinguishes_speakers(tmp_path):
    store = ThreadStore(tmp_path)
    a = store.save("First statement", "dialogue", "A", speaker="assistant")
    b = store.save("This is only a quote", "dialogue", "B", speaker="other")
    store.link("The source?", [a["id"], b["id"]], "reason", "limit")
    result = lookup(store, "ONLY A QUOTE", "personal")
    assert [x["id"] for x in result["matches"]] == [b["id"]]
    store.save("This is only a quote", "other", "C", speaker="author", kind="quote")
    matches = lookup(store, "only a quote", "personal")["matches"]
    assert {x["speaker"] for x in matches} == {"other", "author"}


@pytest.mark.parametrize("mode", ["quote", "link"])
def test_one_shot_expansion_then_default_lookup_and_revocation(collection, mode):
    store = collection
    assert lookup(store, QUESTION, "personal")["suggestion"] is None
    assert not lookup(store, PHRASE, "personal")["matches"]
    result = lookup(store, QUESTION, "all")
    assert not result["matches"] and not result["partial"]
    q = result["suggestion"]["quote"]
    assert q["origin"] == "collection" and PHRASE in q["text"] and "raw_digest" not in q
    assert not store.path.exists()
    receipt = desk._action(store, False, "capture",
                           dict(query=QUESTION, scope="all", id=q["id"], mode=mode))
    assert receipt["quote"]["speaker"] == "unknown" and receipt["quote"]["kind"] == "quote"
    reopened = ThreadStore(store.root)
    match, = lookup(reopened, PHRASE, "personal")["matches"]
    assert match["text"] == q["text"] and match["source"] == q["source"]
    assert not lookup(reopened, "单独保留", "personal")["matches"]
    if mode == "quote":
        assert receipt["saved"] is None
        assert reopened.export() == []
        return
    link = receipt["saved"]["id"]
    assert reopened.read(link, token="ungranted") is None
    assert not lookup(reopened, QUESTION, "all")["suggestion"]
    assert reopened.read(link)["stance"]["action"] == "unknown"
    token = reopened.grant(link)["token"]
    assert reopened.read(link, token=token)["quotes"][0]["text"] == match["text"]
    reopened.revoke(link)
    assert reopened.read(link, token=token) is None
    reopened.unlink(link)
    assert lookup(reopened, PHRASE, "personal")["matches"] == [match]


def test_dismiss_applies_to_suggestion_not_direct_match_or_another_scope(collection):
    store = collection
    article = lookup(store, PHRASE, "all")["matches"][0]
    selected = capture(store, PHRASE, "all", article["id"], "quote")["quote"]
    ref = selected["id"]
    assert lookup(store, QUESTION, "personal")["suggestion"]["quote"]["id"] == ref
    capture(store, QUESTION, "personal", ref, "dismiss")
    assert lookup(store, PHRASE, "personal")["matches"]
    assert lookup(store, QUESTION, "all")["suggestion"] is None
    capture(store, QUESTION, "personal", ref, "restore")
    assert lookup(store, QUESTION, "personal")["suggestion"]


def test_no_fallback_to_global_index_or_generated_summaries(collection, isolated_data_dir):
    other = ThreadStore(isolated_data_dir)
    assert not lookup(other, PHRASE, "all")["matches"]
    assert not lookup(collection, "网页性能复盘", "all")["matches"]
    with (collection.root / "index.jsonl").open("a", encoding="utf-8") as f:
        f.write('bad row\n{"id":"../outside"}\n{"id":"not-found","summary":"private tail"}\n')
    result = lookup(collection, PHRASE, "all")
    assert result["matches"] and result["partial"]
    assert not lookup(collection, "private tail", "all")["matches"]
    assert not lookup(collection, PHRASE, "personal")["partial"]


@pytest.mark.parametrize("change", ["raw", "title", "deleted", "unavailable", "pending"])
def test_changed_source_between_display_and_capture_fails_closed(collection, change):
    store = collection
    q = lookup(store, QUESTION, "all")["suggestion"]["quote"]
    metadata, = (store.root / "entries").glob("*/*.json")
    if change == "raw":
        raw, = (store.root / "raw").glob("*.txt")
        raw.write_bytes(raw.read_bytes() + b"\nnew")
    elif change == "pending":
        (store.root / ".entry-storage.pending.json").write_text("{}")
    else:
        record = json.loads(metadata.read_text(encoding="utf-8"))
        record.update({"title": "renamed"} if change == "title" else
                      {"status": "deleted" if change == "deleted" else "source_unavailable"})
        metadata.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(LookupError):
        desk._action(store, False, "capture",
                     dict(query=QUESTION, scope="all", id=q["id"], mode="link"))
    assert not store.export() and not store.history(q["source"])
    if change not in ("raw", "title"):
        assert not lookup(store, PHRASE, "all")["matches"]


def test_only_current_selection_is_accepted_and_two_clicks_do_not_duplicate(collection):
    store = collection
    q = lookup(store, QUESTION, "all")["suggestion"]["quote"]
    action = dict(query=QUESTION, scope="all", id=q["id"], mode="link")
    with pytest.raises(ValueError):
        desk._action(store, False, "capture", dict(action, text="forged quote"))
    for data in (dict(action, id="foreign"), dict(action, scope="personal"),
                 dict(action, query=QUESTION + "changed")):
        with pytest.raises(LookupError):
            desk._action(store, False, "capture", data)

    def click(_):
        try:
            return desk._action(ThreadStore(store.root), False, "capture", action)["saved"]["id"]
        except LookupError:
            return None  # second click saw a selection that was already consumed

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = set(pool.map(click, range(2)))
    link, = store.export()
    assert ids - {None} == {link["id"]}
    assert len(store.history(q["source"])) == 1


def test_verbatim_multiline_and_partial_results(collection):
    raw, = (collection.root / "raw").glob("*.txt")
    raw.write_bytes("前一行\r\n特殊符号 <X> ☀\r\n私人尾注".encode())
    selection = "前一行\n特殊符号"
    q, = lookup(collection, selection, "all")["matches"]
    assert q["text"] == "前一行\r\n特殊符号"
    capture(collection, selection, "all", q["id"], "quote")
    assert lookup(collection, "特殊符号", "personal")["matches"]
    raw.unlink()
    result = lookup(collection, "特殊符号", "personal")
    assert result["partial"] and not result["matches"]


def test_direct_results_override_analogy_and_respect_budget(collection):
    for i in range(8):
        collection.save(QUESTION + f" {i}", "notes", str(i))
    result = lookup(collection, QUESTION, "all")
    assert len(result["matches"]) == 5 and result["suggestion"] is None
    assert result["matches"][0]["message"] == "7"


@pytest.mark.parametrize(("fail_at", "query"), [(2, PHRASE), (3, "单独保留")])
def test_source_lost_during_scan_never_resurrects_grant(collection, monkeypatch, fail_at, query):
    q = lookup(collection, QUESTION, "all")["suggestion"]["quote"]
    ref = capture(collection, QUESTION, "all", q["id"], "link")["saved"]["id"]
    token = collection.grant(ref)["token"]
    metadata, = (collection.root / "entries").glob("*/*.json")
    original = metadata.read_bytes()
    read = collection._document
    calls = 0

    def unavailable(entry):
        nonlocal calls
        calls += 1
        if calls == fail_at:
            metadata.write_text(json.dumps({"id": entry, "status": "deleted"}), encoding="utf-8")
            try:
                return read(entry)
            finally:
                metadata.write_bytes(original)
        return read(entry)

    monkeypatch.setattr(collection, "_document", unavailable)
    result = lookup(collection, query, "all")
    assert result["partial"] and not result["matches"]
    assert collection.read(ref, token=token) is None


def test_punctuation_is_part_of_the_literal_query(tmp_path):
    store = ThreadStore(tmp_path)
    store.save("The planet is blue.", "book", "one")
    assert not lookup(store, ".NET", "personal")["matches"]
    store.save("The .NET guide", "book", "two")
    assert lookup(store, ".NET", "personal")["matches"][0]["message"] == "two"


def test_adjacent_correction_suppresses_suggestion_but_keeps_literal_lookup(collection):
    raw, = (collection.root / "raw").glob("*.txt")
    raw.write_bytes(raw.read_bytes() + "\n这条说法有误，数据已撤回。".encode())
    assert lookup(collection, QUESTION, "all")["suggestion"] is None
    q, = lookup(collection, PHRASE, "all")["matches"]
    capture(collection, PHRASE, "all", q["id"], "quote")
    assert lookup(collection, PHRASE, "personal")["matches"]
    assert lookup(collection, QUESTION, "personal")["suggestion"] is None


def test_multiple_matches_in_one_entry_keep_original_offset(collection):
    raw, = (collection.root / "raw").glob("*.txt")
    raw.write_bytes(b"    test alpha\r\n    test beta")
    first, second = lookup(collection, "test", "all")["matches"]
    assert first["message"] == "原文节选 · 第 5 字起"
    capture(collection, "test", "all", first["id"], "quote")
    match, remaining = lookup(collection, "test", "all")["matches"]
    assert match["origin"] == "personal" and remaining == second
    capture(collection, "test", "all", remaining["id"], "quote")
    assert len(lookup(collection, "test", "personal")["matches"]) == 2


def test_long_passage_keeps_separate_hits(collection):
    raw, = (collection.root / "raw").glob("*.txt")
    raw.write_bytes(b"beacon A" + b"x" * 1000 + b"beacon B")
    a, b = lookup(collection, "beacon", "all")["matches"]
    assert "beacon A" in a["text"] and "beacon B" in b["text"]


@pytest.mark.parametrize("repeat", [False, True])
def test_denial_or_ambiguous_occurrence_is_not_a_reliable_analogy(collection, repeat):
    raw, = (collection.root / "raw").glob("*.txt")
    line = raw.read_text(encoding="utf-8").splitlines()[0]
    prefix = line + "\n" + "背景。" * 105 + "\n" if repeat else ""
    raw.write_bytes((prefix + line + "\n其实最慢的用户没有变慢。").encode())
    assert lookup(collection, QUESTION, "all")["suggestion"] is None
    selected = lookup(collection, PHRASE, "all")["matches"][-1]
    capture(collection, PHRASE, "all", selected["id"], "quote")
    assert lookup(collection, QUESTION, "personal")["suggestion"] is None

"""Owner capture uses a private, current, source-verified excerpt or saves nothing."""
from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from sheaf_ai.threads.store import ThreadStore, _collection_source


QUESTION = "快递平均时间和最慢的订单一起变快吗？"
REASON = {"reason": "平均值可能隐藏少数极端等待。", "limitation": "网页耗时不能证明配送情况。"}
FIRST = "网页平均加载更快。\r\n最慢的 1% 反而更慢。"
SECOND = "下次要分开看。"
SOURCE = "收藏 [2026-01_abc] 复盘"


@pytest.fixture
def store(tmp_path):
    return ThreadStore(tmp_path / "测试 库")


def article(store, entry="2026-01_abc", title="  复盘  "):
    meta = store.root / "entries" / entry[:7] / f"{entry}.json"
    raw = store.root / "raw" / f"{entry}.txt"
    for p in (meta, raw):
        p.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"id": entry, "title": title}), encoding="utf-8")
    raw.write_bytes(f"{FIRST}\n\n{SECOND}".encode("utf-8"))
    body, digest, source = store._document(entry)
    assert store._raw(entry) == (body, digest)
    return ({"origin": "collection", "entry": entry, "source": source,
             "raw_digest": digest, "text": FIRST}, meta, raw)


def test_capture_only_then_link_and_unlink_without_duplicate_or_grant(store):
    original, _, _ = article(store)
    clip = store.capture(original, query=QUESTION)
    assert clip["saved"] is None and not store.export()
    q = clip["quote"]
    assert original["source"] == "复盘" and q["source"] == SOURCE and q["text"] == FIRST
    assert q["speaker"] == "unknown" and q["kind"] == "quote" and q["at"] is None
    assert "raw_digest" not in q
    result = ThreadStore(store.root).capture(original, query=QUESTION, suggestion=REASON)
    link = result["saved"]
    assert link["quote"] == q == result["quote"]
    assert link["stance"] == {"action": "unknown"}
    assert link["question"] == QUESTION and link["reason"] == REASON["reason"]
    assert link["proposer"] == "assistant"
    assert store.read(link["id"], token="no-grant") is None
    with store._db() as db:
        assert db.execute("SELECT count(*) FROM grants").fetchone()[0] == 0
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
    store.unlink(link["id"])
    assert not store.export()
    assert [r["id"] for r in store.history(SOURCE)] == [q["id"]]


def test_repeated_and_overlapping_owner_actions_do_not_revise_another_excerpt(store):
    original, _, _ = article(store)
    another, _, _ = article(store, entry="2026-01_other")

    def select(_):
        return ThreadStore(store.root).capture(original, query=QUESTION, suggestion=REASON)

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(select, range(8)))
    assert all(r == results[0] for r in results)
    link = results[0]["saved"]["id"]
    token = store.grant(link)["token"]
    store.capture(dict(original, text=SECOND), query=QUESTION)
    store.capture(another, query=QUESTION)
    rows = store.history(SOURCE) + store.history(_collection_source(another["entry"], "复盘"))
    assert len(rows) == len({r["message"] for r in rows}) == 3
    assert all(r["revision"] == 1 and r["current"] for r in rows)
    assert len(store.export()) == 1
    view = store.read(link, token=token)
    assert view["quotes"] == [results[0]["quote"]]
    assert SECOND not in json.dumps(view, ensure_ascii=False)


def test_failed_readback_leaves_neither_excerpt_nor_link(store, monkeypatch):
    original, _, _ = article(store)
    monkeypatch.setattr(store, "_view", lambda *args: None)
    with pytest.raises(ValueError, match="Selection changed"):
        store.capture(original, query=QUESTION, suggestion=REASON)
    assert not store.history(SOURCE)
    with store._db() as db:
        assert db.execute("SELECT count(*) FROM links").fetchone()[0] == 0
    assert store.capture(original, query=QUESTION)["quote"]["text"] == FIRST


@pytest.mark.parametrize("change", ["text", "source", "title", "digest", "deleted", "pending"])
def test_capture_rechecks_passage_and_current_document(store, change):
    quote, meta, raw = article(store, title=None)
    assert quote["source"] == quote["entry"]
    if change == "text":
        quote["text"] = FIRST.replace("\r\n", "\n")
    elif change == "source":
        quote["source"] = "different title"
    elif change == "title":
        meta.write_text(json.dumps({"id": quote["entry"], "title": "renamed"}), encoding="utf-8")
    elif change == "digest":
        raw.write_bytes((FIRST + " changed tail").encode("utf-8"))
    elif change == "deleted":
        meta.write_text(json.dumps({"id": quote["entry"], "status": "deleted"}), encoding="utf-8")
    else:
        (store.root / ".entry-storage.pending.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        store.capture(quote, query=QUESTION, suggestion=REASON)
    with store._db() as db:
        assert db.execute("SELECT count(*) FROM expressions").fetchone()[0] == 0
    assert store.export() == []


@pytest.mark.parametrize("operation", ["collection", "personal", "hide", "link", "grant"])
def test_failure_rolls_back_write_but_does_not_restore_stale_grant(store, operation):
    quote, _, raw = article(store)
    saved = store.capture(quote, query=QUESTION, suggestion=REASON)["saved"]
    personal = dict(saved["quote"], origin="personal")
    token = store.grant(saved["id"])["token"]
    moved = raw.with_suffix(".aside")
    raw.rename(moved)
    with pytest.raises(ValueError):
        if operation == "collection":
            store.capture(quote, query="other", suggestion=REASON)
        elif operation == "personal":
            store.capture(personal, query="other", suggestion=REASON)
        elif operation == "hide":
            store.hide_suggestion("other", personal["id"])
        elif operation == "link":
            store.link("other", [personal["id"]], "reason", "limit")
        else:
            store.grant(saved["id"])
    moved.rename(raw)
    assert store.read(saved["id"], token=token) is None
    assert store.preview(saved["id"])
    with store._db() as db:
        assert db.execute("SELECT count(*) FROM links").fetchone()[0] == 1


def test_superseded_or_dismissed_personal_selection_cannot_create_another_link(store):
    ref = store.save("我的原话", "随手记", "x", "author")["id"]
    quote = {"origin": "personal", "id": ref}
    assert store.hide_suggestion(QUESTION, ref) == {"ok": True}
    with store._db() as db:
        assert ref in store._excluded(db, QUESTION.rstrip("？"))
        assert ref not in store._excluded(db, "another")
    with pytest.raises(ValueError):
        store.capture(quote, query=QUESTION, suggestion=REASON)
    assert store.capture(quote, query=QUESTION)["quote"]["text"] == "我的原话"
    assert store.hide_suggestion(QUESTION, ref, restore=True) == {"ok": True}
    kept = store.capture(quote, query=QUESTION, suggestion=REASON)["saved"]
    store.withdraw(kept["id"])
    for question in (QUESTION, "another"):
        with pytest.raises(ValueError):
            store.capture(quote, query=question, suggestion=REASON)
    assert len(store.export()) == 1
    store.save("修订", "随手记", "x", "author")
    with pytest.raises(ValueError):
        store.capture(quote, query=QUESTION)
    with pytest.raises(ValueError):
        store.hide_suggestion(QUESTION, ref, restore=True)


def test_no_following_redirected_raw_directory(store):
    quote, _, raw = article(store)
    external = store.root.parent / "external"
    raw.parent.rename(external)
    try:
        raw.parent.symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip("Creating directory symlinks is not enabled")
    with pytest.raises(ValueError):
        store._document(quote["entry"])


def test_title_change_retires_only_the_title_bound_capture(store):
    quote, meta, _ = article(store)
    title = meta.read_bytes()
    manual = store.save(FIRST, "My reading log", "1", kind="quote", entry=quote["entry"])
    ref = store.link("My manual label", [manual["id"]], "source", "limit")["id"]
    retained = store.grant(ref)["token"]
    saved = store.capture(quote, query=QUESTION, suggestion=REASON)["saved"]
    token = store.grant(saved["id"])["token"]
    meta.write_text(json.dumps({"id": quote["entry"], "title": "updated"}), encoding="utf-8")
    assert store.history(SOURCE) == []
    assert store.read(ref, token=retained)
    meta.write_bytes(title)
    assert store.read(saved["id"], token=token) is None
    assert store.read(ref, token=retained)


def test_disappearance_during_readback_reverts_new_writes_and_revokes_existing_grant(
    store, monkeypatch,
):
    quote, _, raw = article(store)
    first = store.capture(quote, query=QUESTION, suggestion=REASON)["saved"]
    token = store.grant(first["id"])["token"]
    moved = raw.with_suffix(".aside")
    view = store._view

    def disappear(*args):
        raw.rename(moved)
        return view(*args)

    with monkeypatch.context() as patch:
        patch.setattr(store, "_view", disappear)
        with pytest.raises(ValueError, match="Selection changed"):
            store.capture(dict(quote, text=SECOND), query="second", suggestion=REASON)
    moved.rename(raw)
    assert store.read(first["id"], token=token) is None
    assert len(store.export()) == 1
    assert [row["text"] for row in store.history(SOURCE)] == [FIRST]


def test_forget_isolates_same_named_entries_and_personal_notes(store):
    title = "随手记"
    note = store.save("自己的一句话。", title, "1", speaker="author")
    left, _, _ = article(store, entry="2026-01_left", title=title)
    right, _, _ = article(store, entry="2026-01_right", title=title)
    first = store.capture(left, query=QUESTION, suggestion=REASON)
    second = store.capture(right, query=QUESTION, suggestion=REASON)
    first_id, second_id = first["saved"]["id"], second["saved"]["id"]
    first_token = store.grant(first_id)["token"]
    second_token = store.grant(second_id)["token"]
    assert first["quote"]["source"] == "收藏 [2026-01_left] 随手记"
    assert second["quote"]["source"] == "收藏 [2026-01_right] 随手记"

    assert store.forget(first["quote"]["source"]) == {"removed": 1}
    assert store.read(first_id, token=first_token) is None
    assert store.read(second_id, token=second_token)
    assert [q["id"] for q in store.history(title)] == [note["id"]]
    assert store.forget(title) == {"removed": 1}
    assert store.read(second_id, token=second_token)
    assert store.capture(right, query=QUESTION, suggestion=REASON) == second

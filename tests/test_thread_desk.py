"""Owner-only discovery, including the boundaries of the local browser adapter."""
import http.client
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from sheaf_ai.threads.desk import _EXAMPLES, _action, local_server, seed
from sheaf_ai.threads.store import ThreadStore


def test_decision_is_scoped_and_never_infers_consent(tmp_path):
    store = ThreadStore(tmp_path)
    seed(store)
    question = _EXAMPLES[0][0]
    candidate = store.discover(question)
    quote = candidate["quote"]
    assert store.export() == []
    assert store.recall(question) is None
    store.decide(question, quote["id"], "dismiss")
    assert store.discover(question.rstrip("？") + ".") is None
    assert store.history(quote["source"])[0]["text"] == quote["text"]
    assert store.discover("撤掉提示之后可以独立操作吗？")["quote"] == quote
    store.decide(question, quote["id"], "restore")
    with ThreadPoolExecutor(max_workers=2) as executor:
        choices = list(executor.map(lambda _: store.decide(question, quote["id"], "keep"), range(2)))
    assert choices.count(None) == 1
    link, = store.export()
    assert link["proposer"] == "assistant"
    assert link["stance"] == {"action": "unknown"}
    assert store.read(link["id"], token="anyone") is None
    assert store.recall(question)["quote"] == quote
    assert store.discover(question) is None
    store.withdraw(link["id"])
    assert store.discover("撤掉提示之后可以独立操作吗？") is None


def test_keep_reads_exact_selected_link_even_when_question_already_has_an_answer(tmp_path, monkeypatch):
    store = ThreadStore(tmp_path)
    seed(store)
    question = _EXAMPLES[0][0]
    existing = store.save("Unrelated decision", "review", "1")
    store.link(question, [existing["id"]], "unrelated", "scope")
    choice = store.discover(question)["quote"]
    # Another owner action can arrive between commit and the HTTP response.
    decide = store.decide

    def interleaved(*args, **kwargs):
        decision = decide(*args, **kwargs)
        store.link(question, [existing["id"]], "other explanation", "other scope")
        return decision

    monkeypatch.setattr(store, "decide", interleaved)
    result = _action(store, True, "keep", {"query": question, "id": choice["id"]})
    assert result["ok"] and result["saved"]["id"] == result["id"]
    assert result["saved"]["quote"] == choice
    assert result["saved"]["stance"] == {"action": "unknown"}
    assert "changes" not in result["saved"]


def test_keep_rolls_back_when_source_disappears_during_readback(tmp_path, monkeypatch):
    store = ThreadStore(tmp_path)
    seed(store)
    question = _EXAMPLES[0][0]
    choice = store.discover(question)["quote"]
    with monkeypatch.context() as patch:
        patch.setattr(store, "_view", lambda *args: None)
        with pytest.raises(ValueError, match="Selection changed"):
            _action(store, True, "keep", {"query": question, "id": choice["id"]})
    assert store.export() == []
    assert store.discover(question)["quote"] == choice


def test_stale_suggestion_does_not_persist(tmp_path):
    store = ThreadStore(tmp_path)
    seed(store)
    query, source, _ = _EXAMPLES[1]
    quote = store.discover(query)["quote"]
    store.save("重新计算后撤销了这个观察。", source, quote["message"], "author")
    assert store.decide(query, quote["id"], "keep") is None
    assert store.discover(query) is None
    assert store.export() == []


def test_loopback_api_is_private_and_cannot_edit_an_existing_note(tmp_path):
    store = ThreadStore(tmp_path)
    with local_server(store, demo=False) as (server, url):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin, key = url.split("/#")

        def post(action, data, status, **headers):
            h = {"Content-Type": "application/json", "Origin": origin, "X-Sheaf-Key": key}
            conn = http.client.HTTPConnection(*server.server_address, timeout=5)
            try:
                conn.request("POST", "/api/" + action, json.dumps(data), {**h, **headers})
                reply = conn.getresponse()
                assert reply.status == status
                assert reply.getheader("Cache-Control") == "no-store"
                return json.loads(reply.read())
            finally:
                conn.close()

        try:
            data = {"text": "walnut desk checklist", "message": "a"*32}
            for bad in ({"Origin": "null"}, {"Origin": "http://elsewhere.invalid"},
                        {"Host": "outside.invalid"}, {"X-Sheaf-Key": ""}, {"Content-Type": "text/plain"}):
                post("save", data, 403, **bad)
            post("grant", {}, 400)
            assert not store.path.exists()
            post("save", data, 200)
            post("save", data, 200)
            assert len(store.history("随手记")) == 1
            post("save", dict(data, text="unexpected change"), 400)
            store.save(data["text"], "随手记", data["message"], "author", "quote")
            post("save", data, 400)
            match = post("discover", {"query": "walnut desk"}, 200)["result"]
            assert match["quote"]["kind"] == "quote"
            store.forget("随手记")
            post("keep", {"query": match["query"], "id": match["quote"]["id"]}, 409)
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.mark.parametrize("text", ["我并不依赖提示，可以独立完成。", "前提并未改变，依然适用。"])
def test_discover_honors_explicit_denials(tmp_path, text):
    store = ThreadStore(tmp_path)
    store.save(text, "check", "1")
    for query, _, _ in _EXAMPLES:
        assert store.discover(query) is None

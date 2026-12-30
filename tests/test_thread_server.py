"""Process-level checks for the restricted endpoint, independent of the owner's CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


def _rpc(method, **params):
    return {"jsonrpc": "2.0", "method": method, "params": params}


def _run(tmp_path, *requests, token=None, directory=True, stub=False):
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]),
               SHEAF_MCP_TOOLS="all", SHEAF_LOAD_DOTENV="1")
    for key in ("SHEAF_DATA_DIR", "SHEAF_THREAD_TOKEN"):
        env.pop(key, None)
    if directory:
        env["SHEAF_DATA_DIR"] = str(tmp_path / "data")
    if token is not None:
        env["SHEAF_THREAD_TOKEN"] = token
    (tmp_path / ".env").write_text("SHEAF_THREAD_TOKEN=owner-secret\nSHEAF_DATA_DIR=.\n")
    args = ["-m", "sheaf_ai.threads.server"]
    if stub:
        args = ["-c", """
import runpy, sys, types
class ThreadStore:
    def __init__(self, path):
        assert path.name == "data"
    def recall(self, query, *, token):
        return {"query": query} if token == "session-token" else None
    def read(self, ref, *, token):
        if ref == "broken":
            raise RuntimeError("owner-secret")
        return {"ref": ref} if token == "session-token" else None
sys.modules["sheaf_ai.threads.store"] = types.SimpleNamespace(ThreadStore=ThreadStore)
runpy.run_module("sheaf_ai.threads.server", run_name="__main__")
assert not {"sheaf_ai.config", "sheaf_ai.mcp", "numpy", "openai"} & sys.modules.keys()
"""]
    lines = [
        json.dumps(dict(_rpc("initialize", clientInfo={"name": "owner"}), id="hello")),
        json.dumps(_rpc("notifications/initialized")),
    ]
    for n, req in enumerate(requests, 1):
        lines.append(json.dumps(dict(req, id=n), ensure_ascii=False) if isinstance(req, dict) else req)
    run = subprocess.run(
        [sys.executable, *args], cwd=tmp_path, env=env, input="\n".join(lines) + "\n",
        encoding="utf-8", capture_output=True, check=True, timeout=15,
    )
    assert "owner-secret" not in run.stdout + run.stderr
    assert "session-token" not in run.stdout + run.stderr
    hello, *replies = [json.loads(line) for line in run.stdout.splitlines()]
    assert hello["id"] == "hello"
    assert hello["result"]["capabilities"] == {"tools": {}}
    assert len(replies) == len(requests)
    return replies


def _payload(reply):
    return json.loads(reply["result"]["content"][0]["text"])


def test_restricted_surface_rejects_other_routes(tmp_path):
    catalog, *errors = _run(
        tmp_path, _rpc("tools/list"),
        _rpc("resources/list"), _rpc("resources/read", uri="sheaf://stats"),
        _rpc("resources/read", uri="sheaf://entries/private/raw"),
        _rpc("tools/call", name="sheaf_collect", arguments={"text": "private"}),
        _rpc("tools/call", name="sheaf_stats", arguments={}),
        _rpc("tools/call", name="sheaf_thread_recall", arguments={"query": "q", "token": "owner-secret"}),
        _rpc("tools/call", name="sheaf_thread_read", arguments={"ref": "private"}, owner=True),
        _rpc("tools/call", name="sheaf_thread_read", arguments={"ref": None}),
        _rpc("tools/call", name="sheaf_thread_recall", arguments={"query": "  "}),
        token="session-token",
    )
    assert {tool["name"] for tool in catalog["result"]["tools"]} == {
        "sheaf_thread_recall", "sheaf_thread_read",
    }
    assert all(reply["error"]["code"] in (-32601, -32602) for reply in errors)


@pytest.mark.parametrize("token,directory", [(None, True), (" ", True), ("session-token", False)])
def test_missing_configuration_never_calls_owner_path(tmp_path, token, directory):
    replies = _run(
        tmp_path,
        _rpc("tools/call", name="sheaf_thread_recall", arguments={"query": "q"}),
        _rpc("tools/call", name="sheaf_thread_read", arguments={"ref": "known"}),
        token=token, directory=directory,
    )
    assert [_payload(reply) for reply in replies] == [None, None]
    assert not list((tmp_path / "data").glob("*.sqlite3"))


def test_session_token_only_and_errors_redacted(tmp_path):
    malformed, recall, failed, read = _run(
        tmp_path, "{",
        _rpc("tools/call", name="sheaf_thread_recall", arguments={"query": "为什么"},
             _meta={"token": "owner-secret"}),
        _rpc("tools/call", name="sheaf_thread_read", arguments={"ref": "broken"}),
        _rpc("tools/call", name="sheaf_thread_read", arguments={"ref": "allowed"}),
        token="session-token", stub=True,
    )
    assert malformed["error"]["code"] == -32700
    assert _payload(recall) == {"query": "为什么"}
    assert failed["id"] == 3 and failed["error"]["code"] == -32603
    assert _payload(read) == {"ref": "allowed"}

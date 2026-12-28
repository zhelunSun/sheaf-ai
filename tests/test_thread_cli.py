"""Owner CLI integration, always using the isolated collection fixture."""
import json
import os
import subprocess
import sys

import pytest

from sheaf_ai import cli


def test_save_multiline_stdin_offline(isolated_data_dir):
    # The excerpt can start with option syntax or contain non-ASCII and line breaks.
    excerpt = "--debug 练习动作\r\n先慢下来。\n"
    command = [
        sys.executable, "-m", "sheaf_ai.cli", "thread", "save",
        "--source", "practice", "--message", "turn1", "--speaker", "author",
    ]
    env = dict(os.environ, SHEAF_LOAD_DOTENV="0", SHEAF_DATA_DIR=str(isolated_data_dir))
    saved = subprocess.run(
        command, input=excerpt.encode("utf-8"), env=env, capture_output=True,
        check=True, timeout=30,
    )
    history = subprocess.run(
        [sys.executable, "-m", "sheaf_ai.cli", "thread", "history", "practice", "--message", "turn1"],
        env=env, capture_output=True, check=True, timeout=30,
    )
    records = json.loads(history.stdout)
    assert records[0]["id"] == json.loads(saved.stdout)["id"]
    assert records[0]["text"] == excerpt
    assert (isolated_data_dir / "index.jsonl").read_bytes() == b""


def test_owner_can_correct_and_remove_a_connection(monkeypatch, capsys):
    def run(*args):
        monkeypatch.setattr(sys, "argv", ["sheaf", "thread", *args])
        cli._run()
        return json.loads(capsys.readouterr().out)

    proposal = run(
        "save", "--source", "review", "--message", "1", "--speaker", "assistant",
        "--kind", "proposal", "--text", "Retry all failed uploads.",
    )
    episode = run(
        "save", "--source", "deployment", "--message", "2",
        "--text", "Replaying a request created two copies.",
    )
    link = run(
        "link", "--question", "Which uploads to retry?", "--refs", proposal["id"], episode["id"],
        "--reason", "An interrupted upload could have succeeded.",
        "--limit", "Only applies to writes.",
    )["id"]
    decision = run(
        "save", "--source", "review", "--message", "3", "--speaker", "author",
        "--text", "Retry only idempotent writes.",
    )["id"]
    run("stance", link, "--action", "correct", "--evidence", decision, "--scope", "idempotent writes")
    stance = run("read", link)["stance"]
    assert stance["action"] == "correct"
    assert stance["scope"] == "idempotent writes"
    assert stance["evidence"]["id"] == decision
    token = run("grant", link)["token"]
    assert token and token not in json.dumps(run("export"))
    assert run("revoke", link)["revoked"] == 1
    run("withdraw", link)
    assert run("read", link)["stance"]["action"] == "withdraw"
    run("unlink", link)
    assert run("recall", "Which uploads to retry?") is None
    assert run("history", "deployment")[0]["id"] == episode["id"]
    run("forget", "deployment")
    assert run("history", "deployment") == []


def test_cli_rejects_stance_without_explicit_evidence():
    with pytest.raises(SystemExit) as error:
        cli.build_parser().parse_args(["thread", "stance", "ref", "--action", "accept", "--scope", "all"])
    assert error.value.code == 2

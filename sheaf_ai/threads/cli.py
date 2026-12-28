"""Owner-only CLI for local idea threads."""
from __future__ import annotations

import argparse
import json
import sys

from sheaf_ai import config


def add_thread_parser(parser: argparse.ArgumentParser) -> None:
    parser.description = "Local owner commands. Output is JSON. Keep grant tokens private."
    commands = parser.add_subparsers(dest="thread_command", required=True)
    save = commands.add_parser("save", help="Save selected text offline, without model processing")
    save.add_argument("--source", required=True, help="Stable identifier for this discussion or document")
    save.add_argument("--message", required=True, help="Stable message key within the source")
    save.add_argument("--text", default="-", help="Literal excerpt or - for UTF-8 stdin (default)")
    save.add_argument("--speaker", choices=("author", "assistant", "other", "unknown"), default="unknown")
    save.add_argument("--kind", choices=("note", "proposal", "quote", "question"), default="note")
    save.add_argument("--at", help="Original date and time with UTC offset")
    save.add_argument("--entry", help="Existing Entry ID for checking this exact excerpt")
    save.add_argument("--replaces", help="Expected current expression ID for intentional edits or reverts")

    history = commands.add_parser("history", help="Trace expressions and revisions by source")
    history.add_argument("source")
    history.add_argument("--message", help="Limit to a single message")

    link = commands.add_parser("link", help="Connect selected expressions around one question")
    link.add_argument("--question", required=True)
    link.add_argument("--refs", required=True, nargs="+", help="Expression IDs returned by save")
    link.add_argument("--reason", required=True, help="Why these expressions might be related")
    link.add_argument("--limit", required=True, help="Where the connection could break down")
    link.add_argument("--proposer", choices=("assistant", "author"), default="assistant")

    stance = commands.add_parser("stance", help="Record an explicit author judgment with its evidence")
    stance.add_argument("ref", help="Link ID")
    stance.add_argument("--evidence", required=True, help="ID of an author expression of kind note")
    stance.add_argument("--action", required=True, choices=("accept", "correct", "withdraw"))
    stance.add_argument("--scope", required=True, help="Which part of the judgment applies")

    recall = commands.add_parser("recall", help="Find at most one related idea")
    recall.add_argument("query")
    discover = commands.add_parser("discover", help="Suggest one possible connection from local excerpts")
    discover.add_argument("query")
    for action, desc in (("keep", "Save a suggestion as a private link"),
                         ("dismiss", "Hide this excerpt for this question"),
                         ("restore", "Undo a dismissal")):
        choice = commands.add_parser(action, help=desc)
        choice.add_argument("query")
        choice.add_argument("expression", help="The quote ID returned by discover")
    desk = commands.add_parser("desk", help="Open a local idea desk with disposable examples")
    desk.add_argument("--library", action="store_true", help="Use the owner's persistent thread store")
    desk.add_argument("--no-browser", action="store_true", help="Print the local URL without opening it")
    for name, help_text in (
        ("read", "Inspect one connection and its sources"),
        ("preview", "Show exactly what the next grant will expose, including current evidence"),
        ("withdraw", "Clear the current author endorsement"),
        ("unlink", "Remove a connection and keep its source text"),
        ("grant", "Issue a private read token for the connection and selected excerpts"),
        ("revoke", "Invalidate all tokens for this connection"),
    ):
        commands.add_parser(name, help=help_text).add_argument("ref", help="Link ID")
    forget = commands.add_parser("forget", help="Delete a source from the local thread store")
    forget.add_argument("source")
    commands.add_parser("export", help="Export current connections and judgments as JSON")


def _excerpt(text: str) -> str:
    if text != "-":
        return text
    # Read bytes on Windows to preserve original line endings and avoid the ANSI code page.
    stream = getattr(sys.stdin, "buffer", None)
    return stream.read().decode("utf-8") if stream is not None else sys.stdin.read()


def run_thread(args: argparse.Namespace) -> None:
    from .store import ThreadStore

    store = ThreadStore(config.DATA_DIR)
    command = args.thread_command
    if command == "desk":
        from .desk import serve
        serve(store, demo=not args.library, browser=not args.no_browser)
        return
    if command == "save":
        result = store.save(
            text=_excerpt(args.text), source=args.source, message=args.message,
            speaker=args.speaker, kind=args.kind, at=args.at, entry=args.entry, replaces=args.replaces,
        )
    elif command == "link":
        result = store.link(
            question=args.question, refs=args.refs, reason=args.reason,
            limit=args.limit, proposer=args.proposer,
        )
    elif command == "stance":
        result = store.stance(
            ref=args.ref, evidence=args.evidence, action=args.action, scope=args.scope,
        )
    elif command == "recall":
        result = store.recall(query=args.query)
    elif command == "discover":
        result = store.discover(args.query)
    elif command in ("keep", "dismiss", "restore"):
        result = store.decide(args.query, args.expression, command)
        if result is None:
            raise ValueError("Suggestion changed. Run discover again.")
    elif command == "history":
        result = store.history(source=args.source, message=args.message)
    elif command == "forget":
        result = store.forget(source=args.source)
    elif command == "export":
        result = store.export()
    else:
        by_ref = {
            "read": store.read,
            "preview": store.preview,
            "withdraw": store.withdraw,
            "unlink": store.unlink,
            "grant": store.grant,
            "revoke": store.revoke,
        }
        result = by_ref[command](ref=args.ref)
    print(json.dumps(result, ensure_ascii=False, indent=2))

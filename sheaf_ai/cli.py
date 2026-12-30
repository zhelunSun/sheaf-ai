"""Sheaf CLI — unified entry point with subcommands + backward-compatible flags."""
from __future__ import annotations
import os
import sys
import json
import argparse
from pathlib import Path
from typing import NoReturn

from sheaf_ai.config import fix_windows_encoding, VERSION
from sheaf_ai.threads.cli import add_thread_parser, run_thread
from sheaf_ai.exceptions import (
    SheafError, NetworkError as NetErr, NetworkTimeoutError,
    JSRenderingRequiredError, ConfigError, StorageError,
    get_exit_code, get_exit_code_from_key,
)
from sheaf_ai.display import (
    show_recent, show_stats, show_search, show_weekly,
    show_tags, show_trends, show_urgent,
)

# Legacy --flag → subcommand translation
_FLAG_MAP = {
    "--search": "search", "-s": "search", "--stats": "stats",
    "--weekly": "weekly", "--insights": "insights", "--tags": "tags",
    "--trends": "trends", "--urgent": "urgent", "--reclassify": "reclassify",
    "--mcp": "mcp", "--init": "init",
}

# Human-readable labels for doctor check names
_DOCTOR_LABELS: dict[str, str] = {
    "data_dir": "Data dir",
    "index": "Index",
    "entries": "Entries",
    "api_key": "API key",
    "llm_client": "LLM client",
    "playwright": "Playwright",
    "python": "Python",
    "sheaf_version": "Sheaf",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sheaf",
        description="Sheaf — Agent-Native Personal Knowledge Layer",
        epilog="Quick start:\n"
               "  sheaf <url>            Collect an article\n"
               "  sheaf crystallize AI   Crystallize knowledge cards\n"
               "  sheaf serve            Start HTTP API server\n"
               "  sheaf init             First-time onboarding\n"
               "  sheaf --help           Full command list",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", "-v", action="version", version=f"Sheaf v{VERSION}")
    parser.add_argument("--debug", action="store_true", help="Show full traceback on errors.")
    sub = parser.add_subparsers(dest="command")
    add_thread_parser(sub.add_parser("thread", help="Save, revisit and grant access to local idea threads"))
    p = sub.add_parser("collect", help="Collect URL(s)"); p.add_argument("url", nargs="*", help="URL(s) to collect"); p.add_argument("--force", action="store_true"); p.add_argument("--json", action="store_true", help="Output raw JSON"); p.add_argument("--batch", metavar="FILE", help="Read URLs from file (one per line)"); p.add_argument("--concurrency", type=int, default=1, help="Parallel workers (default: 1)"); p.add_argument("--on-error", choices=["continue", "stop"], default="continue", help="On error behavior (default: continue)"); p.add_argument("--output", metavar="FILE", help="Write JSONL results to file"); p.add_argument("--text", metavar="TEXT", help="Collect freeform text directly (skips URL fetch)")
    p = sub.add_parser("search", help="Hybrid keyword + semantic search"); p.add_argument("query", nargs="+"); p.add_argument("--json", action="store_true", help="Output raw JSON"); p.add_argument("--limit", "-n", type=int, default=10, help="Max results (default: 10)")
    p.add_argument(
        "--min-evidence-score",
        type=float,
        default=0.0,
        help=(
            "Optional experimental relevance gate in [0,1]; 0 disables abstention "
            "(default: 0)"
        ),
    )
    p.add_argument(
        "--gate-policy", choices=["strict", "review"], default="strict",
        help="review exposes uncertain candidates for inspection; requires --min-evidence-score > 0",
    )
    p = sub.add_parser(
        "search-index",
        help="Manage the Entry semantic search index",
    )
    p.add_argument(
        "--rebuild",
        action="store_true",
        required=True,
        help="Explicitly rebuild embeddings (may call the configured provider)",
    )
    p.add_argument("--json", action="store_true", help="Output raw JSON")
    for name, help_text in [("stats", "Collection statistics"), ("weekly", "Weekly summary"),
                            ("tags", "Tag statistics"),
                            ("trends", "Topic trends"), ("urgent", "Upcoming deadlines"),
                            ("mcp", "Start MCP server (stdio)")]:
        sub.add_parser(name, help=help_text)
    # insights: cross-topic associations, with --json for agent consumption
    p = sub.add_parser("insights", help="Discover cross-topic associations")
    p.add_argument("--json", action="store_true", help="Output raw JSON (for agents)")
    # get: read a single entry by ID (MCP sheaf_get equivalent, --json default for agents)
    p = sub.add_parser("get", help="Get full entry details by ID")
    p.add_argument("id", help="Entry ID")
    p.add_argument("--json", action="store_true", help="Output raw JSON (default when piped)")
    # init subcommand with --auto flag (Issue #62)
    p = sub.add_parser("init", help="First-time onboarding")
    p.add_argument("--auto", action="store_true", help="Agent-Native one-line deploy: init + MCP setup + health check")
    p.add_argument("--data-dir", default=None, help="Custom data directory (default: ./data or $SHEAF_DATA_DIR)")
    p.add_argument("--target", "-t", default=None,
                   help="Target platform for MCP setup (cursor|claude|workbuddy|windsurf, default: auto-detect)")
    p.add_argument("--json", action="store_true", help="Machine-readable JSON output (for agents)")
    # List: browse collected entries (Issue #71)
    p = sub.add_parser("list", help="List collected entries")
    p.add_argument("--recent", action="store_true", help="Show most recent entries (default)")
    p.add_argument("--limit", "-n", type=int, default=10, help="Entries per page (default: 10)")
    p.add_argument("--page", type=int, default=1, help="Page number, 1-indexed (default: 1)")
    p.add_argument("--topic", "-t", default=None, help="Filter by topic")
    p.add_argument("--tag", default=None, help="Filter by tag")
    p.add_argument("--type", default=None, help="Filter by content type (e.g. note, research, ai_conversation)")
    p.add_argument("--json", action="store_true", help="Output raw JSON")
    p = sub.add_parser("reclassify", help="Re-classify legacy entries"); p.add_argument("--dry-run", action="store_true")
    # Config: API key and provider management
    p = sub.add_parser("config", help="Manage API keys and provider settings")
    p.add_argument("action", nargs="?", choices=["setup", "set-key", "list", "use", "remove"],
                   default="list", help="Config action (default: list)")
    p.add_argument("--provider", "-p", default=None, help="Provider ID (openai, deepseek, siliconflow, etc.)")
    p.add_argument("--api-key", default=None, help="API key (interactive if omitted)")
    p.add_argument("--base-url", default=None, help="Custom base URL")
    p.add_argument("--model", default=None, help="Default model")
    # Setup: auto-configure MCP for Agent platforms
    p = sub.add_parser("setup", help="Auto-configure MCP server for your Agent platform")
    p.add_argument("--target", "-t", choices=["cursor", "claude", "codex", "workbuddy", "windsurf"],
                   default=None, help="Target platform (default: detect)")
    p.add_argument("--data-dir", default=None, help="Custom data directory for Sheaf")
    p.add_argument("--dry-run", action="store_true", help="Show what would be written without writing")
    p.add_argument("--show-config", action="store_true", help="Print the generated config and exit")
    # HTTP API server
    p = sub.add_parser("serve", help="Start HTTP API server")
    p.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=8321, help="Port to listen on (default: 8321)")
    # Doctor: diagnostic command (Issue #84: --json for Agent-Native output)
    p = sub.add_parser("doctor", help="Diagnose Sheaf configuration and health")
    p.add_argument("--json", action="store_true", help="Machine-readable JSON output (for agents)")
    # Crystallize subcommands
    p = sub.add_parser("crystallize", help="Crystallize knowledge cards from topic")
    p.add_argument("topic", nargs="?", help="Topic to crystallize (e.g. 'AI', '遥感')")
    p.add_argument("--list", action="store_true", help="List all crystallized cards")
    p.add_argument("--show", metavar="ID", help="Show a specific card by ID")
    p.add_argument("--delete", metavar="ID", help="Delete a card by ID")
    p.add_argument("--stats", action="store_true", help="Show crystallization statistics")
    p.add_argument("--semantic", metavar="QUERY", help="Semantic search across cards")
    p.add_argument("--rebuild-embeddings", action="store_true", help="Rebuild embedding index")
    p.add_argument("--format", metavar="FMT", choices=["text", "json", "detailed"],
                   default="text", help="Output format: text (default), json, or detailed")
    p.add_argument("--fields", metavar="FIELDS", help="Comma-separated fields to include (overrides --format defaults)")
    # Evidence-governed memory: explicit requests only; no implicit LLM writes.
    p = sub.add_parser("memory", help="Apply and audit evidence-governed memory transitions")
    memory_sub = p.add_subparsers(dest="memory_command", required=True)
    apply_parser = memory_sub.add_parser("apply", help="Apply a schema-constrained transition request")
    apply_parser.add_argument(
        "--request",
        required=True,
        metavar="FILE|-",
        help="JSON transition request file, or - to read stdin",
    )
    snapshot_parser = memory_sub.add_parser("snapshot", help="Show current memory state")
    snapshot_parser.add_argument("--topic", default="", help="Filter by exact topic")
    for command_name in ("history", "audit"):
        history_parser = memory_sub.add_parser(
            command_name,
            help="Show transition history and audit graph",
        )
        history_parser.add_argument("--topic", default="", help="Filter by exact topic")
        history_parser.add_argument("--card-id", default="", help="Filter by card ID")
    # Matrix: cross-source event verification (Issue #63)
    p = sub.add_parser("matrix", help="Cross-source event matrix for a URL")
    p.add_argument("url", help="URL to analyze")
    p.add_argument("--json", action="store_true", help="Output raw JSON")
    p.add_argument("--limit", "-n", type=int, default=10, help="Max related entries (default: 10)")
    # Help: human-facing overview (distinct from --help argparse; grouped + curated)
    p = sub.add_parser("help", help="Show this command overview (or `sheaf help <command>`)")
    p.add_argument("subcmd", nargs="?", default=None, help="Specific command to show help for")
    return parser


def main() -> NoReturn:
    fix_windows_encoding()
    debug = "--debug" in sys.argv
    argv = sys.argv[1:]
    is_tty = sys.stdout.isatty()
    explicit_json_format = "--format=json" in argv or any(
        arg == "--format" and index + 1 < len(argv) and argv[index + 1] == "json"
        for index, arg in enumerate(argv)
    )
    json_mode = "--json" in argv or explicit_json_format or not is_tty
    try:
        _run()
    except KeyboardInterrupt:
        print("\nInterrupted."); sys.exit(130)
    except NetErr as e:
        _emit_error(e, f"Network error: {e}", "Check your internet connection.",
                    code=get_exit_code(e), json_mode=json_mode, debug=debug)
    except NetworkTimeoutError as e:
        _emit_error(e, f"Network timeout: {e}", "Check your internet connection or try again.",
                    code=get_exit_code(e), json_mode=json_mode, debug=debug)
    except JSRenderingRequiredError as e:
        _emit_error(e, f"JS rendering required: {e}",
                    "Tip: pip install sheaf-ai[playwright] && sheaf playwright-install",
                    code=get_exit_code(e), json_mode=json_mode, debug=debug)
    except StorageError as e:
        _emit_error(e, f"Storage error: {e}", "Try 'sheaf init' first.",
                    code=get_exit_code(e), json_mode=json_mode, debug=debug)
    except ConfigError as e:
        _emit_error(e, f"Config error: {e}", None,
                    code=get_exit_code_from_key("CONFIG"), json_mode=json_mode, debug=debug)
    except ValueError as e:
        msg = str(e)
        if "API Key not found" in msg:
            from sheaf_ai.llm_client import check_api_key
            _, guidance = check_api_key()
            if json_mode:
                _emit_error(e, msg, guidance, code=get_exit_code_from_key("CONFIG"),
                            json_mode=True, debug=debug)
            print(guidance)
            sys.exit(get_exit_code_from_key("CONFIG"))
        _die(f"Error: {e}", debug, json_mode=json_mode)
    except SheafError as e:
        _die(f"Error: {e}", debug, code=get_exit_code(e), json_mode=json_mode)
    except Exception as e:
        _die(f"Error: {e}", debug, json_mode=json_mode)


def _exit_code_name(code: int) -> str:
    """Reverse-lookup the symbolic name for an exit code (for JSON output)."""
    from sheaf_ai.exceptions import EXIT_CODES
    for name, value in EXIT_CODES.items():
        if value == code:
            return name
    return "UNKNOWN"


def _emit_error(exc: Exception, msg: str, hint: str | None, *,
                code: int, json_mode: bool, debug: bool) -> NoReturn:
    """Emit an error in human or JSON form, then exit with the semantic code."""
    if json_mode:
        payload = {
            "success": False,
            "error": msg,
            "exit_code": code,
            "exit_code_name": _exit_code_name(code),
            "error_type": type(exc).__name__,
        }
        if hint:
            payload["hint"] = hint
        if debug:
            import traceback
            payload["traceback"] = traceback.format_exc()
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(msg)
        if hint:
            print(hint)
        if debug:
            import traceback
            traceback.print_exc()
        else:
            print("Run with --debug for details.")
    sys.exit(code)


def _die(msg: str, debug: bool = False, code: int = 1, *, json_mode: bool = False) -> NoReturn:
    if json_mode:
        payload = {
            "success": False,
            "error": msg,
            "exit_code": code,
            "exit_code_name": _exit_code_name(code),
        }
        if debug:
            import traceback
            payload["traceback"] = traceback.format_exc()
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(msg)
        if debug:
            import traceback
            traceback.print_exc()
        else:
            print("Run with --debug for details.")
    sys.exit(code)


def _run() -> None:
    argv = sys.argv[1:]
    # Auto TTY detection: non-interactive pipes get JSON by default
    is_tty = sys.stdout.isatty()
    auto_json = not is_tty and "--json" not in argv

    # Legacy flag → subcommand
    if argv and argv[0] in _FLAG_MAP:
        argv = [_FLAG_MAP[argv[0]]] + argv[1:]
    # Bare URL shorthand — single URL
    if argv and argv[0].startswith(("http://", "https://", "ftp://")) and (
        len(argv) == 1 or argv[1].startswith(("-"))
    ):
        json_output = "--json" in argv or auto_json
        result = _run_collect(argv[0], force="--force" in argv, json_output=json_output)
        _print_collect_result(result, json_output=json_output)
        _exit_on_collect_failure(result)
        return
    # Bare URLs — multiple URLs
    if argv and all(a.startswith(("http://", "https://", "ftp://")) or a.startswith("-") for a in argv):
        urls = [a for a in argv if a.startswith(("http://", "https://", "ftp://"))]
        flags = [a for a in argv if a.startswith("-")]
        force = "--force" in flags
        json_output = "--json" in flags or auto_json
        if len(urls) > 1:
            _batch_collect_cli(urls, force=force, json_output=json_output)
            return
    parsed = build_parser().parse_args(argv)
    if parsed.command is None:
        show_recent(); return
    _DISPATCH = {
        "collect": lambda: _collect(parsed, json_auto=auto_json), "search": lambda: _search(parsed),
        "search-index": lambda: _search_index(parsed),
        "stats": show_stats, "weekly": show_weekly,
        "tags": show_tags, "trends": show_trends, "urgent": show_urgent,
        "reclassify": lambda: _reclassify(parsed), "mcp": _mcp, "init": _init,
        "crystallize": lambda: _crystallize(parsed), "serve": lambda: _serve(parsed),
        "memory": lambda: _memory_command(parsed),
        "thread": lambda: run_thread(parsed),
        "setup": lambda: _setup(parsed),
        "config": lambda: _config(parsed),
        "doctor": lambda: _doctor_cli(parsed),
        "list": lambda: _list(parsed, json_auto=auto_json),
        "insights": lambda: _insights(parsed, json_auto=auto_json),
        "get": lambda: _get(parsed, json_auto=auto_json),
        "matrix": lambda: _matrix(parsed),
        "help": lambda: _help(parsed),
    }
    handler = _DISPATCH.get(parsed.command)
    if handler: handler()
    else: print(f"Unknown: {parsed.command}"); sys.exit(get_exit_code_from_key("CONFIG"))


def _help(p: argparse.Namespace) -> None:
    """Human-facing command overview (grouped + curated).

    Distinct from argparse ``--help``: this is the friendly front door for
    people. ``sheaf help <command>`` delegates to that command's argparse help.
    """
    from sheaf_ai.term import bold, dim, green, cyan

    target = getattr(p, "subcmd", None)
    if target:
        # Delegate to the subcommand's own --help (argparse prints + exits 0).
        build_parser().parse_args([target, "--help"])
        return

    print(f"{bold('Sheaf')} {dim(f'v{VERSION}')} — local-first knowledge layer for agents")
    print(dim("Harvest what you read, crystallize it, let your agent query it."))
    print()
    groups = [
        ("Collect", [
            ("sheaf <url>", "collect a link (fetch + classify + summarize)"),
            ('sheaf collect --text "…"', "save a note with configured model processing"),
            ("sheaf thread save --source S --message M", "save selected text offline from stdin"),
            ("sheaf collect a b c", "batch-collect several URLs"),
        ]),
        ("Read", [
            ("sheaf search <query>", "full-text + semantic search (shows entry id)"),
            ("sheaf search-index --rebuild", "explicitly rebuild semantic embeddings"),
            ("sheaf list [--page N]", "browse entries, paginated"),
            ("sheaf get <id>", "full detail of one entry"),
            ("sheaf stats / tags / weekly", "overview of your collection"),
        ]),
        ("Crystallize", [
            ("sheaf crystallize <topic>", "distill 3+ entries into knowledge cards"),
            ("sheaf crystallize --list", "browse cards"),
        ]),
        ("Agent / setup", [
            ("sheaf mcp", "start the MCP server (Claude Code / Codex)"),
            ("sheaf setup --target claude|codex", "one-command agent wiring + skill"),
            ("sheaf doctor", "health check (data, key, MCP, skill)"),
            ("sheaf config setup", "configure API key / provider"),
        ]),
    ]
    for title, rows in groups:
        print(f"  {green(title)}")
        for cmd, desc in rows:
            print(f"    {cyan(cmd)}   {dim('— ' + desc)}")
        print()
    print(dim("First time: pip install sheaf-ai → sheaf init   |   sheaf <cmd> --help for flags"))


def _collect(p: argparse.Namespace, json_auto: bool = False) -> None:
    json_output = getattr(p, "json", False) or json_auto
    urls = getattr(p, "url", []) or []
    batch_file = getattr(p, "batch", None)

    # Freeform-text mode: --text "..." collects pasted text directly, skipping
    # the URL fetch. A synthetic URL keys the entry (pipeline needs a url arg).
    manual_text = getattr(p, "text", None)
    if manual_text:
        import uuid as _uuid
        synth_url = f"manual://{_uuid.uuid4().hex[:8]}"
        result = _run_collect(synth_url, force=p.force, json_output=json_output,
                              manual_text=manual_text)
        _print_collect_result(result, json_output=json_output)
        _exit_on_collect_failure(result)
        return

    # Batch mode: --batch file
    if batch_file:
        from sheaf_ai.batch import load_urls_from_file
        urls = load_urls_from_file(batch_file)

    # Single URL mode (backward compat)
    if len(urls) == 1 and not batch_file:
        result = _run_collect(urls[0], force=p.force, json_output=json_output)
        _print_collect_result(result, json_output=json_output)
        _exit_on_collect_failure(result)
        return

    # Batch mode: multiple URLs
    if urls:
        _batch_collect_cli(
            urls,
            force=p.force,
            json_output=json_output,
            concurrency=getattr(p, "concurrency", 1),
            on_error=getattr(p, "on_error", "continue"),
            jsonl_output=getattr(p, "output", None),
        )
        return

    # No URLs provided
    print("Usage: sheaf collect <url> [url2 ...]  or  sheaf collect --batch urls.txt")
    sys.exit(get_exit_code_from_key("CONFIG"))


def _run_collect(url: str, force: bool = False, json_output: bool = False,
                 manual_text: str | None = None) -> dict:
    """Run collect — pipeline uses logging, so no stdout isolation needed."""
    from sheaf_ai.pipeline import process_url

    # Only pass manual_text when set, so the common (no-text) call signature
    # stays process_url(url, force=...) — backward compatible with existing mocks.
    from sheaf_ai.collection_projection import collection_diagnostics, unexpected_collection_error
    try:
        if manual_text:
            result = process_url(url, manual_text=manual_text, force=force)
        else:
            result = process_url(url, force=force)
    except Exception:
        result = unexpected_collection_error()
    return {**result, **collection_diagnostics(result)}


def _print_collect_result(result: dict, json_output: bool = False) -> None:
    """Pretty-print collect results — human-readable by default, raw JSON with --json."""
    if json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if not result.get("success"):
        if result.get("stage") == "dedup":
            print(f"⚠ 已收集过: {result.get('existing_title', result.get('url', '?'))}")
        elif result.get("stage") == "quality":
            quality = result.get("quality", {})
            hint = quality.get("hint", result.get("error", "质量检查未通过"))
            print(f"✗ 质量检查未通过: {hint}")
            if quality.get("is_image_heavy"):
                print("  提示: 核心内容可能在图片中，可使用 --force 强制收集")
        else:
            print(f"✗ 收集失败 [{result.get('stage', '?')}]: {result.get('error', '未知错误')}")
        return

    topics = result.get("topics", [])
    one_liner = result.get("one_liner", "")
    label = "⚠ 原文已保存，处理部分完成" if result.get("status") == "partial" else "✓ 已收集"
    print(f"{label}: {result.get('entry_id', '?')[:12]}...")
    for warning in result.get("warnings", []):
        print(f"  ⚠ {warning}")
    if topics:
        print(f"  分类: {', '.join(topics)}")
    print(f"  类型: {result.get('content_type', '?')}")
    if one_liner:
        print(f"  摘要: {one_liner}")
    images = result.get("images", [])
    if images:
        print(f"  图片: {len(images)} 张")
    quality = result.get("quality")
    if quality and quality.get("is_image_heavy"):
        print("  ⚠ 图片主导型文章 — 核心内容可能在图片中")
    print(f"  来源: {result.get('fetch_method', '?')}")


def _exit_on_collect_failure(result: dict) -> None:
    """Exit with a semantic code when a single-URL collect failed.

    Fixes ERROR_LEAKED (Issue #82): failed collects must not exit with 0.
    Dedup is *not* treated as a failure — the entry already exists.
    """
    if result.get("status") == "partial":
        sys.exit(get_exit_code_from_key("PARTIAL"))
    if result.get("success"):
        return
    stage = result.get("stage", "")
    # Dedup is informational, not an error — exit 0 is correct
    if stage == "dedup":
        return
    if stage == "quality":
        sys.exit(get_exit_code_from_key("QUALITY"))
    # fetch errors — pick code from the structured reason if available
    fetch_err = result.get("fetch_error", {}).get("error", {})
    reason = fetch_err.get("reason", "")
    if reason == "invalid_url":
        sys.exit(get_exit_code_from_key("CONFIG"))
    if reason == "network_error":
        sys.exit(get_exit_code_from_key("NETWORK"))
    if reason == "js_rendering_required":
        sys.exit(get_exit_code_from_key("PARTIAL"))
    # Generic failure
    sys.exit(get_exit_code_from_key("PARTIAL"))


def _batch_collect_cli(
    urls: list[str],
    *,
    force: bool = False,
    json_output: bool = False,
    concurrency: int = 1,
    on_error: str = "continue",
    jsonl_output: str | None = None,
) -> None:
    """Run batch collect and print results."""
    from sheaf_ai.batch import batch_collect, format_batch_summary

    batch_result = batch_collect(
        urls,
        force=force,
        concurrency=concurrency,
        on_error=on_error,  # type: ignore[arg-type]
        jsonl_output=jsonl_output,
        quiet=json_output,
    )

    if json_output:
        print(json.dumps(batch_result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_batch_summary(batch_result))

    # Exit with appropriate code
    if batch_result.failed > 0 and batch_result.succeeded == 0:
        sys.exit(get_exit_code_from_key("NETWORK"))
    elif batch_result.failed > 0 or batch_result.partial > 0:
        sys.exit(get_exit_code_from_key("PARTIAL"))


def _search(p: argparse.Namespace) -> None:
    """Search Entries through the production hybrid retrieval path."""
    query = " ".join(p.query)
    limit = getattr(p, "limit", 10)
    min_evidence_score = getattr(p, "min_evidence_score", 0.0)
    gate_policy = getattr(p, "gate_policy", "strict")
    json_output = getattr(p, "json", False)

    if json_output:
        from sheaf_ai.search import search_hybrid
        raw_diagnostics: dict[str, object] = {}
        search_kwargs: dict[str, object] = {
            "limit": limit,
            "include_raw": True,
            "diagnostics": raw_diagnostics,
        }
        if min_evidence_score:
            search_kwargs["min_evidence_score"] = min_evidence_score
        if gate_policy != "strict":
            search_kwargs["gate_policy"] = gate_policy
        results = search_hybrid(query, **search_kwargs)
        formatted = []
        for r in results:
            item = r["entry"].copy()
            item["_score"] = r["score"]
            item["_retrieval_gate"] = r.get("retrieval_gate", {
                "status": "ungated", "answerability": "not_assessed",
            })
            item["_bm25_score"] = r.get("bm25_score", 0.0)
            item["_semantic_score"] = r.get("semantic_score", 0.0)
            item["_retrieval_evidence_score"] = r.get(
                "retrieval_evidence_score", 0.0
            )
            item["_retrieval_evidence_version"] = r.get(
                "retrieval_evidence_version", "coverage-semantic-v1"
            )
            item["_match_locations"] = r.get("match_locations", [])
            if r.get("snippet"):
                item["_snippet"] = r["snippet"]
            if r.get("expanded_terms"):
                item["_expanded_terms"] = r["expanded_terms"]
            formatted.append(item)
        diagnostics = _search_diagnostics(results, raw_diagnostics)
        output = {
            "query": query,
            "total": len(formatted),
            "results": formatted,
            **diagnostics,
        }
        if not formatted:
            output["suggestions"] = [
                "Try broader or simpler keywords",
                "Use 'sheaf list' to browse all entries",
                "Use 'sheaf search <term>' for fuzzy matching",
            ]
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        if gate_policy != "strict":
            show_search(query, limit=limit, min_evidence_score=min_evidence_score,
                        gate_policy=gate_policy)
        elif min_evidence_score:
            show_search(query, limit=limit, min_evidence_score=min_evidence_score)
        else:
            show_search(query, limit=limit)


def _search_diagnostics(
    results: list[dict],
    diagnostics: dict[str, object] | None = None,
) -> dict[str, object]:
    """Project result-level hybrid diagnostics onto an interface response."""
    from .search_contract import public_retrieval_gate

    if diagnostics:
        return {
            **({"retrieval_gate": public_retrieval_gate(diagnostics)}
               if public_retrieval_gate(diagnostics) else {}),
            "semantic_backend": str(
                diagnostics.get(
                    "semantic_backend",
                    diagnostics.get("backend", "unknown"),
                )
            ),
            "degraded": bool(diagnostics.get("degraded", False)),
            "reason": str(diagnostics.get("reason", "")),
        }
    if not results:
        return {
            "semantic_backend": "unknown",
            "degraded": True,
            "reason": "No result-level semantic diagnostics are available",
        }
    first = results[0]
    return {
        "semantic_backend": str(first.get("semantic_backend", "unknown")),
        "degraded": bool(first.get("semantic_degraded", False)),
        "reason": str(first.get("semantic_reason", "")),
    }


def _search_index(p: argparse.Namespace) -> None:
    """Explicitly rebuild the Entry semantic index."""
    from dataclasses import asdict

    from sheaf_ai.retrieval_service import rebuild_entry_index

    if not getattr(p, "rebuild", False):
        raise ValueError("search-index requires --rebuild")
    report = rebuild_entry_index()
    payload = asdict(report)
    if getattr(p, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    print(f"Search index rebuilt: {payload['indexed']} entries indexed")
    print(f"  model: {payload['model']}")
    print(f"  dimensions: {payload['dim']}")
    print(f"  generation: {payload['generation']}")

def _list(p: argparse.Namespace, json_auto: bool = False) -> None:
    """List collected entries with optional filtering (Issue #71)."""
    json_output = getattr(p, "json", False) or json_auto
    from sheaf_ai.display import show_list_entries
    show_list_entries(
        limit=p.limit,
        topic_filter=p.topic,
        tag_filter=p.tag,
        type_filter=getattr(p, "type", None),
        json_output=json_output,
        page=getattr(p, "page", 1),
    )


def _get(p: argparse.Namespace, json_auto: bool = False) -> None:
    """Get full entry details by ID — MCP sheaf_get equivalent."""
    json_output = getattr(p, "json", False) or json_auto
    from sheaf_ai.mcp.data import load_entry
    entry = load_entry(p.id)
    if not entry:
        msg = f"Entry not found: {p.id}"
        if json_output:
            print(json.dumps({"success": False, "error": msg, "entry_id": p.id}, ensure_ascii=False))
        else:
            print(msg)
        sys.exit(1)
    if json_output:
        print(json.dumps(entry, ensure_ascii=False, indent=2))
    else:
        title = entry.get("title") or entry.get("original_title") or "(untitled)"
        topics = ", ".join(
            (t.get("name", t) if isinstance(t, dict) else str(t)) for t in entry.get("topics", [])
        )
        tags = ", ".join(entry.get("tags", []))
        print(f"# {title}")
        print(f"  id:     {entry.get('id', p.id)}")
        url = entry.get("url", "")
        if url:
            if url.startswith("manual://"):
                print("  source: 📝 note (pasted text)")
            else:
                print(f"  url:    {url}")
        if topics:
            print(f"  topics: {topics}")
        if tags:
            print(f"  tags:   {tags}")
        if entry.get("one_liner") or entry.get("summary"):
            print(f"  summary: {entry.get('one_liner') or entry.get('summary')}")


def _insights(p: argparse.Namespace, json_auto: bool = False) -> None:
    """Discover cross-topic associations — --json for agent consumption."""
    json_output = getattr(p, "json", False) or json_auto
    if json_output:
        from sheaf_ai.insights import discover_associations
        data = discover_associations()
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        from sheaf_ai.display import show_insights
        show_insights()


def _matrix(p: argparse.Namespace) -> None:
    """Cross-source event matrix for a URL (Issue #63)."""
    from sheaf_ai.matrix import run_matrix, format_matrix_table, format_matrix_json

    url = p.url
    json_output = getattr(p, "json", False)

    result = run_matrix(url, json_output=json_output)

    if json_output:
        print(format_matrix_json(result))
    else:
        print(format_matrix_table(result))


def _reclassify(p: argparse.Namespace) -> None:
    from sheaf_ai.pipeline import reclassify_entries
    r = reclassify_entries(dry_run=p.dry_run)
    print(f"\nResult: {r['updated']} updated, {r['skipped']} skipped, {len(r['errors'])} errors")
    if r.get("partial"):
        print(f"⚠ {r['partial']} entries partially processed; existing usable summaries were preserved.")
    if r.get("partial") or r.get("errors"):
        sys.exit(get_exit_code_from_key("PARTIAL"))

def _mcp():
    from sheaf_ai.mcp_server import main as mcp_main; mcp_main()

def _init():
    """Handle sheaf init — with or without --auto flag (Issue #62)."""
    # Re-parse to get init-specific flags
    argv = sys.argv[1:]
    # Normalize legacy --init flag
    if argv and argv[0] == "--init":
        argv = ["init"] + argv[1:]
    if argv and argv[0] == "init":
        auto = "--auto" in argv
        data_dir = None
        target = None
        for i, arg in enumerate(argv):
            if arg == "--data-dir" and i + 1 < len(argv):
                data_dir = argv[i + 1]
            if arg in ("--target", "-t") and i + 1 < len(argv):
                target = argv[i + 1]
        if auto:
            _init_auto(data_dir=data_dir, target=target)
        else:
            from sheaf_ai.onboarding import run_onboarding
            run_onboarding()
    else:
        from sheaf_ai.onboarding import run_onboarding
        run_onboarding()


def _init_auto(data_dir: str | None = None, target: str | None = None) -> None:
    """Agent-Native one-line deploy: init + MCP setup + health check.

    Idempotent — safe to run multiple times. Designed for agents:
        sheaf init --auto                     # auto-detect everything
        sheaf init --auto --target workbuddy  # specific platform
        sheaf init --auto --json              # machine-readable output

    Pipeline:
        1. Create data dirs
        2. Create config dir
        3. Detect API key
        4. Init index file
        5. Check LLM client
        6. Check Playwright (optional)
        7. Auto-detect platform(s) + configure MCP
        8. Print report + next steps
    """
    import os
    from pathlib import Path
    from sheaf_ai.config import VERSION, fix_windows_encoding
    from sheaf_ai.settings import get_provider_config, CONFIG_DIR

    fix_windows_encoding()

    # Check for --json flag for machine-readable output
    json_output = "--json" in sys.argv

    print("=" * 55)
    print(f"  Sheaf v{VERSION} — Agent-Native Auto Deploy")
    print("=" * 55)
    print()

    steps = []
    mcp_results = []

    # ── Step 1: Data directory ──────────────────────────────
    if data_dir:
        target_data = Path(data_dir)
    elif os.environ.get("SHEAF_DATA_DIR"):
        target_data = Path(os.environ["SHEAF_DATA_DIR"])
    else:
        target_data = Path.home() / ".sheaf" / "data"

    # Ensure data dirs exist
    entries_dir = target_data / "entries"
    summaries_dir = target_data / "summaries"
    raw_dir = target_data / "raw"

    for d in [target_data, entries_dir, summaries_dir, raw_dir]:
        d.mkdir(parents=True, exist_ok=True)

    steps.append(("✅", f"Data dir: {target_data}"))

    # Set SHEAF_DATA_DIR for subsequent operations in this session
    os.environ["SHEAF_DATA_DIR"] = str(target_data)

    # ── Step 2: Config directory ────────────────────────────
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    steps.append(("✅", f"Config dir: {CONFIG_DIR}"))

    # ── Step 3: API key detection ───────────────────────────
    # Detect any configured provider's key from env (no default provider preference)
    from sheaf_ai.providers import PROVIDERS
    key_env_vars = ["SHEAF_API_KEY"]  # universal fallback first
    key_env_vars += [
        p["api_key_env"] for p in PROVIDERS.values() if p["api_key_env"] != "SHEAF_API_KEY"
    ]
    found_key = False
    for env_var in key_env_vars:
        val = os.environ.get(env_var, "").strip()
        if val:
            found_key = True
            steps.append(("✅", f"API key: {env_var} detected"))
            break

    # Also check config file
    if not found_key:
        pc = get_provider_config()
        if pc and pc.get("api_key"):
            found_key = True
            steps.append(("✅", "API key: configured in ~/.sheaf/config.json"))
        else:
            steps.append(("⚠️", "API key: not found"))
            steps.append(("💡", "Run: sheaf config setup  or  set any provider key (OPENAI_API_KEY, DEEPSEEK_API_KEY, etc.)"))

    # ── Step 4: Index file ──────────────────────────────────
    index_file = target_data / "index.jsonl"
    if index_file.exists():
        count = sum(1 for line in index_file.read_text(encoding="utf-8").splitlines() if line.strip())
        steps.append(("✅", f"Index: {count} entries"))
    else:
        # Create empty index
        index_file.touch()
        steps.append(("✅", "Index: initialized (empty)"))

    # ── Step 5: LLM client check ────────────────────────────
    if found_key:
        try:
            from sheaf_ai.llm_client import get_client
            client = get_client()
            steps.append(("✅", f"LLM client: {type(client).__name__}"))
        except Exception as e:
            steps.append(("⚠️", f"LLM client issue: {e}"))
    else:
        steps.append(("⚠️", "LLM client: skipped (no API key)"))

    # ── Step 6: Playwright check (optional) ─────────────────
    try:
        import playwright  # noqa: F401
        steps.append(("✅", "Playwright: installed"))
    except ImportError:
        steps.append(("ℹ️", "Playwright: not installed (optional, for JS-heavy sites)"))

    # ── Step 7: Python + Sheaf version ──────────────────────
    steps.append(("ℹ️", f"Python: {sys.version.split()[0]}"))
    steps.append(("ℹ️", f"Sheaf: v{VERSION}"))

    # ── Step 8: Auto MCP setup (Agent-Native core) ──────────
    from sheaf_ai.setup import setup_target, detect_all_platforms

    platforms_to_setup = []
    if target:
        # User specified a target — use it directly
        platforms_to_setup = [target]
    else:
        # Auto-detect all platforms
        platforms_to_setup = detect_all_platforms()

    if platforms_to_setup:
        print(f"  📡 Configuring MCP for: {', '.join(platforms_to_setup)}")
        print()
        for plat in platforms_to_setup:
            try:
                result = setup_target(plat, data_dir=data_dir or str(target_data))
                mcp_results.append(result)
                steps.append(("✅", f"MCP [{plat}]: {result['config_path']}"))
            except Exception as e:
                steps.append(("⚠️", f"MCP [{plat}]: {e}"))
    else:
        steps.append(("ℹ️", "MCP: no Agent platform detected (use --target to specify)"))

    # ── Print report ────────────────────────────────────────
    print("  Deploy Results:")
    print("  " + "-" * 45)
    for icon, msg in steps:
        print(f"  {icon} {msg}")
    print("  " + "-" * 45)

    errors = sum(1 for icon, _ in steps if icon == "❌")
    warnings = sum(1 for icon, _ in steps if icon == "⚠️")
    if errors:
        print(f"\n  {errors} error(s) found. See above for details.")
    elif warnings:
        print(f"\n  Deploy completed with {warnings} warning(s).")
    else:
        print("\n  All checks passed! Sheaf is ready. 🎉")

    # ── Print platform-specific next steps ──────────────────
    if mcp_results:
        print()
        for result in mcp_results:
            for step in result.get("next_steps", []):
                print(f"  {step}")

    print()
    print("  Quick start:")
    print("    sheaf <url>          Collect an article")
    print("    sheaf search <term>  Search knowledge base")
    print("    sheaf doctor         Full health check")
    print("=" * 55)

    # ── JSON output for agents ──────────────────────────────
    if json_output:
        deploy_result = {
            "version": VERSION,
            "data_dir": str(target_data),
            "api_key_detected": found_key,
            "mcp_platforms": [r["target"] for r in mcp_results],
            "mcp_configs": {r["target"]: r["config_path"] for r in mcp_results},
            "status": "ready" if not errors else "errors",
            "warnings": warnings,
        }
        print(json.dumps(deploy_result, ensure_ascii=False, indent=2))


def _build_doctor_report() -> tuple[list[tuple[str, str, str]], int, int]:
    """Run diagnostic checks, return (checks, error_count, warning_count).

    Pure function — no printing, no sys.exit.  Safe to call from tests
    and from _doctor / _doctor_cli wrappers.
    """
    from sheaf_ai.config import DATA_DIR, ENTRIES_DIR, INDEX_FILE, VERSION
    checks: list[tuple[str, str, str]] = []

    # Check 1: Data directory
    if DATA_DIR.exists():
        checks.append(("✅", "data_dir", str(DATA_DIR)))
    else:
        checks.append(("❌", "data_dir", f"missing: {DATA_DIR} (run 'sheaf init')"))

    # Check 2: Index file
    if INDEX_FILE.exists():
        entry_count = sum(1 for line in INDEX_FILE.read_text(encoding="utf-8").splitlines() if line.strip())
        checks.append(("✅", "index", f"{entry_count} entries"))
    else:
        checks.append(("⚠️", "index", "not found (no entries collected yet)"))

    # Check 3: Entries directory
    if ENTRIES_DIR.exists():
        json_files = list(ENTRIES_DIR.rglob("*.json"))
        checks.append(("✅", "entries", f"{len(json_files)} stored"))
    else:
        checks.append(("⚠️", "entries", "directory not found"))

    # Check 4: API key(s) — scan all providers (Issue #79)
    configured_providers = []
    try:
        from sheaf_ai.providers import PROVIDERS
        # Unified key first
        if os.environ.get("SHEAF_API_KEY", "").strip():
            configured_providers.append("SHEAF_API_KEY (unified)")
        # Check each provider-specific key
        for pid, cfg in PROVIDERS.items():
            if pid == "custom":
                continue
            key = os.environ.get(cfg["api_key_env"], "").strip()
            if key:
                configured_providers.append(f"{cfg['name']} ({cfg['api_key_env']})")
        # Also check user config file
        try:
            from sheaf_ai.settings import list_providers
            configured_ids = set()
            for entry in list_providers():
                if entry.get("api_key"):
                    configured_ids.add(entry.get("id", ""))
            for pid in configured_ids - {"custom"}:
                name = PROVIDERS.get(pid, {}).get("name", pid)
                configured_providers.append(f"{name} (config file)")
        except (ImportError, Exception):
            pass
        if configured_providers:
            for desc in configured_providers:
                checks.append(("✅", "api_key", desc))
        else:
            checks.append(("❌", "api_key", "No API key configured"))
    except Exception as e:
        checks.append(("❌", "api_key", f"check failed: {e}"))

    # Check 5: LLM connectivity (best-effort)
    try:
        from sheaf_ai.llm_client import get_client
        client = get_client()
        checks.append(("✅", "llm_client", type(client).__name__))
    except Exception as e:
        checks.append(("⚠️", "llm_client", f"issue: {e}"))

    # Check 6: Playwright (optional)
    try:
        import playwright  # noqa: F401
        checks.append(("✅", "playwright", "installed"))
    except ImportError:
        checks.append(("⚠️", "playwright", "not installed (JS-heavy sites may fail)"))

    # Check 7: Python environment
    checks.append(("ℹ️", "python", sys.version.split()[0]))
    checks.append(("ℹ️", "sheaf_version", f"v{VERSION}"))

    # Check 8: MCP config + skill deployment (per detected Agent platform)
    try:
        import shutil as _shutil
        from sheaf_ai.setup import (
            detect_all_platforms,
            get_config_path,
            get_skill_path,
            read_existing_config,
            read_existing_config_toml,
        )
        for plat in detect_all_platforms():
            cfg_path = get_config_path(plat)
            if plat == "codex":
                block = read_existing_config_toml(cfg_path).get("mcp_servers", {}).get("sheaf")
            else:
                block = read_existing_config(cfg_path).get("mcpServers", {}).get("sheaf")
            if not block:
                checks.append(("⚠️", f"mcp_{plat}",
                               f"not configured → run: sheaf setup --target {plat}"))
            else:
                cmd = block.get("command", "")
                if cmd == "sheaf-mcp" and not _shutil.which("sheaf-mcp"):
                    checks.append(("❌", f"mcp_{plat}",
                                   "configured but 'sheaf-mcp' not in PATH"))
                else:
                    checks.append(("✅", f"mcp_{plat}", f"configured (command: {cmd})"))
            skill_dest = get_skill_path(plat)
            if skill_dest is not None:
                if skill_dest.exists():
                    checks.append(("✅", f"skill_{plat}", f"deployed ({skill_dest.name})"))
                else:
                    checks.append(("ℹ️", f"skill_{plat}",
                                   f"not deployed → run: sheaf setup --target {plat}"))
    except Exception as e:
        checks.append(("⚠️", "mcp_check", f"check failed: {e}"))

    errors = sum(1 for icon, *_ in checks if icon == "❌")
    warnings = sum(1 for icon, *_ in checks if icon == "⚠️")
    return checks, errors, warnings


def _doctor(p: argparse.Namespace = None) -> None:
    """Run diagnostic checks and report health status.

    Legacy entry point — prints output but does *not* call sys.exit.
    Safe to call from tests.  For the CLI dispatch path (which needs
    exit-code semantics), use ``_doctor_cli`` instead.
    """
    json_output = getattr(p, "json", False) if p else False
    checks, errors, warnings = _build_doctor_report()

    if json_output:
        result = {
            "status": "error" if errors else ("warning" if warnings else "ok"),
            "errors": errors,
            "warnings": warnings,
            "checks": [
                {"status": "ok" if c[0] == "✅" else ("error" if c[0] == "❌" else ("warning" if c[0] == "⚠️" else "info")),
                 "name": c[1], "message": c[2]}
                for c in checks
            ],
            "version": VERSION,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("Sheaf Doctor — Configuration & Health Check")
        print("=" * 50)
        for icon, name, msg in checks:
            label = _DOCTOR_LABELS.get(name, name)
            print(f"  {icon} {label}: {msg}")
        print("=" * 50)
        if errors:
            print(f"\n{errors} error(s) found. See above for details.")
        elif warnings:
            # Warnings are non-fatal (e.g. Playwright not installed) but claiming
            # "all checks passed" while listing ⚠️ lines is misleading — surface them.
            print(f"\n{warnings} warning(s) — non-fatal, but review the ⚠️ items above.")
        else:
            print("\nAll checks passed! 🎉")


def _doctor_cli(p: argparse.Namespace) -> None:
    """CLI entry point for ``sheaf doctor`` — prints report, then exits with appropriate code."""
    _doctor(p)
    _, errors, _ = _build_doctor_report()
    if errors:
        sys.exit(1)


def _setup(p: argparse.Namespace):
    from sheaf_ai.setup import setup_target, print_setup_result, build_mcp_config
    target = p.target or _detect_target()
    if not target:
        print("Could not auto-detect target platform.")
        print("Please specify: sheaf setup --target <cursor|claude|workbuddy|windsurf>")
        sys.exit(get_exit_code_from_key("CONFIG"))
    # --show-config: just print the generated config and exit
    if p.show_config:
        config = build_mcp_config(data_dir=p.data_dir)
        print(json.dumps({"mcpServers": {"sheaf": config}}, indent=2, ensure_ascii=False))
        return
    result = setup_target(target, data_dir=p.data_dir, dry_run=p.dry_run)
    if p.dry_run:
        print("[DRY RUN] Would write the following config:")
        print(json.dumps(result["merged_config"], indent=2, ensure_ascii=False))
        print()
    print_setup_result(result)

def _detect_target() -> str | None:
    """Heuristic: detect which Agent platform is active based on CWD files."""
    cwd = Path.cwd()
    if (cwd / ".cursor").exists() or (cwd / ".cursorrules").exists():
        return "cursor"
    if (cwd / ".windsurfrules").exists() or (cwd / ".windsurf").exists():
        return "windsurf"
    if (Path.home() / ".workbuddy").exists():
        return "workbuddy"
    return None

def _serve(p: argparse.Namespace):
    from sheaf_ai.api import run_server; run_server(host=p.host, port=p.port)


def _crystallize(p: argparse.Namespace) -> None:
    from sheaf_cards.base import KnowledgeCard

    from sheaf_ai.card_service import (
        crystallize_cards_result, crystallization_to_public_dict, list_cards, get_card_detail,
        delete_card_by_id, get_card_topic_stats, search_cards_semantic,
        rebuild_card_embeddings,
    )
    from sheaf_ai.renderer import CardOutputConfig, CardRenderer

    # Build renderer from --format and --fields
    fmt = getattr(p, "format", "text")
    config = _build_card_config(fmt, getattr(p, "fields", None))
    renderer = CardRenderer(config)

    if p.list:
        if fmt == "text" and not getattr(p, "fields", None):
            renderer = CardRenderer(CardOutputConfig.list_view())
        cards = list_cards()
        if not cards and fmt != "json":
            print("No crystallized cards yet. Try: sheaf crystallize <topic>")
            return
        print(renderer.render_list(cards, format=fmt, title="Crystallized Knowledge Cards"))
        return
    if p.show:
        card = get_card_detail(p.show)
        if not card:
            _die(f"Card not found: {p.show}", json_mode=fmt == "json")
        print(renderer.render(card, format=fmt))
        return
    if p.delete:
        ok = delete_card_by_id(p.delete)
        if not ok:
            _die(f"Card not found: {p.delete}", json_mode=fmt == "json")
        if fmt == "json":
            print(json.dumps({"success": True, "deleted": p.delete}, ensure_ascii=False))
            return
        print(f"Card {'deleted' if ok else 'not found'}: {p.delete}")
        return
    if p.stats:
        stats = get_card_topic_stats()
        if fmt == "json":
            print(json.dumps({"total": sum(stats.values()), "topics": stats}, ensure_ascii=False))
            return
        if not stats:
            print("No crystallized cards yet."); return
        for topic, count in sorted(stats.items(), key=lambda x: -x[1]):
            print(f"  {topic}: {count} cards")
        print(f"  Total: {sum(stats.values())} cards across {len(stats)} topics")
        return
    if hasattr(p, "semantic") and p.semantic:
        results = search_cards_semantic(p.semantic)
        if not results and fmt != "json":
            print("No results. Try crystallizing some topics first, or check embedding API.")
            return
        for r in results:
            card = r["card"]
            if fmt != "json":
                print(f"  Score: {r['score']:.2f}")
                print(renderer.render(KnowledgeCard.from_dict(card), format=fmt))
        if fmt == "json":
            print(json.dumps({"total": len(results), "results": results}, ensure_ascii=False))
            return
        print(f"\n  {len(results)} results")
        return
    if hasattr(p, "rebuild_embeddings") and p.rebuild_embeddings:
        if fmt != "json":
            print("Rebuilding embedding index...")
        count = rebuild_card_embeddings()
        if fmt == "json":
            print(json.dumps({"indexed": count}, ensure_ascii=False))
        else:
            print(f"✅ Indexed {count} cards")
        return
    # Default: crystallize a topic
    if not p.topic:
        _die("Usage: sheaf crystallize <topic>   or   sheaf crystallize --list",
             json_mode=fmt == "json")
    if fmt != "json":
        print(f"Crystallizing '{p.topic}'...")
    result = crystallize_cards_result(p.topic)
    payload = crystallization_to_public_dict(p.topic, result)
    if fmt == "json":
        if getattr(p, "fields", None):
            payload["cards"] = [json.loads(renderer.render(c, format="json")) for c in result.cards]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Crystallization status: {result.status}; {len(result.cards)} cards saved.")
        for warning in result.warnings:
            print(f"Warning: {warning}")
        for card in result.cards:
            print(renderer.render(card, format=fmt))
            print()
        if result.cards:
            print("Use 'sheaf crystallize --list' to see all cards.")
    if result.status in {"partial", "error"}:
        sys.exit(get_exit_code_from_key("PARTIAL" if result.status == "partial" else "QUALITY"))


def _memory_command(p: argparse.Namespace) -> None:
    """CLI adapter for explicit evidence-memory requests and audit reads."""
    from sheaf_ai.card_service import (
        apply_evidence_transition,
        get_memory_history,
        get_memory_snapshot,
    )

    if p.memory_command == "apply":
        if p.request == "-":
            raw = sys.stdin.read()
        else:
            raw = Path(p.request).read_text(encoding="utf-8")
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError("Transition request must be a JSON object")
        result = apply_evidence_transition(request)
    elif p.memory_command == "snapshot":
        result = get_memory_snapshot(topic=p.topic)
    else:
        result = get_memory_history(topic=p.topic, card_id=p.card_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _config(p: argparse.Namespace) -> None:
    from sheaf_ai.settings import (
        config_setup_interactive, config_set_key, config_list,
        config_use, config_remove, CONFIG_FILE,
    )
    action = p.action or "list"
    if action == "setup":
        config_setup_interactive()
        return
    if action == "set-key":
        provider = p.provider
        if not provider:
            print("Usage: sheaf config set-key --provider <provider-id>")
            print("Available: openai, deepseek, siliconflow, together, groq, custom")
            sys.exit(get_exit_code_from_key("CONFIG"))
        try:
            cfg = config_set_key(
                provider=provider,
                api_key=p.api_key,
                base_url=p.base_url,
                model=p.model,
            )
            print(f"✅ API Key for '{provider}' saved to {CONFIG_FILE}")
            if not cfg.get("default_provider"):
                config_use(provider)
                print(f"✅ Set '{provider}' as default provider")
        except ValueError as e:
            print(f"Error: {e}")
            sys.exit(get_exit_code_from_key("CONFIG"))
        return
    if action == "list":
        providers = config_list()
        if not providers:
            print("No providers configured yet.")
            print("Run 'sheaf config setup' to get started.")
            return
        print(f"{'Provider':<15} {'Key':<18} {'Model':<30} {'Default'}")
        print("-" * 70)
        for pr in providers:
            default_mark = "  *" if pr["is_default"] else ""
            print(f"{pr['name']:<15} {pr['api_key']:<18} {pr['default_model']:<30}{default_mark}")
        print()
        print("Tip: sheaf config use --provider <provider-id>  to set the saved default")
        return
    if action == "use":
        provider = p.provider
        if not provider:
            print("Usage: sheaf config use --provider <provider-id>")
            sys.exit(get_exit_code_from_key("CONFIG"))
        try:
            config_use(provider)
            print(f"✅ Default provider set to '{provider}'")
        except ValueError as e:
            print(f"Error: {e}")
            sys.exit(get_exit_code_from_key("CONFIG"))
        return
    if action == "remove":
        provider = p.provider
        if not provider:
            print("Usage: sheaf config remove --provider <provider-id>")
            sys.exit(get_exit_code_from_key("CONFIG"))
        config_remove(provider)
        print(f"✅ Provider '{provider}' removed from config")
        return


def _build_card_config(fmt: str, fields_str: str = None):
    """Build a CardOutputConfig from format name and optional field filter."""
    from sheaf_ai.renderer import CardOutputConfig

    if fmt == "detailed":
        config = CardOutputConfig.detailed()
    elif fmt == "json":
        config = CardOutputConfig.detailed()  # json always includes all
    else:
        config = CardOutputConfig()  # text = default

    if fields_str:
        include = [f.strip() for f in fields_str.split(",") if f.strip()]
        if include:
            config.apply_field_filter(fields_include=include)

    return config


if __name__ == "__main__":
    main()

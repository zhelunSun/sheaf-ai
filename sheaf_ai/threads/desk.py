"""Ephemeral, owner-only loopback UI. Demo data never enters the owner's store."""
from __future__ import annotations

import json
import re
import secrets
import tempfile
import webbrowser
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from .store import ThreadStore


_EXAMPLES = [
    ("没有提示时，怎么验证自己已经独立掌握这套算法？",
     "周末厨房", "照着菜谱，我能做出这道菜；合上书却忘了下一步。"),
    ("测试分数提高后，实际效果也一定更好吗？",
     "活动复盘", "点击量上升了，但报名人数没变。"),
    ("当初预算的前提失效，报价还能用吗？",
     "实验记录", "如果实验依赖的样本分布变了呢？"),
]
_DELIVERY = "快递平均配送时间缩短，但最慢的订单却更晚了？"


def _action(store, demo, action, data):
    if not isinstance(data, dict) or any(
        not isinstance(v, str) or not v.strip() or "\x00" in v for v in data.values()
    ):
        raise ValueError
    if action == "init" and not data:
        return {"demo": demo, "library": "" if demo else str(store.root.resolve()),
                "examples": [e[0] for e in _EXAMPLES] + [_DELIVERY] if demo else []}
    if action == "lookup" and data.keys() == {"query", "scope"}:
        from .lookup import lookup

        return lookup(store, **data)
    if action == "capture" and data.keys() == {"query", "scope", "id", "mode"}:
        from .lookup import capture

        try:
            return capture(store, **data)
        except ValueError as exc:
            raise LookupError from exc
    if action == "save" and data.keys() == {"text", "message"}:
        if not re.fullmatch(r"[0-9a-f]{32}", data["message"]):
            raise ValueError
        store.save(data["text"], "随手记", data["message"], speaker="author", create_only=True)
        return {"ok": True}
    if action == "recall" and data.keys() == {"query"}:
        return store.recall(data["query"])
    if action == "discover" and data.keys() == {"query"}:
        return store.discover(data["query"])
    if action in {"keep", "dismiss", "restore"} and data.keys() == {"query", "id"}:
        decision = store.decide(data["query"], data["id"], action, include_saved=True)
        if decision is None:
            raise LookupError
        return {"ok": True, **decision}
    raise ValueError


def _handler(store, demo, key):
    page = files(__package__).joinpath("desk.html").read_bytes()

    class DeskHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            # Paths and client input may contain private text.
            pass

        def _reply(self, status, body, mime="application/json"):
            if mime == "application/json":
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _same_host(self):
            return self.headers.get_all("Host") == [f"127.0.0.1:{self.server.server_port}"]

        def do_GET(self):
            if not self._same_host() or self.path != "/":
                return self._reply(404, {})
            self._reply(200, page, "text/html")

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if (not self._same_host() or self.headers.get_all("Origin") != [origin]
                    or self.headers.get_content_type() != "application/json"
                    or not secrets.compare_digest(self.headers.get("X-Sheaf-Key", "").encode(), key.encode())):
                return self._reply(403, {"error": "访问已失效，请重新打开本地入口。"})
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= 65536 or not self.path.startswith("/api/"):
                    raise ValueError
                data = json.loads(self.rfile.read(size).decode("utf-8"))
                result = _action(store, demo, self.path[5:], data)
            except LookupError:
                return self._reply(409, {"error": "原话或建议已变更。"})
            except (ValueError, RecursionError):
                return self._reply(400, {"error": "请检查输入及长度。"})
            except Exception:
                return self._reply(500, {"error": "本地资料库暂时不可用。"})
            self._reply(200, {"result": result})

    return DeskHandler


@contextmanager
def local_server(store, *, demo):
    key = secrets.token_urlsafe(32)
    with ThreadingHTTPServer(("127.0.0.1", 0), _handler(store, demo, key)) as server:
        yield server, f"http://127.0.0.1:{server.server_port}/#{key}"


def seed(store):
    for i, (_, source, text) in enumerate(_EXAMPLES, 1):
        store.save(text, source, str(i), speaker="author", at=f"2026-11-0{i}T14:00:00+08:00")


def seed_collection(root):
    """Add a synthetic, unselected article only in a new temporary demo library."""
    entry = "2026-11_demo"
    record = json.dumps({"id": entry, "title": "网页性能复盘", "status": "active"})
    directory = root / "entries" / entry[:7]
    directory.mkdir(parents=True)
    (root / "raw").mkdir()
    (directory / f"{entry}.json").write_text(record, encoding="utf-8")
    (root / "index.jsonl").write_text(record + "\n", encoding="utf-8")
    (root / "raw" / f"{entry}.txt").write_text(
        "网页平均加载速度变快了，但最慢的那 1% 用户反而等得更久。\n我们为这组访客单独保留了一张图。",
        encoding="utf-8",
    )


def serve(store, *, demo, browser):
    with tempfile.TemporaryDirectory(prefix="sheaf-desk-") as temp:
        if demo:
            store = ThreadStore(Path(temp))
            seed(store)
            seed_collection(store.root)
        with local_server(store, demo=demo) as (server, url):
            print(f"Sheaf {'demo' if demo else 'local library'} · Ctrl+C to stop\n{url}", flush=True)
            if browser:
                webbrowser.open(url)
            server.serve_forever()

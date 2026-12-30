"""Owner-only lookup. Searchable quotations and optional analogies are distinct."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re

from sheaf_ai import _entry_storage
from sheaf_ai.entry_paths import validate_entry_id

from . import analogy
from .store import _check, _collection_source


def _literal(text):
    """Match a contiguous substring, preserving punctuation and spacing."""
    return text.replace("\r\n", "\n").replace("\r", "\n").casefold()


@dataclass
class _Scan:
    partial: bool = False
    # Avoid surfacing an already selected excerpt a second time through its
    # parent article, including a quote the owner previously dismissed.
    selected: dict = field(default_factory=dict)
    blocked: set = field(default_factory=set)
    versions: dict = field(default_factory=dict)
    invalid: set = field(default_factory=set)


def _personal(store, query, scan):
    if not store.path.exists():
        return []
    quotes = []
    with store._db() as db:
        excluded = store._excluded(db, query)
        for row in db.execute("SELECT * FROM expressions WHERE active=1 ORDER BY seq DESC"):
            if not store._source_valid(db, row):
                scan.partial = True
                continue
            quote = dict(store._quote(row), origin="personal")
            if quote["entry"]:
                scan.selected.setdefault(quote["entry"], set()).add(quote["text"])
                scan.versions[quote["entry"]] = row["raw_digest"]
                if quote["id"] in excluded:
                    scan.blocked.add(quote["entry"])
            quotes.append((quote, quote["id"] not in excluded))
    return quotes


def _entries(store, scan):
    # Use the collection's own index but never the global search path. In
    # particular a demo and the user's actual library must not be mixed.
    seen = set()
    root = store.root
    try:
        if (root / _entry_storage.JOURNAL_NAME).exists():
            scan.partial = True
            return
        path = _entry_storage.target_for_path(root, root / "index.jsonl")
        if not path.exists():
            scan.partial |= (root / "entries").exists() or (root / "raw").exists()
            return
        with path.open("rb") as lines:
            for line in lines:
                if not line.strip():
                    continue
                try:
                    item = _entry_storage.strict_json(line.decode("utf-8"), "index")
                    if not isinstance(item, dict):
                        raise ValueError
                    key = validate_entry_id(item.get("id"))
                    if key in seen:
                        raise ValueError
                    seen.add(key)
                    if item.get("status") in ("deleted", "source_unavailable"):
                        continue
                    yield key
                except (ValueError, _entry_storage.StorageStateError, RecursionError):
                    scan.partial = True
    except (OSError, _entry_storage.StorageStateError):
        scan.partial = True


def _passages(text, query):
    """Return exact slices, never a search snippet with added ellipses."""
    # Textareas convert CRLF to LF. Map the match back to the original bytes.
    if "\n" in query or "\r" in query:
        expr = r"(?:\r\n?|\n)".join(re.escape(line) for line in re.split(r"\r\n?|\n", query))
        for hit in re.finditer(expr, text, re.IGNORECASE):
            yield hit.start(), hit.group(), False
        return
    needle = _literal(query)
    for part in re.finditer(r"[^\r\n]+", text):
        line = part.group()
        start = part.start() + len(line) - len(line.lstrip())
        piece = line.strip()
        if not piece:
            continue
        if len(piece) > 800:
            # Do not infer a relation using a window cut in mid-sentence.
            covered = 0
            for hit in re.finditer(re.escape(query), piece, re.IGNORECASE):
                if hit.end() <= covered:
                    continue
                left = max(0, hit.start() - 120)
                covered = hit.end() + 120
                yield start + left, piece[left:covered], False
            continue
        direct = needle in _literal(piece)
        # A note immediately before or after the quote may retract it.
        # Never include that adjacent private text in the returned excerpt.
        context = text[max(0, start - 240):part.end() + 240]
        yield start, piece, not direct and not analogy.unsafe_context(context)


def _collection(store, query, scan):
    for key in _entries(store, scan):
        try:
            body, digest, title = store._document(key)
        except (ValueError, OSError, RecursionError, _entry_storage.StorageStateError):
            scan.partial = True
            if key in scan.versions:
                scan.invalid.add(key)
            continue
        if key in scan.versions and scan.versions[key] != digest:
            scan.partial = True
            scan.invalid.add(key)
        if not body.strip() or "\x00" in body:
            scan.partial = True
            continue
        selected = scan.selected.get(key, ())
        for offset, text, safe in _passages(body, query):
            if any(text in excerpt for excerpt in selected):
                continue
            # The owner sends back an opaque selection ID. Recompute this
            # from the current source before writing. Never trust client text.
            identity = json.dumps([key, digest, title, query, offset, text])
            ref = hashlib.sha256(identity.encode()).hexdigest()
            quote = dict(origin="collection", id=ref, text=text, entry=key, source=title,
                         speaker="unknown", kind="quote", at=None, saved=None,
                         message=f"原文节选 · 第 {offset+1} 字起", raw_digest=digest)
            eligible = safe and key not in scan.blocked and not any(e in text for e in selected)
            yield quote, eligible


def _recheck(store, scan, query, matches, suggestion):
    """Validate the few finalists after scanning, outside the slow ranking path."""
    def safe_passage(body, text):
        start = body.find(text)
        return (start >= 0 and body.find(text, start + 1) < 0
                and not analogy.unsafe_context(body[max(0, start - 240):start + len(text) + 240]))

    def current(quote, *, proposed=False):
        key = quote["entry"]
        if key in scan.invalid:
            return False
        try:
            if quote["origin"] == "personal":
                with store._db(lock_entries=bool(key)) as db:
                    row = db.execute("SELECT * FROM expressions WHERE id=? AND active=1",
                                     (quote["id"],)).fetchone()
                    if not row:
                        return False
                    document = store._document(key) if key else None
                    if not store._source_valid(db, row, document=document):
                        scan.invalid.add(key)
                        return False
                    if proposed and quote["id"] in store._excluded(db, query):
                        return False
                    return not key or not proposed or safe_passage(document[0], row["text"])
            body, digest, title = store._document(key)
            if digest == quote["raw_digest"] and title == quote["source"]:
                return not proposed or safe_passage(body, quote["text"])
            scan.invalid.add(key)
            return False
        except (ValueError, OSError, _entry_storage.StorageStateError):
            if key:
                scan.invalid.add(key)
            return False

    verified = [q for _, q in matches if current(q)]
    if len(verified) != len(matches):
        scan.partial = True
    if suggestion and not current(suggestion["quote"], proposed=True):
        scan.partial = True
        suggestion = None
    if scan.invalid:
        verified = [q for q in verified if q["entry"] not in scan.invalid]
        retire = scan.invalid.intersection(scan.versions)
        if retire:
            with store._db() as db:
                for key in retire:
                    db.retire(key, scan.versions[key])
    return verified, suggestion


def _find(store, query, scope):
    _check(query)
    needle = _literal(query.strip())
    if scope not in ("personal", "all") or not needle or len(query) > 4096:
        raise ValueError("Invalid lookup")
    scan = _Scan()
    personal = _personal(store, query, scan)
    matches = []

    def candidates():
        yield from personal
        if scope == "all":
            yield from _collection(store, query, scan)

    def analogies():
        for quote, eligible in candidates():
            text = _literal(quote["text"].strip())
            if needle in text:
                # Prefer a verbatim complete note, then most recent excerpts.
                rank = (text != needle, quote["origin"] != "personal")
                matches.append((rank, quote))
                matches.sort(key=lambda item: item[0])
                del matches[5:]
            elif eligible and not matches:
                yield quote

    # Always finish the scope scan, even if the matcher can short circuit.
    passages = analogies()
    suggestion = analogy.select(query, passages)
    for _ in passages:
        pass
    verified, selected = _recheck(store, scan, query, matches, None if matches else suggestion)
    return dict(scope=scope, partial=scan.partial, matches=verified, suggestion=selected)


def _public(quote):
    if quote.pop("raw_digest", None):
        quote["source"] = _collection_source(quote["entry"], quote["source"])


def lookup(store, query, scope):
    result = _find(store, query, scope)
    for quote in result["matches"]:
        _public(quote)
    if result["suggestion"]:
        _public(result["suggestion"]["quote"])
    return result


def capture(store, query, scope, id, mode):
    """Only accept a choice still available in the requested owner view."""
    _check(query, id)
    if mode not in ("quote", "link", "dismiss", "restore") or scope not in ("personal", "all"):
        raise ValueError("Invalid choice")
    if mode == "restore":
        return store.hide_suggestion(query, id, restore=True)
    result = _find(store, query, scope)
    suggestion = result["suggestion"]
    if suggestion and suggestion["quote"]["id"] == id:
        quote = suggestion["quote"]
        if mode == "dismiss" and quote["origin"] == "personal":
            return store.hide_suggestion(query, id)
        if mode == "link":
            return store.capture(quote, query=query, suggestion=suggestion)
    elif mode == "quote":
        quote = next((q for q in result["matches"] if q["id"] == id), None)
    else:
        raise LookupError
    if mode == "quote" and quote and quote["origin"] == "collection":
        return store.capture(quote, query=query)
    raise LookupError

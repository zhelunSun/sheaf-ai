"""Owner-managed idea threads and narrowly scoped reads over a separate local DB."""
from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path

from sheaf_ai import _entry_storage
from sheaf_ai.entry_paths import validate_entry_id

_SCHEMA = """
CREATE TABLE IF NOT EXISTS expressions (
    seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, source TEXT NOT NULL,
    message TEXT NOT NULL, speaker TEXT NOT NULL, kind TEXT NOT NULL,
    text TEXT NOT NULL, at TEXT, saved TEXT NOT NULL, entry TEXT, raw_digest TEXT,
    revision INTEGER NOT NULL, active INTEGER NOT NULL,
    UNIQUE(source,message,revision)
);
CREATE TABLE IF NOT EXISTS links (
    id TEXT PRIMARY KEY, question TEXT NOT NULL, reason TEXT NOT NULL,
    limitation TEXT NOT NULL, proposer TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS members (
    link TEXT REFERENCES links ON DELETE CASCADE,
    expression TEXT REFERENCES expressions(id), position INTEGER NOT NULL,
    PRIMARY KEY(link,expression)
);
CREATE INDEX IF NOT EXISTS by_expression ON members(expression);
CREATE TABLE IF NOT EXISTS stances (
    seq INTEGER PRIMARY KEY, link TEXT REFERENCES links ON DELETE CASCADE,
    evidence TEXT REFERENCES expressions(id), action TEXT NOT NULL,
    scope TEXT, recorded TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS grants (
    digest TEXT PRIMARY KEY, link TEXT REFERENCES links ON DELETE CASCADE
);
PRAGMA user_version = 1;
"""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _check(*values):
    if any(not isinstance(v, str) or not v.strip() or "\x00" in v for v in values):
        raise ValueError("Expected non-empty text")


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _question_key(query):
    from .discovery import normalize

    return _digest(normalize(query))


def _collection_source(entry, title):
    """Keep source-wide deletion distinct across equal titles and owner notes."""
    return f"收藏 [{entry}] {title}"


def _excerpt_key(entry, digest, text):
    return "excerpt-" + _digest(f"{entry}\x00{digest}\x00{text}")[:32]


def _words(text):
    # Exact terms for Latin prose and overlapping pairs for unspaced Chinese.
    terms = set()
    for word in re.findall(r"[\u3400-\u9fff]+|[a-z0-9_]+", text.casefold()):
        if word.isascii():
            if len(word) > 1 and word not in {"the", "and", "what", "why", "is", "to", "of"}:
                terms.add(word)
        else:
            terms.update(word[i:i + 2] for i in range(len(word) - 1))
    return terms


class _Connection(sqlite3.Connection):
    """Keep observed source failures even when an owner operation rolls back."""

    def retire(self, entry, digest, ref=None):
        self.retired.add((entry, digest, ref))
        self.execute(
            "WITH stale AS (SELECT id FROM expressions WHERE entry=? AND raw_digest=? "
            "AND (? IS NULL OR id=?)) "
            "DELETE FROM grants WHERE link IN ("
            "SELECT link FROM members WHERE expression IN stale UNION "
            "SELECT link FROM stances WHERE evidence IN stale)",
            (entry, digest, ref, ref),
        )


class ThreadStore:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir)
        self.path = self.root / "idea-threads.sqlite3"

    @contextmanager
    def _db(self, *, write=False, lock_entries=False):
        if write:
            self.root.mkdir(parents=True, exist_ok=True)
        # A lookup may retire grants after discovering a stale Entry.
        mode = "rwc" if write else "rw"
        db = sqlite3.connect(self.path.absolute().as_uri() + "?mode=" + mode, uri=True,
                             factory=_Connection)
        try:
            db.retired = set()
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if write and version == 0:
                # A failed first owner selection must leave a readable empty
                # library, rather than a file with no tables and user_version 0.
                db.executescript("BEGIN IMMEDIATE;\n" + _SCHEMA + "\nCOMMIT;")
            elif version != 1:
                raise ValueError("Unsupported thread database version")
            db.execute("BEGIN IMMEDIATE")
            # Take the Entry lock after SQLite, as _source_valid does. Keep it
            # through commit when capturing a passage from an existing Entry.
            with _entry_storage.writer_lock(self.root) if lock_entries else nullcontext():
                db.execute("SAVEPOINT operation")
                try:
                    yield db
                except BaseException:
                    if db.retired and db.in_transaction:
                        db.execute("ROLLBACK TO operation")
                        for args in db.retired:
                            db.retire(*args)
                        db.commit()
                    raise
                db.commit()
        finally:
            db.close()

    def _document(self, entry):
        validate_entry_id(entry)
        try:
            with _entry_storage.writer_lock(self.root) as root:
                if (root / _entry_storage.JOURNAL_NAME).exists():
                    raise ValueError("Pending Entry recovery")
                metadata = _entry_storage.target_for_path(
                    root, root / "entries" / entry[:7] / f"{entry}.json"
                )
                raw = _entry_storage.target_for_path(root, root / "raw" / f"{entry}.txt")
                record = _entry_storage.strict_json(metadata.read_text(encoding="utf-8"), "Entry")
                if (isinstance(record, dict) and record.get("id") == entry
                        and record.get("status") not in ("deleted", "source_unavailable")):
                    # Bind the grant to this file generation, including same-text replacements.
                    info = raw.stat()
                    body = raw.read_bytes().decode("utf-8")
                    generation = (info.st_ino, info.st_mtime_ns)
                    title = record.get("title")
                    label = title.strip() if isinstance(title, str) and "\x00" not in title else ""
                    return body, _digest(f"{generation}:{body}"), label or entry
        except (OSError, ValueError, RecursionError, _entry_storage.StorageStateError):
            pass
        raise ValueError("Entry source unavailable")

    def _raw(self, entry):
        return self._document(entry)[:2]

    def _source_valid(self, db, row, *, document=None):
        if row["entry"] is None:
            return True
        try:
            _, digest, title = document if document is not None else self._document(row["entry"])
            if digest == row["raw_digest"]:
                # Only desk captures use the article title as a verified source.
                # CLI sources can be independent, user-defined labels.
                if (row["source"] != _collection_source(row["entry"], title)
                        and row["kind"] == "quote"
                        and row["message"] == _excerpt_key(row["entry"], digest, row["text"])):
                    db.retire(row["entry"], digest, row["id"])
                    return False
                return True
        except ValueError:
            pass
        # A moved file can later reappear with exactly the same fingerprint.
        db.retire(row["entry"], row["raw_digest"])
        return False

    def save(self, text, source, message, speaker="unknown", kind="note", at=None, entry=None,
             replaces=None, *, create_only=False):
        _check(text, source, message)
        if speaker not in ("author", "assistant", "other", "unknown"):
            raise ValueError("Invalid speaker")
        if kind not in ("note", "proposal", "quote", "question"):
            raise ValueError("Invalid expression kind")
        if at is not None:
            _check(at)
            timestamp = at[:-1] + "+00:00" if at.endswith("Z") else at
            if datetime.fromisoformat(timestamp).tzinfo is None:
                raise ValueError("Include a timezone in the source timestamp")
        with self._db(write=True) as db:
            raw_digest = None
            if entry is not None:
                raw, raw_digest = self._raw(entry)
                if text not in raw:
                    raise ValueError("Excerpt must match the stored raw text")
            key = (source, message)
            rows = db.execute(
                "SELECT * FROM expressions WHERE source=? AND message=? "
                "ORDER BY revision DESC", key
            ).fetchall()
            for row in rows[:1] if create_only else rows:
                if row["speaker"] != speaker or (replaces and not row["active"]):
                    continue
                if (row["text"], row["kind"], row["entry"], row["raw_digest"], row["at"]) == (
                    text, kind, entry, raw_digest, at
                ):
                    return {"id": row["id"], "revision": row["revision"], "saved": False,
                            "current": bool(row["active"])}
            if rows and create_only:
                raise ValueError("This request was already used for another note")
            if replaces is not None and (not rows or rows[0]["id"] != replaces):
                raise ValueError("Revision conflict: review current history")
            if rows and rows[0]["speaker"] != speaker and replaces is None:
                raise ValueError("Use a distinct message key or --replaces to correct attribution")
            if rows:
                previous = rows[0]["id"]
                self._invalidate(db, previous)
                db.execute("UPDATE expressions SET active=0 WHERE id=?", (previous,))
            ref = secrets.token_hex(12)
            revision = len(rows) + 1
            db.execute(
                "INSERT INTO expressions(id,source,message,speaker,kind,text,at,saved,entry,"
                "raw_digest,revision,active) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
                (ref, *key, speaker, kind, text, at, _now(), entry, raw_digest, revision)
            )
            return {"id": ref, "revision": revision, "saved": True, "current": True}

    @staticmethod
    def _invalidate(db, expression):
        # Removing a supporting event must never resurrect an earlier acceptance.
        db.execute("DELETE FROM links WHERE id IN (SELECT link FROM members WHERE expression=?)",
                   (expression,))
        db.execute("DELETE FROM grants WHERE link IN (SELECT link FROM stances WHERE evidence=?)",
                   (expression,))
        db.execute("UPDATE stances SET evidence=NULL, scope=NULL, action='unknown' WHERE evidence=?",
                   (expression,))

    def forget(self, source):
        _check(source)
        with self._db(write=True) as db:
            rows = db.execute("SELECT id FROM expressions WHERE source=?", (source,)).fetchall()
            for row in rows:
                self._invalidate(db, row["id"])
            db.execute("DELETE FROM expressions WHERE source=?", (source,))
            return {"removed": len(rows)}

    @staticmethod
    def _quote(row):
        return {k: row[k] for k in ("id", "source", "message", "speaker", "kind", "at",
                                    "saved", "revision", "text", "entry")}

    def history(self, source, message=None):
        if not self.path.exists():
            return []
        with self._db() as db:
            rows = db.execute("SELECT * FROM expressions WHERE source=? AND (? IS NULL OR message=?) "
                              "ORDER BY seq", (source, message, message))
            return [dict(self._quote(r), current=bool(r["active"])) for r in rows
                    if self._source_valid(db, r)]

    def _require(self, db, ref):
        row = db.execute("SELECT * FROM expressions WHERE id=?", (ref,)).fetchone()
        if row is None or not row["active"] or not self._source_valid(db, row):
            raise ValueError("Expression missing or superseded")
        return row

    def link(self, question, refs, reason, limit, proposer="assistant"):
        _check(question, reason, limit)
        if proposer not in ("author", "assistant"):
            raise ValueError("Invalid proposer")
        if not refs or isinstance(refs, str) or len(set(refs)) != len(refs):
            raise ValueError("Select distinct expressions")
        with self._db(write=True) as db:
            return self._link(db, question, refs, reason, limit, proposer)

    def _link(self, db, question, refs, reason, limit, proposer):
        ref = secrets.token_hex(12)
        db.execute("INSERT INTO links VALUES(?,?,?,?,?,?)",
                   (ref, question, reason, limit, proposer, _now()))
        for position, expr in enumerate(refs):
            self._require(db, expr)
            db.execute("INSERT INTO members VALUES(?,?,?)", (ref, expr, position))
        return {"id": ref}

    @staticmethod
    def _excluded(db, query):
        key = _question_key(query)
        excluded = set()
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dismissals'").fetchone():
            excluded.update(r[0] for r in db.execute(
                "SELECT expression FROM dismissals WHERE question_key=?", (key,)
            ))
        # Do not resurface a superseded decision as a fresh, context-free suggestion.
        excluded.update(r[0] for r in db.execute("SELECT evidence FROM stances WHERE evidence IS NOT NULL"))
        for member in db.execute(
            "SELECT m.expression,l.question,EXISTS(SELECT 1 FROM stances s WHERE s.link=l.id) "
            "FROM members m JOIN links l ON m.link=l.id"
        ):
            if member[2] or _question_key(member[1]) == key:
                excluded.add(member[0])
        return excluded

    def _suggest(self, db, query):
        from .discovery import suggest

        excluded = self._excluded(db, query)
        rows = db.execute("SELECT * FROM expressions WHERE active=1 ORDER BY seq DESC")
        quotes = [self._quote(row) for row in rows
                  if row["id"] not in excluded and self._source_valid(db, row)]
        result = suggest(query, quotes)
        return dict(result, query=query) if result else None

    def discover(self, query):
        """Owner-only lookup. Client grants never confer discovery access."""
        _check(query)
        if not self.path.exists():
            return None
        with self._db() as db:
            return self._suggest(db, query)

    def _capture_entry(self, db, quote):
        entry, selected_title = quote.get("entry"), quote.get("source")
        text, digest = quote.get("text"), quote.get("raw_digest")
        _check(entry, selected_title, text, digest)
        source = _collection_source(entry, selected_title)
        # A second selection must never revise another passage from the same article.
        message = _excerpt_key(entry, digest, text)
        row = db.execute(
            "SELECT * FROM expressions WHERE source=? AND message=? AND active=1",
            (source, message),
        ).fetchone()
        try:
            body, current, title = self._document(entry)
        except ValueError:
            db.retire(entry, digest)
            raise
        if current != digest:
            db.retire(entry, digest)
            raise ValueError("Entry changed since lookup")
        if selected_title != title:
            if row is not None:
                db.retire(entry, digest, row["id"])
            raise ValueError("Title changed since lookup")
        if text not in body:
            raise ValueError("Excerpt does not match the current Entry")
        if row is not None:
            if (row["text"], row["entry"], row["raw_digest"], row["speaker"], row["kind"]) != (
                text, entry, digest, "unknown", "quote"
            ):
                raise ValueError("Selection has already been revised")
            return row["id"]
        ref = secrets.token_hex(12)
        db.execute(
            "INSERT INTO expressions(id,source,message,speaker,kind,text,at,saved,entry,"
            "raw_digest,revision,active) VALUES(?,?,?,'unknown','quote',?,NULL,?,?,?,1,1)",
            (ref, source, message, text, _now(), entry, digest),
        )
        return ref

    def capture(self, quote, *, query, suggestion=None):
        """Persist an owner selection issued by lookup, with an optional private link."""
        _check(query)
        if suggestion is not None:
            reason, limit = suggestion.get("reason"), suggestion.get("limitation")
            _check(reason, limit)
        with self._db(write=True, lock_entries=True) as db:
            if quote.get("origin") == "collection":
                ref = self._capture_entry(db, quote)
            elif quote.get("origin") == "personal":
                ref = quote.get("id")
                _check(ref)
            else:
                raise ValueError("Unknown selection origin")
            selected = self._quote(self._require(db, ref))
            if suggestion is None:
                return {"quote": selected, "saved": None}
            if ref in self._excluded(db, query):
                # Only an exact retry of an unchanged single-passage link is safe.
                prior = db.execute(
                    "SELECT l.id FROM links l JOIN members m ON m.link=l.id "
                    "WHERE m.expression=? AND l.question=? AND l.reason=? AND l.limitation=? "
                    "AND l.proposer='assistant' "
                    "AND NOT EXISTS (SELECT 1 FROM members WHERE link=l.id AND position<>0) "
                    "AND NOT EXISTS (SELECT 1 FROM stances WHERE link=l.id)",
                    (ref, query, reason, limit),
                ).fetchone()
                if not prior:
                    raise ValueError("Suggestion is no longer available")
                link = prior["id"]
            else:
                link = self._link(db, query, [ref], reason, limit, "assistant")["id"]
            view = self._view(db, link)
            if view is None or view["quotes"] != [selected]:
                raise ValueError("Selection changed during save")
            return {"quote": selected, "saved": self._summary(view)}

    @staticmethod
    def _dismiss(db, query, expression, *, restore):
        db.execute("CREATE TABLE IF NOT EXISTS dismissals (question_key TEXT NOT NULL, "
                   "expression TEXT REFERENCES expressions(id) ON DELETE CASCADE, "
                   "PRIMARY KEY(question_key,expression))")
        args = (_question_key(query), expression)
        if restore:
            return db.execute("DELETE FROM dismissals WHERE question_key=? AND expression=?",
                              args).rowcount
        return db.execute("INSERT OR IGNORE INTO dismissals VALUES(?,?)", args).rowcount

    def hide_suggestion(self, query, expression, *, restore=False):
        """Apply a previously verified owner's choice to one active revision."""
        _check(query, expression)
        with self._db(write=True) as db:
            self._require(db, expression)
            self._dismiss(db, query, expression, restore=restore)
            return {"ok": True}

    def decide(self, query, expression, action, *, include_saved=False):
        """Re-evaluate against the current sources in the same transaction as the decision."""
        _check(query, expression)
        if action not in ("keep", "dismiss", "restore"):
            raise ValueError("Unknown suggestion action")
        with self._db(write=True) as db:
            if action == "restore":
                count = self._dismiss(db, query, expression, restore=True)
                return {"restored": count}
            current = self._suggest(db, query)
            if not current or current["quote"]["id"] != expression:
                return None
            if action == "dismiss":
                self._dismiss(db, query, expression, restore=False)
                return {"dismissed": True}
            decision = self._link(db, query, [expression], current["reason"], current["limitation"], "assistant")
            if include_saved:
                # Read back this exact selection in the write transaction. Failed
                # readback must roll back the link as well.
                view = self._view(db, decision["id"])
                if view is None:
                    raise ValueError("Selection changed during save")
                decision["saved"] = self._summary(view)
            return decision

    def unlink(self, ref):
        with self._db(write=True) as db:
            result = db.execute("DELETE FROM links WHERE id=?", (ref,))
            return {"removed": result.rowcount}

    def stance(self, ref, evidence, action, scope):
        if action not in ("accept", "correct", "withdraw"):
            raise ValueError("Invalid stance action")
        _check(scope)
        return self._record(ref, evidence, action, scope)

    def withdraw(self, ref):
        return self._record(ref, None, "withdraw", None)

    def _record(self, ref, evidence, action, scope):
        with self._db(write=True) as db:
            if not self._view(db, ref):
                raise ValueError("Thread unavailable")
            if evidence is not None:
                row = self._require(db, evidence)
                if row["speaker"] != "author" or row["kind"] != "note":
                    raise ValueError("Use an explicit author note as evidence")
            elif action != "withdraw":
                raise ValueError("Author evidence required")
            previous = db.execute("SELECT evidence,action,scope FROM stances WHERE link=? ORDER BY seq DESC",
                                  (ref,)).fetchone()
            if previous and tuple(previous) == (evidence, action, scope):
                return {"id": ref, "changed": False}
            if evidence and db.execute(
                "SELECT 1 FROM stances WHERE link=? AND evidence=?", (ref, evidence)
            ).fetchone():
                raise ValueError("Stale decision: use a fresh author note")
            db.execute("INSERT INTO stances(link,evidence,action,scope,recorded) VALUES(?,?,?,?,?)",
                       (ref, evidence, action, scope, _now()))
            db.execute("DELETE FROM grants WHERE link=?", (ref,))
            return {"id": ref, "changed": True}

    def _view(self, db, ref, token=None, *, preview=False):
        if token is not None:
            allowed = db.execute("SELECT 1 FROM grants WHERE digest=? AND link=?",
                                 (_digest(token), ref)).fetchone()
            if not allowed:
                return None
        link = db.execute("SELECT * FROM links WHERE id=?", (ref,)).fetchone()
        if not link:
            return None
        rows = db.execute("SELECT e.* FROM members m JOIN expressions e ON m.expression=e.id "
                          "WHERE m.link=? ORDER BY m.position", (ref,)).fetchall()
        if not rows or any(not r["active"] or not self._source_valid(db, r) for r in rows):
            return None
        result = dict(link)
        result["quotes"] = [self._quote(r) for r in rows]
        events = []
        owner = token is None and not preview
        order = "ORDER BY seq" if owner else "ORDER BY seq DESC LIMIT 1"
        for event in db.execute("SELECT * FROM stances WHERE link=? " + order, (ref,)):
            record = {"action": event["action"], "scope": event["scope"], "recorded": event["recorded"]}
            if event["evidence"]:
                try:
                    record["evidence"] = self._quote(self._require(db, event["evidence"]))
                except ValueError:
                    if not owner:
                        return None
                    record = {"action": "unknown"}
            events.append(record)
        result["stance"] = events[-1] if events else {"action": "unknown"}
        if owner:
            result["changes"] = events
        return result

    def read(self, ref, *, token=None):
        if not self.path.exists():
            return None
        with self._db() as db:
            return self._view(db, ref, token)

    def preview(self, ref):
        if not self.path.exists():
            return None
        with self._db() as db:
            return self._view(db, ref, preview=True)

    def grant(self, ref):
        with self._db(write=True) as db:
            if not self._view(db, ref, preview=True):
                raise ValueError("Thread unavailable")
            token = secrets.token_urlsafe(32)
            db.execute("INSERT INTO grants VALUES(?,?)", (_digest(token), ref))
            return {"id": ref, "token": token}

    def revoke(self, ref):
        with self._db(write=True) as db:
            return {"revoked": db.execute("DELETE FROM grants WHERE link=?", (ref,)).rowcount}

    @staticmethod
    def _summary(view):
        result = {k: view[k] for k in ("id", "question", "reason", "limitation", "proposer")}
        result["quote"] = view["quotes"][0]
        result["stance"] = {k: v for k, v in view["stance"].items() if k != "evidence"}
        return result

    def recall(self, query, *, token=None):
        _check(query)
        if not self.path.exists():
            return None
        terms = _words(query)
        best = None
        top = 0
        with self._db() as db:
            if token is None:
                refs = db.execute("SELECT id FROM links ORDER BY created DESC")
            else:
                refs = db.execute("SELECT link FROM grants WHERE digest=?", (_digest(token),))
            for row in refs:
                view = self._view(db, row[0], token)
                if not view:
                    continue
                question = view["question"]
                combined = " ".join([question, view["reason"]] + [q["text"] for q in view["quotes"]])
                overlap = terms & _words(combined)
                exact = query.strip().casefold() == question.strip().casefold()
                if not exact and (not overlap or len(overlap) * 2 < len(terms)):
                    continue
                score = 1 + len(overlap) + 2 * len(terms & _words(question)) + 100 * exact
                if score > top:
                    top = score
                    best = self._summary(view)
        return best

    def export(self):
        if not self.path.exists():
            return []
        with self._db() as db:
            return [view for row in db.execute("SELECT id FROM links ORDER BY created")
                    if (view := self._view(db, row[0]))]

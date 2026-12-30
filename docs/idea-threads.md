# Idea threads (local Alpha candidate)

Save a few exact words now. Later, connect them to a question and carry the
selected evidence into another conversation. This preview runs offline with
explicitly selected excerpts. The owner can enter a connection suggested by
an assistant. The desk can find unlinked notes directly. The separate
recall command matches terms against connections you have already kept.

## Try discovery in a browser

Run `sheaf thread desk` to open a Chinese-language demo on a random loopback
port with four synthetic examples. Try changing the question, revealing
the original wording, saving a connection, looking up a saved connection
or dismissing a suggestion. Stop with Ctrl+C. The temporary examples and
edits disappear on normal exit. Keeping a connection immediately shows the
saved quotation, its original question and the current stance. Use
“查找已留的联系” to retrieve it again. Use `--no-browser` to open the printed URL
yourself. Keep that URL private because it contains this session's key.

Use `sheaf thread desk --library` explicitly for the owner's local thread
database. New notes are saved under the source 随手记. The page can save
notes and connections, so keep it with the owner. The restricted MCP server
still exposes only previously granted connections. Saving a suggested link
leaves the author's stance unknown and creates no grants.

### Look up a passage before making a connection

1. Enter a continuous phrase from a note or excerpt. The desk checks current
   revisions and returns up to five matching passages. Case and line ending
   differences are ignored. Punctuation and internal spacing matter. A
   paraphrased request for a fact can miss even when the fact is present.
2. Select **也查全部收藏** to scan indexed local articles too. A new question
   starts with the personal scope. Only checked raw text can be a quotation.
   A partial search is marked when unreadable or invalid material is detected.
   Files missing from the index may still be invisible. Each expansion scans
   the collection and may be slow. No embedding or model service is involved.
3. In the absence of a literal match, the desk may show one analogy. It
   considers dependence on assistance, a metric versus its outcome, a changed
   assumption, and faster averages with slower tail cases. It can miss
   negation or a distant correction. Verify the source before relying on it.
   Long lines over 800 characters are searched for literal excerpts only.
4. **只摘录这段** stores the displayed passage as a quotation. **摘录并保留联系**
   also stores the question, reason and limitation. Both actions verify the
   source again and save to the same local database. To find the passage
   next time, reopen the same library and search for words from the quotation.
   Removing the connection leaves its excerpt searchable. A changed source
   may require a new selection. The speaker of an article is unknown by default.

The private desk shows the resolved path under **查看资料库位置**. Set
`SHEAF_DATA_DIR` to that absolute path when starting from another directory.
The existing CLI `discover` and `recall` and restricted MCP server retain
their separate behavior. Expanding a desk search never expands an MCP grant.
For a reproducible browser check see [offline replays](../evals/idea-threads/README.md).

For the same workflow in a terminal, run `sheaf thread discover "QUESTION"`.
Given a returned `quote.id`, use `sheaf thread keep "QUESTION" ID` or
`sheaf thread dismiss "QUESTION" ID`. Each action checks the current suggestion
before writing. Restore a dismissed pairing with `sheaf thread restore "QUESTION" ID`.
Dismissals apply to one normalized question and one expression revision.
The optional dismissals table stores a question digest and an expression ID.
Earlier versions ignore this table. The owner can still use `recall` for
existing links, including those with a recorded stance.

Discovery scans current source-verified excerpts on demand. It excludes
stance evidence, excerpts on links with decision history and matches already
linked to that question. Local rules look for shared language or three
relationships (learning with help, metrics versus outcomes, changing
assumptions). Ambiguous ties may return nothing. The rules miss many
paraphrases and can confuse unrelated meanings. See the
[failure cases and architecture](../evals/idea-threads/README.md).

## Try it

From a checkout with this version installed, run `python examples/idea_threads.py`.
The example uses made-up conversations and a disposable directory. It shows
a suggestion, a quotation, limited agreement, a correction and revoked access.

For an owner session in PowerShell, use a private data directory outside
the project. Set the same absolute directory for subsequent sessions.
These examples use synthetic text. Pipe private text as UTF-8 into
`save` without `--text` to keep it out of command history.

```powershell
$env:SHEAF_DATA_DIR = Join-Path $env:USERPROFILE ".sheaf/idea-demo"
$env:SHEAF_LOAD_DOTENV = "0"
$a = sheaf thread save --source practice --message 1 --speaker author --text "I got stuck without hints." | ConvertFrom-Json
$b = sheaf thread save --source class --message 7 --speaker assistant --kind proposal --text "Try a new problem." | ConvertFrom-Json
$link = sheaf thread link --question "Can I solve this alone?" --refs $a.id $b.id --reason "Hints may mask a gap." --limit "Check whether the tools changed." | ConvertFrom-Json
sheaf thread recall "solve this alone"
sheaf thread read $link.id
$c = sheaf thread save --source review --message 1 --speaker author --text "Try it only on a new example." | ConvertFrom-Json
sheaf thread stance $link.id --evidence $c.id --action accept --scope "New examples only"
sheaf thread preview $link.id
```

- Use a distinct source/message pair for each utterance. Repeating identical
  input returns its existing ID. Changed text creates a revision. For an
  intentional revert or a speaker correction, pass `--replaces CURRENT_ID`.
  Revisions retire dependent links. `history SOURCE [--message KEY]` shows
  still-verifiable versions. Use `--at` with an ISO timestamp including a
  time zone if known. Missing original times stay unknown.
- Add `--entry ENTRY_ID` to check a selected passage against the existing
  Entry and its stored raw text. Supply the exact excerpt, including line
  endings. Each later read checks the source again. A replaced file can
  require re-selection even when its words are unchanged.
- The first selected expression is the lead quote. `--proposer` defaults
  to `assistant`. Only an explicit owner command associates an author's
  note with a decision. Check the meaning yourself. The tool checks the
  speaker and kind, and cannot infer agreement. Use a fresh note with
  `--action correct` for a change of mind. `withdraw REF` clears endorsement.
- `unlink REF` removes a connection, retaining the originals. `forget SOURCE`
  removes that entire source from the thread database, including its revisions,
  invalidating dependent links or judgments. This includes all notes if you
  name the shared source 随手记. Desk excerpts use a title prefixed with the
  article ID to keep identically titled sources separate. Upstream chats, legacy Entries,
  earlier exports and copies already delivered remain under separate control.

## Give a second assistant access

Inspect `sheaf thread preview REF` before granting access. It includes the
question, rationale, limitation, selected quotes and their source labels,
and the current decision with its evidence. Use non-sensitive source labels.
Run `sheaf thread grant REF` privately to obtain a bearer token. Configure
a dedicated stdio server in a trusted launcher with:

- command `python`, arguments `-m sheaf_ai.threads.server`
- environment `SHEAF_DATA_DIR` set to the owner's absolute data directory
  and `SHEAF_THREAD_TOKEN` set to the token for this connection.

Keep the token out of chat, source control and logs. Give the assistant only
the protocol stream. A client with shell access as the owner, direct file
access or the general Sheaf endpoint can have broader powers. Use host
isolation when the client is untrusted. The two tools are
`sheaf_thread_recall(query)` and `sheaf_thread_read(ref)`. A miss or a
denied read yields JSON null. Changes to the stance invalidate previous
grants. `sheaf thread revoke REF` retires every token for that link for
subsequent requests. A read that detects a missing or changed Entry retires
affected grants. Changes completely reversed between checks can go unnoticed.

## Storage and rollback

The separate `idea-threads.sqlite3` in the data directory stores plaintext
and token digests. SQLite serializes writes. The service needs write access
to retire stale grants and to coordinate legacy Entry reads. Close clients
and stop writes before backing up. Revoke grants before making a backup
intended for restore. Restore offline, clear old grants before reconnecting
clients, and recheck Entry excerpts. `sheaf thread export` emits private JSON
of available connections with their decision histories. Use `history` for
unlinked material. To roll back, remove the dedicated client registration,
keep a private copy of the database and return to the earlier package.
The earlier collection format needs no migration.

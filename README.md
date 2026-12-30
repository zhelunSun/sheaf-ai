<p align="center">
  <b>English</b> | <a href="README_CN.md">中文</a>
</p>

<p align="center">
  <img src="assets/logo.png" alt="Sheaf Logo" width="360">
</p>

<h1 align="center">Sheaf</h1>

<p align="center"><b>Set a thought aside. Pick it up later with the original words, the counterexample, and what changed your mind.</b></p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="License: Apache 2.0"></a>
  <a href="https://github.com/zhelunSun/sheaf-ai/actions/workflows/ci.yml"><img src="https://github.com/zhelunSun/sheaf-ai/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/sheaf-ai/"><img src="https://img.shields.io/pypi/v/sheaf-ai.svg" alt="PyPI"></a>
</p>

---

You remember what you decided. Can you find the objection that almost changed your mind?

**Sheaf** stores selected excerpts locally. Ask a new question and it can bring back one passage, a possible connection, and a reason the analogy might break down. Keep the connection, revise your view or give another assistant access to just that thread.

> “the privilege of forgetting” — Vannevar Bush, [As We May Think, section 8](https://www.w3.org/History/1945/vbush/vbush8.shtml), 1945.

## Try Idea Threads (0.8 Alpha candidate)

Idea Threads requires the [Alpha source branch](https://github.com/zhelunSun/sheaf-ai/tree/codex/idea-threads). The [v0.7.0 release](https://github.com/zhelunSun/sheaf-ai/releases/tag/v0.7.0) has no `thread` command. Use a fresh Python 3.10+ virtual environment. If you already have the branch open, start at the install step.

```bash
git clone --branch codex/idea-threads https://github.com/zhelunSun/sheaf-ai.git
cd sheaf-ai
python -m pip install -e .
sheaf --version
sheaf thread desk
```

The Chinese-language demo runs offline with synthetic data and needs no API key. Select **换个例子** until you see 4 / 4, then expand the search to local articles with **也查全部收藏**. The desk reports that the delivery note is missing and shows a separate analogy about page loading times.

Choose **只摘录这段** to save the passage or **摘录并保留联系** to keep the question and explanation too. Search for `最慢的那 1%` to find it in your excerpts. Saving a suggestion neither endorses it nor grants any access. Stop the server with Ctrl+C to clear the demo.

**To keep notes between sessions**, use `sheaf thread desk --library`. Confirm the folder under **查看资料库位置**. Set `SHEAF_DATA_DIR` to the same absolute path if you work from different directories. [Access and storage](docs/idea-threads.md)

### Which search uses embeddings?

| Alpha command | What it searches | How it works |
| --- | --- | --- |
| `sheaf thread desk` | Notes and excerpts, plus indexed local articles when you expand a search | Looks for a continuous phrase first. If none matches, local rules can offer one analogy. Both scopes run without embeddings or model calls. |
| `sheaf search "query" --json` | Collected articles and notes (Entries) | Combines keyword ranking with optional semantic scores. Check `semantic_backend`, `degraded` and `reason` in the output. |
| `sheaf crystallize --semantic "query"` | Knowledge cards | Uses a separate card embedding index. |

The desk often misses paraphrases. In [one independent synthetic test](evals/idea-threads/README.md) it found 4/4 literal targets and none of 18 designated analogies. Building an Entry index leaves desk results unchanged.

For optional Entry embeddings, configure an [embedding endpoint](.env.example) and run `sheaf search-index --rebuild`. The embedding client reads `OPENAI_API_KEY` by default. For other providers, check `EMBEDDING_API_KEY_ENV`, `EMBEDDING_BASE_URL` and `EMBEDDING_MODEL`. Indexing and semantic queries can send text to that provider and incur charges.

## Collection and search with v0.7.0

Use a separate environment for this release. If you installed the Alpha branch, skip the package installation below.

**1 · Install and configure the provider**

```bash
python -m pip install sheaf-ai==0.7.0
sheaf config setup     # choose a provider for classification and summaries
```

**2 · Optionally connect a client such as Codex**

```bash
sheaf setup --target codex --dry-run  # preview the config for your client
sheaf setup --target codex            # apply it
```

**3 · Save and retrieve a note**

```bash
sheaf collect --text "Test independent recall after removing hints."
sheaf search "independent recall"                # full-text search in v0.7.0
sheaf list                                       # inspect saved entries
```

No Sheaf account or hosted storage is required. Sheaf stores your collection locally and sends model requests to the provider you configure. For the Alpha commands below, use the source checkout.

> **Claude Code with uvx (published package)**
> ```bash
> claude mcp add sheaf -- uvx --from sheaf-ai sheaf-mcp
> ```
> `uvx` is the npm-style runner (`brew install uv` / `winget install astral-sh.uv`). Then set a key via `uvx --from sheaf-ai sheaf config setup`.

## Why

Saved articles, papers, repositories, and tutorials are difficult to reuse in an
agent workflow. A bookmark can tell you where a page was; it cannot tell an
agent which source supports a claim or how that claim changed.

The current alpha collects and searches sources, and can optionally turn them into source-linked cards. The next step is to show that this helps with real tasks, reduces repeated searching, and preserves the distinction between a source's claims and your own judgment. No minimum collection size or card generation is required to start using saved sources.

## Features

| | What it does |
|---|---|
| 🌾 **Save sources** | Paste a link or note. Sheaf fetches, cleans, classifies, and preserves its source. Existing quality/source checks are heuristic signals, not fact verification. |
| 🔎 **Find material again** | Keyword and optional semantic retrieval, with explicit diagnostics when indexes are stale or unavailable. |
| 🤖 **Use your agent** | Supported MCP clients can search the library and read saved sources. Whether an agent uses them correctly still needs task-level checking. |
| ✨ **Optional knowledge cards** | Distill related entries into source-linked cards; original entries remain usable on their own. |
| 🧭 **Experimental version governance** | Constrained knowledge transitions and immutable history. This is separate from ordinary card generation; evidence strength is a heuristic, not a probability. |
| 🔒 **Local-first** | Knowledge files stay local; no Sheaf account or telemetry. Model-backed steps use the provider you configure. |

### Crystallize — curated sources into reusable claims

`sheaf crystallize` organizes related sources into reusable, source-linked cards.
Generated claims still need checking for the intended task. Example output:

```
$ sheaf crystallize AI
✨ 5 knowledge cards crystallized:
  📌 RAG faces retrieval relevance challenges
     RAG systems heavily depend on retrieval quality; errors degrade output reliability.
  📌 CRAG framework improves RAG robustness
     CRAG introduces a retrieval evaluator, web search augmentation, and document decomposition.
```

Each batch card carries **evidence tracing** (which sources contributed), **topic provenance**, and **tags**. Semantic-search across all of them with `sheaf crystallize --semantic "query"`.

<details>
<summary>Technical guarantees and experimental evidence</summary>

The experimental evidence ledger uses schema 4. It records algorithm and
governance versions and evidence-use IDs, checks quotation or character-span
identity, and can replay older ledgers. `evidence-rule-v3` derives non-duplicate groups only from a shared
`source_key`, a trusted full SHA-256 evidence digest, or a persisted
`exact`/`near_duplicate` relation; ordinary self-declared provenance never
overrides deduplication. Those groups are not automatically treated as
independent corroboration: the rules count at most one
independent source and the corroboration bonus is disabled. A local append-only provenance
registry now binds admin attestations to the exact Entry, origin, and full
evidence digest. Missing, conflicting, corrupt, or revoked records fail closed
to tier `U`; active records can grant source tier, primary/authority scope and
correction relations. Its SHA-256 chain is integrity evidence, not identity
authentication. Historical v1/v2 scores replay unchanged. This does not claim
that an LLM policy or confidence probability has already been calibrated:

```bash
sheaf memory apply --request transition.json
sheaf memory snapshot --topic "Agent memory"
sheaf memory history --topic "Agent memory"
```

See [the product and evaluation proposal](docs/EVIDENCE-GOVERNED-MEMORY-PROPOSAL.md) and the frozen [G0-G3 protocol](evals/evidence-governed-memory/PROTOCOL.md) for the implemented/proposed boundary.
The deterministic executor scenario is independently replayable with
`python evals/evidence-governed-memory/run_executor_acceptance.py`; it checks
provenance, idempotency, contest preservation, official correction, and audit
history without pretending to be an LLM-quality benchmark.

SPLIT and NOOP have an auditable preview-first decision-trace protocol. The
production evidence-ledger adapter commits a SPLIT's UPDATE + CREATE, receipt,
and head compare-and-swap through one file replacement. Its execution-manifest
hash binds the exact operations, evidence, target head, policy versions, and
idempotency identity, so a retry cannot substitute a different plan. The
decision and evidence ledgers remain separate files: receipt-first
reconciliation makes that boundary recoverable, not a cross-file transaction.

The broader [architecture and evaluation contract](docs/ARCHITECTURE-AND-EVALUATION.md)
describes supporting algorithms, their maturity, and the experiments still
required for comparative claims. Product priorities follow the
[current plan](docs/NEXT-PHASE-PLAN.md).

### Retrieval evidence snapshot

The first frozen retrieval experiment contains 22 Entries and 36 queries. Its
manifest locks corpus, query, and evaluator-only qrels hashes, and rankings are
produced before qrels are loaded. The checked-in local-LSA run is a classical
TF-IDF/SVD baseline—not a neural embedding result. Development selection chose
`linear-0.25 @ 0.4`; held-out Recall@5 is `0.9375`, MRR `1.0`, nDCG@5 `0.9498`,
and no-answer FPR `1.0`. It did not outperform keyword retrieval and did not
solve abstention. A later query-support-v3 post-hoc regression on the already
inspected labels reached Recall@5 `1.0`, nDCG@5 `0.9698`, and FPR `0.0`; this is
not a blind effectiveness result. A live embedding run was not produced because
credentials were unavailable. See the [frozen retrieval report](evals/retrieval-frozen/README.md).

The current relevance gate is a backend/version-specific experimental signal,
not a probability or portable threshold. If semantic retrieval degrades,
production search returns to the keyword-coverage scale.

</details>

## Connect Your Agent

`sheaf setup` configures the ordinary library MCP server. Pass an explicit target for Claude Code, Codex, Cursor, Windsurf or WorkBuddy. Claude Code and Codex also receive usage instructions.

```bash
sheaf setup --target claude          # ~/.claude.json + ~/.claude/skills/sheaf-guide.md
sheaf setup --target codex           # ~/.codex/config.toml + ~/.codex/AGENTS.sheaf.md
sheaf setup --target cursor          # .cursor/mcp.json
sheaf setup --target windsurf        # .windsurf/mcp.json
sheaf setup --target workbuddy       # ~/.workbuddy/mcp.json
sheaf setup --target codex --dry-run # preview without writing
```

For read-only access to a single chosen connection, use the [dedicated Idea Threads server](docs/idea-threads.md#give-a-second-assistant-access). Keep that client isolated from ordinary library access, your shell and local files.

The ordinary library MCP server lists **4 core tools** by default — `sheaf_collect`, `sheaf_search`, `sheaf_crystallize`, `sheaf_get_card` — and keeps the default prompt surface lean. 10 more, including the three evidence-memory tools, remain reachable via the CLI or explicit MCP `tools/call`; re-expose all 14 with `SHEAF_MCP_TOOLS=all`. Full tool matrix + rationale: [Issue #91](https://github.com/zhelunSun/sheaf-ai/issues/91). Setup details: [docs/mcp-setup.md](docs/mcp-setup.md).

Agents can also **browse** the knowledge base read-only via MCP Resources — `sheaf://entries/recent`, `sheaf://entries/{id}`, `sheaf://entries/{id}/raw`, `sheaf://stats`, `sheaf://tags` (`resources/list` / `resources/read`). Spec: [docs/agent-query-spec.md](docs/agent-query-spec.md).

## Commands

```bash
sheaf help                       # grouped command overview
sheaf thread desk                # temporary demo
sheaf thread desk --library      # persistent local notes and excerpts
sheaf collect <url> | --text "…" # save a link or a pasted note to the collection
sheaf search <query>             # hybrid Entry search (results show id + diagnostics)
sheaf search-index --rebuild     # explicitly build/rebuild Entry embeddings
sheaf list [--page N]            # browse entries, paginated
sheaf get <id>                   # full detail of one entry
sheaf crystallize <topic>        # crystallize knowledge cards from a topic
sheaf memory apply --request FILE # apply a validated evidence transition
sheaf memory snapshot            # read active and contested memory state
sheaf memory history             # inspect immutable transition history
sheaf stats | tags | weekly | insights | urgent
sheaf mcp                        # start the MCP server (stdio)
```

Run `sheaf <cmd> --help` for per-command options.

<details>
<summary><b>Agent-native: semantic exit codes</b></summary>

Sheaf returns typed exit codes so agents can branch on error type instead of parsing stderr:

| Code | Name | Meaning |
|------|------|---------|
| 0 | `SUCCESS` | completed successfully |
| 1 | `PARTIAL` | partial success (e.g. batch with skips) |
| 2 | `DUPLICATE` | entry already exists (dedup skip) |
| 3 | `QUALITY` | quality gate rejected the input |
| 4 | `NETWORK` | network / API connectivity failure |
| 5 | `CONFIG` | missing key, invalid URL, bad config |
| 6 | `LLM` | LLM API failure (rate limit, bad response) |
| 7 | `STORAGE` | file I/O / storage failure |

Structured CLI errors include `exit_code` and `exit_code_name`. `error_type` and `hint` are optional.
</details>

## Privacy & Local-First

**Sheaf stores your corpus locally. Model requests go to the configured provider.**

- `SHEAF_DATA_DIR` takes priority. With a `.git`, `.env` or `.sheaf` marker in the current directory, Sheaf uses `./data/`. Otherwise it uses `~/.sheaf/data`.
- LLM calls go to **your** chosen API provider — nothing routed through Sheaf
- No telemetry, no analytics, no accounts
- Collections use local text, Markdown and JSON/JSONL. Idea Threads uses `idea-threads.sqlite3` in the same folder. See the [export and restore plan](docs/PRODUCT-FEATURES.md#pf-06--export-and-restore-a-minimal-local-library).

## Configuration

`sheaf config setup` stores chat provider settings and keys in `~/.sheaf/config.json`. Keep that file private. The [provider registry](sheaf_ai/providers.py) defines the following chat model defaults.

| Provider | Key env var | Default model |
|---|---|---|
| OpenAI | `OPENAI_API_KEY` | `gpt-4o` |
| DeepSeek | `DEEPSEEK_API_KEY` | `deepseek-chat` |
| SiliconFlow | `SILICONFLOW_API_KEY` | `deepseek-ai/DeepSeek-V3.2` |
| Together AI | `TOGETHER_API_KEY` | `meta-llama/Llama-3.3-70B-Instruct-Turbo` |
| Groq | `GROQ_API_KEY` | `llama-3.3-70b-versatile` |

```bash
sheaf config use --provider deepseek  # save the preference in config.json
sheaf config list                    # show configured providers
```

The saved default alone may not select the chat client at runtime. Set `DEFAULT_PROVIDER` explicitly in the process environment (for example, `DEFAULT_PROVIDER=deepseek`) before starting Sheaf. Configure the embedding provider separately.

<details>
<summary><b>Advanced: env vars / <code>.env</code> (CI or temporary use)</b></summary>

Sheaf auto-reads a `.env` file in your working directory (see [.env.example](.env.example)). Or set per-shell — the only OS difference is the syntax:

```bash
# macOS / Linux
export OPENAI_API_KEY=sk-...
# Windows PowerShell:   $env:OPENAI_API_KEY="sk-..."
# Windows CMD:          set OPENAI_API_KEY=sk-...
export OPENAI_BASE_URL=https://api.openai.com/v1   # optional — for non-OpenAI endpoints
```
</details>

## Architecture

```
note or selected excerpt → Idea Threads → owner lookup → optional scoped read
source → collect and normalize → Entry → retrieve → agent
                                  ↓
                     source bundle → crystallize → KnowledgeCard
                                  ↓
new evidence → validated transition → event ledger → current card version
```

| Module | Purpose |
|---|---|
| `sheaf_ai/` | Core — pipeline, storage, search, CLI, MCP server, crystallize engine |
| `sheaf_cards/` | Knowledge card engine — base types, embeddings, generation |
| `prompts/` | LLM prompt templates (classify, summarize, crystallize) |
| `sheaf_ai/threads/` | Local desk, source verification, thread storage and scoped MCP reads |
| `data/` | Default project library (gitignored) |

See [Architecture and Evaluation](docs/ARCHITECTURE-AND-EVALUATION.md) for the
application/domain/infrastructure boundaries and staged development plan.

## Requirements

- **Python 3.10+**
- A provider key for model processing or embedding generation
- Playwright Chromium *(optional, JS-heavy sites)*: `pip install -e ".[browser]" && playwright install chromium`

## Development

```bash
git clone --branch codex/idea-threads https://github.com/zhelunSun/sheaf-ai.git
cd sheaf-ai
python -m pip install -e ".[dev]"
python -m pytest tests/ -q
python evals/core-algorithms/run_offline_eval.py --compact
python evals/idea-threads/review_analogies.py
python -m ruff check sheaf_ai/ tests/ sheaf_cards/
```

Extras: `.[dev]` for local dev, `.[server]` for the HTTP API, `.[browser]` for Playwright fetching.

## Status & Chrome Extension

Sheaf is early alpha. We are testing when an earlier thought helps someone
continue a task, and when it is better to stay quiet. [Development plan](docs/NEXT-PHASE-PLAN.md).

The [experimental Chrome extension](extension/README.md) collects HTTP(S) pages and searches the ordinary library. The extension and Python package have independent version numbers. For local testing, use both from the same checkout. Install `python -m pip install -e ".[server]"` from this checkout, run `sheaf serve`, and load `extension/` unpacked in Chrome's developer mode. Use the popup or `Alt+Shift+S`.

**Try it:** choose a question you are already working on, save a few relevant sources, and ask your agent to use them for a comparison or explanation. Check whether the sources and conclusions help. Share friction or useful outcomes in an issue or discussion.

> ⭐ If Sheaf saves you time, a star on [GitHub](https://github.com/zhelunSun/sheaf-ai) helps others find it.

## License

[Apache 2.0](LICENSE)

---

*A **sheaf** is a bundle of harvested grain. In mathematics, a [sheaf](https://en.wikipedia.org/wiki/Sheaf_(mathematics)) attaches local data to open sets and glues them into a global picture. Sheaf the tool does both: gather selected sources into coherent bundles, ready for agents to retrieve, inspect, and reuse.*

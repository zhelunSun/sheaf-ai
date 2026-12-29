# Contributing to Sheaf

Thanks for helping improve Sheaf. The project is early alpha, so small, focused changes are easiest to review.

## Development Setup

```bash
git clone https://github.com/zhelunSun/sheaf-ai.git
cd sheaf-ai
python -m venv .venv
# Activate .venv with the command for your shell before installing.
python -m pip install -e ".[dev]"
```

On PowerShell, activate with `.venv\Scripts\Activate.ps1`; on a POSIX shell,
use `source .venv/bin/activate`. Alternatively, invoke the environment's Python
directly. The `dev` extra includes the classical retrieval benchmark backend
(scikit-learn), optional-template test support (Jinja2), HTTP tests, and build tools.
Installing only the runtime package is not sufficient for the complete test suite.

Optional extras:

```bash
python -m pip install -e ".[server]"   # HTTP API
python -m pip install -e ".[browser]"  # Playwright fetch fallback
```

## Checks

Run these before opening a PR:

```bash
python -m pytest tests -q -ra
python -m ruff check --config pyproject.toml sheaf_ai sheaf_cards tests
python -m build
python scripts/release/check_version.py --dist dist
```

On locked-down Windows environments, pytest may need an explicit workspace temp directory:

```bash
python -m pytest tests -q --basetemp .pytest-tmp
```

CI covers Python 3.10–3.12 on Linux and Python 3.12 on Windows, including fresh-wheel
installation and stdio MCP smoke on both platforms. Tests isolate their data; do
not point test commands at a personal knowledge library. Do not globally disable
dotenv loading for the entire suite: an installation test intentionally checks
loading a temporary `.env`. Run in a clean checkout without personal credentials.

Skipped checks remain visible with `-ra`. Live-model experiments and the opt-in
legacy subprocess journeys are separate from the default suite. A pinned
tokenizer asset and directory-symlink support also depend on the environment;
missing prerequisites are not passing results. For a validation receipt, retain
the full test summary together with `python --version` and
`python -m pip list --format=freeze --exclude-editable`, plus the source commit and
working-tree diff. Explicit Ruff configuration prevents unrelated parent-directory
settings from changing the repository's checks.

For the file-write protocol, recovery procedure and deployment limits, see
[Local reliability and recovery](docs/LOCAL-RELIABILITY.md).

## Pull Requests

Use the [version lifecycle](docs/RELEASE-LIFECYCLE.md) to distinguish
development snapshots, test builds and releases. Tie each milestone to a
user outcome. For Idea Threads the current outcome is picking up an earlier
thought with its source, revision history and access limits intact.

- Keep changes scoped to one behavior or subsystem.
- Add or update tests for user-visible behavior.
- Do not commit local data, API keys, private planning docs, or agent memory.
- Keep public docs consistent with actual commands, versions, and test counts.
- Follow the release and nightly merge rules in [docs/RELEASE-LIFECYCLE.md](docs/RELEASE-LIFECYCLE.md).

## Commit Messages

Use [Conventional Commits](https://www.conventionalcommits.org/) with an Issue reference:

```
feat: [#42] add YouTube video metadata extractor
fix: [#67] fallback to BM25 when embedding service unavailable
docs: update test badge count after nightly run
refactor: extract SPA fetcher into standalone module
chore: add .sandbox-test/ to .gitignore
```

**Rules:**

- One commit per Issue. Do not bundle multiple unrelated Issues into one commit.
- Always reference the Issue number (`#42` or `[Issue #42]`).
- Nightly/automated commits use the `nightly:` prefix with Issue reference.
- Scope is optional: `feat(extension): ...`, `fix(search): ...`.

## Issues

Well-structured Issues help contributors pick up work independently.

### Language Policy

- **Issue titles**: English, using Conventional Commit prefix (`fix:`, `feat:`, `refactor:`, `docs:`, etc.)
- **Issue body**: English as primary language. Chinese supplementary notes are allowed below the English content.
- **PR titles / changelog / release notes**: English
- **Commit messages**: English
- **Internal planning / personal notes**: Should NOT be filed as public issues. Use private Projects or internal docs instead.

### Labels

Every open issue must have **at least one type label** and optionally a priority label.

**Type labels (required):**

| Label | Color | Purpose |
|-------|-------|---------|
| `bug` | 🔴 | Real bugs that affect users |
| `enhancement` | 🔵 | New features or improvements |
| `release-blocker` | 🔴 | Blocks current release — must fix before shipping |
| `research` | 🟡 | Exploratory — no short-term delivery commitment |
| `internal` | ⚪ | Internal planning — not user-facing (business plans, personal workflow, thesis) |
| `needs-validation` | 🟡 | Code complete but awaiting real-data / manual verification |
| `documentation` | 🔵 | Doc improvements |
| `refactor` | 🟣 | Code structure improvements |
| `good first issue` | 🟢 | Suitable for new contributors |

**Priority labels:**

| Label | Meaning |
|-------|---------|
| `P0` | Must have — blocks release |
| `P1` | Important — should have soon |
| `P2` | Nice to have — backlog |

**Scope taxonomy:** record these fields in the issue body. A repository label may
mirror a value only after that label is actually configured.

- `journey/*`: `recover-evidence`, `build-brief`, `revise-knowledge`, `agent-reuse`
- `capability/*`: `ingestion-source`, `retrieval`, `crystallization`,
  `knowledge-evolution`, `agent-interface`, `platform-evaluation`
- `module/*`: add only when code ownership needs to be explicit

### Milestones

Every open issue **must** use a milestone that already exists in the repository.
Current planning is organized around these outcomes; do not invent a release
number or assume an unconfigured milestone solely to classify work:

| Planning outcome | Purpose |
|-----------|---------|
| `algorithm-evidence` | Current — align production paths and establish reproducible evidence |
| `integrated-policy` | Automatic evidence-transition policy after offline gates pass |
| `product-validation` | Repeated user reuse, trust, and value validation |
| `scale-distribution` | Storage, collaboration, and distribution after bottlenecks are proven |
| `backlog` | Unscheduled — grooming queue |

If the matching outcome milestone has not been created, use the existing
`backlog` milestone and record the planning outcome in the issue body. Release
versions are attached only after an outcome has a confirmed scope.

### Issue Template

**Required fields:**

| Field | Description |
|-------|-------------|
| **Context** | Why this Issue exists (user pain point, feature gap, etc.) |
| **Task List** | `- [ ]` checklist of concrete steps |
| **Acceptance Criteria** | How to verify the Issue is done |

**Example:**

```markdown
## Context
Users sharing Chinese platform links (e.g., mp.weixin.qq.com) get empty content because the SPA fetcher doesn't detect these domains.

## Tasks
- [ ] Add WeChat MP URL pattern to `collectors/url_patterns.py`
- [ ] Add Playwright fallback for `.qq.com` domains
- [ ] Add test for WeChat article extraction

## Acceptance Criteria
- [ ] `sheaf collect "https://mp.weixin.qq.com/s/..."` returns non-empty content
- [ ] Test passes on CI
```

### Automation Comment Style

When automated agents (nightly dev, bots) comment on issues, use a professional, neutral tone:

```markdown
Status: implemented in commit abc1234
Validation: 829 tests passed, manual verification pending
Next action: close after live data validation
```

**Do NOT use:**
- Personal address ("Sir", "老板")
- Informal claims ("已完成", "建议关闭") without evidence
- Internal-only context that external contributors can't understand

## Branches

- `main` — stable, always passing tests
- `nightly/YYYY-MM-DD` — automated nightly development branches, merged via fast-forward

## Security and Privacy

Sheaf is local-first. Do not add telemetry, remote sync, or external service calls without explicit user action and clear documentation.

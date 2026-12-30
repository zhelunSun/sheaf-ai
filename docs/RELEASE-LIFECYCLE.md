# Sheaf Release Lifecycle

Sheaf is early alpha. The goal of this lifecycle is to keep `main` installable while allowing fast nightly development.

## Branches and Versions

| Surface | Meaning |
|---|---|
| `main` | Releasable trunk. It should pass tests, lint, build, and CLI smoke checks. |
| `nightly/YYYY-MM-DD` | Integration branch for automated or assisted development. It is not a release channel. |
| `0.x.y.devN` | Internal development snapshot. Identify a build by its version and commit SHA. Publishing is blocked. |
| `0.x.yaN` | Alpha preview. Interfaces may still move. |
| `0.x.ybN` | Beta preview. Core workflows should work and public contracts should remain compatible. |
| `0.x.yrcN` | Release candidate. Bugfix-only unless a blocker appears. |
| `0.x.y` | Release. |

Sheaf uses SemVer-shaped versions with Python-compatible pre-release suffixes.

## From an idea to a version

1. Give the milestone one user-visible outcome, the cases that would block
   it, and an explicit boundary. Link the scoped PR to that milestone.
   A milestone tracks work. A release tag selects a distribution.
2. On a development branch use `X.Y.Z.devN` in `pyproject.toml` and add
   `### X.Y.Z development` under `## [Unreleased]` in the changelog. Record
   the commit and CI run for each preview. Increment N before distributing
   distinct snapshots to testers so installers can distinguish them.
3. Each PR names its base, gives a normal path and a counterexample, and
   explains compatibility and recovery. Run the relevant local checks once.
   CI checks the assembled change. A reviewer verifies the failure independently.
4. Before alpha, review the full difference against main, including inherited
   changes from stacked branches. Build and test the integrated commit.
   Advance to beta after the workflow is usable end to end, then freeze features
   for the release candidate. Keep experimental ranking changes behind
   offline evaluation until their gain repeats on new cases.
5. For each approved release, give the version its own newest changelog
   heading, verify the artifacts, then follow the [release checklist](RELEASE-CHECKLIST.md).
   The tag must match the project version and be reachable from main.
   Roll back by reinstalling the last verified wheel and retaining local data.
   A published tag stays fixed. Corrections get a new version.

## Merge Gate

Before a nightly branch can merge to `main`, maintainers should run:

```bash
python -m pytest tests -q --basetemp .pytest-tmp
python -m ruff check sheaf_ai sheaf_cards tests scripts/smoke-pre-release.py scripts/llm_depth_test.py scripts/release
python -m build
python scripts/release/check_version.py --dist dist
wheel="$(find dist -maxdepth 1 -type f -name '*.whl' -print -quit)"
python scripts/release/smoke_fresh_wheel.py --wheel "$wheel"
git diff --check
git ls-files internal .workbuddy .learnings data dist sheaf_ai.egg-info .env requirements.txt
git ls-files scripts
```

The first `git ls-files` command must print nothing. The second may only list the reviewed `scripts/smoke-pre-release.py` helper, `scripts/llm_depth_test.py` profile driver, and files under `scripts/release/`. Local data, private planning docs, agent memory, build artifacts, secrets, and ad hoc scripts must not be tracked.

The profile driver is linted here, but running it is a separate exploratory activity that requires an explicit model budget; even its dry-run mode can make model calls.

For the full pre-release checklist, see [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md).

## Public Contracts

Changes to these surfaces need tests and documentation:

- CLI command names and machine-readable output.
- MCP tool names, arguments, and result shapes.
- HTTP routes and JSON response shapes.
- Local storage paths and schemas.
- Knowledge card public JSON projection.

The browser extension is currently experimental and versioned independently from the Python package.

## Automation

The scheduled nightly review workflow may test and report on nightly branches, but it must not merge, tag, publish, or push `main`. Scheduled runs skip the latest nightly branch when its head is more than seven days old; a manual dispatch may still review an older branch deliberately.

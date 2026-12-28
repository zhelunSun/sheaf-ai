# Finding a past thought from a different subject

Run `python evals/idea-threads/replay.py` on a checkout. Each synthetic case
lists an ID, group, question, two excerpts and the expected choice (a, b,
or null). The label is a reviewer's judgment. Negative examples include
explicit denials and homonyms. The examples are now visible development data.

## What the prototype does

The owner explicitly asks a question. The thread store filters inactive
revisions, missing sources, previous decisions, existing links and dismissals
before matching. The local matcher generates lexical and relationship
candidates, then chooses one or abstains. A hint shows its original wording,
attribution, rationale and a possible limitation. Only the owner's keep action
creates a link, after a fresh check. The existing owner-controlled grant and
read-only MCP handoff remain downstream.

The implementation scans a small library under the existing SQLite transaction.
Measure lock time and corpus size before expanding to larger collections.
Future slow semantic work belongs outside this transaction. Read a scoped
snapshot first and check the selected revision and permissions again on return.

## Diagnostic results

A second reviewer prepared 21 synthetic cases after reviewing the implementation.
The engine was frozen for that exercise. The first 23 development cases used
during iteration are excluded. The 21-case run matched 12 choices.

| Group | Expected choice matched |
| --- | ---: |
| Help versus independent performance | 2/4 |
| Metric versus outcome | 1/4 |
| Changed assumptions | 3/4 |
| Direct retrieval | 2/2 |
| Expected abstentions | 4/7 |

Five analogies were missed and one distractor won. Three negative cases
produced suggestions. In J1 the matcher preferred a note about changing button
colors to a note about rising exposure with flat payments. In L2 the same word
“pitch” described a violin and an investor presentation.

The target entered the rule candidate set for 7/12 analogy questions when
all 42 excerpts were pooled. This is coverage before ranking. Multiple
analogies can be defensible in that larger pool. In a separate one-off check,
an agent given both original choices in shuffled order, without answer labels,
matched 21/21 including abstentions. That check supplied the relevant passage
on every positive case. It does not measure retrieval, explanation quality,
personal usefulness or an integrated model feature.

## What to compare next

1. Keep this baseline. On a fresh set compare lexical, local semantic, and
   relation-based candidates at the same top-k and reading budget. Compare
   each channel and their union. Record omissions before ranking.
2. On the same candidates compare simple ranking to a scoped semantic reader.
   Require a grounded correspondence between two passages, a condition under
   which it fails, or abstention. Check negation, role and later corrections
   before rendering. No online processing is enabled in this preview.
3. Evaluate wrong attribution, retrieval after revocation and duplicate writes
   as independent release blockers. Look for a real use that changed a question
   or saved a search. A warm response to a synthetic analogy is insufficient.

References: [analogy mining](https://arxiv.org/abs/1706.05585),
[QMD retrieval](https://github.com/tobi/qmd),
[Graphiti temporal provenance](https://github.com/getzep/graphiti),
[AnaloBench](https://github.com/JHU-CLSP/AnaloBench) and
[LongMemEval](https://github.com/xiaowu0162/LongMemEval).
These are design references. No repository code, model weights or external
benchmark data are required by this diagnostic.

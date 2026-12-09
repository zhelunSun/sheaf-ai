# Why a Windows stdio session committed 658 MiB at startup

On 2026-12-09, 11 Sheaf stdio connections on one Windows machine accounted for
7.07 GiB of private committed memory and about 354 MiB of working set in total.
Each connection had a small Python launcher and a separate worker. Private
commit measures memory for which Windows must provide backing. The working set
measures pages resident in physical memory at the time of sampling.

## Where the cost came from

Registering the search tool imported `sheaf_ai.search`, then
`retrieval_service`, then `entry_embeddings`, whose top-level NumPy import
initialized OpenBLAS. Card embeddings also imported NumPy at module scope.
Starting the server with an empty data directory reproduced the cost before
the first search. These sequential runs used the same Windows Python 3.12
environment, empty data, and no model calls.

| Worker stage | Original, default threads | Original, one thread | Updated, one thread |
| --- | ---: | ---: | ---: |
| Python baseline, private MiB | 7.4 | 7.3 | — |
| After explicitly importing NumPy, private MiB | 627.7 | 17.2 | — |
| After tool discovery, private MiB | 657.6 | 46.8 | 41.4 |
| After tool discovery, working set MiB | 60.8 | 59.3 | 52.6 |

Setting only `OPENBLAS_NUM_THREADS=1` on the original worker reduced private
commit by 610.8 MiB at discovery. During the NumPy import, the default process
thread count rose from 4 to 23. With the override it stayed at 4. This isolates
the cost associated with initializing the multithreaded backend. The probe
did not measure the split between individual native allocations.

## What changed

Entry and card embedding code now import NumPy at the point of vector work.
Discovery, listing entries and keyword searches can finish before OpenBLAS
starts. On Windows the stdio entry point sets a default of one OpenBLAS
thread, preserving an explicit operator setting. This second change matters
when a session actually performs its first vector operation. The two savings
overlap: deferring the import already avoids the pool during discovery.
An independent client using the updated server read an empty library at
41.0 MiB of worker private commit, about 94% below the original 657.5 MiB.

## Retrieval and lifecycle checks

A fixed local workload used 1,000 entries with 768-dimensional synthetic
vectors and exercised the production entry index. Each setting ran four
builds and twelve queries. With one versus twenty threads, the first build
including the NumPy import took 162.1 versus 161.3 ms. The median of the
remaining three builds was 33.7 versus 35.5 ms. The first query took 28.5
versus 29.4 ms; the remaining eleven had medians of 5.6 versus 6.3 ms.
All twelve ordered top-five results matched. Final private commit, including
the benchmark data, was 112.0 versus 722.7 MiB. Larger matrices and different
BLAS builds need their own measurements.

In an isolated Codex client, disabling Sheaf started zero Python processes.
Enabling it exposed four tools. The worker was still alive twelve seconds
after unsubscribing from the chat and exited when the client closed.
Separately, three direct stdio probes exited within 0.06 seconds of input EOF.
The longer-term desktop session retention policy remains unmeasured.

The process-level regression runs discovery, list and keyword calls in a fresh
interpreter and checks that NumPy stays unloaded. On Windows it checks both
the default thread count setting and preservation of an override. Run it with
`python -m pytest tests/test_mcp.py -k stdio_lightweight_requests`.
The isolated full suite on this change recorded 2,057 passes and 22 skips.

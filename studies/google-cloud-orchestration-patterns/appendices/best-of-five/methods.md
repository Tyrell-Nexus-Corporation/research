# How we tested patch selection

The [protocol](evidence/protocol.md) defines a paired experiment, not a search for the best number of agents. We fixed the six tasks, budgets, timing, selector, and hidden scoring before the first candidate. The opening [run record](evidence/visible.jsonl) hashes the protocol and executable files. This is a local record, not an independently timestamped preregistration. We followed the [publication charter](../../../../CHARTER.md) by defining a result that could count against the recommendation and keeping failed attempts in the denominator.

## What the builder saw

Each task replaces one SQL query, with no schema or index changes. Gemma saw the requirement, the schema and index, the starting query, a worked example, and a description of the visible timing workload. It did not see the Python reference answers for other inputs, hidden data, or another independent proposal. The six tasks use the same synthetic account and entry tables but ask different questions. They were chosen for variety within one local run, not sampled from issue trackers. None comes from the earlier review experiments.

The single-attempt comparison uses the first of the five independent answers. The revising builder also starts from that exact answer. It then receives its preceding conversation, its actual visible results, and the number of its best visible turn. It can retain an earlier version. The independent calls receive none of that history. Both five-turn strategies get five generations and five evaluations, with the same per-turn ceilings. Sharing the first draw makes the comparison paired and avoids paying three times for the same answer. The [archived messages, responses, and token counts](evidence/visible.jsonl) show the difference in actual consumption.

## Which version to keep

The [visible selector](evidence/measure.py) first requires exact result rows on an example and a larger database. It ranks surviving queries by their measured speed relative to the starting SQL. If more than one falls within 3% of the fastest by the protocol's ratio rule, the earliest turn wins. No valid query means no pick. The [lock](evidence/lock.json) records all choices and the digest of the completed visible log. The [hidden scorer](evidence/holdout.py) checks the digest and reconstructs every choice before it can open a new output file. It cannot change the choices.

The [fixture generator and Python reference](evidence/fixtures.py) specify the expected rows, including duplicate counts and nulls. The visible timing data contain 960 events across 80 accounts. One unseen database has 1,450 events and 28 accounts; events cluster on one account and in a narrow time band. The other has 760 events and 640 accounts spread across a wider time range. Eleven smaller hidden databases cover empty tables, missing values, ties, and seeded variations. The starting SQL was checked against the reference on every database before generation. [Controls](evidence/test_controls.py) include hand-calculated answers, wrong values, wrong types, duplicate rows, a tie, and no eligible selection.

Queries ran against fresh in-memory SQLite databases with fixed indexes and `ANALYZE` statistics. A read-only authorizer restricts statements to the fixture tables and permitted functions. Each timed run includes statement preparation and fetching the result, not generating the database or comparing rows. Statements are not cached. After a warm-up, the harness alternates baseline and candidate order over seven paired rounds. It checks every execution's rows. The speedup is the median of seven paired time ratios, not the ratio between the two fastest observations. The logs preserve both batch sizes and the seven elapsed times for each statement. A valid query must meet the 1.50× target on **both** unseen timing databases. Repeated identical SQL within a task gets one hidden measurement, not another chance to clear the threshold.

## Cost by task

Of six tasks, the counts with any qualifying version and with a qualifying chosen version were respectively **2 and 2** for one attempt, **3 and 3** for five independent attempts, and **5 and 5** for revision. The independent selector gained one task over the first attempt but lost two relative to revision. It did not meet the protocol's criterion of beating both alternatives. The [complete results](evidence/results.json) name every qualifying turn in each strategy, including unchosen versions.

Each cell gives **input / output tokens; seconds to choose (seconds spent on visible checks and selection)**. Time includes assembling and rendering the public prompts and receiving the model output. The part in parentheses is included, not added again. Selection used no model calls. The [unrounded costs](evidence/results.json) include invalid queries. Totals come from those values rather than a sum of rounded rows.

| Task | One attempt | Five independent | One builder revising |
| --- | --- | --- | --- |
| Distinct values | 531 / 31; 2.00 (0.01) | 2,655 / 151; 10.10 (0.27) | 3,670 / 166; 11.70 (0.27) |
| Unflagged accounts | 528 / 25; 1.85 (0.04) | 2,640 / 214; 13.22 (0.15) | 3,708 / 162; 12.05 (0.19) |
| Latest entry | 554 / 93; 4.96 (0.06) | 2,770 / 407; 22.53 (0.18) | 4,366 / 463; 26.83 (0.16) |
| All tied maxima | 544 / 63; 3.82 (0.17) | 2,720 / 334; 20.36 (0.85) | 3,989 / 301; 20.04 (0.87) |
| Time-range total | 544 / 33; 2.29 (0.03) | 2,720 / 166; 11.34 (0.16) | 3,738 / 169; 12.69 (0.14) |
| Earlier entries | 558 / 56; 3.24 (0.03) | 2,790 / 226; 13.56 (0.19) | 4,332 / 287; 18.13 (0.39) |
| **All six** | **3,259 / 301; 18.16 (0.34)** | **16,295 / 1,498; 91.11 (1.79)** | **23,803 / 1,548; 101.45 (2.02)** |

The run made 54 physical calls because the strategies share the first answer on each task. All returned complete responses; 32 passed both visible checks and 22 did not. The server reported 36,839 input tokens, 2,745 output tokens, and zero cached prompt tokens. The lock was written at 06:39:40.731 UTC, and hidden scoring began at 06:39:40.862 UTC. Scoring 39 distinct query texts across tasks took 5.92 seconds of hidden evaluation, excluded from the costs of choosing. The span from the opening record to the end of hidden scoring was 180.471 seconds. Do not add the three strategy totals to estimate that span.

At speed targets of 1.40× and 1.50×, the selected counts were 2, 3, and 5 out of six (one, five, revising). At 1.60× they were 1, 2, and 4. On the concentrated workload the shared time-range query's seven paired speedups ranged from 1.49× to 1.57× around a median of 1.55×. These are repeated timings, not seven tasks. The single local run estimates neither sampling uncertainty for other task sets nor performance under concurrent generation.

## Replay the recorded run

From this study directory, run these commands with Python 3.11 or newer and SQLite. No model, network connection, or third-party Python package is needed. `--recheck` executes the saved statements for correctness but uses the recorded timings to reproduce the original decisions. It does not claim new wall-clock measurements are identical.

```sh
python3 -B evidence/test_controls.py -v
python3 -B evidence/report.py evidence --recheck
python3 -B evidence/crosscheck.py
```

The [independent tally](evidence/crosscheck.py) imports no study scorer. It recomputes the medians as exact fractions, applies the tie and qualification rules, and compares the choices, costs, and counts against the archive. This is a second calculation by the same research team, not an external replication.

As a diagnostic after scoring, we removed only the unassigned flagged row from the small hidden `boundaries` database. The required unflagged accounts stayed `(1, 4, 9)`. The independent pick then returned all three instead of none; the revision pick returned all three both times. This isolates the null-handling failure described in the article. It does not change the official fixture, selection, or score.

To repeat **inference** instead, supply the pinned local GGUF from the [source notes](sources.md). Start the server on an unused loopback port in one terminal. In another, use a new output directory and a CPU available to your process. The original used logical CPU 2 for SQL and a separate Vulkan inference process. Different hardware, database versions, model samples, or execution times can change which patch wins.

```sh
llama-server --offline --host 127.0.0.1 --port 49628 --model "$GGUF" \
  --alias gemma-4-E4B-it-Q4_K_M --ctx-size 4096 --parallel 1 \
  --device Vulkan0 --gpu-layers 99 --no-mmproj --no-webui --cache-ram 0 \
  --jinja --reasoning off --reasoning-budget 0
```

```sh
set -eu
OUT=$(mktemp -d "${TMPDIR:-$HOME/.cache}/best-five.XXXXXXXX")
taskset -c 2 python3 -B evidence/trial.py "$OUT" --port 49628
taskset -c 2 python3 -B evidence/holdout.py "$OUT"
taskset -c 2 python3 -B evidence/report.py "$OUT" --write --recheck
```

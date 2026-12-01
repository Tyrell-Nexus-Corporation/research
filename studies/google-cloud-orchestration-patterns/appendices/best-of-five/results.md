# Appendix: SQL choices by task

[Article: generating alternatives](../../README.md#3-generate-alternatives-then-test-the-one-you-would-keep) · [Protocol](evidence/protocol.md) · [Choices before hidden tests](evidence/lock.json) · [Scored candidates](evidence/results.json)

Each task had five independent attempts. The first also served as the single attempt and the starting point for the revising builder. The two five-turn strategies used the same visible selection rule. Repeated SQL counts as an attempt, not a distinct patch.

| Task | First attempt qualified? | Independent attempts passing visible checks | Independent attempts qualifying | Independent pick | Revision pick |
| --- | --- | ---: | ---: | --- | --- |
| Count distinct values per account | No | 1/5 | 1/5 | #5 qualified | Turn 2 qualified |
| Find accounts with no flagged entry | No | 3/5 | 0/5 | #2 failed | Turn 2 qualified |
| Find each account’s latest entry | No | 2/5 | 0/5 | #3 failed | Turn 4 failed |
| Return all entries tied for highest value | Yes | 5/5 | 5/5 | #1 qualified | Turn 1 qualified |
| Total entries within a time range | Yes | 5/5 | 5/5 | #1 qualified | Turn 1 qualified |
| Count earlier entries for each event | No | 0/5 | 0/5 | No pick | Turn 3 qualified |

The unflagged-accounts example returned no rows instead of accounts 1, 4, and 9. Removing only the unassigned flagged row from a diagnostic copy of the hidden database made the independent pick return all three accounts. The revising builder’s pick returned all three with and without that row. Neither the fixture nor the official score changed. [Recorded observations](evidence/hidden.jsonl) · [Diagnostic and replay](methods.md#replay-the-recorded-run).

The time-range query cleared the 1.50× target by a narrow margin: its median speedup was 1.55× on the more concentrated workload. At 1.60× all three strategies lost that task. The [cost table and sensitivity checks](methods.md#cost-by-task) give the full comparison.

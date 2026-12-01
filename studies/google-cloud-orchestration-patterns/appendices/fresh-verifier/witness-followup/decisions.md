# Appendix: decisions to block a patch

[Article: fresh review](../../../README.md#1-give-the-reviewer-a-fresh-conversation) · [Parent run](../README.md) · [Follow-up protocol](protocol.md) · [Decision ledger](results.json) · [Raw retries](run.jsonl)

Ten patches received four reviews each. The same 40 decisions appear under each rule below. A block requires an input on which the code violates the requirement; a reviewer can supply such an input and still get its expected result wrong.

| Rule | Blocks on defective patches (12 decisions) | Blocks on correct patches (28 decisions) |
| --- | ---: | ---: |
| Trust the rejection | 12 | 12 |
| Run the first example and check the expected result | 6 | 0 |
| Allow one retry, reporting only that the first objection was unsupported | 11 | 0 |
| Allow one retry, also reporting what the code returned | 11 | 0 |

![Testing examples eliminated all 12 false blocks. Either retry policy justified 11 of 12 blocks on defective patches.](figures/blocking-decisions.svg)

The 19 objections eligible for retry involved seven distinct patches. The two retry conditions were alternatives. With actual output, the reviewer supplied a failing input **and** the right expected answer on 6/7 retries concerning defective patches, against 4/7 with status alone. Both extra correct answers concerned the same increasing-run patch. On clean patches it withdrew 3/12 objections with execution detail and none with status alone. [Counts and individual decisions](results.json).

To replay the maximum-removal example in the article, use the [example checker](../evidence/witnesses.py) on items `16` and `17` with input `[3, 3, 1]` and the reviewer’s claimed answer `3`. The requirement gives `4`; the correct patch returns `4`, and the defective one returns `1`. A passing example doesn't approve a patch. It only fails to justify that objection. [Commands and scoring rules](../methods.md#follow-up-verify-an-objection-before-blocking).

# Appendix: code-review run records

[Article: fresh review](../../README.md#1-give-the-reviewer-a-fresh-conversation) · [Protocol](evidence/protocol.md) · [Scored patches](evidence/results.json) · [Raw calls](evidence/run.jsonl) · [Replay instructions](methods.md#replay-without-a-model)

Of 20 builds, ten qualified for review: three defective patches and seven correct ones. Both reviewers saw the same patch, requirement, and two visible tests. Only the self-reviewer saw the builder’s conversation. The two rounds used different seeds on the **same patches**.

| Outcome | Fresh, round 1 | Self, round 1 | Fresh, round 2 | Self, round 2 |
| --- | ---: | ---: | ---: | ---: |
| Defective patches rejected | 3/3 | 3/3 | 3/3 | 3/3 |
| Defects demonstrated by a failing input | 1/3 | 1/3 | 1/3 | 2/3 |
| Correct patches wrongly rejected | 4/7 | 2/7 | 4/7 | 2/7 |

![Fresh review demonstrated the drop-one-maximum bug in each round. Self-review demonstrated a different bug in the first round and both in the second. Neither demonstrated the increasing-run bug.](figures/demonstrated-defects.svg)

A dash is a rejection without a failing input. For the increasing-run function, both reviewers noticed that equal neighbors were treated as increasing, but neither supplied adjacent equal values in round one. On `[1, 1]` the required answer is `1`; the patch returned `2`. [Per-patch outcomes](evidence/results.json).

Ten builds did not qualify; none was replaced. With only three defective patches, even the direction of the pooled difference changed when individual task families were left out. Neither reviewer met the advance rule for a win in both rounds. The [objection follow-up](witness-followup/decisions.md) used these same patches, not a second sample.

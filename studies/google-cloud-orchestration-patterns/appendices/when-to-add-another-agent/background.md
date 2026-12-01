# Appendix: choosing a baseline

[Main article](../../README.md) · [Source notes](sources.md) · [Original review method](methods.md) · [Unrun critique proposal](experiment-proposal.md)

These notes predate the five-pattern investigation. Google Cloud and Anthropic recommend starting with a single agent; Kim and colleagues report that team results depend on the task. The [source record](sources.md) distinguishes the vendors’ advice from the paper’s measurements. No experiment was run for this background review.

When a draft misses a source or contains a contradiction, giving it to a critic makes two changes at once: another model call gets made, and someone else sees the draft. A one-pass baseline cannot separate those effects. The proposed comparison gives both revision paths a similar budget and records what they actually use.

![Proposed design, not run. One pass keeps the draft; one revision path uses the builder’s context and the other uses a separate critic.](figures/critique-paths.svg)

The [proposal](experiment-proposal.md#candidate-conditions) concerns answers grounded in sources. It has no results and is distinct from the completed code-review and SQLite checks.

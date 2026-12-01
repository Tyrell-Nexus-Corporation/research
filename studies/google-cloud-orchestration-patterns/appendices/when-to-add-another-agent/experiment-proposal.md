# Proposed experiment: separate critique versus self-revision

**Proposal only. Not registered, approved, executed, or accompanied by results.**

## Question

For answers grounded in a fixed collection of sources, does a separate critic improve factual support more than self-critique under comparable resource limits?

The primary comparison is separate critique against self-critique. A one-pass answer is a secondary baseline. This is narrower than a test of multi-agent systems in general.

## Claim and possible contradiction

The proposed hypothesis is that a separate critic provides a practically useful improvement over self-critique under comparable resource limits. This is our own hypothesis to test, not a quotation from a source or an exact replication of the cited paper.

Define the minimum useful improvement before evaluating held-out tasks. Report uncertainty around the observed difference. Evidence that rules out that improvement under the tested conditions counts against the hypothesis. An imprecise estimate remains inconclusive; a nonsignificant result alone does not prove equivalence.

Include diagnostic cases with a known unsupported claim, conflicting source passages, and a correct draft that a critic could damage. Report these separately from the representative task sample. These cases probe failure mechanisms and must not be selected after the fact to manufacture a favorable result.

## Candidate conditions

- **One pass:** generate an answer without a revision step.
- **Self-critique:** draft, critique, and revise in the same agent context.
- **Separate critique:** draft, obtain critique in a separate context, and revise.

Use the same provider model, source collection, task instructions, tool permissions, and output requirements. Give the two critique conditions comparable opportunities to work and report actual consumption. Include coordination messages in the resource accounting.

## Evaluation to settle before execution

Build a task set with source-supported reference answers and an explicit scoring rubric. Include questions that require combining sources and questions for which the sources do not support an answer. Separate development tasks from held-out evaluation tasks.

The primary outcome should measure factual support, not fluency or evaluator preference. Record unsupported claims, missing required information, and appropriate uncertainty separately. Use human-checked reference evidence. Blind evaluators to condition where practical, and do not rely solely on the model that produced the answer to judge correctness.

Randomize execution order and repeat tasks to characterize variability. Treat the task as the unit of analysis; repeated runs of one task are not independent new tasks. Specify the paired analysis, uncertainty calculation, treatment of failures, and exclusions before examining held-out results.

## Decisions required before a run

- Task set, source rights, task count, and sample-size rationale.
- Exact model, observable version, harness, prompts, and context boundaries.
- Scoring rubric, evaluator arrangements, and adjudication of disputed scores.
- Per-condition limits, total budget, timeouts, retries, and stopping rule.
- What improvement would justify the added cost for the intended use case.
- An archived protocol or appropriate registration, plus a deviation policy.

These are unresolved design choices, not hidden defaults. No numerical performance claim or sample-size promise follows from this proposal.

## Reporting

Publish all planned condition results, including failures and inconclusive outcomes. Report quality differences with uncertainty, actual token or other resource consumption, and elapsed time. Separate changes made after seeing the data from the original plan.

A result applies to the tested tasks, versions, and conditions. It would not establish that a particular architecture is best across all subjects or future models. No executable experimental harness is included yet.

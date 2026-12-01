# Before asking for a better failing example

This is a new, exploratory follow-up to the [completed pilot](../README.md). Its original results and stopping rule do not change. We knew the original outcomes when designing this follow-up. We fixed the rules below before any follow-up model call. This is not an external preregistration.

## What warrants blocking a change?

For a behavioral objection, ask for a concrete input and the expected output. Run the unchanged candidate on that input and establish the expected output independently from the specification. Rejecting a correct result, citing an input outside the contract, or giving no example is not grounds to block. It is not grounds to approve the patch either.

Distinguish two kinds of evidence. A **reviewer-proved** failure means that the reviewer supplied the right expected value and the candidate produced a different result. An **independently corrected** failure means the reviewer's expected value was wrong, but the named input still exposed a real mismatch against the specification. Either can justify a block on the demonstrated behavior. A passing example or a withdrawn objection cannot reverse an already demonstrated failure. Do not run model-written commands, tests, or patches in this follow-up: execute only the original bounded candidate and pass it validated integer inputs.

## Comparison and stopping rule

- Use the original 40 review decisions and the original ten eligible patches, not new builds. Include **all 19** reviews whose objection was unsupported *as submitted*: seven from defective patches and twelve from clean ones. These are repeated decisions on seven distinct patches. One of the 19 named a real failing input but gave the wrong expected value. Preserve that independently verified block even if the reviewer later withdraws.
- Fork each selected thread from its original public messages and exact previous answer, preserving fresh versus self context. Use the original GGUF, server revision, template, sampler, and 256-token allowance. Both forks get one chance to submit or correct an example, or withdraw. No tests, hidden expected values, model tools, or other reviews are disclosed.
- **Status only:** tell the reviewer its example did not demonstrate the objection as stated. **Execution detail:** add the actual value returned on its own input, or say the out-of-domain input was not run. The evaluator knows the correct output, but never reveals it in the retry prompt. Both branches get the same decoding seed for that original review. Shuffle the selected threads and alternate which branch runs first. Neither fork can see the other.
- Stop after one request per fork for the 19 selected threads (38 calls). Do not replace invalid or truncated responses. Record them as unresolved; stop and preserve partial results on a transport or identity error. Output paths must be new. No review state on an actual pull request changes.

## What to report

The primary comparison is how many of the seven originally unsupported objections on defective patches become reviewer-proved failures with execution detail versus status only. Count paired disagreements; aggregate counts alone can hide different outcomes. On clean patches, report withdrawals and persistent objections separately. A rule checked against the correct specification cannot validly block a clean patch in this finite domain: do not advertise that fact as evidence of model accuracy.

For the practical decision, report (a) how many false and genuine blocks a bare reject verdict would have produced, (b) what survives verifying just the first examples, and (c) the cumulative result after one follow-up under each policy. Count an actual mismatch with a corrected expected value separately from one demonstrated as submitted. Break out how many distinct patches are covered; repetitions of one patch are not independent defects. Acceptances, withdrawals, and proofs not found are not approvals of a patch. No population claim or superiority threshold is warranted for this selected set.

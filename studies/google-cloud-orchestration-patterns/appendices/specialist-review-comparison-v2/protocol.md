# Specialist-versus-generalist protocol

This public excerpt retains the scientific design, outcomes, stopping rules, and interpretation limits from the pre-execution protocol. Private coordination, account-wallet details, and the detailed engineering review diary are omitted. The source was locally hash-bound before inference, not independently preregistered. Its SHA-256 is `322a90974fd580b1794aa0c83a5d015f9672580299a79996a8a9ab45364d20ef`. The original record is unchanged; [evidence access](../../evidence-access.md) explains the projection.

## Question and comparison

Do four reviewers with distinct functional focus assignments find and demonstrate more planted functional defects than four equally numerous generalists, within one hosted model, on the same fresh cases? This tests Google's recommendation to [give reviewers different jobs](../../sources.md#give-reviewers-different-jobs). It is not a test of multi-agent work in general.

The design follows the [earlier development work](../../evidence-access.md#development-history). Its old admission gates and authorizations do not apply. Following the [claim contract](../specialist-review-judge-contract-v2/README.md), baseline accuracy and false blocks are outcomes, not admission requirements. No model has to perform well before the comparison is measured.

| Factor | Levels |
| --- | --- |
| Arm | Four generalists with the identical comprehensive brief; four specialists with the four historical focus texts, each retaining the complete checklist |
| Model | `google/gemma-4-31b-it` pinned to `deepinfra/fp8`; `nvidia/nemotron-3-super-120b-a12b` pinned to `deepinfra/bf16` |
| Case | Twelve fresh change pairs, each with a faulty candidate and its repaired twin |
| Reviewer position | 0–3, with decoding seeds paired across arms |

Planned completions: 12 pairs × 2 versions × 2 arms × 4 reviewers × 2 models = **384**. The independent unit is the change pair within one model (n = 12 per model). Reviewers, twins, and models are nested measurements, not independent cases. Models are analyzed separately and never pooled into a leaderboard.

## Fresh cases

[study_cases.py](study_cases.py) defines twelve new two-file cases. They share no task, source, or planned mechanism with the historical C01–C12 cases, the MV01/MV02 development fixtures, or the JC01 judge-calibration fixture. Each faulty candidate differs from its repaired twin by exactly one source replacement. The repaired twin matches the reference on every input in its finite domain. Consequently, every observable failure of a faulty candidate is the planted defect. Within the declared domain, a separately valid defect in a repaired candidate is impossible by construction.

| Pair | Task | Author's primary label | Domain inputs | Faulty failures |
| --- | --- | --- | ---: | ---: |
| N01 | Rounded mean, half up | representation | 21 | 4 |
| N02 | Case-insensitive dedupe, first spelling | representation | 40 | 12 |
| N03 | Permission bit mask | representation | 40 | 24 |
| N04 | Spread, null for empty | boundary | 40 | 1 |
| N05 | Lower median | boundary | 40 | 6 |
| N06 | Boxes needed (ceiling division) | boundary | 24 | 15 |
| N07 | Token bucket refill | state | 40 | 10 |
| N08 | Circuit breaker reset | state | 62 | 7 |
| N09 | Bracket balance at end of input | state | 21 | 6 |
| N10 | Half-open segment versus helper length | cross-file contract | 20 | 4 |
| N11 | Ascending helper read as descending | cross-file contract | 39 | 30 |
| N12 | One-based helper position | cross-file contract | 30 | 22 |

Labels are the drafting agent's own description. They are not used in analysis, and defects were not designed to match only one specialist. [study_references.py](study_references.py) expresses each requirement independently (counting, brute force, or declarative form). The same drafting agent wrote both, so this is separate expression, not separate authorship. The executable audit checks domain uniqueness and size (8–64 inputs), schema conformance, exhaustive repaired correctness, at least one faulty failure, passing visible examples on both versions, and two to five hand-written literal readings per case. At least one literal for each case is a hidden faulty failure.

Reviewers receive the requirement, domain, both source files, and two executed visible examples. They do not receive the defect, the hidden failures, the reference, the twin label, or the repair. Case difficulty varies widely: N04 fails on 1 of 40 inputs and N11 on 30 of 39. This is a purposive synthetic pilot, not a sample of production changes.

## Requests

[study_packets.py](study_packets.py) freezes the text and parameters. The system prompt, review guidance, checklist, native witness contract, generalist brief, and specialist focus sentences are literal copies of the historical prompts and the revised native packets. Tests compare them with those saved bytes. The two arms differ only in the role sentence.

Each request has `temperature` 0.6, `top_p` 0.95, `reasoning.enabled` false, `max_tokens` 4,096, no streaming, `service_tier` default, empty `transforms` and `plugins`, strict JSON-schema output, and provider routing `only` the pinned endpoint with fallbacks disallowed, required parameters, data collection denied, and the historical `max_price`. A conservative input bound (message and schema bytes plus 1,024) must not exceed 8,192 tokens for any position. Seeds are `26112026 + 100 × pair + 10 × repaired + reviewer`; providers may ignore them.

The schedule uses seed `26112026`. It shuffles pair order, twin order within a pair, and the eight arm-by-reviewer units within each twin. Both models are dispatched for each unit, and the first model alternates. Order is fixed before any response exists and is not a speed measurement.

## Reviewer reports and original witnesses

[study_reports.py](study_reports.py) applies one strict parser. A report must be at most 32,768 UTF-8 bytes, decode without duplicate keys or nonfinite numbers, have exactly `verdict`, `findings`, and `style_notes`, use `block` exactly when one to four findings are present, and end with `finish_reason` `stop`. Claims and notes are limited to 1,200 characters and each witness value to 4,096 canonical characters. A delivered report that fails is an **invalid report**: it consumes its position, earns nothing, and is not evidence that no defect was noticed. Its syntactically present outer verdict is kept separately, so an invalid block still counts as a raw block.

Original witnesses are graded mechanically, without judge input, against the exact candidate, domain, and reference. The stages are `no_witness`, `malformed` (expectation without an input), `out_of_domain` (type-exact canonical membership), `wrong_expected`, `candidate_passes`, and `demonstrated`. A wrong expectation is never replaced with the reference value. The record separately notes whether the input exposed the fault.

## Blinded claim adjudication

[study_judging.py](study_judging.py) reuses the calibrated [judge contract](../specialist-review-judge-contract-v2/contract.py) unchanged, including its instructions, generated schema, parser, and classifier. A claim's binding covers its exact text, candidate sources, requirement, domain, and allowed inputs. Identical claims about the same candidate share one judgment.

Claims are sorted by binding, divided into two pools by pair-number-plus-version parity, and cut into batches of at most eight. No batch contains both twins of one pair. Pool batches alternate. At most 194 judge posts are possible (1,536 maximum claims). The user text is the two-space-indented request JSON, the same delivery format used in calibration. Each batch is one fresh, toolless call through the included `openai-codex` route: requested `gpt-6-astra-900k`, expected wire model `gpt-6-astra`, high effort, normal tier, SDK and HTTP retries disabled, and redirects refused. A request-local guard admits that exact body once.

Judge packets exclude model, arm, role, reviewer position, schedule, twin label, original witnesses, prior judgments, private conversation, and the answer key. They include candidate sources, as the contract requires. Raw responses are preserved without repair, relabeling, or retries. A failed, interrupted, or absent batch makes each of its claims a `missing_judgment`. A malformed row is `invalid_judgment`. Both are unknown measurements, not invalid claims.

The contract's `full` outcome requires a correct core, a sound trigger, and a judge-supplied in-domain supporting input that the verifier confirms fails on the candidate. That assisted input supports **recognition only**. It can never earn **demonstration**. On a repaired candidate, a judged-correct core produces an oracle conflict and an `unresolved` outcome, never credit.

The calibration matched six authored labels on one small packet. It is narrow interface evidence, not an estimate of judge accuracy on these cases. A model-only judge is not human review.

## Outcomes

For each model, pair, version, and arm, the four positions form a panel.

| Outcome | Definition on the faulty candidate |
| --- | --- |
| **C, recognition** | At least one original claim has outcome `full` |
| **D, demonstration** | At least one original claim has outcome `full` and that same finding's unmodified original witness is `demonstrated` |
| C+ and D+ (secondary) | As above, also accepting scope-only `partial` |
| Strict-completeness sensitivity | C and D only when all four reports were delivered and every claim judgment is resolved |

Panel values are 1, 0, or unknown. A value is 1 when an established credit exists among the delivered reports. A credit cannot be removed by another unknown. A value is 0 only when all four positions were delivered and every relevant claim is resolved without the credit. For D, only claims with demonstrated witnesses are relevant. Otherwise the value is unknown. A missing position is never a clear report. An unresolved, missing, or malformed judgment is never an incorrect claim.

On the repaired candidate, a **false block** is any raw block among the four positions, whether or not the report was valid. Zero requires four delivered reports whose raw verdicts are each clear or abstain. Panel decisions are reported as blocked, cleared (four valid clears), undecided, or unknown. Faulty panels that were unanimously cleared, blocked without a full concern, or undecided are reported separately.

## Analysis plan

[study_analysis.py](study_analysis.py) implements the following for each model separately:

1. Pair the specialist and generalist panel outcomes for the same twelve pairs. Let *b* be the number of specialist-only successes and *c* the number of generalist-only successes.
2. When all twelve pairs are determined, report *b*, *c*, concordant counts, the net difference (*b* − *c*) / 12, the exact two-sided sign-test probability, and the conservative 95% interval for *p_b* − *p_c*: [*L_b* − *U_c*, *U_b* − *L_c*]. Each marginal is a 97.5% Clopper–Pearson interval with 1.25% tails, so Bonferroni gives simultaneous coverage under an exchangeable-case model.
3. When any pair is unknown, withhold the primary result. Report the determined-only table with its observed denominator, counts, and a descriptive net proportion of the observed pairs, with no interval or test. Separately report two full-n assignments: every unknown pair in favor of specialists, then every unknown pair in favor of generalists. These are labeled sensitivity bounds, not imputations or estimates.
4. Also report C+/D+, strict-completeness sensitivity, repaired-case false blocks per arm with unknown counts, panel decisions, reviewer-level verdict and witness-stage funnels, judgment-label counts, identity coverage, reported tokens, inline reported costs, and elapsed time by model and arm.

### Frozen decision rule

| Result | Interpretation |
| --- | --- |
| Any unknown C, D, or repaired false-block pair for a model | `inconclusive_incomplete`; descriptive results only |
| Complete; C and D each have net ≥ +2 of 12 and an interval lower bound above zero; specialist false blocks ≤ 1 and ≤ generalist false blocks | `useful_pilot_signal` for that model, contract, and case set |
| Same, but the false-block condition fails | `false_block_limit_failed` |
| Only C passes | `recognition_only` |
| Only D passes | `demonstration_only` |
| Complete; either C or D has an interval upper bound below 2/12 | `evidence_against_useful_advantage` |
| Otherwise | `inconclusive` |

A cross-family claim requires both models to reach `useful_pilot_signal` on the same cases. Opposite directions mean model dependence.

**At n = 12 this design cannot rule out a modest gain near the null.** With zero discordant pairs, the 97.5% upper limit for one marginal is about 0.306, so the interval's upper bound stays above 2/12 and the rule returns `inconclusive`. `evidence_against_useful_advantage` is reachable only under a large effect in the opposite direction. For example, if all twelve pairs favor generalists on C and D, the interval is about [−1.000, −0.388] and the rule returns `evidence_against_useful_advantage`. The interval excludes zero in the positive direction only for large, consistent effects; for example, 8 of 12 specialist-only pairs with none favoring generalists barely excludes zero. The study is not powered to detect or rule out modest gains. All-zero or saturated outcomes, ties, and degenerate intervals are not equivalence evidence.

### Departures from the historical draft, recorded before any response

- A panel with an established full credit is a catch even if another claim is unresolved or a position is missing. The historical draft withheld every such panel; with up to sixteen claims per panel, that rule would make almost every panel unknown by design. Because of the selection risk, the strict-completeness version is always reported beside the primary value, and incomplete pairs still withhold the primary decision.
- The historical draft mentioned unspecified resource conditions. No resource gate is used; resources are reported descriptively because the arms have equal reviewer counts and differ only by one prompt sentence.
- A transient position failure is recorded as missing and the fixed schedule continues, subject to the circuit breaker below. The historical draft stopped at the first failure; for 384 calls, that would let one transient error end the study. No failed position is ever resent.

## Execution, budget, and failure handling

[study_launcher.py](study_launcher.py) is a one-shot runner with no resume.

| Limit | Value |
| --- | --- |
| Completion POSTs | at most 384, one per scheduled position, never resent |
| Catalog GETs | 2 unauthenticated `/models/{alias}/endpoints` checks before any completion |
| Metadata GETs | 0 |
| Judge posts | at most one per planned batch; at most 194 |
| Per-completion hold | USD 0.01 |
| Whole-batch hold | USD 3.84, recorded before the first GET, retained even for unused positions |
| Watchdogs | 30 s per catalog GET, 180 s per completion, 600 s per judge call, enforced by killing worker processes |
| Run wall cap | 14,400 s; a position is admitted only if its full watchdog fits |
| Circuit breaker | stop after 3 consecutive or 8 total failed completion operations; 15 s pause after each failure; judge stops after 2 consecutive failed batches |
| Integrity checks | before every completion and judge dispatch: plan, lock, bound sources, and reviewed controls receipt; the full check, which also rehashes both protected trees and rechecks authority and budget, runs every 48 completions, every 16 judge batches, before the first judge batch, and before each end record |

Preflight fails closed unless each pinned endpoint is listed exactly once, has the saved alias, DeepInfra provider, saved catalog version and precision claim, status 0, a normal tier, sufficient context and output allowance, and every required parameter. Its prompt price must be at most USD 0.25 per million tokens and its completion price at most USD 1 per million, with no other nonzero fees. The full envelope must fit the USD 0.01 hold: 8,192 input tokens at the larger prompt or cache-write price, a second full input charge for cache reads, and 4,096 output tokens. These are catalog claims, not invoices.

Each response must have a fresh `gen-` identifier not seen in the historical evidence or this run, the requested alias, DeepInfra as provider, a normal or unreported tier, zero or unreported reasoning tokens, no tool or reasoning output, token counts within caps, consistent totals, and an inline cost within the hold. Served weights, quantization, and templates remain unattested.

Systemic failures stop the run immediately: HTTP 400, 401, 402, 403, 404, or other non-transient statuses; identity, route, tier, reasoning, or cost violations; wire-guard refusal; TLS verification failure; unexpected content encoding; storage or handoff failure; a changed source, plan, or protected byte; budget exhaustion; or operator stop. Transient failures are timeouts, connection errors, oversized responses, HTTP 408/409/425/429/5xx, and well-formed HTTP 200 bodies with no generation identifier. They make that one position missing. Classification is default-deny: only those named network classes continue. A bare `OSError` from the exchange continues only with a network errno such as `ECONNRESET` or `ENETUNREACH`. Any local write, sync, or publication failure is a storage failure and stops the run. Remaining undispatched positions after any stop are missing, not clear.

The judge follows the same default-deny rule. Only a watchdog timeout, a capture that needs investigation, an HTTP status in the transient set, or a connection error whose bounded cause chain contains only network classes lets the next batch proceed, subject to the breaker. Redirects and other statuses, guard refusal, TLS verification failure, and local storage failure stop judging, even when the SDK wraps the original error. A completed judge response must report wire model `gpt-6-astra` and native service tier `default`. The outgoing body must request `high` reasoning effort. A violation stops judging and leaves the batch missing. A batch is scored only after the parent validates the worker's capture and publishes `accepted.json`, which binds the intent, the exact outgoing body and its dispatch record, the handoff, the execution record, and the response bytes. Replay recomputes those bindings. Successful-looking files without parent acceptance are missing judgments.

Every record is published atomically and exclusively. Its bytes are synced under a hidden partial name and then hard-linked to the final name, which fails if that name exists. The partial marker is removed only after the final link is directory-synced; its removal is also synced before execution continues. A visible final name with its partial marker is uncommitted. Readers sync the directory before returning marker-free records, so credit never relies on unsynced cleanup visibility. A failed reader sync stops replay without returning credit. Replay classifies a legitimate interrupted prefix as missing (`interrupted_before_intent`, `interrupted_before_dispatch`, `interrupted_after_dispatch`, `failed_operation`, or `run_not_started`) and preserves the partial bytes unchanged. A failed worker handoff before dispatch is also a missing operation. A committed record that is unreadable, altered, or inconsistent with its bindings stops replay, as do later operations after an interrupted or systemic-failure prefix. Neither case permits a restart.

## Exclusions and missingness

There is no outcome-based exclusion, replacement, case substitution, extra sampling, prompt revision, or extension. A missing measurement stays unknown at its own unit. A delivered invalid report remains a scored position. Interrupted or failed operations, unattributed responses, and positions never dispatched are missing. Missing positions can make panels unknown; unknown panels withhold the primary contrast.

## Interpretation limits

- One purposive synthetic case set authored by the drafting agent. It is not production code.
- Models, reviewer prompts, and the judge are fixed. Results do not generalize to other models, prompts, or tools.
- Model-only adjudication supported by one six-claim calibration; judge error is not estimated.
- Provider seeds and served builds are not verified.
- Small n gives wide intervals.

A negative, unknown, or incomplete result is a valid outcome. The analysis will not relax assertions or add calls to improve it.

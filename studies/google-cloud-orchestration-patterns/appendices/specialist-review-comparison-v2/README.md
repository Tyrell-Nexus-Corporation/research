# Fresh specialist-versus-generalist comparison

**Status: the saved-data analysis is complete and its scientific outcomes replay exactly from the public projection. Both model comparisons are `inconclusive_incomplete`.** Collection stopped at its preset eight-failure limit; all 25 blinded judge batches then completed. Each specialist arm supplied one additional full-credit original demonstration on eleven determined pairs; Nemotron full recognition tied. This did not establish a useful specialist advantage, and known false blocks already exceed the predeclared limit. This is not equivalence evidence. [Fixed results](results.json) · [Panel table](panels.csv) · [All scheduled report positions](reports.csv) · [Provenance summary](public-data/provenance.json).

This study isolates one ingredient of Google's recommendation to [give reviewers different jobs](../../sources.md#give-reviewers-different-jobs): different functional focus assignments versus equally many generalists. It does not test the full repair-until-approval workflow, UX/security review, or the cited human and text-rating experiments. The [methods](../../methods.md#hosted-review-role-pilot) explain those boundaries. The comparison uses new cases and the unchanged calibrated [judge contract](../specialist-review-judge-contract-v2/README.md). Earlier development observations are neither pooled with this trial nor regraded under its rules. [Evidence access](../../evidence-access.md) documents that history and the public projection.

## Results

Four differently focused reviewers were compared with four generalists within each hosted model. Requests went through OpenRouter with DeepInfra endpoints pinned; saved response envelopes reported DeepInfra. The table describes the eleven faulty-case pairs for which both arm outcomes were determined. It is not the full twelve-pair primary estimate or a significance test.

| Hosted model | Measure | Generalists | Specialists | Comparable pairs |
| --- | --- | ---: | ---: | ---: |
| Gemma 4 31B | Full credited recognition | 10 | 11 | 11 |
| Gemma 4 31B | Original demonstrations | 10 | 11 | 11 |
| Nemotron 3 Super | Full credited recognition | 7 | 7 | 11 |
| Nemotron 3 Super | Original demonstrations | 5 | 6 | 11 |

Recognition requires full concern credit under the blinded contract. Demonstration also requires the same finding’s unmodified original input and expected answer to expose the fault. A judge-assisted input can support recognition but never becomes an original demonstration. An established credit can determine a panel even when another reviewer is missing; the strict-completeness sensitivity is reported separately.

The one-case demonstration gains disappear under the predeclared scope-only partial-credit category: both Gemma arms demonstrate eleven comparable cases and both Nemotron arms eight. Partial-credit recognition also ties, at eleven and nine respectively. The strict-completeness version has ten comparable pairs: Gemma full recognition/demonstration is 9 generalist versus 10 specialist; Nemotron recognition is 6 versus 6 and demonstration 4 versus 5. These are sensitivities, not alternative rules selected to obtain a preferred conclusion.

For each model, the full twelve-case demonstration difference could range from zero to two cases in favor of specialists under the two extreme assignments of the unknown pair. Those are logical missing-data bounds, not confidence intervals or estimates. The primary contrast remains withheld.

### False blocks matter alongside catches

Every repaired twin matches its reference on every declared input. A panel falsely blocks when any member supplies a raw `block` verdict, including an invalid report. Unknown is not clear.

| Hosted model | Generalist false blocks | Generalist unknown | Specialist false blocks | Specialist unknown |
| --- | ---: | ---: | ---: | ---: |
| Gemma 4 31B | 4 | 1 | 3 | 2 |
| Nemotron 3 Super | 11 | 1 | 11 | 1 |

Each arm has twelve repaired-case panels. The known specialist counts already exceed the useful-pilot rule’s maximum of one false block, even before resolving unknowns. This necessary condition failed independently of the incomplete primary contrast. It does not justify relabeling the formal result as a complete-data result. [Figure](figures/correct-case-decisions.svg).

### What collection and adjudication actually produced

Both catalog checks passed. The fixed 384-position schedule stopped after 358 attempts because its eighth failure triggered the declared breaker: three watchdog timeouts and five upstream HTTP 429s. The saved errors report DeepInfra’s Nemotron shared pool as temporarily rate-limited. This is a provider-reported cause, not proof of an account-credit problem. No failed or undispatched position was resent.

| Hosted model | Valid reports | Invalid reports | Missing positions | Planned positions |
| --- | ---: | ---: | ---: | ---: |
| Gemma 4 31B | 140 | 36 | 16 | 192 |
| Nemotron 3 Super | 100 | 74 | 18 | 192 |
| Total | 240 | 110 | 34 | 384 |

The 34 missing positions comprise eight failed attempts and 26 never dispatched. The collection snapshot binds all 1,804 completion-run files, which remained unchanged through judging. Among the 110 invalid reports, 35 Gemma replies said `clear` while containing one finding, 74 Nemotron replies said `block` with no findings, and one Gemma reply ended at its output-length limit. All 174 captured Nemotron replies used raw verdict `block`. These are reporting observations under this endpoint and contract, not a claim that every use of the model behaves that way. [Consistency diagnostics](public-data/report-consistency.json).

The valid reports supplied 192 unique claims. All 25 judge batches were durably accepted, with no failed batches, missing judgments, or invalid judgment rows. Their classifications were 102 full, 31 scope-only partial, 50 invalid concerns, and nine unresolved. Unresolved is not an incorrect claim. Every saved response matched its native final message and reported `gpt-6-astra` at native tier `default`, with high effort requested. This verifies capture and observed identity, not broad judge accuracy or a served-weight attestation.

### Implications and limits

The pilot did not establish a useful specialist benefit. Its narrower observations are still useful: generalists already demonstrated ten of eleven comparable Gemma cases; the small full-credit differences depended on how scope-only concerns were credited; and blocking signals could be disconnected from actionable findings. A review workflow should check the concern and its original example and measure false objections, rather than treat unanimity as the objective.

These are small, purposively authored functional tasks, one fixed output contract, two hosted routes, and a model-only judge calibrated on six claims. We did not separate model behavior from serving/decoding behavior, test tools or actual parallel throughput, replicate the human 35% estimate or ChatEval, or execute a repair-until-approval loop. Incomplete data, small n, ceiling effects, and judge error prevent a broad absence-of-benefit claim. The [methods](../../methods.md#hosted-review-role-pilot) describe those boundaries.

The run-start-to-final-judgment span was 64.72 minutes, including the inter-phase gap; completion collection and adjudication took 35.49 and 20.68 minutes. Captured completions reported USD 0.042917425 inline. That excludes unknown failed-call billing and is not a verified invoice. The [metadata](metadata.json) separately records cumulative charges or reservations from earlier preparation and this run; that bookkeeping total is not the price of this trial, and no reservation was released by publication. The public evidence is a privacy-reduced derivative. Native event IDs, account metadata, and operational records are withheld; original captures remain unchanged. [Evidence access](../../evidence-access.md) explains the effects on independent verification.

## Replay the published evidence

From the repository root, with Linux and Python 3.14:

```sh
D=studies/google-cloud-orchestration-patterns/appendices/specialist-review-comparison-v2
unshare --user --map-root-user --net python3 -I -B "$D/public_replay.py"
python3 -B -m scripts.render_figures --check
```

The public replay checks input hashes, reconstructs the fixed schedule, reparses all captured reports, mechanically replays the exact saved judge responses, and compares the resulting privacy-projected analysis and CSV outcomes. It neither makes model calls nor obtains new judgments. The original reports and judgments are not repaired.

Provider generation IDs are fingerprinted and native usage attribution maps are omitted. Scientific outcomes and unknowns are recomputed. The `judge` summary and `money` accounting blocks are carried over from saved records, not independently recalculated from private native events or invoices. Their numeric usage counters and amounts are unchanged. Identity and billing attestations are not independently repeated by this reduced corpus.

## Method and source

- [Protocol](protocol.md), [cases](study_cases.py), [separately expressed references](study_references.py), and [prompts and schedule](study_packets.py).
- [Report parsing and original-witness grading](study_reports.py), [claim batching](study_judging.py), [claim contract](../specialist-review-judge-contract-v2/contract.py), and [analysis](study_analysis.py).
- [Manifest and transformations](public-data/manifest.json), [observations](public-data/observations.jsonl), [judge packets and responses](public-data/judge/), and [provenance](public-data/provenance.json).
- [Results](results.json), [panels](panels.csv), [all scheduled report positions](reports.csv), [figure recipe](figures/plot.py), and [study metadata](metadata.json).

The launcher and transport tests are included as reference source. Public copies replace personal installation paths with `HERMES_AGENT_ROOT`, `HERMES_TEST_PYTHON` (defaulting to the current interpreter), and the standard temporary-directory resolver. An accompanying import guard handles an unset Hermes root. [Source transformations](source-transforms.json) bind these edits to unchanged private originals. The private execution and authorization trees needed by the original end-to-end controls are not included. Use the public replay above for this release; it is not a new execution workflow or a replacement for the private transport audit.

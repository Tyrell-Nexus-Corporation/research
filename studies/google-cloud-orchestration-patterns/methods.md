# How we checked the claims

## Scope and source selection

The article examines a single Google Cloud post. We traced its sources, recalculated two published comparisons, tested two recommendations with a local model, and ran a hosted pilot of functional review-role assignments. The numbers from other teams’ benchmarks and our own experiments come from different tasks; we do not combine them into one success rate.

| Check | What was measured | Records |
| --- | --- | --- |
| Fresh review versus self-review | Ten Python patches, reviewed twice in each condition | [Methods and replay](appendices/fresh-verifier/methods.md) · [Outcomes](appendices/fresh-verifier/README.md) |
| Reviewers’ failing examples | Alternative blocking rules on the same reviews; no new patches | [Protocol](appendices/fresh-verifier/witness-followup/protocol.md) · [Decisions](appendices/fresh-verifier/witness-followup/decisions.md) |
| Five independent attempts versus revision | Availability and selection on six new SQLite tasks | [Locked choices](appendices/best-of-five/evidence/lock.json) · [Per-task outcomes](appendices/best-of-five/results.md) · [Costs and replay](appendices/best-of-five/methods.md) |
| Different functional review roles versus four generalists | Twelve synthetic faulty/repaired pairs within each of two hosted models; collection stopped at the declared failure cap | [Frozen protocol](appendices/specialist-review-comparison-v2/protocol.md) · [Results and replay](appendices/specialist-review-comparison-v2/README.md) · [Panel data](appendices/specialist-review-comparison-v2/panels.csv) |
| Earlier release check | Regression output using the authors’ data and scripts, not new inference | [Versions, counts, and results](appendices/agent-scaling-analysis-reproduction/results.md) |

The [background notes](appendices/when-to-add-another-agent/background.md) describe the unrun source-critique proposal. They are not results of a further experiment.

On 2026-11-22 we opened the [original post](https://x.com/googlecloud/status/2123428849262248255). The post preview truncated the body. We extracted the article blocks and link destinations from the [public post representation](https://api.fxtwitter.com/status/2123428849262248255) and compared the text with [the author’s Google Cloud cross-post](https://medium.com/google-cloud/5-agent-orchestration-patterns-backed-by-research-54be9f79171d). Post `2123428849262248255` links to article `2123426521989672960`. The copies are not independent sources. We selected all eleven linked research works and treated the example prompts as recommendations, not evidence of effectiveness.

For each recommendation we identified the intervention, comparison, and outcome the authors actually studied. Our search for the original inspection paper also surfaced a replication by Sandahl and colleagues. We sought a contrasting result with the query `"Comparing Detection Methods For Software Requirements Inspections" "Professional Subjects" Porter Votta Springer`. Both replications appear in the [source notes](sources.md). This was not a systematic review.

## Planned numerical check: finance and planning

We knew the expected results from the article and journal. We wrote a [local protocol](evidence/protocol.md) before computing the CSV comparisons. It is not an independent preregistration. The input was the authors’ source table for Figures 1 and 2, not scores inferred from a chart or predictions from their regression. We used the corrected Git release and separately obtained the journal’s table. Their SHA-256 hashes matched.

The table has 260 configuration means. The two benchmarks named in the claim account for 90: nine models, five architectures, and two benchmarks. We included all 90. The paper describes 50 finance and 100 planning instances; a row here is a **configuration mean**, not an instance or a new run. We did not reconstruct instance denominators, grading decisions, or original failures from the means.

Within each benchmark we gave the nine models equal weight. For each team, we divided the difference between the team and single-agent means by the single-agent mean, then multiplied by 100. We also subtracted each same-model baseline before counting wins, ties, and losses. The script reads numeric fields as exact fractions so that a tie is not a display-rounding decision. It rejects missing counterparts, duplicate configurations, and scores outside the unit interval. For the rounding sensitivity check only, we rounded each architecture mean to three decimal places before division.

The test could detect an opposite direction or a mismatch at the precision claimed. For the centralized team on finance, full-precision aggregation gives an 80.9% relative gain to one decimal place. Using the journal’s displayed means gives 80.8%, the quoted figure. The planning endpoints match to whole percentages. A separate SQLite self-join on benchmark, family, and model recovered all eight full-precision relative changes within `1e-9` percentage points and exactly the same win, tie, and loss counts. In a diagnostic copy, replacing the centralized finance scores with their own solo baselines produced zero gain and nine ties. Missing, duplicate, and out-of-range input controls were rejected. These checks test the calculation, not the original scores.

## Exploratory numerical check: overlapping coding tasks

After reading the CooperBench appendix, we noticed that its difficulty-adjusted measure was not the success-rate comparison described in the abstract. We then tested whether common raw comparisons recover the abstract’s approximate 30% loss. This was an additional descriptive analysis, not part of the finance and planning protocol.

We extracted the five model rows and printed pooled row from Table 5 in the version-2 PDF. The algorithm reports the sum of the model counts separately from the pooled row, rather than silently correcting either. Counts are successful outcomes; without equal opportunity counts, their ratio need not equal a ratio of success rates. The paper’s retention statistic is a ratio of areas under curves over task difficulty. It is not a raw success rate.

To check **rates** directly, we used the CooperBench project’s Detailed Results table. We pinned the site source and included the original five models with the OpenHands framework, excluding the later Gemini and alternative-framework entries. We computed three quantities from the displayed solo and cooperative success percentages: the mean percentage-point difference; the mean of the five proportional losses relative to solo; and the proportional loss between the two mean rates. The project’s displayed rates are rounded and are not an independent dataset. All five rates had to be present for the comparison to run. No trajectories, patches, model services, or third-party programs from the benchmark were run.

No tested calculation returned 30%. The mean of the five model-specific relative losses was 42.8%. Comparing the two mean success rates gave a 46.2% relative loss, or 14.75 percentage points on the original scale. An explanation connecting the abstract to a different task population, weighting, or run would change that finding. This check neither establishes that all possible calculations disagree nor validates individual task outcomes. The comparison is over overlapping features. It does not include a matched non-overlap condition.

![All five original CooperBench models had lower success rates in pairs than alone. Each bar is the loss relative to that model’s solo rate.](figures/cooperbench-pairs.svg)

The [leaderboard calculations](evidence/cooper-results.json) use model-specific rates, not the paper’s pooled count.

## Repeat both checks

Use Python 3.10 or newer, curl, and Poppler’s `pdftotext`. The historical run used Python 3.14.9 and `pdftotext` 26.11.0. Both analysis scripts use only the Python standard library. From this study directory, run:

```sh
set -eu
OUT=$(mktemp -d "${TMPDIR:-$HOME/.cache}/agent-patterns.XXXXXX")
DATA=https://raw.githubusercontent.com/ybkim95/agent-scaling/8673d6a8d5a764a07b08e4283492380d80257223/data/Source_Data_Fig1_Fig2.csv
BOARD=https://raw.githubusercontent.com/cooperbench/website/97dbb0aba7dd9eedf3edc92e834a9906ef474256/src/pages/leaderboard.astro
curl -fsSL "$DATA" -o "$OUT/scores.csv"
curl -fsSL 'https://static-content.springer.com/esm/art%3A10.1038%2Fs42256-026-01268-y/MediaObjects/42256_2026_1268_MOESM2_ESM.csv' -o "$OUT/journal.csv"
curl -fsSL 'https://arxiv.org/pdf/2601.13295v2' -o "$OUT/cooper.pdf"
curl -fsSL "$BOARD" -o "$OUT/leaderboard.astro"
cmp "$OUT/scores.csv" "$OUT/journal.csv"
python3 evidence/compare_scores.py "$OUT/scores.csv" > "$OUT/results.json"
python3 evidence/check_cooper.py "$OUT/cooper.pdf" "$OUT/leaderboard.astro" > "$OUT/cooper-results.json"
cmp "$OUT/results.json" evidence/results.json
cmp "$OUT/cooper-results.json" evidence/cooper-results.json
```

The leaderboard source is read as text; it is not executed. The [finance and planning output](evidence/results.json) and the [coding comparison output](evidence/cooper-results.json) record the input hashes and all model-level comparisons needed for the reported summaries. Use the recorded tool versions for byte comparisons. If a publisher regenerates a file, inspect changes before treating a mismatch as evidence about the claim.

## Hosted review-role pilot

The November 28 pilot is a new experiment on role assignment, not a replication of ChatEval or the article’s complete repair-until-approval workflow. Four generalists and four differently focused reviewers share the full checklist. Cases, prompts, paired seeds, model/endpoint pins, request limits, scoring, and the decision rule were hash-bound before the first response. The [automated independent apparatus review](appendices/specialist-review-comparison-v2/public-data/provenance.json) is distinct from human review or independent evaluation of these results. Earlier exploratory runs and interface failures informed the prospective design; the [development history](evidence-access.md#development-history) explains why those outcomes are not pooled with this new trial.

The one-shot schedule stopped after eight failures, as declared. We retained 350 response captures, including 110 invalid reports, and represented all 34 missing positions explicitly. Blinded adjudication completed all 25 batches for 192 unique eligible claims. Recognition requires full concern credit; demonstration also requires the same finding’s original, unmodified witness to fail with the correct expected answer. Model-assisted supporting inputs never become original demonstrations. Identical claims share a judgment, and repeated findings do not multiply the case-level unit.

For each model, eleven paired demonstration outcomes were determined. Those comparisons are descriptive only. A demonstrated credit can determine a panel even if another reviewer is missing; the predeclared strict-completeness sensitivity instead has ten comparable pairs. Both full primary contrasts remain withheld and the result is `inconclusive_incomplete`. Partial-credit sensitivities, extreme missing-data assignments, false blocks on correct twins, and unknown counts are reported rather than selecting a more favorable rule. The n=12 purposive design cannot establish equivalence or rule out modest gains near the null.

The original private capture audit matched each saved judge response to its native final message. The [public provenance summary](appendices/specialist-review-comparison-v2/public-data/provenance.json) records the observed model, tier, and requested effort; native identifiers are withheld. Provider-reported identities and catalog precision are not weight/build attestations. Reported inline completion cost is not an invoice; failed-call costs remain unknown and all reservations are retained. Completion and adjudication took 35.49 and 20.68 minutes respectively; the start-to-final-judgment span was 64.72 minutes including the gap between phases. This was serialized generation, not a test of parallel throughput.

Offline replay and figure regeneration use saved evidence only. The [public replay](appendices/specialist-review-comparison-v2/README.md#replay-the-published-evidence) reproduces the numerical analysis from a documented privacy projection. Original report text, judgments, missingness, and scientific outcomes are unchanged. Raw transport errors, account identifiers, and private operational records are withheld. [Evidence access](evidence-access.md) describes the omissions and the transport, identity, and billing attestations that the public copy cannot independently repeat.

## What a rerun cannot tell us

Both checks reuse the authors’ observations. Benchmarks, model versions, instructions, budgets, and scoring differ across papers. There is no pooled effect across the five recommendations. The same model and tasks occur in multiple comparisons; treating those as independent trials would understate uncertainty. We report the observed variation and counterexamples rather than task-level confidence intervals we cannot recover from these inputs. A matched resource ceiling in the original finance study does not prove equal actual cost; the published scores give us no timings or token costs for those workflows. The local experiments report their own resource use.

Following the [publication charter](../../CHARTER.md), we separate artifact reproducibility from independent validation. The documents, minimal factual measurements, and our analysis code are shared; complete upstream articles, datasets, and benchmark traces are not redistributed. Our synthetic observations are included as described above. The [metadata](metadata.json) distinguishes AI assistance from human review. A new experiment, a corrected source release, or an author explanation of the coding figure would warrant a dated update.

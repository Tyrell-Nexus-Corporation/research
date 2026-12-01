# Publication charter

## Purpose and scope

Tyrell Nexus Research investigates claims and practical questions across technology, business, and governance. The work is intended for readers who need an explanation and specialists who need to inspect the evidence.

We publish source reviews, original investigations, replication attempts, and field notes. These labels describe different kinds of evidence. A source review is not a replication, and a field observation is not proof of a general rule.

Tyrell Nexus Corporation is the publisher. Individual studies disclose material interests. The collection does not claim institutional accreditation, universal expertise, or peer review by default.

## What earns publication

A study must answer a defined question and contribute something beyond restating its sources. Useful contributions include a new measurement, a careful attempt to reproduce a claim, an explanation of conflicting findings, and a decision guide grounded in checked evidence.

A result does not need to be positive. Uncertainty and failed replication attempts can be informative when their causes and limits are explained. A failed attempt is not automatically a refutation of the original work.

For an empirical claim, define an observation that could contradict it and perform a test capable of detecting that outcome. Seek counterexamples and alternative explanations without selecting only evidence that favors a desired conclusion. Report support, contradiction, and inconclusive outcomes distinctly. Checking that a source states a claim does not verify that the claim is true. Source reviews can inform a test, but must not stand in for an empirical result.

When a test verifies a claim from an article or post, say which claim it verifies and under what conditions. An independent test can verify a claim with a different model, method, or environment. Distinguish that result from reproducing the original experiment.

## Plan and document the work

For confirmatory experiments, record the hypothesis, comparison, primary outcome, analysis plan, stopping rule, and exclusions before inspecting results. Use an appropriate timestamped registration when making a preregistration claim. A local Git commit alone is not independent proof of preregistration.

Exploration is welcome. Label exploratory analyses and report departures from the original plan. Do not turn an observation into a purported advance prediction.

Choose methods suited to the question. Document source selection, populations or task samples, comparison conditions, uncertainty, and alternative explanations. Distinguish independent observations from repeated measurements of the same item. Do not claim causation from an observational association alone.

For computational comparisons, record versions, prompts, tools, resource limits, failures, and actual consumption. Give alternatives comparable tuning opportunities and disclose differences. Preserve the code and inputs used to generate reported tables and charts.

## Use appropriate research standards

The Transparency and Openness Promotion guidelines distinguish disclosure, sharing, and independent certification of research practices. We use that distinction when describing our methods and available evidence.[4]

For computational work, ACM distinguishes available artifacts, evaluated artifacts, and independently validated results. Publishing a repository does not establish all of those outcomes.[5]

For a genuine systematic review, select an applicable reporting guideline. PRISMA provides guidance for reporting systematic reviews, with extensions for particular review types. A small, purposive source review must not be labeled systematic merely because it includes citations.[6]

Each substantial study names the relevant guidance, documents how it was used, and explains departures. No badges or certification claims are granted by this charter.

## Write for both audiences

Put an [executive summary](templates/study/README.md#executive-summary) immediately below each article’s title. For an article checking several claims, give the verdict and the practical decision for each. A reader who stops there should know when the advice applies, when it failed a test, and when it hasn’t been tested. Define necessary terms when they first appear. Use examples to explain a distinction rather than decorate an article.

Keep detailed methods and supporting materials accessible through ordinary links. The summary must preserve the qualifications in the technical report. Separate observations, interpretations, and recommendations. Avoid promotional titles, artificial certainty, and introductions that could fit any subject.

Every important external factual claim needs a source that actually supports its wording. Prefer primary material and identify interested parties. Evidence, not the number of citations or models agreeing, determines the strength of a conclusion.

## Disclose provenance and interests

Record research dates, source cutoffs, publication dates, and substantive verification dates separately. Disclose tools and AI models by role, using actual observable identities and versions. Mark unavailable information as unknown. Distinguish requested models from models observed to execute when that information is available.

Describe AI assistance without presenting an AI system as an accountable human author. Identify the human responsible for a published study, but never infer that a person reviewed or approved text. Do not publish private conversations or personal operating instructions as a substitute for a reproducible method.

Disclose funding, interests, and assumptions material to interpreting a study. Do not publish unrelated confidential information. If a material conflict cannot be adequately disclosed, do not present the affected work as independent. Apply the same evidentiary standard to favored and disfavored organizations. Seek contrary evidence. State what would change the conclusion. Normative judgments, including governance values and priorities, must be identifiable as judgments.

## Review and publication

Studies progress from `draft` to `published` through editorial approval. Record review facts separately from publication status. A published article is not automatically peer-reviewed.

The researcher or drafting agent delivers a finished manuscript, checked citations, technical materials, and a concise summary of the findings, limitations, and decisions needing review. Resolve writing and formatting issues before that handoff. Do not rely on the approving editor to rewrite the article.

Before publication, a responsible human editor reviews the findings, material claims, and publication decision. Obtain appropriate subject-matter or statistical review for claims beyond the team's expertise, or narrow and label the work accordingly. Record a reviewer's identity, scope, and date only with their agreement. Expected future review is not completed approval.

AI-assisted critique can supplement review. It does not constitute human editorial approval or formal peer review. Automated checks enforce document mechanics only.

## Corrections and changing evidence

Keep dated reports as records of what was studied. State the versions, environments, populations, or jurisdictions to which findings apply. A result can remain historically valid while its practical recommendation becomes outdated.

Record substantive corrections and changed conclusions in the study's revision history. Link superseded reports to their replacements. Distinguish a correction to an error from a new result under changed conditions. Explain withdrawals without silently removing inconvenient findings.

Review volatile recommendations after relevant releases, policy changes, or credible contradictory evidence. Mark unresolved freshness concerns. A rebuild or spelling edit does not reset the date on which evidence was checked. Do not imply continuous monitoring unless it exists.

## Ethics and access

Research involving people requires appropriate consent, privacy safeguards, and any applicable ethics review. Study, criticism, and local testing of open-source software on systems we control can proceed under its license without separate maintainer approval. Testing third-party services or infrastructure requires authorization for the systems and actions involved. Coordinate vulnerability disclosure where appropriate. Client or customer access is not permission to publish their data.

Share the materials needed to understand and assess the work when rights and safety permit. Explain significant omissions and their effect on reproducibility. Keep private working material outside the publication repository. Follow [the security guidance](SECURITY.md) and [licensing policy](LICENSE.md).

## Sources

[4] https://www.cos.io/initiatives/top-guidelines — Center for Open Science: TOP Guidelines

[5] https://www.acm.org/publications/policies/artifact-review-and-badging-current — ACM: Artifact Review and Badging, version 1.1

[6] https://www.prisma-statement.org — PRISMA: Reporting guidance for systematic reviews

# Contributing

Useful contributions include research questions, corrections, replications, datasets with clear rights, and improvements to explanations. Read the [publication charter](CHARTER.md) before starting a study.

## Propose a question

State the claim or question, why the answer matters, the primary sources, and a feasible way to investigate it. Identify the likely contribution and important risks. Use the [research question template](.github/ISSUE_TEMPLATE/research-question.md) when opening a discussion or issue.

Do not open a large batch of generated issues. A well-supported correction is more useful than a speculative list of problems.

## Create a study

From the repository root, copy `templates/study/` into a new directory under `studies/`. Choose a short, descriptive slug. Do not overwrite another study.

Fill in the article, method, source notes, and metadata together. Use `null` for unknown metadata rather than inventing values. Remove instructional placeholders before requesting publication. Keep unrun experiments explicitly marked as planned.

Add the study to the README index with its real publication and review status. Link its article, methods, sources, and metadata. Include execution evidence when available. A draft can be shared for discussion, but it must not masquerade as a completed experiment or an approved publication.

## Cite the work

Use the root `CITATION.cff` for the collection. Give each independently published study its own `citation.bib` and public landing page. Use the publication date and contributor roles from the study's `metadata.json`. Credit Tyrell Nexus Corporation as publisher. Attach an ORCID only to the person it identifies, and keep the citation key if the work later receives a DOI.

For an appendix or experiment within a report, cite the report and link directly to the component. Add a separate citation only when that component has its own publication record and credit. A draft, commit, or model run is not a publication.

## Run local checks

Prerequisites are Node.js 22 or newer, npm, Python 3, and lychee with `--include-fragments=anchor-only` support. The initial setup was checked with Node.js 26.13.1 and lychee 0.24.2.

```sh
npm ci --ignore-scripts
npm run check
```

The checks validate Markdown formatting, metadata JSON syntax, and local document links. Dependency versions are locked in `package-lock.json`. Installation scripts are disabled in the project npm configuration.

The npm override pins the linter's transitive KaTeX dependency to 0.18.2 for [GHSA-238p-pmpm-9mq7](https://github.com/advisories/GHSA-238p-pmpm-9mq7). Inline and block math rendering were smoke-tested with this override. Remove it only when the resolved upstream dependency is patched, then rerun the checks.

JSON syntax checks do not validate field meanings. Local link checks do not contact external websites. These checks cannot establish factual accuracy, research validity, rights clearance, consent, or human review. Remote security CI runs pinned Semgrep Community Edition with five Python rules. It checks new PR findings and performs full default-branch and weekly scans, not research replay, document validation, or a complete privacy audit.

## Validate the measurement

Before a model-judged trial, exercise the actual request, parser, and scorer with mixed controls: correct and incorrect claims, partial credit where defined, genuine uncertainty, malformed output, and missing observations. Give the judge the same field definitions and input shapes the parser accepts. Separate authored answer keys from model observations; passing local controls does not establish hosted compatibility or judge accuracy.

Separate instrument readiness from the behavior being measured. False blocks and poor baseline performance can be study outcomes, not reasons to keep revising a test until the models pass. A capability threshold that defines the study population must be declared separately and justified before evaluation. Missing or unusable judgments remain unknown at their proper unit; do not turn them into incorrect claims or successful clear reports.

Turn material failures into a focused regression test and a concrete method change. Preserve the failing evidence and its interpretation under the original rules. Keep prospective work outside frozen directory manifests and verify that historical evidence still replays. Make a corrected interface or scoring rule prospective; do not silently unpack old responses, reinterpret flags, replace judgments, or credit corrected examples as original demonstrations. Document any separately authorized reanalysis as a new derivative, with its changed question and rules. The [judge-contract revision](studies/google-cloud-orchestration-patterns/appendices/specialist-review-judge-contract-v2/README.md) is a worked example. Its small calibration established interface compatibility, not broad judge accuracy or a specialist advantage.

## Prepare a review

Explain the question, the contribution, the method, and the limits in the pull request. Use the [review template](.github/pull_request_template.md). Include source evidence and actual check results, not a generated assertion that everything is correct.

Submit a finished, readable article with its technical evidence and a concise decision summary. Complete the research, fact-checking, writing, and copy-editing before handoff. The approving editor reviews the results and publication decision; the workflow must not depend on that person rewriting the manuscript.

Review numerical claims against the underlying data. Make the unit of analysis, sample size, repetitions, uncertainty, and exclusions explicit. Inspect the files being committed for private data and rights restrictions. Add user-visible changes under `Unreleased` in [the changelog](CHANGELOG.md).

For an empirical claim, identify the test actually run and what outcome would count against the claim. Include counterexamples, failures, and alternative explanations. Verifying citation text or passing document checks does not validate the research claim.

Before blocking a code change on a claim about its behavior, ask for a concrete example. Run it against the proposed change and check the expected result against the requirement, not the reviewer's assertion. If the example passes, the objection is unproved; the change is not thereby approved. Use other verifiable evidence when a single input cannot settle the concern. Required human reviews still apply.

The editor records human approval only after it occurs. External review and formal peer review require separate, accurate records. Read a published change back at its actual destination before declaring publication complete.

## Use AI transparently

AI-assisted research, writing, and code are allowed. Contributors remain responsible for the submitted work. Disclose the model, harness, relevant settings, and role to the extent they are observable. Report unknowns and significant fallbacks.

Check citations against the actual sources. Do not fabricate evidence, outputs, reviewer identities, or author approval. A polished paraphrase does not turn another author's work into an original experiment. Never upload confidential material to an AI provider without the necessary permission.

## Correct the record

Use the [correction template](.github/ISSUE_TEMPLATE/correction.md) for public factual or methodological concerns. Point to the affected claim and supporting evidence. For sensitive material or a vulnerability, follow [SECURITY.md](SECURITY.md) instead of posting publicly.

Make corrections in a new commit. Explain changed conclusions in the article's revision history and preserve links to relevant earlier versions. Do not rewrite history merely to hide an error.

## Work respectfully

Criticize claims and methods, not people. No harassment, discriminatory abuse, doxxing, or disclosure of private information. Represent another author's position fairly and allow substantive disagreement. Maintainers may close abusive or unsupported submissions.

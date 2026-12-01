# Review method

## Question and design

The question is when adding another AI agent is justified. The contribution is a bounded comparison of advice and empirical claims, followed by a proposal that separates additional computation from a separate critic's contribution.

This is an exploratory, purposive source review. It is not systematic, preregistered, or a replication. No performance experiment was conducted.

## Source selection

Research and source checking took place on 2026-11-21. Google Cloud's agent-design guide was the starting example. Anthropic's agent-design article was selected as another provider's primary guidance. The paper was located using the exact web-search query `site:arxiv.org "Towards a Science of Scaling Agent Systems"`.

The current arXiv abstract identified version 3. The version-specific HTML was then read, with particular attention to the introduction and limitations. The source notes record the version used. Search-result descriptions were not used as substitutes for the paper.

The included set favors material directly addressing architecture choice and is not exhaustive. Secondary commentary, other empirical papers, and the vendors' broader product documentation were not surveyed. This selection cannot establish consensus or the best current implementation.

## Evidence checks and extraction limits

Claims in the November 21 background review were compared with the retrieved passages. Supporting excerpts were checked for literal presence in the extracted source text. This is an AI-assisted source check, not independent or human review.

The paper's HTML extraction omitted some mathematical notation. That review therefore avoided recomputing statistics or reproducing numerical effect estimates from that extraction. No source repository, raw experimental data, or archived provider configuration was executed or audited.

The review applies the charter's distinction between source claims and our own findings. It does not claim PRISMA compliance or formal research certification.

## AI and harness provenance

Hermes Agent assisted with retrieval, synthesis, drafting, and document checks. The active session reported provider `openai-codex` and model `gpt-6-astra-900k`. The exact provider snapshot, sampling settings, and any unreported backend routing were not independently observable.

The installed CLI reported `v0.23.3+192.g4f03cea`, with upstream revision `4f03cea9`. The importable runtime workspace did not expose a Git revision. The CLI result is recorded as a probe, not asserted to identify the running session's harness revision.

The research brief was to compare when additional agents help, use primary evidence, preserve limitations, and distinguish source review from experiments. This sentence is a reconstructed brief, not a verbatim prompt transcript. Private conversation and personal operating context are not published. Exact regeneration of the draft is not claimed.

## Review, interests, and rights

These earlier source notes were not separately reviewed as an article. They are published as supporting material for the [consolidated article](../../README.md) under its recorded editorial approval. No external subject-matter or formal peer review is claimed.

Google Cloud and Anthropic have commercial interests in agent systems. Model-provider assistance is also disclosed above. For this release, the responsible editor declared no funding or conflicts. That is a disclosure, not independent certification that no conflict exists; see the [parent metadata](../../metadata.json).

This study uses public sources and short attributed excerpts. Full source documents and raw private session logs are not redistributed. No participants, customer data, or third-party security tests were involved.

## Rechecking

Review the recommendation when the cited paper changes, a relevant model or harness release changes the comparison, or an independent test supplies contrary evidence. Preserve this dated source review when adding new measurements. A copy edit alone does not renew its evidence-check date.

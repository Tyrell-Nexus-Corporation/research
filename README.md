# Tyrell Nexus Research

[Tyrell Nexus Corporation](https://github.com/Tyrell-Nexus-Corporation) investigates claims in technology, business, and governance, and shares the evidence behind its findings.

## Research

### When does a second AI agent help?

**[Read the article: A check on Google Cloud’s five patterns](studies/google-cloud-orchestration-patterns/README.md)**

We checked the eleven papers behind Google Cloud’s recommendations and tested fresh review, five-way selection, and specialist review roles on small coding tasks. The answer depends on the task and what counts as success. More attempts can help, but selecting a good answer and verifying an objection remain separate problems. The hosted specialist pilot did not establish a useful advantage and remains an incomplete comparison.

[Five verdicts at a glance](studies/google-cloud-orchestration-patterns/README.md#executive-summary) · [Methods and replay](studies/google-cloud-orchestration-patterns/methods.md) · [Source notes](studies/google-cloud-orchestration-patterns/sources.md) · [Evidence access](studies/google-cloud-orchestration-patterns/evidence-access.md) · [Provenance and review status](studies/google-cloud-orchestration-patterns/metadata.json)

The article combines a source review, numerical reanalysis, and small original experiments. It is not a systematic review, a production-agent benchmark, or a peer-reviewed paper. Publication and review facts are recorded separately in its metadata.

[Download the report citation (BibTeX)](studies/google-cloud-orchestration-patterns/citation.bib) or [cite a particular experiment](studies/google-cloud-orchestration-patterns/CITING.md). Tyrell Nexus Corporation published the report; [Will Bohn](https://orcid.org/0009-0006-8731-496X) is its responsible editor.

## Inspect the evidence

The repository includes the original synthetic tasks, local model observations, the privacy-reduced hosted observations, saved judgments, analysis code, and figure recipes. [Evidence access](studies/google-cloud-orchestration-patterns/evidence-access.md) explains omissions and what can be reproduced without contacting a model service.

To check document formatting, metadata syntax, and local links, use Node.js 22 or newer, npm, Python 3, and lychee 0.24.2 or compatible:

```sh
npm ci --ignore-scripts
npm run check
python3 -B -m scripts.render_figures --check
```

These checks do not establish that the research claims are correct. The study methods give the commands that replay the actual calculations and saved observations.

## Corrections and reuse

Report ordinary factual or methodological concerns through the [correction template](.github/ISSUE_TEMPLATE/correction.md). For private information or security concerns, follow [SECURITY.md](SECURITY.md).

Original writing and figures use CC BY 4.0; original code uses MIT. Third-party material retains its own terms. See [LICENSE.md](LICENSE.md).

[Publication charter](CHARTER.md) · [Contributing](CONTRIBUTING.md) · [Study template](templates/study/README.md) · [Changelog](CHANGELOG.md)

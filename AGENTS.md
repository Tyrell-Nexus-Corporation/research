# Working in Tyrell Nexus Research

This repository contains research articles and their evidence. It is not an automated publishing service. Read [CHARTER.md](CHARTER.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md) before changing studies.

## Layout

- The root `README.md` is the table of contents for current and proposed research. Keep manuscripts and supporting files in the relevant study directory.
- `studies/<slug>/README.md`: one reader-facing article per investigation, with inline citations. Keep tests of individual claims, their run notes, figures, code, and data under that investigation; a new experiment does not by itself need a new article.
- `methods.md`, `sources.md`, and `metadata.json` in that directory: method, evidence, provenance, and review status.
- `templates/study/`: reusable starting documents, not a published study.
- `LICENSE.md` and `LICENSES/`: writing and code licenses, with third-party exceptions.

## Checks

Run from the repository root with Node.js 22 or newer, npm, Python 3, and lychee 0.24.2 or compatible:

```sh
npm ci --ignore-scripts
npm run check
```

These commands check formatting, JSON syntax, and local links. They do not validate research claims or review status. The security workflow runs pinned Semgrep Community Edition with five Python rules, checking new PR findings and the full default branch weekly. It does not run the research replays, document checks, or privacy scan. No website build is configured.

For data figures, run `python3 -B -m scripts.render_figures --check` at the root. Omit `--check` to redraw them from saved results with the study-local `figures/plot.py` files; this does not rerun the experiments. The [article template](templates/study/README.md#what-the-evidence-shows) covers captions, alt text, and when to use a diagram instead.

## Research invariants

- Never describe a proposed experiment as executed or a vendor's claim as our measurement.
- For empirical claims, run tests that could contradict them. Citation checks and source summaries are not empirical validation.
- Deliver finished writing and a concise evidence summary. Do not rely on the maintainer to rewrite the manuscript or infer approval from expected future review.
- Attach important claims to primary evidence. Mark unknown provenance rather than filling it by inference.
- Keep the accessible explanation consistent with the technical limitations.
- Record actual model and harness identities when observable, including relevant fallback behavior. Keep private prompts, credentials, and personal context out of the repository.
- Publication status, human review, external review, and formal peer review are distinct facts. Do not grant any of them through automated checks.
- Preserve version-specific findings. Record corrections and update dates only when substantive work happens.
- Update the README index and the `Unreleased` changelog for reader-visible additions. Follow the publication and correction process in CONTRIBUTING.md.

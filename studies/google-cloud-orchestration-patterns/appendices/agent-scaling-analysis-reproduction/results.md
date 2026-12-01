# Appendix: checking the agent-scaling release

[Article: splitting the work](../../README.md#2-split-work-that-can-be-done-separately) · [Fixed inputs and replay commands](methods.md) · [Output and hashes](evidence/manifest.json) · [Numerical summary](evidence/summary.json)

This November 21 check predates the investigation of Google’s five patterns. It tested the release guide’s regression target, not the finance and planning scores compared in the article. No models were rerun. R² measures statistical fit, not the share of tasks an agent solved.

| Released script | Configurations | Training R² | Mean five-fold R² | Matches the guide at three decimals? |
| --- | ---: | ---: | ---: | --- |
| v2.1.3 default | 270 | 0.4691 | 0.3674 | No |
| v2.2.3 default | 260 | 0.4633 | 0.3728 | Yes |
| v2.2.3 reproduction entry point | 260 | 0.4633 | 0.3728 | Yes |

![The older default used 180 embedded configurations and 90 from a CSV. The corrected release excluded ten groups, leaving 260 for both entry points.](figures/configuration-counts.svg)

The [independent input count](evidence/summary.json) agreed with the scripts. The authors had already [documented the correction](sources.md); we knew what to expect. Both corrected entry points use the authors’ data and share functions. Reproducing the reported fit does not validate the underlying observations or show that the regression can pick an architecture for a new task.

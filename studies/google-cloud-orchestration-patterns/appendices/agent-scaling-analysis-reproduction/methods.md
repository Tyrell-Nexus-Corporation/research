# Reproduction method

## Scope

Test whether the default released analysis and its dedicated reproduction entry point match the release documentation's 260-configuration regression target. The older release is an adverse comparison. This is computational reproduction from released observations, not an independent model-performance experiment.

The authors' correction was read before execution. The [pre-execution protocol](evidence/protocol.md) states the target and possible contradiction. This local record is not an independent preregistration or proof of an advance prediction.

## Fixed inputs

- Original release v2.1.3: `358d67e24c616073127ce1a8b78d4b632162848c`.
- Corrected release v2.2.3: `8673d6a8d5a764a07b08e4283492380d80257223`.
- Released `scripts/extended_mixed_effects_6benchmarks.py`, including its embedded observations, and `scripts/per_instance_results_swe_tb.csv`.
- Corrected release's `scripts/reproduce_published_regression.py` as a second entry point, not an independent implementation.

The original files were exported with `git archive` and compared byte for byte with their Git blobs before execution. The evidence manifest records SHA-256 hashes of the executed inputs and captured outputs. No upstream source changes were made.

## Execution

The three entry points each ran once under Python 3.12.16. The primary analysis package versions match the released lockfile. The complete resolved package list is preserved in [requirements.txt](evidence/requirements.txt) and the manifest.

Transitive dependencies were resolved for this local environment and are pinned in the recorded requirements. This is not a reconstruction of the authors' full original runtime.

The [historical run driver](evidence/runner.py) used Bubblewrap with an unshared network namespace, a cleared environment, read-only source and interpreter mounts, and private temporary storage. No credentials, model calls, benchmark setup scripts, or external services were used by the analysis runs. Preflight interpreter-path issues were resolved before any analysis script executed.

The scripts retain the authors' feature preparation, ordinary-least-squares fit, and five-fold split with random seed 42. The reported fold standard deviations describe variation across those folds, not uncertainty from independent repeated experiments. Upstream warning suppression was not changed. Captured stderr includes a Python warning about an escape sequence in an upstream docstring; all analysis processes exited successfully.

## Assessment

The target is a row count of 260 and scores that round to 0.463 and 0.373. The comparison uses the six-benchmark result, not the four-benchmark output also printed by the default script. The observed values and explicit pass or fail comparisons are in `evidence/summary.json`.

An additional count used Python's CSV reader to group the released rows by dataset, architecture, provider, and model. The embedded configuration list was read with `ast.literal_eval`, without executing it. This independently checks row selection, not the regression formula or original measurements.

The confirmed release correction is already documented by the authors. We do not claim its discovery or attribute every numerical difference solely to excluding rows. This audit also does not establish that the regression design supports broader causal or deployment claims.

## Repeat the calculation

Prerequisites are Git, Python 3, uv, and Linux with Bubblewrap and unprivileged user namespaces available. Inspect the upstream scripts before running them. Use a disposable workspace outside the publication repository.

From this study directory:

```sh
WORK=$(mktemp -d "${TMPDIR:-$HOME/.cache}/agent-scaling.XXXXXX")
cp evidence/runner.py "$WORK/run_checks.py"
cp evidence/protocol.md "$WORK/protocol.md"
git clone --filter=blob:none --no-checkout https://github.com/ybkim95/agent-scaling.git "$WORK/upstream"
git -C "$WORK/upstream" checkout 8673d6a8d5a764a07b08e4283492380d80257223
git -C "$WORK/upstream" fetch origin 358d67e24c616073127ce1a8b78d4b632162848c
mkdir "$WORK/old-exact"
git -C "$WORK/upstream" archive 358d67e24c616073127ce1a8b78d4b632162848c scripts/extended_mixed_effects_6benchmarks.py scripts/per_instance_results_swe_tb.csv LICENSE | tar -x -C "$WORK/old-exact"
uv venv --python 3.12.16 "$WORK/venv"
uv pip install --python "$WORK/venv/bin/python" -r evidence/requirements.txt
python "$WORK/run_checks.py"
```

The driver refuses to overwrite existing output. Inspect the new `results/manifest.json`, exit codes, hashes, stdout, and stderr. Compare the inputs with this report's manifest before treating the run as a reproduction of these versions. The driver records declared release identifiers; the pinned checkout commands and input hashes establish which code was used.

The Bubblewrap path in the historical driver is `/usr/sbin/bwrap`, as installed on the execution host. On a different distribution, resolve the executable location before use and record any driver change. Do not weaken the sandbox to run an uninspected script.

## Availability and rights

Only our report, execution evidence, and run driver are included here. The upstream experiment framework and raw benchmark datasets are not copied into this publication. The upstream MIT notice is retained alongside the captured output. Human editorial approval and independent review remain outstanding; machine checks do not supply either.

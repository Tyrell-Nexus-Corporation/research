"""Run fixed upstream analysis scripts with no network or inherited credentials."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parent
RESULTS = BASE / "results"
RESULTS.mkdir(exist_ok=True)
if any(RESULTS.iterdir()):
    raise RuntimeError("Refusing to overwrite existing run evidence")
VENV = BASE / "venv"
PYTHON_BASE = (VENV / "bin/python").resolve().parent.parent
PYTHON_ALIAS = Path(os.readlink(VENV / "bin/python")).parent.parent


def sandbox(source: Path, arguments: list[str]) -> list[str]:
    return [
        "/usr/sbin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
        "--clearenv", "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/tmp", "--ro-bind", str(PYTHON_BASE), str(PYTHON_BASE),
        "--ro-bind", str(PYTHON_BASE), str(PYTHON_ALIAS),
        "--ro-bind", str(VENV), "/venv", "--ro-bind", str(source), "/work",
        "--chdir", "/work", "--setenv", "HOME", "/tmp",
        "--setenv", "PATH", "/venv/bin:/usr/bin",
        "--setenv", "PYTHONNOUSERSITE", "1",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "OPENBLAS_NUM_THREADS", "1",
        "--setenv", "OMP_NUM_THREADS", "1",
        "/venv/bin/python", *arguments,
    ]


probe = subprocess.run(
    sandbox(BASE / "upstream", ["-c", "import sys, json, importlib.metadata as m; print(json.dumps({'python':sys.version,'packages':{d.metadata['Name']:d.version for d in m.distributions()}}))"]),
    capture_output=True, text=True, timeout=30, check=True,
)
manifest: dict[str, object] = {
    "environment": json.loads(probe.stdout),
    "isolation": "Bubblewrap: network unshared, environment cleared, inputs read-only, private temporary filesystem.",
    "protocol_sha256": hashlib.sha256((BASE / "protocol.md").read_bytes()).hexdigest(),
    "runs": [],
}
runs: list[dict[str, object]] = []
conditions = [
    ("v2.1.3-default", "old-exact", "358d67e24c616073127ce1a8b78d4b632162848c", "scripts/extended_mixed_effects_6benchmarks.py"),
    ("v2.2.3-default", "upstream", "8673d6a8d5a764a07b08e4283492380d80257223", "scripts/extended_mixed_effects_6benchmarks.py"),
    ("v2.2.3-reproduction", "upstream", "8673d6a8d5a764a07b08e4283492380d80257223", "scripts/reproduce_published_regression.py"),
]
for label, directory, revision, entrypoint in conditions:
    source = BASE / directory
    inputs = {entrypoint, "scripts/extended_mixed_effects_6benchmarks.py", "scripts/per_instance_results_swe_tb.csv"}
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result = subprocess.run(sandbox(source, [entrypoint]), capture_output=True, text=True, timeout=120)
    ended = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RESULTS / f"{label}.stdout.txt").write_text(result.stdout, encoding="utf-8")
    (RESULTS / f"{label}.stderr.txt").write_text(result.stderr, encoding="utf-8")
    runs.append({
        "condition": label, "revision": revision, "entrypoint": entrypoint,
        "started_at": started, "finished_at": ended, "exit_code": result.returncode,
        "input_sha256": {p: hashlib.sha256((source / p).read_bytes()).hexdigest() for p in sorted(inputs)},
        "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest(),
        "stderr_sha256": hashlib.sha256(result.stderr.encode()).hexdigest(),
    })
    manifest["runs"] = runs
    (RESULTS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(label, "exit", result.returncode, flush=True)
assert len(runs) == len(conditions)
if any(run["exit_code"] != 0 for run in runs):
    sys.exit(1)

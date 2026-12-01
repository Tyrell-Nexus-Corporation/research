"""Compare team scores with same-model single-agent scores in Kim et al.'s CSV."""

import argparse
import csv
import hashlib
import io
import json
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
from statistics import mean

DATASETS = ("finance-agent", "plancraft-test")
TEAMS = ("centralized", "decentralized", "hybrid", "independent")
SINGLE = "single-agent"
Model = tuple[str, str]  # Family and model identifier in the source file.
Scores = dict[tuple[str, str], dict[Model, Fraction]]


@dataclass(frozen=True)
class Comparison:
    dataset: str
    team: str
    single_mean: float
    team_mean: float
    difference_points: float
    relative_percent: float
    relative_percent_from_3dp_means: float
    wins: int
    ties: int
    losses: int
    model_differences_points: dict[str, float]


def read_scores(raw: bytes) -> tuple[int, Scores]:
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if reader.fieldnames != ["dataset", "architecture", "family", "model", "performance"]:
        raise ValueError(f"Unexpected CSV header: {reader.fieldnames}")
    scores: Scores = {}
    total = 0
    for row in reader:
        total += 1
        dataset, arch = row["dataset"], row["architecture"]
        if dataset not in DATASETS:
            continue
        if arch != SINGLE and arch not in {"multi-agent-" + t for t in TEAMS}:
            raise ValueError(f"Unexpected architecture: {arch}")
        model = (row["family"], row["model"])
        score = Fraction(row["performance"])
        group = scores.setdefault((dataset, arch), {})
        if not all(model) or model in group or not 0 <= score <= 1:
            raise ValueError(f"Invalid or duplicate configuration: {dataset}, {arch}, {model}")
        group[model] = score
    expected = set(scores[DATASETS[0], SINGLE])
    if len(expected) != 9:
        raise ValueError(f"Expected nine baseline models, got {len(expected)}")
    for dataset in DATASETS:
        for arch in (SINGLE, *("multi-agent-" + t for t in TEAMS)):
            if scores.get((dataset, arch), {}).keys() != expected:
                raise ValueError(f"Unpaired model coverage: {dataset}, {arch}")
    return total, scores


def change(team: Fraction, single: Fraction) -> Fraction:
    if single == 0:
        raise ValueError("Relative change is undefined for a zero baseline")
    return 100 * (team - single) / single


def compare(dataset: str, team: str, scores: Scores) -> Comparison:
    single = scores[dataset, SINGLE]
    paired = scores[dataset, "multi-agent-" + team]
    a, b = mean(single.values()), mean(paired.values())
    diffs = {f"{f}/{m}": 100 * (paired[f, m] - single[f, m]) for f, m in sorted(single)}
    return Comparison(
        dataset, team, float(a), float(b), float(100 * (b - a)), float(change(b, a)),
        float(change(round(b, 3), round(a, 3))),
        sum(d > 0 for d in diffs.values()), sum(d == 0 for d in diffs.values()),
        sum(d < 0 for d in diffs.values()), {model: float(d) for model, d in diffs.items()},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    raw = parser.parse_args().csv.read_bytes()
    total, scores = read_scores(raw)
    comparisons = [compare(d, t, scores) for d in DATASETS for t in TEAMS]
    print(json.dumps({
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "total_configurations": total,
        "included_configurations": sum(map(len, scores.values())),
        "comparisons": [asdict(c) for c in comparisons],
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

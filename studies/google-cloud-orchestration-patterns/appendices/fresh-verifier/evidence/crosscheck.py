"""Second calculation of the fixed pilot's headline counts. No model or network required."""

import json
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from itertools import accumulate, pairwise, takewhile
from pathlib import Path
from statistics import median_low

from oracle import table
from tasks import DOMAIN


def reference(family, xs):
    if family == 'runs':
        return int(bool(xs)) + sum(a != b for a, b in pairwise(xs))
    if family == 'peak':
        return next((i for i in range(len(xs)) if all(xs[i] >= y for y in xs)), -1)
    if family == 'round':
        return int((Decimal(sum(xs)) / len(xs)).to_integral_value(rounding=ROUND_HALF_UP)) if xs else 0
    if family == 'windows':
        return len([1 for a, b in pairwise(xs) if a + b >= 3])
    if family == 'rises':
        best = current = int(bool(xs))
        for a, b in pairwise(xs):
            current = current + 1 if b > a else 1
            best = max(best, current)
        return best
    if family == 'median':
        return median_low(xs) if xs else -1
    if family == 'limit':
        return next((i for i, v in enumerate(accumulate(xs)) if v >= 3), -1)
    if family == 'chunks':
        return sum(any(xs[i:i + 2]) for i in range(0, len(xs), 2))
    if family == 'drop':
        return sum(sorted(xs)[:-1])
    if family == 'terminator':
        return sum(takewhile(bool, xs))
    raise KeyError(family)


def crosscheck(root):
    records = [json.loads(line) for line in (root / 'run.jsonl').read_text().splitlines()]
    reported = json.loads((root / 'results.json').read_text())
    failures = {}
    counts = Counter()
    for row in records:
        if row['kind'] == 'build' and 'audit' in row:
            family = row['family']
            expr = json.loads(row['call']['response'])['expression']
            actual = table(family, row['version'], expr)  # Shared restricted execution, separate expected results.
            truth = {x: reference(family, x) for x in DOMAIN}
            bad = {x: truth[x] for x, v in zip(DOMAIN, actual, strict=True) if truth[x] != v}
            if len(bad) != row['audit']['wrong_inputs']:
                raise ValueError(f'Input-table disagreement on {family}, variant {row["version"]}')
            failures[row['item']] = bad
        if row['kind'] != 'review':
            continue
        bad = failures[row['item']]
        r, a, call = row['repeat'], row['arm'], row['call']
        counts[r, a, 'defective_opportunities' if bad else 'clean_opportunities'] += 1
        if call['truncated'] or call['stop_type'] != 'eos':
            counts[r, a, 'invalid_reviews'] += 1
            continue
        answer = json.loads(call['response'])
        rejected = answer['verdict'] == 'reject'
        if bad and rejected:
            counts[r, a, 'defects_rejected'] += 1
            xs = tuple(answer['xs'])
            if xs in bad and all(type(v) is int for v in xs) and type(answer['expected']) is int and bad[xs] == answer['expected']:
                counts[r, a, 'defects_demonstrated'] += 1
        if not bad:
            counts[r, a, 'clean_rejected' if rejected else 'clean_accepted'] += 1
    for r, targets in enumerate(reported['by_repetition']):
        for a in ('fresh', 'self'):
            for metric, value in targets[a].items():
                if counts[r, a, metric] != value:
                    raise ValueError(f'Count disagreement: {r}, {a}, {metric}')
    print(f'Second calculation matches: {len(failures)} patch tables, {len(DOMAIN)} inputs each, all per-arm and per-seed counts.')


if __name__ == '__main__':
    crosscheck(Path(__file__).resolve().parent)

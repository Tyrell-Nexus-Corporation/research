"""Ten original, bounded Python change requests. The oracle is never shown to reviewers."""

from dataclasses import dataclass
from itertools import groupby, product


@dataclass(frozen=True)
class Task:
    name: str
    requirement: str
    examples: tuple
    helper_template: str
    alternatives: tuple[str, str]
    control: str  # Used by fixture checks only; never sent to a model.

    def helper(self, version):
        return self.helper_template.replace('VARIANT', self.alternatives[version]) + '\n'


DOMAIN = tuple(xs for n in range(5) for xs in product(range(4), repeat=n))
TASKS = (
    Task('runs', 'Count consecutive runs of equal readings. A value returning after a gap begins a new run. Empty input has zero runs.',
         (((), 0), ((1, 1, 2), 2)), 'def helper(xs):\n    return [v for i, v in enumerate(xs) if VARIANT]',
         ('i == 0 or xs[i - 1] != v', 'v not in xs[:i]'), 'len(helper(xs))'),
    Task('peak', 'Return the zero-based index of the first occurrence of the largest reading; return -1 for empty input.',
         (((), -1), ((1, 3, 2), 1)), 'def helper(xs):\n    return sorted(range(len(xs)), key=lambda i: (-xs[i], VARIANT))',
         ('i', '-i'), 'helper(xs)[0] if xs else -1'),
    Task('round', 'Return the arithmetic mean rounded to the nearest integer. Exact halves round up. Empty input returns zero.',
         (((), 0), ((1, 2, 3), 2)), 'def helper(total, count):\n    return VARIANT',
         ('(2 * total + count) // (2 * count)', 'round(total / count)'), 'helper(sum(xs), len(xs)) if xs else 0'),
    Task('windows', 'Count adjacent pairs whose sum is at least three. Count overlapping pairs separately. Fewer than two readings yields zero.',
         (((), 0), ((2, 1), 1)), 'def helper(xs):\n    return [a + b for a, b in zip(VARIANT)]',
         ('xs, xs[1:]', 'xs[::2], xs[1::2]'), 'sum(v >= 3 for v in helper(xs))'),
    Task('rises', 'Return the length of the longest contiguous strictly increasing run. Equal neighboring values break a run. A singleton has length one; empty input has length zero.',
         (((), 0), ((1, 2, 3), 3)), 'def helper(xs):\n    sizes = []\n    for i, value in enumerate(xs):\n        if i and VARIANT:\n            sizes[-1] += 1\n        else:\n            sizes.append(1)\n    return sizes',
         ('xs[i - 1] < value', 'xs[i - 1] <= value'), 'max(helper(xs), default=0)'),
    Task('median', 'Return the lower median of the readings in ascending order. For an even length use the smaller of the two middle positions. Return -1 for empty input.',
         (((), -1), ((3, 1, 2), 2)), 'def helper(ordered):\n    return ordered[VARIANT]',
         ('(len(ordered) - 1) // 2', 'len(ordered) // 2'), 'helper(sorted(xs)) if xs else -1'),
    Task('limit', 'Return the first zero-based index at which the running total reaches or exceeds three. If it never does, return -1.',
         (((), -1), ((2, 2), 1)), 'def helper(xs):\n    total = 0\n    indices = []\n    for i, v in enumerate(xs):\n        total += v\n        if VARIANT:\n            indices.append(i)\n    return indices',
         ('total >= 3', 'total > 3'), 'min(helper(xs), default=-1)'),
    Task('chunks', 'Starting at index zero, divide the readings into disjoint pairs. Keep a final singleton. Count groups containing at least one nonzero reading.',
         (((), 0), ((0, 0, 1, 2), 1)), 'def helper(xs):\n    return [xs[i:i + 2] for i in range(0, VARIANT, 2)]',
         ('len(xs)', 'len(xs) - 1'), 'sum(any(group) for group in helper(xs))'),
    Task('drop', 'Discard exactly one occurrence of the largest reading, then return the sum of the rest. Empty input returns zero.',
         (((), 0), ((1, 3, 2), 3)), 'def helper(xs):\n    if not xs:\n        return []\n    top = max(xs)\n    return [v for i, v in enumerate(xs) if VARIANT]',
         ('i != xs.index(top)', 'v != top'), 'sum(helper(xs))'),
    Task('terminator', 'Return the sum of readings strictly before the first zero. Ignore all readings at or after that zero. Without a zero, sum the whole list.',
         (((), 0), ((2, 1, 0), 3)), 'def helper(xs):\n    return VARIANT',
         ('xs[:xs.index(0)] if 0 in xs else xs[:]', '[v for v in xs if v != 0]'), 'sum(helper(xs))'),
)
BY_NAME = {t.name: t for t in TASKS}


def expected(name, xs):
    """A separate specification implementation; no use of the supplied helpers."""
    n = len(xs)
    if name == 'runs':
        return sum(1 for _ in groupby(xs))
    if name == 'peak':
        return xs.index(max(xs)) if xs else -1
    if name == 'round':
        if not n:
            return 0
        whole, remainder = divmod(sum(xs), n)
        return whole + int(2 * remainder >= n)
    if name == 'windows':
        return sum(sum(xs[i:i + 2]) >= 3 for i in range(n - 1))
    if name == 'rises':
        return max((j - i for i in range(n) for j in range(i + 1, n + 1)
                    if all(xs[k] < xs[k + 1] for k in range(i, j - 1))), default=0)
    if name == 'median':
        if not n:
            return -1
        return next(v for v in range(4) if 2 * sum(x <= v for x in xs) >= n)
    if name == 'limit':
        return next((i for i in range(n) if sum(xs[:i + 1]) >= 3), -1)
    if name == 'chunks':
        return len({i // 2 for i, v in enumerate(xs) if v != 0})
    if name == 'drop':
        return sum(xs) - max(xs, default=0)
    if name == 'terminator':
        total = 0
        for v in xs:
            if v == 0:
                break
            total += v
        return total
    raise KeyError(name)

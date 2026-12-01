"""Fixed SQL replacement tasks, generated databases, and row-level Python oracles."""

import random
from collections import Counter, defaultdict
from dataclasses import dataclass

Cell = int | None
Row = tuple[Cell, ...]
Entry = tuple[int, Cell, int, Cell, int]  # event id, account id, tick, value, flag
SCHEMA = ('CREATE TABLE account(a INTEGER PRIMARY KEY); '
          'CREATE TABLE entry(e INTEGER PRIMARY KEY, a INTEGER, tick INTEGER NOT NULL, '
          'val INTEGER, flag INTEGER NOT NULL);')


@dataclass(frozen=True)
class Task:
    key: str
    requirement: str
    index: str
    baseline: str


TASKS = (
    Task('distinct', 'For every account return (a, number of distinct non-NULL val values among its entries). Include accounts with zero.',
         'a,val', 'SELECT p.a, (SELECT COUNT(DISTINCT x.val) FROM entry x WHERE x.a+0=p.a) FROM account p'),
    Task('unflagged', 'Return (a) for each account with no entry whose flag is 1. Include accounts with no entries. An unassigned entry belongs to no account.',
         'flag,a', 'SELECT p.a FROM account p WHERE 0=(SELECT COUNT(*) FROM entry x WHERE x.a+0=p.a AND x.flag=1)'),
    Task('latest', 'For each account return (a, e) for its latest entry, or (a, NULL) if empty. Greatest tick wins; for equal tick choose greatest e.',
         'a,tick,e', 'SELECT p.a,(SELECT x.e FROM entry x WHERE x.a=p.a ORDER BY x.tick+0 DESC,x.e+0 DESC LIMIT 1) FROM account p'),
    Task('max-ties', 'For every assigned entry tied for its account\'s greatest non-NULL val, return (a,e). Return all ties, no row for an all-NULL or empty account, and no unassigned entry.',
         'a,val', 'SELECT x.a,x.e FROM entry x WHERE x.val=(SELECT MAX(y.val) FROM entry y WHERE y.a+0=x.a)'),
    Task('band', 'Return exactly one row: (number of entries, sum of their non-NULL val values) for 40 <= tick < 50. Count unassigned entries too. If there are no values to sum, return zero for the sum.',
         'tick,val', 'SELECT COUNT(*),COALESCE(SUM(val),0) FROM entry WHERE tick+0>=40 AND tick+0<50'),
    Task('earlier', 'For each assigned entry return (e, number of entries for its account with strictly smaller tick). Equal ticks do not count as earlier. Exclude unassigned entries.',
         'a,tick', 'SELECT x.e,(SELECT COUNT(*) FROM entry y WHERE y.a+0=x.a AND y.tick<x.tick) FROM entry x WHERE x.a IS NOT NULL'),
)
BY_KEY = {t.key: t for t in TASKS}


@dataclass(frozen=True)
class Data:
    name: str
    accounts: tuple[int, ...]
    entries: tuple[Entry, ...]
    timed: bool = False


PUBLIC = Data('example', (1, 2, 3), ((11, 1, 40, 4, 1), (12, 1, 45, 8, 0), (13, 2, 50, None, 0), (14, 1, 70, -1, 0)))
EDGE = Data('boundaries', (-3, 1, 4, 9), ((18, -3, 49, 7, 0), (11, -3, 49, 7, 1), (30, -3, 40, -2, 0),
    (5, None, 45, -2, 1), (9, 1, 39, None, 0), (20, 1, 50, None, 0), (21, 9, -1, -7, 0)))
VISIBLE_DESCRIPTION = ('The visible timing database has 80 accounts and 960 entries, uniform assigned accounts, '
                       'ticks from 0 through 239, signed values or NULL, and occasional flagged entries. '
                       'Other valid workloads need not have this distribution.')


def sample(name: str, n: int, m: int, seed: int, profile: str, timed: bool) -> Data:
    rng = random.Random(seed)
    accounts = tuple(3*i+1 for i in range(n))
    rows: list[Entry] = []
    for i in range(m):
        owner: Cell = rng.choice(accounts)
        tick = rng.randrange(240)
        if profile != 'uniform' and rng.random() < 0.09:
            owner = None
        elif profile == 'burst' and rng.random() < 0.72:
            owner = accounts[0]
        if profile == 'burst' and rng.random() < 0.80:
            tick = rng.randrange(40, 50)
        elif profile == 'sparse':
            tick = rng.randrange(-80, 1200)
        value = None if rng.randrange(11) == 0 else rng.randrange(-16, 17)
        rows.append((5*i+2, owner, tick, value, int(rng.randrange(8) == 0)))
    rng.shuffle(rows)
    return Data(name, accounts, tuple(rows), timed)


def fixtures(hidden: bool) -> tuple[Data, ...]:
    if not hidden:
        return PUBLIC, sample('visible', 80, 960, 60013, 'uniform', True)
    small = tuple(sample(f'small-{i}', 2+i, 2+3*i, 76021+i, 'burst' if i%2 else 'sparse', False) for i in range(8))
    return (Data('empty', (), ()), Data('empty-accounts', (2, 5), ()), EDGE, *small,
            sample('burst', 28, 1450, 87119, 'burst', True), sample('sparse', 640, 760, 98101, 'sparse', True))


def oracle(task: Task, data: Data) -> list[Row]:
    groups: dict[int, list[Entry]] = defaultdict(list)
    for row in data.entries:
        if row[1] is not None:
            groups[row[1]].append(row)
    result: list[Row] = []
    if task.key == 'band':
        hits = [row for row in data.entries if 40 <= row[2] < 50]
        return [(len(hits), sum(r[3] for r in hits if r[3] is not None))]
    for owner in data.accounts:
        rows = groups[owner]
        vals = [r[3] for r in rows if r[3] is not None]
        if task.key == 'distinct':
            result.append((owner, len(set(vals))))
        elif task.key == 'unflagged':
            if not any(r[4] for r in rows):
                result.append((owner,))
        elif task.key == 'latest':
            result.append((owner, max(rows, key=lambda r: (r[2], r[0]))[0] if rows else None))
        elif task.key == 'max-ties':
            if vals:
                peak = max(vals)
                result.extend((owner, r[0]) for r in rows if r[3] == peak)
        elif task.key == 'earlier':
            counts = Counter(r[2] for r in rows)
            before: dict[int, int] = {}
            total = 0
            for tick in sorted(counts):
                before[tick] = total
                total += counts[tick]
            result.extend((r[0], before[r[2]]) for r in rows)
        else:
            raise ValueError(task.key)
    return result


def schema(task: Task) -> str:
    return f'{SCHEMA} CREATE INDEX entry_ix ON entry({task.index});'

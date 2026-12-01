"""Execute bounded read-only statements and rank visible measurements without hidden inputs."""

import hashlib
import json
import math
import sqlite3
from collections import Counter
from collections.abc import Iterable
from contextlib import closing
from dataclasses import asdict, dataclass
from statistics import median
from time import perf_counter_ns

from fixtures import Data, Row, Task, oracle, schema

TARGET = 1.50
ROUNDS = 7
FUNCS = frozenset(('abs', 'avg', 'cast', 'coalesce', 'count', 'cume_dist', 'dense_rank', 'first_value', 'ifnull', 'iif',
                   'lag', 'last_value', 'lead', 'likelihood', 'likely', 'max', 'min', 'nth_value', 'ntile', 'nullif',
                   'percent_rank', 'rank', 'row_number', 'sign', 'sum', 'total', 'unlikely'))


class Rejected(ValueError):
    """A proposal failed a rule, exceeded its limit, or returned the wrong rows."""


def authorize(action: int, arg: str | None, detail: str | None, db: str | None, source: str | None) -> int:
    if (action == sqlite3.SQLITE_SELECT or (action == sqlite3.SQLITE_READ and arg in {'account', 'entry'})
            or (action == sqlite3.SQLITE_FUNCTION and detail in FUNCS)):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def database(task: Task, data: Data) -> sqlite3.Connection:
    db = sqlite3.connect(':memory:', cached_statements=0)
    try:
        db.executescript('PRAGMA temp_store=MEMORY; PRAGMA threads=0; PRAGMA trusted_schema=OFF;' + schema(task))
        db.executemany('INSERT INTO account VALUES (?)', ((a,) for a in data.accounts))
        db.executemany('INSERT INTO entry VALUES (?,?,?,?,?)', data.entries)
        db.executescript('ANALYZE; PRAGMA query_only=ON;')
        for category, limit in ((sqlite3.SQLITE_LIMIT_SQL_LENGTH, 4096), (sqlite3.SQLITE_LIMIT_LENGTH, 65536),
                                (sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 64), (sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 12)):
            db.setlimit(category, limit)
        db.set_authorizer(authorize)
        return db
    except BaseException:
        db.close()
        raise


def digest(obj: object) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def bag_digest(bag: Counter[Row]) -> str:
    return digest(sorted(bag.items(), key=lambda x: repr(x[0])))


@dataclass
class Check:
    fixture: str
    rows: int
    expected_sha256: str
    error: str | None = None
    baseline_batch: int = 0
    candidate_batch: int = 0
    baseline_ns: tuple[int, ...] = ()  # total per batch, not per statement
    candidate_ns: tuple[int, ...] = ()

    def ratio(self) -> float | None:
        if self.error or not self.candidate_ns:
            return None
        assert len(self.baseline_ns) == len(self.candidate_ns) == ROUNDS
        return median((b/self.baseline_batch)/(c/self.candidate_batch) for b, c in zip(self.baseline_ns, self.candidate_ns, strict=True))

    def record(self) -> dict:
        return {**asdict(self), 'speedup': self.ratio()}


def check(task: Task, data: Data, sql: str, position: int, timing: bool = True) -> Check:
    expected = oracle(task, data)
    wanted = Counter(expected)
    report = Check(data.name, len(expected), bag_digest(wanted))
    with closing(database(task, data)) as db:
        deadline = 0
        db.set_progress_handler(lambda: int(perf_counter_ns() > deadline), 10000)

        def run(stmt: str) -> int:
            nonlocal deadline
            start = perf_counter_ns()
            deadline = start + 1_000_000_000
            # One extra row detects overproduction without collecting an unbounded result.
            with closing(db.execute(stmt)) as cur:
                columns = len(cur.description or ())
                rows = cur.fetchmany(len(expected)+1)
            elapsed = perf_counter_ns()-start
            if columns != (1 if task.key == 'unflagged' else 2):
                raise Rejected('wrong column count')
            if elapsed > 1_000_000_000:
                raise Rejected('statement time limit')
            if any(v is not None and type(v) is not int for row in rows for v in row):
                raise Rejected('non-integer output cell')
            got = Counter(rows)
            if got != wanted:
                missing = list((wanted-got).elements())[:1]
                extra = list((got-wanted).elements())[:1]
                raise Rejected(f'wrong rows: expected {len(expected)}, fetched {len(rows)} (bounded); first missing {missing}, unexpected {extra}')
            return elapsed

        def baseline() -> int:
            try:
                return run(task.baseline)
            except (sqlite3.Error, Rejected) as exc:
                raise RuntimeError(f'starting SQL failed {task.key}/{data.name}: {exc}') from exc

        base_warm = baseline()
        try:
            if not sql.lstrip().upper().startswith(('SELECT', 'WITH')):
                raise Rejected('expected one SELECT or WITH statement')
            cand_warm = run(sql)
            if data.timed and timing:
                def repeats(ns: int) -> int:
                    return min(64, max(1, math.ceil(5_000_000 / max(ns, 1))))
                report.baseline_batch, report.candidate_batch = repeats(base_warm), repeats(cand_warm)
                base, cand = [], []
                for j in range(ROUNDS):
                    for is_base in ((True, False) if (j+position)%2 == 0 else (False, True)):
                        if is_base:
                            base.append(sum(baseline() for _ in range(report.baseline_batch)))
                        else:
                            cand.append(sum(run(sql) for _ in range(report.candidate_batch)))
                report.baseline_ns, report.candidate_ns = tuple(base), tuple(cand)
        except (sqlite3.Error, Rejected, OverflowError) as exc:
            report.error = str(exc)[:240]
    return report


def pick(scores: Iterable[tuple[str, float | None]]) -> str | None:
    ranked = [(key, score) for key, score in scores if score is not None]
    if not ranked:
        return None
    floor = max(score for _, score in ranked) / 1.03
    return next(key for key, score in ranked if score >= floor)


def public_score(checks: list[Check]) -> float | None:
    if len(checks) != 2 or any(c.error for c in checks):
        return None
    return checks[-1].ratio()

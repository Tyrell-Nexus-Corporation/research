"""Open an existing selection lock, then score the sealed picks and remaining SQL."""

import argparse
import json
import os
import time
from collections.abc import Iterator
from pathlib import Path

from fixtures import BY_KEY, TASKS, fixtures
from measure import Check, check, digest, pick, public_score
from trial import (
    ARMS,
    MODEL,
    checksum,
    decode,
    frozen,
    prompt,
    revision_context,
    sequence,
    task_order,
    utc,
)


def records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def unpack(record: dict) -> Check:
    obj = Check(**{k:v for k,v in record.items() if k != 'speedup'})
    if obj.ratio() != record['speedup']:
        raise ValueError('speedup differs from paired measurements')
    return obj


def locked(folder: Path) -> tuple[dict, dict[str,dict], dict]:
    src = folder/'visible.jsonl'
    lock = json.loads((folder/'lock.json').read_text())
    log = records(src)
    if (lock['visible_sha256'] != checksum(src) or log[0]['frozen'] != frozen() or log[0]['kind'] != 'start'
            or log[-1]['kind'] != 'end' or lock['utc'] < log[-1]['utc'] or log[0]['model'] != log[-1]['model']
            or log[0]['fingerprint'] != log[-1]['fingerprint']):
        raise ValueError('invalid or incomplete visible run')
    by_task: dict[str,dict] = {}
    wanted = [(TASKS[i],k,i) for i in task_order() for k in sequence(i)]
    for (task,key,idx),row in zip(wanted, log[1:-1], strict=True):
        history = by_task.setdefault(task.key,{})
        turn = int(key[1:])
        c = row['call']
        msgs = revision_context(task,history,turn) if key.startswith('R') else prompt(task)
        if ((row['kind'],row['task'],row['key']) != ('attempt',task.key,key) or c['messages'] != msgs
                or c['seed'] != 51701+100*idx+turn or c['model'] != (None if c['stop_type']=='input_limit' else MODEL)
                or not 0<=c['input_tokens']<=3712 or not 0<=c['output_tokens']<=384):
            raise ValueError('wrong call, public context, or budget')
        sql, _ = decode(c)
        cs = [unpack(r) for r in row['checks']]
        if [r.fixture for r in cs] != ([] if sql is None else [d.name for d in fixtures(False)]):
            raise ValueError('incomplete public evaluation')
        if public_score(cs) != row['visible_score']:
            raise ValueError('incorrect public score')
        history[key] = row
    picks = {t:{arm:pick((k,rows[k]['visible_score']) for k in keys) for arm,keys in ARMS.items()} for t,rows in by_task.items()}
    if picks != lock['picks']:
        raise ValueError('locked choice differs from frozen public selector')
    return lock, by_task, log[0]


def score_order(rows: dict, picks: dict) -> Iterator[str]:
    yield from dict.fromkeys(k for k in [*picks.values(),*rows] if k is not None)


def run(folder: Path) -> None:
    lock, by_task, start = locked(folder)
    if sorted(os.sched_getaffinity(0)) != start['affinity']:
        raise RuntimeError('hidden processor affinity differs from visible run')
    sets = fixtures(True)
    with (folder/'hidden.jsonl').open('x', encoding='utf-8') as f:
        def save(kind: str, **fields: object) -> None:
            f.write(json.dumps({'kind':kind,**fields}, separators=(',',':'),allow_nan=False)+'\n')
            f.flush()
        save('start',utc=utc(),lock_sha256=checksum(folder/'lock.json'))
        for task, rows in by_task.items():
            seen: dict[str,str] = {}
            for key in score_order(rows,lock['picks'][task]):
                tick = time.perf_counter_ns()
                sql, error = decode(rows[key]['call'])
                alias = seen.get(sql) if sql is not None else None
                checks = []
                if sql is not None and alias is None:
                    checks = [check(BY_KEY[task],d,sql,int(key[1:])).record() for d in sets]
                    seen[sql] = key
                save('score',task=task,key=key,sql_sha256=digest(sql),duplicate_of=alias,decode_error=error,checks=checks,eval_ns=time.perf_counter_ns()-tick)
        save('end',utc=utc())
    print('Scored all hidden fixtures after the selection lock.')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    run(cli.parse_args().output)

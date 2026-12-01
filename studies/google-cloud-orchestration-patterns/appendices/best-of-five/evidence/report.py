"""Replay every decision from archived observations; optionally rerun row checks, not clocks."""

import argparse
import json
from pathlib import Path

from fixtures import BY_KEY, fixtures
from holdout import locked, records, score_order, unpack
from measure import TARGET, check, digest
from trial import ARMS, checksum, decode, dump_new


def semantic(task: str, sql: str, rows: list[dict], hidden: bool) -> None:
    for data, original in zip(fixtures(hidden),rows,strict=True):
        new = check(BY_KEY[task],data,sql,0,timing=False)
        if (new.rows,new.expected_sha256,new.error) != (original['rows'],original['expected_sha256'],original['error']):
            raise ValueError(f'correctness replay differs on {task}/{data.name}: {new.error}')


def summarize(folder: Path, recheck: bool) -> dict:
    lock, public, header = locked(folder)
    raw = records(folder/'hidden.jsonl')
    if (raw[0]['kind'] != 'start' or raw[-1]['kind'] != 'end' or raw[0]['lock_sha256'] != checksum(folder/'lock.json')
            or raw[0]['utc'] < lock['utc']):
        raise ValueError('holdout did not follow this lock')
    expected = [(t,k) for t,rows in public.items() for k in score_order(rows,lock['picks'][t])]
    tasks: dict[str,dict] = {t:{'picks':lock['picks'][t],'proposals':{},'arms':{}} for t in public}
    seen: dict[tuple[str,str],str] = {}
    for (t,k),row in zip(expected,raw[1:-1],strict=True):
        if (row['kind'],row['task'],row['key']) != ('score',t,k):
            raise ValueError('unexpected holdout order or count')
        item = public[t][k]
        sql, error = decode(item['call'])
        alias = seen.get((t,sql)) if sql is not None else None
        if digest(sql)!=row['sql_sha256'] or row['decode_error']!=error or alias!=row['duplicate_of']:
            raise ValueError('wrong candidate or duplicate reference')
        if recheck and sql is not None:
            semantic(t,sql,item['checks'],False)
        if sql is not None and alias is None:
            seen[t,sql] = k
            checks = [unpack(c) for c in row['checks']]
            if [c.fixture for c in checks]!=[d.name for d in fixtures(True)]:
                raise ValueError('incomplete hidden checks')
            if recheck:
                semantic(t,sql,row['checks'],True)
            failed = [c.fixture for c in checks if c.error]
            speeds = {c.fixture:c.ratio() for c in checks if c.fixture in ('burst','sparse')}
        elif alias is not None:
            source = tasks[t]['proposals'][alias]
            failed, speeds = source['failed_hidden'],source['hidden_speedups']
        else:
            failed, speeds = ['not executable'],{}
        visible = item['visible_score'] is not None
        good = visible and not failed and len(speeds)==2 and all(s is not None and s>=TARGET for s in speeds.values())
        tasks[t]['proposals'][k] = {'visible_score':item['visible_score'],'failed_hidden':failed,'hidden_speedups':speeds,'qualified':good}
    for t, result in tasks.items():
        for arm, keys in ARMS.items():
            rows = [public[t][k] for k in keys]
            win = result['picks'][arm]
            good_keys = [k for k in keys if result['proposals'][k]['qualified']]
            choose_ns = sum(r['eval_ns'] for r in rows)+lock['decision_ns'][t][arm]
            generate_ns = sum(r['gen_ns'] for r in rows)
            result['arms'][arm] = {'good_keys':good_keys,'available':bool(good_keys),'selected':win in good_keys,
                'input_tokens':sum(r['call']['input_tokens'] for r in rows),'output_tokens':sum(r['call']['output_tokens'] for r in rows),
                'generation_ns':generate_ns,'selection_ns':choose_ns,'total_ns':generate_ns+choose_ns}
    totals = {a:{k:sum(t['arms'][a][k] for t in tasks.values()) for k in ('available','selected','input_tokens','output_tokens','generation_ns','selection_ns','total_ns')} for a in ARMS}
    sensitivity: dict[str,dict] = {}
    for cut in (1.40,TARGET,1.60):
        counts = {a:{'available':0,'selected':0} for a in ARMS}
        for t in tasks.values():
            passed = {k for k,p in t['proposals'].items() if p['visible_score'] is not None and not p['failed_hidden'] and len(p['hidden_speedups'])==2 and all(s is not None and s>=cut for s in p['hidden_speedups'].values())}
            for a,keys in ARMS.items():
                counts[a]['available'] += bool(passed.intersection(keys))
                counts[a]['selected'] += t['picks'][a] in passed
        sensitivity[f'{cut:.2f}'] = counts
    flat = [r for rows in public.values() for r in rows.values()]
    return {'frozen':header['frozen'],'visible_sha256':lock['visible_sha256'],'lock_sha256':raw[0]['lock_sha256'],'hidden_sha256':checksum(folder/'hidden.jsonl'),
            'visible_started_utc':header['utc'],'locked_utc':lock['utc'],'hidden_started_utc':raw[0]['utc'],'ended_utc':raw[-1]['utc'],
            'physical_slots':len(flat),'physical_calls':sum(r['call']['model'] is not None for r in flat),'physical_input':sum(r['call']['input_tokens'] for r in flat),
            'physical_output':sum(r['call']['output_tokens'] for r in flat),'hidden_eval_ns':sum(r['eval_ns'] for r in raw[1:-1]),
            'tasks':tasks,'totals':totals,'sensitivity':sensitivity}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--recheck',action='store_true',help='execute every saved query against the Python oracle again')
    cli.add_argument('--write',action='store_true',help='create a new results.json; default is compare with the existing one')
    args = cli.parse_args()
    result = summarize(args.output,args.recheck)
    path = args.output/'results.json'
    if args.write:
        dump_new(path,result)
    elif result != json.loads(path.read_text()):
        raise SystemExit('archived results differ')
    print(json.dumps({'physical_calls':result['physical_calls'],'totals':result['totals'],'sensitivity':result['sensitivity']},indent=2))

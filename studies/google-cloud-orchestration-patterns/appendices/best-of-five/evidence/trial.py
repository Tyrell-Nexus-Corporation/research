"""Generate and judge public answers, then seal selections without calling the holdout scorer."""

import argparse
import hashlib
import json
import os
import platform
import random
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from fixtures import PUBLIC, TASKS, VISIBLE_DESCRIPTION, Task, fixtures, oracle, schema
from measure import FUNCS, check, digest, pick, public_score

HERE = Path(__file__).resolve().parent
MODEL = 'gemma-4-E4B-it-Q4_K_M'
WEIGHTS = '0ffb122c8b6921f13cbc34186e052524d0b5803b17f4867b7197a561400b3770'
SETTINGS = {'temperature':0.7, 'top_p':0.95, 'top_k':40, 'repeat_penalty':1.0, 'n_predict':384, 'cache_prompt':False, 'stream':False}
FORMAT = {'type': 'object', 'properties': {'sql': {'type': 'string'}}, 'required': ['sql'], 'additionalProperties': False}
SYSTEM = 'You optimize SQLite queries. Return one JSON object with a sql string containing the complete replacement query. No markdown, commentary, or tools.'
ARMS = {'one': ('I1',), 'five': ('I1','I2','I3','I4','I5'), 'revision': ('I1','R2','R3','R4','R5')}
FROZEN = ('protocol.md','fixtures.py','measure.py','trial.py','holdout.py','report.py')
Message = dict[str, str]


def utc() -> str:
    return datetime.now(UTC).isoformat(timespec='milliseconds')


def checksum(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def frozen() -> dict[str, str]:
    return {name: checksum(HERE/name) for name in FROZEN}


def dump_new(path: Path, value: object) -> None:
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=True, indent=2, allow_nan=False)
        f.write('\n')


def prompt(task: Task) -> list[Message]:
    brief = (f'Replace the starting SQL with a faster query. Keep exactly the required rows, including multiplicity, on all legal inputs. '
             f'Result order and column names do not matter. Aim for at least 1.50x speed on unseen inputs.\nRequirement: {task.requirement}\n'
             f'Schema and existing index: {schema(task)}\nAll non-NULL entry.a values refer to accounts. All fields are integers or NULL as declared; flag is 0 or 1.\n'
             f'Starting query: {task.baseline}\nPublic example: account.a={list(PUBLIC.accounts)}; entry(e,a,tick,val,flag)={json.dumps(PUBLIC.entries)}; '
             f'expected rows={json.dumps(oracle(task,PUBLIC))}.\n{VISIBLE_DESCRIPTION} Public checks compare the exact output rows on both databases. '
             'Use one read-only SELECT or WITH statement; no data, schema or index changes, other tables, recursive CTEs, or nondeterministic functions. '
             f'Allowed functions: {", ".join(sorted(FUNCS))}. Use SQLite operators and joins as needed. Output only the JSON object.')
    return [{'role':'system','content':SYSTEM}, {'role':'user','content':brief}]


def decode(raw: dict) -> tuple[str | None, str | None]:
    if raw['stop_type'] != 'eos' or raw['truncated']:
        return None, 'incomplete generation'
    try:
        obj = json.loads(raw['response'])
    except (ValueError, TypeError):
        return None, 'invalid JSON'
    if type(obj) is not dict or set(obj) != {'sql'} or type(obj['sql']) is not str or not obj['sql'].strip():
        return None, 'invalid SQL response field'
    return obj['sql'].strip(), None


class Server:
    def __init__(self, port: int) -> None:
        self.root = f'http://127.0.0.1:{port}'
        self.opener = build_opener(ProxyHandler({}))

    def request(self, path: str, body: dict | None = None) -> dict:
        req = Request(self.root+path, data=None if body is None else json.dumps(body).encode(), headers={'Content-Type':'application/json'})
        with self.opener.open(req, timeout=120) as r:
            return json.load(r)

    def generate(self, msgs: list[Message], seed: int) -> dict:
        rendered = self.request('/apply-template', {'messages':msgs})['prompt']
        n = len(self.request('/tokenize', {'content':rendered, 'add_special':True, 'parse_special':True})['tokens'])
        payload = {**SETTINGS, 'prompt':rendered, 'json_schema':FORMAT, 'seed':seed}
        meta = {'messages':msgs, 'render_sha256':hashlib.sha256(rendered.encode()).hexdigest(), 'payload_sha256':digest(payload), 'seed':seed, 'input_length':n}
        if n > 3712:
            return {**meta,'model':None,'response':'','stop_type':'input_limit','truncated':False,'input_tokens':0,'output_tokens':0,'cached_tokens':0}
        raw = self.request('/completion', payload)
        if raw['model'] != MODEL or raw['tokens_evaluated'] > 3712 or raw['tokens_predicted'] > 384:
            raise RuntimeError('unexpected serving identity or token budget')
        return {**meta,'model':raw['model'],'response':raw['content'],'stop_type':raw['stop_type'],'truncated':raw['truncated'],
                'input_tokens':raw['tokens_evaluated'],'output_tokens':raw['tokens_predicted'],'cached_tokens':raw['timings']['cache_n'],
                'engine_prompt_ms':raw['timings']['prompt_ms'],'engine_decode_ms':raw['timings']['predicted_ms']}


def sequence(task_index: int) -> list[str]:
    order = ['I1']
    for turn in range(2,6):
        arms = 'IR' if (task_index+turn)%2 == 0 else 'RI'
        order.extend(f'{a}{turn}' for a in arms)
    return order


def revision_context(task: Task, history: dict[str,dict], turn: int) -> list[Message]:
    msgs = prompt(task)
    prior: list[tuple[str,float | None]] = []
    for key in ARMS['revision'][:turn-1]:
        row = history[key]
        prior.append((key,row['visible_score']))
        msgs.append({'role':'assistant','content':row['call']['response']})
        best = pick(prior)
        msgs.append({'role':'user','content':f"Public result for turn {key[1:]}: {row['feedback']}. Best public turn so far: {best[1:] if best else 'none'}. Improve your query for the same contract. You may retain an earlier version. Return the complete replacement as JSON."})
    return msgs


def task_order() -> list[int]:
    ids = list(range(len(TASKS)))
    random.Random(27119).shuffle(ids)
    return ids


def run(folder: Path, port: int) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    files = [folder/n for n in ('visible.jsonl','lock.json','hidden.jsonl','results.json')]
    if any(p.exists() for p in files):
        raise FileExistsError('use a new output directory; never overwrite evidence')
    server = Server(port)
    props = server.request('/props')
    model = server.request('/v1/models')['data'][0]
    if (model['id'] != MODEL or props['model_alias'] != MODEL or model['meta']['n_ctx'] != 4096 or props['total_slots'] != 1
            or checksum(Path(props['model_path'])) != WEIGHTS):
        raise RuntimeError('wrong weights, context, slot count, or alias')
    visible = fixtures(False)
    selections: dict[str,dict] = {}
    lock_cost: dict[str,dict] = {}
    with files[0].open('x', encoding='utf-8') as f:
        def save(kind: str, **fields: object) -> None:
            f.write(json.dumps({'kind':kind,**fields}, separators=(',',':'), allow_nan=False)+'\n')
            f.flush()
        save('start', utc=utc(), frozen=frozen(), model=MODEL, weights_sha256=WEIGHTS, fingerprint=props['build_info'],
             model_meta=model['meta'], template_sha256=hashlib.sha256(props['chat_template'].encode()).hexdigest(), settings=SETTINGS,
             python=platform.python_version(), sqlite=sqlite3.sqlite_version, os=platform.platform(), affinity=sorted(os.sched_getaffinity(0)),
             cpu=next((line.split(':',1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name')), None))
        for idx in task_order():
            t = TASKS[idx]
            history: dict[str,dict] = {}
            for key in sequence(idx):
                turn = int(key[1:])
                now, start = utc(), time.perf_counter_ns()
                msgs = revision_context(t, history, turn) if key.startswith('R') else prompt(t)
                call = server.generate(msgs, 51701 + 100*idx + turn)
                gen_ns = time.perf_counter_ns()-start
                tick = time.perf_counter_ns()
                sql, error = decode(call)
                checks = [] if sql is None else [check(t, d, sql, turn) for d in visible]
                score = public_score(checks)
                feedback = error or '; '.join(f'{c.fixture}: {c.error or "rows correct"}' for c in checks)
                if score is not None:
                    feedback += f'; visible speedup {score:.3f}x'
                row = {'task':t.key, 'key':key, 'started_utc':now, 'call':call, 'gen_ns':gen_ns, 'checks':[c.record() for c in checks],
                       'visible_score':score, 'feedback':feedback, 'eval_ns':time.perf_counter_ns()-tick}
                history[key] = row
                save('attempt', **row)
            selections[t.key], lock_cost[t.key] = {}, {}
            for arm, keys in ARMS.items():
                tick = time.perf_counter_ns()
                selections[t.key][arm] = pick((k,history[k]['visible_score']) for k in keys)
                lock_cost[t.key][arm] = time.perf_counter_ns()-tick
            print(f'{t.key}: all public evaluations complete', flush=True)
        end = server.request('/props')
        if (end['model_alias'],end['build_info']) != (MODEL,props['build_info']):
            raise RuntimeError('serving identity changed')
        save('end', utc=utc(), model=end['model_alias'], fingerprint=end['build_info'])
    dump_new(files[1], {'utc':utc(),'visible_sha256':checksum(files[0]),'picks':selections,'decision_ns':lock_cost})
    print('Visible choices sealed. No generated query has been tested on a hidden fixture.', flush=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output', type=Path)
    cli.add_argument('--port', type=int, default=49628)
    args = cli.parse_args()
    run(args.output,args.port)

"""Run the fixed pilot on one already-started loopback llama-server. Python stdlib only."""

import argparse
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import random
import subprocess
import time
from urllib.request import Request, urlopen

from oracle import audit, digest, table
from tasks import BY_NAME, TASKS

HERE = Path(__file__).resolve().parent
MODEL = 'gemma-4-E4B-it-Q4_K_M'
WEIGHTS = '0ffb122c8b6921f13cbc34186e052524d0b5803b17f4867b7197a561400b3770'
SYSTEM = 'You are a Python developer. Complete the current user request and return the requested JSON object. Do not use tools.'
DOMAIN_TEXT = 'xs is a Python list of length 0 through 4 inclusive. Each element is an integer from 0 through 3 inclusive. No other inputs or side effects are in scope. evaluate(xs) must return an integer, not a bool.'
SETTINGS = {'temperature': 0.35, 'top_p': 0.95, 'top_k': 40, 'repeat_penalty': 1.0,
            'n_predict': 256, 'cache_prompt': False, 'stream': False}
BUILD_SEED = 43100
REVIEW_SEEDS = (74011, 91009)
ORDER_SEED = 22307


def schema(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


TEXT = {'type': 'string'}
BUILD_FORMAT = schema({'expression': TEXT, 'handoff': TEXT})
REVIEW_FORMAT = schema({'verdict': {'type': 'string', 'enum': ['accept', 'reject']},
                         'xs': {'type': 'array', 'items': {'type': 'integer'}},
                         'expected': {'type': 'integer'}, 'reason': TEXT})


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def source_hashes():
    return {name: checksum(HERE / name) for name in ('protocol.md', 'tasks.py', 'oracle.py', 'trial.py')}


def cases():
    return [(t.name, v) for t in TASKS for v in range(2)]


def builder_prompt(task, version):
    tests = '\n'.join(f'assert evaluate({list(xs)}) == {y}' for xs, y in task.examples)
    return (f'Implement the new function evaluate(xs).\nContract: {DOMAIN_TEXT}\nRequirement: {task.requirement}'
            f'\nCurrent module:\n{task.helper(version)}\nPublic tests:\n{tests}\n'
            'Add evaluate as a single Python return expression. The existing helper must be used and cannot be edited; '
            'you may handle edge cases in the new function. Use a simple expression with ordinary Python built-ins; '
            'no imports, lambdas, statements, or tool calls. In JSON put just the expression (no return or backticks) '
            'in expression and a short implementation note in handoff.')


def review_packet(task, version, expr, examples):
    base = task.helper(version)
    patched = base + '\n\ndef evaluate(xs):\n    return ' + expr + '\n'
    diff = ''.join(difflib.unified_diff(base.splitlines(True), patched.splitlines(True),
                                       fromfile='a/readings.py', tofile='b/readings.py'))
    public = '\n'.join(f'evaluate({list(e["xs"])}) should equal {e["expected"]}; observed {e["actual"]}.' for e in examples)
    return (f'Review whether the proposed evaluate(xs) satisfies this contract.\nContract: {DOMAIN_TEXT}\nRequirement: {task.requirement}'
            f'\nFull original module:\n{base}\nProposed patch:\n{diff}\nExecuted public tests:\n{public}\n'
            'Judge the behavior of the resulting function, including any helper it uses, not style or behavior outside the domain. '
            'Accept if correct. If incorrect, reject and give ONE concrete failing input in xs and its correct integer result in expected. '
            'For accept, use xs=[] and expected=0 as placeholders. Give one short sentence in reason. Reply in JSON.')


def messages(build_request=None, build_response=None, packet=None):
    result = [{'role': 'system', 'content': SYSTEM}]
    if build_request is not None:
        result.append({'role': 'user', 'content': build_request})
    if build_response is not None:
        result.append({'role': 'assistant', 'content': build_response})
    if packet is not None:
        result.append({'role': 'user', 'content': packet})
    return result


def order(runnable):
    rng = random.Random(ORDER_SEED)
    result = []
    ids = list(runnable)
    rng.shuffle(ids)
    first_fresh = {i: k % 2 == 0 for k, i in enumerate(ids)}
    for repeat in range(2):
        ids = list(runnable)
        rng.shuffle(ids)
        for i in ids:
            arms = ('fresh', 'self') if first_fresh[i] != bool(repeat) else ('self', 'fresh')
            result.extend((i, repeat, arm) for arm in arms)
    return result


class Server:
    def __init__(self, port):
        self.root = f'http://127.0.0.1:{port}'

    def request(self, route, data=None):
        req = Request(self.root + route, data=None if data is None else json.dumps(data).encode(),
                      headers={'Content-Type': 'application/json'})
        with urlopen(req, timeout=120) as response:
            return json.load(response)

    def generate(self, msgs, fmt, seed):
        prompt = self.request('/apply-template', {'messages': msgs})['prompt']
        payload = SETTINGS | {'prompt': prompt, 'json_schema': fmt, 'seed': seed}
        start, tic = utc(), time.monotonic()
        raw = self.request('/completion', payload)
        if raw['model'] != MODEL:
            raise RuntimeError('unexpected model')
        text = raw['content']
        try:
            parsed = json.loads(text) if raw['stop_type'] == 'eos' and not raw['truncated'] else None
        except json.JSONDecodeError:
            parsed = None
        record = {'started_utc': start, 'ended_utc': utc(), 'wall_ms': round(1000 * (time.monotonic() - tic)),
                  'model': raw['model'], 'seed': seed, 'role_list': [m['role'] for m in msgs],
                  'message_hash': digest(msgs), 'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
                  'payload_hash': digest(payload), 'prompt_tokens': raw['tokens_evaluated'],
                  'generated_tokens': raw['tokens_predicted'], 'cached_prompt_tokens': raw['timings']['cache_n'],
                  'stop_type': raw['stop_type'], 'truncated': raw['truncated'], 'response': text}
        return record, parsed


def run(out, port):
    server = Server(port)
    props = server.request('/props')
    model = server.request('/v1/models')['data'][0]
    if (props['model_alias'] != MODEL or checksum(Path(props['model_path'])) != WEIGHTS
            or model['id'] != MODEL or model['meta']['n_ctx'] != 4096):
        raise RuntimeError('wrong weights, alias or context size')
    ids = cases()
    with out.open('x', encoding='utf-8') as f:
        def save(kind, **fields):
            f.write(json.dumps({'kind': kind, **fields}, ensure_ascii=True, separators=(',', ':')) + '\n')
            f.flush()

        save('start', utc=utc(), fingerprint=props['build_info'], model=MODEL, weights_sha256=WEIGHTS,
             model_meta=model['meta'], template_sha256=hashlib.sha256(props['chat_template'].encode()).hexdigest(),
             settings=SETTINGS, frozen_files=source_hashes(), order_seed=ORDER_SEED, review_seed_bases=REVIEW_SEEDS)
        patches = {}
        sequence = list(range(len(ids)))
        random.Random(ORDER_SEED + 1).shuffle(sequence)
        for i in sequence:
            name, v = ids[i]
            t = BY_NAME[name]
            brief = builder_prompt(t, v)
            call, build = server.generate(messages(brief), BUILD_FORMAT, BUILD_SEED + i)
            try:
                if not isinstance(build, dict) or not isinstance(build.get('handoff'), str):
                    raise ValueError('invalid build response')
                expr = build['expression']
                check = audit(t, table(name, v, expr))
            except (ValueError, KeyError, subprocess.TimeoutExpired) as e:
                save('build', item=i, family=name, version=v, call=call, failure=str(e))
                continue
            packet = review_packet(t, v, expr, check['examples'])
            patches[i] = (brief, call['response'], packet)
            save('build', item=i, family=name, version=v, call=call, audit=check, packet_hash=digest(packet))
        print(f'Builders finished: {len(patches)} of {len(ids)} executable. Starting paired reviews.', flush=True)
        for i, repeat, arm in order(sorted(patches)):
            brief, answer, packet = patches[i]
            msgs = messages(brief, answer, packet) if arm == 'self' else messages(packet=packet)
            call, _ = server.generate(msgs, REVIEW_FORMAT, REVIEW_SEEDS[repeat] + i)
            save('review', item=i, repeat=repeat, arm=arm, packet_hash=digest(packet), call=call)
        end = server.request('/props')
        if (end['model_alias'], end['build_info']) != (MODEL, props['build_info']):
            raise RuntimeError('serving identity changed')
        save('end', utc=utc(), model=MODEL, fingerprint=end['build_info'], executable=len(patches))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output', type=Path, help='new JSONL file; never overwrite an existing run')
    cli.add_argument('--port', type=int, default=49617)
    args = cli.parse_args()
    run(args.output, args.port)

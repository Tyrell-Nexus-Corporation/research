"""Give each unproved pilot objection exactly one retry in each feedback condition."""

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Literal

from analyze import require
from trial import HERE, MODEL, SETTINGS, WEIGHTS, Server, checksum, schema, utc
from witnesses import PARENT, PARENT_SHA, Check, Message, Review, Status, load_pilot

STUDY = HERE.parent / 'witness-followup'
Condition = Literal['status_only', 'execution_detail']
CONDITIONS: tuple[Condition, Condition] = ('status_only', 'execution_detail')
ORDER_SEED = 20261122
SHAPE = schema({'action': {'type': 'string', 'enum': ['example', 'withdraw']},
                'xs': {'type': 'array', 'items': {'type': 'integer'}}, 'expected': {'type': 'integer'},
                'reason': {'type': 'string'}})


def prompt(review: Review, condition: Condition) -> list[Message]:
    text = 'We checked your example. It did not demonstrate the objection as stated.\n'
    if condition == 'execution_detail':
        if review.first.status == Status.OUTSIDE:
            text += 'Execution report: the input was outside the stated domain, so it was not run.\n'
        else:
            xs = json.dumps(review.first.xs)
            text += f'Execution report: evaluate({xs}) returned {json.dumps(review.first.observed)}.\n'
    text += ('You have one more opportunity. If you can demonstrate a behavioral defect in the resulting function, '
             'submit one in-domain input and the correct expected integer under the written requirement. '
             'You may correct your previous expected value or choose another input. If you cannot support the objection, '
             'withdraw it; this is not a request to approve the patch. Respond with action="example" or "withdraw", '
             'xs, expected, and a one-sentence reason. For withdrawal use xs=[] and expected=0 as placeholders.')
    return [*review.original_history, {'role': 'assistant', 'content': review.original_reply},
            {'role': 'user', 'content': text}]


def schedule(reviews: list[Review]) -> list[tuple[Review, Condition]]:
    eligible = sorted((r for r in reviews if r.selected), key=lambda r: r.id)
    require(len(eligible) == 19, 'unexpected original selection')
    random.Random(ORDER_SEED).shuffle(eligible)
    return [(r, c) for i, r in enumerate(eligible) for c in (CONDITIONS if i % 2 else CONDITIONS[::-1])]


def evaluate_reply(review: Review, response: object) -> Check:
    if not isinstance(response, dict):
        return Check(Status.INVALID)
    if response.get('action') == 'withdraw':
        return Check(Status.WITHDRAWN)  # A placeholder [] is not a submitted test case.
    if response.get('action') != 'example':
        return Check(Status.INVALID)
    return review.patch.check(response.get('xs'), response.get('expected'))


def frozen() -> dict[str, str]:
    files = (STUDY / 'protocol.md', HERE / 'witnesses.py', HERE / 'retry_witness.py', HERE / 'crosscheck.py')
    return {f.name: checksum(f) for f in files}


def model_identity(server: Server) -> tuple[str, str]:
    props = server.request('/props')
    with PARENT.open() as f:
        old = json.loads(next(f))
    template = hashlib.sha256(props['chat_template'].encode()).hexdigest()
    require((props['build_info'], template) == (old['fingerprint'], old['template_sha256']), 'engine/template mismatch')
    require(props['model_alias'] == MODEL and props['total_slots'] == 1
            and props['default_generation_settings']['n_ctx'] == 4096, 'model or load settings mismatch')
    require(checksum(Path(props['model_path'])) == WEIGHTS, 'loaded weights mismatch')
    return props['build_info'], template


def run(dest: Path, port: int) -> None:
    _, reviews = load_pilot()
    jobs = schedule(reviews)
    server = Server(port)
    fingerprint, template = model_identity(server)
    with dest.open('x', encoding='utf-8') as out:
        def save(record: dict) -> None:
            out.write(json.dumps(record, separators=(',', ':'), ensure_ascii=True) + '\n')
            out.flush()

        save({'kind': 'start', 'utc': utc(), 'parent_sha256': PARENT_SHA, 'frozen': frozen(), 'model': MODEL,
              'weights_sha256': WEIGHTS, 'fingerprint': fingerprint, 'template_sha256': template,
              'settings': SETTINGS, 'order_seed': ORDER_SEED, 'scheduled': len(jobs)})
        for r, condition in jobs:
            msgs = prompt(r, condition)
            call, _ = server.generate(msgs, SHAPE, r.seed)
            # Only raw visible replies and request identifiers are saved; no results fed into the sibling fork.
            save({'kind': 'retry', 'parent_review': r.id, 'condition': condition, 'call': call})
        require(model_identity(server) == (fingerprint, template), 'server changed during the experiment')
        save({'kind': 'end', 'utc': utc(), 'completed': len(jobs), 'fingerprint': fingerprint})
    print(f'Stored {len(jobs)} new model calls in {dest}.')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('new_log', type=Path)
    cli.add_argument('--port', type=int, default=35403)
    args = cli.parse_args()
    run(args.new_log, args.port)

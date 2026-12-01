"""Replay both follow-up policies. The original patch is executed; no model is called."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from analyze import check_call, parsed, require
from retry_witness import CONDITIONS, ORDER_SEED, SHAPE, Condition, evaluate_reply, frozen, model_identity, prompt, schedule
from trial import MODEL, SETTINGS, WEIGHTS, Server, checksum
from witnesses import PARENT, PARENT_SHA, Check, Review, Status, load_pilot


def summarize_blocks(reviews: list[Review], blocked: set[str]) -> dict:
    result = {}
    for is_bad, label in ((True, 'defective'), (False, 'clean')):
        group = [r for r in reviews if r.patch.defective == is_bad]
        stops = [r for r in group if r.id in blocked]
        result[label] = {'decisions': len(group), 'blocked_decisions': len(stops),
                         'unique_patches': len({r.patch.item for r in group}),
                         'blocked_patch_ids': sorted({r.patch.item for r in stops})}
    return result


def replay(path: Path, server: Server | None = None) -> dict:
    _, reviews = load_pilot()
    jobs = schedule(reviews)
    records = [json.loads(line) for line in path.read_text().splitlines()]
    start, end = records[0], records[-1]
    with PARENT.open() as f:
        parent = json.loads(next(f))
    require(start['kind'] == 'start' and end['kind'] == 'end', 'incomplete follow-up')
    require(start['parent_sha256'] == PARENT_SHA and start['frozen'] == frozen(), 'frozen files changed')
    require(start['model'] == MODEL and start['settings'] == SETTINGS and start['weights_sha256'] == WEIGHTS
            and start['order_seed'] == ORDER_SEED and start['template_sha256'] == parent['template_sha256']
            and start['fingerprint'] == end['fingerprint'] == parent['fingerprint'], 'engine or sampler changed')
    require(len(records)-2 == len(jobs) == start['scheduled'] == end['completed'], 'missing or extra calls')
    if server:
        require(model_identity(server) == (start['fingerprint'], start['template_sha256']), 'wrong render server')

    outcomes: dict[tuple[str, Condition], Check] = {}
    usage: dict[Condition, Counter] = {c: Counter() for c in CONDITIONS}
    for raw, (r, c) in zip(records[1:-1], jobs, strict=True):
        require((raw['kind'], raw['parent_review'], raw['condition']) == ('retry', r.id, c), 'schedule mismatch')
        call = raw['call']
        check_call(call, prompt(r, c), SHAPE, r.seed, server)
        outcomes[r.id, c] = evaluate_reply(r, parsed(call))
        require(r.patch.defective or not outcomes[r.id, c].blocks, 'clean patch verified as defective')
        usage[c]['calls'] += 1
        for key in ('prompt_tokens', 'generated_tokens', 'wall_ms', 'cached_prompt_tokens'):
            usage[c][key] += call[key]

    eligible = [r for r in reviews if r.selected]
    rejected = {r.id for r in reviews if r.first.status != Status.NONE}
    proved = {r.id for r in reviews if r.first.status == Status.PROVED}
    verified = {r.id for r in reviews if r.first.blocks}
    policies = {'verdict_only': summarize_blocks(reviews, rejected),
                'verify_first_as_submitted': summarize_blocks(reviews, proved),
                'verify_first_including_independent_corrections': summarize_blocks(reviews, verified)}
    by_condition = {}
    for c in CONDITIONS:
        by_condition[c] = {}
        for bad, label in ((True, 'defective'), (False, 'clean')):
            group = [r for r in eligible if r.patch.defective == bad]
            counter = Counter(outcomes[r.id, c].status for r in group)
            by_condition[c][label] = {'retry_decisions': len(group), 'unique_patches': len({r.patch.item for r in group}),
                                      'outcomes': {s.value: counter[s] for s in Status if s != Status.NONE}}
        strict = proved | {r.id for r in eligible if outcomes[r.id, c].status == Status.PROVED}
        cumulative = verified | {r.id for r in eligible if outcomes[r.id, c].blocks}
        policies[f'{c}_as_submitted'] = summarize_blocks(reviews, strict)
        policies[f'{c}_including_independent_corrections'] = summarize_blocks(reviews, cumulative)

    pairs = Counter()
    for r in eligible:
        if not r.patch.defective:
            continue
        a, b = [outcomes[r.id, c].status for c in CONDITIONS]
        if Status.INVALID in (a, b):
            pairs['invalid_pair'] += 1
        else:
            pairs[(('both' if b == Status.PROVED else 'status_only') if a == Status.PROVED
                   else ('execution_detail_only' if b == Status.PROVED else 'neither'))] += 1
    episodes = [{'id': r.id, 'item': r.patch.item, 'family': r.patch.family, 'defective': r.patch.defective,
                 'first': asdict(r.first), 'followups': {c: asdict(outcomes[r.id, c]) for c in CONDITIONS} if r.selected else {}}
                for r in reviews]
    return {'followup_sha256': checksum(path), 'parent_sha256': PARENT_SHA,
            'started_utc': start['utc'], 'ended_utc': end['utc'], 'model': MODEL, 'fingerprint': start['fingerprint'],
            'original_decisions': len(reviews), 'original_rejections': len(rejected), 'eligible_retries': len(eligible),
            'selected_unique_patches': len({r.patch.item for r in eligible}), 'new_calls': len(jobs),
            'retry_outcomes': by_condition,
            'paired_proofs_on_originally_unproved_defective_decisions': {k: pairs[k] for k in (
                'both', 'execution_detail_only', 'status_only', 'neither', 'invalid_pair')},
            'cumulative_block_decisions': policies, 'usage': usage, 'episodes': episodes}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run', type=Path)
    cli.add_argument('--verify-render-port', type=int, help='recompute rendered prompts and payload hashes without new inference')
    cli.add_argument('--check', type=Path, help='compare against a saved results file')
    args = cli.parse_args()
    result = replay(args.run, Server(args.verify_render_port) if args.verify_render_port else None)
    if args.check:
        require(json.loads(json.dumps(result)) == json.loads(args.check.read_text()), 'saved results differ from replay')
        print(f'Matched {result["original_decisions"]} original decisions and all {result["new_calls"]} follow-up calls.')
    else:
        print(json.dumps(result, indent=2))

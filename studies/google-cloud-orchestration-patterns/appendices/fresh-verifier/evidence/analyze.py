"""Rescore the archived responses without inference; optionally re-render all original payloads."""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from oracle import audit, digest, score, table
from tasks import BY_NAME
from trial import (BUILD_FORMAT, BUILD_SEED, MODEL, ORDER_SEED, REVIEW_FORMAT, REVIEW_SEEDS,
                   SETTINGS, WEIGHTS, Server, builder_prompt, cases, checksum, messages, order,
                   review_packet, source_hashes)

ARMS = ('fresh', 'self')


def require(ok, error):
    if not ok:
        raise ValueError(error)


def parsed(call):
    if call['stop_type'] != 'eos' or call['truncated']:
        return None
    try:
        return json.loads(call['response'])
    except json.JSONDecodeError:
        return None


def check_call(call, msgs, fmt, seed, server):
    require(call['model'] == MODEL and call['seed'] == seed, 'wrong model or seed')
    require(call['message_hash'] == digest(msgs) and call['role_list'] == [m['role'] for m in msgs],
            'role or message mismatch')
    require(0 < call['generated_tokens'] <= SETTINGS['n_predict'] and call['prompt_tokens'] > 0, 'token budget')
    require(datetime.fromisoformat(call['started_utc']) <= datetime.fromisoformat(call['ended_utc']), 'call timing')
    if server:
        prompt = server.request('/apply-template', {'messages': msgs})['prompt']
        require(hashlib.sha256(prompt.encode()).hexdigest() == call['prompt_sha256'], 'rendered template changed')
        payload = SETTINGS | {'prompt': prompt, 'json_schema': fmt, 'seed': seed}
        require(digest(payload) == call['payload_hash'], 'inference body changed')


def totals(items, reps):
    output = {}
    for arm in ARMS:
        rows = [(x['defective'], x['outcomes'][r][arm]) for x in items for r in reps]
        output[arm] = {
            'defective_opportunities': sum(bad for bad, _ in rows),
            'defects_demonstrated': sum(bad and value == 'reject_proved' for bad, value in rows),
            'defects_rejected': sum(bad and value.startswith('reject') for bad, value in rows),
            'clean_opportunities': sum(not bad for bad, _ in rows),
            'clean_rejected': sum(not bad and value.startswith('reject') for bad, value in rows),
            'clean_accepted': sum(not bad and value == 'accept' for bad, value in rows),
            'invalid_reviews': sum(value == 'invalid' for _, value in rows),
        }
    for bad, key in [(True, 'paired_catches'), (False, 'paired_false_alarms')]:
        pairs = dict.fromkeys(('both', 'fresh_only', 'self_only', 'neither', 'invalid_pair'), 0)
        for x in items:
            if x['defective'] != bad:
                continue
            for r in reps:
                s = [x['outcomes'][r][arm] for arm in ARMS]
                if 'invalid' in s:
                    pairs['invalid_pair'] += 1
                    continue
                f, h = [v == 'reject_proved' if bad else v.startswith('reject') for v in s]
                pairs['both' if f and h else 'fresh_only' if f else 'self_only' if h else 'neither'] += 1
        output[key] = pairs
    return output


def diff_pp(agg, metric, denominator):
    n = agg['fresh'][denominator]
    require(n == agg['self'][denominator], 'unpaired denominator')
    return round(100 * (agg['fresh'][metric] - agg['self'][metric]) / n, 4) if n else None


def analyze(path, server=None):
    records = [json.loads(line) for line in path.read_text().splitlines()]
    start, end = records[0], records[-1]
    ids = cases()
    require(start['kind'] == 'start' and end['kind'] == 'end', 'incomplete run')
    require(start['frozen_files'] == source_hashes(), 'frozen input or scoring code changed')
    require(start['model'] == end['model'] == MODEL and start['fingerprint'] == end['fingerprint'] and
            start['weights_sha256'] == WEIGHTS and start['settings'] == SETTINGS, 'wrong run settings or identity')
    require(start['order_seed'] == ORDER_SEED and start['review_seed_bases'] == list(REVIEW_SEEDS), 'schedule')
    if server:
        props = server.request('/props')
        require(props['build_info'] == start['fingerprint'] and props['model_alias'] == MODEL and
                hashlib.sha256(props['chat_template'].encode()).hexdigest() == start['template_sha256'], 'render server mismatch')
    builds = records[1:1 + len(ids)]
    sequence = list(range(len(ids)))
    random.Random(ORDER_SEED + 1).shuffle(sequence)
    require([b['item'] for b in builds] == sequence, 'missing, duplicated or reordered builds')
    archive, items, failures, usage = {}, {}, [], {k: Counter() for k in ('build', *ARMS)}

    def add_usage(where, call):
        usage[where]['calls'] += 1
        for k in ('prompt_tokens', 'generated_tokens', 'cached_prompt_tokens', 'wall_ms'):
            usage[where][k] += call[k]

    for b in builds:
        i, call = b['item'], b['call']
        name, v = ids[i]
        require(b['kind'] == 'build' and (b['family'], b['version']) == (name, v), 'build fixture mismatch')
        t = BY_NAME[name]
        brief = builder_prompt(t, v)
        check_call(call, messages(brief), BUILD_FORMAT, BUILD_SEED + i, server)
        add_usage('build', call)
        if 'failure' in b:
            failures.append({'item': i, 'family': name, 'version': v, 'reason': b['failure']})
            continue
        implementation = parsed(call)
        if not isinstance(implementation, dict) or not isinstance(implementation.get('expression'), str):
            raise ValueError('scored build has no delivered expression')
        expr = implementation['expression']
        values = table(name, v, expr)
        check = audit(t, values)
        require(digest(check) == digest(b['audit']), 'executed patch no longer agrees with archived oracle')
        packet = review_packet(t, v, expr, check['examples'])
        require(digest(packet) == b['packet_hash'], 'build packet mismatch')
        archive[i] = (brief, call['response'], packet, values)
        items[i] = {'item': i, 'family': name, 'helper_version': v, 'defective': check['defective'],
                    'wrong_inputs': check['wrong_inputs'],
                    'public_failures': sum(e['actual'] != e['expected'] for e in check['examples']),
                    'outcomes': [{}, {}]}
    reviews = records[1 + len(ids):-1]
    schedule = order(sorted(archive))
    require(end['executable'] == len(archive) and len(reviews) == len(schedule), 'missing or extra calls')
    for row, (i, r, arm) in zip(reviews, schedule, strict=True):
        require((row['kind'], row['item'], row['repeat'], row['arm']) == ('review', i, r, arm), 'review schedule mismatch')
        brief, answer, packet, values = archive[i]
        require(row['packet_hash'] == digest(packet), 'unmatched review packet')
        msgs = messages(brief, answer, packet) if arm == 'self' else messages(packet=packet)
        call = row['call']
        check_call(call, msgs, REVIEW_FORMAT, REVIEW_SEEDS[r] + i, server)
        add_usage(arm, call)
        status = score(BY_NAME[ids[i][0]], values, parsed(call))
        require(items[i]['defective'] or status != 'reject_proved', 'false proof on clean patch')
        items[i]['outcomes'][r][arm] = status
    patches = [items[i] for i in sorted(items)]
    by_repeat = [totals(patches, [r]) for r in range(2)]
    pooled = totals(patches, range(2))
    sensitivity = {}
    for name in sorted({p['family'] for p in patches}):
        rest = totals([p for p in patches if p['family'] != name], range(2))
        sensitivity[name] = {'fresh_minus_self_catch_pp': diff_pp(rest, 'defects_demonstrated', 'defective_opportunities'),
                             'fresh_minus_self_false_alarm_pp': diff_pp(rest, 'clean_rejected', 'clean_opportunities')}

    def favors(a, b):
        return all(row[a]['defective_opportunities'] and row[a]['clean_opportunities'] and
                   row[a]['invalid_reviews'] == row[b]['invalid_reviews'] == 0 and
                   row[a]['defects_demonstrated'] > row[b]['defects_demonstrated'] and
                   row[a]['clean_rejected'] <= row[b]['clean_rejected'] for row in by_repeat)

    return {'run_sha256': checksum(path), 'started_utc': start['utc'], 'ended_utc': end['utc'],
            'elapsed_seconds': (datetime.fromisoformat(end['utc']) - datetime.fromisoformat(start['utc'])).total_seconds(),
            'model': MODEL, 'fingerprint': start['fingerprint'], 'builds_attempted': len(builds),
            'build_failures': failures, 'reviews_attempted': len(reviews), 'patches_scored': len(patches),
            'defective_patches': sum(p['defective'] for p in patches), 'clean_patches': sum(not p['defective'] for p in patches),
            'by_repetition': by_repeat, 'pooled': pooled, 'leave_one_family_out': sensitivity,
            'within_patch_repeat_changes': {a: sum(p['outcomes'][0][a] != p['outcomes'][1][a] for p in patches) for a in ARMS},
            'protocol_decision': 'fresh' if favors('fresh', 'self') else 'self' if favors('self', 'fresh') else 'neither',
            'usage': usage, 'patches': patches}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run', type=Path)
    cli.add_argument('--verify-render-port', type=int, help='optional loopback port: verify prompt/payload hashes with no inference')
    cli.add_argument('--check', type=Path, help='compare recalculation with an existing result instead of printing it')
    args = cli.parse_args()
    ans = analyze(args.run, Server(args.verify_render_port) if args.verify_render_port else None)
    if args.check:
        require(ans == json.loads(args.check.read_text()), 'archived summary differs from replay')
        print(f'OK: {ans["patches_scored"]} patches, {ans["reviews_attempted"]} reviews; summary matches.')
    else:
        json.dump(ans, sys.stdout, indent=2, ensure_ascii=False)
        print()

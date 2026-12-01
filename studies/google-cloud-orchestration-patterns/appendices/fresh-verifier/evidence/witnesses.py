"""Check a reviewer's proposed input against the delivered patch and the written contract."""

import argparse
import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

from analyze import parsed, require
from crosscheck import reference
from oracle import INDEX, audit, digest, score, table
from tasks import BY_NAME, expected
from trial import HERE, builder_prompt, checksum, messages, review_packet, source_hashes

PARENT = HERE / 'run.jsonl'
PARENT_SHA = '7d83debcfe9ee8e25a14582d513e80a98c247a555e86435c760caa19d5cdc885'
Actual = int | dict[str, str]
Message = dict[str, str]


class Status(StrEnum):
    PROVED = 'proved_as_submitted'
    CORRECTED = 'proved_after_correcting_expected'
    PASS = 'example_passes'
    OUTSIDE = 'outside_domain'
    WITHDRAWN = 'withdrawn'
    NONE = 'no_objection'
    INVALID = 'invalid_reply'


@dataclass(frozen=True)
class Check:
    status: Status
    xs: tuple[int, ...] | None = None
    claimed: int | None = None
    observed: Actual | None = None
    required: int | None = None

    @property
    def blocks(self) -> bool:
        return self.status in (Status.PROVED, Status.CORRECTED)


@dataclass(frozen=True)
class Patch:
    item: int
    family: str
    actual: list[Actual]
    defective: bool
    build_request: str
    build_reply: str
    packet: str

    def check(self, xs: object, claim: object) -> Check:
        if not isinstance(xs, list) or len(xs) > 4 or any(type(i) is not int or i not in range(4) for i in xs):
            return Check(Status.OUTSIDE)
        key = tuple(xs)
        required = expected(self.family, key)
        require(required == reference(self.family, key), 'reference implementations disagree')
        observed = self.actual[INDEX[key]]
        asserted = claim if type(claim) is int else None
        if observed == required:
            status = Status.PASS
        else:
            status = Status.PROVED if asserted == required else Status.CORRECTED
        return Check(status, key, asserted, observed, required)


@dataclass(frozen=True)
class Review:
    id: str
    patch: Patch
    original_history: list[Message]
    original_reply: str
    first: Check
    seed: int

    @property
    def selected(self) -> bool:
        return self.first.status in (Status.PASS, Status.OUTSIDE, Status.CORRECTED)


def load_pilot(path: Path = PARENT) -> tuple[dict[int, Patch], list[Review]]:
    require(checksum(path) == PARENT_SHA, 'not the original pilot log')
    records = [json.loads(line) for line in path.read_text().splitlines()]
    require(records[0]['frozen_files'] == source_hashes(), 'pilot inputs changed')
    patches: dict[int, Patch] = {}
    reviews: list[Review] = []
    for r in records:
        if r['kind'] == 'build' and 'audit' in r:
            item, name, v = r['item'], r['family'], r['version']
            task = BY_NAME[name]
            reply = r['call']['response']
            expr = json.loads(reply)['expression']
            actual = table(name, v, expr)
            checks = audit(task, actual)
            require(digest(checks) == digest(r['audit']), 'patch execution disagrees with original audit')
            packet = review_packet(task, v, expr, checks['examples'])
            patches[item] = Patch(item, name, actual, checks['defective'], builder_prompt(task, v), reply, packet)
        if r['kind'] != 'review':
            continue
        patch = patches[r['item']]
        arm, rep, call = r['arm'], r['repeat'], r['call']
        history = (messages(patch.build_request, patch.build_reply, patch.packet) if arm == 'self'
                   else messages(packet=patch.packet))
        require(digest(history) == call['message_hash'], 'old review context not reconstructed exactly')
        reply = parsed(call)
        if not isinstance(reply, dict) or reply.get('verdict') not in ('reject', 'accept'):
            raise ValueError('unexpected missing original verdict')
        first = patch.check(reply['xs'], reply['expected']) if reply['verdict'] == 'reject' else Check(Status.NONE)
        original = score(BY_NAME[patch.family], patch.actual, reply)
        require((first.status == Status.PROVED) == (original == 'reject_proved'), 'first-round score mismatch')
        key = f'{patch.item:02}.{rep}.{arm}'
        reviews.append(Review(key, patch, history, call['response'], first,
                              79103 + 97 * patch.item + 7 * rep + int(arm == 'self')))
    require(len(reviews) == len({r.id for r in reviews}) == 40, 'missing original review')
    return patches, reviews


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--item', required=True, type=int, help='eligible item ID in the archived pilot')
    cli.add_argument('--input', required=True, type=json.loads, dest='xs', help='JSON list, not test code')
    cli.add_argument('--expected', required=True, type=int, help='result proposed by the reviewer')
    args = cli.parse_args()
    patches, _ = load_pilot()
    if args.item not in patches:
        cli.error(f'eligible items: {sorted(patches)}')
    candidate = patches[args.item]
    decision = candidate.check(args.xs, args.expected)
    print(json.dumps({'item': args.item, 'contract': BY_NAME[candidate.family].requirement, **asdict(decision),
                      'block_on_this_evidence': decision.blocks}, indent=2))

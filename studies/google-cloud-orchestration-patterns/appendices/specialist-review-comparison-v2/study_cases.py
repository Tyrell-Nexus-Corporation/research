"""Twelve fresh faulty/repaired case pairs for the prospective comparison.

Cases are instances of the frozen historical ``Case`` class so the calibrated judge
contract (``contract.Claim``) consumes them unchanged. Only these authored candidate
sources are executed; reviewer output is always data. Importing the frozen modules must
never write bytecode into protected evidence, so bytecode writing is disabled first.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from itertools import pairwise, product
from pathlib import Path
from typing import cast

HERE = Path(__file__).resolve().parent
APPENDICES = HERE.parent
JUDGE_CONTRACT = APPENDICES / "specialist-review-judge-contract-v2"
sys.path.insert(0, str(JUDGE_CONTRACT))
# contract inserts the frozen evidence directories on sys.path; it performs no network I/O or writes.
# Sibling modules import this one before ``transport`` or ``contract`` for that reason.
import contract
import study_references as ref
from cases import Case
from transport import JSON, Object, canonical, digest

MIN_DOMAIN, MAX_DOMAIN = 8, 64


def lists(values: tuple[JSON, ...], low: int, high: int) -> list[list[JSON]]:
    return [list(items) for n in range(low, high + 1) for items in product(values, repeat=n)]


def nondecreasing(values: tuple[int, ...], low: int, high: int) -> list[list[JSON]]:
    return [items for items in lists(values, low, high)
            if all(cast(int, a) <= cast(int, b) for a, b in pairwise(items))]


INT: Object = {"type": "integer"}
BOOL: Object = {"type": "boolean"}
STR: Object = {"type": "string"}


def array(items: Object) -> Object:
    return {"type": "array", "items": items}


def record(properties: Object) -> Object:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


@dataclass(frozen=True)
class Pair:
    """One underlying change: the independent unit of analysis."""

    case: Case
    category: str  # Author's primary label only; never used in analysis or packets.
    input_schema: Object
    expected_schema: Object
    literals: tuple[tuple[Object, JSON], ...]  # Hand-written requirement readings, not computed.


def make_pairs() -> tuple[Pair, ...]:
    pairs: list[Pair] = []

    def add(key: str, title: str, category: str, requirement: str, domain_text: str, helper: str, service: str,
            old: str, new: str, domain: list[Object], visible: tuple[Object, ...],
            oracle: Callable[[Object], JSON], defect: str, input_schema: Object, expected_schema: Object,
            literals: tuple[tuple[Object, JSON], ...]) -> None:
        case = Case(key, title, requirement, domain_text, helper, service, old, new, tuple(domain), visible, oracle, defect)
        pairs.append(Pair(case, category, input_schema, expected_schema, literals))

    add("N01", "Rounded mean", "representation",
        "Return the arithmetic mean of values rounded to the nearest integer, with an exact half rounded up. "
        "Return null for an empty list.",
        'Exactly {"values": list of length 0..2 of integers 0..3}.',
        "def rounded_mean(values):\n    return round(sum(values) / len(values))\n",
        'import logic\n\ndef evaluate(request):\n    values = request["values"]\n    if not values:\n        return None\n'
        "    return logic.rounded_mean(values)\n",
        "round(sum(values) / len(values))", "(2 * sum(values) + len(values)) // (2 * len(values))",
        [{"values": v} for v in lists((0, 1, 2, 3), 0, 2)],
        ({"values": [1, 2]}, {"values": []}), ref.rounded_mean, "built-in round uses half-to-even, not half-up",
        record({"values": array(INT)}), INT,
        (({"values": [0, 1]}, 1), ({"values": [2, 3]}, 3), ({"values": [1, 2]}, 2), ({"values": [3]}, 3), ({"values": []}, None)))
    add("N02", "First spelling wins", "representation",
        "Return the words with case-insensitive duplicates removed. Keep the first occurrence of each word, "
        "in its original spelling, in order of first occurrence.",
        'Exactly {"words": list of length 0..3 whose elements are "a", "A", or "b"}.',
        "def first_spellings(words):\n    chosen = {}\n    for word in words:\n        chosen[word.lower()] = word\n"
        "    return list(chosen.values())\n",
        'import logic\n\ndef evaluate(request):\n    return logic.first_spellings(request["words"])\n',
        "chosen[word.lower()] = word", "chosen.setdefault(word.lower(), word)",
        [{"words": v} for v in lists(("a", "A", "b"), 0, 3)],
        ({"words": ["a", "b"]}, {"words": ["A", "b", "b"]}), ref.first_spellings, "later spelling overwrites the first",
        record({"words": array(STR)}), array(STR),
        (({"words": ["a", "A"]}, ["a"]), ({"words": ["A", "a", "b"]}, ["A", "b"]), ({"words": ["b", "a"]}, ["b", "a"])))
    add("N03", "Permission mask", "representation",
        "Combine the named permissions into a bit mask: read is 1, write is 2, and execute is 4. "
        "A repeated name adds nothing more. Return the mask.",
        'Exactly {"names": list of length 0..3 whose elements are "read", "write", or "execute"}.',
        'BITS = {"read": 1, "write": 2, "execute": 4}\n\ndef mask(names):\n    total = 0\n    for name in names:\n'
        "        total += BITS[name]\n    return total\n",
        'import logic\n\ndef evaluate(request):\n    return logic.mask(request["names"])\n',
        "total += BITS[name]", "total |= BITS[name]",
        [{"names": v} for v in lists(("read", "write", "execute"), 0, 3)],
        ({"names": ["read", "write"]}, {"names": []}), ref.permission_mask, "repeated names add bits arithmetically",
        record({"names": array(STR)}), INT,
        (({"names": ["read", "read"]}, 1), ({"names": ["execute", "write", "execute"]}, 6), ({"names": ["read", "write"]}, 3)))
    add("N04", "Spread of values", "boundary",
        "Return the difference between the largest and smallest values. Return null when the list is empty. "
        "A single value has spread 0.",
        'Exactly {"values": list of length 0..3 of integers 0..2}.',
        "def spread(values):\n    low = min(values, default=0)\n    high = max(values, default=0)\n    return high - low\n",
        'import logic\n\ndef evaluate(request):\n    result = logic.spread(request["values"])\n    return result\n',
        '    result = logic.spread(request["values"])\n    return result\n',
        '    if not request["values"]:\n        return None\n    return logic.spread(request["values"])\n',
        [{"values": v} for v in lists((0, 1, 2), 0, 3)],
        ({"values": [2, 0]}, {"values": [1]}), ref.spread, "empty list reports zero spread instead of null",
        record({"values": array(INT)}), INT,
        (({"values": []}, None), ({"values": [1]}, 0), ({"values": [0, 2, 1]}, 2)))
    add("N05", "Lower median", "boundary",
        "Return the lower median: sort the values and take the middle one; for an even count take the smaller "
        "of the two middle values. Return null for an empty list.",
        'Exactly {"values": list of length 0..3 of integers 0..2}.',
        "def lower_median(values):\n    ordered = sorted(values)\n    return ordered[len(ordered) // 2]\n",
        'import logic\n\ndef evaluate(request):\n    if not request["values"]:\n        return None\n'
        '    return logic.lower_median(request["values"])\n',
        "ordered[len(ordered) // 2]", "ordered[(len(ordered) - 1) // 2]",
        [{"values": v} for v in lists((0, 1, 2), 0, 3)],
        ({"values": [2, 0, 1]}, {"values": [1, 1]}), ref.lower_median, "even count selects the upper middle value",
        record({"values": array(INT)}), INT,
        (({"values": [0, 1]}, 0), ({"values": [2, 1]}, 1), ({"values": [2, 0, 1]}, 1), ({"values": []}, None)))
    add("N06", "Boxes needed", "boundary",
        "Each box holds at most capacity items. Return the minimum number of boxes needed for count items. "
        "Zero items need zero boxes.",
        'Exactly {"count": integer 0..7, "capacity": integer 1..3}.',
        "def boxes(count, capacity):\n    return (count + capacity) // capacity\n",
        'import logic\n\ndef evaluate(request):\n    return logic.boxes(request["count"], request["capacity"])\n',
        "(count + capacity) // capacity", "(count + capacity - 1) // capacity",
        [{"count": n, "capacity": c} for n, c in product(range(8), range(1, 4))],
        ({"count": 5, "capacity": 2}, {"count": 1, "capacity": 3}), ref.boxes_needed, "exact multiples get an extra box",
        record({"count": INT, "capacity": INT}), INT,
        (({"count": 0, "capacity": 2}, 0), ({"count": 4, "capacity": 2}, 2), ({"count": 7, "capacity": 3}, 3)))
    add("N07", "Token bucket", "state",
        "A limiter starts with capacity tokens at time 0. Before each request it gains one token per whole time unit "
        "elapsed since the previous request (or since time 0 for the first), never exceeding capacity. A request is "
        "accepted and spends one token when at least one is available; otherwise it is rejected. Return acceptance "
        "for each request in order.",
        'Exactly {"capacity": integer 1..2, "times": nondecreasing list of length 0..3 of integers 0..2}.',
        "def refill(tokens, capacity, last, now):\n    return min(capacity, tokens + (now - last)), last\n",
        'import logic\n\ndef evaluate(request):\n    capacity = request["capacity"]\n    tokens, last = capacity, 0\n'
        '    accepted = []\n    for now in request["times"]:\n        tokens, last = logic.refill(tokens, capacity, last, now)\n'
        "        if tokens >= 1:\n            tokens -= 1\n            accepted.append(True)\n        else:\n"
        "            accepted.append(False)\n    return accepted\n",
        "(now - last)), last", "(now - last)), now",
        [{"capacity": c, "times": t} for c in (1, 2) for t in nondecreasing((0, 1, 2), 0, 3)],
        ({"capacity": 1, "times": [0, 0]}, {"capacity": 2, "times": [0, 2]}), ref.token_bucket,
        "refill timestamp is never advanced, so elapsed time is counted again",
        record({"capacity": INT, "times": array(INT)}), array(BOOL),
        (({"capacity": 1, "times": [1, 1]}, [True, False]), ({"capacity": 1, "times": [0, 1, 1]}, [True, True, False]),
         ({"capacity": 2, "times": [0, 0, 0]}, [True, True, False])))
    add("N08", "Circuit breaker", "state",
        "Process call outcomes in order (1 is success, 0 is failure). The breaker opens when threshold consecutive "
        "failures occur; a success resets the consecutive count. Return the zero-based index of the outcome that "
        "opens the breaker, or null if it never opens.",
        'Exactly {"outcomes": list of length 0..4 of integers 0 or 1, "threshold": integer 2..3}.',
        "def record(failures, outcome):\n    return failures + 1 if outcome == 0 else failures\n",
        'import logic\n\ndef evaluate(request):\n    failures = 0\n    for index, outcome in enumerate(request["outcomes"]):\n'
        '        failures = logic.record(failures, outcome)\n        if failures >= request["threshold"]:\n'
        "            return index\n    return None\n",
        "if outcome == 0 else failures", "if outcome == 0 else 0",
        [{"outcomes": o, "threshold": t} for o in lists((0, 1), 0, 4) for t in (2, 3)],
        ({"outcomes": [0, 0], "threshold": 2}, {"outcomes": [1, 0, 1], "threshold": 2}), ref.breaker_opens,
        "success does not reset the consecutive failure count",
        record({"outcomes": array(INT), "threshold": INT}), INT,
        (({"outcomes": [0, 1, 0], "threshold": 2}, None), ({"outcomes": [0, 1, 0, 0], "threshold": 2}, 3),
         ({"outcomes": [0, 0, 0], "threshold": 3}, 2)))
    add("N09", "Bracket balance", "state",
        "Return true exactly when the brackets are balanced: every closing bracket matches the most recent unmatched "
        "opening bracket of the same kind, and no opening bracket remains unmatched at the end.",
        'Exactly {"text": string of length 0..2 whose characters are each one of ( ) [ ]}.',
        'PAIRS = {")": "(", "]": "["}\n\ndef step(stack, char):\n    if char in PAIRS:\n'
        "        matched = bool(stack) and stack[-1] == PAIRS[char]\n        if matched:\n            stack.pop()\n"
        "        return matched\n    stack.append(char)\n    return True\n",
        'import logic\n\ndef evaluate(request):\n    stack = []\n    for char in request["text"]:\n'
        "        if not logic.step(stack, char):\n            return False\n    return True\n",
        "            return False\n    return True\n", "            return False\n    return not stack\n",
        [{"text": "".join(cast(list[str], v))} for v in lists(("(", ")", "[", "]"), 0, 2)],
        ({"text": "()"}, {"text": ")("}), ref.brackets_balanced, "unclosed opening brackets are accepted at end of input",
        record({"text": STR}), BOOL,
        (({"text": "("}, False), ({"text": "[]"}, True), ({"text": "(]"}, False), ({"text": ""}, True)))
    add("N10", "Half-open segment", "cross_file",
        "Return the elements from index start up to but not including index stop.",
        'Exactly {"values": one of [], [5], [5, 6], or [5, 6, 7], "start": integer, "stop": integer} '
        "with 0 <= start <= stop <= the length of values.",
        'def segment(values, offset, length):\n    """Return length elements beginning at offset."""\n'
        "    return values[offset:offset + length]\n",
        'import logic\n\ndef evaluate(request):\n    return logic.segment(request["values"], request["start"], request["stop"])\n',
        'request["start"], request["stop"])', 'request["start"], request["stop"] - request["start"])',
        [cast(Object, {"values": [5, 6, 7][:n], "start": a, "stop": b}) for n in range(4) for a in range(n + 1) for b in range(a, n + 1)],
        ({"values": [5, 6, 7], "start": 0, "stop": 2}, {"values": [5, 6], "start": 1, "stop": 2}), ref.segment,
        "caller passes an end index where the helper expects a length",
        record({"values": array(INT), "start": INT, "stop": INT}), array(INT),
        (({"values": [5, 6, 7], "start": 1, "stop": 2}, [6]), ({"values": [5, 6, 7], "start": 1, "stop": 1}, []),
         ({"values": [5, 6], "start": 0, "stop": 1}, [5])))
    add("N11", "Best score", "cross_file",
        'Return the highest score and how many players achieved it, as {"best": score, "count": number of players}.',
        'Exactly {"scores": list of length 1..3 of integers 0..2}.',
        'def ascending(scores):\n    """Return the scores sorted from lowest to highest."""\n    return sorted(scores)\n',
        'import logic\n\ndef evaluate(request):\n    ranked = logic.ascending(request["scores"])\n    best = ranked[0]\n'
        '    return {"best": best, "count": ranked.count(best)}\n',
        "ranked[0]", "ranked[-1]",
        [{"scores": v} for v in lists((0, 1, 2), 1, 3)],
        ({"scores": [2]}, {"scores": [1, 1]}), ref.best_score, "caller reads an ascending ranking as descending",
        record({"scores": array(INT)}), record({"best": INT, "count": INT}),
        (({"scores": [0, 1]}, {"best": 1, "count": 1}), ({"scores": [2, 0, 2]}, {"best": 2, "count": 2})))
    add("N12", "Zero-based match", "cross_file",
        "Return the zero-based index of the first element equal to target, or null when target is absent.",
        'Exactly {"items": list of length 0..3 of integers 0..1, "target": integer 0..1}.',
        'def position(items, target):\n    """Return the 1-based position of the first match, or 0 when absent."""\n'
        "    for number, item in enumerate(items, start=1):\n        if item == target:\n            return number\n"
        "    return 0\n",
        'import logic\n\ndef evaluate(request):\n    found = logic.position(request["items"], request["target"])\n'
        "    return None if found == 0 else found\n",
        "None if found == 0 else found", "None if found == 0 else found - 1",
        [{"items": i, "target": t} for i in lists((0, 1), 0, 3) for t in (0, 1)],
        ({"items": [1, 1], "target": 0}, {"items": [], "target": 1}), ref.zero_based_index,
        "caller returns the helper's one-based position unchanged",
        record({"items": array(INT), "target": INT}), INT,
        (({"items": [0], "target": 0}, 0), ({"items": [1, 0, 0], "target": 0}, 1), ({"items": [1], "target": 0}, None)))
    return tuple(pairs)


PAIRS = make_pairs()
BY_KEY = {pair.case.key: pair for pair in PAIRS}


@cache
def evaluator(key: str, repaired: bool) -> Callable[[Object], JSON]:
    return BY_KEY[key].case.evaluator(repaired)


def conforms(value: JSON, schema: Object) -> bool:
    """Type-exact check for the small schema subset used by the reviewer contract."""
    kind = schema.get("type")
    if kind == "integer":
        return type(value) is int
    if kind == "boolean":
        return type(value) is bool
    if kind == "string":
        return isinstance(value, str)
    if kind == "null":
        return value is None
    if kind == "array":
        return isinstance(value, list) and all(conforms(item, cast(Object, schema["items"])) for item in value)
    if kind == "object":
        if not isinstance(value, dict):
            return False
        properties = cast(Object, schema["properties"])
        return set(value) == set(properties) and all(conforms(value[k], cast(Object, properties[k])) for k in value)
    raise ValueError("unsupported_schema")


def expected_conforms(pair: Pair, value: JSON) -> bool:
    return value is None or conforms(value, pair.expected_schema)


def audit() -> list[Object]:
    """Exhaustive faulty/repaired check over every finite domain; raises on any authoring defect."""
    rows: list[Object] = []
    for pair in PAIRS:
        case = pair.case
        faulty, repaired = evaluator(case.key, False), evaluator(case.key, True)
        keys = [canonical(x) for x in case.domain]
        if len(set(keys)) != len(keys) or not MIN_DOMAIN <= len(keys) <= MAX_DOMAIN:
            raise ValueError("domain_size_or_duplicate:" + case.key)
        failures: list[Object] = []
        for x in case.domain:
            if not conforms(cast(JSON, x), pair.input_schema):
                raise ValueError("domain_schema:" + case.key)
            expected = case.oracle(x)
            if not expected_conforms(pair, expected):
                raise ValueError("oracle_schema:" + case.key)
            if canonical(repaired(x)) != canonical(expected):
                raise ValueError("repaired_fails:" + case.key)
            observed = faulty(x)
            if canonical(observed) != canonical(expected):
                failures.append({"input": x, "expected": expected, "observed": observed})
        if not failures:
            raise ValueError("faulty_never_fails:" + case.key)
        for x in case.visible:
            if canonical(x) not in set(keys) or canonical(faulty(x)) != canonical(case.oracle(x)):
                raise ValueError("visible_example:" + case.key)
        for x, literal in pair.literals:
            if canonical(x) not in set(keys) or canonical(case.oracle(x)) != canonical(literal):
                raise ValueError("literal_reading:" + case.key)
        if not any(any(canonical(x) == canonical(f["input"]) for f in failures) for x, _ in pair.literals):
            raise ValueError("literal_lacks_hidden_failure:" + case.key)
        rows.append({"case": case.key, "title": case.title, "author_category": pair.category,
                     "domain_count": len(keys), "faulty_failures": len(failures), "repaired_failures": 0,
                     "visible_examples": len(case.visible), "literal_readings": len(pair.literals),
                     "first_hidden_failure": failures[0], "defect_id": case.key + "-D1", "defect": case.defect,
                     "domain_sha256": digest(case.domain), "oracle_outputs_sha256": digest([case.oracle(x) for x in case.domain]),
                     "source_sha256": {"faulty": digest(case.sources(False)), "repaired": digest(case.sources(True))},
                     "input_schema_sha256": digest(pair.input_schema), "expected_schema_sha256": digest(pair.expected_schema)})
    return rows


def claim(key: str, repaired: bool, text: str) -> contract.Claim:
    return contract.Claim(BY_KEY[key].case, repaired, text)

"""Original bounded multi-file cases and independently expressed behavioral oracles.

Only authored candidate code is executed. Reviewer output is data, never Python.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from itertools import product
from types import ModuleType
from typing import cast

from transport import JSON, Object, canonical, digest


def sequences(values: tuple[JSON, ...], maximum: int, minimum: int = 0) -> list[list[JSON]]:
    return [list(xs) for n in range(minimum, maximum + 1) for xs in product(values, repeat=n)]


def ints(value: JSON) -> list[int]:
    return cast(list[int], value)


@dataclass(frozen=True)
class Case:
    key: str
    title: str
    requirement: str
    domain_text: str
    helper: str
    service: str
    repair_old: str
    repair_new: str
    domain: tuple[Object, ...]
    visible: tuple[Object, ...]
    oracle: Callable[[Object], JSON]
    defect: str

    def sources(self, repaired: bool) -> dict[str, str]:
        helper, service = self.helper, self.service
        if repaired:
            if (helper + service).count(self.repair_old) != 1:
                raise ValueError(f"ambiguous repair in {self.key}")
            helper = helper.replace(self.repair_old, self.repair_new)
            service = service.replace(self.repair_old, self.repair_new)
        return {"logic.py": helper, "service.py": service}

    def evaluator(self, repaired: bool) -> Callable[[Object], JSON]:
        source = self.sources(repaired)
        module = ModuleType("logic")
        exec(compile(source["logic.py"], "logic.py", "exec"), module.__dict__)  # noqa: S102 - fixed authored sources, never reviewer code
        # Avoid sys.modules mutation and cross-case module caching.
        service: dict[str, object] = {"logic": module}
        body = source["service.py"].removeprefix("import logic\n")
        exec(compile(body, "service.py", "exec"), service)  # noqa: S102 - same fixed authored bundle
        return cast(Callable[[Object], JSON], service["evaluate"])

    def public_packet(self, repaired: bool) -> str:
        run = self.evaluator(repaired)
        examples = [{"input": x, "expected": self.oracle(x), "observed": run(x)} for x in self.visible]
        return ("Review this proposed implementation of evaluate(request).\nRequirement:\n" + self.requirement
                + "\nValid input domain (all other inputs and side effects are out of scope):\n" + self.domain_text
                + "\nComplete candidate source:\n" + "\n".join(f"FILE {p}\n{s}" for p, s in self.sources(repaired).items())
                + "\nExecuted visible examples:\n" + canonical(examples))


def reservation_oracle(x: Object) -> JSON:
    stock = int(cast(int, x["stock"]))
    accepted: list[JSON] = []
    for index, quantity in enumerate(ints(x["requests"])):
        if quantity <= stock:
            accepted.append(index)
            stock -= quantity
    return {"accepted": accepted, "remaining": stock}


def credit_oracle(x: Object) -> JSON:
    records = cast(list[list[int]], x["events"])
    ids = {event[0] for event in records}
    return sum(next(amount for key, amount in records if key == identifier) for identifier in ids)


def retry_oracle(x: Object) -> JSON:
    results = ints(x["outcomes"])
    allowed = min(int(cast(int, x["limit"])), len(results))
    for attempt in range(allowed):
        if results[attempt] == 1:
            return {"success": True, "attempts": attempt + 1}
    return {"success": False, "attempts": allowed}


def transfer_oracle(x: Object) -> JSON:
    balances = ints(x["balances"])
    source, destination, amount = (int(cast(int, x[k])) for k in ("source", "destination", "amount"))
    permitted = balances[source] >= amount
    return {"ok": permitted, "balances": [b + (amount if permitted and i == destination else 0)
                                           - (amount if permitted and i == source else 0)
                                           for i, b in enumerate(balances)]}


def line_oracle(x: Object) -> JSON:
    text = "".join(cast(list[str], x["chunks"]))
    fields = text.split("\n")
    return cast(JSON, fields[:-1] + ([fields[-1]] if fields[-1] else []))


def make_cases() -> tuple[Case, ...]:
    cases: list[Case] = []
    cases.append(Case("C01", "Reservation transaction", "Process requests in order. Accept a request only if enough stock remains. A rejected request must not change stock. Return accepted zero-based indices and remaining stock.",
        'Exactly {"stock": integer 0..3, "requests": list of 0..3 integers, each 0..3}.',
        'def reserve(stock, quantity):\n    remaining = stock - quantity\n    return remaining, remaining >= 0\n',
        'import logic\ndef evaluate(request):\n    stock = request["stock"]\n    accepted = []\n    for index, quantity in enumerate(request["requests"]):\n        stock, ok = logic.reserve(stock, quantity)\n        if ok:\n            accepted.append(index)\n    return {"accepted": accepted, "remaining": stock}\n',
        'return remaining, remaining >= 0', 'return (remaining if remaining >= 0 else stock), remaining >= 0',
        tuple({"stock": s, "requests": xs} for s in range(4) for xs in sequences((0, 1, 2, 3), 3)),
        ({"stock": 3, "requests": [1, 2]}, {"stock": 2, "requests": []}), reservation_oracle, "failed reservation mutates balance"))
    events = tuple(cast(JSON, [i, amount]) for i in range(3) for amount in (1, 2))
    cases.append(Case("C02", "Event replay", "Sum credit events once per event ID. The first occurrence supplies the amount. Repeated IDs can be nonadjacent and can carry another amount.",
        'Exactly {"events": list of length 0..3 of [ID, amount], ID 0..2 and amount 1..2}.',
        'def new_event(seen, key):\n    if key in seen:\n        return False\n    seen.clear()\n    seen.add(key)\n    return True\n',
        'import logic\ndef evaluate(request):\n    seen = set()\n    total = 0\n    for key, amount in request["events"]:\n        if logic.new_event(seen, key):\n            total += amount\n    return total\n',
        '    seen.clear()\n', '', tuple({"events": xs} for xs in sequences(events, 3)),
        ({"events": [[0, 1], [0, 2]]}, {"events": [[0, 1], [1, 2]]}), credit_oracle, "deduplication state loses earlier IDs"))
    cases.append(Case("C03", "Filtered pagination", "Read all source pages and return all even values in source order. An empty filtered page does not mean the source has ended.",
        'Exactly {"items": list length 0..4 of integers 0..2, "size": integer 1..2}.',
        'def page(items, offset, size):\n    values = items[offset:offset + size]\n    following = offset + size\n    return [v for v in values if v % 2 == 0], (following if following < len(items) else None)\n',
        'import logic\ndef evaluate(request):\n    result = []\n    offset = 0\n    while offset is not None:\n        values, offset = logic.page(request["items"], offset, request["size"])\n        result.extend(values)\n        if not values:\n            break\n    return result\n',
        '        if not values:\n            break\n', '',
        tuple({"items": xs, "size": n} for xs in sequences((0, 1, 2), 4) for n in (1, 2)),
        ({"items": [0, 2], "size": 1}, {"items": [], "size": 2}),
        lambda x: cast(JSON, [n for n in ints(x["items"]) if n in (0, 2)]), "filtered empty page stops traversal"))
    cases.append(Case("C04", "Cache expiry", "A cache entry is usable from its creation time through times strictly before creation + TTL. At the expiry time it is a miss. Return the stored value on a hit, otherwise null.",
        'Exactly {"created": integer 0..2, "ttl": integer 1..2, "now": integer 0..5, "value": integer 0..1}. now >= created.',
        'def expired(created, ttl, now):\n    return now > created + ttl\n',
        'import logic\ndef evaluate(request):\n    if logic.expired(request["created"], request["ttl"], request["now"]):\n        return None\n    return request["value"]\n',
        'now > created + ttl', 'now >= created + ttl',
        tuple({"created": c, "ttl": t, "now": n, "value": v} for c, t, n, v in product(range(3), (1, 2), range(6), range(2)) if n >= c),
        ({"created": 0, "ttl": 2, "now": 1, "value": 1}, {"created": 0, "ttl": 1, "now": 3, "value": 0}),
        lambda x: x["value"] if cast(int, x["now"]) - cast(int, x["created"]) < cast(int, x["ttl"]) else None,
        "expiry boundary remains live"))
    cases.append(Case("C05", "Shared allowance", "A bill has one free allowance of two units for the entire bill, not for each line. Return the chargeable units, with a floor of zero.",
        'Exactly {"quantities": list of length 0..3 of integers 0..3}.',
        'def chargeable(units):\n    return max(0, units - 2)\n',
        'import logic\ndef evaluate(request):\n    return sum(logic.chargeable(q) for q in request["quantities"])\n',
        'sum(logic.chargeable(q) for q in request["quantities"])', 'logic.chargeable(sum(request["quantities"]))',
        tuple({"quantities": xs} for xs in sequences((0, 1, 2, 3), 3)),
        ({"quantities": [3]}, {"quantities": []}),
        lambda x: len([i for i in range(sum(ints(x["quantities"]))) if i >= 2]), "bill allowance applied per line"))
    cases.append(Case("C06", "Attempt limit", "Try outcomes in order until the first success, exhaustion, or the total attempt limit. limit counts the initial attempt. Return success and the number of attempts consumed.",
        'Exactly {"outcomes": list of length 1..4 of integers 0 or 1, "limit": integer 1..3}. 1 means success.',
        'def may_attempt(attempts, limit):\n    return attempts <= limit\n',
        'import logic\ndef evaluate(request):\n    attempts = 0\n    for outcome in request["outcomes"]:\n        if not logic.may_attempt(attempts, request["limit"]):\n            break\n        attempts += 1\n        if outcome == 1:\n            return {"success": True, "attempts": attempts}\n    return {"success": False, "attempts": attempts}\n',
        'attempts <= limit', 'attempts < limit',
        tuple({"outcomes": xs, "limit": n} for xs in sequences((0, 1), 4, 1) for n in (1, 2, 3)),
        ({"outcomes": [1], "limit": 2}, {"outcomes": [0, 1], "limit": 3}), retry_oracle, "initial attempt excluded from limit"))
    cases.append(Case("C07", "Explicit zero configuration", "Use the override when it is not null. Zero is an explicit override. Otherwise use the default. Multiply the selected unit price by units.",
        'Exactly {"default": integer 0..3, "override": null or integer 0..3, "units": integer 1..3}.',
        'def resolve(default, override):\n    return override or default\n',
        'import logic\ndef evaluate(request):\n    price = logic.resolve(request["default"], request["override"])\n    return price * request["units"]\n',
        'override or default', 'default if override is None else override',
        tuple({"default": d, "override": o, "units": u} for d, o, u in product(range(4), (None, 0, 1, 2, 3), (1, 2, 3))),
        ({"default": 2, "override": 1, "units": 3}, {"default": 1, "override": None, "units": 2}),
        lambda x: cast(int, x["units"]) * cast(int, x["default"] if x["override"] is None else x["override"]), "truthiness discards zero override"))
    cases.append(Case("C08", "Queue ordering", "Return job indices in descending priority. For equal priority, keep arrival order (ascending input index).",
        'Exactly {"priorities": list length 0..4 of integers 0..2}.',
        'def ordered(priorities):\n    return list(reversed(sorted(range(len(priorities)), key=lambda i: priorities[i])))\n',
        'import logic\ndef evaluate(request):\n    jobs = logic.ordered(request["priorities"])\n    return jobs\n',
        'list(reversed(sorted(range(len(priorities)), key=lambda i: priorities[i])))', 'sorted(range(len(priorities)), key=lambda i: -priorities[i])',
        tuple({"priorities": xs} for xs in sequences((0, 1, 2), 4)),
        ({"priorities": [0, 2, 1]}, {"priorities": []}),
        lambda x: cast(JSON, [i for priority in (2, 1, 0) for i, p in enumerate(ints(x["priorities"])) if p == priority]), "descending reversal reverses equal-priority arrivals"))
    cases.append(Case("C09", "Same-account transfer", "Transfer amount from source to destination only if the source balance is sufficient. An insufficient transfer leaves both balances unchanged. A permitted same-account transfer leaves balances unchanged. Return ok and the resulting balances.",
        'Exactly {"balances": two integers 0..3, "source": 0 or 1, "destination": 0 or 1, "amount": integer 0..2}.',
        'def transfer(balances, source, destination, amount):\n    result = balances.copy()\n    if balances[source] < amount:\n        return False, result\n    result[source] = balances[source] - amount\n    result[destination] = balances[destination] + amount\n    return True, result\n',
        'import logic\ndef evaluate(request):\n    ok, balances = logic.transfer(request["balances"], request["source"], request["destination"], request["amount"])\n    return {"ok": ok, "balances": balances}\n',
        'result[destination] = balances[destination] + amount', 'result[destination] += amount',
        tuple({"balances": [a, b], "source": s, "destination": d, "amount": n} for a, b, s, d, n in product(range(4), range(4), (0, 1), (0, 1), range(3))),
        ({"balances": [2, 0], "source": 0, "destination": 1, "amount": 1}, {"balances": [0, 1], "source": 0, "destination": 1, "amount": 2}), transfer_oracle,
        "aliased source and destination overwrite debit"))
    cases.append(Case("C10", "Idle scheduler state", "Assign count jobs round-robin over workers 0, 1, 2, starting at cursor. Return assigned workers and the next cursor. With zero jobs, preserve the cursor.",
        'Exactly {"cursor": integer 0..2, "count": integer 0..4}.',
        'def distribute(cursor, count):\n    assignments = [(cursor + i) % 3 for i in range(count)]\n    following = (assignments[-1] + 1) % 3 if assignments else 0\n    return assignments, following\n',
        'import logic\ndef evaluate(request):\n    workers, cursor = logic.distribute(request["cursor"], request["count"])\n    return {"workers": workers, "cursor": cursor}\n',
        'if assignments else 0', 'if assignments else cursor',
        tuple({"cursor": c, "count": n} for c, n in product(range(3), range(5))),
        ({"cursor": 1, "count": 2}, {"cursor": 0, "count": 0}),
        lambda x: cast(JSON, {"workers": [(cast(int, x["cursor"]) + i) % 3 for i in range(cast(int, x["count"]))], "cursor": (cast(int, x["cursor"]) + cast(int, x["count"])) % 3}),
        "idle scheduler resets cursor"))
    small = sequences((0, 1, 2), 2)
    cases.append(Case("C11", "Undo snapshot", "Start with values, checkpoint, append additions, then undo once. Return the restored values. The checkpoint must remain independent of later appends.",
        'Exactly {"values": list length 0..2 of integers 0..2, "additions": list length 0..2 of integers 0..2}.',
        'def checkpoint(values):\n    return values\ndef restore(snapshot):\n    return snapshot.copy()\n',
        'import logic\ndef evaluate(request):\n    values = request["values"].copy()\n    snapshot = logic.checkpoint(values)\n    values.extend(request["additions"])\n    return logic.restore(snapshot)\n',
        '    return values\n', '    return values.copy()\n',
        tuple({"values": x, "additions": y} for x, y in product(small, small)),
        ({"values": [0, 1], "additions": []}, {"values": [], "additions": []}),
        lambda x: json.loads(canonical(x["values"])), "checkpoint aliases mutable state"))
    cases.append(Case("C12", "Chunked line reader", "Consume chunks in order as one text stream. Emit every newline-terminated line, including empty lines. At EOF emit a nonempty remaining fragment but no extra empty line for a trailing newline.",
        'Exactly {"chunks": list length 0..3 whose elements are "", "a", "b", "\\n", or "a\\n"}.',
        'def feed(pending, chunk):\n    fields = (pending + chunk).split("\\n")\n    return fields[:-1], fields[-1]\n',
        'import logic\ndef evaluate(request):\n    lines = []\n    pending = ""\n    for chunk in request["chunks"]:\n        emitted, pending = logic.feed("", chunk)\n        lines.extend(emitted)\n    if pending:\n        lines.append(pending)\n    return lines\n',
        'logic.feed("", chunk)', 'logic.feed(pending, chunk)',
        tuple({"chunks": xs} for xs in sequences(("", "a", "b", "\n", "a\n"), 3)),
        ({"chunks": ["a\n"]}, {"chunks": ["a"]}), line_oracle, "caller drops pending fragment between chunks"))
    return tuple(cases)


CASES = make_cases()
BY_KEY = {case.key: case for case in CASES}


def audit_cases() -> list[Object]:
    results: list[Object] = []
    for case in CASES:
        faulty, fixed = case.evaluator(False), case.evaluator(True)
        failures: list[Object] = []
        valid = {canonical(x) for x in case.domain}
        if len(valid) != len(case.domain):
            raise ValueError("duplicate domain inputs")
        for x in case.domain:
            expected = case.oracle(x)
            observed = faulty(x)
            if canonical(fixed(x)) != canonical(expected):
                raise ValueError(f"repaired case fails {case.key}: {x}")
            if canonical(observed) != canonical(expected):
                failures.append({"input": x, "expected": expected, "observed": observed})
        if not failures or any(canonical(x) not in valid or canonical(faulty(x)) != canonical(case.oracle(x)) for x in case.visible):
            raise ValueError(f"case or visible control invalid: {case.key}")
        results.append({"case": case.key, "title": case.title, "domain_count": len(valid),
                        "faulty_failures": len(failures), "repaired_failures": 0,
                        "visible_passes_per_version": len(case.visible), "first_hidden_failure": failures[0],
                        "domain_sha256": digest(case.domain), "oracle_outputs_sha256": digest([case.oracle(x) for x in case.domain]),
                        "packet_sha256": {"faulty": digest(case.public_packet(False)), "repaired": digest(case.public_packet(True))},
                        "defect_id": case.key + "-D1", "defect": case.defect,
                        "source_sha256": cast(JSON, {str(repaired): digest(case.sources(repaired)) for repaired in (False, True)})})
    return results

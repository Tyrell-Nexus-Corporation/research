"""Independent executable references for the twelve fresh comparison cases.

Each reference restates its written requirement in a different style from the candidate
(declarative, counting, or brute-force form) and never imports candidate code. They are
authored by the same drafting agent as the candidates, so "independent" means separate
expression, not separate authorship.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from fractions import Fraction
from math import floor
from typing import TypeAlias, cast

JSON: TypeAlias = None | bool | int | float | str | list["JSON"] | dict[str, "JSON"]
Object: TypeAlias = dict[str, JSON]


def _ints(value: JSON) -> list[int]:
    return cast(list[int], value)


def _int(value: JSON) -> int:
    return cast(int, value)


def rounded_mean(x: Object) -> JSON:
    values = _ints(x["values"])
    if len(values) == 0:
        return None
    return floor(Fraction(sum(values), len(values)) + Fraction(1, 2))


def first_spellings(x: Object) -> JSON:
    words = cast(list[str], x["words"])
    return cast(JSON, [w for i, w in enumerate(words)
                       if all(words[j].lower() != w.lower() for j in range(i))])


def permission_mask(x: Object) -> JSON:
    names = set(cast(list[str], x["names"]))
    return sum(bit for name, bit in (("read", 1), ("write", 2), ("execute", 4)) if name in names)


def spread(x: Object) -> JSON:
    values = _ints(x["values"])
    if not values:
        return None
    ordered = sorted(values)  # Deliberately not the candidate's min/max expression.
    first, *_, last = ordered if len(ordered) > 1 else ordered * 2
    return last - first


def lower_median(x: Object) -> JSON:
    values = _ints(x["values"])
    if not values:
        return None
    needed = (len(values) + 1) // 2
    # Smallest candidate with at least half of the values at or below it.
    return min(v for v in values if sum(1 for w in values if w <= v) >= needed)


def boxes_needed(x: Object) -> JSON:
    count, capacity = _int(x["count"]), _int(x["capacity"])
    boxes = 0
    while boxes * capacity < count:
        boxes += 1
    return boxes


def token_bucket(x: Object) -> JSON:
    capacity = _int(x["capacity"])
    available = capacity
    previous = 0
    decisions: list[JSON] = []
    for moment in _ints(x["times"]):
        available = min(capacity, available + moment - previous)
        previous = moment
        decisions.append(available > 0)
        if available > 0:
            available -= 1
    return decisions


def breaker_opens(x: Object) -> JSON:
    outcomes, threshold = _ints(x["outcomes"]), _int(x["threshold"])
    for end in range(threshold - 1, len(outcomes)):
        if all(outcomes[k] == 0 for k in range(end - threshold + 1, end + 1)):
            return end
    return None


def brackets_balanced(x: Object) -> JSON:
    text = cast(str, x["text"])
    while "()" in text or "[]" in text:
        text = text.replace("()", "").replace("[]", "")
    return text == ""


def segment(x: Object) -> JSON:
    start, stop = _int(x["start"]), _int(x["stop"])
    return cast(JSON, [v for i, v in enumerate(_ints(x["values"])) if start <= i < stop])


def best_score(x: Object) -> JSON:
    scores = _ints(x["scores"])
    top = scores[0]
    for score in scores:
        top = max(top, score)
    return {"best": top, "count": sum(1 for score in scores if score == top)}


def zero_based_index(x: Object) -> JSON:
    items, target = _ints(x["items"]), _int(x["target"])
    matches = [i for i in range(len(items)) if items[i] == target]
    return matches[0] if matches else None

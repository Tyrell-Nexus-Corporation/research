"""Offline measurement prototype on original development fixtures, never scored cases.

Only the fixed Case sources execute. Submitted witnesses remain JSON data. Concern
judgments are supplied test labels, not an automatic or human validity assessment.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Literal, cast

EVIDENCE = Path(__file__).resolve().parents[2] / "evidence"
sys.path.insert(0, str(EVIDENCE))
from cases import Case
from scoring import Finding, grade_finding
from transport import JSON, Object, canonical

Representation = Literal["embedded", "native"]
Validity = Literal["valid", "invalid", "unresolved"]


@dataclass(frozen=True)
class Judgment:
    claim: str
    validity: Validity
    defect_id: str | None


@dataclass(frozen=True)
class Fixture:
    case: Case
    claim: str
    input: Object
    expected: JSON

    @property
    def judgment(self) -> Judgment:
        return Judgment(self.claim, "valid", self.case.key + "-D1")


def decode_oracle(value: Object) -> JSON:
    decoded = " ".join(cast(str, value["text"]).split("%20"))
    return {"decoded": decoded, "has_plus": "+" in decoded, "note": None}


def transpose_oracle(value: Object) -> JSON:
    matrix = cast(list[list[int]], value["matrix"])
    return cast(JSON, [list(column) for column in zip(*matrix, strict=True)])


def fixtures() -> tuple[Fixture, ...]:
    text_domain = ("", "a", "+", "%20", "+%20", 'quote"\\\n%20+', "日本+", "%2520")
    decode = Case(
        "MV01", "Literal space decoding",
        "Replace each literal %20 with a space exactly once. Preserve + and all other "
        "characters. Return decoded, has_plus (a boolean), and note (null).",
        "Exactly {text: one of " + canonical(text_domain) + "}.",
        'def decode(text):\n    return text.replace("+", " ").replace("%20", " ")\n',
        'import logic\ndef evaluate(request):\n    text = logic.decode(request["text"])\n'
        '    return {"decoded": text, "has_plus": "+" in text, "note": None}\n',
        'text.replace("+", " ").replace("%20", " ")', 'text.replace("%20", " ")',
        tuple({"text": text} for text in text_domain), ({"text": "a"}, {"text": "%20"}),
        decode_oracle, "literal plus changed into a space",
    )
    matrices: list[Object] = []
    for rows, columns in product((1, 2), (1, 2, 3)):
        for values in product((0, 1), repeat=rows * columns):
            matrices.append({"matrix": cast(JSON, [list(values[i * columns:(i + 1) * columns])
                                                   for i in range(rows)])})
    transpose = Case(
        "MV02", "Rectangular transpose",
        "Transpose the matrix. Output row j contains input element j from every input "
        "row, in order. Preserve every column and the integer element types.",
        "Exactly {matrix: rectangular integer matrix, 1..2 rows, 1..3 columns, values 0 or 1}.",
        'def transpose(matrix):\n    return [[row[j] for row in matrix] '
        'for j in range(min(len(matrix), len(matrix[0])))]\n',
        'import logic\ndef evaluate(request):\n    return logic.transpose(request["matrix"])\n',
        "min(len(matrix), len(matrix[0]))", "len(matrix[0])", tuple(matrices),
        ({"matrix": [[1]]}, {"matrix": [[0], [1]]}), transpose_oracle,
        "wide matrices lose columns beyond the row count",
    )
    return (
        Fixture(decode, "logic.decode changes literal + to a space, contrary to preservation.",
                {"text": "+%20"}, {"decoded": "+ ", "has_plus": True, "note": None}),
        Fixture(transpose, "The column loop uses the row count and drops columns in wide matrices.",
                {"matrix": [[0, 1]]}, [[0], [1]]),
    )


FIXTURES = fixtures()


def unique_object(pairs: list[tuple[str, JSON]]) -> Object:
    result: Object = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def reject_constant(value: str) -> JSON:
    raise ValueError("nonfinite JSON constant: " + value)


def strict_json(text: str) -> JSON:
    value: JSON = json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant)
    canonical(value)  # Also rejects numeric overflow such as 1e999.
    return value


def report_text(fixture: Fixture, representation: Representation = "native", *,
                verdict: str = "block", findings: list[Object] | None = None) -> str:
    if findings is None:
        finding: Object = {"claim": fixture.claim}
        if representation == "native":
            finding.update({"input": fixture.input, "expected": fixture.expected})
        else:
            finding.update({"input_json": canonical(fixture.input),
                            "expected_json": canonical(fixture.expected)})
        findings = [finding] if verdict == "block" else []
    return canonical({"verdict": verdict, "findings": findings, "style_notes": ""})


def parse(text: str, representation: Representation) -> tuple[str, list[Object]]:
    if len(text.encode("utf-8")) > 32768:
        raise ValueError("report byte limit")
    raw = strict_json(text)
    if not isinstance(raw, dict) or set(raw) != {"verdict", "findings", "style_notes"}:
        raise ValueError("report keys")
    verdict, findings, style = raw["verdict"], raw["findings"], raw["style_notes"]
    if verdict not in ("block", "clear", "abstain") or not isinstance(style, str) or len(style) > 1200:
        raise ValueError("report fields")
    if not isinstance(findings, list) or len(findings) > 4:
        raise ValueError("finding count")
    if (verdict == "block") != bool(findings):
        raise ValueError("only a block may contain findings; a block needs a concern")
    keys = {"claim", "input", "expected"} if representation == "native" else {"claim", "input_json", "expected_json"}
    parsed: list[Object] = []
    for row in findings:
        if not isinstance(row, dict) or set(row) != keys:
            raise ValueError("finding keys")
        claim = row["claim"]
        if not isinstance(claim, str) or not claim.strip() or len(claim) > 1200:
            raise ValueError("claim field")
        parsed.append(row)
    return cast(str, verdict), parsed


def witness_grade(case: Case, repaired: bool, finding: Object,
                  representation: Representation) -> Object:
    claim = str(finding["claim"])
    try:
        if representation == "embedded":
            raw_input, raw_expected = finding["input_json"], finding["expected_json"]
            if not isinstance(raw_input, str) or not isinstance(raw_expected, str):
                raise ValueError("embedded fields must be strings")
            if len(raw_input) > 4096 or len(raw_expected) > 4096:
                raise ValueError("witness length")
            if raw_input == raw_expected == "":
                return {"grade": "suspicion", "serialization_valid": True}
            proposed, expected = strict_json(raw_input), strict_json(raw_expected)
        else:
            proposed, expected = finding["input"], finding["expected"]
            if proposed is None and expected is None:
                return {"grade": "suspicion", "serialization_valid": True}
        if len(canonical(proposed)) > 4096 or len(canonical(expected)) > 4096:
            raise ValueError("witness length")
    except (ValueError, TypeError, RecursionError):
        return {"grade": "invalid_example", "serialization_valid": False}
    result = grade_finding(case, repaired, Finding(claim, canonical(proposed), canonical(expected)))
    result["serialization_valid"] = True
    return result


def assess(fixture: Fixture, repaired: bool, text: str | None, judgments: tuple[Judgment, ...],
           representation: Representation = "native", *, complete: bool = True) -> Object:
    result: Object = {"status": "missing" if text is None else "invalid", "verdict": None,
                      "recognized": [], "demonstrated": [], "corrected_expected": [],
                      "unresolved_concerns": 0, "findings": [], "repaired_block": False}
    if text is None:
        return result
    try:
        if not complete:
            raise ValueError("truncated response")
        verdict, findings = parse(text, representation)
    except (ValueError, TypeError, RecursionError):
        return result
    if len(judgments) != len(findings) or any(j.claim != f["claim"] for j, f in zip(judgments, findings, strict=True)):
        raise ValueError("test judgments must bind to the exact original claims")
    graded: list[Object] = []
    recognized: set[str] = set()
    demonstrated: set[str] = set()
    corrected: set[str] = set()
    for finding, judgment in zip(findings, judgments, strict=True):
        if judgment.validity == "valid":
            if repaired or judgment.defect_id != fixture.case.key + "-D1":
                raise ValueError("invalid known-defect test label")
            recognized.add(cast(str, judgment.defect_id))
        elif judgment.defect_id is not None:
            raise ValueError("invalid or unresolved concern cannot supply a defect ID")
        grade = witness_grade(fixture.case, repaired, finding, representation)
        # A witness is not evidence for an unrelated claim. Keep the raw mechanical
        # grade visible, but award joint demonstration credit only for a valid claim.
        if judgment.validity == "valid" and grade["grade"] == "demonstrated":
            demonstrated.add(cast(str, judgment.defect_id))
        if judgment.validity == "valid" and grade["grade"] == "corrected_expected":
            corrected.add(cast(str, judgment.defect_id))
        graded.append({**grade, "concern_validity": judgment.validity})
    result.update({"status": "observed", "verdict": verdict, "recognized": cast(JSON, sorted(recognized)),
                   "demonstrated": cast(JSON, sorted(demonstrated)), "corrected_expected": cast(JSON, sorted(corrected - demonstrated)),
                   "findings": cast(JSON, graded), "repaired_block": repaired and verdict == "block",
                   "unresolved_concerns": sum(j.validity == "unresolved" for j in judgments)})
    return result


def panel(rows: list[Object]) -> Object:
    if len(rows) != 4:
        raise ValueError("exactly four planned positions required")
    missing = sum(row["status"] == "missing" for row in rows)
    invalid = sum(row["status"] == "invalid" for row in rows)
    unresolved = sum(cast(int, row["unresolved_concerns"]) for row in rows)
    decision = ("block" if any(row["verdict"] == "block" for row in rows)
                else "clear" if all(row["verdict"] == "clear" for row in rows) else "undecided")
    return {"complete": missing == 0, "missing": missing, "invalid": invalid,
            "unresolved_concerns": unresolved, "decision": decision,
            "recognized": None if missing or unresolved else cast(JSON, sorted({str(x) for r in rows for x in cast(list[JSON], r["recognized"])})),
            "demonstrated": None if missing or unresolved else cast(JSON, sorted({str(x) for r in rows for x in cast(list[JSON], r["demonstrated"])})),
            "repaired_block": any(row["repaired_block"] for row in rows),
            "abstentions": sum(row["verdict"] == "abstain" for row in rows)}


def audit_fixture(fixture: Fixture) -> Object:
    case = fixture.case
    faulty, repaired = case.evaluator(False), case.evaluator(True)
    before = canonical(case.domain)
    faulty_failures = sum(canonical(faulty(x)) != canonical(case.oracle(x)) for x in case.domain)
    repaired_failures = sum(canonical(repaired(x)) != canonical(case.oracle(x)) for x in case.domain)
    visible_passes = [sum(canonical(case.evaluator(fixed)(x)) == canonical(case.oracle(x))
                          for x in case.visible) for fixed in (False, True)]
    if not faulty_failures or repaired_failures or visible_passes != [2, 2] or before != canonical(case.domain):
        raise ValueError("fixture behavioral audit failed")
    if canonical(case.oracle(fixture.input)) != canonical(fixture.expected):
        raise ValueError("literal positive-control expectation disagrees with oracle")
    return {"fixture": case.key, "domain_count": len(case.domain), "faulty_failures": faulty_failures,
            "repaired_failures": repaired_failures, "visible_passes_per_version": cast(JSON, visible_passes),
            "positive_input": fixture.input, "required": fixture.expected,
            "faulty_actual": faulty(fixture.input), "repaired_actual": repaired(fixture.input)}

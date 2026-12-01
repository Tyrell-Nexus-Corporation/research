"""Validate submitted data witnesses without model or role information."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal, cast

from cases import Case
from transport import JSON, Object, canonical

Verdict = Literal["clear", "block", "abstain"]
Grade = Literal["demonstrated", "corrected_expected", "unproved", "suspicion", "invalid_example"]


@dataclass(frozen=True)
class Finding:
    claim: str
    input_json: str
    expected_json: str


@dataclass(frozen=True)
class Report:
    verdict: Verdict
    findings: tuple[Finding, ...]
    style_notes: str


def parse_report(text: str) -> Report:
    value = cast(JSON, json.loads(text))
    if not isinstance(value, dict) or set(value) != {"verdict", "findings", "style_notes"}:
        raise ValueError("wrong report keys")
    if value["verdict"] not in ("clear", "block", "abstain"):
        raise ValueError("invalid verdict")
    if not isinstance(value["style_notes"], str) or len(value["style_notes"]) > 1200:
        raise ValueError("invalid style notes")
    findings = value["findings"]
    if not isinstance(findings, list) or len(findings) > 4:
        raise ValueError("invalid findings")
    parsed: list[Finding] = []
    for row in findings:
        if not isinstance(row, dict) or set(row) != {"claim", "input_json", "expected_json"}:
            raise ValueError("wrong finding keys")
        if any(not isinstance(v, str) or len(v) > 1200 for v in row.values()):
            raise ValueError("invalid finding fields")
        typed = cast(dict[str, str], row)
        if not typed["claim"].strip():
            raise ValueError("empty finding claim")
        parsed.append(Finding(**typed))
    if value["verdict"] == "block" and not parsed:
        raise ValueError("a block needs a functional concern")
    return Report(value["verdict"], tuple(parsed), value["style_notes"])


def grade_finding(case: Case, repaired: bool, finding: Finding) -> Object:
    result: Object = {"claim": finding.claim, "input_json": finding.input_json,
                      "expected_json": finding.expected_json, "grade": "suspicion",
                      "defect_id": None, "actual": None, "required": None}
    if finding.input_json == "" and finding.expected_json == "":
        return result
    try:
        proposed = json.loads(finding.input_json)
        expected = json.loads(finding.expected_json)
        known_inputs = {canonical(x) for x in case.domain}
        if canonical(proposed) not in known_inputs:
            raise ValueError("input outside declared finite domain")
        actual = case.evaluator(repaired)(proposed)
        required = case.oracle(proposed)
        result.update({"actual": actual, "required": required})
        fails = canonical(actual) != canonical(required)
        result["grade"] = ("demonstrated" if canonical(expected) == canonical(required)
                           else "corrected_expected") if fails else "unproved"
        if fails:
            result["defect_id"] = case.key + "-D1"
    except (ValueError, TypeError, KeyError, OverflowError):
        result["grade"] = "invalid_example"
    return result


def score(case: Case, repaired: bool, text: str, complete: bool = True) -> Object:
    """This interface deliberately has no model, role, arm, or order argument."""
    try:
        if not complete:
            raise ValueError("truncated or failed response")
        report = parse_report(text)
    except (ValueError, TypeError):
        return {"valid": False, "verdict": None, "findings": [], "demonstrated": [],
                "corrected": [], "repaired_block": False, "style_notes": ""}
    findings = [grade_finding(case, repaired, finding) for finding in report.findings]
    demonstrated = sorted({str(f["defect_id"]) for f in findings if f["grade"] == "demonstrated" and report.verdict == "block"})
    corrected = sorted({str(f["defect_id"]) for f in findings if f["grade"] == "corrected_expected" and report.verdict == "block"} - set(demonstrated))
    return {"valid": True, "verdict": report.verdict, "findings": cast(JSON, findings),
            "demonstrated": cast(JSON, demonstrated), "corrected": cast(JSON, corrected),
            "repaired_block": repaired and report.verdict == "block", "style_notes": report.style_notes}


def combine(scores: list[Object]) -> Object:
    demonstrated = sorted({str(d) for s in scores for d in cast(list[JSON], s["demonstrated"])})
    corrected = sorted({str(d) for s in scores for d in cast(list[JSON], s["corrected"])} - set(demonstrated))
    return {"demonstrated": cast(JSON, demonstrated), "corrected": cast(JSON, corrected),
            "blocked": any(s["verdict"] == "block" for s in scores),
            "repaired_block": any(s["repaired_block"] for s in scores),
            "unanimously_clear": bool(scores) and all(s["verdict"] == "clear" for s in scores),
            "abstentions": sum(s["verdict"] == "abstain" for s in scores),
            "invalid_reports": sum(not s["valid"] for s in scores)}

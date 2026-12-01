"""Prospective panel outcomes, paired contrasts, uncertainty, and the frozen decision rule.

Unknown is a first-class value (``None``). A missing position or judgment can never become a
clear report, a failed detection, or a successful catch. The unit of inference is the
underlying change pair within one model; reviewers, twins, and models are not independent cases.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True
if (_here := __file__.rpartition("/")[0]) not in sys.path:
    sys.path.insert(0, _here)  # Isolated mode (-I) omits the script directory.

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from pathlib import Path
from typing import Literal, cast

import study_cases as sc
import study_judging as sj
import study_launcher as sl
import study_packets as sp
import study_reports as sr
from study_cases import contract
from transport import JSON, Object, canonical

PAIRS = len(sc.PAIRS)
USEFUL_EFFECT_CASES = 2
MARGINAL_TAIL = 0.0125  # Each marginal Clopper-Pearson interval is 97.5%; Bonferroni gives 95% jointly.
Value = int | None
FULL, PARTIAL, INVALID = contract.Outcome.FULL, contract.Outcome.PARTIAL, contract.Outcome.INVALID
RESOLVED_NOT_FULL = {PARTIAL, INVALID}


@dataclass(frozen=True)
class Claimed:
    binding: str
    outcome: contract.Outcome
    witness: sr.Witness


@dataclass(frozen=True)
class Member:
    state: Literal["observed", "invalid_report", "missing"]
    raw_block: bool | None
    verdict: str | None
    claims: tuple[Claimed, ...]


@dataclass(frozen=True)
class Panel:
    model: str
    pair: str
    repaired: bool
    arm: sp.Arm
    members: tuple[Member, ...]

    @property
    def complete(self) -> bool:
        return len(self.members) == sp.REVIEWERS and all(m.state != "missing" for m in self.members)

    def outcomes(self) -> list[Claimed]:
        return [c for m in self.members for c in m.claims]

    def recognition(self, credited: set[contract.Outcome], *, demonstrated: bool, strict: bool = False) -> Value:
        """1 if an established credit exists; 0 only if complete and every relevant claim is resolved."""
        relevant = [c for c in self.outcomes() if not demonstrated or c.witness.status == "demonstrated"]
        if strict and (not self.complete or any(c.outcome not in {FULL, *RESOLVED_NOT_FULL} for c in self.outcomes())):
            return None
        if any(c.outcome in credited for c in relevant):
            return 1
        if self.complete and all(c.outcome in {FULL, *RESOLVED_NOT_FULL} - credited for c in relevant):
            return 0
        return None

    def false_block(self) -> Value:
        if any(m.raw_block is True for m in self.members):
            return 1
        if self.complete and all(m.raw_block is False for m in self.members):
            return 0
        return None

    def decision(self) -> str:
        if any(m.raw_block is True for m in self.members):
            return "blocked"
        if not self.complete:
            return "unknown"
        if all(m.state == "observed" and m.verdict == "clear" for m in self.members):
            return "cleared"
        return "undecided"


def members(observations: list[sl.Observation], judged: dict[str, contract.Assessment]) -> dict[tuple[str, str, bool, str], list[Member]]:
    grouped: dict[tuple[str, str, bool, str], list[Member]] = {}
    for row in observations:
        p = row.position
        claims: list[Claimed] = []
        if row.state == "observed" and row.report is not None:
            for finding in row.report.findings:
                binding = sc.claim(p.pair, p.repaired, finding.claim).binding
                outcome = judged[binding].outcome if binding in judged else contract.Outcome.MISSING
                claims.append(Claimed(binding, outcome, sr.witness(p.pair, p.repaired, finding)))
        member = Member(row.state, None if row.report is None else row.report.raw_block,
                        None if row.report is None else row.report.verdict, tuple(claims))
        grouped.setdefault((p.model, p.pair, p.repaired, p.arm), []).append(member)
    return grouped


def panels(observations: list[sl.Observation], judged: dict[str, contract.Assessment]) -> list[Panel]:
    grouped = members(observations, judged)
    return [Panel(model, pair, repaired, cast(sp.Arm, arm), tuple(rows)) for (model, pair, repaired, arm), rows in sorted(grouped.items())]


# Exact binomial uncertainty -----------------------------------------------------------------

def binomial_tail_at_least(k: int, n: int, p: Fraction | float) -> float:
    return float(sum(comb(n, i) * (p ** i) * ((1 - p) ** (n - i)) for i in range(k, n + 1)))


def clopper_pearson(k: int, n: int, tail: float) -> tuple[float, float]:
    """Exact interval with ``tail`` probability in each direction, by bisection on the binomial CDF."""
    if not 0 <= k <= n or n <= 0:
        raise ValueError("invalid_binomial")

    def solve(target: float, rising: bool, at_least: int) -> float:
        low, high = 0.0, 1.0
        for _ in range(100):
            middle = (low + high) / 2
            value = binomial_tail_at_least(at_least, n, middle)
            if (value < target) == rising:
                low = middle
            else:
                high = middle
        return (low + high) / 2

    lower = 0.0 if k == 0 else solve(tail, True, k)
    upper = 1.0 if k == n else solve(1 - tail, True, k + 1)
    return lower, upper


def sign_test(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def counts(values: Sequence[tuple[int, int]]) -> Object:
    b = sum(1 for s, g in values if s == 1 and g == 0)
    c = sum(1 for s, g in values if s == 0 and g == 1)
    return {"specialist_only": b, "generalist_only": c, "both": sum(1 for s, g in values if s == g == 1),
            "neither": sum(1 for s, g in values if s == g == 0), "net_cases": b - c,
            "specialist_cases": sum(s for s, _ in values), "generalist_cases": sum(g for _, g in values)}


def inference(values: Sequence[tuple[int, int]]) -> Object:
    """Full-n summary: only for twelve determined pairs or an explicitly labeled full-n assignment."""
    sl.require(len(values) == PAIRS, "inference_requires_all_pairs")
    result = counts(values)
    b, c = cast(int, result["specialist_only"]), cast(int, result["generalist_only"])
    lb, ub = clopper_pearson(b, PAIRS, MARGINAL_TAIL)
    lc, uc = clopper_pearson(c, PAIRS, MARGINAL_TAIL)
    return {**result, "net_proportion": (b - c) / PAIRS, "conservative_95_interval": [lb - uc, ub - lc],
            "sign_test_two_sided_p": sign_test(b, c)}


def descriptive(values: Sequence[tuple[int, int]]) -> Object:
    """Counts over the determined pairs only, with their own denominator; no interval or test."""
    result = counts(values)
    observed = len(values)
    return {**result, "observed_pairs": observed, "inference": "none",
            "descriptive_net_proportion_of_observed": cast(int, result["net_cases"]) / observed}


def contrast(rows: Sequence[tuple[Value, Value]]) -> Object:
    """Paired specialist-minus-generalist contrast over the twelve pairs with explicit unknowns.

    ``primary`` is inferential and exists only when every pair is determined. ``determined_only_descriptive``
    uses the observed denominator and carries no interval or test. The two ``bound_*`` entries are labeled
    full-n sensitivity assignments of every unknown pair to one side, not imputations or estimates.
    """
    determined = [(s, g) for s, g in rows if s is not None and g is not None]
    unknown = len(rows) - len(determined)
    favorable = [(1 if s is None else s, 0 if g is None else g) for s, g in rows]
    unfavorable = [(0 if s is None else s, 1 if g is None else g) for s, g in rows]
    return {"pairs": len(rows), "determined_pairs": len(determined), "unknown_pairs": unknown,
            "primary": inference(determined) if unknown == 0 else None,
            "determined_only_descriptive": descriptive(determined) if determined else None,
            "bound_favoring_specialists": {"assignment": "every_unknown_pair_favors_specialists", "assigned_unknown_pairs": unknown,
                                           **inference(favorable)},
            "bound_favoring_generalists": {"assignment": "every_unknown_pair_favors_generalists", "assigned_unknown_pairs": unknown,
                                           **inference(unfavorable)},
            "rows": cast(JSON, [[s, g] for s, g in rows])}


def interpret(recognition: Object, demonstration: Object, blocks: Object) -> str:
    """Frozen prospective decision rule for one model. Missing data withholds the primary result."""
    if recognition["primary"] is None or demonstration["primary"] is None or blocks["unknown_specialist"] or blocks["unknown_generalist"]:
        return "inconclusive_incomplete"

    def passes(result: Object) -> bool:
        primary = cast(Object, result["primary"])
        return cast(int, primary["net_cases"]) >= USEFUL_EFFECT_CASES and cast(list[float], primary["conservative_95_interval"])[0] > 0

    def excludes(result: Object) -> bool:
        return cast(list[float], cast(Object, result["primary"])["conservative_95_interval"])[1] < USEFUL_EFFECT_CASES / PAIRS

    blocks_ok = cast(int, blocks["specialist"]) <= 1 and cast(int, blocks["specialist"]) <= cast(int, blocks["generalist"])
    c_ok, d_ok = passes(recognition), passes(demonstration)
    if c_ok and d_ok:
        return "useful_pilot_signal" if blocks_ok else "false_block_limit_failed"
    if c_ok:
        return "recognition_only"
    if d_ok:
        return "demonstration_only"
    if excludes(recognition) or excludes(demonstration):
        return "evidence_against_useful_advantage"
    return "inconclusive"


def model_result(model: str, by_key: dict[tuple[str, str, bool, str], Panel]) -> Object:
    keys = [pair.case.key for pair in sc.PAIRS]

    def rows(repaired: bool, measure: str) -> list[tuple[Value, Value]]:
        result: list[tuple[Value, Value]] = []
        for key in keys:
            values: list[Value] = []
            for arm in ("specialist", "generalist"):
                panel = by_key[(model, key, repaired, arm)]
                if measure == "C":
                    values.append(panel.recognition({FULL}, demonstrated=False))
                elif measure == "D":
                    values.append(panel.recognition({FULL}, demonstrated=True))
                elif measure == "C+":
                    values.append(panel.recognition({FULL, PARTIAL}, demonstrated=False))
                elif measure == "D+":
                    values.append(panel.recognition({FULL, PARTIAL}, demonstrated=True))
                elif measure == "C_strict":
                    values.append(panel.recognition({FULL}, demonstrated=False, strict=True))
                elif measure == "D_strict":
                    values.append(panel.recognition({FULL}, demonstrated=True, strict=True))
                else:
                    values.append(panel.false_block())
            result.append((values[0], values[1]))
        return result

    fb = rows(True, "FB")
    blocks: Object = {"specialist": sum(1 for s, _ in fb if s == 1), "generalist": sum(1 for _, g in fb if g == 1),
                      "unknown_specialist": sum(1 for s, _ in fb if s is None), "unknown_generalist": sum(1 for _, g in fb if g is None)}
    recognition, demonstration = contrast(rows(False, "C")), contrast(rows(False, "D"))
    decisions: Object = {}
    for arm in ("specialist", "generalist"):
        for repaired in (False, True):
            labels = [by_key[(model, key, repaired, arm)].decision() for key in keys]
            decisions[f"{arm}_{'repaired' if repaired else 'faulty'}"] = {label: labels.count(label) for label in sorted(set(labels))}
        faulty = [by_key[(model, key, False, arm)] for key in keys]
        decisions[f"{arm}_faulty_blocked_without_full_concern"] = sum(
            1 for p in faulty if p.decision() == "blocked" and p.recognition({FULL}, demonstrated=False) == 0)
    return {"model": model, "interpretation": interpret(recognition, demonstration, blocks),
            "C": recognition, "D": demonstration, "C_plus_partial": contrast(rows(False, "C+")),
            "D_plus_partial": contrast(rows(False, "D+")), "C_strict_completeness": contrast(rows(False, "C_strict")),
            "D_strict_completeness": contrast(rows(False, "D_strict")), "repaired_false_blocks": blocks,
            "panel_decisions": decisions}


def reviewer_summary(observations: list[sl.Observation], judged: dict[str, contract.Assessment]) -> Object:
    """Descriptive reviewer-level funnel by model and arm; not independent observations."""
    out: Object = {}
    for model in (m.key for m in sp.MODELS):
        for arm in sp.ARMS:
            rows = [r for r in observations if r.position.model == model and r.position.arm == arm]
            witnesses: dict[str, int] = {}
            outcomes: dict[str, int] = {}
            for row in rows:
                if row.report is None:
                    continue
                for finding in row.report.findings:
                    status = sr.witness(row.position.pair, row.position.repaired, finding).status
                    witnesses[status] = witnesses.get(status, 0) + 1
                    binding = sc.claim(row.position.pair, row.position.repaired, finding.claim).binding
                    label = judged[binding].outcome.value if binding in judged else "missing_judgment"
                    outcomes[label] = outcomes.get(label, 0) + 1
            identities = [r.identity for r in rows if r.identity is not None]
            out[f"{model}_{arm}"] = {
                "planned": len(rows), "observed": sum(r.state == "observed" for r in rows),
                "invalid_report": sum(r.state == "invalid_report" for r in rows), "missing": sum(r.state == "missing" for r in rows),
                "missing_reasons": {k: sum(1 for r in rows if r.missing_reason == k) for k in sorted({str(r.missing_reason) for r in rows if r.missing_reason})},
                "verdicts": {v: sum(1 for r in rows if r.report is not None and r.report.verdict == v) for v in ("block", "clear", "abstain")},
                "raw_blocks": sum(1 for r in rows if r.report is not None and r.report.raw_block is True),
                "witness_stages": cast(JSON, witnesses), "claim_judgments": cast(JSON, outcomes),
                "verified_identities": len(identities), "distinct_generation_ids": len({i.generation_id for i in identities}),
                "tier_reported_normal": sum(i.tier_status == "reported_normal" for i in identities),
                "reasoning_reported_zero": sum(i.reasoning_status == "reported_zero" for i in identities),
                "prompt_tokens_reported": sum(i.prompt_tokens or 0 for i in identities),
                "completion_tokens_reported": sum(i.completion_tokens or 0 for i in identities),
                "positions_missing_token_report": sum(i.prompt_tokens is None or i.completion_tokens is None for i in identities),
                "inline_reported_cost_usd": str(sum((sr.money(i.reported_cost_usd) for i in identities if i.reported_cost_usd is not None), sr.money(0))),
                "positions_missing_cost_report": sum(i.reported_cost_usd is None for i in identities),
                "elapsed_seconds": sum(r.elapsed_seconds or 0.0 for r in rows)}
    return out


def analyze(observations: list[sl.Observation], judged: dict[str, contract.Assessment], judge_summary: Object,
            money: Object) -> Object:
    """``money`` must come from ``sl.accounting`` over the verified plan and run-start record."""
    by_key = {(p.model, p.pair, p.repaired, p.arm): p for p in panels(observations, judged)}
    sl.require(len(by_key) == len(sp.MODELS) * PAIRS * 2 * len(sp.ARMS), "panel_coverage")
    models = [model_result(m.key, by_key) for m in sp.MODELS]
    labels = [cast(str, m["interpretation"]) for m in models]
    return {"models": cast(JSON, models), "cross_model": "both_models_signal" if all(x == "useful_pilot_signal" for x in labels)
            else "model_dependent_or_not_established", "reviewers": reviewer_summary(observations, judged),
            "judge": judge_summary, "judgment_counts": {o.value: sum(1 for a in judged.values() if a.outcome == o) for o in contract.Outcome},
            "money": money,
            "unit_of_analysis": "change pair within model; n=12 per model; reviewers and twins are nested",
            "power_claimed": False, "human_review": False, "independent_preregistration": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args()
    plan, observations = sl.readback(sl.DEFAULT_LAYOUT)
    judged, summary = sj.assessments(sl.DEFAULT_LAYOUT)
    result = analyze(observations, judged, summary, sl.accounting(sl.DEFAULT_LAYOUT, plan))
    if args.output:
        sl.save(args.output, result)
    else:
        sl.require(canonical(sl.load(args.check)) == canonical(result), "analysis_differs")
        print(canonical({"analysis_replayed": True}))


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001
        print(canonical(sl.failure_details(error)), file=sys.stderr)
        raise SystemExit(1) from None

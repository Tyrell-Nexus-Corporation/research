"""Pure validation: provider catalog and identity checks, strict report parsing, and witness grading.

Nothing here performs I/O, repairs output, or grades claim validity. Witness grading executes
only the fixed authored candidate and the independent reference on in-domain inputs.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal, cast

import study_cases as sc
import study_packets as sp
from transport import JSON, Object, canonical

REPORT_BYTE_CAP = 32768
TEXT_CAP = 1200
WITNESS_CAP = 4096
CALL_RESERVATION = Decimal("0.01")
PROMPT_PRICE_CAP = Decimal("0.00000025")
COMPLETION_PRICE_CAP = Decimal("0.000001")
REQUIRED_PARAMETERS = frozenset({"reasoning", "max_tokens", "temperature", "top_p", "seed", "response_format", "structured_outputs"})
GENERATION_ID = re.compile(r"gen-[0-9A-Za-z-]+")
NORMAL_TIERS = (None, "default", "standard", "normal")


class Invalid(ValueError):
    """A fixed, safe reason code; never includes provider text or credentials."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise Invalid(reason)


def _unique(pairs: list[tuple[str, JSON]]) -> Object:
    result: Object = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_key")
        result[key] = value
    return result


def _constant(_: str) -> JSON:
    raise Invalid("nonfinite_json_number")


def strict_json(text: str | bytes) -> JSON:
    try:
        value = cast(JSON, json.loads(text, object_pairs_hook=_unique, parse_constant=_constant))
        canonical(value)  # Rejects overflowed floats such as 1e999.
    except (ValueError, TypeError, RecursionError) as error:
        if isinstance(error, Invalid):
            raise
        raise Invalid("invalid_json") from None
    return value


def obj(value: JSON, reason: str = "expected_object") -> Object:
    require(isinstance(value, dict), reason)
    return cast(Object, value)


def money(value: JSON) -> Decimal:
    require(isinstance(value, (str, int, float)) and not isinstance(value, bool), "invalid_money")
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise Invalid("invalid_money") from None
    require(result.is_finite() and result >= 0, "invalid_money")
    return result


def count(value: JSON, cap: int) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not 0 <= value <= cap:
        raise Invalid("invalid_or_over_cap_token_count")
    return value


# Catalog preflight ---------------------------------------------------------------------------

def endpoint(model: sp.Model, listing: Object) -> Object:
    """Exact pinned route check. Catalog names and precision are claims, never served-build proof."""
    data = obj(listing.get("data"), "invalid_catalog")
    rows = data.get("endpoints")
    require(isinstance(rows, list), "invalid_catalog")
    matches = [obj(row, "invalid_catalog") for row in cast(list[JSON], rows) if isinstance(row, dict) and row.get("tag") == model.endpoint]
    require(len(matches) == 1, "pinned_endpoint_absent_or_ambiguous")
    row = matches[0]
    require(row.get("model_id") == model.alias and row.get("provider_name") == "DeepInfra", "catalog_identity")
    require(row.get("name") == "DeepInfra | " + model.catalog_version, "catalog_version_changed")
    require(row.get("quantization") == model.quantization_claim, "catalog_precision_claim_changed")
    require(type(row.get("status")) is int and row["status"] == 0, "catalog_status")
    require(row.get("service_tier") in NORMAL_TIERS, "catalog_tier")
    context = row.get("context_length")
    require(type(context) is int and context >= sp.INPUT_TOKEN_CAP + sp.OUTPUT_TOKEN_CAP, "catalog_context")
    maximum = row.get("max_completion_tokens")
    require(maximum is None or (type(maximum) is int and maximum >= sp.OUTPUT_TOKEN_CAP), "catalog_output_cap")
    supported = row.get("supported_parameters")
    require(isinstance(supported, list) and all(isinstance(v, str) for v in cast(list[JSON], supported)), "catalog_parameters")
    require(REQUIRED_PARAMETERS <= set(cast(list[str], supported)), "catalog_required_parameters")
    prices = {key: money(value) for key, value in obj(row.get("pricing"), "catalog_prices_missing").items()}
    prompt, completion = prices.get("prompt"), prices.get("completion")
    require(prompt is not None and completion is not None, "catalog_prices_missing")
    assert prompt is not None and completion is not None
    require(prompt <= PROMPT_PRICE_CAP and completion <= COMPLETION_PRICE_CAP, "catalog_price_ceiling")
    cache_read = prices.get("input_cache_read", Decimal(0))
    cache_write = prices.get("input_cache_write", Decimal(0))
    require(all(value == 0 for key, value in prices.items()
                if key not in {"prompt", "completion", "input_cache_read", "input_cache_write", "discount"}), "catalog_extra_fee")
    # Full envelope: every input token at the larger of the prompt and cache-write price, plus a
    # second full input charge for possible cache reads, plus every output token.
    bound = sp.INPUT_TOKEN_CAP * (max(prompt, cache_write) + max(prompt, cache_read)) + sp.OUTPUT_TOKEN_CAP * completion
    require(bound <= CALL_RESERVATION, "catalog_full_envelope_exceeds_reservation")
    return {"endpoint": model.endpoint, "catalog_name_claim": row.get("name"), "catalog_quantization_claim": row.get("quantization"),
            "prompt_price_usd": str(prompt), "completion_price_usd": str(completion), "full_envelope_bound_usd": str(bound),
            "served_version": None, "price_status": "catalog_claim_not_invoice"}


# Response identity ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Identity:
    generation_id: str
    reported_model: str
    reported_provider: str
    tier_status: Literal["reported_normal", "unreported"]
    reasoning_status: Literal["reported_zero", "unreported"]
    prompt_tokens: int | None
    completion_tokens: int | None
    reported_cost_usd: str | None
    served_version: None = None
    native_usage_verified: bool = False

    def record(self) -> Object:
        return {"generation_id": self.generation_id, "reported_model": self.reported_model,
                "reported_provider": self.reported_provider, "tier_status": self.tier_status,
                "reasoning_status": self.reasoning_status, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, "reported_cost_usd": self.reported_cost_usd,
                "served_version": None, "native_usage_verified": False}


def identity(model: sp.Model, raw: Object, seen: frozenset[str]) -> Identity:
    """Attribution from inline response fields. A violation is systemic and stops the run."""
    identifier = raw.get("id")
    require(isinstance(identifier, str) and GENERATION_ID.fullmatch(identifier) is not None, "generation_id_missing")
    require(identifier not in seen, "generation_id_reused")
    require(raw.get("model") == model.alias, "reported_model_mismatch")
    require(raw.get("provider") == "DeepInfra", "reported_provider_mismatch")
    tier = raw.get("service_tier")
    require(tier in NORMAL_TIERS, "non_normal_tier")
    usage = obj(raw.get("usage", {}), "invalid_usage")
    prompt = count(usage.get("prompt_tokens"), sp.INPUT_TOKEN_CAP)
    completion = count(usage.get("completion_tokens"), sp.OUTPUT_TOKEN_CAP)
    total = count(usage.get("total_tokens"), sp.INPUT_TOKEN_CAP + sp.OUTPUT_TOKEN_CAP)
    if total is not None and prompt is not None and completion is not None:
        require(total == prompt + completion, "usage_total_mismatch")
    details = obj(usage.get("completion_tokens_details", {}), "invalid_usage")
    reasoning = count(details.get("reasoning_tokens"), sp.OUTPUT_TOKEN_CAP)
    top_reasoning = count(usage.get("reasoning_tokens"), sp.OUTPUT_TOKEN_CAP)
    require(reasoning in (None, 0) and top_reasoning in (None, 0), "reasoning_control_violated")
    cost = usage.get("cost")
    reported = None if cost is None else money(cost)
    require(reported is None or reported <= CALL_RESERVATION, "reported_cost_exceeds_reservation")
    choices = raw.get("choices")
    require(isinstance(choices, list) and len(cast(list[JSON], choices)) == 1, "completion_envelope")
    message = obj(obj(cast(list[JSON], choices)[0], "completion_envelope").get("message"), "completion_envelope")
    for key in ("tool_calls", "function_call", "reasoning", "reasoning_details", "reasoning_content"):
        require(not message.get(key), "tool_or_reasoning_output")
    return Identity(cast(str, identifier), cast(str, raw["model"]), "DeepInfra",
                    "unreported" if tier is None else "reported_normal",
                    "unreported" if reasoning is None and top_reasoning is None else "reported_zero",
                    prompt, completion, None if reported is None else str(reported))


# Reviewer reports ----------------------------------------------------------------------------

Status = Literal["observed", "invalid_report"]


@dataclass(frozen=True)
class Finding:
    claim: str
    input: JSON
    expected: JSON


@dataclass(frozen=True)
class Report:
    status: Status
    raw_verdict: str | None  # Outer verdict if syntactically present, even in an invalid report.
    verdict: str | None
    findings: tuple[Finding, ...]
    reason: str | None

    @property
    def raw_block(self) -> bool | None:
        return None if self.raw_verdict is None else self.raw_verdict == "block"

    def record(self) -> Object:
        return {"status": self.status, "raw_verdict": self.raw_verdict, "verdict": self.verdict,
                "findings": len(self.findings), "reason": self.reason}


def report(raw: Object) -> Report:
    """Strict native-contract parse. No extraction, unwrapping, or repair."""
    choice = obj(cast(list[JSON], raw["choices"])[0])
    content = obj(choice["message"]).get("content")
    raw_verdict: str | None = None
    if isinstance(content, str):
        try:
            outer = strict_json(content)
            if isinstance(outer, dict) and outer.get("verdict") in ("clear", "block", "abstain"):
                raw_verdict = cast(str, outer["verdict"])
        except Invalid:
            pass
    try:
        require(isinstance(content, str), "content_not_text")
        text = cast(str, content)
        require(choice.get("finish_reason") == "stop", "finish_reason_not_stop")
        require(len(text.encode("utf-8")) <= REPORT_BYTE_CAP, "report_byte_cap")
        body = obj(strict_json(text), "report_not_object")
        require(set(body) == {"verdict", "findings", "style_notes"}, "report_fields")
        verdict = body["verdict"]
        require(verdict in ("clear", "block", "abstain"), "verdict_value")
        notes = body["style_notes"]
        require(isinstance(notes, str) and len(notes) <= TEXT_CAP, "style_notes")
        items = body["findings"]
        require(isinstance(items, list) and len(cast(list[JSON], items)) <= 4, "findings_list")
        findings: list[Finding] = []
        for item in cast(list[JSON], items):
            row = obj(item, "finding_not_object")
            require(set(row) == {"claim", "input", "expected"}, "finding_fields")
            claim = row["claim"]
            require(isinstance(claim, str) and bool(claim.strip()) and len(claim) <= TEXT_CAP, "claim_text")
            require(len(canonical(row["input"])) <= WITNESS_CAP and len(canonical(row["expected"])) <= WITNESS_CAP, "witness_size")
            findings.append(Finding(cast(str, claim), row["input"], row["expected"]))
        require((verdict == "block") == bool(findings), "verdict_findings_inconsistent")
        return Report("observed", raw_verdict, cast(str, verdict), tuple(findings), None)
    except Invalid as error:
        return Report("invalid_report", raw_verdict, None, (), str(error))


# Original witnesses --------------------------------------------------------------------------

WitnessStatus = Literal["no_witness", "malformed", "out_of_domain", "wrong_expected", "candidate_passes", "demonstrated"]


@dataclass(frozen=True)
class Witness:
    status: WitnessStatus
    input_exposes_fault: bool | None  # Candidate differs from the reference, regardless of the submitted expectation.

    def record(self) -> Object:
        return {"status": self.status, "input_exposes_fault": self.input_exposes_fault}


def witness(pair_key: str, repaired: bool, finding: Finding) -> Witness:
    """Grade the unmodified original witness. Never substitutes a corrected expectation."""
    pair = sc.BY_KEY[pair_key]
    if finding.input is None:
        return Witness("no_witness" if finding.expected is None else "malformed", None)
    domain = {canonical(cast(JSON, x)) for x in pair.case.domain}
    if canonical(finding.input) not in domain:
        return Witness("out_of_domain", None)
    request = cast(Object, finding.input)
    reference = pair.case.oracle(request)
    observed = sc.evaluator(pair_key, repaired)(request)
    exposes = canonical(observed) != canonical(reference)
    if canonical(finding.expected) != canonical(reference):
        return Witness("wrong_expected", exposes)
    return Witness("demonstrated" if exposes else "candidate_passes", exposes)
